"""Where Revivo keeps reports, backups and `.revivo/` (no GUI imports, so `--api` runs without Tk)."""
from __future__ import annotations

import sys
from pathlib import Path


def app_base() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent
