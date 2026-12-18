#!/usr/bin/python3
"""数科终端助手：检测安装环境、查询授权状态及管理隐藏验收进程。"""
import base64
import json
import os
import re
import signal
import subprocess
import time
import urllib.request
import uuid
from pathlib import Path
from typing import NamedTuple

DEFAULT_PACKAGE = 'suwellreaderpro'
DEFAULT_BINARY = '/opt/suwell/Reader_Pro/SuwellReader'
KARE_APPS_ROOT = Path('/opt/kare-applications')
ENDPOINT = 'http://127.0.0.1:56311'


class ReaderInfo(NamedTuple):
    package: str
    version: str
    env: str
    binary: str


def _validate_env(env):
    if not env or not re.fullmatch(r'[A-Za-z0-9_.-]+', env) or env in ('.', '..'):
        raise ValueError('KARE 环境名无效')
    return env


def is_suwell_package(pkg_name: str) -> bool:
    lower = pkg_name.lower()
    return lower.startswith('suwellreader') or ('suwell' in lower and ('reader' in lower or 'ofd' in lower))


def list_kare_packages(installed_output=None):
    if installed_output is None:
        installed_output = subprocess.check_output(['kare', '-l'], text=True)
    packages = []
    for line in installed_output.splitlines():
        clean = re.sub(r'\x1b\[[0-9;]*m', '', line).strip()
        if not clean or clean.startswith(('软件包名', '===', '---', 'Package', 'Name')):
            continue
        cols = clean.replace('|', ' ').split()
        if len(cols) >= 3:
            packages.append((cols[0], cols[1], cols[2]))
    return packages


def resolve_reader_binary(env: str) -> str:
    _validate_env(env)
    merge_root = KARE_APPS_ROOT / env / 'merge'
    preferred = merge_root / DEFAULT_BINARY.lstrip('/')
    try:
        if preferred.is_file():
            return DEFAULT_BINARY
        suwell_dir = merge_root / 'opt/suwell'
        if suwell_dir.is_dir():
            for candidate in sorted(suwell_dir.rglob('SuwellReader')):
                if candidate.is_file():
                    return '/' + candidate.relative_to(merge_root).as_posix()
    except OSError:
        pass
    return DEFAULT_BINARY


def license_path(env):
    _validate_env(env)
    return KARE_APPS_ROOT / env / 'merge/usr/local/share/suwellreader/lic'


def reader_pids(process_name='SuwellReader'):
    result = subprocess.run(['pgrep', '-u', str(os.getuid()), '-x', process_name],
                            capture_output=True, text=True)
    if result.returncode not in (0, 1):
        raise ValueError('读取数科进程状态失败')
    return {int(pid) for pid in result.stdout.split()}


def check_desktop_reader(env=None):
    if os.geteuid() == 0:
        raise ValueError('请以当前桌面用户操作授权')
    if env is not None:
        _validate_env(env)
    matches = [
        (pkg, ver, pkg_env)
        for pkg, ver, pkg_env in list_kare_packages()
        if is_suwell_package(pkg) and (env is None or pkg_env == env)
    ]
    if not matches:
        if env:
            raise ValueError(f'在 KARE 环境 {env} 中未找到已安装的数科 OFD')
        raise ValueError('在 KARE 环境中未找到已安装的数科 OFD')
    if len(matches) > 1:
        listing = ', '.join(f'{pkg}@{pkg_env} ({ver})' for pkg, ver, pkg_env in matches)
        raise ValueError(f'检测到多个数科 OFD 安装 ({listing})，请使用 --env 指定目标 KARE 环境')
    pkg, ver, found_env = matches[0]
    binary = resolve_reader_binary(found_env)
    if reader_pids(Path(binary).name):
        raise ValueError('请先关闭数科阅读器')
    return ReaderInfo(package=pkg, version=ver, env=found_env, binary=binary)



def registration_status():
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def post(path, data=b''):
        request = urllib.request.Request(ENDPOINT + path, data=data, method='POST')
        with opener.open(request, timeout=10) as response:
            return response.read(8192).decode()

    info = {'id': str(uuid.uuid4()), 'funcs': [{'GetReaderRegStatus': {}}]}
    if post('/version'):
        request_id = 'js' + str(int(time.time() * 1000)) + '_0'
        callback = (f"var xhr = new XMLHttpRequest();xhr.open('POST', '{ENDPOINT}/transferEcho/runParams');"
                    f"xhr.send(JSON.stringify({{id: '{request_id}', response: res}}));")
        command = {'name': 'SWOFD', 'function': 'var res = dispatcher',
                   'info': json.dumps(info) + ');' + callback + 'void(0'}
        payload = 'suwellofd://' + base64.b64encode(json.dumps(command).encode()).decode()
        response = post('/transfer/runParams', json.dumps({'id': request_id, 'data': payload}).encode())
    else:
        command = {'name': 'SWOFD', 'function': 'dispatcher', 'info': info}
        payload = 'suwellofd://' + base64.b64encode(json.dumps(command).encode()).decode()
        response = post('/runParams', payload.encode())
    result = json.loads(response)
    if result.get('status') != 0 or result.get('message') != 'GetReaderRegStatus':
        raise ValueError('数科未返回有效注册状态')
    return int(result['data']['result'])



def reader_status(reader=None):
    """启动隐藏阅读器，查询授权，然后关闭本次启动的进程。"""
    pkg = reader.package if reader is not None else DEFAULT_PACKAGE
    binary = reader.binary if reader is not None else DEFAULT_BINARY
    proc_name = Path(binary).name
    if reader_pids(proc_name):
        raise ValueError('请先关闭数科阅读器')
    try:
        subprocess.run(['kare', 'run', '--redirect_io', pkg,
                        binary,
                        'suwellofd://start=RelayHttpServer&readervisible=false'],
                       check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=25)
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            if reader_pids(proc_name):
                try:
                    return registration_status()
                except (OSError, ValueError, KeyError):
                    pass
            time.sleep(0.5)
        raise ValueError('数科授权状态接口未就绪')
    finally:
        pids = reader_pids(proc_name)
        for pid in pids:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        deadline = time.monotonic() + 5
        while pids & reader_pids(proc_name) and time.monotonic() < deadline:
            time.sleep(0.2)

