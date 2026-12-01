# Revivo — Phone Doctor

One-click health **CHECK**, safe **FIX**, full **UNDO** and an opt-in **DEEP CLEAN** for Android phones
from 12 brand families, from a Windows laptop over USB. No root, no bootloader unlock.

## Supported brands
| Brand family | Status |
|---|---|
| Xiaomi / Redmi / POCO (HyperOS, MIUI) | **Tested** on a Redmi Note 11T 5G |
| Samsung, Oppo / Realme, Vivo / iQOO, OnePlus, Motorola, Google Pixel, Nothing, Tecno / Infinix / itel, Nokia, Lava, Honor | Community-tested (package lists from UAD-ng, not yet run on a real phone by this project) |
| Anything else | Works with generic lists; nothing is pre-ticked |

Lava has no brand-specific lists yet (only the generic Google/AOSP/carrier ones).

## Phone setup (once)
1. Settings → About phone → tap **Build number** (Xiaomi: **OS version**) 7 times.
2. Developer options → **USB debugging** ON. Xiaomi also needs **USB debugging (Security settings)**.
3. Set USB to **File transfer**, plug in with a good data cable, unlock the phone, tap **Allow**.

## Run
- **Download** `Revivo.exe` from [Releases](https://github.com/Achyut0617/revivo/releases) and double-click it.
  On first run it offers to download Google's official Android platform-tools (ADB, ~7 MB) next to the exe.
- From source: `pip install -r requirements.txt`, then `python run.py`.

## What the buttons do
| Button | What it does |
|---|---|
| CHECK | Detects the phone (brand, skin, Android version), then storage, RAM, battery (charge, temperature, capacity left), heat, animations, removable apps, biggest apps, score /100, and an **Advice** section (problems found, best fixes first, tips). Saved to `reports/`. |
| FIX | Opens a checklist. **Ticked** = recommended for this phone; **unticked** = optional. You confirm a summary ("N apps will be removed, M restricted") before anything changes. Then removes the chosen apps for your user (`pm uninstall -k --user 0`), sets animations to 0.5x, clears caches, trims storage, recompiles apps. Every reversible change is saved to `backups/` first. |
| UNDO | Restores every app and setting FIX changed, including backups made by v0.1.0. |
| DEEP CLEAN | Lists app caches, thumbnails, logs and leftovers of removed apps with sizes; deletes only what you keep ticked after a confirmation. **Never** touches photos, videos, WhatsApp media, Download, Documents or Music. Deletions can't be undone. |

What gets ticked:
- **Tested brand** (Xiaomi): exactly the list tested on a real phone.
- **Community brands**: the brand's own "Recommended" apps from UAD-ng, plus carrier apps.
- **Unknown brand**: nothing ticked.
- Expert/Unsafe apps and the never-touch list (calls, SMS, contacts, camera, settings, Play Store,
  launcher, keyboard, installer, updater, system UI…) are never shown. An app another installed app needs
  is never pre-ticked and shows a ⚠ warning.

Only the main user (user 0) is changed; work profiles and second spaces are left alone.

## Desktop app (new, Windows / Mac / Linux)
A Rust + Tauri app with the same four buttons, plus 👍 / 👎 on each Advice suggestion so the advisor
learns what you found useful. It starts the engine by itself and stops it when you close the window
(and the engine exits on its own if the app crashes).

- **Windows:** put `revivo-desktop.exe` next to `Revivo.exe` (CI builds both: artifact `revivo-desktop-Windows`)
  and run `revivo-desktop.exe`.
- **From source (any OS):** `pip install -r requirements.txt`, then `cd desktop && cargo run -p revivo-desktop`.
  It finds `run.py` by walking up from the current folder; set `REVIVO_HOME` (repo folder) or
  `REVIVO_PYTHON` (which Python) if needed. Linux needs `libwebkit2gtk-4.1-dev` to build.
- If an engine is already running on port 8765 (`python run.py --api`), the app uses it instead.

The window never sees the engine's token: every call goes through the app's Rust side, the page may
only load its own files, and FIX / UNDO / DEEP CLEAN always ask first, with the same wording as the
classic window.

## Advice (local AI)
After every CHECK, Revivo's advisor lists the problems it found (storage nearly full, worn or hot battery,
heat, low free RAM, slow animations, bloat, one huge app) and ranks the fixes that address them, each with a
one-line reason. It runs entirely on your computer: no internet, no account, no phone serial stored.

