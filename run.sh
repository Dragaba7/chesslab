#!/data/data/com.termux/files/usr/bin/bash
set -eu
cd "$(dirname "$0")"
export STOCKFISH_EXECUTABLE="$(command -v stockfish)"
export PYTHONPATH="$PWD/android_compat${PYTHONPATH:+:$PYTHONPATH}"
echo 'Open http://127.0.0.1:8765/ in your phone browser.'
exec .venv/bin/python -u ChessLab.py --no-browser
