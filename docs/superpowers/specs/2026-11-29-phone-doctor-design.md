# Phone Doctor — Design (Level 1, no root)

Date: 2026-11-29
Status: Approved by user (camera work deferred)

## Intent
The user's Redmi Note 11T 5G has become slow after 2–3 years of OS updates. They want a
one-click Windows tool that checks the phone's health, applies safe fixes, and can undo them,
using only their own USB-debugging access (no root, no bootloader unlock).

## Target device
- Redmi Note 11T 5G (codename `evergo`), MediaTek Dimensity 810
- HyperOS 1.0.1.0.TGBINXM (India, Android 13), 64 GB storage / 6 GB RAM
- USB debugging + "USB debugging (Security settings)" enabled

## Goals
1. **Check** — health report: storage used %, largest app sizes, battery health/temp/cycle info
   (where exposed), thermal status, RAM, count of removable bloat, animation scales, a 0–100 score.
2. **Fix** (one click) — remove curated HyperOS bloat for user 0 (`pm uninstall -k --user 0`),
   trim caches (`pm trim-caches`), recompile apps (`cmd package compile -m speed-profile -a`),
   `sm fstrim`, set animation scales to 0.5x, restrict background for removed-candidate heavy apps.
3. **Undo** — every change is logged to a local JSON backup before it is applied; Undo replays
   the inverse (`cmd package install-existing <pkg>`, restore animation values).

## Non-goals
- Camera fixes / GCam (deferred to a later phase)
- Rooting, bootloader unlock, custom ROMs, OS downgrade
- Support for other brands (the bloat list is HyperOS/MIUI specific; structure allows adding more)

## Anti-goals (failure even if it "works")
- Removing anything that breaks calls, SMS, camera, settings, security, Play Store, launcher,
  keyboard, or the update system.
- Any change that cannot be undone from the tool.
- Data loss of user files (the tool never deletes user media/files; it only reports large ones).

## Constraints
- Windows 11, Python 3.12 available; ADB is **not** installed → the tool fetches Google's official
  platform-tools on first run (or uses one already on PATH).
- HyperOS may block some `pm`/settings commands without "USB debugging (Security settings)";
  the tool must report blocked steps instead of failing silently.
- Every fix step must be independent: one failure doesn't stop the others.

## Approaches considered
| Approach | Trade-off | Decision |
|---|---|---|
| **Windows desktop app: Python + ADB, packaged as .exe** | Fast to build, full ADB power, no phone install | **Chosen** |
| On-phone app using Shizuku | No laptop needed, but needs Android dev (Kotlin) + Shizuku setup; days not hours | Rejected for now |
| Plain command-line script | Fastest, but not "one click" for the user | Rejected (kept as internal core) |

## Design decisions (builder's calls, user may override)
- GUI: Tkinter (ships with Python, no extra deps); packaged with PyInstaller.
- Code split: `adb.py` (device I/O) · `checks.py` · `fixes.py` · `bloat_hyperos.json` (curated
  list with a reason per package) · `backup.py` (undo log) · `app.py` (GUI). Core logic is testable
  without a phone by faking `adb` output.
- Bloat list is conservative: ads/analytics (`com.miui.msa.global`, `com.miui.analytics`), GetApps,
  Mi Browser, Mi Video/Music, preinstalled third-party apps, etc. Each entry marked safe/optional.
- Report also saved as an HTML/text file in `reports/` with a timestamp, so before/after can be compared.
