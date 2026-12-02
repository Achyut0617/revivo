"""Start the built engine (app/src-tauri/binaries/revivo-engine-*) on its own and check it answers.

Catches a frozen build that can't start (missing modules, missing rulebook) before it is packaged.
"""
from __future__ import annotations

import json
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    exes = sorted((ROOT / "app" / "src-tauri" / "binaries").glob("revivo-engine-*"))
    if not exes:
        raise SystemExit("No built engine; run scripts/build_engine.py first")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    with tempfile.TemporaryDirectory() as data:
        p = subprocess.Popen([str(exes[0]), "--api", "--port", str(port), "--data", data],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        try:
            token_file = Path(data) / ".revivo" / "token"
            for _ in range(120):  # onefile builds unpack themselves first; give them up to 60 s
                if p.poll() is not None:
                    raise SystemExit(f"Engine exited ({p.returncode}):\n{p.stdout.read()}")
                if token_file.exists() and token_file.read_text().strip():
                    req = urllib.request.Request(f"http://127.0.0.1:{port}/devices",
                                                 headers={"X-Revivo-Token": token_file.read_text().strip()})
                    try:
                        with urllib.request.urlopen(req, timeout=2) as r:
                            body = json.load(r)
                        print(f"Engine OK: {body}")
                        return 0
                    except OSError:
                        pass
                time.sleep(0.5)
            raise SystemExit("Engine did not answer within 60 s")
        finally:
            p.kill()
            p.wait()


if __name__ == "__main__":
    sys.exit(main())
