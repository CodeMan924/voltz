#!/usr/bin/env sh
# Run Voltz from this checkout without installing it.
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PYTHONPATH="$here:$PYTHONPATH" exec python3 -m voltz "$@"
