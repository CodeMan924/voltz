"""Allow ``python -m voltz`` to behave like the ``voltz`` command."""

from .cli import main

raise SystemExit(main())
