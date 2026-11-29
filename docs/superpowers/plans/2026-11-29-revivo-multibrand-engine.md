# Revivo v2 #1 — 12-Brand Rulebook + Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the Redmi-only Phone Doctor into a 12-brand engine driven by a shared JSON rulebook, exposed through a local API, with the Tkinter GUI on top.

**Architecture:** `rulebook/` holds data only (vendored UAD-ng list, 12 brand profiles, overrides, protected list, action catalog, JSON Schemas). `revivo/engine/` (Python) detects the phone, selects packages by the user-approved policy, applies catalog actions with logged undo, and runs opt-in deep clean. `revivo/api/` wraps the engine in a FastAPI service on 127.0.0.1 with a token. v1 modules move into `revivo/engine/` unchanged in behaviour.

**Tech Stack:** Python 3.12, FastAPI + uvicorn, httpx (TestClient), jsonschema, pytest, Tkinter, PyInstaller.

**Spec:** `docs/superpowers/specs/2026-11-29-revivo-multibrand-engine-design.md` (v1 spec: `docs/superpowers/specs/2026-11-29-phone-doctor-design.md`)

## Global Constraints

- Brands (12 families, file ids): `samsung`, `xiaomi` (Xiaomi/Redmi/POCO), `oppo_realme`, `vivo` (Vivo/iQOO), `oneplus`, `motorola`, `pixel`, `nothing`, `tecno_infinix`, `nokia`, `lava`, `honor`.
- Only `xiaomi` has `status: "tested"`; the other 11 are `"community"`.
- Selection policy (exact): candidates = installed for user 0 − `protected.json` − UAD `Expert`/`Unsafe`.
  - `tested`: ticked = exactly the brand's list in `overrides.json`; unticked = every other UAD Recommended/Advanced candidate.
  - `community`: ticked = UAD `Recommended` whose package matches the brand's `package_prefixes`, plus UAD `list == "Carrier"` Recommended; unticked = Recommended from Google/Aosp/Misc/Oem-of-other-brands, and all Advanced.
  - `unknown`: ticked = none; unticked = all Recommended/Advanced candidates.
  - A candidate whose UAD `neededBy` contains an installed package not being removed is never ticked and gets `warning`.
- Every UAD pick = `pm uninstall -k --user 0 <pkg>`; restrict only from `overrides.json`.
- All commands target user 0 only (`--user 0` wherever a command takes a user).
- Deep clean is opt-in, separate from FIX, and may only delete: `/sdcard/Android/data/<pkg>/cache/*`, `.thumbnails` under `/sdcard/DCIM`, `/sdcard/Pictures`, `/sdcard/Movies`, `/sdcard/Android/data/<pkg>` of packages Revivo removed, and the brand profile's `clean_paths`. Never DCIM/Pictures/Movies/Download contents, `Android/media`, Documents, Music.
- API binds 127.0.0.1 only; header `X-Revivo-Token` required; Host must be `127.0.0.1` or `localhost` (any port); no CORS middleware.
- UNDO must read v1 backups (`backups/fix-*.json`, kinds `uninstall`/`anim`/`appops`).
- Licence GPL-3.0; `rulebook/SOURCE.md` records UAD-ng commit, date, licence, URL.
- Tests: `python -m pytest -q` from repo root. All v1 behaviour tests keep passing (adapted to new import paths).

## Review Focus

1. **Unknown brand** (e.g. `ro.product.brand=Fairphone`) → works, nothing ticked, report says "unknown brand – generic lists". *Test in Task 4.*
2. **UAD entry that is also protected** (e.g. `com.android.vending` if UAD lists it) → never shown at all. *Test in Task 4.*
3. **getprop output with CRLF line endings or empty brand** (adb on Windows) → parsed, or `unknown`; no crash. *Test in Task 3.*
4. **A bad clean path** (brand profile or caller passes `/sdcard/DCIM/Camera`, `../`, `/data/...`) → refused, nothing deleted. *Test in Task 6.*
5. **Browser-style request** to the API with `Host: evil.example` or no/wrong token → 403/401, engine untouched. *Test in Task 8.*

