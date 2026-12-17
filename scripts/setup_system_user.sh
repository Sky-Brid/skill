#!/usr/bin/env bash
set -euo pipefail

# 用户模式桌面与用户配置脚本：UKUI 200%缩放、账户显示昵称、清理 WPS 最近文档记录
usage() {
    cat <<EOF
用法:
  bash $0 scale [--force]          设置 UKUI 200% 缩放（默认仅在 D3000 硬件执行）
  bash $0 nickname "<真实姓名>"     修改当前用户显示昵称（不改登录名）
  bash $0 clean-wps-history        清理当前用户 WPS 本地最近文件记录（先备份）
EOF
    exit 1
}

if [[ $# -lt 1 ]]; then
    usage
fi

SUBCMD="$1"
shift

case "$SUBCMD" in
    scale)
        FORCE="${1:-}"
        D3000_FOUND=0
        for f in /sys/class/dmi/id/product_name /proc/device-tree/model /proc/cpuinfo; do
            if [[ -r "$f" ]] && grep -qiE 'D[- ]?3000\b' "$f" 2>/dev/null; then
                D3000_FOUND=1
                break
            fi
        done
        if [[ "$D3000_FOUND" -eq 0 && "$FORCE" != "--force" ]]; then
            echo "[错误] 未检测到 D3000 硬件。如确需设置 200% 缩放，请加 --force 参数。" >&2
            exit 1
        fi
        gsettings set org.ukui.SettingsDaemon.plugins.xsettings scaling-factor 2.0
        gsettings set org.ukui.session gdk-scale 2
        gsettings set org.ukui.session qt-scale-factor 2
        echo "缩放回读结果："
        echo "  scaling-factor: $(gsettings get org.ukui.SettingsDaemon.plugins.xsettings scaling-factor)"
        echo "  gdk-scale:      $(gsettings get org.ukui.session gdk-scale)"
        echo "  qt-scale-factor:$(gsettings get org.ukui.session qt-scale-factor)"
        echo "[完成] 200% 缩放已设置，部分应用需重新登录后生效。"
        ;;

    nickname)
        NAME="${1:-}"
        if [[ -z "$NAME" || "$NAME" =~ [:/\\] ]]; then
            echo "[错误] 请提供合法的用户姓名（非空且不含 : / \\）。" >&2
            exit 1
        fi
        UID_NUM="$(id -u)"
        busctl --system call org.freedesktop.Accounts \
            "/org/freedesktop/Accounts/User${UID_NUM}" \
            org.freedesktop.Accounts.User SetRealName s "$NAME"
        READBACK="$(busctl --system get-property org.freedesktop.Accounts \
            "/org/freedesktop/Accounts/User${UID_NUM}" \
            org.freedesktop.Accounts.User RealName)"
        echo "[完成] 当前账户显示名回读: $READBACK"
        ;;

    clean-wps-history)
        for proc in wps et wpp wpspdf wpscloudsvr wpsoffice; do
            if pgrep -u "$(id -u)" -x "$proc" >/dev/null 2>&1; then
                echo "[错误] 检测到 WPS 进程 ($proc) 正在运行，请先完全退出 WPS 后重试。" >&2
                exit 1
            fi
        done

        CONF_DIR="$HOME/.config/Kingsoft"
        BAK_DIR="$HOME/.local/state/kylin-v11-deploy/wps-backup-$(date +%Y%m%d-%H%M%S)"
        if [[ ! -d "$CONF_DIR" ]]; then
            echo "[跳过] 未找到 $CONF_DIR，无需清理。"
            exit 0
        fi

        python3 - "$CONF_DIR" "$BAK_DIR" <<'PY'
import re, shutil, sys
from pathlib import Path

conf_dir = Path(sys.argv[1])
bak_dir = Path(sys.argv[2])
targets = ['Office.conf', 'wps.conf', 'et.conf', 'wpp.conf', 'wpspdf.conf']
sec_re = re.compile(rb'^\[(?:RecentFiles?|RecentFileList|RecentDocuments|FileMRU|MRU)\]\s*$', re.I)
key_re = re.compile(rb'^(?:RecentFiles?|RecentFileList|RecentDocuments|FileMRU|MRU)\\(?:file|item|path|size|[0-9])[^=]*=', re.I)

cleaned_files = 0
for name in targets:
    p = conf_dir / name
    if not p.is_file() or p.is_symlink():
        continue
    raw = p.read_bytes()
    if b'\0' in raw:
        continue
    out = []
    in_hist = False
    removed = 0
    for line in raw.splitlines(keepends=True):
        stripped = line.lstrip()
        if stripped.startswith(b'['):
            in_hist = bool(sec_re.match(line.strip()))
        if in_hist or key_re.match(line):
            removed += 1
        else:
            out.append(line)
    if removed:
        bak_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, bak_dir / name)
        p.write_bytes(b''.join(out))
        cleaned_files += 1
        print(f"已清理 {p} 中 {removed} 行最近记录（原文件已备份至 {bak_dir / name}）")

if cleaned_files == 0:
    print("未发现需要清理的 WPS 本地最近文件记录。")
PY
        ;;

    *)
        usage
        ;;
esac
