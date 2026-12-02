# Revivo v2 — Project #1: 12-Brand Rulebook + Engine (Design)

Date: 2026-11-29 · Status: draft for approval (builder check done; user answered selection policy)
Builds on: `2026-11-29-phone-doctor-design.md` (v1, Redmi-only, released as v0.1.0)

## Intent
v1 works only on the user's Redmi Note 11T 5G. Revivo v2 must work on phones from 12 brand
families. This project is the base for everything else in v2: a shared **rulebook** (data) and a
**Python engine** exposed as a local API. Later projects use it: #2 local AI layer (picks only
from the rulebook's safe actions), #3 Rust+Tauri desktop app (calls the API), #4 Kotlin on-phone
app (reads the same rulebook).

## v2 roadmap (agreed order; this doc covers #1 only)
1. **12-brand rulebook + engine** ← this doc
2. Local AI layer: finds problems, ranks safe fixes, learns per user, on the user's own device
3. Rust + Tauri desktop app (Windows/Mac/Linux)
4. Kotlin on-phone app (Shizuku, no laptop)
Then: laptop + network features (not yet scoped).

## Decisions made by the user
- Architecture **A**: Python engine as a local service; Tauri and Kotlin around it; one shared rulebook. (C# dropped.)
- Brands: Samsung, Xiaomi/Redmi/POCO, Realme/Oppo, Vivo/iQOO, OnePlus, Motorola, Google Pixel,
  Nothing, Tecno/Infinix, Nokia, Lava, Honor.
- Package data from **UAD-ng** community lists; Revivo relicensed **MIT → GPL-3.0** (v0.1.0 stays MIT as released).

## Goals
1. **Detect** the phone on connect: brand family, OS skin + version, Android version, model.
2. **Brand profile** per family: detection rules, package prefixes, quirks, support status.
3. **Package selection** for the connected phone from UAD-ng + Revivo's own tested overrides,
   sorted into tiers: *Recommended* (pre-ticked for one-click FIX), *Advanced* (shown, unticked),
   *Expert/Unsafe* (never shown).
4. **Action catalog**: every fix (remove, restrict background, animations, trim caches, fstrim,
   recompile, deep-clean paths) as data with its undo, risk level and brands it applies to.
   This catalog is the only thing FIX — and later the AI — may run.
5. **Local API** so other apps can use the engine.
6. Existing v1 features (CHECK / FIX / UNDO, reports, backups, Tkinter GUI) keep working on top
   of the new engine; the Redmi profile behaves exactly as tested.
7. **Deep clean** becomes an engine action (it was manual in v1).

## Non-goals (this project)
AI layer, Tauri UI, Kotlin app, laptop/network features, root-only actions, per-model tuning,
iPhone.

## Anti-goals (failure even if it works)
- One-click FIX touching anything not *Recommended*, or anything on the protected list.
- Any package removal or setting change that UNDO can't restore (deep-clean deletions are opt-in and confirmed instead).
- Deleting user photos/media (deep clean only touches caches, logs, thumbnails, update APKs, leftovers).
- The engine API reachable from another computer, or drivable by a web page in the browser.
- Labelling a brand "tested" without a real-device run.

## Constraints and facts
- UAD-ng list (`resources/assets/uad_lists.json`, GPL-3.0, actively maintained): 5,399 packages,
  dict keyed by package name, fields `list` (Oem/Google/Aosp/Misc/Carrier), `description`,
  `dependencies`, `neededBy`, `labels`, `removal` (Recommended 3018 / Advanced 1160 / Expert 923 / Unsafe 298).
  It has **no brand field**: brand must be inferred from package prefixes.
- Brand-prefix coverage measured (total / Recommended): Samsung 820/486, Xiaomi 231/156,
  Oppo-Realme 295/167, Vivo 150/101, OnePlus 150/40, Motorola 190/108, Pixel 8/4, Nothing 24/10,
  Tecno-Infinix 105/65, Nokia 122/25, **Lava 0/0**, Honor 324/209. Google/Aosp/Misc/Carrier lists apply to all.
- Only one physical test phone (Redmi). Other brands = "community-tested" until verified.
- Live-run lessons from v1 apply to all brands: always `--user 0` (work profiles), `/data/*`
  mount names vary, USB drops happen (every step isolated; undo keeps failed entries).
- Windows primary; engine must stay cross-platform (Tauri targets Mac/Linux later).

## Approaches considered (for v2 overall; user picked A)
| | Approach | Trade-off |
|---|---|---|
| **A ✔** | Python engine as local service; Rust/Tauri UI + Kotlin app around it; shared JSON rulebook | Reuses v1 + tests; Python best for AI; desktop bundle larger (~40 MB) |
| B | Rewrite core in Rust, Python only for model training | Small fast binary; discards v1, AI must be exported; weeks more |
| C | Python everywhere + Kotlin | Fastest; no Rust, against the user's wish |

Data source for brand lists (user picked UAD-ng + GPL): own hand-written lists (slow, untested,
stays MIT) and runtime download of UAD-ng (legal grey area) were rejected.

## Design

### Rulebook (`rulebook/`, data only — shared by every language)
- `uad_lists.json` — vendored copy of UAD-ng at a pinned commit; `rulebook/SOURCE.md` records
  commit, date, licence, attribution. A script refreshes it.
- `brands/<family>.json` × 12 — `id`, `display_name`, `detect` (matching values of
  `ro.product.brand` / `ro.product.manufacturer`, case-insensitive), `skin` (name + getprop keys to
  read its version), `package_prefixes`, `quirks` (flags + plain-language hint text), `status`
  (`tested` | `community`).
- `overrides.json` — Revivo's own decisions that win over UAD-ng: e.g. the v1 HyperOS list
  (tested on the Redmi), packages demoted to Advanced, notes.
- `protected.json` — the never-touch list (moved out of `bloat.py`), applied to every brand.
- `actions.json` — action catalog: `id`, `title`, `kind` (shell / remove / restrict / setting /
  clean-path), `command`, `undo` (or `null` + `reversible:false` with reason), `risk`
  (`safe`/`caution`), `brands` (`all` or list), `timeout`.
- A JSON Schema for each file; tests validate every file against it.

### Engine (`revivo/engine/`, Python)
- `detect(adb) -> DeviceInfo` (brand family or `unknown`, skin, versions, model, users present).
- `select_packages(device, installed) -> {ticked, unticked}` — follows the **selection policy** below.

#### Selection policy (decided by the user)
Candidates are always: installed for user 0, minus `protected.json`, minus Expert/Unsafe.
| Brand status | Pre-ticked for one-click FIX | Shown unticked |
|---|---|---|
| `tested` (Redmi/HyperOS today) | **Exactly the brand's tested list in `overrides.json`** (the v1 list) | Every other UAD-ng Recommended/Advanced candidate |
| `community` (other 11) | UAD-ng **Recommended** entries matching the **brand's own prefixes** + entries in the **Carrier** list | Recommended from Google/Aosp/Misc lists, and all Advanced |
| `unknown` brand | nothing | Carrier + Google/Aosp/Misc Recommended/Advanced |
- Before any FIX, a summary must be confirmed ("N apps will be removed, M restricted"), listing each app with its description.
- Dependencies: a candidate whose UAD-ng `neededBy` names a package that is installed and **not**
  being removed is never pre-ticked and carries a warning; ticking it also shows that warning.
  Ticking a package does not auto-tick its `dependencies` (builder's call: keep it simple, warn instead).
- Every UAD-ng pick is a removal (`pm uninstall -k --user 0`). Restrict-background exists only
  via `overrides.json` entries (e.g. HyperOS Cleaner, Weather).
- A package can match several brands' prefixes (OnePlus/Oppo share `com.oplus`/`com.coloros`;
  Honor ships some `com.huawei`): it belongs to every brand that lists the prefix.
- All actions act on **user 0 only**; other users (work profile, second space) are reported, never changed.
- `plan(device, report) -> list[ProposedAction]`; `apply(actions, ...)`; `undo_all(...)` — the v1
  fix/undo logic generalised over the catalog, keeping the v1 safety behaviour.
- **UNDO reads v1 backups** (`backups/fix-*.json`, kinds `uninstall`/`anim`/`appops`) unchanged:
  the user's Redmi has an un-undone v1 backup. The v2 backup format is a superset of v1's.

#### Deep clean (separate, opt-in button; never part of one-click FIX)
File deletion can't be undone, so the "UNDO restores everything" rule covers packages and
settings; deep clean instead shows sizes and asks for confirmation before deleting.
- Allowed path kinds only: app caches (`/sdcard/Android/data/<pkg>/cache`), thumbnail folders
  (`.thumbnails` under DCIM/Pictures/Movies), leftover `Android/data/<pkg>` of packages Revivo
  removed, and brand paths listed in the brand profile.
- HyperOS brand paths (used on the Redmi in v1): `Android/data/com.miui.gallery/files/gallery_disk_cache`,
  `Android/data/com.xiaomi.discover/files/apk`, `MIUI/debug_log`.
- **Never**: DCIM/Pictures/Movies/Download contents (other than `.thumbnails`), WhatsApp or any
  `Android/media` folder, Documents, Music — user photos and media are protected.
- `run_checks` unchanged in spirit; gains `device` info and brand quirk hints in the report.

### Local API (`revivo/api/`)
- FastAPI + uvicorn bound to **127.0.0.1 only**.
- A random token generated at start, stored in a user-only file; every request needs it.
  Host header must be `127.0.0.1`/`localhost` (blocks DNS-rebinding from web pages); no CORS.
- Endpoints: `GET /devices`, `POST /check`, `GET /plan`, `POST /fix` (action ids + package list),
  `POST /undo`, `GET /jobs/{id}` (long jobs like recompile run as background jobs), `GET /reports`.

### GUI
The v1 Tkinter app is kept and switched to the engine; FIX becomes a checklist (Recommended
ticked, Advanced unticked, each with UAD-ng's description) instead of a fixed list. It is replaced
by Tauri in project #3.

### Licence and attribution
`LICENSE` = GPL-3.0; README credits UAD-ng and states the list's licence and source.

### Testing
- Per-brand fake devices (getprop fixtures) for detection; selection tests per brand.
- Safety tests: no protected package ever selected; no Expert/Unsafe ever selected; every
  `remove` action has an undo; every brand file validates.
- API tests with FastAPI's TestClient incl. missing/wrong token and bad Host header.
- Real device: the Redmi must give the same CHECK/FIX result as v1.

## Left to the builder
- Exact getprop keys per skin (One UI, ColorOS, Funtouch/OriginOS, OxygenOS, HiOS/XOS, MagicOS,
  HyperOS/MIUI) — verify from public sources; unknown → skin `unknown`, still works.
- Package layout/migration of `phone_doctor/` → `revivo/` while keeping `run.py` working.
- Port choice for the API; job store (in-memory is fine).
- How the rulebook refresh script pins and diffs UAD-ng updates.
