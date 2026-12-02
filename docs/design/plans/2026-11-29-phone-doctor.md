# Phone Doctor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A one-click Windows app that checks a Redmi Note 11T 5G (HyperOS) over USB, applies safe no-root speed fixes, and undoes them.

**Architecture:** A thin `Adb` wrapper runs `adb shell` commands; pure parser functions turn command output into a report dict; fix steps log every reversible change to a JSON backup before applying it; a Tkinter GUI calls these on a worker thread. All logic is tested against a `FakeAdb` that returns canned output, so no phone is needed for tests.

**Tech Stack:** Python 3.12, stdlib only at runtime (subprocess, tkinter, json, urllib, zipfile), pytest for tests, PyInstaller for the `.exe`.

**Spec:** `docs/superpowers/specs/2026-11-29-phone-doctor-design.md`

## Global Constraints

- Target: Redmi Note 11T 5G (`evergo`), HyperOS 1.0.1.0.TGBINXM, Android 13, 64 GB / 6 GB.
- No root, no bootloader unlock. Only `adb` shell-user commands.
- Removal is always `pm uninstall -k --user 0 <pkg>`; restore is `cmd package install-existing <pkg>`.
- Never remove anything that breaks calls, SMS, camera, settings, security, Play Store, launcher, keyboard, package installer, or the updater (enforced by `PROTECTED` in `bloat.py`).
- Never delete user files; large files/apps are only reported.
- Every reversible change is written to the backup log **before** it is applied.
- One failing fix step never stops the others; failures are reported per step.
- ADB: use one already on PATH, else `tools/platform-tools/adb.exe`, else download `https://dl.google.com/android/repository/platform-tools-latest-windows.zip` into `tools/`.
- Run tests with `python -m pytest -q` from the project root.

## Review Focus

1. **Phone not ready** (no device, `unauthorized`, `offline`, or 2+ devices) → GUI shows a plain message with the fix ("accept the prompt on your phone"), buttons don't crash. *Test in Task 1.*
2. **HyperOS blocks a command** (`SecurityException` / "Permission denial" because "USB debugging (Security settings)" is off) → that step reads `blocked` with that hint; other steps continue. *Test in Task 4.*
3. **Missing or odd output** (sysfs battery file denied, setting returns `null`, empty diskstats) → that field is `None`/"unavailable", score still computes. *Test in Task 2.*
4. **Fix run twice, then Undo** → original values (e.g. animation 1.0) are restored, not the 0.5 from the first fix. *Test in Task 4.*
5. **Undo with nothing to undo / package already restored** → reports "nothing to undo" or per-item result, no crash. *Test in Task 4.*

---

## File Structure

```
run.py                        # entry point: from phone_doctor.app import main; main()
phone_doctor/__init__.py
phone_doctor/adb.py           # find/download adb, Adb class, device state
phone_doctor/checks.py        # parsers, run_checks(), compute_score()
phone_doctor/bloat.py         # load bloat list, PROTECTED guard
phone_doctor/bloat_hyperos.json
phone_doctor/backup.py        # BackupLog: record/save/list/mark undone
phone_doctor/fixes.py         # run_fixes(), undo_all(), StepResult
phone_doctor/report.py        # format_report(), save_report()
phone_doctor/app.py           # Tkinter GUI
tests/fake_adb.py             # FakeAdb
tests/test_*.py
```

---

### Task 1: Project setup + ADB wrapper

**Files:**
- Create: `run.py`, `phone_doctor/__init__.py`, `phone_doctor/adb.py`, `tests/fake_adb.py`, `tests/test_adb.py`, `.gitignore` (`tools/`, `backups/`, `reports/`, `build/`, `dist/`, `*.spec`, `__pycache__/`)

**Interfaces:**
- Produces:
  - `@dataclass CmdResult(ok: bool, out: str)`
  - `class Adb(adb_path: str, serial: str | None = None)` with `shell(cmd: str, timeout: int = 60) -> CmdResult` and `devices() -> list[tuple[str, str]]` (serial, state)
  - `parse_devices(text: str) -> list[tuple[str, str]]`
  - `device_status(devices: list[tuple[str, str]]) -> tuple[str | None, str]` → (serial or None, human message)
  - `find_adb(base: Path) -> str | None`; `download_platform_tools(base: Path) -> str`
  - `tests/fake_adb.py`: `FakeAdb(responses: dict[str, str | CmdResult])` — `shell(cmd)` returns the response whose key is a prefix of `cmd` (longest match), else `CmdResult(False, "unknown")`; records every call in `.calls: list[str]`.

