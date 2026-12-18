#!/usr/bin/python3
"""WPS Office 终端激活：校验 → 激活 → 复验。"""
import argparse
import getpass
import os
import re
import subprocess
import sys

MODULES = ('WPS', 'WPP', 'ET')


def verify():
    result = subprocess.run(['/usr/bin/misc', '-showsninfo'], check=True,
                            capture_output=True, text=True, timeout=30)
    states = dict(re.findall(r'(?im)^\s*(WPS|WPP|ET)\s+(\S+)\s+-?\d+\s*$', result.stdout))
    if any(module not in states for module in MODULES):
        raise ValueError('WPS 未返回完整的产品授权状态')
    print('；'.join(f'{module}={states[module]}' for module in MODULES))
    return all(states[module].lower() == 'active' for module in MODULES)


def activate(code):
    if os.geteuid() == 0:
        raise ValueError('请以当前桌面用户执行 WPS 激活')
    version = subprocess.check_output(['dpkg-query', '-W', '-f=${Version}', 'wps-office'], text=True)
    print(f'WPS 版本：{version}')
    if verify():
        print('[核验通过] WPS、WPP、ET 已激活')
        return
    code = code.strip().replace('-', '')
    if not re.fullmatch(r'[A-Za-z0-9]{25}', code):
        raise ValueError('WPS 序列号应为 25 位字母和数字')
    # 直接调用安装包自带的正版序列号添加接口。输出可能包含注册码，因此不记录。
    result = subprocess.run(['/usr/bin/misc', '-addsn', code], stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    if not verify():
        raise ValueError(f'WPS 激活复验未通过（添加命令退出码 {result.returncode}）')
    print('[核验通过] WPS、WPP、ET 已激活')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', nargs='?', choices=['activate'], default='activate')
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument('--key', help='本地测试时直接输入序列号')
    inputs.add_argument('--stdin', action='store_true', help='从标准输入读取序列号')
    args = parser.parse_args()
    try:
        if args.key is not None:
            code = args.key
        elif args.stdin:
            code = sys.stdin.readline()
        else:
            code = getpass.getpass('25 位 WPS 序列号: ')
        activate(code)
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        # CalledProcessError 可能包含命令参数，避免输出序列号。
        print(f'[需转人工] {error if isinstance(error, ValueError) else type(error).__name__}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
