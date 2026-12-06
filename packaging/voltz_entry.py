"""Entry point used when PyInstaller bundles Voltz into voltz.exe."""

from voltz.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