- [ ] **Step 1:** `git init`, `python -m pip install pytest pyinstaller`, create `.gitignore` and empty package files.
- [ ] **Step 2: Write failing tests** in `tests/test_adb.py`:

```python
def test_parse_devices():
    out = "List of devices attached\nabc123\tdevice\nxyz\tunauthorized\n\n"
    assert parse_devices(out) == [("abc123", "device"), ("xyz", "unauthorized")]

def test_status_no_device():
    assert device_status([]) == (None, "No phone found. Connect USB and turn on USB debugging.")

def test_status_unauthorized():
    serial, msg = device_status([("xyz", "unauthorized")])
    assert serial is None and "Allow USB debugging" in msg

def test_status_offline():
    serial, msg = device_status([("xyz", "offline")])
    assert serial is None and "reconnect" in msg.lower()

def test_status_multiple():
    serial, msg = device_status([("a", "device"), ("b", "device")])
    assert serial is None and "only one phone" in msg.lower()

def test_status_ok():
    assert device_status([("abc", "device")]) == ("abc", "Connected (abc)")

def test_find_adb_local(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda _: None)
    exe = tmp_path / "tools" / "platform-tools" / "adb.exe"
    exe.parent.mkdir(parents=True); exe.write_text("")
    assert find_adb(tmp_path) == str(exe)
```

- [ ] **Step 3:** Run `python -m pytest tests/test_adb.py -q` → FAIL (import error).
- [ ] **Step 4:** Implement `adb.py`. `Adb.shell` runs `[adb_path, "-s", serial, "shell", cmd]` with `subprocess.run(capture_output=True, text=True, timeout=timeout, creationflags=CREATE_NO_WINDOW on Windows)`; `ok = returncode == 0`; `out = stdout + stderr` stripped; timeout → `CmdResult(False, "timed out")`. `download_platform_tools` downloads the zip with `urllib.request`, extracts to `base/"tools"`, returns the adb.exe path. `find_adb` checks `shutil.which("adb")` first.
- [ ] **Step 5:** Run tests → PASS.
- [ ] **Step 6:** Commit `feat: adb wrapper and device status`.

---

### Task 2: Health checks + score

**Files:**
- Create: `phone_doctor/checks.py`, `tests/test_checks.py`

**Interfaces:**
- Consumes: `Adb.shell` (or `FakeAdb`), `CmdResult`
- Produces:
  - `parse_df(text) -> tuple[int, int] | None` (used_kb, total_kb) from `df -k /data`
  - `parse_meminfo(text) -> tuple[int, int] | None` (total_kb, available_kb)
  - `parse_battery(text) -> dict` keys `level` (int), `temp_c` (float, from tenths), `health` (str: map 2→"good", 3→"overheat", 4→"dead", 5→"over voltage", 7→"cold", else "unknown")
  - `battery_capacity_pct(full: str, design: str) -> int | None` (round(full/design*100); None if not numeric or design 0)
  - `parse_thermal(text) -> int | None` from line `Thermal Status: N`
  - `parse_anim(value: str) -> float` (`"null"`/empty → 1.0)
  - `parse_diskstats(text) -> list[tuple[str, int]]` top 10 (package, bytes) by size, from `Package Names: [...]` and `App Sizes: [...]` lines; `[]` if missing
  - `run_checks(adb, bloat_pkgs: list[str]) -> dict` with keys: `storage_used_kb, storage_total_kb, storage_pct, ram_total_kb, ram_avail_kb, battery (dict), battery_capacity_pct, thermal_status, anim (dict of 3 keys→float), bloat_present (list[str]), top_apps (list), score (int)`
  - `compute_score(report: dict) -> int`

