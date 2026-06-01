#!/usr/bin/env bash
set -euo pipefail

REPO_URL="${STS_COACH_REPO_URL:-https://github.com/ericfode/slay-the-spire-run-coach}"
BRANCH="${STS_COACH_BRANCH:-main}"
HERMES_HOME_DIR="${HERMES_HOME:-$HOME/.hermes}"
DEST="$HERMES_HOME_DIR/skills/gaming/slay-the-spire-run-coach"
SCRIPT_PATH="${BASH_SOURCE:-$0}"
SCRIPT_DIR="$(cd "$(dirname "$SCRIPT_PATH")" 2>/dev/null && pwd || pwd)"
LOCAL_SRC="$SCRIPT_DIR/slay-the-spire-run-coach"
TMP_DIR=""

cleanup() {
  if [[ -n "${TMP_DIR:-}" && -d "$TMP_DIR" ]]; then
    rm -rf "$TMP_DIR"
  fi
}
trap cleanup EXIT

if [[ -d "$LOCAL_SRC" ]]; then
  SRC="$LOCAL_SRC"
else
  if ! command -v curl >/dev/null 2>&1; then
    echo "curl is required for one-line installation. Install curl or clone the repository." >&2
    exit 1
  fi
  if ! command -v tar >/dev/null 2>&1; then
    echo "tar is required for one-line installation. Install tar or clone the repository." >&2
    exit 1
  fi
  TMP_DIR="$(mktemp -d)"
  ARCHIVE="$TMP_DIR/slay-the-spire-run-coach.tar.gz"
  echo "Downloading $REPO_URL/archive/refs/heads/$BRANCH.tar.gz"
  curl -fsSL "$REPO_URL/archive/refs/heads/$BRANCH.tar.gz" -o "$ARCHIVE"
  tar -xzf "$ARCHIVE" -C "$TMP_DIR"
  SRC="$(find "$TMP_DIR" -maxdepth 2 -type d -name slay-the-spire-run-coach | head -1)"
  if [[ -z "$SRC" || ! -d "$SRC" ]]; then
    echo "Downloaded archive did not contain slay-the-spire-run-coach skill directory." >&2
    exit 1
  fi
fi

mkdir -p "$(dirname "$DEST")"

if [[ -e "$DEST" ]]; then
  TS="$(date +%Y%m%d-%H%M%S)"
  BACKUP="$DEST.backup-$TS"
  echo "Existing skill found; moving it to: $BACKUP"
  mv "$DEST" "$BACKUP"
fi

cp -R "$SRC" "$DEST"
chmod +x "$DEST/scripts/analyze_sts_runs.py" 2>/dev/null || true

echo "Installed slay-the-spire-run-coach to: $DEST"
echo
if command -v hermes >/dev/null 2>&1; then
  echo "Next: start a fresh Hermes session and ask:"
  echo "  Load the slay-the-spire-run-coach skill and analyze my Slay the Spire runs."
  echo
  echo "Or run:"
  echo "  hermes -s slay-the-spire-run-coach"
else
  echo "Hermes was not found on PATH. Install Hermes first:"
  echo "  https://hermes-agent.nousresearch.com/docs"
fi

echo
echo "Manual analyzer smoke test:"
echo "  python3 \"$DEST/scripts/analyze_sts_runs.py\" --list-paths"
