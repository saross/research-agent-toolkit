# /// script
# requires-python = ">=3.11"
# dependencies = ["pymupdf>=1.24.3"]
# ///
"""Start `annobib` with the one package it needs. The shell script `../annobib` runs it."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from annobib.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
