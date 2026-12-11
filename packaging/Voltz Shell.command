#!/bin/bash
# Open the Voltz command prompt from Finder.
INSTALL_BIN="$HOME/Library/Application Support/Voltz/bin"
if [ -x "$INSTALL_BIN/voltz" ]; then
    exec "$INSTALL_BIN/voltz" shell
fi
if command -v voltz >/dev/null 2>&1; then
    exec voltz shell
fi
echo "Voltz is not installed yet."
echo "Run install.sh (or install.command) from the Voltz download first."
echo
read -r -p "Press Enter to close this window..."
exit 1
