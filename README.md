# Revivo — Phone Doctor

Make a slow Android phone fast again from your laptop. Revivo **checks** the phone's health, **fixes**
what slows it down, can **undo** every change, and **deep cleans** junk files — over USB, with no root
and no bootloader unlock.

Works on Windows, macOS and Linux, with phones from 12 brand families.

## Install

Download the installer for your computer from **[Releases](https://github.com/Achyut0617/revivo/releases)**:

| Computer | File | Notes |
|---|---|---|
| Windows 10 / 11 | `Revivo_1.0.0_x64-setup.exe` | Installs for your user only, no admin needed. Windows may warn about an unknown publisher: click **More info → Run anyway**. |
| macOS 11+ (Apple Silicon) | `Revivo_1.0.0_aarch64.dmg` | Drag Revivo to Applications. First open: right-click → **Open**. |
| Linux | `.deb` (Ubuntu / Debian) or `.AppImage` (any distro) | `sudo apt install ./Revivo_1.0.0_amd64.deb`, or make the AppImage executable and run it. |

Everything is inside the installer. Python isn't needed.

## First run

1. **On the phone:** Settings → About phone → tap **Build number** 7 times (Xiaomi: **OS version**).
   Then Developer options → **USB debugging** ON (Xiaomi also: **USB debugging (Security settings)**).
2. **Plug in** with a data cable, set USB to **File transfer**, unlock the phone and tap **Allow**.
3. **Open Revivo.** If it says ADB isn't installed, click **Get ADB**. Revivo downloads Google's
   official platform-tools (~7 MB) once.
4. Press **CHECK**. If something is wrong (the phone is waiting for **Allow**, is offline, or Linux needs USB
   permissions), the start screen says what to do.

## The four buttons

| Button | What it does |
|---|---|
| **CHECK** | Storage, RAM, battery (charge, heat, capacity left), heat throttling, animations, removable apps, biggest apps and a score out of 100. Below that, **Advice** lists the problems it found and the best fixes first. Each check is saved as a text report. |
| **FIX** | A checklist of apps to remove and speed-ups to apply. Recommended items are already ticked. Nothing changes until you confirm. Every change is backed up first. |
| **UNDO** | Puts back every app and setting FIX changed. |
| **DEEP CLEAN** | Finds caches, thumbnails, logs and leftovers, shows their sizes and deletes only what you keep ticked. It never touches photos, videos, WhatsApp media, Download, Documents or Music. These deletions can't be undone. |
| History | The score of every CHECK as a chart, plus storage, free RAM, battery capacity and removable apps over time. |
| Reports | Every CHECK, FIX, UNDO and DEEP CLEAN is saved. Read them here, **Copy report** to share one, or **Open folder**. |

Shortcuts: **Alt+C** CHECK, **Alt+F** FIX, **Alt+U** UNDO, **Alt+D** DEEP CLEAN, **Alt+H** History, **Alt+R** Reports.

**No cable?** Press **Wi-Fi** (Android 11+): on the phone turn on Developer options → **Wireless debugging**, pair once
with the 6-digit code, then connect. **Several phones plugged in?** Pick one in the header; it shows each model.

**Safety rules built in:**
- Only the main user is changed. Work profiles and second spaces are left alone.
- Calls, SMS, contacts, camera, settings, Play Store, launcher, keyboard and system UI are never offered.
- An app that another app depends on is never pre-ticked and shows a ⚠.

## Supported phones

| Brand family | Status |
|---|---|
| Xiaomi / Redmi / POCO (HyperOS, MIUI) | **Tested** on a Redmi Note 11T 5G |
| Samsung, Oppo / Realme, Vivo / iQOO, OnePlus, Motorola, Google Pixel, Nothing, Tecno / Infinix / itel, Nokia, Lava, Honor | Community lists from UAD-ng; not yet run on a real phone by this project |
| Anything else | Generic lists only; nothing is pre-ticked |

## Advice that learns (stays on your computer)

After each CHECK the advisor ranks fixes for the problems it found, each with a one-line reason. After a FIX,
the next CHECK measures what actually helped (and shows your score change, e.g. "+28 since 2 Dec"), and
👍 / 👎 on a suggestion tells it what you found useful.
It only suggests actions from Revivo's own catalog. It runs offline and stores no phone serial number.

## Where your data is

Reports, backups (for UNDO), ADB and the advisor's notes are kept in:

- Windows: `%LOCALAPPDATA%\Revivo`
- macOS: `~/Library/Application Support/Revivo`
- Linux: `~/.local/share/revivo`

Delete `.revivo/ai/` in that folder to reset what the advisor learned.

Found a problem, or tried Revivo on a phone that isn't Xiaomi? Please
[open an issue](https://github.com/Achyut0617/revivo/issues/new/choose) and pick **Phone report**.

## Project layout

```
revivo/
├── app/        Desktop app: Rust + Tauri shell, plain HTML/CSS/JS screens
├── engine/     Python engine: checks, fixes, undo, deep clean, advisor, local API
│   └── rulebook/   Brand profiles, app lists, protected list, action catalog (data, not code)
├── scripts/    Build the engine into one program and smoke-test it
└── docs/       Status, developer guide, API, design history
```

- [CHANGELOG.md](CHANGELOG.md): what changed in each version
- [docs/STATUS.md](docs/STATUS.md): what works and what's still open
- [docs/DEVELOP.md](docs/DEVELOP.md): running from source, tests, building installers, releasing
- [docs/API.md](docs/API.md): the engine's local API

## Not covered

Camera quality, OS rollback and root-only tweaks. Software can't fix a worn battery; CHECK tells you when it's worn.

## License

GPL-3.0, see [LICENSE](LICENSE). (Release v0.1.0 was published under MIT.)

App lists come from [Universal Android Debloater Next Generation](https://github.com/Universal-Debloater-Alliance/universal-android-debloater-next-generation)
(GPL-3.0), vendored in `engine/rulebook/uad_lists.json`; the source commit is in `engine/rulebook/SOURCE.md`.
