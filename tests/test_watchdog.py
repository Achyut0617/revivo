import os
import subprocess
import sys
import threading

import pytest

from revivo.api.watchdog import pid_alive, watch_parent


def dead_pid() -> int:
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def test_own_pid_is_alive():
    assert pid_alive(os.getpid())


def test_finished_process_is_not_alive():
    assert not pid_alive(dead_pid())


def test_nonsense_pids():
    assert not pid_alive(0) and not pid_alive(-5)


def test_calls_on_gone_when_parent_exits():
    gone = threading.Event()
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(0.3)"])
    t = watch_parent(p.pid, gone.set, every=0.05)
    assert not gone.wait(0.1)  # still running
    p.wait()
    assert gone.wait(3)
    t.join(1)
    assert not t.is_alive()


def test_quiet_while_parent_lives():
    gone = threading.Event()
    t = watch_parent(os.getpid(), gone.set, every=0.02)
    assert not gone.wait(0.2)
    t.stop.set()
    t.join(1)


@pytest.mark.parametrize("argv,expected", [(["--api"], None), (["--api", "--parent-pid", "1234"], 1234)])
def test_run_py_passes_parent_pid(monkeypatch, argv, expected):
    import run
    import revivo.api.server as server
    seen = {}
    monkeypatch.setattr(server, "serve", lambda base, port, parent_pid=None: seen.update(port=port, pid=parent_pid))
    run.cli(argv)
    assert seen == {"port": 8765, "pid": expected}


def test_api_mode_does_not_need_tk(monkeypatch):
    import builtins
    import importlib
    real = builtins.__import__

    def no_tk(name, *a, **k):
        if name == "tkinter" or name.startswith("tkinter."):
            raise ImportError("no tk here")
        return real(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", no_tk)
    monkeypatch.delitem(sys.modules, "run", raising=False)
    import revivo.api.server as server
    monkeypatch.setattr(server, "serve", lambda *a, **k: None)
    importlib.import_module("run").cli(["--api"])


def test_engine_exits_when_parent_is_killed(tmp_path):
    """End to end: a parent starts the real engine with --parent-pid, then dies."""
    pytest.importorskip("uvicorn")
    code = (
        "import sys, threading, revivo.api.watchdog as w\n"
        "w.watch_parent(int(sys.argv[1]), every=0.1)\n"
        "threading.Event().wait(30)\n"
    )
    parent = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(0.5)"])
    child = subprocess.Popen([sys.executable, "-c", code, str(parent.pid)],
                             cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    parent.wait()
    assert child.wait(timeout=10) == 0
