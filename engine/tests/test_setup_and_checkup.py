"""ADB download for every OS, the /setup/adb job, the ADB flag on /devices, and /checkup."""
import io
import sys
import zipfile

import pytest
from fastapi.testclient import TestClient

from revivo.api.server import NO_ADB, create_app
from revivo.engine.adb import adb_name, download_platform_tools, local_adb, platform_tools_url
from tests.test_api import H, RB, TOKEN, phone, setup, wait  # noqa: F401  (setup is a fixture)


def test_platform_tools_url_per_os():
    assert platform_tools_url("win32").endswith("platform-tools-latest-windows.zip")
    assert platform_tools_url("darwin").endswith("platform-tools-latest-darwin.zip")
    assert platform_tools_url("linux").endswith("platform-tools-latest-linux.zip")
    assert adb_name("win32") == "adb.exe" and adb_name("linux") == "adb"


def fake_zip(entries: dict[str, bytes]):
    def fetch(url, dest):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for name, data in entries.items():
                z.writestr(name, data)
        dest.write_bytes(buf.getvalue())
    return fetch


def test_download_unzips_into_tools_and_cleans_up(tmp_path):
    name = f"platform-tools/{adb_name()}"
    path = download_platform_tools(tmp_path, fetch=fake_zip({name: b"bin", "platform-tools/fastboot": b"x"}))
    assert path == str(local_adb(tmp_path))
    assert not (tmp_path / "tools" / "platform-tools.zip").exists()
    if sys.platform != "win32":
        assert local_adb(tmp_path).stat().st_mode & 0o111


def test_download_refuses_zip_slip(tmp_path):
    with pytest.raises(RuntimeError, match="Unsafe path"):
        download_platform_tools(tmp_path, fetch=fake_zip({"../../evil": b"x"}))
    assert not (tmp_path.parent / "evil").exists()


def test_download_without_adb_inside_fails(tmp_path):
    with pytest.raises(RuntimeError, match="adb was not inside"):
        download_platform_tools(tmp_path, fetch=fake_zip({"platform-tools/readme": b"x"}))


def client_with(tmp_path, found, downloader=None):
    state = {"adb": phone(), "found": found}
    app = create_app(lambda: state["adb"], RB, tmp_path, TOKEN,
                     adb_finder=lambda: state["found"], adb_downloader=downloader)
    return TestClient(app, base_url="http://127.0.0.1:8765"), state


def test_devices_reports_missing_adb(tmp_path):
    c, _ = client_with(tmp_path, None)
    d = c.get("/devices", headers=H).json()
    assert d == {"serial": None, "message": NO_ADB, "adb": False}


def test_devices_flags_adb_present(setup):
    client, state, _ = setup
    assert client.get("/devices", headers=H).json()["adb"] is True
    state["adb"] = None
    d = client.get("/devices", headers=H).json()
    assert d["adb"] is True and d["serial"] is None


def test_setup_adb_job_downloads_once(tmp_path):
    calls = []

    def dl(log):
        log("Downloaded 100% of 7.0 MB")
        calls.append(1)
        state["found"] = "/x/adb"
        return "/x/adb"

    c, state = client_with(tmp_path, None, dl)
    j = wait(c, c.post("/setup/adb", headers=H).json()["job"])
    assert j["status"] == "done" and j["results"][0]["status"] == "ok"
    assert any("ADB ready" in line for line in j["log"])
    assert "Downloaded 100% of 7.0 MB" in j["log"]
    assert c.post("/setup/adb", headers=H).status_code == 409  # already installed now
    assert calls == [1]


def test_setup_adb_failure_is_a_job_error(tmp_path):
    def dl(log):
        raise OSError("no internet")

    c, _ = client_with(tmp_path, None, dl)
    j = wait(c, c.post("/setup/adb", headers=H).json()["job"])
    assert j["status"] == "error" and "no internet" in j["log"][-1]


def test_setup_adb_unsupported_without_downloader(setup):
    client, _, _ = setup
    assert client.post("/setup/adb", headers=H).status_code == 501
    assert client.post("/setup/adb").status_code == 401  # token still required


def test_checkup_reads_once_returns_advice_and_saves(setup):
    client, state, base = setup
    before = len(state["adb"].calls) if hasattr(state["adb"], "calls") else None
    r = client.post("/checkup", headers=H)
    assert r.status_code == 200
    body = r.json()
    assert body["report"]["device"]["brand_id"] == "xiaomi"
    assert body["advice"] is not None and "suggestions" in body["advice"]
    saved = base / "reports" / body["saved"]
    assert saved.exists() and saved.name.endswith("-check.txt")
    assert "Score:" in body["text"] and body["text"] == saved.read_text(encoding="utf-8")
    assert client.get("/reports", headers=H).json() == [body["saved"]]
    if before is not None:  # one CHECK worth of getprop, not two
        getprops = [c for c in state["adb"].calls[before:] if c.startswith("getprop")]
        assert len(getprops) <= 1


def test_checkup_needs_phone(setup):
    client, state, _ = setup
    state["adb"] = None
    assert client.post("/checkup", headers=H).status_code == 409


def test_run_py_passes_data_folder(monkeypatch, tmp_path):
    import run
    seen = {}
    monkeypatch.setattr("revivo.api.server.serve", lambda base, port, pid: seen.update(base=base, port=port, pid=pid))
    run.cli(["--api", "--port", "9001", "--parent-pid", "7", "--data", str(tmp_path)])
    assert seen == {"base": tmp_path, "port": 9001, "pid": 7}


def test_progress_logger_logs_each_quarter_once():
    from revivo.engine.adb import progress_logger
    lines = []
    hook = progress_logger(lines.append)
    total = 4 * 1048576
    for blocks in range(0, 4097):
        hook(blocks, 1024, total)
    hook(1, 1024, -1)  # unknown size: silent
    assert lines == [f"Downloaded {p}% of 4.0 MB" for p in (25, 50, 75, 100)]


def test_download_with_log_passes_a_progress_hook(tmp_path):
    seen, lines = {}, []
    inner = fake_zip({f"platform-tools/{adb_name()}": b"bin"})

    def fetch(url, dest, hook=None):
        seen["hook"] = hook
        hook(1, 10, 10)
        inner(url, dest)

    download_platform_tools(tmp_path, fetch=fetch, log=lines.append)
    assert seen["hook"] is not None
    assert lines == ["Downloaded 25% of 0.0 MB", "Downloaded 50% of 0.0 MB", "Downloaded 75% of 0.0 MB",
                     "Downloaded 100% of 0.0 MB", "Unpacking..."]
