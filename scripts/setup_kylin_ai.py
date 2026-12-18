#!/usr/bin/python3
"""麒灵 AI ModelConfigurationV2：校验、添加、回读、实际对话测试。"""
import argparse
import json
import os
import re
import socket
import struct
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from gi.repository import Gio, GLib

OBJ_PATH = '/com/kylin/AiRuntime/ModelConfigurationV2'
IFACE = 'com.kylin.AiRuntime.ModelConfigurationV2'


def validate_config(provider: str, model: str, url: str, secret: str) -> dict:
    """校验命令行传入的模型配置参数。"""
    cleaned = {
        'provider': provider.strip(),
        'model': model.strip(),
        'url': url.strip(),
        'secret': secret.strip(),
    }
    flag_names = {
        'provider': '--provider',
        'model': '--model',
        'url': '--url',
        'secret': '--key',
    }
    missing = [flag_names[k] for k in ('provider', 'model', 'url', 'secret') if not cleaned[k]]
    if missing:
        raise ValueError(f'缺少必要参数或参数为空: {", ".join(missing)}')

    parsed_url = urlsplit(cleaned['url'])
    if parsed_url.scheme not in ('http', 'https') or not parsed_url.hostname:
        raise ValueError('API 地址必须为合法的 HTTP/HTTPS URL')
    return cleaned


def runtime_socket(name):
    return Path(os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')) / 'kylin-ai-runtime' / name


def connect():
    path = runtime_socket('model_config_v2.sock')
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(5)
        client.connect(str(path))
        client.settimeout(None)
        pid, uid, _ = struct.unpack('3i', client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        if uid != os.getuid() or not (Path('/proc') / str(pid) / 'exe').samefile('/usr/bin/kylin-ai-runtime'):
            raise PermissionError('麒灵 AI Runtime 进程身份校验失败')
        stream = Gio.Socket.new_from_fd(client.detach()).connection_factory_create_connection()
    bus = Gio.DBusConnection.new_sync(stream, None, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT, None, None)
    bus.set_exit_on_close(False)
    return bus


def invoke(bus, method, args=None):
    code, message, raw = bus.call_sync(None, OBJ_PATH, IFACE, method, args,
                                       GLib.VariantType.new('(iss)'), Gio.DBusCallFlags.NONE,
                                       15000, None).unpack()
    if code != 0:
        # 不输出后端可能包含 API 凭据的原始错误信息。
        raise ValueError(f'{method} 返回错误码 {code}')
    return json.loads(raw) if raw else {}


def base_endpoint(url):
    u = urlsplit(url)
    path = u.path.rstrip('/')
    suffix = '/chat/completions'
    if path.endswith(suffix):
        path = path[:-len(suffix)]
    return urlunsplit((u.scheme, u.netloc, path, u.query, ''))


def find_model(configurations, cfg, endpoint):
    for group in configurations.get('configurations', []):
        if group.get('providerId') != 'custom' or group.get('configDisplayName') != cfg['provider']:
            continue
        for model in group.get('models', []):
            if model.get('modelId') != cfg['model']:
                continue
            if group.get('endpoint', '').rstrip('/') != endpoint.rstrip('/'):
                raise ValueError('已存在同名模型，但 API 地址不同')
            if not any(f.get('key') == 'apiKey' and f.get('configured') for f in group.get('credentialFields', [])):
                raise ValueError('同名模型存在但尚未配置 API 密钥')
            return group['configId'] + '.' + model['modelId']
    return None


def model_payload(cfg, endpoint):
    return {
        'schemaVersion': 2,
        'configDisplayName': cfg['provider'],
        'providerId': 'custom',
        'deployType': 'cloud',
        'endpoint': endpoint,
        'credentials': {'apiKey': cfg['secret']},
        'models': [{
            'modelId': cfg['model'], 'displayName': cfg['model'],
        }],
    }


def test_model(model_id):
    request = {
        'model': model_id, 'messages': [{'role': 'user', 'content': 'Please reply with OK.'}],
        'stream': False, 'max_tokens': 32,
    }
    result = subprocess.run(
        ['curl', '--silent', '--show-error', '--max-time', '60',
         '--unix-socket', str(runtime_socket('openai.sock')),
         '--header', 'Content-Type: application/json', '--data-binary', '@-',
         '--write-out', '\n%{http_code}', 'http://localhost/v1/chat/completions'],
        input=json.dumps(request), text=True, capture_output=True, timeout=65,
    )
    body, _, status = result.stdout.rpartition('\n')
    if result.returncode or status != '200':
        print(f'[模型测试失败] HTTP {status or "无响应"}，curl 退出码 {result.returncode}')
        return False
    data = json.loads(body)
    choices = data.get('choices') or []
    content = choices[0].get('message', {}).get('content') if choices else None
    if data.get('model') != model_id or not isinstance(content, str):
        print('[模型测试失败] 未返回指定模型的有效回复')
        return False
    # 运行时可能用 HTTP 200 包装上游错误，例如正文为 HTTP response error。
    # 探测消息要求回复 OK，因此只将实际符合预期的回复判定为通过。
    if not re.fullmatch(r'\s*["\'`*_]*OK[.!。！"\'`*_\s]*', content, re.IGNORECASE):
        reason = 'HTTP response error' if content.strip() == 'HTTP response error' else '回复未达到预期 OK'
        print(f'[模型测试失败] {reason}')
        return False
    print('[模型回复正常] OK')
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--provider', required=True, help='提供商名称（麒灵 AI 界面显示名）')
    parser.add_argument('--model', required=True, help='模型名称 / ID')
    parser.add_argument('--url', required=True, help='API 地址（末尾带 /chat/completions 时自动归一化为基础地址）')
    parser.add_argument('--key', required=True, help='API 密钥')
    parser.add_argument('--dry-run', action='store_true', help='只校验参数和接口，不添加模型')
    args = parser.parse_args()
    try:
        cfg = validate_config(args.provider, args.model, args.url, args.key)
        endpoint = base_endpoint(cfg['url'])
        bus = connect()
        model_id = find_model(invoke(bus, 'GetModelConfigurations'), cfg, endpoint)
        print(f'[校验通过] 提供商：{cfg["provider"]}；模型：{cfg["model"]}')
        if args.dry_run:
            return 0
        if model_id is None:
            payload = json.dumps(model_payload(cfg, endpoint), ensure_ascii=False)
            invoke(bus, 'AddModelConfiguration', GLib.Variant('(s)', (payload,)))
        model_id = find_model(invoke(bus, 'GetModelConfigurations'), cfg, endpoint)
        if not model_id:
            raise ValueError('添加模型后未通过配置回读')
        print('[配置成功] 模型名称、API 地址及密钥状态回读通过')
    except (OSError, ValueError, KeyError, GLib.Error) as error:
        message = str(error) if isinstance(error, ValueError) else type(error).__name__
        print(f'[需转人工] 模型配置失败：{message}', file=sys.stderr)
        return 2

    try:
        return 0 if test_model(model_id) else 3
    except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError) as error:
        print(f'[模型测试失败] {type(error).__name__}')
        return 3


if __name__ == '__main__':
    sys.exit(main())