---

## File Structure

```
rulebook/
  SOURCE.md                 # UAD-ng commit/date/licence/URL
  uad_lists.json            # vendored UAD-ng
  brands/<id>.json  ×12
  overrides.json            # tested brand lists + restrict entries
  protected.json            # never-touch (from v1 bloat.py)
  actions.json              # action catalog
  schemas/{brand,overrides,protected,actions}.schema.json
revivo/__init__.py
revivo/engine/{__init__,adb,checks,backup,report}.py   # moved from phone_doctor/
revivo/engine/rulebook.py   # load + validate
revivo/engine/detect.py     # DeviceInfo, detect()
revivo/engine/selection.py  # Candidate, Selection, select_packages()
revivo/engine/fixes.py      # moved + generalised over catalog
revivo/engine/deepclean.py  # scan/clean with path guard
revivo/api/{__init__,server}.py
revivo/gui/{__init__,app}.py   # moved from phone_doctor/app.py
tools/update_rulebook.py
run.py                      # GUI; `run.py --api` starts the API
requirements.txt
tests/...                   # existing tests moved/adapted + new ones
```

---

### Task 1: Move v1 into the `revivo` package

**Files:** `git mv phone_doctor/{adb,checks,backup,fixes,report}.py revivo/engine/`, `git mv phone_doctor/app.py revivo/gui/app.py`; keep `phone_doctor/bloat.py` + `bloat_hyperos.json` until Task 2 deletes them; Modify: `run.py`, all `tests/*.py` imports; Create: `requirements.txt` (`fastapi`, `uvicorn`, `httpx`, `jsonschema`, `pytest`, `pyinstaller`).

**Interfaces:** Produces the same public names as v1 under `revivo.engine.<module>` and `revivo.gui.app.main`.

- [ ] **Step 1:** Move files, fix relative imports, `pip install -r requirements.txt` (also into `.venv`).
- [ ] **Step 2:** Run `python -m pytest -q` → Expected: 50 passed.
- [ ] **Step 3:** Run `python -c "import revivo.gui.app"` → no error.
- [ ] **Step 4:** Commit `refactor: move v1 into revivo package`.

---

### Task 2: Rulebook data + loader

**Files:**
- Create: everything under `rulebook/`, `revivo/engine/rulebook.py`, `tools/update_rulebook.py`, `tests/test_rulebook.py`
- Delete: `phone_doctor/` (bloat.py logic moves here; v1 HyperOS list → `overrides.json`)

**Interfaces:**
- Produces:
  - `@dataclass Brand(id: str, display_name: str, detect: list[str], skin_name: str, skin_props: list[str], package_prefixes: list[str], quirks: list[dict], clean_paths: list[str], status: str)`; quirk dict = `{"id": str, "hint": str}`
  - `@dataclass Rulebook(uad: dict[str, dict], brands: dict[str, Brand], overrides: dict, protected: frozenset[str], protected_prefixes: tuple[str, ...], actions: dict[str, dict])`
  - `load_rulebook(root: Path | None = None) -> Rulebook` (default root = bundled `rulebook/`, `sys._MEIPASS` aware); validates each file against its schema; raises `ValueError` naming file+problem.
  - `is_protected(rb: Rulebook, pkg: str) -> bool`
