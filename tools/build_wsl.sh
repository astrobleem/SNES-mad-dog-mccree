#!/usr/bin/env bash
# WSLENV converts SOURCE_DISC to a Linux path before this script starts.
set -eu
cd "$(dirname "$0")/.."
if [ ! -e "$SOURCE_DISC" ]; then
    echo "Cannot open the disc in WSL at $SOURCE_DISC" >&2
    exit 1
fi
for tool in make python3 ffmpeg; do
    command -v "$tool" >/dev/null || { echo "Install $tool inside WSL first." >&2; exit 1; }
done
if ! python3 -c 'import sys, numpy, PIL; sys.exit(sys.version_info < (3,10))' 2>/dev/null; then
    if [ ! -x .venv/bin/python3 ]; then
        python3 -m venv .venv
    fi
    .venv/bin/python3 -m pip install -r requirements.txt
    export PYTHON=.venv/bin/python3
fi
exec make -j4 game
