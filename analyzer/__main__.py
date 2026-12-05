"""Executable entrypoint for the analyzer package (python -m analyzer)."""

import sys
from analyzer.cli import main

if __name__ == "__main__":
    sys.exit(main())
