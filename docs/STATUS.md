# Revivo — Status (2026-12-01)

## Achieved
### v1 (tested on one Redmi Note 11T 5G, HyperOS 1.0.1.0.TGBINXM)
| Area | Result |
|---|---|
| Health check | Storage, RAM, battery (level, temp, capacity %, cycles), heat, animations, bloat, biggest apps, score /100 |
| One-click fix | 13 bloat apps removed (user 0), 1 restricted, animations 0.5x, caches trimmed, fstrim |
| Undo | Every change logged before applying; survives USB drops (keeps failed entries for retry) |
| Deep clean (manual) | +2.5 GB freed (gallery cache, update APKs, logs, thumbnails, leftovers); photos protected |
| Measured outcome | Free storage 1.1 GB -> 4.6 GB (98% -> 91% used) |
| Diagnosis | Found real root causes: battery at 46% capacity (1364 cycles), storage nearly full |

### v2 project #1: 12-brand engine
| Area | Result |
|---|---|
| Rulebook | 12 brand profiles, UAD-ng list (5,399 packages, pinned commit), tested overrides, protected list, action catalog, JSON Schemas |
| Detection | Brand family, skin + version, Android version, model, users, from one `getprop` |
| Selection | User-approved policy (tested / community / unknown), dependency warnings, protected + Expert/Unsafe never shown |
| FIX / UNDO | Catalog-driven, user 0 only, reads v1 backups |
| Deep clean | Now a button: scan with sizes, confirm, path guard refuses photos/media/Download/Documents/Music |
| Local API | FastAPI on 127.0.0.1, token + Host guard, background jobs |
| GUI | FIX checklist, DEEP CLEAN button, phone line in status bar; `Revivo.exe` rebuilt |
| Quality | 160 automated tests |

### v2 project #2: local AI layer
| Area | Result |
|---|---|
| Findings | 8 detectors with severity + evidence (storage, worn battery, hot battery, heat, low RAM, animations, bloat, huge app) |
| Remedies | `rulebook/remedies.json` + schema; loader refuses actions outside the catalog |
| Suggestions | Only catalog actions for the brand and only ticked, non-protected apps |
| Ranking | Severity × learned benefit × risk and time penalties, with a one-line reason each |
| Learning | Per-phone Beta beliefs from measured before/after CHECKs and user feedback; on-device, no serial |
| Surfaces | Advice section in CHECK (GUI + saved report); `GET /advice`, `POST /advice/feedback` |
| Quality | 248 automated tests (88 new for the AI layer, including safety tests) |

### v2 project #3: Rust + Tauri desktop app
| Area | Result |
|---|---|
| Engine lifecycle | Finds packaged `Revivo.exe` or `run.py`, attaches to a running engine or spawns one on a free port, waits for a working token, stops it on exit |
| Crash safety | `--parent-pid` watchdog: engine exits when the app is killed (checked with `kill -9`) |
| Screens | CHECK report + Advice with 👍/👎 feedback, FIX checklist + confirm, UNDO, DEEP CLEAN scan + confirm, live job log |
| Security | Token stays in Rust; page talks only to Tauri commands; CSP self-only; capability `core:default` only |
| Engine changes | `/plan` lists default FIX actions; `--api` runs without Tk |
| Checked | Real Tauri app + real engine under Xvfb (Linux); UI flows with recorded engine data in Chrome |
| Quality | 260 Python tests, 37 Rust tests, 12 UI tests; CI on Windows, macOS, Linux |

## Not achieved / limits
| Item | Why |
|---|---|
| Other 11 brands on real phones | Only one test phone; lists are community (UAD-ng) until verified |
| Skin version keys for non-Xiaomi brands | Best-known getprop keys, not verified on devices; unknown keys just leave the version blank |
| Lava-specific lists | UAD-ng has no Lava packages |
| App recompile on the Redmi | Interrupted by unstable USB cable in v1 |
| System partitions / `/data/ota_package` | Blocked without root; system partitions are fixed-size, freeing them gives 0 GB |
| Camera quality | Deferred phase |
| Benchmark vs other tools, before/after speed numbers | Not done |
| AI learning on a real phone | Learning loop tested with fake ADB only; needs a few real FIX → CHECK cycles |
| Learning across phones | By design each phone learns alone; nothing is shared |
| Advice feedback in the classic window | 👍/👎 is in the desktop app only; the Tkinter window has none |
| Desktop app on a real phone | Built and run on Linux with no phone attached; Windows/Mac builds come from CI, not yet tried by hand |
| Desktop CHECK speed | CHECK then Advice reads the phone twice (the API has no combined call yet) |
| Desktop CHECK report file | The classic window saves CHECK to `reports/`; the desktop app does not yet |
| Installers / signing | Plain executables; no installer, code signing or auto-update; Mac/Linux need Python + the source for the engine |