- File shapes:
  - `overrides.json`: `{"brands": {"xiaomi": {"remove": [pkg...], "restrict": [pkg...]}}, "notes": {pkg: str}}` — xiaomi lists = v1 `bloat_hyperos.json` (`remove` 19, `restrict` 2).
  - `protected.json`: `{"packages": [...], "prefixes": ["com.android.providers."]}` — v1 `PROTECTED` contents.
  - `actions.json`: `{"<id>": {"title", "kind": "remove"|"restrict"|"setting"|"shell", "command", "undo": str|null, "reversible": bool, "risk": "safe"|"caution", "brands": "all"|[ids], "timeout": int, ...}}` with ids and commands:
    `remove` (`pm uninstall -k --user 0 {pkg}` / undo `cmd package install-existing --user 0 {pkg}`), `restrict` (`cmd appops set --user 0 {pkg} RUN_ANY_IN_BACKGROUND ignore` / undo `... allow`), `anim_half` (kind setting, `keys`: the 3 v1 animation keys, `value: "0.5"`), `trim_caches` (`pm trim-caches 999G`, undo null), `fstrim` (`sm fstrim`, timeout 300), `recompile` (`cmd package compile -m speed-profile -a`, timeout 1800).
  - Brand `detect` values (lower-case, matched against `ro.product.brand` then `ro.product.manufacturer`): samsung `["samsung"]`; xiaomi `["xiaomi","redmi","poco"]`; oppo_realme `["oppo","realme"]`; vivo `["vivo","iqoo"]`; oneplus `["oneplus"]`; motorola `["motorola"]`; pixel `["google"]`; nothing `["nothing"]`; tecno_infinix `["tecno","infinix","itel"]`; nokia `["nokia","hmd global"]`; lava `["lava"]`; honor `["honor"]`.
  - Prefixes: as measured in the spec (samsung `com.samsung`,`com.sec.`; xiaomi `com.miui`,`com.xiaomi`,`com.mi.`; oppo_realme `com.oppo`,`com.coloros`,`com.heytap`,`com.realme`,`com.oplus`; vivo `com.vivo`,`com.bbk`,`com.iqoo`; oneplus `com.oneplus`,`net.oneplus`,`com.oplus`,`com.coloros`; motorola `com.motorola`; pixel `com.google.android.apps.pixel`,`com.google.pixel`; nothing `com.nothing`; tecno_infinix `com.transsion`,`com.hoffnung`,`com.infinix`,`com.tecno`; nokia `com.hmdglobal`,`com.evenwell`,`com.nokia`; lava `com.lava`; honor `com.hihonor`,`com.huawei`).
  - xiaomi quirks: `{"id":"security_setting","hint":"Turn on 'USB debugging (Security settings)' in Developer options."}`; samsung: `{"id":"knox","hint":"Samsung Knox may block some removals; they will be reported as blocked."}`. xiaomi `clean_paths`: the 3 HyperOS paths from the spec.
- `tools/update_rulebook.py`: downloads UAD-ng `resources/assets/uad_lists.json` at `main`, records the commit SHA (`gh api` or GitHub API) and date into `SOURCE.md`, prints count diff (added/removed/changed `removal`).

- [ ] **Step 1: Write failing tests:**

```python
def test_loads_12_brands(): rb = load_rulebook(); assert len(rb.brands) == 12 and rb.brands["xiaomi"].status == "tested"
def test_only_xiaomi_tested(): assert [b for b in load_rulebook().brands.values() if b.status == "tested"] == [load_rulebook().brands["xiaomi"]]
def test_uad_vendored(): assert len(load_rulebook().uad) > 5000
def test_overrides_never_protected():
    rb = load_rulebook()
    for lists in rb.overrides["brands"].values():
        assert not any(is_protected(rb, p) for p in lists["remove"] + lists["restrict"])
def test_remove_has_undo(): assert load_rulebook().actions["remove"]["undo"].startswith("cmd package install-existing")
def test_bad_brand_file_rejected(tmp_path):   # copy rulebook to tmp, break xiaomi.json status → ValueError mentioning "xiaomi"
    ...
def test_source_md_has_commit(): assert "commit" in (ROOT / "rulebook/SOURCE.md").read_text().lower()
```
- [ ] **Step 2:** Run → FAIL. **Step 3:** Run `python tools/update_rulebook.py` to vendor UAD-ng, write the other data files + schemas + loader. **Step 4:** Run full suite → PASS (port v1 `test_bloat.py` cases to `test_rulebook.py`).
- [ ] **Step 5:** Commit `feat: shared rulebook for 12 brands (UAD-ng data)`.

---

### Task 3: Device detection

