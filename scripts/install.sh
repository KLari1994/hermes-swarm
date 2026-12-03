#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HERMES_HOME="${HERMES_HOME:-$HOME/.hermes}"
TARGET="$HERMES_HOME/plugins/hermes-swarm"
DESKTOP_TARGET="$HERMES_HOME/desktop-plugins/hermes-swarm"

mkdir -p "$HERMES_HOME/plugins" "$DESKTOP_TARGET"

if [[ "${1:-}" == "--copy" ]]; then
  rm -rf "$TARGET"
  cp -R "$REPO_DIR" "$TARGET"
  cp "$REPO_DIR/desktop/plugin.js" "$DESKTOP_TARGET/plugin.js"
  echo "Copied hermes-swarm to $TARGET and $DESKTOP_TARGET/plugin.js"
else
  rm -rf "$TARGET"
  ln -s "$REPO_DIR" "$TARGET"
  ln -sf "$REPO_DIR/desktop/plugin.js" "$DESKTOP_TARGET/plugin.js"
  echo "Symlinked $TARGET -> $REPO_DIR (and desktop plugin.js)"
fi

if command -v hermes >/dev/null 2>&1; then
  echo ""
  echo "Running hermes plugins validate..."
  hermes plugins validate "$TARGET" || true
  echo ""
  echo "Next steps:"
  echo "  1. hermes plugins enable hermes-swarm"
  echo "  2. Restart the Hermes gateway (or Cmd+K -> Restart gateway in Desktop)"
  echo "  3. In Hermes Desktop: Capabilities -> Plugins -> enable Hermes Swarm (Desktop half)"
  echo "  4. Configure models per role in Settings -> Plugins -> Swarm"
fi