Commands used by `run_checks`: `df -k /data`, `cat /proc/meminfo`, `dumpsys battery`, `cat /sys/class/power_supply/battery/charge_full`, `cat /sys/class/power_supply/battery/charge_full_design`, `dumpsys thermalservice`, `settings get global window_animation_scale` (+ `transition_animation_scale`, `animator_duration_scale`), `pm list packages` (lines `package:<name>`), `dumpsys diskstats`.

Score rules (start 100, clamp 0–100): storage_pct >90 −40, >85 −25, >75 −10; battery_capacity_pct <80 −15; thermal_status ≥2 −10; −min(20, len(bloat_present)); ram_avail/ram_total <0.15 −10. A `None` field costs nothing.

- [ ] **Step 1: Write failing tests:**

```python
DF = "Filesystem 1K-blocks Used Available Use% Mounted on\n/dev/block/dm-8 52000000 45000000 7000000 87% /data"
def test_parse_df(): assert parse_df(DF) == (45000000, 52000000)
def test_parse_df_garbage(): assert parse_df("df: /data: Permission denied") is None
def test_parse_meminfo(): assert parse_meminfo("MemTotal: 5800000 kB\nMemFree: 1 kB\nMemAvailable: 900000 kB") == (5800000, 900000)
def test_parse_battery(): assert parse_battery("  level: 64\n  health: 2\n  temperature: 352\n") == {"level": 64, "temp_c": 35.2, "health": "good"}
def test_capacity(): assert battery_capacity_pct("3900000", "5000000") == 78
def test_capacity_denied(): assert battery_capacity_pct("cat: Permission denied", "5000000") is None
def test_thermal(): assert parse_thermal("Thermal Status: 2\n") == 2
def test_anim_null(): assert parse_anim("null") == 1.0
def test_diskstats_missing(): assert parse_diskstats("") == []
def test_diskstats():
    t = 'Package Names: ["a","b"]\nApp Sizes: [100,300]\n'
    assert parse_diskstats(t) == [("b", 300), ("a", 100)]

def test_score_full_storage_and_bloat():
    r = {"storage_pct": 92, "battery_capacity_pct": 78, "thermal_status": 0,
         "bloat_present": ["x"] * 25, "ram_total_kb": 100, "ram_avail_kb": 50}
    assert compute_score(r) == 100 - 40 - 15 - 20
def test_score_all_unknown():
    assert compute_score({"storage_pct": None, "battery_capacity_pct": None, "thermal_status": None,
                          "bloat_present": [], "ram_total_kb": None, "ram_avail_kb": None}) == 100

def test_run_checks_with_fake():   # Review Focus 3: denied sysfs → None, still a score
    fake = FakeAdb({"df -k /data": DF, "cat /proc/meminfo": "MemTotal: 100 kB\nMemAvailable: 50 kB",
                    "dumpsys battery": "level: 50\nhealth: 2\ntemperature: 300",
                    "cat /sys/class/power_supply": CmdResult(False, "Permission denied"),
                    "dumpsys thermalservice": "Thermal Status: 0", "settings get": "null",
                    "pm list packages": "package:com.miui.msa.global\npackage:com.android.phone",
                    "dumpsys diskstats": ""})
    r = run_checks(fake, ["com.miui.msa.global", "com.mi.globalbrowser"])
    assert r["battery_capacity_pct"] is None
    assert r["bloat_present"] == ["com.miui.msa.global"]
    assert r["storage_pct"] == 87 and isinstance(r["score"], int)
```

- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement `checks.py`. `storage_pct = round(used/total*100)`.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: health checks and score`.

---

### Task 3: Bloat list + backup log

**Files:**
- Create: `phone_doctor/bloat.py`, `phone_doctor/bloat_hyperos.json`, `phone_doctor/backup.py`, `tests/test_bloat.py`, `tests/test_backup.py`

**Interfaces:**
- Produces:
  - JSON format: `[{"package": str, "action": "remove" | "restrict", "reason": str}]`
  - `PROTECTED: frozenset[str]` — at least: `com.android.phone, com.android.mms, com.google.android.apps.messaging, com.android.camera, com.android.settings, com.miui.securitycenter, com.miui.securitycore, com.android.vending, com.miui.home, com.google.android.gms, com.android.updater, com.miui.packageinstaller, com.google.android.packageinstaller, com.google.android.inputmethod.latin, com.android.systemui, com.android.contacts, com.google.android.dialer, com.xiaomi.joyose`; plus any package starting `com.android.providers.`
  - `load_bloat(path: Path | None = None) -> list[dict]` — default path is the bundled JSON (use `sys._MEIPASS` when frozen); raises `ValueError` naming the package if any entry is protected or `action` invalid.
  - `class BackupLog(dir: Path)`: `record(kind: str, target: str, old: str | None) -> None` appends and immediately writes `backups/fix-YYYYmmdd-HHMMSS.json`; `kinds: "uninstall" | "anim" | "appops"`.
  - `pending_backups(dir: Path) -> list[Path]` newest first (excludes `dir/"undone"`); `mark_undone(path: Path) -> None` moves it to `dir/"undone"/`.

Starter list (implementer may add more, each with a reason; all are ads, analytics, or preinstalled extras on HyperOS India):
`remove`: `com.miui.msa.global` (system ads), `com.miui.analytics`, `com.miui.daemon`, `com.xiaomi.mipicks` (GetApps), `com.mi.globalbrowser`, `com.miui.videoplayer`, `com.miui.player`, `com.miui.yellowpage`, `com.miui.hybrid`, `com.miui.bugreport`, `com.miui.miservice`, `com.xiaomi.glgm`, `com.mi.globalminusscreen`, `com.facebook.appmanager`, `com.facebook.services`, `com.facebook.system`, `com.netflix.partner.activation`, `com.amazon.appmanager`, `com.google.android.videos`.
`restrict`: `com.miui.cleaner`, `com.miui.weather2`.

- [ ] **Step 1: Write failing tests:**

```python
def test_bundled_list_loads(): assert any(e["package"] == "com.miui.msa.global" for e in load_bloat())
def test_protected_rejected(tmp_path):
    p = tmp_path / "b.json"; p.write_text('[{"package":"com.android.phone","action":"remove","reason":"x"}]')
    with pytest.raises(ValueError, match="com.android.phone"): load_bloat(p)
def test_provider_prefix_rejected(tmp_path):
    p = tmp_path / "b.json"; p.write_text('[{"package":"com.android.providers.telephony","action":"remove","reason":"x"}]')
    with pytest.raises(ValueError): load_bloat(p)
def test_backup_written_immediately(tmp_path):
    log = BackupLog(tmp_path); log.record("anim", "window_animation_scale", "1.0")
    files = pending_backups(tmp_path); assert len(files) == 1
    assert json.loads(files[0].read_text())[0] == {"kind": "anim", "target": "window_animation_scale", "old": "1.0"}
def test_mark_undone(tmp_path):
    BackupLog(tmp_path).record("uninstall", "x", None); f = pending_backups(tmp_path)[0]
    mark_undone(f); assert pending_backups(tmp_path) == []
```

- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: curated HyperOS bloat list and backup log`.

---

### Task 4: Fix + Undo

**Files:**
- Create: `phone_doctor/fixes.py`, `tests/test_fixes.py`

**Interfaces:**
- Consumes: `Adb`/`FakeAdb`, `load_bloat`, `BackupLog`, `pending_backups`, `mark_undone`
- Produces:
  - `@dataclass StepResult(name: str, status: str, detail: str)`; `status ∈ {"ok", "failed", "blocked", "skipped"}`
  - `classify(res: CmdResult, success_marker: str | None = None) -> str` → `"blocked"` if output contains `SecurityException` or `Permission denial` (case-insensitive); `"ok"` if `res.ok` and (marker is None or marker in output); else `"failed"`.
  - `BLOCKED_HINT = "Turn on 'USB debugging (Security settings)' in Developer options, then try again."`
  - `run_fixes(adb, bloat: list[dict], installed: list[str], backup_dir: Path, progress=lambda msg: None) -> list[StepResult]`
  - `undo_all(adb, backup_dir: Path, progress=lambda msg: None) -> list[StepResult]`

