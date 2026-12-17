#!/usr/bin/env bash
set -euo pipefail

# 用户模式通用脚本：自动递归定位或按参数接收签章补丁文件，在 djseal 容器内注入配置并在宿主机配置 udev 规则
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

usage() {
    echo "用法: bash $0 <材料目录> [--lib <so>] [--ini <plugin.ini>] [--config-sh <config.sh>] [--vctk-sh <vctkdisabled.sh>] [--host-udev-only]"
    exit 1
}

if [[ $# -lt 1 ]]; then
    usage
fi

MATERIAL_DIR="$1"
shift

LIB_FILE=""
INI_FILE=""
CFG_SCRIPT=""
VCTK_SCRIPT=""
HOST_ONLY=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --lib) LIB_FILE="${2:-}"; shift 2 ;;
        --ini) INI_FILE="${2:-}"; shift 2 ;;
        --config-sh) CFG_SCRIPT="${2:-}"; shift 2 ;;
        --vctk-sh) VCTK_SCRIPT="${2:-}"; shift 2 ;;
        --host-udev-only) HOST_ONLY=1; shift ;;
        *) usage ;;
    esac
done

if [[ ! -d "$MATERIAL_DIR" ]]; then
    echo "[错误] 材料目录不存在: $MATERIAL_DIR" >&2
    exit 1
fi
MATERIAL_DIR="$(cd "$MATERIAL_DIR" && pwd)"

MM_STATE="$(mm-cli -s 2>&1 || true)"
if [[ "$MM_STATE" != *"Normal Mode"* ]]; then
    echo "[错误] 当前不处于用户模式 (mm-cli -s 输出: $MM_STATE)。签章 KARE 配置必须在 Normal Mode 执行。" >&2
    exit 1
fi

apply_host_udev() {
    echo "--- 配置宿主机 ePass USB Key udev 规则 ---"
    sudo tee /etc/udev/rules.d/epass_token-1.rules >/dev/null <<'EOF'
SUBSYSTEM=="usb", ATTR{idVendor}=="096e", MODE="0666"
EOF
    sudo tee /etc/udev/rules.d/epass_token-2.rules >/dev/null <<'EOF'
BUS=="usb", SYSFS{idVendor}=="096e", MODE="0666"
EOF
    sudo chmod 644 /etc/udev/rules.d/epass_token-1.rules /etc/udev/rules.d/epass_token-2.rules
    sudo udevadm control --reload-rules
    sudo udevadm trigger || true
    ls -l /etc/udev/rules.d/epass_token-*.rules
    echo "[完成] 宿主机 USB Key 规则已部署，请重新插拔 USB Key 后实测签章与验签。"
}

if [[ "$HOST_ONLY" -eq 1 ]]; then
    apply_host_udev
    exit 0
fi

# 递归自动定位缺失参数
eval "$(python3 -B - "$MATERIAL_DIR" "$SKILL_ROOT" "$LIB_FILE" "$INI_FILE" "$CFG_SCRIPT" "$VCTK_SCRIPT" <<'PY'
import os, shlex, sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
skill_root = Path(sys.argv[2]).resolve()
lib_arg, ini_arg, cfg_arg, vctk_arg = sys.argv[3:7]
skip_dirs = {'__pycache__', '部署记录'}

libs, inis, cfgs, vctks = [], [], [], []
for cur_root, dirnames, filenames in os.walk(root):
    cp = Path(cur_root)
    dirnames[:] = [
        d for d in sorted(dirnames)
        if not d.startswith('.') and d not in skip_dirs and (cp / d).resolve() != skill_root and not ((cp / d) / 'SKILL.md').is_file()
    ]
    for fn in sorted(filenames):
        fp = cp / fn
        if not fp.is_file():
            continue
        if fn.startswith('libes_3000gm.so'):
            libs.append(str(fp))
        elif fn == 'plugin.ini':
            inis.append(str(fp))
        elif fn == 'config.sh':
            cfgs.append(str(fp))
        elif fn == 'vctkdisabled.sh':
            vctks.append(str(fp))

def pick(explicit, candidates, label):
    if explicit:
        return explicit
    if len(candidates) == 1:
        return candidates[0]
    if len(candidates) > 1:
        print(f'echo {shlex.quote("[错误] 发现多个 " + label + "，请通过参数显式指定: " + ", ".join(candidates))} >&2; exit 1')
        sys.exit(0)
    return ''

out_lib = pick(lib_arg, libs, 'libes_3000gm.so*')
out_ini = pick(ini_arg, inis, 'plugin.ini')
out_cfg = pick(cfg_arg, cfgs, 'config.sh')
out_vctk = pick(vctk_arg, vctks, 'vctkdisabled.sh')

print(f'LIB_FILE={shlex.quote(out_lib)}')
print(f'INI_FILE={shlex.quote(out_ini)}')
print(f'CFG_SCRIPT={shlex.quote(out_cfg)}')
print(f'VCTK_SCRIPT={shlex.quote(out_vctk)}')
PY
)"

