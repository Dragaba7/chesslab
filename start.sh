#!/data/data/com.termux/files/usr/bin/bash
# Braces: bash reads this whole block before running it, so an update can
# safely replace this file while it runs.
{
  set -eu
  cd "$(dirname "$0")"
  bash ./update.sh || echo "Update check skipped."
  exec bash ./run.sh
}
