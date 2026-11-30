# Revivo — Status (2026-11-30)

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
| GUI feedback buttons | Accept/reject is API-only for now; the Tauri app will add buttons |
