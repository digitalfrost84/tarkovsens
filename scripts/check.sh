#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if command -v python3 >/dev/null 2>&1 && python3 -c "import sys" >/dev/null 2>&1; then
  PYTHON="python3"
else
  PYTHON="python"
fi

echo "[1/4] Python syntax check"
"$PYTHON" -m py_compile tarkovsens.py tarkovsens_gui.py tests/test_tarkovsens.py

echo "[2/4] Shell syntax check"
bash -n scripts/check.sh .githooks/pre-push

if command -v ruff >/dev/null 2>&1; then
  echo "[3/4] Ruff static check"
  ruff check --select F,B,E9 tarkovsens.py tarkovsens_gui.py tests/test_tarkovsens.py
else
  echo "[3/4] Ruff not installed, skipping lint"
fi

echo "[4/4] Unit tests"
"$PYTHON" -m unittest discover -s tests -v

echo "[check] Scanning tracked files for accidental secrets"
if git grep -I -n -E '(ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----)' -- . ':!scripts/check.sh' ':!.githooks/pre-push'; then
  echo "ERROR: Potential secret detected in tracked files." >&2
  exit 1
fi

echo "All checks passed."
