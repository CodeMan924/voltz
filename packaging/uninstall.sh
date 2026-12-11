#!/usr/bin/env bash
# Remove the per-user Voltz installation on macOS.
set -euo pipefail

APP_SUPPORT="${VOLTZ_HOME:-$HOME/Library/Application Support/Voltz}"
LINK_DIR="${VOLTZ_LINK_DIR:-$HOME/.local/bin}"

rm -f "$LINK_DIR/voltz" "$LINK_DIR/voltz-shell"
rm -rf "$APP_SUPPORT"

echo "Voltz removed from $APP_SUPPORT"
echo "If you added it, delete the '# Voltz command prompt' line from ~/.zprofile."
