#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR=""
APP_NAME=""
VERSION=""
ENTRYPOINT=""
MAINTAINER="Unknown <unknown@example.com>"
DESCRIPTION="Python application packaged as deb"
ARCH="amd64"
OUTPUT_DIR=""

usage() {
  cat <<'EOF'
Usage:
  bash scripts/build_deb.sh \
    --project-dir /path/to/project \
    --app-name myapp \
    --version 1.0.0 \
    --entrypoint main.py \
    [--maintainer "Your Name <you@example.com>"] \
    [--description "My Python app"] \
    [--arch amd64] \
    [--output-dir /path/to/output]
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project-dir) PROJECT_DIR="$2"; shift 2 ;;
    --app-name) APP_NAME="$2"; shift 2 ;;
    --version) VERSION="$2"; shift 2 ;;
    --entrypoint) ENTRYPOINT="$2"; shift 2 ;;
    --maintainer) MAINTAINER="$2"; shift 2 ;;
    --description) DESCRIPTION="$2"; shift 2 ;;
    --arch) ARCH="$2"; shift 2 ;;
    --output-dir) OUTPUT_DIR="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown arg: $1" >&2; usage; exit 1 ;;
  esac
done

if [[ -z "${PROJECT_DIR}" || -z "${APP_NAME}" || -z "${VERSION}" || -z "${ENTRYPOINT}" ]]; then
  echo "Error: required args missing." >&2
  usage
  exit 1
fi

if [[ ! -d "${PROJECT_DIR}" ]]; then
  echo "Error: project dir not found: ${PROJECT_DIR}" >&2
  exit 1
fi

if [[ ! -f "${PROJECT_DIR}/${ENTRYPOINT}" ]]; then
  echo "Error: entrypoint not found: ${PROJECT_DIR}/${ENTRYPOINT}" >&2
  exit 1
fi

if ! command -v dpkg-deb >/dev/null 2>&1; then
  echo "Error: dpkg-deb not found. Install with: sudo apt-get install dpkg-dev" >&2
  exit 1
fi

if [[ -z "${OUTPUT_DIR}" ]]; then
  OUTPUT_DIR="${PROJECT_DIR}/dist"
fi
mkdir -p "${OUTPUT_DIR}"

WORK_ROOT="$(mktemp -d)"
PKG_ROOT="${WORK_ROOT}/${APP_NAME}_${VERSION}"
INSTALL_ROOT="${PKG_ROOT}/opt/${APP_NAME}"
BIN_ROOT="${PKG_ROOT}/usr/local/bin"
DEBIAN_ROOT="${PKG_ROOT}/DEBIAN"

mkdir -p "${INSTALL_ROOT}" "${BIN_ROOT}" "${DEBIAN_ROOT}"

rsync -a \
  --exclude '.git' \
  --exclude '.venv' \
  --exclude 'venv' \
  --exclude '__pycache__' \
  --exclude '*.pyc' \
  --exclude 'dist' \
  "${PROJECT_DIR}/" "${INSTALL_ROOT}/"

cat > "${DEBIAN_ROOT}/control" <<EOF
Package: ${APP_NAME}
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Maintainer: ${MAINTAINER}
Description: ${DESCRIPTION}
EOF

cat > "${BIN_ROOT}/${APP_NAME}" <<EOF
#!/usr/bin/env bash
set -euo pipefail
exec python3 "/opt/${APP_NAME}/${ENTRYPOINT}" "\$@"
EOF
chmod 755 "${BIN_ROOT}/${APP_NAME}"

chmod 755 "${DEBIAN_ROOT}"
find "${PKG_ROOT}" -type d -exec chmod 755 {} \;

DEB_PATH="${OUTPUT_DIR}/${APP_NAME}_${VERSION}_${ARCH}.deb"
dpkg-deb --build "${PKG_ROOT}" "${DEB_PATH}"

echo "Built: ${DEB_PATH}"
echo "Inspect:"
echo "  dpkg-deb --info ${DEB_PATH}"
echo "  dpkg-deb --contents ${DEB_PATH}"

rm -rf "${WORK_ROOT}"