Fix order (each in try/except → `failed`, never raises):
1. Animations: for each of the 3 keys, record `old` from `settings get global <key>` (store `None` if `null`), then `settings put global <key> 0.5`.
2. For each `remove` entry in `installed`: record `uninstall`, run `pm uninstall -k --user 0 <pkg>`, marker `"Success"`.
3. For each `restrict` entry in `installed`: record `appops`, run `cmd appops set <pkg> RUN_ANY_IN_BACKGROUND ignore`.
4. `pm trim-caches 999G` (not logged; nothing to undo).
5. `sm fstrim` (not logged).
6. `cmd package compile -m speed-profile -a` with `timeout=1800` (not logged).
Blocked steps get `detail = BLOCKED_HINT`. Only one `BackupLog` file per `run_fixes` call.

Undo: for every file in `pending_backups` (newest first), entries in reverse order: `uninstall` → `cmd package install-existing <pkg>` (marker `"installed"`); `anim` → `settings put global <key> <old>` or `settings delete global <key>` if `old` is None; `appops` → `cmd appops set <pkg> RUN_ANY_IN_BACKGROUND allow`. Then `mark_undone(file)`. No files → `[StepResult("Undo", "skipped", "Nothing to undo.")]`.

- [ ] **Step 1: Write failing tests:**

```python
BLOAT = [{"package": "com.miui.msa.global", "action": "remove", "reason": "ads"},
         {"package": "com.miui.cleaner", "action": "restrict", "reason": "bg"}]

def test_fix_logs_before_uninstall(tmp_path):
    fake = FakeAdb({"settings get": "null", "pm uninstall": "Success", "": "ok"})
    run_fixes(fake, BLOAT, ["com.miui.msa.global", "com.miui.cleaner"], tmp_path)
    data = json.loads(pending_backups(tmp_path)[0].read_text())
    assert {"kind": "uninstall", "target": "com.miui.msa.global", "old": None} in data
    assert "pm uninstall -k --user 0 com.miui.msa.global" in fake.calls

def test_blocked_step_continues(tmp_path):   # Review Focus 2
    fake = FakeAdb({"settings get": "1.0",
                    "settings put": CmdResult(False, "java.lang.SecurityException: Permission denial"),
                    "": "Success"})
    results = run_fixes(fake, BLOAT, ["com.miui.msa.global"], tmp_path)
    anim = [r for r in results if r.name.startswith("Animation")]
    assert anim and all(r.status == "blocked" and r.detail == BLOCKED_HINT for r in anim)
    assert any(r.name.startswith("Remove") and r.status == "ok" for r in results)

def test_not_installed_is_skipped(tmp_path):
    fake = FakeAdb({"": "Success"})
    run_fixes(fake, BLOAT, [], tmp_path)
    assert not any(c.startswith("pm uninstall") for c in fake.calls)

def test_fix_twice_undo_restores_original(tmp_path):   # Review Focus 4
    fake = FakeAdb({"settings get": "1.0", "": "Success"})
    run_fixes(fake, BLOAT, [], tmp_path)
    fake.responses["settings get"] = "0.5"
    run_fixes(fake, BLOAT, [], tmp_path)
    fake.calls.clear(); undo_all(fake, tmp_path)
    last_put = [c for c in fake.calls if c.startswith("settings put global window_animation_scale")][-1]
    assert last_put.endswith(" 1.0")
    assert pending_backups(tmp_path) == []

def test_undo_nothing(tmp_path):   # Review Focus 5
    assert undo_all(FakeAdb({}), tmp_path) == [StepResult("Undo", "skipped", "Nothing to undo.")]

def test_undo_restores_package(tmp_path):
    BackupLog(tmp_path).record("uninstall", "com.miui.msa.global", None)
    fake = FakeAdb({"cmd package install-existing": "Package com.miui.msa.global installed for user: 0"})
    res = undo_all(fake, tmp_path)
    assert res[0].status == "ok"
```

