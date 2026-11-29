"""Opt-in deep clean: caches, thumbnails, leftovers of removed apps, brand junk folders.

Photos and media are never touched: DCIM/Pictures/Movies contents (except .thumbnails),
Download, Documents, Music and Android/media are refused whatever the caller passes.
Deleted files cannot be restored, so the GUI/API must confirm before calling clean().
"""
from __future__ import annotations

import json
import posixpath
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from .fixes import StepResult, classify

_SAFE = re.compile(r"^[A-Za-z0-9._/-]+$")
_PKG = r"[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+"
_CACHE = re.compile(rf"^/sdcard/Android/data/({_PKG})/cache$")
_DATA = re.compile(rf"^/sdcard/Android/data/({_PKG})$")
_THUMBS = re.compile(r"^/sdcard/(DCIM|Pictures|Movies)/\.thumbnails$")
# Compared case-insensitively: Android shared storage ignores case (/sdcard/dcim == /sdcard/DCIM).
_NEVER = ("/sdcard/dcim", "/sdcard/pictures", "/sdcard/movies", "/sdcard/download", "/sdcard/documents",
          "/sdcard/music", "/sdcard/android/media", "/sdcard/android/obb", "/sdcard/whatsapp")
_NOT_BRAND = ("/sdcard/android", "/sdcard/android/data")  # whole folders of every app's data


@dataclass
class CleanItem:
    path: str
    kb: int
    kind: str  # cache | thumbnails | leftover | brand

    def to_dict(self) -> dict:
        return asdict(self)


def _under(path: str, root: str) -> bool:
    return path == root or path.startswith(root + "/")


def path_kind(path: str, removed: set[str], brand_paths: list[str]) -> str | None:
    """The allowed kind of `path`, or None if it must not be deleted."""
    if not path or not _SAFE.match(path) or ".." in path.split("/"):
        return None
    norm = posixpath.normpath(path)
    if norm != path.rstrip("/") or not norm.startswith("/sdcard/"):
        return None
    if _THUMBS.match(norm):
        return "thumbnails"
    low = norm.lower()
    if any(_under(low, root) for root in _NEVER):
        return None
    if _CACHE.match(norm):
        return "cache"
    m = _DATA.match(norm)
    if m and m.group(1) in removed:
        return "leftover"
    if (norm in {posixpath.normpath(b) for b in brand_paths} and norm.count("/") >= 3
            and low not in _NOT_BRAND and not any(_under(root, low) for root in _NEVER)):
        return "brand"
    return None


def is_allowed_path(path: str, removed: set[str], brand_paths: list[str]) -> bool:
    return path_kind(path, removed, brand_paths) is not None


def removed_packages(backup_dir: Path) -> set[str]:
    """Every package Revivo uninstalled, from pending and undone backups."""
    backup_dir = Path(backup_dir)
    out: set[str] = set()
    for f in list(backup_dir.glob("fix-*.json")) + list((backup_dir / "undone").glob("fix-*.json")):
        try:
            entries = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.update(e["target"] for e in entries if isinstance(e, dict) and e.get("kind") == "uninstall")
    return out


def _out(adb, cmd: str, timeout: int = 120) -> str:
    try:
        res = adb.shell(cmd, timeout=timeout)
    except Exception:
        return ""
    return res.out if res.ok else ""


def gone_packages(adb, removed: set[str]) -> set[str]:
    """Removed packages that are still not installed: a restored app's data is live data, not a leftover."""
    res = None
    try:
        res = adb.shell("pm list packages --user 0")
    except Exception:
        pass
    if res is None or not res.ok:
        return set()  # can't tell what is installed: treat nothing as a leftover
    installed = {line[8:].strip() for line in res.out.splitlines() if line.startswith("package:")}
    return {p for p in removed if p not in installed}


def scan(adb, brand, removed: set[str]) -> list[CleanItem]:
    gone = gone_packages(adb, removed)
    brand_paths = list(brand.clean_paths) if brand else []
    targets = ["/sdcard/Android/data/*/cache", "/sdcard/DCIM/.thumbnails", "/sdcard/Pictures/.thumbnails",
               "/sdcard/Movies/.thumbnails"]
    targets += [f"/sdcard/Android/data/{p}" for p in sorted(gone)]
    targets += [p for p in brand_paths if _SAFE.match(p)]
    items: list[CleanItem] = []
    for line in _out(adb, "du -sk " + " ".join(targets) + " 2>/dev/null", timeout=300).splitlines():
        parts = line.strip().split("\t", 1) if "\t" in line else line.strip().split(None, 1)
        if len(parts) != 2 or not parts[0].isdigit():
            continue
        kb, path = int(parts[0]), parts[1].strip()
        kind = path_kind(path, gone, brand_paths)
        m = _CACHE.match(path)
        if kind is None or kb <= 0 or (kind == "cache" and m and m.group(1) in gone):
            continue  # a leftover folder already includes its cache
        items.append(CleanItem(path, kb, kind))
    return sorted(items, key=lambda i: (-i.kb, i.path))


def clean(adb, items: list[CleanItem], removed: set[str], brand_paths: list[str],
          progress=lambda msg: None) -> list[StepResult]:
    results: list[StepResult] = []
    for item in items:
        kind = path_kind(item.path, removed, brand_paths)  # never trust the caller's kind
        name = f"Delete {item.path}"
        if kind is None:
            results.append(StepResult(name, "skipped", "Not an allowed clean path; nothing deleted."))
            continue
        cmd = f"rm -rf '{item.path}'" if kind == "leftover" else f"rm -rf '{item.path}'/*"
        progress(name + " ...")
        try:
            res = adb.shell(cmd, timeout=300)
            status = classify(res)
            detail = res.out[:200] or f"freed ~{item.kb // 1024} MB"
        except Exception as e:
            status, detail = "failed", str(e)
        results.append(StepResult(name, status, detail))
    return results
