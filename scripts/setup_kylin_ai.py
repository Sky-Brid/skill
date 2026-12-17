#!/usr/bin/python3
"""从麒灵 AI 配置 txt（或材料目录自动发现）解析参数并通过本机 D-Bus 接口添加自定义模型。"""
import argparse
import os
import re
import socket
import struct
import sys
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree

OBJ_PATH = '/com/kylin/AiRuntime/Config'
IFACES = ('com.kylin.AiRuntime.Config', 'com.kylin.AiRuntime.ConfigService')
SKILL_ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {'__pycache__', '部署记录'}


def read_text_auto(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ('utf-8-sig', 'gb18030', 'utf-16'):
        try:
            return raw.decode(enc)
        except UnicodeError:
            continue
    raise ValueError(f'无法解码配置文件: {path}')


def parse_config(text: str) -> dict:
    result = {}
    patterns = [
        ('provider', '提供商名称'),
        ('model', '模型名称'),
        ('url', r'API\s*地址'),
        ('secret', r'API\s*密钥'),
    ]
    for key, pat in patterns:
        matches = re.findall(
            r'(?:^|[、.） \t0-9])' + pat + r'\s*[:：][ \t]*([^\r\n]+)',
            text,
            re.I | re.M,
        )
        if matches:
            result[key] = matches[0].strip()

    missing = [k for k in ('provider', 'model', 'url', 'secret') if not result.get(k)]
    if missing:
        raise ValueError(f'配置文本缺少必要字段: {", ".join(missing)}')

    parsed_url = urlsplit(result['url'])
    if parsed_url.scheme != 'https' or not parsed_url.hostname:
        raise ValueError('API 地址必须为合法的 HTTPS URL')
    return result


def discover_config_file(target: Path) -> Path:
    if target.is_file():
        return target
    if not target.is_dir():
        raise FileNotFoundError(f'路径不存在: {target}')

    candidates: list[Path] = []
    for cur_root, dirnames, filenames in os.walk(target):
        cp = Path(cur_root)
        dirnames[:] = [
            d for d in sorted(dirnames)
            if not d.startswith('.')
            and d not in SKIP_DIRS
            and (cp / d).resolve() != SKILL_ROOT
            and not ((cp / d) / 'SKILL.md').is_file()
        ]
        for fn in sorted(filenames):
            fp = cp / fn
            if fp.suffix.lower() != '.txt' or not fp.is_file() or fp.stat().st_size > 512 * 1024:
                continue
            try:
                parse_config(read_text_auto(fp))
                candidates.append(fp)
            except ValueError:
                continue

    if not candidates:
        raise FileNotFoundError(f'未在目录 {target} 中发现包含完整麒灵 AI 配置的 txt 文件')
    if len(candidates) > 1:
        listing = ', '.join(str(p) for p in candidates)
        raise ValueError(f'发现多个麒灵 AI 配置文件，请直接传入具体文件路径: {listing}')
    return candidates[0]


def mask_secret(secret: str) -> str:
    if len(secret) <= 8:
        return '***'
    return f'{secret[:4]}...{secret[-4:]} (长度 {len(secret)})'


def find_interface(introspect_xml: str) -> str:
    root = ElementTree.fromstring(introspect_xml)
    for it in root.findall('interface'):
        if it.get('name') not in IFACES:
            continue
        for fn in it.findall('method'):
            if fn.get('name') != 'addCustomModel':
                continue
            ins = [(a.get('name'), a.get('type')) for a in fn.findall('arg') if a.get('direction', 'in') == 'in']
            outs = [a.get('type') for a in fn.findall('arg') if a.get('direction') == 'out']
            if ins == [(k, 's') for k in ('modelName', 'model', 'apiKey', 'apiUrl')] and outs == ['b']:
                return it.get('name')
    raise ValueError('本机麒麟 AI D-Bus 接口签名不匹配')


def add_model_via_dbus(cfg: dict) -> bool:
    from gi.repository import Gio, GLib

    uid = os.getuid()
    sock_path = Path('/tmp/.kylin-ai-runtime-unix') / str(uid) / 'config.sock'
    if not sock_path.is_socket():
        raise FileNotFoundError(f'未找到当前用户的麒麟 AI 服务套接字: {sock_path}')

    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(5)
        sock.connect(str(sock_path))
        sock.settimeout(None)
        pid, peer_uid, _ = struct.unpack('3i', sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        exe = Path('/usr/bin/kylin-ai-runtime')
        if peer_uid != uid or (exe.exists() and not (Path('/proc') / str(pid) / 'exe').samefile(exe)):
            raise PermissionError('麒麟 AI Runtime 进程身份校验失败')
        stream = Gio.Socket.new_from_fd(sock.detach()).connection_factory_create_connection()

    bus = Gio.DBusConnection.new_sync(
        stream, None, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT, None, None
    )
    bus.set_exit_on_close(False)

    def invoke(interface: str, method: str, args, out_sig: str):
        return bus.call_sync(
            None, OBJ_PATH, interface, method, args,
            GLib.VariantType.new(out_sig), Gio.DBusCallFlags.NONE, 12000, None
        ).unpack()[0]

    xml = invoke('org.freedesktop.DBus.Introspectable', 'Introspect', None, '(s)')
    iface = find_interface(xml)
    return bool(
        invoke(
            iface,
            'addCustomModel',
            GLib.Variant('(ssss)', (cfg['provider'], cfg['model'], cfg['secret'], cfg['url'])),
            '(b)',
        )
    )


def main() -> int:
    parser = argparse.ArgumentParser(description='麒麟 AI 自定义模型配置脚本')
    parser.add_argument('config_path', type=Path, help='麒灵 AI 配置 txt 文件路径或材料目录')
    parser.add_argument('--dry-run', action='store_true', help='仅解析并校验服务状态，不写入模型')
    args = parser.parse_args()

    try:
        cfg_file = discover_config_file(args.config_path)
        cfg = parse_config(read_text_auto(cfg_file))
    except (FileNotFoundError, ValueError) as exc:
        print(f'[错误] {exc}', file=sys.stderr)
        return 1

    print(f'配置文件:   {cfg_file}')
    print(f'提供商名称: {cfg["provider"]}')
    print(f'模型名称:   {cfg["model"]}')
    print(f'API 地址:   {cfg["url"]}')
    print(f'API 密钥:   {mask_secret(cfg["secret"])}')

    sock_path = Path('/tmp/.kylin-ai-runtime-unix') / str(os.getuid()) / 'config.sock'
    if args.dry_run:
        print(f'AI Runtime 套接字状态 ({sock_path}): {"已就绪" if sock_path.is_socket() else "未启动"}')
        print('[dry-run 完成] 解析成功，未执行写入。')
        return 0

    try:
        ok = add_model_via_dbus(cfg)
        if ok:
            print('[完成] 麒麟 AI 自定义模型已通过本地 D-Bus 接口添加成功。')
            return 0
        print('[需转人工] 接口返回 False，请勿继续排查，改由桌面人工配置：', file=sys.stderr)
        print('  1. 点击桌面右下角 麒灵AI -> 添加云端模型 -> 自定义模型', file=sys.stderr)
        print(f'  2. 对照文件 {cfg_file} 填入提供商、模型名称、API 地址与 API 密钥。', file=sys.stderr)
        return 2
    except ModuleNotFoundError as exc:
        if 'gi' in str(exc):
            print(f'[错误] 当前 Python 解释器 ({sys.executable}) 缺少系统 python3-gi 模块。', file=sys.stderr)
            print(f'请改用系统 Python 执行：/usr/bin/python3 -B "{Path(__file__).resolve()}" "{args.config_path}"', file=sys.stderr)
            return 1
        print(f'[需转人工] 缺少依赖模块 ({exc})，请改用桌面人工配置：')
        print('  1. 点击桌面右下角 麒灵AI -> 添加云端模型 -> 自定义模型')
        print(f'  2. 对照文件 {cfg_file} 填入提供商、模型名称、API 地址与 API 密钥。')
        return 2
    except Exception as exc:
        err_text = str(exc)
        deprecated_markers = ('AI_COMMON_RUNTIME_OUTDATED', 'ModelConfigurationV2', 'ConfigService')
        if any(marker in err_text for marker in deprecated_markers) and '废弃' in err_text or 'AI_COMMON_RUNTIME_OUTDATED' in err_text:
            print(f'[需转人工] 当前系统 kylin-ai-runtime 已废弃旧版 ConfigService D-Bus 接口 ({err_text})。')
        else:
            print(f'[需转人工] 自动调用麒麟 AI D-Bus 失败 ({type(exc).__name__}: {err_text})。')
        print('[止损提示] 请勿进行 D-Bus Introspect 或底层逆向排查，立即在 已完成.md 中标记 [待人工] 并改用桌面人工配置：')
        print('  1. 点击桌面右下角 麒灵AI -> 添加云端模型 -> 自定义模型')
        print(f'  2. 对照文件 {cfg_file} 填入提供商、模型名称、API 地址与 API 密钥。')
        return 2


if __name__ == '__main__':
    sys.exit(main())
