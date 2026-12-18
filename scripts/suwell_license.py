#!/usr/bin/python3
"""数科 OFD 首次激活：校验 → 激活 → 校验。"""
import argparse
import getpass
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

from suwell_reader import check_desktop_reader, license_path, reader_status


def activate(env, code):
    reader = check_desktop_reader(env)
    print(f'数科 OFD：{reader.package} {reader.version}（KARE 环境：{reader.env}）')
    license_file = license_path(reader.env)
    # 首次启动会初始化用户配置；已有有效授权直接通过。
    if reader_status(reader) == 0:
        print('[核验通过] 数科 OFD 已激活 (result=0)')
        return
    if license_file.exists():
        raise ValueError('存在未通过核验的许可证，请先核对原授权')
    code = code.strip().replace('-', '')
    if not re.fullmatch(r'[A-Za-z0-9]{25}', code):
        raise ValueError('注册码必须是25位字母和数字')

    config = Path.home() / '.config/suwellreader/readerconfig.ini'
    original = config.read_bytes()
    mode = stat.S_IMODE(config.stat().st_mode)
    fields = {b'register.code': code.encode('ascii'), b'register.supportwpssn': b'true'}
    updated = original
    for field, value in fields.items():
        updated, count = re.subn(rb'(?m)^' + re.escape(field) + rb'=[^\r\n]*',
                                 lambda _: field + b'=' + value, updated)
        if count != 1:
            raise ValueError('数科用户注册配置字段缺失或重复')

    try:
        os.chmod(config, 0o600)
        config.write_bytes(updated)
        if reader_status(reader) != 0 or not license_file.is_file() or not license_file.stat().st_size:
            raise ValueError('数科未生成有效许可证')
    finally:
        # 启动后保留应用生成的其他设置，并还原两个临时预置字段。
        current = config.read_bytes()
        for field in fields:
            pattern = rb'(?m)^' + re.escape(field) + rb'=[^\r\n]*'
            original_line = re.search(pattern, original)
            current = re.sub(pattern, lambda _: original_line.group(), current)
        config.write_bytes(current)
        os.chmod(config, mode)

    if reader_status(reader) != 0:
        raise ValueError('数科激活后重新启动复验未通过')
    print('[核验通过] 数科 OFD 已激活 (result=0)')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', nargs='?', choices=['activate'], default='activate')
    parser.add_argument('--env', help='KARE 环境名（可选，不传时自动从 kare -l 识别）')
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument('--key')
    inputs.add_argument('--stdin', action='store_true')
    args = parser.parse_args()
    try:
        if args.key is not None:
            code = args.key.strip()
        elif args.stdin:
            code = sys.stdin.readline().strip()
        else:
            code = getpass.getpass('25 位数科注册码: ').strip()
        activate(args.env, code)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(f'[需转人工] {error}', file=sys.stderr)
        return 1
    return 0



if __name__ == '__main__':
    sys.exit(main())
