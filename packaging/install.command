#!/bin/bash
# Double-click installer for Voltz on macOS.
cd "$(dirname "$0")" || exit 1
bash ./install.sh "$@"
status=$?
echo
read -r -p "Press Enter to close this window..."
exit $status
