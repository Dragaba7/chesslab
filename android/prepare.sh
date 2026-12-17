#!/usr/bin/env bash
# Copy the Python app, the chess library and a Stockfish binary into the Android project.
# Usage: bash android/prepare.sh /path/to/stockfish-android-armv8
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(dirname "$here")"
py="$here/app/src/main/python"
libs="$here/app/src/main/jniLibs/arm64-v8a"
rm -rf "$py" "$libs"
mkdir -p "$py" "$libs"
cp -r "$root/engines" "$root/webapp" "$here/python/chesslab_android.py" "$py/"
find "$py" -name __pycache__ -prune -exec rm -rf {} +
# python-chess is pure Python; ship the copy bundled in source/ instead of using pip.
tar -xzf "$root"/source/chess-*.tar.gz -C "$py" --strip-components=1 --wildcards '*/chess/*'
if [ -n "${1:-}" ]; then
  cp "$1" "$libs/libstockfish.so"
  chmod 755 "$libs/libstockfish.so"
fi
echo "Prepared Python sources in $py and Stockfish in $libs"