- It can only suggest actions from the rulebook's catalog (`rulebook/actions.json`) and apps FIX already
  ticked for your phone. Protected apps can never appear. FIX still asks before changing anything.
- It learns per phone: after a FIX, the next CHECK measures whether each action helped (storage, free RAM,
  animations, bloat, score) and adjusts how highly it ranks that action next time. Its notes live in
  `.revivo/ai/<brand>-<model>.json`; delete the file to reset.
- Which fixes answer which problem is data in `rulebook/remedies.json`.

## Local API (used by the desktop app and the coming phone app)
`python run.py --api [--port 8765] [--parent-pid P]` starts the engine on `127.0.0.1` only (`--parent-pid`:
exit when process P is gone; the desktop app uses it). A random token is written to
`.revivo/token`; every request needs the `X-Revivo-Token` header, and requests with any Host other than
`127.0.0.1`/`localhost` are refused, so web pages can't drive it.

Endpoints: `GET /devices`, `POST /check`, `GET /plan` (apps plus the default FIX `actions`), `POST /fix`, `POST /undo`, `POST /deepclean/scan`,
`POST /deepclean/clean`, `GET /jobs/{id}`, `GET /reports`, `GET /advice` (findings, ranked suggestions and a
`plan` you can POST to `/fix` as-is), `POST /advice/feedback` (`{"action": "recompile", "accepted": false}`).

```
curl -H "X-Revivo-Token: $(cat .revivo/token)" http://127.0.0.1:8765/devices
```

## Not covered (yet)
Camera quality, OS rollback, root-only tweaks. Software can't fix a worn battery.

## Develop
- Tests: `python -m pytest -q` (engine), `cd desktop && cargo test -p revivo-core` (desktop core),
  `node --test desktop/ui-tests/*.test.mjs` (desktop UI helpers). CI runs all three on every push.
- Desktop app: `cd desktop && cargo run -p revivo-desktop`; release build `cargo build --release -p revivo-desktop`
- Refresh the UAD-ng list: `python tools/update_rulebook.py` (records the commit in `rulebook/SOURCE.md`)
- Build: `pyinstaller --onefile --windowed --name Revivo --add-data "rulebook;rulebook" run.py`

Layout: `rulebook/` (data shared by every app: brands, overrides, protected list, action catalog, remedies,
schemas), `revivo/engine/` (detect, selection, fixes, deep clean, checks), `revivo/engine/ai/` (findings,
suggestions, ranking, learning), `revivo/api/`, `revivo/gui/`, `desktop/core/` (Rust: engine client, start/stop,
jobs), `desktop/src-tauri/` (Tauri shell), `desktop/ui/` (HTML/CSS/JS, no build step).

## License
GPL-3.0, see [LICENSE](LICENSE). (Release v0.1.0 was published under MIT.)

Package lists: [Universal Android Debloater Next Generation](https://github.com/Universal-Debloater-Alliance/universal-android-debloater-next-generation)
(GPL-3.0), vendored in `rulebook/uad_lists.json`; source commit in `rulebook/SOURCE.md`.

## Roadmap (v2)
1. ~~12-brand rulebook + engine + local API~~ (done)
2. ~~Local AI layer: finds problems and ranks safe fixes on the user's own device~~ (done)
3. ~~Rust + Tauri desktop app (Windows / Mac / Linux)~~ (done; not yet run with a real phone)
4. Kotlin on-phone app (Shizuku)
5. Laptop and network features
