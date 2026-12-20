#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
export PYTHONUTF8=1
export PYTHONUNBUFFERED=1
python3 run.py "$@"