**Files:** Create `revivo/engine/detect.py`, `tests/test_detect.py`, `tests/fixtures/getprop_*.txt` (redmi, samsung, poco, oneplus, fairphone, empty).

**Interfaces:**
- Consumes: `Rulebook`, `Adb.shell`.
- Produces:
  - `parse_getprop(text: str) -> dict[str, str]` (lines `[key]: [value]`, tolerate `\r\n`)
  - `@dataclass DeviceInfo(brand_id: str, brand_raw: str, manufacturer: str, model: str, android: str, skin: str, skin_version: str, users: list[int])` — `brand_id == "unknown"` when no match
  - `match_brand(rb: Rulebook, brand: str, manufacturer: str) -> str`
  - `detect(adb, rb: Rulebook) -> DeviceInfo` — one `getprop` call + `pm list users` (parse `UserInfo{N:`); skin_version = first non-empty of the brand's `skin_props`.

- [ ] **Step 1: Write failing tests:**

```python
def test_redmi_is_xiaomi(): assert match_brand(RB, "Redmi", "Xiaomi") == "xiaomi"
def test_poco_is_xiaomi(): assert match_brand(RB, "POCO", "Xiaomi") == "xiaomi"
def test_manufacturer_fallback(): assert match_brand(RB, "", "samsung") == "samsung"
def test_unknown(): assert match_brand(RB, "Fairphone", "Fairphone") == "unknown"
def test_crlf(): assert parse_getprop("[ro.product.brand]: [Redmi]\r\n[ro.build.version.release]: [13]\r\n")["ro.product.brand"] == "Redmi"
def test_detect_redmi_fixture():
    d = detect(FakeAdb({"getprop": fixture("redmi"), "pm list users": "Users:\n\tUserInfo{0:Owner:c13} running\n\tUserInfo{10:Work profile:10b0}"}), RB)
    assert (d.brand_id, d.android, d.users) == ("xiaomi", "13", [0, 10]) and d.skin_version.startswith("OS1.0")
def test_detect_empty_getprop(): assert detect(FakeAdb({"getprop": "", "pm list users": ""}), RB).brand_id == "unknown"
```
(The redmi fixture uses the live values: brand `Redmi`, manufacturer `Xiaomi`, model `21091116AI`, device `evergo`, release `13`, `ro.mi.os.version.incremental` = `OS1.0.1.0.TGBINXM`; xiaomi `skin_props` = `["ro.mi.os.version.incremental","ro.miui.ui.version.name"]`.)

- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS. **Step 5:** Commit `feat: detect brand, skin and users`.

---

### Task 4: Package selection policy

**Files:** Create `revivo/engine/selection.py`, `tests/test_selection.py`.

**Interfaces:**
- Consumes: `Rulebook`, `DeviceInfo`.
- Produces:
  - `@dataclass Candidate(package: str, action: str, source: str, removal: str, description: str, warning: str | None = None)` — `action ∈ {"remove","restrict"}`, `source ∈ {"tested","uad"}`
  - `@dataclass Selection(ticked: list[Candidate], unticked: list[Candidate])`
  - `select_packages(rb: Rulebook, device: DeviceInfo, installed: list[str]) -> Selection` — implements the Global Constraints policy; ordering: ticked then unticked, each sorted by package name.

- [ ] **Step 1: Write failing tests** using a tiny in-memory `Rulebook` fixture (`make_rb(uad=..., overrides=..., brands=...)`):

