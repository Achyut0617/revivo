# Revivo v2 #2 — Local AI Layer Implementation Plan

**Goal:** Add an on-device advisor that finds problems in a CHECK report, ranks only catalog-safe fixes,
and learns per phone from measured outcomes.

**Spec:** `docs/superpowers/specs/2026-11-30-revivo-local-ai-layer-design.md`

**Tech:** Python 3.12, stdlib only for the AI layer (json, math, dataclasses); FastAPI for the endpoints; pytest.

## Global constraints
- The advisor never invents actions: every suggestion's `action` is a key of `rb.actions`.
- `remove` / `restrict` suggestions only carry packages from `Selection.ticked`, and never protected ones.
- Learning data stays in `<base>/.revivo/ai/`; no serial numbers, no network.
- A corrupt profile resets to priors and never raises.
- All existing tests keep passing.

## Tasks (one commit each)
- [x] 1. Design spec
- [x] 2. This plan
- [ ] 3. `revivo/engine/ai/findings.py` — `Finding`, `find_problems(report)` + tests
- [ ] 4. `rulebook/remedies.json` + `schemas/remedies.schema.json`; `Rulebook.remedies`, loader checks + tests
- [ ] 5. `revivo/engine/ai/suggest.py` — `Suggestion`, `build_suggestions(findings, rb, selection, brand_id)` + tests
- [ ] 6. `revivo/engine/ai/rank.py` — `score()`, `rank()`, `why` text + tests
- [ ] 7. `revivo/engine/ai/store.py` — `device_key()`, `ProfileStore` load/save, corrupt-file reset + tests
- [ ] 8. `revivo/engine/ai/learn.py` — `benefit()`, `summarize()`, `record_outcome()`, `record_feedback()` + tests
- [ ] 9. `revivo/engine/ai/advisor.py` — `advise()` and `Advice.plan` (FixPlan-shaped) + tests
- [ ] 10. API: `GET /advice`, `POST /advice/feedback`, pending outcome on `/fix`, settled on `/check` + tests
- [ ] 11. Report: `format_advice()`; GUI CHECK shows advice + tests
- [ ] 12. Safety tests across the whole layer (smuggling protected / un-offered / unknown actions)
- [ ] 13. README + STATUS

## Review focus
1. A finding whose remedy names `remove` on a phone with nothing ticked → no empty suggestion.
2. Unknown brand → findings still work, no remove suggestion (nothing ticked).
3. `/fix` job that fails → no pending outcome is learned as success.
4. Profile file containing `"not json"` → advice still returned, priors used.
