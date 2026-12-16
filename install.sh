#!/bin/sh
# One-command Linux/macOS launcher for the ZV-1 2.01 Min SS installer.
# Usage: ./install.sh review | apply | restore [--yes]
set -eu
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
VENV="$HERE/.venv"
PY="$VENV/bin/python"
if [ ! -x "$PY" ]; then
  PYTHON=${PYTHON:-python3}
  "$PYTHON" -m venv "$VENV"
fi
REQ="$HERE/requirements.txt"
MARK="$VENV/.minss-requirements.sha256"
NEW=$(sha256sum "$REQ" | awk '{print $1}')
OLD=$(cat "$MARK" 2>/dev/null || true)
if [ "$NEW" != "$OLD" ]; then
  "$PY" -m pip install --disable-pip-version-check --upgrade pip
  "$PY" -m pip install --disable-pip-version-check -r "$REQ"
  echo "$NEW" > "$MARK"
fi
exec "$PY" "$HERE/tools/minss_installer.py" "$@"