```python
def test_tested_brand_ticks_exactly_override():
    s = select_packages(RB_X, dev("xiaomi"), ["com.miui.msa.global", "com.mi.globalbrowser", "com.miui.cleaner"])
    assert {c.package for c in s.ticked} == {"com.miui.msa.global", "com.miui.cleaner"}   # browser is UAD-recommended but not in override
    assert "com.mi.globalbrowser" in {c.package for c in s.unticked}
    assert next(c for c in s.ticked if c.package == "com.miui.cleaner").action == "restrict"
def test_community_ticks_brand_and_carrier_only():
    s = select_packages(RB, dev("samsung"), ["com.samsung.android.bixby.agent", "com.att.myatt", "com.google.android.videos"])
    assert {c.package for c in s.ticked} == {"com.samsung.android.bixby.agent", "com.att.myatt"}
    assert {c.package for c in s.unticked} == {"com.google.android.videos"}
def test_advanced_never_ticked(): ...   # brand-prefix Advanced entry ends in unticked
def test_expert_unsafe_hidden(): ...    # not in ticked or unticked
def test_unknown_brand_ticks_nothing(): assert select_packages(RB, dev("unknown"), [...all...]).ticked == []   # Review Focus 1
def test_protected_never_shown():       # Review Focus 2
    s = select_packages(RB_WITH_UAD_VENDING, dev("samsung"), ["com.android.vending"])
    assert s.ticked == [] and s.unticked == []
def test_needed_by_kept_package_warns():
    s = select_packages(RB_DEP, dev("samsung"), ["com.samsung.a", "com.samsung.b"])   # a.neededBy=["com.samsung.b"], b not selectable
    a = next(c for c in s.unticked if c.package == "com.samsung.a"); assert a.warning and "com.samsung.b" in a.warning
def test_shared_prefix_counts_for_both(): ...   # com.oplus.x ticked for both oneplus and oppo_realme devices
def test_not_installed_ignored(): assert select_packages(RB, dev("samsung"), []).ticked == []
def test_real_rulebook_redmi_matches_v1():
    s = select_packages(load_rulebook(), dev("xiaomi"), V1_REDMI_INSTALLED)   # the 14 v1 hits
    assert {c.package for c in s.ticked} == set(V1_REDMI_INSTALLED)
```
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS. **Step 5:** Commit `feat: brand-aware package selection policy`.

---

### Task 5: Catalog-driven FIX and v1-compatible UNDO

**Files:** Modify `revivo/engine/fixes.py`, `tests/test_fixes.py`.

**Interfaces:**
- Consumes: `Rulebook.actions`, `Candidate`, `BackupLog`, `StepResult`, `classify`.
- Produces:
  - `@dataclass FixPlan(remove: list[str], restrict: list[str], actions: list[str])` (`actions` = catalog ids of kind setting/shell, default `["anim_half","trim_caches","fstrim","recompile"]`)
  - `plan_from_selection(sel: Selection, ticked: set[str] | None = None) -> FixPlan` (None = use `sel.ticked`)
  - `run_fixes(adb, rb: Rulebook, plan: FixPlan, backup_dir: Path, blocked_hint: str = BLOCKED_HINT, progress=...) -> list[StepResult]`
  - `undo_all(adb, rb: Rulebook, backup_dir: Path, progress=...) -> list[StepResult]` (same semantics as v1 incl. keep-failed and corrupt-file isolation)
  - Backup kinds stay `uninstall` / `anim` / `appops` (v2 = v1 format).
- Commands come from the catalog templates (`{pkg}` substituted). The `--user 0` forms are new; Undo for kind `uninstall` uses the catalog `remove.undo`.
- `blocked_hint` comes from the device brand's quirk hints joined, else `BLOCKED_HINT`.

- [ ] **Step 1:** Port all v1 fix tests to the new signatures (commands now include `--user 0`), then add:

```python
def test_v1_backup_still_undoes(tmp_path):
    (tmp_path / "fix-20261129-145247-535116.json").write_text(json.dumps(
        [{"kind": "anim", "target": "window_animation_scale", "old": "1.0"},
         {"kind": "uninstall", "target": "com.miui.msa.global", "old": None}]))
    fake = FakeAdb({"cmd package install-existing": "Package com.miui.msa.global installed for user: 0", "": ""})
    res = undo_all(fake, RB, tmp_path)
    assert all(r.status == "ok" for r in res) and pending_backups(tmp_path) == []
def test_plan_only_ticked():
    p = plan_from_selection(SEL, ticked={"com.miui.msa.global"})
    assert p.remove == ["com.miui.msa.global"] and p.restrict == []
def test_brand_hint_used(tmp_path): ...  # blocked step detail == the passed hint
```
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run full suite → PASS. **Step 5:** Commit `feat: catalog-driven fix with v1-compatible undo`.

