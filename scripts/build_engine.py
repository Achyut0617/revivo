"""Build the engine into one program and put it where the desktop installer picks it up.

    python scripts/build_engine.py

Runs PyInstaller on engine/run.py (console build: the desktop app starts it with no window and
reads its error output) and copies the result to
app/src-tauri/binaries/revivo-engine-<rust target triple>[.exe], the name Tauri's `externalBin`
expects. The installer then ships it next to the app as `revivo-engine[.exe]`.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENGINE = ROOT / "engine"
BINARIES = ROOT / "app" / "src-tauri" / "binaries"
EXE = ".exe" if sys.platform == "win32" else ""


def target_triple() -> str:
    """The Rust host triple, e.g. x86_64-pc-windows-msvc (override with TAURI_TARGET_TRIPLE)."""
    if os.environ.get("TAURI_TARGET_TRIPLE"):
        return os.environ["TAURI_TARGET_TRIPLE"]
    out = subprocess.run(["rustc", "-vV"], capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("host:"):
            return line.split(":", 1)[1].strip()
    raise SystemExit("rustc -vV printed no host triple")


def main() -> int:
    work = ENGINE / "build"
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile",
        "--name", "revivo-engine",
        "--add-data", f"{ENGINE / 'rulebook'}{os.pathsep}rulebook",
        "--collect-submodules", "uvicorn",  # uvicorn picks loops/protocols by name at run time
        "--exclude-module", "tkinter",      # the engine API never opens a window
        "--distpath", str(work / "dist"), "--workpath", str(work / "tmp"), "--specpath", str(work),
        str(ENGINE / "run.py"),
    ], cwd=ENGINE, check=True)
    BINARIES.mkdir(parents=True, exist_ok=True)
    dest = BINARIES / f"revivo-engine-{target_triple()}{EXE}"
    shutil.copy2(work / "dist" / f"revivo-engine{EXE}", dest)
    print(f"Engine ready for the installer: {dest.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
