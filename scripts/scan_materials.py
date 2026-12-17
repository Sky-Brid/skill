#!/usr/bin/env python3
"""通用材料递归扫描器：零硬编码扫描任意安装目录，提取 deb 元数据并比对本机已装状态。"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SKIP_DIRS = {'__pycache__', '部署记录'}

DOC_EXTS = {'.txt', '.md', '.pdf', '.doc', '.docx'}
FONT_EXTS = {'.ttf', '.otf', '.ttc'}
CERT_EXTS = {'.cer', '.crt', '.pem', '.der'}
SCRIPT_PATCH_EXTS = {'.sh', '.ini', '.conf', '.rules', '.so'}
ARCHIVE_EXTS = {'.tar.gz', '.tgz', '.tar.xz', '.tar.bz2', '.zip', '.rpm', '.appimage', '.run'}


def run_cmd(cmd: list[str]) -> str:
    try:
        out = subprocess.check_output(cmd, stderr=subprocess.DEVNULL, timeout=15)
        return out.decode(errors='replace').strip()
    except Exception:
        return ''


def load_host_packages() -> dict[str, str]:
    out = run_cmd(['dpkg-query', '-W', '-f=${Package}\t${db:Status-Status}\t${Version}\n'])
    pkgs: dict[str, str] = {}
    for line in out.splitlines():
        parts = line.split('\t')
        if len(parts) == 3 and parts[1] == 'installed':
            pkgs[parts[0]] = parts[2]
    return pkgs


def load_kare_packages() -> dict[str, list[tuple[str, str]]]:
    out = run_cmd(['kare', '-l'])
    pkgs: dict[str, list[tuple[str, str]]] = {}
    for line in out.splitlines():
        clean = re.sub(r'\x1b\[[0-9;]*m', '', line).strip()
        if not clean or clean.startswith(('软件包名', '===')):
            continue
        cols = clean.replace('|', ' ').split()
        if len(cols) >= 3:
            name, ver, env = cols[0], cols[1], cols[2]
            pkgs.setdefault(name, []).append((ver, env))
    return pkgs


def inspect_deb(path: Path, host_pkgs: dict[str, str], kare_pkgs: dict[str, list[tuple[str, str]]]) -> dict:
    raw = run_cmd(['dpkg-deb', '-f', str(path), 'Package', 'Version', 'Architecture', 'Description'])
    info: dict[str, str] = {}
    for line in raw.splitlines():
        if ':' in line and not line.startswith((' ', '\t')):
            k, v = line.split(':', 1)
            info[k.strip()] = v.strip()

    pkg = info.get('Package', '')
    ver = info.get('Version', '')
    arch = info.get('Architecture', '')
    desc = info.get('Description', '')

    statuses = []
    if pkg and pkg in host_pkgs:
        statuses.append(f'宿主已装 {host_pkgs[pkg]}')
    if pkg and pkg in kare_pkgs:
        kare_str = ', '.join(f'{v}@{e}' for v, e in kare_pkgs[pkg])
        statuses.append(f'KARE已装 {kare_str}')
    if not statuses:
        statuses.append('未安装')

    return {
        'package': pkg,
        'version': ver,
        'architecture': arch,
        'description': desc,
        'installed_status': ' | '.join(statuses),
    }


def is_kylin_ai_txt(path: Path) -> bool:
    if path.suffix.lower() != '.txt' or path.stat().st_size > 512 * 1024:
        return False
    raw = path.read_bytes()
    for enc in ('utf-8-sig', 'gb18030', 'utf-16'):
        try:
            text = raw.decode(enc)
            return all(k in text for k in ('提供商名称', '模型名称', 'API'))
        except UnicodeError:
            continue
    return False


def should_skip_dir(dir_path: Path, rel_path: Path, excludes: set[str]) -> bool:
    name = dir_path.name
    if name.startswith('.') or name in DEFAULT_SKIP_DIRS:
        return True
    if dir_path.resolve() == SKILL_ROOT:
        return True
    if (dir_path / 'SKILL.md').is_file():
        return True
    rel_posix = rel_path.as_posix()
    if name in excludes or rel_posix in excludes:
        return True
    return False


def scan_directory(root: Path, excludes: set[str]) -> dict:
    host_pkgs = load_host_packages()
    kare_pkgs = load_kare_packages()

    categories: dict[str, list[dict]] = {
        'docs': [],
        'debs': [],
        'fonts': [],
        'certs': [],
        'scripts_patches': [],
        'archives_other': [],
    }
    skipped_dirs: list[str] = []
    ai_txts: list[str] = []

    for cur_root, dirnames, filenames in os.walk(root):
        cur_path = Path(cur_root)
        kept = []
        for d in sorted(dirnames):
            dp = cur_path / d
            rel_d = dp.relative_to(root)
            if should_skip_dir(dp, rel_d, excludes):
                skipped_dirs.append(rel_d.as_posix())
            else:
                kept.append(d)
        dirnames[:] = kept

        for fn in sorted(filenames):
            if fn.startswith('.'):
                continue
            fp = cur_path / fn
            if not fp.is_file():
                continue
            rel = fp.relative_to(root).as_posix()
            lower = fn.lower()
            ext = fp.suffix.lower()

            if ext == '.deb':
                meta = inspect_deb(fp, host_pkgs, kare_pkgs)
                meta['rel_path'] = rel
                categories['debs'].append(meta)
            elif ext in DOC_EXTS:
                categories['docs'].append({'rel_path': rel, 'size': fp.stat().st_size})
                if is_kylin_ai_txt(fp):
                    ai_txts.append(rel)
            elif ext in FONT_EXTS:
                categories['fonts'].append({'rel_path': rel, 'size': fp.stat().st_size})
            elif ext in CERT_EXTS:
                categories['certs'].append({'rel_path': rel, 'size': fp.stat().st_size})
            elif ext in SCRIPT_PATCH_EXTS or '.so.' in lower:
                categories['scripts_patches'].append({'rel_path': rel, 'size': fp.stat().st_size})
            elif any(lower.endswith(a) for a in ARCHIVE_EXTS):
                categories['archives_other'].append({'rel_path': rel, 'size': fp.stat().st_size})

    for k in categories:
        categories[k].sort(key=lambda x: x['rel_path'])

    # 命中已知专项提示（仅辅助提醒，不替代说明文档）
    hints: list[str] = []
    pkg_names = {d['package'] for d in categories['debs'] if d['package']}
    if 'qaxbrowser-safe-stable' in pkg_names:
        hints.append('检测到 qaxbrowser-safe-stable：若宿主机已装旧版，需先卸载再走 KARE 安装')
    if {'djseal', 'vctkclienthost', 'pnxclienthost'} & pkg_names:
        hints.append('检测到签章组件 (djseal/vctkclienthost/pnxclienthost)：需严格按 djseal -> vctkclienthost -> pnxclienthost 顺序走 KARE 并执行 setup_seal_kare.sh')
    if 'com.qianxin.webcheck' in pkg_names:
        hints.append('检测到 com.qianxin.webcheck（保密检查工具）：维护模式安装前先 killall SystemTool，冲突时清理 info 后 --force-overwrite')
    if 'wpasupplicant' in pkg_names or categories['certs']:
        hints.append('检测到 WiFi 补丁或 CA 证书：需在维护模式运行 setup_wifi_maint.sh')
    if categories['fonts']:
        hints.append(f'检测到 {len(categories["fonts"])} 个字体文件：需在维护模式运行 setup_fonts_maint.sh')
    if ai_txts:
        hints.append(f'检测到麒灵 AI 配置文本 ({", ".join(ai_txts)})：可在用户模式运行 setup_kylin_ai.py')

    return {
        'root': str(root),
        'skipped_dirs': sorted(skipped_dirs),
        'categories': categories,
        'hints': hints,
    }


def print_report(data: dict) -> None:
    cats = data['categories']
    print(f"扫描根目录: {data['root']}")
    if data['skipped_dirs']:
        print(f"已自动排除目录: {', '.join(data['skipped_dirs'])}")

    print(f"\n[说明文档] ({len(cats['docs'])} 份)")
    for item in cats['docs']:
        print(f"  - {item['rel_path']}")

    print(f"\n[DEB 软件包] ({len(cats['debs'])} 个)")
    for d in cats['debs']:
        print(
            f"  - {d['rel_path']} | 包名: {d['package'] or '?'} | 版本: {d['version'] or '?'} "
            f"| 架构: {d['architecture'] or '?'} | 本机状态: {d['installed_status']}"
        )

    print(f"\n[字体文件] ({len(cats['fonts'])} 个)")
    for item in cats['fonts']:
        print(f"  - {item['rel_path']}")

    print(f"\n[证书文件] ({len(cats['certs'])} 个)")
    for item in cats['certs']:
        print(f"  - {item['rel_path']}")

    print(f"\n[脚本与补丁文件] ({len(cats['scripts_patches'])} 个)")
    for item in cats['scripts_patches']:
        print(f"  - {item['rel_path']}")

    print(f"\n[其他归档/安装包] ({len(cats['archives_other'])} 个)")
    for item in cats['archives_other']:
        print(f"  - {item['rel_path']}")

    if data['hints']:
        print("\n[命中已知专项提示]")
        for h in data['hints']:
            print(f"  * {h}")


def main() -> int:
    ap = argparse.ArgumentParser(description='通用材料目录递归扫描器')
    ap.add_argument('material_dir', type=Path, help='安装材料根目录')
    ap.add_argument('--exclude', action='append', default=[], help='额外排除的目录名或相对路径（可多次传入）')
    ap.add_argument('--json', action='store_true', help='以 JSON 格式输出')
    args = ap.parse_args()

    if not args.material_dir.is_dir():
        print(f'[错误] 目录不存在: {args.material_dir}', file=sys.stderr)
        return 1

    root = args.material_dir.resolve()
    data = scan_directory(root, set(args.exclude))
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print_report(data)
    return 0


if __name__ == '__main__':
    sys.exit(main())