---

### Task 6: Deep clean (opt-in)

**Files:** Create `revivo/engine/deepclean.py`, `tests/test_deepclean.py`.

**Interfaces:**
- Consumes: `Brand.clean_paths`, `Adb.shell`, `StepResult`.
- Produces:
  - `is_allowed_path(path: str, removed: set[str], brand_paths: list[str]) -> bool` — normalised (`posixpath.normpath`), must start with `/sdcard/`, no `..`, and match one allowed kind from Global Constraints.
  - `@dataclass CleanItem(path: str, kb: int, kind: str)` — kind ∈ `cache|thumbnails|leftover|brand`
  - `scan(adb, brand: Brand | None, removed: set[str]) -> list[CleanItem]` — `du -sk` of each candidate, items with kb > 0, sorted by size desc.
  - `clean(adb, items: list[CleanItem], removed: set[str], brand_paths: list[str]) -> list[StepResult]` — re-checks `is_allowed_path` per item; deletes **contents** (`rm -rf '<path>'/*`) for cache/thumbnails/brand, the folder itself for leftover.
  - `removed` = packages uninstalled by Revivo, read from all backups (pending + undone) via `removed_packages(backup_dir: Path) -> set[str]`.

- [ ] **Step 1: Write failing tests:**

```python
@pytest.mark.parametrize("p", ["/sdcard/DCIM/Camera", "/sdcard/DCIM", "/sdcard/Android/media/com.whatsapp",
                               "/sdcard/Download", "/sdcard/../data/app", "/data/ota_package", "/sdcard/Pictures/Screenshots"])
def test_refused(p): assert not is_allowed_path(p, set(), ["/sdcard/MIUI/debug_log"])   # Review Focus 4
def test_allowed_kinds():
    assert is_allowed_path("/sdcard/Android/data/com.x/cache", set(), [])
    assert is_allowed_path("/sdcard/DCIM/.thumbnails", set(), [])
    assert is_allowed_path("/sdcard/Android/data/com.miui.msa.global", {"com.miui.msa.global"}, [])
    assert not is_allowed_path("/sdcard/Android/data/com.whatsapp", {"com.miui.msa.global"}, [])
    assert is_allowed_path("/sdcard/MIUI/debug_log", set(), ["/sdcard/MIUI/debug_log"])
def test_clean_skips_disallowed():
    fake = FakeAdb({"": ""}); res = clean(fake, [CleanItem("/sdcard/DCIM/Camera", 10, "brand")], set(), [])
    assert res[0].status == "skipped" and not any(c.startswith("rm") for c in fake.calls)
def test_removed_packages_from_backups(tmp_path): ...  # pending + undone/ files both counted
```
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS. **Step 5:** Commit `feat: opt-in deep clean with path guard`.

---

### Task 7: Checks + report know the device

**Files:** Modify `revivo/engine/checks.py`, `revivo/engine/report.py`, their tests.

**Interfaces:**
- `run_checks(adb, rb: Rulebook) -> dict` — adds keys `device` (`DeviceInfo` as dict), `selection` (`{"ticked": n, "unticked": n}`), `quirks` (list of hint strings); `bloat_present` = ticked package names (or `None` when the package list fails, as in v1).
- `format_report` first lines: `Phone: <model> · <brand display_name> · <skin> <skin_version> · Android <n>` and, for community/unknown brands, `Brand support: community-tested` / `Brand support: unknown brand – generic lists only`.

- [ ] **Step 1:** Tests: report for a samsung fake shows `Brand support: community-tested`; xiaomi shows no such line; unknown shows the unknown line; v1 score tests still pass.
- [ ] **Step 2:** FAIL → **Step 3:** implement → **Step 4:** PASS. **Step 5:** Commit `feat: device-aware check and report`.

---

### Task 8: Local API

**Files:** Create `revivo/api/server.py`, `tests/test_api.py`; Modify `run.py` (`--api [--port N]`, default 8765).

