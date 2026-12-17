#!/usr/bin/env bash
set -euo pipefail

# 维护模式通用原子脚本：部署 X.509 证书（自动校验 DER/PEM 并导出 PEM 副本）及可选幂等配置 SSL 低安全级别
usage() {
    echo "用法: sudo bash $0 [--cert <证书路径>]... [--dest <目标目录，默认/opt>] [--low-ssl] [--force]"
    exit 1
}

CERTS=()
DEST_DIR="/opt"
LOW_SSL=0
FORCE_MODE=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --cert)
            [[ -n "${2:-}" ]] || usage
            CERTS+=("$2")
            shift 2
            ;;
        --dest)
            [[ -n "${2:-}" ]] || usage
            DEST_DIR="$2"
            shift 2
            ;;
        --low-ssl)
            LOW_SSL=1
            shift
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

if [[ "${#CERTS[@]}" -eq 0 && "$LOW_SSL" -eq 0 ]]; then
    usage
fi

if [[ "$EUID" -ne 0 ]]; then
    echo "[错误] 请使用 root/sudo 权限运行本脚本。" >&2
    exit 1
fi

if [[ "$FORCE_MODE" -eq 0 ]]; then
    MM_STATE="$(mm-cli -s 2>&1 || true)"
    if [[ "$MM_STATE" != *"Maintain Mode"* ]]; then
        echo "[错误] 当前系统不处于维护模式 (mm-cli -s 输出: $MM_STATE)。" >&2
        echo "请先让用户执行 sudo mm-cli -o 并重启进入 Maintain Mode 后再运行。" >&2
        exit 1
    fi
fi

# 1. 可选幂等配置 OpenSSL 低安全级别兼容
SSL_CNF="/usr/lib/ssl/openssl.cnf"
if [[ "$LOW_SSL" -eq 1 ]]; then
    echo "[SSL] 幂等检查并配置 $SSL_CNF..."
    if [[ ! -f "$SSL_CNF" ]]; then
        echo "[错误] 未找到 OpenSSL 配置文件: $SSL_CNF" >&2
        exit 1
    fi
    if grep -q 'DEFAULT@SECLEVEL=0' "$SSL_CNF" && grep -q 'MinProtocol = SSLv3' "$SSL_CNF"; then
        echo "[跳过] $SSL_CNF 已包含低安全级别兼容配置，无需重复写入。"
    else
        if [[ ! -f "${SSL_CNF}.bak.init" ]]; then
            cp -a "$SSL_CNF" "${SSL_CNF}.bak.init"
            echo "已备份原配置至 ${SSL_CNF}.bak.init"
        fi
        if ! grep -q '^openssl_conf = openssl_init' "$SSL_CNF"; then
            echo "[错误] $SSL_CNF 中未找到预期行 'openssl_conf = openssl_init'，请人工核对。" >&2
            exit 1
        fi
        sed -i 's/^openssl_conf = openssl_init/#openssl_conf = openssl_init\nopenssl_conf = default_conf\n\n[default_conf]\nssl_conf = ssl_sect\n\n[ssl_sect]\nsystem_default = system_default_sect\n\n[system_default_sect]\nMinProtocol = SSLv3\nCipherString = DEFAULT@SECLEVEL=0/' "$SSL_CNF"
    fi
    grep -nE 'MinProtocol|SECLEVEL|default_conf' "$SSL_CNF" || {
        echo "[错误] $SSL_CNF 校验未通过。" >&2
        exit 1
    }
fi

# 2. 部署全部传入的 X.509 证书
if [[ "${#CERTS[@]}" -gt 0 ]]; then
    mkdir -p "$DEST_DIR"
    for CERT_SRC in "${CERTS[@]}"; do
        if [[ ! -f "$CERT_SRC" ]]; then
            echo "[错误] 证书文件不存在: $CERT_SRC" >&2
            exit 1
        fi
        CERT_NAME="$(basename "$CERT_SRC")"
        CERT_STEM="${CERT_NAME%.*}"
        DST_ORIG="$DEST_DIR/$CERT_NAME"
        DST_PEM="$DEST_DIR/${CERT_STEM}.pem"

        echo "[证书] 校验并部署 $CERT_SRC -> $DEST_DIR/"
        if openssl x509 -inform DER -in "$CERT_SRC" -noout >/dev/null 2>&1; then
            openssl x509 -inform DER -in "$CERT_SRC" -noout -subject -dates -fingerprint -sha256
            cp -f "$CERT_SRC" "$DST_ORIG"
            openssl x509 -inform DER -in "$CERT_SRC" -outform PEM -out "$DST_PEM"
            chmod 644 "$DST_ORIG" "$DST_PEM"
            ls -l "$DST_ORIG" "$DST_PEM"
        elif openssl x509 -inform PEM -in "$CERT_SRC" -noout >/dev/null 2>&1; then
            openssl x509 -inform PEM -in "$CERT_SRC" -noout -subject -dates -fingerprint -sha256
            cp -f "$CERT_SRC" "$DST_ORIG"
            chmod 644 "$DST_ORIG"
            if [[ "$DST_ORIG" != "$DST_PEM" ]]; then
                cp -f "$CERT_SRC" "$DST_PEM"
                chmod 644 "$DST_PEM"
                ls -l "$DST_ORIG" "$DST_PEM"
            else
                ls -l "$DST_ORIG"
            fi
        else
            echo "[错误] 无法解析 X.509 证书格式: $CERT_SRC" >&2
            exit 1
        fi
    done
fi

echo "[完成] 维护模式证书/SSL 处理结束，请在全部维护任务完成后由用户执行 sudo mm-cli -c -a 保存。"
