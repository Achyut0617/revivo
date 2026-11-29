# Revivo — Phone Doctor

One-click health **CHECK**, safe **FIX**, and full **UNDO** for a Redmi Note 11T 5G (HyperOS),
from a Windows laptop over USB. No root, no bootloader unlock.

## Phone setup (once)
1. Settings → About phone → tap **OS version** 7 times.
2. Settings → Additional settings → Developer options:
   - **USB debugging** → ON
   - **USB debugging (Security settings)** → ON (Xiaomi needs this for FIX)
   - **Default USB configuration** → File transfer
3. Plug in with a good data cable, unlock the phone, tick **Always allow**, tap **Allow**.

## Run
- **Download** `PhoneDoctor.exe` from [Releases](https://github.com/Achyut0617/revivo/releases) and double-click it.
  On first run it offers to download Google's official Android platform-tools (ADB, ~7 MB) next to the exe.
- Or from source: `python run.py`.

> Built and tested on a Redmi Note 11T 5G (HyperOS 1.0, Android 13). The bloat list is HyperOS/MIUI-specific;
> other brands are planned.

## What the buttons do
| Button | What it does |
|---|---|
| CHECK | Storage, RAM, battery (charge, temperature, capacity left), heat, animations, removable bloat, biggest apps, score /100. Saved to `reports/`. |
| FIX | Removes curated HyperOS ad/analytics/preinstalled apps for your user (`pm uninstall -k --user 0`), stops 2 apps running in background, sets animations to 0.5x, clears app caches, trims storage, recompiles apps. Every reversible change is saved to `backups/` first. |
| UNDO | Restores every app and setting FIX changed (`cmd package install-existing`). |

Never touched: calls, SMS, contacts, camera, settings, security, Play Store, launcher, keyboard,
package installer, updater (see `PROTECTED` in `phone_doctor/bloat.py`).

## Not covered (yet)
Camera quality (planned next), OS rollback, root-only tweaks. Software can't fix a worn battery.

## Develop
`python -m pytest -q` · build: `.venv/Scripts/python -m PyInstaller --onefile --windowed --name PhoneDoctor --add-data "phone_doctor/bloat_hyperos.json;phone_doctor" run.py`

## License
GPL-3.0, see [LICENSE](LICENSE). (Release v0.1.0 was published under MIT.)

v2 uses the package lists of [Universal Android Debloater Next Generation](https://github.com/Universal-Debloater-Alliance/universal-android-debloater-next-generation) (GPL-3.0).

## Roadmap (v2)
1. 12-brand rulebook + engine (in design: `docs/superpowers/specs/2026-11-29-revivo-multibrand-engine-design.md`)
2. Local AI layer: finds problems and ranks safe fixes on the user's own device
3. Rust + Tauri desktop app (Windows / Mac / Linux)
4. Kotlin on-phone app (Shizuku)
5. Laptop and network features
