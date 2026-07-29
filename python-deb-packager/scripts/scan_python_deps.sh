#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${1:-}"
OUTPUT_FILE="${2:-}"

if [[ -z "${PROJECT_DIR}" ]]; then
  echo "Usage: bash scripts/scan_python_deps.sh <project_dir> [output_file]" >&2
  exit 1
fi

if [[ ! -d "${PROJECT_DIR}" ]]; then
  echo "Error: project_dir does not exist: ${PROJECT_DIR}" >&2
  exit 1
fi

if [[ -z "${OUTPUT_FILE}" ]]; then
  OUTPUT_FILE="${PROJECT_DIR}/requirements.generated.txt"
fi

PY_TMP_OUTPUT="$(mktemp)"
REQ_INPUT="${PROJECT_DIR}/requirements.txt"
PYPROJECT_INPUT="${PROJECT_DIR}/pyproject.toml"

python3 - "${PROJECT_DIR}" "${REQ_INPUT}" "${PYPROJECT_INPUT}" "${PY_TMP_OUTPUT}" <<'PY'
import ast
import os
import re
import sys
from pathlib import Path

project_dir = Path(sys.argv[1]).resolve()
req_input = Path(sys.argv[2])
pyproject_input = Path(sys.argv[3])
out_file = Path(sys.argv[4])

stdlib = set(getattr(sys, "stdlib_module_names", set()))

known_builtin = {
    "os", "sys", "re", "json", "math", "pathlib", "subprocess", "typing", "datetime",
    "collections", "itertools", "functools", "logging", "argparse", "threading",
    "multiprocessing", "unittest", "tempfile", "shutil", "glob", "csv", "sqlite3",
    "email", "http", "urllib", "asyncio", "inspect", "traceback", "hashlib", "base64",
    "dataclasses", "enum", "time", "io", "types", "contextlib", "signal", "gzip",
}
stdlib |= known_builtin

module_to_pkg = {
    "cv2": "opencv-python",
    "PIL": "Pillow",
    "yaml": "PyYAML",
    "sklearn": "scikit-learn",
    "bs4": "beautifulsoup4",
    "Crypto": "pycryptodome",
}

deps = {}

def add_dep(raw: str) -> None:
    name = raw.strip()
    if not name:
        return
    deps[name.lower()] = name

if req_input.exists():
    for line in req_input.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        add_dep(line)

if pyproject_input.exists():
    txt = pyproject_input.read_text(encoding="utf-8", errors="ignore")
    in_project = False
    in_optional = False
    for raw in txt.splitlines():
        line = raw.strip()
        if line.startswith("["):
            in_project = line == "[project]"
            in_optional = line == "[project.optional-dependencies]"
        if in_project and line.startswith("dependencies"):
            # naive TOML list extract: dependencies = ["a", "b>=1.0"]
            match = re.search(r"\[(.*)\]", line)
            if match:
                values = match.group(1)
                for item in values.split(","):
                    item = item.strip().strip('"').strip("'")
                    if item:
                        add_dep(item)
        if in_optional and "=" in line and "[" in line and "]" in line:
            _, rhs = line.split("=", 1)
            m = re.search(r"\[(.*)\]", rhs)
            if m:
                values = m.group(1)
                for item in values.split(","):
                    item = item.strip().strip('"').strip("'")
                    if item:
                        add_dep(item)

for py_file in project_dir.rglob("*.py"):
    if any(part in {".venv", "venv", "__pycache__", ".git", ".mypy_cache"} for part in py_file.parts):
        continue
    try:
        node = ast.parse(py_file.read_text(encoding="utf-8", errors="ignore"))
    except SyntaxError:
        continue
    for n in ast.walk(node):
        mod = None
        if isinstance(n, ast.Import):
            for alias in n.names:
                mod = alias.name.split(".")[0]
                if mod and mod not in stdlib:
                    add_dep(module_to_pkg.get(mod, mod))
        elif isinstance(n, ast.ImportFrom):
            if n.module:
                mod = n.module.split(".")[0]
                if mod and mod not in stdlib:
                    add_dep(module_to_pkg.get(mod, mod))

items = sorted(deps.values(), key=lambda s: s.lower())
out_file.write_text("\n".join(items) + ("\n" if items else ""), encoding="utf-8")
print(f"Wrote {len(items)} dependencies to {out_file}")
PY

mkdir -p "$(dirname "${OUTPUT_FILE}")"
cp "${PY_TMP_OUTPUT}" "${OUTPUT_FILE}"
rm -f "${PY_TMP_OUTPUT}"

echo "Done: ${OUTPUT_FILE}"
