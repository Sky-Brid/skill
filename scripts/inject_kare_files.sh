#!/usr/bin/env bash
set -euo pipefail

# 用户模式通用 KARE 容器文件注入原子脚本：
# 优先通过 OverlayFS upper/ 写入并在 merge/ 做 SHA-256 核验；无 OverlayFS 时回退 kare inspect + 命名空间隔离 + SHA-256 核验
usage() {
    echo "用法: bash $0 --pkg <KARE包名> --copy \"<本地源文件>:<容器内绝对路径>\" [--copy \"...\"]... [--env <KARE环境>] [--force]"
    exit 1
}

PKG_NAME=""
TARGET_ENV=""
FORCE_MODE=0
COPY_PAIRS=()

while [[ $# -gt 0 ]]; do
    case "$1" in
        --pkg)
            [[ -n "${2:-}" ]] || usage
            PKG_NAME="$2"
            shift 2
            ;;
        --copy)
            [[ -n "${2:-}" ]] || usage
            COPY_PAIRS+=("$2")
            shift 2
            ;;
        --env)
            [[ -n "${2:-}" ]] || usage
            TARGET_ENV="$2"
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

if [[ -z "$PKG_NAME" || "${#COPY_PAIRS[@]}" -eq 0 ]]; then
    usage
fi

if [[ "$FORCE_MODE" -eq 0 ]]; then
    MM_STATE="$(mm-cli -s 2>&1 || true)"
    if [[ "$MM_STATE" != *"Normal Mode"* ]]; then
        echo "[错误] 当前不处于用户模式 (mm-cli -s 输出: $MM_STATE)。KARE 容器配置必须在 Normal Mode 执行。" >&2
        exit 1
    fi
fi

