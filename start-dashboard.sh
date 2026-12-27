#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"

if command -v python3 >/dev/null 2>&1; then
  PYTHON="python3"
elif command -v python >/dev/null 2>&1 && python -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >/dev/null 2>&1; then
  PYTHON="python"
else
  echo "Python 3.8+ is required to run the dashboard." >&2
  echo "Install Python 3 from https://www.python.org/downloads/ and run this script again." >&2
  exit 1
fi

exec "$PYTHON" "$DIR/scripts/stand.py" dashboard "$@"
