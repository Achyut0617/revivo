# Revivo — Status (2026-12-03)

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

### v1.0.0: ready-to-install product
| Area | Result |
|---|---|
| Installers | Windows per-user setup (no admin), macOS .dmg (ad-hoc signed), Linux .deb and .AppImage; engine bundled inside, no Python needed |
| Release | `Release` workflow: run by hand for installer artifacts; a `v*` tag makes a draft GitHub release |
| Data folder | Installed app keeps reports, backups, ADB and AI notes in the per-user folder; portable copies with existing `backups/` keep using them |
| ADB setup | **Get ADB** button downloads Google's platform-tools on Windows, macOS and Linux (zip-slip guarded, executable bit set) |
| CHECK speed | One call (`POST /checkup`) reads the phone once for report + advice; the desktop app now saves the report too |
| Layout | Root is just `app/`, `engine/`, `scripts/`, `docs/`; README is product-first, API and developer notes in `docs/` |
| Checked | Built the .deb and .AppImage here; installed the .deb and launched it from `/` with an empty home: bundled engine found, data in `~/.local/share/revivo`, engine stopped on exit. Frozen engine smoke-tested on its own |
| Quality | 272 Python tests (4 need Tk, run in CI), 44 Rust tests, 13 UI tests |

### v1.0.0 polish (same day)
| Area | Result |
|---|---|
| CHECK | Remembers each phone's last score: "+28 since 2 Dec" on screen and in the report |
| Reports | Reports screen (newest first, readable dates), Copy report; FIX, UNDO and DEEP CLEAN from the desktop app now save reports too (they didn't) |
| Safety | Window can't close while FIX / UNDO / clean is changing the phone |
| Usability | All / None on lists; Alt+C/F/U/D/R; version in the footer with a mismatch warning; ADB download progress |
| Classic window | 👍 / 👎 advice feedback (**Rate advice**) |
| Fixes | "1 app" not "1 apps"; Rate-advice button cut off in the first layout (seen in the real window, moved) |
| Developer | `engine/tools/fake_phone/adb` (stateful pretend Redmi, `FAKE_PHONE_DELAY`), end-to-end CHECK → FIX → CHECK → UNDO test through the real `Adb` class, CI job that freezes and starts the bundled engine |
| Community | CHANGELOG; GitHub issue forms for phone reports and bugs |
| Checked | Every desktop change clicked through in the real app (Xvfb + openbox) against the fake phone: CHECK 21 → FIX → CHECK 49 "+28", close blocked mid-FIX then allowed, None → "0 apps", Alt+R, copy reached the X clipboard. Classic window run with Tk: CHECK, Rate advice, 👎 saved |
| Quality | 286 Python tests (all run here, Tk included), 46 Rust tests, 21 UI tests |

### Connection and history (2026-12-03)
| Area | Result |
|---|---|
| Phone status | Fixed: the API reduced every problem to "No phone found"; now the desktop app hears "tap Allow", "offline", "USB permissions" and "pick one", with matching help on the start screen |
| Several phones | Picker in the header (by model, from `adb devices -l`); only phones that allowed debugging can be picked |
| Wi-Fi | Wireless debugging pair + connect, input checked before adb runs; adb's "failed to connect" (exit 0) counts as a failure |
| History | Each CHECK's score, storage, free RAM, battery capacity and removable apps kept per phone (last 100, separate from the advisor's FIX log); chart + table |
| Jobs | Progress {done, total} for FIX, UNDO, DEEP CLEAN; progress bar; taskbar flash when a job ends unfocused |
| Reports | Open folder button |
| Checked | All in the real app against the fake phone (now able to act as several phones and pair over Wi-Fi): picker with two phones, locked phone help, Wi-Fi wrong code → right code → connect → CHECK, History after FIX (21 → 49), progress "Step 5 of 20" → "20 of 20 done", attention flag set only when unfocused, Open folder via a recording xdg-open. Bugs found that way and fixed: Enter closed the Wi-Fi dialog; chart lost its gridlines; history first collided with the advisor's own "history" key |
| Release | `v1.0.0` tag approved by the owner but refused by this session's GitHub access (HTTP 403 on tags); to be pushed from the owner's laptop or built with Actions → Release → Run workflow |
| Quality | 305 Python tests (all run here, Tk included), 50 Rust tests, 28 UI tests |

## Not achieved / limits
| Item | Why |
|---|---|
| Desktop app with a real phone | Left to the owner to try on his Redmi; every flow was run against the fake phone built from that Redmi's data |
| Windows / macOS installers run by hand | Built by the Release workflow; only the Linux installers were built and run here |
| Code signing, auto-update | Needs paid certificates; Windows shows "unknown publisher", macOS needs right-click → Open the first time |
| Other 11 brands on real phones | Only one test phone; lists are community (UAD-ng) until verified |
| Skin version keys for non-Xiaomi brands | Best-known getprop keys, not verified on devices; unknown keys just leave the version blank |
| Lava-specific lists | UAD-ng has no Lava packages |
| App recompile on the Redmi | Interrupted by unstable USB cable in v1 |
| System partitions / `/data/ota_package` | Blocked without root; system partitions are fixed-size, freeing them gives 0 GB |
| Camera quality | Deferred phase |
| Benchmark vs other tools, before/after speed numbers | Not done |
| AI learning on a real phone | Learning loop tested with fake ADB only; needs a few real FIX → CHECK cycles |
| Learning across phones | By design each phone learns alone; nothing is shared |
