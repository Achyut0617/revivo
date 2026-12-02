# Changelog

## 1.0.0 (unreleased)

First ready-to-install release: download, install, plug in the phone, press CHECK.

**Install and setup**
- Installers for Windows (per-user, no admin), macOS (.dmg) and Linux (.deb, .AppImage), with the engine inside, so no Python is needed
- **Get ADB** button downloads Google's platform-tools on Windows, macOS and Linux, with progress in the live log
- Reports, backups and what the advisor learned live in your user folder, so reinstalling keeps them

**Desktop app**
- CHECK reads the phone once for both the report and the advice, and shows the score change since your last check ("+28 since 2 Dec")
- **Reports** screen: read earlier CHECK, FIX, UNDO and DEEP CLEAN reports; **Copy report** button
- FIX, UNDO and DEEP CLEAN now save reports too
- **All / None** buttons on the FIX lists and DEEP CLEAN
- Keyboard shortcuts: Alt+C / F / U / D / R
- The window can't be closed while it is changing the phone
- The footer shows the version and warns if the app and engine don't match

**Classic window**
- 👍 / 👎 on advice (**Rate advice**), like the desktop app

**Fixes**
- "1 app", not "1 apps" (advice, reports, prompts)

**For developers**
- Simple layout: `app/`, `engine/`, `scripts/`, `docs/`
- `engine/tools/fake_phone/adb`: try everything without a phone
- CI builds and starts the bundled engine on every push; the Release workflow makes draft releases from `v*` tags

**Also new since 0.1.0** (built after it, first released here)
- 12 brand families with community app lists from UAD-ng, a protected list and an action catalog
- The on-computer advisor: finds problems, ranks safe fixes, learns per phone
- The Rust + Tauri desktop app and the local engine API

## 0.1.0 (29 Nov 2026)
First release: CHECK, FIX, UNDO and DEEP CLEAN for one Redmi Note 11T 5G, as a Windows `Revivo.exe` (MIT licence).
