#!/usr/bin/env bash
set -euo pipefail

# 维护模式通用 DPKG 安装封装脚本：串行锁检查、动态架构比对、通用冲突清理与 dpkg-query/audit 核验
usage() {
    echo "用法: sudo bash $0 <DEB_PATH> [--pre-kill <进程名>]... [--clean-info <包名前缀>]... [--force-overwrite] [--force]"
    exit 1
}

if [[ $# -lt 1 ]]; then
    usage
fi

DEB_PATH="$1"
shift

FORCE_OVERWRITE=0
FORCE_MODE=0
PRE_KILL_PROCS=()
CLEAN_INFO_PREFIXES=()

while [[ $# -gt 0 ]]; do
    case "$1" in
        --pre-kill)
            [[ -n "${2:-}" ]] || usage
            PRE_KILL_PROCS+=("$2")
            shift 2
            ;;
        --clean-info)
            [[ -n "${2:-}" ]] || usage
            if [[ ! "$2" =~ ^[a-zA-Z0-9.+_-]+$ ]]; then
                echo "[错误] 非法的包名前缀: $2" >&2
                exit 1
            fi
            CLEAN_INFO_PREFIXES+=("$2")
            shift 2
            ;;
        --force-overwrite) FORCE_OVERWRITE=1; shift ;;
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

if [[ "$FORCE_MODE" -eq 0 ]]; then
    MM_STATE="$(mm-cli -s 2>&1 || true)"
    if [[ "$MM_STATE" != *"Maintain Mode"* ]]; then
        echo "[错误] 当前不处于维护模式 (mm-cli -s 输出: $MM_STATE)。dpkg 安装必须在 Maintain Mode 执行。" >&2
        exit 1
    fi
fi

# 检查 dpkg 锁，严禁并行执行多个 dpkg -i
python3 -B - <<'PY'
import fcntl, sys
from pathlib import Path

for lock_path in (Path('/var/lib/dpkg/lock-frontend'), Path('/var/lib/dpkg/lock')):
    if lock_path.exists():
        try:
            with lock_path.open('r+b') as f:
                fcntl.lockf(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print(f'[错误] {lock_path} 正被其他安装进程占用！严禁并行执行 dpkg -i，请等待上一安装任务结束。', file=sys.stderr)
            sys.exit(1)
PY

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

for proc in "${PRE_KILL_PROCS[@]}"; do
    echo "[预处理] 尝试停止进程: $proc"
    killall "$proc" 2>/dev/null || true
done

DPKG_OPTS=(-i)
if [[ "$FORCE_OVERWRITE" -eq 1 ]]; then
    DPKG_OPTS+=(--force-overwrite)
fi

echo "正在安装 $PKG_NAME ($PKG_VER) ..."
set +e
dpkg "${DPKG_OPTS[@]}" "$DEB_PATH"
RC=$?
set -e

if [[ "$RC" -ne 0 && "${#CLEAN_INFO_PREFIXES[@]}" -gt 0 ]]; then
    echo "[警告] 首次安装失败 (exit=$RC)，按参数清理指定 dpkg info 残留并使用 --force-overwrite 重试..."
    for prefix in "${CLEAN_INFO_PREFIXES[@]}"; do
        rm -rf /var/lib/dpkg/info/"${prefix}".*
    done
    dpkg -i --force-overwrite "$DEB_PATH"
elif [[ "$RC" -ne 0 ]]; then
    echo "[错误] dpkg -i $PKG_NAME 返回退出码 $RC，请排查依赖或包状态（切勿直接标记完成）。" >&2
    exit "$RC"
fi

STATUS_OUT="$(dpkg-query -W -f='${db:Status-Status} ${Version}\n' "$PKG_NAME" 2>/dev/null || true)"
if [[ "$STATUS_OUT" != installed* ]]; then
    echo "[错误] 包状态异常 ($PKG_NAME -> ${STATUS_OUT:-未检出})，可能处于半安装/未配置状态，请运行 sudo dpkg --configure $PKG_NAME！" >&2
    exit 1
fi

AUDIT_OUT="$(dpkg --audit 2>&1 || true)"
if [[ -n "$AUDIT_OUT" ]]; then
    echo "[警告] dpkg --audit 发现异常包状态：" >&2
    echo "$AUDIT_OUT" >&2
    exit 1
fi

echo "[核验通过] $PKG_NAME 状态: $STATUS_OUT（dpkg --audit 正常）"