**Interfaces:**
- Consumes: everything above.
- Produces: `create_app(adb_provider: Callable[[], Adb | None], rb: Rulebook, base_dir: Path, token: str) -> FastAPI`; `serve(base_dir: Path, port: int = 8765) -> None` (generates `secrets.token_urlsafe(32)`, writes it to `base_dir/.revivo/token`, runs uvicorn on `127.0.0.1`).
- Middleware: Host (without port) ∉ {`127.0.0.1`,`localhost`} → 403; missing/wrong `X-Revivo-Token` → 401.
- Endpoints (JSON):
  - `GET /devices` → `{"serial": str|null, "message": str}`
  - `POST /check` → report dict (409 `{"error": ...}` if no phone)
  - `GET /plan` → `{"ticked": [Candidate...], "unticked": [...]}`
  - `POST /fix` body `{"remove": [...], "restrict": [...], "actions": [...]}` → `{"job": id}`; packages not in the current selection → 400
  - `POST /undo` → `{"job": id}`; `POST /deepclean/scan` → items; `POST /deepclean/clean` body `{"paths": [...]}` → `{"job": id}`
  - `GET /jobs/{id}` → `{"status": "running"|"done"|"error", "log": [str], "results": [StepResult...]|null}`
  - `GET /reports` → list of report filenames
- Jobs run on a `ThreadPoolExecutor(max_workers=1)`; in-memory store.

- [ ] **Step 1: Write failing tests** (TestClient with `base_url="http://127.0.0.1:8765"`, FakeAdb provider):

```python
def test_no_token_401(): assert client.get("/devices").status_code == 401
def test_bad_host_403(): assert client.get("/devices", headers={"Host": "evil.example", "X-Revivo-Token": TOKEN}).status_code == 403   # Review Focus 5
def test_devices_ok(): assert client.get("/devices", headers=H).json()["serial"] == "abc"
def test_fix_rejects_unselected_package(): assert client.post("/fix", json={"remove": ["com.android.phone"], "restrict": [], "actions": []}, headers=H).status_code == 400
def test_fix_job_completes(): ...   # poll /jobs/{id} until done; results list non-empty
def test_check_without_phone_409(): ...
```
- [ ] **Step 2:** FAIL → **Step 3:** implement → **Step 4:** PASS. **Step 5:** Commit `feat: local engine API with token and host guard`.

---

### Task 9: GUI on the engine, live Redmi parity, exe

**Files:** Modify `revivo/gui/app.py`, `README.md`, `docs/STATUS.md`.

**Interfaces:** Consumes the engine directly (not the API).

- GUI changes: status line shows `Phone: ... · <brand>`; **FIX** opens a checklist window (scrollable; ticked = `Selection.ticked`; each row: checkbox, package, description first line, ⚠ warning if any; summary "N apps will be removed, M restricted" + Apply/Cancel); new **🧹 DEEP CLEAN** button: scan → list with sizes and checkboxes (all ticked) → confirm "Deleted files can't be restored" → clean.
- [ ] **Step 1:** Implement; `python -m pytest -q` → all PASS.
- [ ] **Step 2: Live Redmi check** (phone connected): CHECK shows `Phone: 21091116AI · Xiaomi · HyperOS OS1.0.1.0.TGBINXM · Android 13`, no community line; the FIX checklist pre-ticks only packages from the v1 list still installed (expected: none, since v1 removed them) and shows UAD extras unticked. **Do not apply FIX** unless the user asks. Deep clean scan lists sizes; clean only with user's go-ahead.
- [ ] **Step 3:** Start `python run.py --api`, then `curl -H "X-Revivo-Token: <token>" http://127.0.0.1:8765/devices` → JSON with the serial.
- [ ] **Step 4:** Rebuild exe in `.venv` with `--add-data "rulebook;rulebook"`; launch → window title shows. Update README (12 brands, support status table, `--api`), STATUS.md.
- [ ] **Step 5:** Commit `feat: brand-aware GUI with checklist and deep clean` and push.
