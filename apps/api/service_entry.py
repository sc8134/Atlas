"""PyInstaller entry point for the Atlas background service executable."""

from __future__ import annotations

import sys

from atlas_service.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
