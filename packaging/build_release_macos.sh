#!/usr/bin/env bash
# Build the native macOS release: wheel, source archive, voltz binary and tarball.
#
# Run this on macOS.  The resulting tarball matches the machine's
# architecture (arm64 on Apple Silicon, x86_64 on Intel).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

SKIP_TESTS=0
for argument in "$@"; do
    case "$argument" in
        --skip-tests) SKIP_TESTS=1 ;;
        -h|--help)
            echo "Usage: bash packaging/build_release_macos.sh [--skip-tests]"
            exit 0
            ;;
        *)
            echo "unknown option: $argument" >&2
            exit 2
            ;;
    esac
done

PYTHON="${PYTHON:-python3}"
VERSION="$("$PYTHON" -c 'import voltz; print(voltz.__version__)')"
ARCH="$(uname -m)"
case "$ARCH" in
    arm64) ;;
    x86_64|amd64) ARCH="x64" ;;
    *)
        echo "Unsupported architecture: $ARCH" >&2
        exit 1
        ;;
esac

if ! "$PYTHON" -c 'import build, PyInstaller' >/dev/null 2>&1; then
    echo "Missing build tools. Install them with:" >&2
    echo "  $PYTHON -m pip install --upgrade build pyinstaller" >&2
    exit 1
fi

echo "Building Voltz $VERSION for macOS ($ARCH)"

if [ "$SKIP_TESTS" -eq 0 ]; then
    "$PYTHON" -m unittest discover -s tests
fi

rm -rf build dist release
mkdir -p dist release

echo "Building wheel and source archive..."
"$PYTHON" -m build --no-isolation --outdir dist

echo "Building the standalone voltz binary..."
"$PYTHON" -m PyInstaller \
    --noconfirm \
    --clean \
    --onefile \
    --console \
    --name voltz \
    --distpath "$ROOT/build/release" \
    --workpath "$ROOT/build/pyinstaller" \
    --specpath "$ROOT/build" \
    --paths "$ROOT" \
    --add-data "$ROOT/examples:examples" \
    --add-data "$ROOT/addons:addons" \
    --add-data "$ROOT/docs:docs" \
    --add-data "$ROOT/README.md:." \
    --hidden-import voltz.ide \
    --hidden-import voltz.ide_app \
    --hidden-import voltz.gui \
    --hidden-import voltz.game \
    --hidden-import voltz.game3d \
    --hidden-import voltz.repl \
    --hidden-import voltz.shell \
    --hidden-import voltz.lexer \
    "$ROOT/packaging/voltz_entry.py"

STAGE="release/Voltz-$VERSION-macos-$ARCH"
mkdir -p "$STAGE"

cp "$ROOT/build/release/voltz" "$STAGE/voltz"
chmod +x "$STAGE/voltz"
for item in examples addons docs assets; do
    cp -R "$ROOT/$item" "$STAGE/"
done
cp "$ROOT/README.md" "$ROOT/LICENSE" "$STAGE/"
for script in install.sh uninstall.sh install.command "Voltz Shell.command"; do
    cp "$ROOT/packaging/$script" "$STAGE/$script"
    chmod +x "$STAGE/$script"
done

echo "Creating the tarball..."
TARBALL="release/Voltz-$VERSION-macos-$ARCH.tar.gz"
tar -C "$ROOT/release" -czf "$TARBALL" "Voltz-$VERSION-macos-$ARCH"

cp "$ROOT"/dist/* "$ROOT/release/"

if command -v shasum >/dev/null 2>&1; then
    (cd "$ROOT/release" && shasum -a 256 "$(basename "$TARBALL")" > "$(basename "$TARBALL").sha256")
fi

echo ""
echo "Release ready in $ROOT/release"
ls -lh "$ROOT/release"
