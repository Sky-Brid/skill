#!/usr/bin/env bash
set -euo pipefail

# 用户模式 KARE 安装封装脚本：规避中文/桌面路径报错、校验宿主同名包冲突与架构，并回读 kare -l 核验
usage() {
    echo "用法: sudo bash $0 <KARE_ENV> <DEB_PATH> [--allow-host-coexist] [--force]"
    exit 1
}

if [[ $# -lt 2 ]]; then
    usage
fi

KARE_ENV="$1"
DEB_PATH="$2"
shift 2

ALLOW_COEXIST=0
FORCE_MODE=0
while [[ $# -gt 0 ]]; do
    case "$1" in
        --allow-host-coexist) ALLOW_COEXIST=1; shift ;;
        --force) FORCE_MODE=1; shift ;;
        *) usage ;;
    esac
done

if [[ "$EUID" -ne 0 ]]; then
    echo "[错误] 请使用 root/sudo 权限运行本脚本。" >&2
    exit 1
fi

if [[ ! -f "$DEB_PATH" ]]; then
    echo "[错误] DEB 文件不存在: $DEB_PATH" >&2
    exit 1
fi

if [[ "$FORCE_MODE" != "--force" ]]; then
    MM_STATE="$(mm-cli -s 2>&1 || true)"
    if [[ "$MM_STATE" != *"Normal Mode"* ]]; then
        echo "[错误] 当前不处于用户模式 (mm-cli -s 输出: $MM_STATE)。KARE 安装必须在 Normal Mode 执行。" >&2
        exit 1
    fi
fi

# 校验 KARE 环境存在
ENV_LIST="$(kare -E 2>&1 || true)"
if ! echo "$ENV_LIST" | grep -qw "$KARE_ENV"; then
    echo "[错误] 未在 kare -E 中找到环境 '$KARE_ENV'。可用环境如下：" >&2
    echo "$ENV_LIST" >&2
    exit 1
fi

# 读取包元数据并校验架构（通过 dpkg --print-architecture 动态比对）
PKG_NAME="$(dpkg-deb -f "$DEB_PATH" Package)"
PKG_VER="$(dpkg-deb -f "$DEB_PATH" Version)"
PKG_ARCH="$(dpkg-deb -f "$DEB_PATH" Architecture)"
HOST_DPKG_ARCH="$(dpkg --print-architecture)"

if [[ -z "$PKG_NAME" || -z "$PKG_VER" ]]; then
    echo "[错误] 无法读取 DEB 包元数据: $DEB_PATH" >&2
    exit 1
fi

if [[ "$PKG_ARCH" != "$HOST_DPKG_ARCH" && "$PKG_ARCH" != "all" ]]; then
    echo "[错误] 架构不兼容: 本机 $HOST_DPKG_ARCH，安装包 $PKG_NAME 为 $PKG_ARCH。" >&2
    exit 1
fi

# 通用宿主机同名旧版冲突门禁（防止宿主与 KARE 并存冲突）
if [[ "$ALLOW_COEXIST" -eq 0 ]]; then
    HOST_STATUS="$(dpkg-query -W -f='${db:Status-Status} ${Version}\n' "$PKG_NAME" 2>/dev/null || true)"
    if [[ "$HOST_STATUS" == installed* ]]; then
        echo "[阻塞] 宿主机已安装同名旧包 $PKG_NAME ($HOST_STATUS)！" >&2
        echo "请先执行 sudo dpkg -r $PKG_NAME 卸载宿主机旧版（或传入 --allow-host-coexist 允许共存）；" >&2
        echo "若用户模式因只读文件系统无法卸载，请将该包延后至阶段二（维护模式）卸载、阶段三回到用户模式后再安装！" >&2
        exit 2
    fi
fi

# 规避 KARE 对中文/桌面路径报 dpkg-deb 读取失败的坑：复制到 /tmp 纯 ASCII 路径
SAFE_NAME="$(echo "$PKG_NAME" | tr -cd 'A-Za-z0-9._-')"
STAGE_DEB="/tmp/kare_stage_${SAFE_NAME}_$$.deb"
cleanup() {
    rm -f "$STAGE_DEB"
}
trap cleanup EXIT

cp -f "$DEB_PATH" "$STAGE_DEB"
chmod 644 "$STAGE_DEB"

echo "正在使用 KARE ($KARE_ENV) 安装: $PKG_NAME ($PKG_VER) ..."
kare -e "$KARE_ENV" -i "$STAGE_DEB"

echo "正在回读 kare -l 核验安装结果..."
KARE_AFTER="$(kare -l 2>&1 || true)"
MATCH_LINE="$(echo "$KARE_AFTER" | awk -v p="$PKG_NAME" -v e="$KARE_ENV" '$1 == p && $NF == e {print $0}')"
if [[ -z "$MATCH_LINE" ]]; then
    echo "[错误] kare -l 中未检出 $PKG_NAME (环境: $KARE_ENV)，安装未通过核验！" >&2
    exit 1
fi

echo "[核验通过] $MATCH_LINE"
