#!/usr/bin/env bash
set -euo pipefail

# 维护模式通用脚本：自动递归发现或按参数安装 wpasupplicant 补丁、SSL 兼容配置及 WiFi CA 证书
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

usage() {
    echo "用法: sudo bash $0 <材料目录> [--deb <wpasupplicant.deb>] [--cert <证书路径>] [--skip-ssl] [--force]"
    exit 1
}

if [[ $# -lt 1 ]]; then
    usage
fi

MATERIAL_DIR="$1"
shift

WPA_DEB=""
CERT_SRC=""
SKIP_SSL=0
FORCE_MODE=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --deb)
            WPA_DEB="${2:-}"
            [[ -n "$WPA_DEB" ]] || usage
            shift 2
            ;;
        --cert)
            CERT_SRC="${2:-}"
            [[ -n "$CERT_SRC" ]] || usage
            shift 2
            ;;
        --skip-ssl)
            SKIP_SSL=1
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

if [[ "$EUID" -ne 0 ]]; then
    echo "[错误] 请使用 root/sudo 权限运行本脚本。" >&2
    exit 1
fi

if [[ ! -d "$MATERIAL_DIR" ]]; then
    echo "[错误] 材料目录不存在: $MATERIAL_DIR" >&2
    exit 1
fi
MATERIAL_DIR="$(cd "$MATERIAL_DIR" && pwd)"

if [[ "$FORCE_MODE" -eq 0 ]]; then
    MM_STATE="$(mm-cli -s 2>&1 || true)"
    if [[ "$MM_STATE" != *"Maintain Mode"* ]]; then
        echo "[错误] 当前系统不处于维护模式 (mm-cli -s 输出: $MM_STATE)。" >&2
        echo "请先让用户执行 sudo mm-cli -o 并重启进入 Maintain Mode 后再运行。" >&2
        exit 1
    fi
fi

# 1. 查找并安装 wpasupplicant deb
if [[ -z "$WPA_DEB" ]]; then
    mapfile -t WPA_CANDIDATES < <(python3 -B - "$MATERIAL_DIR" "$SKILL_ROOT" <<'PY'
import os, sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
skill_root = Path(sys.argv[2]).resolve()
skip_dirs = {'__pycache__', '部署记录'}

for cur_root, dirnames, filenames in os.walk(root):
    cp = Path(cur_root)
    dirnames[:] = [
        d for d in sorted(dirnames)
        if not d.startswith('.') and d not in skip_dirs and (cp / d).resolve() != skill_root and not ((cp / d) / 'SKILL.md').is_file()
    ]
    for fn in sorted(filenames):
        if fn.lower().startswith('wpasupplicant') and fn.lower().endswith('.deb'):
            print(cp / fn)
PY
    )
    if [[ "${#WPA_CANDIDATES[@]}" -gt 1 ]]; then
        echo "[错误] 发现多个 wpasupplicant deb 包，请使用 --deb 参数明确指定：" >&2
        printf '  %s\n' "${WPA_CANDIDATES[@]}" >&2
        exit 1
    elif [[ "${#WPA_CANDIDATES[@]}" -eq 1 ]]; then
        WPA_DEB="${WPA_CANDIDATES[0]}"
    fi
fi

if [[ -n "$WPA_DEB" ]]; then
    if [[ ! -f "$WPA_DEB" ]]; then
        echo "[错误] 指定的 wpasupplicant 包不存在: $WPA_DEB" >&2
        exit 1
    fi
    echo "[1/3] 安装 wpasupplicant 补丁包: $WPA_DEB"
    dpkg -i "$WPA_DEB"
    dpkg-query -W -f='${Package} ${db:Status-Status} ${Version}\n' wpasupplicant
else
    echo "[1/3] [跳过] 未发现 wpasupplicant 补丁包。"
fi

# 2. 按需配置 SSL 安全等级
HAS_LOW_SSL="$(python3 -B - "$MATERIAL_DIR" "$SKILL_ROOT" <<'PY'
import os, sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
skill_root = Path(sys.argv[2]).resolve()
skip_dirs = {'__pycache__', '部署记录'}

