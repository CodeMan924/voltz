#!/usr/bin/env bash
# Install Voltz for the current user on macOS.
#
# Works two ways:
#   * next to a native `voltz` binary  -> copies the binary
#   * inside the macOS source tarball  -> installs the bundled Python source
#
# No administrator rights and no third-party packages are required.
set -euo pipefail

NO_PATH=0
for argument in "$@"; do
    case "$argument" in
        --no-path) NO_PATH=1 ;;
        -h|--help)
            cat <<'USAGE'
Install Voltz for the current user on macOS.

Usage: bash install.sh [--no-path]

  --no-path   do not add ~/.local/bin to ~/.zprofile

Environment:
  VOLTZ_HOME       install root (default: ~/Library/Application Support/Voltz)
  VOLTZ_LINK_DIR   where the commands are linked (default: ~/.local/bin)
  VOLTZ_PYTHON     Python 3.10+ to use for a source install (default: python3)
USAGE
            exit 0
            ;;
        *)
            echo "install.sh: unknown option: $argument" >&2
            exit 2
            ;;
    esac
done

SOURCE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_SUPPORT="${VOLTZ_HOME:-$HOME/Library/Application Support/Voltz}"
BIN="$APP_SUPPORT/bin"
SHARE="$APP_SUPPORT/share"
LINK_DIR="${VOLTZ_LINK_DIR:-$HOME/.local/bin}"
PYTHON_BIN="${VOLTZ_PYTHON:-python3}"

# ---------------------------------------------------------------------------
# A native binary needs no Python.  The source tarball does.
# ---------------------------------------------------------------------------
NATIVE=0
if [ -f "$SOURCE/voltz" ] && [ -x "$SOURCE/voltz" ]; then
    NATIVE=1
else
    if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
        echo "Voltz needs Python 3.10 or newer." >&2
        echo "Install it from https://www.python.org/downloads/macos/ or with: brew install python" >&2
        exit 1
    fi
    if ! "$PYTHON_BIN" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'; then
        echo "Python 3.10 or newer is required; found $("$PYTHON_BIN" -V 2>&1)." >&2
        exit 1
    fi
fi

mkdir -p "$BIN" "$SHARE" "$LINK_DIR"

if [ "$NATIVE" -eq 1 ]; then
    echo "Installing the native Voltz binary..."
    cp "$SOURCE/voltz" "$BIN/voltz"
    chmod +x "$BIN/voltz"
    if command -v xattr >/dev/null 2>&1; then
        xattr -dr com.apple.quarantine "$BIN/voltz" 2>/dev/null || true
    fi

    for item in examples addons docs assets; do
        if [ -d "$SOURCE/$item" ]; then
            rm -rf "$SHARE/$item"
            cp -R "$SOURCE/$item" "$SHARE/$item"
        fi
    done
    for item in README.md LICENSE; do
        if [ -f "$SOURCE/$item" ]; then
            cp "$SOURCE/$item" "$SHARE/$item"
        fi
    done
else
    echo "Installing Voltz from the bundled source..."
    rm -rf "$SHARE/src"
    mkdir -p "$SHARE/src"

    # resource_path() looks next to the voltz package, so keep examples,
    # addons and docs alongside it.
    for item in voltz examples addons docs assets; do
        if [ -e "$SOURCE/$item" ]; then
            cp -R "$SOURCE/$item" "$SHARE/src/$item"
        fi
    done
    for item in README.md LICENSE; do
        if [ -f "$SOURCE/$item" ]; then
            cp "$SOURCE/$item" "$SHARE/src/$item"
        fi
    done
    find "$SHARE/src" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
    find "$SHARE/src" -name '*.pyc' -delete 2>/dev/null || true
fi

# ---------------------------------------------------------------------------
# Launchers
# ---------------------------------------------------------------------------
if [ "$NATIVE" -eq 0 ]; then
    cat > "$BIN/voltz" <<WRAPPER
#!/bin/sh
PYTHONPATH="$SHARE/src\${PYTHONPATH:+:\$PYTHONPATH}"
export PYTHONPATH
exec "$PYTHON_BIN" -m voltz "\$@"
WRAPPER
    chmod +x "$BIN/voltz"
fi

cat > "$BIN/voltz-shell" <<WRAPPER
#!/bin/sh
exec "$BIN/voltz" shell "\$@"
WRAPPER
chmod +x "$BIN/voltz-shell"

ln -sf "$BIN/voltz" "$LINK_DIR/voltz"
ln -sf "$BIN/voltz-shell" "$LINK_DIR/voltz-shell"

if [ -f "$SOURCE/uninstall.sh" ]; then
    cp "$SOURCE/uninstall.sh" "$APP_SUPPORT/uninstall.sh"
    chmod +x "$APP_SUPPORT/uninstall.sh"
fi

# ---------------------------------------------------------------------------
# PATH
# ---------------------------------------------------------------------------
if [ "$NO_PATH" -eq 0 ]; then
    case ":$PATH:" in
        *":$LINK_DIR:"*) ;;
        *)
            if [ "$LINK_DIR" = "$HOME/.local/bin" ]; then
                PROFILE="$HOME/.zprofile"
                touch "$PROFILE"
                if ! grep -Fq '# Voltz command prompt' "$PROFILE"; then
                    {
                        echo ""
                        echo "# Voltz command prompt"
                        echo 'export PATH="$HOME/.local/bin:$PATH"'
                    } >> "$PROFILE"
                    echo "Added $LINK_DIR to PATH in $PROFILE"
                fi
            fi
            ;;
    esac
fi

echo ""
echo "Voltz installed to $BIN"
echo ""
echo "Try:"
echo "  $LINK_DIR/voltz --version"
echo "  $LINK_DIR/voltz shell"
echo "  $LINK_DIR/voltz examples/hello.voltz"
echo ""
if [ "$NO_PATH" -eq 0 ]; then
    echo "Open a new terminal, or run this first:"
    echo "  export PATH=\"$LINK_DIR:\$PATH\""
    echo ""
fi
echo "Uninstall later with:"
echo "  bash \"$APP_SUPPORT/uninstall.sh\""
