"""Undo log: every reversible change is written to disk before it is applied."""
from __future__ import annotations

import json
import os
import shutil
from datetime import datetime
from pathlib import Path


class BackupLog:
    def __init__(self, dir: Path):
        self.dir = Path(dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / f"fix-{datetime.now():%Y%m%d-%H%M%S-%f}.json"
        while self.path.exists():  # same microsecond on coarse clocks
            self.path = self.path.with_name(self.path.stem + "x.json")
        self.entries: list[dict] = []

    def record(self, kind: str, target: str, old: str | None) -> None:
        self.entries.append({"kind": kind, "target": target, "old": old})
        write_entries(self.path, self.entries)


def write_entries(path: Path, entries: list[dict]) -> None:
    """Atomic write: a crash never leaves a half-written backup."""
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(entries, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def pending_backups(dir: Path) -> list[Path]:
    d = Path(dir)
    return sorted(d.glob("fix-*.json"), reverse=True) if d.exists() else []


def mark_undone(path: Path) -> None:
    done = path.parent / "undone"
    done.mkdir(exist_ok=True)
    shutil.move(str(path), str(done / path.name))