for cur_root, dirnames, filenames in os.walk(root):
    cp = Path(cur_root)
    dirnames[:] = [
        d for d in sorted(dirnames)
        if not d.startswith('.') and d not in skip_dirs and (cp / d).resolve() != skill_root and not ((cp / d) / 'SKILL.md').is_file()
    ]
    if 'low-ssl-security.sh' in filenames:
        print('1')
        sys.exit(0)
print('0')
PY
)"

SSL_CNF="/usr/lib/ssl/openssl.cnf"
if [[ "$SKIP_SSL" -eq 1 ]]; then
    echo "[2/3] [跳过] 已指定 --skip-ssl。"
elif [[ "$HAS_LOW_SSL" != "1" ]]; then
    echo "[2/3] [跳过] 材料中未包含 low-ssl-security.sh，不自动降低全局 SSL 安全等级。"
else
    echo "[2/3] 检测到 low-ssl-security.sh，幂等配置 $SSL_CNF..."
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
    grep -nE 'MinProtocol|SECLEVEL|default_conf' "$SSL_CNF"
fi

# 3. 校验并部署 WiFi CA 证书
if [[ -z "$CERT_SRC" ]]; then
    mapfile -t CERT_CANDIDATES < <(python3 -B - "$MATERIAL_DIR" "$SKILL_ROOT" <<'PY'
import os, subprocess, sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
skill_root = Path(sys.argv[2]).resolve()
skip_dirs = {'__pycache__', '部署记录'}
exts = {'.cer', '.crt', '.pem', '.der'}

def is_x509(p: Path) -> bool:
    for fmt in ('DER', 'PEM'):
        if subprocess.run(['openssl', 'x509', '-inform', fmt, '-in', str(p), '-noout'],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
            return True
    return False

found = []
for cur_root, dirnames, filenames in os.walk(root):
    cp = Path(cur_root)
    dirnames[:] = [
        d for d in sorted(dirnames)
        if not d.startswith('.') and d not in skip_dirs and (cp / d).resolve() != skill_root and not ((cp / d) / 'SKILL.md').is_file()
    ]
    for fn in sorted(filenames):
        fp = cp / fn
        if fp.is_file() and fp.suffix.lower() in exts and is_x509(fp):
            found.append(str(fp))

if len(found) > 1:
    roots = [x for x in found if Path(x).name.lower() == 'root.cer']
    if len(roots) == 1:
        found = roots

for x in found:
    print(x)
PY
    )
    if [[ "${#CERT_CANDIDATES[@]}" -gt 1 ]]; then
        echo "[错误] 发现多张 X.509 证书，请使用 --cert 参数明确指定：" >&2
        printf '  %s\n' "${CERT_CANDIDATES[@]}" >&2
        exit 1
    elif [[ "${#CERT_CANDIDATES[@]}" -eq 1 ]]; then
        CERT_SRC="${CERT_CANDIDATES[0]}"
    fi
fi

if [[ -n "$CERT_SRC" ]]; then
    if [[ ! -f "$CERT_SRC" ]]; then
        echo "[错误] 指定的证书不存在: $CERT_SRC" >&2
        exit 1
    fi
    echo "[3/3] 校验并部署 WiFi CA 证书 ($CERT_SRC) 至 /opt/..."
    CERT_NAME="$(basename "$CERT_SRC")"
    CERT_STEM="${CERT_NAME%.*}"
    DST_ORIG="/opt/$CERT_NAME"
    DST_PEM="/opt/${CERT_STEM}.pem"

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
        echo "[错误] 无法解析证书格式: $CERT_SRC" >&2
        exit 1
    fi
else
    echo "[3/3] [跳过] 未发现 X.509 WiFi CA 证书。"
fi

echo "[完成] 维护模式 WiFi 相关处理结束，请记得在全部维护任务后由用户执行 sudo mm-cli -c -a 保存。"
