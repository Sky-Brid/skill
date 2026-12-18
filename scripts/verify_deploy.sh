#!/usr/bin/env bash
set -euo pipefail

# 通用只读验收脚本（支持独立人工运行 + Skill 阶段三调用，无外部依赖）
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
    cat <<EOF
用法:
  bash $0 [材料目录] [选项]

说明:
  在用户模式 (Normal Mode) 下纯只读核验麒麟 V11 初始化部署结果。
  若脚本位于 skill/scripts/ 下，必须显式传入 <材料目录>；否则默认以脚本所在目录为材料目录。

选项:
  --cert-dest <目录>               证书部署目标目录（默认: /opt）
  --exclude <目录名>               排除子目录（可重复）
  --manifest <JSON路径>            指定结构化预期清单（默认自动检测 <材料目录>/部署记录/verify_manifest.json）
  --no-manifest                    忽略自动发现的清单，强制纯目录扫描模式
  --expect-kysec-off               强校验安全中心 net/exec/dev 均为 off
  --expect-scale <倍率>            强校验当前桌面用户 UKUI scaling-factor 倍率
  --expect-file <源>:<目标>        精确校验文件 SHA-256（目标支持宿主机路径或 kare:<包名>:<容器路径>，可重复）
  --expect-service-stopped <服务>  强校验服务已停用/禁用（可重复）
  --json                           以 JSON 格式输出结构化验收结果
  -h, --help                       显示本帮助
EOF
    exit 1
}

MATERIAL_DIR=""
CERT_DEST=""
EXCLUDES=()
MANIFEST_PATH=""
NO_MANIFEST="0"
EXPECT_KYSEC_OFF="0"
EXPECT_SCALE=""
EXPECT_FILES=()
EXPECT_SERVICES=()
JSON_OUT="0"

while [[ $# -gt 0 ]]; do
    case "$1" in
        -h|--help)
            usage
            ;;
        --cert-dest)
            CERT_DEST="${2:-}"
            [[ -n "$CERT_DEST" ]] || usage
            shift 2
            ;;
        --exclude)
            [[ -n "${2:-}" ]] || usage
            EXCLUDES+=("$2")
            shift 2
            ;;
        --manifest)
            MANIFEST_PATH="${2:-}"
            [[ -n "$MANIFEST_PATH" ]] || usage
            shift 2
            ;;
        --no-manifest)
            NO_MANIFEST="1"
            shift
            ;;
        --expect-kysec-off)
            EXPECT_KYSEC_OFF="1"
            shift
            ;;
        --expect-scale)
            EXPECT_SCALE="${2:-}"
            [[ -n "$EXPECT_SCALE" ]] || usage
            shift 2
            ;;
        --expect-file)
            [[ -n "${2:-}" ]] || usage
            EXPECT_FILES+=("$2")
            shift 2
            ;;
        --expect-service-stopped)
            [[ -n "${2:-}" ]] || usage
            EXPECT_SERVICES+=("$2")
            shift 2
            ;;
        --json)
            JSON_OUT="1"
            shift
            ;;
        -*)
            usage
            ;;
        *)
            if [[ -z "$MATERIAL_DIR" ]]; then
                MATERIAL_DIR="$1"
                shift
            else
                usage
            fi
            ;;
    esac
done

if [[ -z "$MATERIAL_DIR" ]]; then
    if [[ "$(basename "$SCRIPT_DIR")" == "scripts" && -f "$(dirname "$SCRIPT_DIR")/SKILL.md" ]]; then
        echo "[错误] 从 skill/scripts/ 调用时必须显式指定 <材料目录>。" >&2
        usage
    fi
    MATERIAL_DIR="$SCRIPT_DIR"
fi

if [[ ! -d "$MATERIAL_DIR" ]]; then
    echo "[错误] 材料目录不存在: $MATERIAL_DIR" >&2
    exit 1
fi
MATERIAL_DIR="$(cd "$MATERIAL_DIR" && pwd)"

PY_BIN="/usr/bin/python3"
if [[ ! -x "$PY_BIN" ]]; then
    PY_BIN="python3"
fi

EXCLUDES_STR=""
if [[ ${#EXCLUDES[@]} -gt 0 ]]; then
    EXCLUDES_STR="$(printf '%s\n' "${EXCLUDES[@]}")"
fi

EXPECT_FILES_STR=""
if [[ ${#EXPECT_FILES[@]} -gt 0 ]]; then
    EXPECT_FILES_STR="$(printf '%s\n' "${EXPECT_FILES[@]}")"
fi

EXPECT_SERVICES_STR=""
if [[ ${#EXPECT_SERVICES[@]} -gt 0 ]]; then
    EXPECT_SERVICES_STR="$(printf '%s\n' "${EXPECT_SERVICES[@]}")"
fi

"$PY_BIN" -B - \
    "$MATERIAL_DIR" \
    "$CERT_DEST" \
    "$EXCLUDES_STR" \
    "$MANIFEST_PATH" \
    "$NO_MANIFEST" \
    "$EXPECT_KYSEC_OFF" \
    "$EXPECT_SCALE" \
    "$EXPECT_FILES_STR" \
    "$EXPECT_SERVICES_STR" \
    "$JSON_OUT" <<'PY'
import hashlib
import json
import os
import pwd
import re
import subprocess
import sys
from pathlib import Path

material_dir = Path(sys.argv[1]).resolve()
cli_cert_dest = sys.argv[2].strip()
excludes = {x.strip() for x in sys.argv[3].splitlines() if x.strip()}
cli_manifest = sys.argv[4].strip()
no_manifest = sys.argv[5] == '1'
cli_kysec_off = sys.argv[6] == '1'
cli_scale = sys.argv[7].strip()
cli_expect_files = [x.strip() for x in sys.argv[8].splitlines() if x.strip()]
cli_expect_services = [x.strip() for x in sys.argv[9].splitlines() if x.strip()]
json_mode = sys.argv[10] == '1'

skip_dirs = {'__pycache__', '部署记录', 'skill'}
counts = {'PASS': 0, 'WARN': 0, 'FAIL': 0, 'INFO': 0}
records = []


def log(level: str, msg: str, section: str = '') -> None:
    counts[level] += 1
    records.append({'level': level, 'section': section, 'message': msg})
    if not json_mode:
        print(f'[{level}] {msg}')


def section_header(title: str) -> None:
    if not json_mode:
        print(f'\n--- {title} ---')


def run_out(cmd: list[str], timeout: int = 15) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout)
        return p.returncode, p.stdout.strip()
    except Exception as exc:
        return 1, str(exc)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda: f.read(1048576), b''):
            h.update(chunk)
    return h.hexdigest()


# 加载可选清单
manifest = {}
manifest_used = None
if not no_manifest:
    cand_m = Path(cli_manifest) if cli_manifest else (material_dir / '部署记录' / 'verify_manifest.json')
    if cli_manifest and not cand_m.is_file():
        print(f'[错误] 指定的清单文件不存在: {cand_m}', file=sys.stderr)
        sys.exit(1)
    if cand_m.is_file():
        try:
            manifest = json.loads(cand_m.read_text(encoding='utf-8'))
            manifest_used = str(cand_m)
        except Exception as exc:
            print(f'[错误] 解析清单文件失败 ({cand_m}): {exc}', file=sys.stderr)
            sys.exit(1)

cert_dest = Path(cli_cert_dest or manifest.get('cert_dest') or '/opt')
expect_kysec_off = cli_kysec_off or bool(manifest.get('expect_kysec_off', False))
expect_scale = cli_scale if cli_scale else (str(manifest['expect_scale']) if manifest.get('expect_scale') is not None else '')
expect_low_ssl = bool(manifest.get('expect_low_ssl', False))
skip_packages = set(manifest.get('skip_packages') or [])

# 识别真实桌面用户（兼容 sudo 运行）
euid = os.geteuid()
sudo_user = os.environ.get('SUDO_USER', '').strip()
desktop_user = sudo_user if (euid == 0 and sudo_user and sudo_user != 'root') else os.environ.get('USER', '')
try:
    desktop_uid = pwd.getpwnam(desktop_user).pw_uid if desktop_user else euid
except KeyError:
    desktop_uid = euid

# 递归扫描材料目录（不调用 /usr/bin/find）
debs, fonts, certs, sh_scripts, patch_files = [], [], [], [], []
for cur_root, dirnames, filenames in os.walk(material_dir):
    cp = Path(cur_root)
    kept = []
    for d in sorted(dirnames):
        dp = cp / d
        rel_d = dp.relative_to(material_dir).as_posix()
        if d.startswith('.') or d in skip_dirs or (dp / 'SKILL.md').is_file() or d in excludes or rel_d in excludes:
            continue
        kept.append(d)
    dirnames[:] = kept

    for fn in sorted(filenames):
        if fn.startswith('.'):
            continue
        fp = cp / fn
        if not fp.is_file():
            continue
        ext = fp.suffix.lower()
        lower = fn.lower()
        if ext == '.deb':
            debs.append(fp)
        elif ext in {'.ttf', '.otf', '.ttc'}:
            fonts.append(fp)
        elif ext in {'.cer', '.crt', '.pem', '.der'}:
            certs.append(fp)
        elif ext == '.sh':
            sh_scripts.append(fp)
        elif ext == '.ini' or '.so' in lower:
            patch_files.append(fp)

_, host_arch = run_out(['dpkg', '--print-architecture'])

if not json_mode:
    print('==========================================')
    print('麒麟 V11 通用部署验收报告（纯只读）')
    print('==========================================')
    print(f'材料目录: {material_dir}')
    print(f'校验模式: {"清单+目录模式 (" + manifest_used + ")" if manifest_used else "纯目录扫描模式"}')
    print(f'当前执行用户: {os.environ.get("USER", euid)} (EUID={euid}, 桌面用户UID={desktop_uid})')
    print(f'本机 DPKG 架构: {host_arch or "未知"}')

# 1. 系统模式、安全中心与包库健康
section_header('1. 系统模式、安全中心与包库健康')
_, out_mm = run_out(['mm-cli', '-s'])
if 'Normal Mode' in out_mm:
    log('PASS', '当前系统处于用户模式 (Normal Mode)', 'system')
elif 'Maintain Mode' in out_mm:
    log('FAIL', '当前仍处于维护模式 (Maintain Mode)，尚未执行 sudo mm-cli -c -a 并重启回到用户模式', 'system')
else:
    log('WARN', f'无法确认系统模式 (mm-cli -s: {out_mm.splitlines()[-1] if out_mm else "无输出"})', 'system')

rc_ky, out_ky = run_out(['kysec_policy', 'status'])
if rc_ky != 0 and euid != 0:
    rc_ky2, out_ky2 = run_out(['sudo', '-n', 'kysec_policy', 'status'])
    if rc_ky2 == 0:
        rc_ky, out_ky = rc_ky2, out_ky2

if rc_ky == 0 and ('net' in out_ky or 'exec' in out_ky or 'dev' in out_ky):
    items = {}
    for line in out_ky.splitlines():
        m = re.search(r'\b(net|exec|dev)\b[^a-zA-Z]*(on|off)\b', line, re.I)
        if m:
            items[m.group(1).lower()] = m.group(2).lower()
    summary = ', '.join(f'{k}={v}' for k, v in items.items()) or out_ky.splitlines()[0]
    if expect_kysec_off:
        if all(items.get(k) == 'off' for k in ('net', 'exec', 'dev')):
            log('PASS', f'安全中心三项策略均为 off ({summary})', 'system')
        else:
            log('FAIL', f'安全中心策略未全部关闭 ({summary})', 'system')
    else:
        log('INFO', f'安全中心状态: {summary}', 'system')
else:
    msg_ky = out_ky.splitlines()[0] if out_ky else '无权限'
    if expect_kysec_off:
        log('WARN', f'当前用户无免密权限核验 kysec_policy status ({msg_ky})，请用 sudo kysec_policy status 人工确认', 'system')
    else:
        log('INFO', f'安全中心状态需 sudo 核验 ({msg_ky})', 'system')

rc_au, out_au = run_out(['dpkg', '--audit'])
if rc_au == 0 and not out_au:
    log('PASS', 'dpkg --audit 正常（无半安装或破损包）', 'system')
else:
    log('FAIL', f'dpkg --audit 存在异常包状态: {out_au}', 'system')

# 2. DEB 软件包版本与安装状态核验
section_header('2. DEB 软件包版本与安装状态核验')
host_pkgs = {}
rc_hq, out_hq = run_out(['dpkg-query', '-W', '-f=${Package}\t${db:Status-Status}\t${Version}\n'])
if rc_hq == 0:
    for line in out_hq.splitlines():
        parts = line.split('\t')
        if len(parts) == 3 and parts[1] == 'installed':
            host_pkgs[parts[0]] = parts[2]

kare_pkgs = {}
rc_kl, out_kl = run_out(['kare', '-l'])
if rc_kl == 0:
    for line in out_kl.splitlines():
        clean = re.sub(r'\x1b\[[0-9;]*m', '', line).strip()
        if not clean or clean.startswith(('软件包名', '===')):
            continue
        cols = clean.replace('|', ' ').split()
        if len(cols) >= 3:
            kare_pkgs.setdefault(cols[0], []).append((cols[1], cols[2]))

for fp in debs:
    rel = fp.relative_to(material_dir).as_posix()
    rc_m, raw_m = run_out(['dpkg-deb', '-f', str(fp), 'Package', 'Version', 'Architecture'])
    meta = {}
    if rc_m == 0:
        for line in raw_m.splitlines():
            if ':' in line and not line.startswith((' ', '\t')):
                k, v = line.split(':', 1)
                meta[k.strip()] = v.strip()
    pkg = meta.get('Package', '')
    want_ver = meta.get('Version', '')
    arch = meta.get('Architecture', '')
    if not pkg:
        log('WARN', f'跳过无法解析包名的 DEB: {rel}', 'deb')
        continue
    if pkg in skip_packages:
        log('INFO', f'按清单跳过核验 DEB: {pkg} ({rel})', 'deb')
        continue
    if host_arch and arch and arch not in (host_arch, 'all'):
        log('INFO', f'跳过异构 DEB ({arch} != {host_arch}): {rel}', 'deb')
        continue

    h_ver = host_pkgs.get(pkg)
    k_list = kare_pkgs.get(pkg, [])
    if h_ver and k_list:
        log('WARN', f'{pkg}: 宿主机({h_ver}) 与 KARE({k_list}) 同时存在，请确认是否冲突', 'deb')
    if h_ver == want_ver:
        log('PASS', f'{pkg} [宿主机] 版本匹配 ({h_ver})', 'deb')
    elif any(v == want_ver for v, _ in k_list):
        envs = ', '.join(e for v, e in k_list if v == want_ver)
        log('PASS', f'{pkg} [KARE:{envs}] 版本匹配 ({want_ver})', 'deb')
    elif h_ver:
        log('FAIL', f'{pkg} [宿主机] 版本不匹配: 期望 {want_ver}，实际 {h_ver} ({rel})', 'deb')
    elif k_list:
        got = ', '.join(f'{v}@{e}' for v, e in k_list)
        log('FAIL', f'{pkg} [KARE] 版本不匹配: 期望 {want_ver}，实际 {got} ({rel})', 'deb')
    else:
        log('FAIL', f'{pkg} (期望 {want_ver}) 在宿主机与 KARE 中均未安装 ({rel})', 'deb')

# 3. 系统字体缓存核验
section_header('3. 系统字体缓存核验 (fc-list)')
if not fonts:
    log('INFO', '材料中无字体文件', 'fonts')
else:
    rc_fc, out_fc = run_out(['fc-list', ':', 'file'])
    fc_text = out_fc if rc_fc == 0 else ''
    missing = [f.name for f in fonts if f.name not in fc_text]
    if not missing:
        log('PASS', f'全部 {len(fonts)} 个字体均已在 fc-list 字体缓存中生效', 'fonts')
    else:
        log('FAIL', f'以下 {len(missing)} 个字体未在 fc-list 中检出: {", ".join(missing)}', 'fonts')

# 4. X.509 证书部署与指纹核验
section_header('4. X.509 证书部署与指纹核验')
def cert_fp(p: Path) -> str:
    for fmt in ('DER', 'PEM'):
        rc, out = run_out(['openssl', 'x509', '-inform', fmt, '-in', str(p), '-noout', '-fingerprint', '-sha256'])
        if rc == 0 and 'Fingerprint=' in out:
            return out.split('Fingerprint=', 1)[1].strip()
    return ''

if not certs:
    log('INFO', '材料中无证书文件', 'certs')
else:
    for src in certs:
        want_fp = cert_fp(src)
        if not want_fp:
            log('INFO', f'非 X.509 证书文件，跳过指纹校验: {src.relative_to(material_dir)}', 'certs')
            continue
        cands = [cert_dest / src.name, cert_dest / f'{src.stem}.pem']
        matched = [c for c in cands if c.is_file() and cert_fp(c) == want_fp]
        if matched:
            log('PASS', f'证书 {src.name} 已部署至 {", ".join(str(m) for m in matched)} 且 SHA-256 指纹一致', 'certs')
        else:
            log('FAIL', f'证书 {src.name} 未在 {cert_dest} 找到匹配指纹的副本 (期望指纹: {want_fp})', 'certs')

# 5. SSL 策略、udev 规则与停用服务核验
section_header('5. 系统配置补丁 / udev 规则 / 服务状态核验')
need_ssl_check = expect_low_ssl
udev_rules = set(manifest.get('expect_udev_rules') or [])
stopped_services = set(manifest.get('expect_services_stopped') or []) | set(cli_expect_services)

for fp in sh_scripts:
    text = fp.read_text(encoding='utf-8', errors='replace')
    if '/usr/lib/ssl/openssl.cnf' in text and 'DEFAULT@SECLEVEL=0' in text:
        need_ssl_check = True
    for m in re.findall(r'/etc/udev/rules\.d/([A-Za-z0-9._-]+\.rules)', text):
        udev_rules.add(m)
    for m in re.findall(r'systemctl\s+(?:disable|stop)\s+([A-Za-z0-9@._-]+\.service)', text):
        stopped_services.add(m)

if need_ssl_check:
    cnf = Path('/usr/lib/ssl/openssl.cnf')
    if cnf.is_file():
        cnf_txt = cnf.read_text(encoding='utf-8', errors='replace')
        if 'DEFAULT@SECLEVEL=0' in cnf_txt and 'MinProtocol' in cnf_txt:
            log('PASS', '/usr/lib/ssl/openssl.cnf 已包含低安全级别兼容配置', 'policy')
        else:
            log('FAIL', '/usr/lib/ssl/openssl.cnf 未检测到 DEFAULT@SECLEVEL=0 / MinProtocol 配置', 'policy')
    else:
        log('FAIL', '未找到 /usr/lib/ssl/openssl.cnf', 'policy')

for rule in sorted(udev_rules):
    rp = Path('/etc/udev/rules.d') / rule
    if rp.is_file():
        log('PASS', f'宿主机 udev 规则存在: {rp}', 'policy')
    else:
        log('FAIL', f'宿主机缺少 udev 规则: {rp}', 'policy')

for svc in sorted(stopped_services):
    rc_en, out_en = run_out(['systemctl', 'is-enabled', svc])
    rc_ac, out_ac = run_out(['systemctl', 'is-active', svc])
    en_state = out_en.splitlines()[-1] if out_en else 'unknown'
    ac_state = out_ac.splitlines()[-1] if out_ac else 'unknown'
    if 'not-found' in en_state and ac_state in ('inactive', 'unknown', 'failed'):
        log('INFO', f'宿主机未注册服务 {svc} ({en_state})', 'service')
        continue
    if ac_state == 'active':
        _, frag = run_out(['systemctl', 'show', '-p', 'FragmentPath', '--value', svc])
        if frag.startswith('/opt/kare/'):
            log('WARN', f'服务 {svc} 当前为 active（Unit 位于 {frag}，重启后可能由 KARE 拉起；执行一次 sudo systemctl stop {svc} 即可，严禁追查底层启动脚本）', 'service')
        else:
            log('WARN', f'服务 {svc} 当前仍为 active（enabled={en_state}），建议执行 sudo systemctl stop {svc}', 'service')
    elif en_state in ('disabled', 'masked', 'static', 'indirect'):
        log('PASS', f'服务 {svc} 已停用 (active={ac_state}, enabled={en_state})', 'service')
    else:
        log('WARN', f'服务 {svc} 状态为 active={ac_state}, enabled={en_state}', 'service')

# 6. 补丁文件 SHA-256 核验
section_header('6. 补丁文件 SHA-256 核验')
explicit_pairs = []
for item in manifest.get('expect_files') or []:
    if isinstance(item, dict) and item.get('src') and item.get('dst'):
        explicit_pairs.append((item['src'], item['dst'], item.get('kare_pkg', '')))
for raw_pair in cli_expect_files:
    if ':' in raw_pair:
        src_s, dst_s = raw_pair.split(':', 1)
        explicit_pairs.append((src_s.strip(), dst_s.strip(), ''))

def resolve_src_path(raw_src: str) -> Path:
    p = Path(raw_src)
    return p if p.is_absolute() else (material_dir / p)

def resolve_dst_candidates(raw_dst: str, kare_pkg: str) -> list[Path]:
    if raw_dst.startswith('kare:'):
        parts = raw_dst.split(':', 2)
        if len(parts) == 3:
            pkg_name, inner = parts[1], parts[2].lstrip('/')
            env_name = ''
            for e, k_list in [(e, v) for k, v in kare_pkgs.items() if k == pkg_name for _, e in v]:
                env_name = e
                break
            if env_name:
                return [Path('/opt/kare-applications') / env_name / 'merge' / inner]
            return [md / inner for md in Path('/opt/kare-applications').glob('*/merge') if md.is_dir()]
    if kare_pkg:
        inner = raw_dst.lstrip('/')
        envs = [e for v, e in kare_pkgs.get(kare_pkg, [])]
        if envs:
            return [Path('/opt/kare-applications') / e / 'merge' / inner for e in envs]
        return [md / inner for md in Path('/opt/kare-applications').glob('*/merge') if md.is_dir()]
    return [Path(raw_dst)]

if explicit_pairs:
    for raw_src, raw_dst, kare_pkg in explicit_pairs:
        sp = resolve_src_path(raw_src)
        if not sp.is_file():
            log('FAIL', f'预期源文件不存在: {sp}', 'files')
            continue
        want_sha = sha256_file(sp)
        cands = resolve_dst_candidates(raw_dst, kare_pkg)
        matched = [c for c in cands if c.is_file() and sha256_file(c) == want_sha]
        if matched:
            log('PASS', f'文件 {matched[0]} SHA-256 校验 100% 一致', 'files')
        elif any(c.is_file() for c in cands):
            existing = next(c for c in cands if c.is_file())
            log('FAIL', f'目标文件 {existing} 与源文件 {sp.name} 内容不一致', 'files')
        else:
            log('FAIL', f'未找到预期目标文件: {raw_dst}', 'files')
elif not patch_files:
    log('INFO', '材料中无 .so* / .ini 补丁文件', 'files')
else:
    merge_dirs = [p for p in Path('/opt/kare-applications').glob('*/merge') if p.is_dir()]
    search_roots = []
    if merge_dirs:
        for md in merge_dirs:
            for sub in ('usr/lib', 'lib', 'var', 'etc'):
                if (md / sub).exists():
                    search_roots.append(md / sub)
    else:
        for hp in (Path('/usr/lib'), Path('/lib'), Path('/var')):
            if hp.exists():
                search_roots.append(hp)

    for src in patch_files:
        want_sha = sha256_file(src)
        found = []
        for root in search_roots:
            try:
                for cand in root.rglob(src.name):
                    if cand.is_file():
                        found.append(cand)
            except OSError:
                continue
        if not found:
            log('FAIL', f'未找到已部署的补丁文件 {src.name}（期望 SHA-256: {want_sha[:12]}...）', 'files')
        elif any(sha256_file(c) == want_sha for c in found):
            ok_p = next(c for c in found if sha256_file(c) == want_sha)
            log('PASS', f'补丁文件 {ok_p} SHA-256 校验 100% 一致', 'files')
        else:
            log('FAIL', f'已部署的 {src.name} 内容与材料不一致（疑似仍为旧文件）', 'files')

# 7. 桌面配置与部署记录回读
section_header('7. 桌面配置与部署记录回读')
if euid == 0 and desktop_uid != 0:
    log('INFO', f'当前以 root/sudo 运行，跳过 gsettings 读取（建议以普通用户 {desktop_user} 身份核验缩放）', 'desktop')
else:
    rc_s1, s1 = run_out(['gsettings', 'get', 'org.ukui.SettingsDaemon.plugins.xsettings', 'scaling-factor'])
    _, s2 = run_out(['gsettings', 'get', 'org.ukui.session', 'gdk-scale'])
    _, s3 = run_out(['gsettings', 'get', 'org.ukui.session', 'qt-scale-factor'])
    if expect_scale:
        try:
            got_f = float(s1) if rc_s1 == 0 else -1.0
            want_f = float(expect_scale)
            if abs(got_f - want_f) < 1e-6:
                log('PASS', f'UKUI 缩放倍率一致 (scaling-factor={s1}, gdk-scale={s2}, qt-scale-factor={s3})', 'desktop')
            else:
                log('FAIL', f'UKUI 缩放倍率不匹配: 期望 {want_f}，实际 scaling-factor={s1}', 'desktop')
        except ValueError:
            log('FAIL', f'无法解析 UKUI 缩放倍率: scaling-factor={s1}', 'desktop')
    else:
        log('INFO', f'当前 UKUI 缩放: scaling-factor={s1}, gdk-scale={s2}, qt-scale-factor={s3}', 'desktop')

_, rn = run_out(['busctl', '--system', 'get-property', 'org.freedesktop.Accounts', f'/org/freedesktop/Accounts/User{desktop_uid}', 'org.freedesktop.Accounts.User', 'RealName'])
log('INFO', f'桌面账户 (UID={desktop_uid}) 显示名: {rn}', 'desktop')

ai_sock = Path('/run/user') / str(desktop_uid) / 'kylin-ai-runtime/model_config_v2.sock'
log('INFO', f'麒麟 AI ModelConfigurationV2 套接字 ({ai_sock}): {"已就绪" if ai_sock.is_socket() else "未运行"}', 'desktop')

done_f = material_dir / '部署记录' / '已完成.md'
if done_f.is_file():
    done_txt = done_f.read_text(encoding='utf-8', errors='replace')
    c_ok = len(re.findall(r'\[x\]', done_txt, re.I))
    c_todo = len(re.findall(r'\[ \]', done_txt))
    c_manual = len(re.findall(r'\[待人工\]', done_txt))
    c_skip = len(re.findall(r'\[跳过\]', done_txt))
    log('INFO', f'部署记录 ({done_f}): 已完成 {c_ok} / 未完成 {c_todo} / 待人工 {c_manual} / 跳过 {c_skip}', 'desktop')

if json_mode:
    print(json.dumps({
        'material_dir': str(material_dir),
        'manifest_used': manifest_used,
        'host_arch': host_arch,
        'counts': counts,
        'results': records,
    }, ensure_ascii=False, indent=2))
else:
    print('\n==========================================')
    print(f'验收汇总: PASS={counts["PASS"]}  WARN={counts["WARN"]}  FAIL={counts["FAIL"]}  INFO={counts["INFO"]}')
    if counts['FAIL'] > 0:
        print('[结论] 存在未通过项 (FAIL > 0)，请根据上方明细排查修复！')
    else:
        print('[结论] 全部强校验项均已通过！')

sys.exit(1 if counts['FAIL'] > 0 else 0)
PY
