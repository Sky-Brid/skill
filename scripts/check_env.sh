#!/usr/bin/env bash
set -euo pipefail

# 通用只读环境巡检脚本：输出系统模式、安全策略、KARE 环境及动态扫描全量材料
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MATERIAL_DIR="${1:-$(pwd)}"
if [[ $# -ge 1 ]]; then
    shift
fi

if [[ ! -d "$MATERIAL_DIR" ]]; then
    echo "[错误] 材料目录不存在: $MATERIAL_DIR" >&2
    exit 1
fi
MATERIAL_DIR="$(cd "$MATERIAL_DIR" && pwd)"

echo "=========================================="
echo "麒麟 V11 初始化安装 - 通用只读环境巡检"
echo "=========================================="
echo "材料目录: $MATERIAL_DIR"
echo "当前用户: $(id -un) (UID=$(id -u))"
echo "主机名: $(hostname 2>/dev/null || echo '未知')"
echo "架构: $(uname -m)"

if [[ -f /etc/os-release ]]; then
    # shellcheck disable=SC1091
    source /etc/os-release || true
    echo "系统版本: ${PRETTY_NAME:-${NAME:-未知}} (${VERSION_ID:-})"
fi

D3000_DETECTED="否"
for f in /sys/class/dmi/id/product_name /proc/device-tree/model /proc/cpuinfo; do
    if [[ -r "$f" ]] && grep -qiE 'D[- ]?3000\b' "$f" 2>/dev/null; then
        D3000_DETECTED="是 ($f)"
        break
    fi
done
echo "D3000 硬件识别: $D3000_DETECTED"

echo ""
echo "--- 1. 系统运行模式 (mm-cli -s) ---"
if command -v mm-cli >/dev/null 2>&1; then
    mm-cli -s 2>&1 || true
else
    echo "[警告] 未找到 mm-cli 命令"
fi

echo ""
echo "--- 2. 安全中心状态 (kysec_policy status) ---"
if command -v kysec_policy >/dev/null 2>&1; then
    if [[ "$EUID" -eq 0 ]]; then
        kysec_policy status 2>&1 || true
    else
        echo "[提示] 非 root 权限，请使用 sudo kysec_policy status 查看完整状态"
        kysec_policy status 2>&1 || true
    fi
else
    echo "[警告] 未找到 kysec_policy 命令"
fi

echo ""
echo "--- 3. KARE 兼容环境 ---"
if command -v kare >/dev/null 2>&1; then
    echo "[kare -E 可用环境]"
    kare -E 2>&1 || true
    echo "[kare -l 已安装软件]"
    kare -l 2>&1 || true
else
    echo "[警告] 未找到 kare 命令"
fi

echo ""
echo "--- 4. 宿主机包库与旧版奇安信浏览器检测 ---"
if command -v dpkg-query >/dev/null 2>&1; then
    QAX_OUT="$(dpkg-query -W -f='${Package}\t${db:Status-Status}\t${Version}\n' 'qaxbrowser*' 2>/dev/null || true)"
    if [[ -n "$QAX_OUT" ]]; then
        echo "检测到宿主机奇安信浏览器包:"
        echo "$QAX_OUT"
    else
        echo "宿主机未安装 qaxbrowser* 包"
    fi
    AUDIT_OUT="$(dpkg --audit 2>&1 || true)"
    if [[ -n "$AUDIT_OUT" ]]; then
        echo "[警告] dpkg --audit 发现异常:"
        echo "$AUDIT_OUT"
    else
        echo "dpkg --audit 正常（无异常包）"
    fi
fi

echo ""
echo "--- 5. 动态材料扫描与已装版本比对 ---"
python3 -B "$SCRIPT_DIR/scan_materials.py" "$MATERIAL_DIR" "$@"

echo ""
echo "--- 6. 断点续传进度文件检查 ---"
PROGRESS_FILE="$MATERIAL_DIR/部署记录/已完成.md"
if [[ -f "$PROGRESS_FILE" ]]; then
    echo "[已存在] 发现断点记录: $PROGRESS_FILE"
else
    echo "[未创建] 尚未生成 $PROGRESS_FILE（首次部署需先创建）"
fi
echo "=========================================="