Note for the implementer: two `run_fixes` calls within the same second must produce two distinct backup files — include microseconds or a counter in the filename (adjust Task 3's name format if needed; `pending_backups` sorts by name).

- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run `python -m pytest -q` → all PASS.
- [ ] **Step 5:** Commit `feat: one-click fixes with undo`.

---

### Task 5: Report file

**Files:**
- Create: `phone_doctor/report.py`, `tests/test_report.py`

**Interfaces:**
- Consumes: report dict from `run_checks`, `list[StepResult]`
- Produces: `format_report(report: dict) -> str`; `format_steps(results: list[StepResult]) -> str`; `save_report(text: str, reports_dir: Path, kind: str) -> Path` writing `reports/YYYYmmdd-HHMMSS-<kind>.txt` (UTF-8).

Report lines (exact labels): `Score: N/100`, `Storage: X.X / Y.Y GB (P%)` (GB = kb/1024/1024, one decimal), `RAM free: X.X / Y.Y GB`, `Battery: L% · T°C · <health> · capacity C%`, `Heat status: N`, `Animations: w / t / a`, `Removable bloat: N apps` followed by one package per line, `Biggest apps:` top 10 as `pkg — X MB`. Any `None` prints `unavailable`. Storage ≥85% and capacity <80% get a `  ⚠` suffix.

- [ ] **Step 1: Write failing tests:**

```python
def test_format_unavailable():
    r = {..all keys from run_checks with None/[]..., "score": 100}
    assert "capacity unavailable" in format_report(r)
def test_storage_warning():
    assert "(87%)  ⚠" in format_report({**BASE, "storage_pct": 87, "storage_used_kb": 45000000, "storage_total_kb": 52000000})
def test_save(tmp_path):
    p = save_report("hi", tmp_path, "check"); assert p.read_text(encoding="utf-8") == "hi" and p.name.endswith("-check.txt")
```
(`BASE` is a fixture dict with every `run_checks` key filled.)

- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: text health report`.

---

### Task 6: GUI, live phone test, `.exe`

**Files:**
- Create: `phone_doctor/app.py`; Modify: `run.py`

**Interfaces:**
- Consumes: everything above.
- Produces: `main() -> None`.

GUI (Tkinter, window title `Phone Doctor — Redmi Note 11T 5G`, ~640×560):
- Status line at top (from `device_status`), a **Refresh** link-button to re-detect.
- Three buttons: `🔍 CHECK`, `🛠 FIX`, `↩ UNDO`. All disabled while a job runs or no device is connected.
- Scrollable read-only text area showing progress and the formatted report.
- Every job runs on a `threading.Thread`; UI updates go through `root.after(0, ...)`.
- On start: `find_adb(base)`; if None, ask "Download Android platform-tools from Google (~7 MB)?" → `download_platform_tools`. `base` = folder of `sys.executable` when frozen, else project root.
- CHECK: `run_checks` → show `format_report` → `save_report(..., "check")`.
- FIX: run `run_checks` first if no report yet; confirm dialog listing the apps that will be removed/restricted and "All changes can be undone with UNDO. Compiling apps can take 10–20 minutes."; then `run_fixes` → show `format_steps` → `save_report(..., "fix")` → run CHECK again so the new score is visible.
- UNDO: confirm, `undo_all`, show results.
- Any unexpected exception in a job is shown in the text area, and buttons are re-enabled.

- [ ] **Step 1:** Implement `app.py`; `run.py` calls `main()`.
- [ ] **Step 2:** Run `python -m pytest -q` → all PASS (no regressions).
- [ ] **Step 3: Live test on the phone** (user's phone connected, USB debugging allowed): `python run.py` → CHECK. Expected: status `Connected (<serial>)`, report shows real storage %, battery, a score; a file appears in `reports/`. Ask the user before pressing FIX on their phone; after FIX, confirm with the user that calls, SMS, camera, settings, Play Store still open; then UNDO one test round only if the user wants to verify undo.
- [ ] **Step 4: Build exe:** `pyinstaller --onefile --windowed --name PhoneDoctor --add-data "phone_doctor/bloat_hyperos.json;phone_doctor" run.py`. Expected: `dist/PhoneDoctor.exe` launches and CHECK works.
- [ ] **Step 5:** Add a short `README.md` (phone setup steps: USB debugging + Security settings; how to run; what FIX/UNDO change). Commit `feat: Tkinter GUI and exe build`.