# 校验每一组 <SRC>:<DST> 映射（取最后一个冒号分隔，支持源路径不含冒号）
SRCS=()
DSTS=()
SHAS=()
for pair in "${COPY_PAIRS[@]}"; do
    if [[ "$pair" != *:* ]]; then
        echo "[错误] --copy 参数格式错误（应为 源文件:容器绝对路径）: $pair" >&2
        exit 1
    fi
    src="${pair%:*}"
    dst="${pair##*:}"
    if [[ ! -f "$src" ]]; then
        echo "[错误] 本地源文件不存在: $src" >&2
        exit 1
    fi
    if [[ "$dst" != /* || "$dst" == *".."* ]]; then
        echo "[错误] 容器内目标路径必须为合法绝对路径且不含 '..': $dst" >&2
        exit 1
    fi
    SRCS+=("$src")
    DSTS+=("$dst")
    SHAS+=("$(sha256sum "$src" | awk '{print $1}')")
done

# 从 kare -l 校验包已安装并解析所在兼容环境
KARE_LIST="$(kare -l 2>&1 || true)"
FOUND_ENV="$(echo "$KARE_LIST" | awk -v p="$PKG_NAME" '$1 == p {print $NF; exit}')"
if [[ -z "$FOUND_ENV" ]]; then
    echo "[错误] kare -l 中未检测到已安装的包 '$PKG_NAME'，请先安装后再注入文件。" >&2
    exit 1
fi
if [[ -n "$TARGET_ENV" && "$TARGET_ENV" != "$FOUND_ENV" ]]; then
    echo "[错误] 指定环境 '$TARGET_ENV' 与 kare -l 实际环境 '$FOUND_ENV' 不一致。" >&2
    exit 1
fi
TARGET_ENV="$FOUND_ENV"
echo "目标 KARE 包: $PKG_NAME (环境: $TARGET_ENV)"

OVERLAY_UPPER="/opt/kare-applications/$TARGET_ENV/upper"
OVERLAY_MERGE="/opt/kare-applications/$TARGET_ENV/merge"

# 通道 A：KARE OverlayFS 可写层直接注入 + merge 层 SHA-256 强制验收
if [[ -d "$OVERLAY_UPPER" && -d "$OVERLAY_MERGE" ]]; then
    echo "[通道 A] 检测到 KARE OverlayFS 目录 ($OVERLAY_UPPER)，执行写入与 SHA-256 核验..."
    for i in "${!SRCS[@]}"; do
        src="${SRCS[$i]}"
        dst="${DSTS[$i]}"
        want_sha="${SHAS[$i]}"

        upper_dst="${OVERLAY_UPPER}${dst}"
        if [[ "$dst" == /lib/* && -L "$OVERLAY_MERGE/lib" ]]; then
            upper_dst="${OVERLAY_UPPER}/usr${dst}"
        fi

        sudo mkdir -p "$(dirname "$upper_dst")"
        sudo cp -f "$src" "$upper_dst"
        sudo chmod 644 "$upper_dst"

        merge_dst="${OVERLAY_MERGE}${dst}"
        got_sha="$(sha256sum "$merge_dst" 2>/dev/null | awk '{print $1}' || true)"
        if [[ "$got_sha" != "$want_sha" ]]; then
            echo "[错误] OverlayFS 合并层 SHA-256 校验未通过: $merge_dst" >&2
            echo "  期望: $want_sha | 实际: ${got_sha:-缺失}" >&2
            exit 1
        fi
        echo "  [核验通过] $dst (SHA-256: $got_sha)"
    done
    echo "[完成] 所有文件已安全注入 KARE 容器并完成 SHA-256 验收。"
    exit 0
fi

# 通道 B：kare inspect <PKG> 管道注入 + 命名空间隔离校验 + SHA-256 核验
HOST_NS="$(readlink /proc/self/ns/mnt)"
STAGE_DIR="/tmp/kare_inject_stage_$$"
TMP_RUN="/tmp/kare_inject_run_$$.sh"
MARKER="KARE_INJECT_OK_$(date +%s)_$$"
cleanup() {
    rm -rf "$STAGE_DIR" "$TMP_RUN"
}
trap cleanup EXIT

mkdir -p "$STAGE_DIR"
chmod 755 "$STAGE_DIR"

{
    echo '#!/usr/bin/env bash'
    echo 'set -e'
    echo 'CUR_NS="$(readlink /proc/self/ns/mnt || true)"'
    echo "if [[ -z \"\$CUR_NS\" || \"\$CUR_NS\" == \"$HOST_NS\" ]]; then"
    echo '  echo "[错误] 容器挂载命名空间与宿主机相同($CUR_NS)，中止写入以防污染宿主机！" >&2'
    echo '  exit 1'
    echo 'fi'
    for i in "${!SRCS[@]}"; do
        src="${SRCS[$i]}"
        dst="${DSTS[$i]}"
        want_sha="${SHAS[$i]}"
        stage_file="$STAGE_DIR/item_${i}_$(basename "$src" | tr -cd 'A-Za-z0-9._-')"
        cp -f "$src" "$stage_file"
        chmod 644 "$stage_file"
        echo "mkdir -p \"\$(dirname \"$dst\")\""
        echo "cp -f \"$stage_file\" \"$dst\""
        echo "chmod 644 \"$dst\""
        echo "GOT_SHA=\"\$(sha256sum \"$dst\" | awk '{print \$1}')\""
        echo "if [[ \"\$GOT_SHA\" != \"$want_sha\" ]]; then"
        echo "  echo \"[错误] 容器内 SHA-256 校验失败: $dst\" >&2"
        echo "  exit 1"
        echo "fi"
    done
    echo "echo \"$MARKER\""
} > "$TMP_RUN"
chmod 755 "$TMP_RUN"

echo "[通道 B] 正在通过 kare inspect $PKG_NAME 执行容器内文件注入..."
set +e
INSPECT_OUT="$(printf 'bash "%s"\nexit\n' "$TMP_RUN" | timeout 90 sudo kare inspect "$PKG_NAME" 2>&1)"
RC=$?
set -e

echo "$INSPECT_OUT"

if echo "$INSPECT_OUT" | grep -qF "$MARKER"; then
    echo "[完成] 容器内文件注入与 SHA-256 验收全部通过。"
    exit 0
fi

echo ""
echo "=========================================="
echo "[提示] kare inspect $PKG_NAME 未通过非交互管道完成 (exit=$RC)，请使用交互式终端执行："
echo "  1) sudo kare inspect $PKG_NAME"
echo "  2) 在容器内依次执行："
for i in "${!SRCS[@]}"; do
    echo "     mkdir -p \"$(dirname "${DSTS[$i]}")\" && cp -f \"${SRCS[$i]}\" \"${DSTS[$i]}\""
done
echo "     sha256sum ${DSTS[*]}"
echo "     exit"
echo "=========================================="
exit 3
