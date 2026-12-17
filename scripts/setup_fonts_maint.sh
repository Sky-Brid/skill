#!/usr/bin/env bash
set -euo pipefail

# 维护模式通用脚本：递归发现材料目录或字体目录下全部 .ttf/.otf/.ttc 字体并安装刷新缓存
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

usage() {
    echo "用法: sudo bash $0 <材料目录或字体目录> [--dest <目标目录>] [--exclude DIR ...] [--force]"
    exit 1
}

if [[ $# -lt 1 ]]; then
    usage
fi

SOURCE_DIR="$1"
shift

DEST_DIR="/usr/share/fonts/truetype/kylin-init-fonts"
FORCE_MODE=0
EXCLUDES=()

while [[ $# -gt 0 ]]; do
    case "$1" in
        --dest)
            DEST_DIR="${2:-}"
            [[ -n "$DEST_DIR" ]] || usage
            shift 2
            ;;
        --exclude)
            [[ -n "${2:-}" ]] || usage
            EXCLUDES+=("$2")
            shift 2
            ;;
        --force)
            FORCE_MODE=1
            shift
            ;;
        *)
            usage
            ;;
    esac
done

if [[ "$EUID" -ne 0 ]]; then
    echo "[错误] 请使用 root/sudo 权限运行本脚本。" >&2
    exit 1
fi

if [[ ! -d "$SOURCE_DIR" ]]; then
    echo "[错误] 目录不存在: $SOURCE_DIR" >&2
    exit 1
fi
SOURCE_DIR="$(cd "$SOURCE_DIR" && pwd)"

if [[ "$FORCE_MODE" -eq 0 ]]; then
    MM_STATE="$(mm-cli -s 2>&1 || true)"
    if [[ "$MM_STATE" != *"Maintain Mode"* ]]; then
        echo "[错误] 当前系统不处于维护模式 (mm-cli -s 输出: $MM_STATE)。" >&2
        echo "请先让用户执行 sudo mm-cli -o 并重启进入 Maintain Mode 后再运行。" >&2
        exit 1
    fi
fi

EXCLUDES_STR=""
if [[ ${#EXCLUDES[@]} -gt 0 ]]; then
    EXCLUDES_STR="$(printf '%s\n' "${EXCLUDES[@]}")"
fi

mapfile -t FONT_LIST < <(python3 -B - "$SOURCE_DIR" "$SKILL_ROOT" "$EXCLUDES_STR" <<'PY'
import os, sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
skill_root = Path(sys.argv[2]).resolve()
excludes = {x.strip() for x in sys.argv[3].splitlines() if x.strip()}
skip_dirs = {'__pycache__', '部署记录'}
exts = {'.ttf', '.otf', '.ttc'}

found = []
for cur_root, dirnames, filenames in os.walk(root):
    cp = Path(cur_root)
    kept = []
    for d in sorted(dirnames):
        dp = cp / d
        rel = dp.relative_to(root).as_posix()
        if d.startswith('.') or d in skip_dirs or dp.resolve() == skill_root or (dp / 'SKILL.md').is_file() or d in excludes or rel in excludes:
            continue
        kept.append(d)
    dirnames[:] = kept
    for fn in sorted(filenames):
        if fn.startswith('.'):
            continue
        fp = cp / fn
        if fp.is_file() and fp.suffix.lower() in exts:
            found.append(str(fp))

for item in found:
    print(item)
PY
)

if [[ "${#FONT_LIST[@]}" -eq 0 ]]; then
    echo "[跳过] 未在 $SOURCE_DIR 中递归发现任何 .ttf/.otf/.ttc 字体文件。"
    exit 0
fi

mkdir -p "$DEST_DIR"
chmod 755 "$DEST_DIR"

declare -A SEEN_NAMES=()
COPIED=0
for font in "${FONT_LIST[@]}"; do
    base="$(basename "$font")"
    if [[ -n "${SEEN_NAMES[$base]:-}" ]]; then
        echo "[警告] 发现同名字体文件，后者将覆盖前者: $base ($font)" >&2
    fi
    SEEN_NAMES["$base"]="$font"
    cp -f "$font" "$DEST_DIR/$base"
    chmod 644 "$DEST_DIR/$base"
    echo "  已复制: $font -> $DEST_DIR/$base"
    COPIED=$((COPIED + 1))
done

echo "共安装 $COPIED 个字体文件到 $DEST_DIR，正在刷新字体缓存..."
fc-cache -fv "$DEST_DIR"

MATCHED="$(fc-list | grep -c "$DEST_DIR" || true)"
echo "字体缓存校验：fc-list 已识别 $MATCHED 条目来自 $DEST_DIR。"
if [[ "$MATCHED" -eq 0 ]]; then
    echo "[警告] fc-list 未检索到新字体，请人工检查字体文件。" >&2
    exit 1
fi
echo "[完成] 系统字体安装与缓存刷新成功。"