for f in "$LIB_FILE" "$INI_FILE" "$CFG_SCRIPT" "$VCTK_SCRIPT"; do
    if [[ -z "$f" || ! -f "$f" ]]; then
        echo "[错误] 缺少签章补丁文件（请检查目录或通过 --lib/--ini/--config-sh/--vctk-sh 指定）: ${f:-未找到}" >&2
        exit 1
    fi
done

LIB_BASE="$(basename "$LIB_FILE")"

# 校验 KARE 中三个签章组件是否均已安装
KARE_LIST="$(kare -l 2>&1 || true)"
for pkg in djseal vctkclienthost pnxclienthost; do
    if ! echo "$KARE_LIST" | grep -qw "$pkg"; then
        echo "[错误] KARE 中未检测到 $pkg。请先按 djseal -> vctkclienthost -> pnxclienthost 顺序安装后再运行本脚本。" >&2
        exit 1
    fi
done

HOST_NS="$(readlink /proc/self/ns/mnt)"
LIB_SHA="$(sha256sum "$LIB_FILE" | awk '{print $1}')"
INI_SHA="$(sha256sum "$INI_FILE" | awk '{print $1}')"
MARKER="SEAL_CONTAINER_OK_$(date +%s)_$$"

TMP_RUN="$(mktemp "$MATERIAL_DIR/.seal_container_XXXXXX.sh")"
cleanup() {
    rm -f "$TMP_RUN"
}
trap cleanup EXIT

cat > "$TMP_RUN" <<EOF
#!/usr/bin/env bash
set -e
CUR_NS="\$(readlink /proc/self/ns/mnt || true)"
if [[ -z "\$CUR_NS" || "\$CUR_NS" == "$HOST_NS" ]]; then
    echo "[错误] 容器挂载命名空间与宿主机相同(\$CUR_NS)，中止写入以防污染宿主机！" >&2
    exit 1
fi

cp -f "$LIB_FILE" "/lib/$LIB_BASE"
chmod 644 "/lib/$LIB_BASE"

if [[ "\$(readlink -f /usr/lib)" != "\$(readlink -f /lib)" ]]; then
    cp -f "$LIB_FILE" "/usr/lib/$LIB_BASE"
    chmod 644 "/usr/lib/$LIB_BASE"
fi

bash "$CFG_SCRIPT" || true

if [[ "\$(cat /proc/1/comm 2>/dev/null || true)" == "systemd" ]]; then
    systemctl stop VCTKClientHost.service || true
    systemctl disable VCTKClientHost.service || true
else
    echo "[提示] 当前容器 PID 1 非 systemd，已跳过 systemctl 停用 VCTKClientHost.service。"
fi

mkdir -p /var/dianju
cp -f "$INI_FILE" /var/dianju/plugin.ini
chmod 644 /var/dianju/plugin.ini

ACT_LIB="\$(sha256sum "/lib/$LIB_BASE" | awk '{print \$1}')"
ACT_INI="\$(sha256sum /var/dianju/plugin.ini | awk '{print \$1}')"
if [[ "\$ACT_LIB" != "$LIB_SHA" || "\$ACT_INI" != "$INI_SHA" ]]; then
    echo "[错误] 容器内文件 SHA-256 校验失败！" >&2
    exit 1
fi
echo "$MARKER"
EOF
chmod 755 "$TMP_RUN"

echo "正在通过 kare inspect djseal 执行容器内签章补丁注入..."
INSPECT_OUT=""
set +e
INSPECT_OUT="$(printf 'bash "%s"\nexit\n' "$TMP_RUN" | timeout 90 sudo kare inspect djseal 2>&1)"
RC=$?
set -e

echo "$INSPECT_OUT"

if echo "$INSPECT_OUT" | grep -qF "$MARKER"; then
    echo "[成功] 容器内签章库与 plugin.ini 已验证写入成功。"
    apply_host_udev
else
    echo ""
    echo "=========================================="
    echo "[提示] kare inspect djseal 未通过非交互管道完成 (exit=$RC)，需要交互式终端执行："
    echo "请在用户终端依次运行以下命令："
    echo "  1) sudo kare inspect djseal"
    echo "  2) 在容器内依次执行："
    echo "     cp \"$LIB_FILE\" /lib/ && cp \"$LIB_FILE\" /usr/lib/"
    echo "     bash \"$CFG_SCRIPT\""
    echo "     bash \"$VCTK_SCRIPT\" || true"
    echo "     mkdir -p /var/dianju && cp \"$INI_FILE\" /var/dianju/"
    echo "     exit"
    echo "  3) 退出容器后在宿主机执行："
    echo "     bash \"$0\" \"$MATERIAL_DIR\" --host-udev-only"
    echo "=========================================="
    exit 3
fi
