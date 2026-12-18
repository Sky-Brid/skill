#!/usr/bin/python3
"""校验奇安信浏览器授权服务器地址，离线预置并回读复验。"""
import argparse
import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit


def preset(args):
    if os.geteuid() == 0:
        raise ValueError('请以目标桌面用户运行，勿用 sudo')
    url = args.url
    parsed = urlsplit(url)
    if (parsed.scheme not in ('http', 'https') or not parsed.hostname or
            parsed.username is not None or parsed.port == 0 or parsed.netloc.endswith(':')
            or '\\' in url or any(c.isspace() or not c.isprintable() for c in url)):
        raise ValueError('请输入不含账号密码的 HTTP 或 HTTPS 服务器地址')
    if parsed.path not in ('', '/') or '?' in url or '#' in url:
        raise ValueError('预置仅接受服务器根地址，如 https://host:port')
    url = url.rstrip('/')
    base = os.getenv('CHROME_CONFIG_HOME') or os.getenv('XDG_CONFIG_HOME') or '~/.config'
    root = args.user_data_dir or Path(base) / 'qaxbrowser'
    target = root.expanduser() / 'server_ip.txt'
    if not target.is_absolute():
        raise ValueError('用户数据目录必须是绝对路径')
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if target.is_symlink() or (target.exists() and not target.is_file()):
        raise ValueError('配置路径为符号链接或非常规文件，请先核对')
    data = url.encode()
    old = target.read_bytes() if target.exists() else None
    if old != data:
        if old and not args.replace:
            raise ValueError('已有不同配置，请核对后使用 --replace 更新')
        tmp = tempfile.NamedTemporaryFile(dir=target.parent, delete=False)
        try:
            with tmp:
                tmp.write(data)
            if old is None:
                os.link(tmp.name, target)
            else:
                os.replace(tmp.name, target)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    if target.read_bytes() != data:
        raise ValueError('配置回读不一致')
    print(f'[预置通过] 已回读 {target}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', required=True, help='本次材料中的授权服务器根地址')
    parser.add_argument('--user-data-dir', type=Path, help='浏览器用户数据根目录')
    parser.add_argument('--replace', action='store_true', help='允许替换不同的服务器地址')
    try:
        preset(parser.parse_args())
    except (OSError, ValueError) as error:
        parser.exit(2, f'[预置失败] {error}\n')
