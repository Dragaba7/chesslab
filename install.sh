#!/data/data/com.termux/files/usr/bin/bash
set -eu
cd "$(dirname "$0")"
command -v pkg >/dev/null || { echo 'Run this installer inside Termux on Android.'; exit 1; }
pkg install -y python python-psutil stockfish git
python -m venv --system-site-packages .venv
.venv/bin/python -m pip install 'chess==1.11.2'
echo 'Installed. Start Chess Lab with: bash start.sh'
