#!/usr/bin/env python3
"""`python3 -m wowdb2` entry point (see wowdb2/cli.py)."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
