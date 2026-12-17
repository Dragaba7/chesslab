#!/data/data/com.termux/files/usr/bin/bash
# Pull the newest Chess Lab from GitHub before starting. Offline? Keep the current version.
{
  set -u
  cd "$(dirname "$0")"
  url="$(head -n1 update-source.txt 2>/dev/null | tr -d '[:space:]')"
  [ -n "$url" ] || exit 0
  if ! command -v git >/dev/null; then
    echo "Auto-update needs git. Install it once with: pkg install -y git"
    exit 0
  fi
  # Private repository: put a GitHub token (read-only "Contents" access) in .update-token.
  if [ -s .update-token ]; then
    url="https://x-access-token:$(tr -d '[:space:]' < .update-token)@${url#https://}"
  fi
  [ -d .git ] || git init -q
  before="$(git rev-parse -q --verify HEAD 2>/dev/null || echo none)"
  echo "Checking for Chess Lab updates..."
  if ! timeout 25 git fetch -q --depth 1 "$url" main 2>/dev/null; then
    echo "No connection to GitHub. Starting the version you have."
    exit 0
  fi
  after="$(git rev-parse FETCH_HEAD)"
  if [ "$before" = "$after" ]; then
    echo "Chess Lab is up to date."
    exit 0
  fi
  # Replaces app files with the GitHub version. .venv and your saved
  # positions (stored in the browser) are not touched.
  git reset -q --hard "$after"
  echo "Updated Chess Lab: $(git log -1 --format=%s)"
  if [ "$before" = none ] || ! git diff --quiet "$before" "$after" -- install.sh 2>/dev/null; then
    [ "$before" = none ] || { echo "Installer changed, re-running it..."; bash ./install.sh; }
  fi
  exit 0
}
