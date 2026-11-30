# Revivo v2 #2 — Local AI Layer (Design)

Date: 2026-11-30. Builds on the 12-brand engine (`2026-11-29-revivo-multibrand-engine-design.md`).

## What it is
A small advisor that lives inside the Python engine and runs only on the user's own computer.
It reads a CHECK report, **finds the problems**, **ranks the safe fixes** that address them, and
**learns per phone** from what actually helped last time. No cloud, no network calls, no model
download: the "AI" is a transparent scoring model with Bayesian updates, so every suggestion can
explain itself in one sentence.

## Goals
1. **Findings** — turn a CHECK report into named problems with severity and evidence
   (storage nearly full, worn battery, overheating, low free RAM, slow animations, bloat, huge apps).
2. **Remedies as data** — `rulebook/remedies.json` maps each problem to catalog actions (with a prior
   benefit) or to plain-language hints. Shared by every future app (Tauri, Kotlin).
3. **Safe suggestions only** — the advisor may only propose actions that exist in `actions.json`
   and packages that `select_packages()` already ticked for this phone. Nothing else can reach FIX.
4. **Ranking** — score = severity × learned benefit × (1 − risk penalty) × (1 − time penalty).
5. **Per-phone learning** — a local profile per phone (`.revivo/ai/<brand>-<model>.json`) keeps a
   Beta(α, β) belief per action. After FIX, the next CHECK measures the outcome (score, storage,
   RAM, animations) and updates the beliefs. Rejecting a suggestion counts as a weak negative.
6. **Surfaces** — API: `GET /advice`, `POST /advice/feedback`; CHECK report gets an *Advice* section.

## Non-goals
Neural networks, cloud learning, sharing data between users, auto-running fixes without the
user's confirmation, new actions outside the catalog, root actions.

## Anti-goals (failure even if it works)
- The advisor suggesting a protected package, an un-offered package, or an action not in the catalog.
- Any suggestion that bypasses the existing FIX confirmation.
- Learning data leaving the machine, or containing the phone serial.
- A corrupt profile file crashing CHECK (it must reset to priors instead).

## Design

### Findings (`revivo/engine/ai/findings.py`)
`Finding(id, severity, title, evidence, fixable)`; severity ∈ high / medium / low.

| id | Rule | Severity |
|---|---|---|
| `storage_full` | storage ≥ 90 / 85 / 75 % | high / medium / low |
| `battery_worn` | capacity < 60 / 80 % | high / medium (not fixable) |
| `battery_hot` | temp ≥ 42 °C | medium |
| `overheating` | thermal status ≥ 3 / 2 | high / medium |
| `low_ram` | free RAM < 10 / 15 % | high / medium |
| `slow_animations` | any scale > 0.5 | low |
| `bloat` | ≥ 10 / ≥ 1 removable apps ticked | medium / low |
| `huge_app` | biggest app ≥ 2 GB | low (hint only) |

### Remedies (`rulebook/remedies.json`, validated by `schemas/remedies.schema.json`)
```json
{"storage_full": {"actions": [{"action": "trim_caches", "prior": 0.6}], "hints": ["…"]}}
```
Loader rejects unknown finding ids is not needed (data-driven), but rejects any `action` that is not in
`actions.json` and any `prior` outside 0–1.

### Suggestions and ranking (`suggest.py`, `rank.py`)
`Suggestion(action, title, packages, findings, prior, risk, reversible, timeout, score, why)`.
- `remove` / `restrict` suggestions carry exactly the selection's **ticked** packages of that kind.
- Actions whose `brands` list excludes the phone's brand are dropped.
- Same action from several findings is merged (findings joined, highest prior kept).
- Risk penalty: safe 0, caution 0.15, anything else 0.4. Time penalty: `min(0.2, timeout / 9000)`.
  Severity weight: high 1.0, medium 0.6, low 0.3.

### Learning (`store.py`, `learn.py`)
- Profile JSON: `{"version": 1, "actions": {id: {"alpha": a, "beta": b}}, "pending": {...}|null, "history": [...]}`.
- Benefit = (α + 2·prior) / (α + β + 2). Fresh phone = prior exactly.
- After `POST /fix` finishes, the API stores `pending = {before: summary, actions: [...]}`.
  The next CHECK compares: an action counts as a success if a metric it targets improved
  (storage_pct down ≥ 1, ram free up, animations ≤ 0.5, bloat count down) or the score went up.
- Feedback: reject → β += 0.5; accept → α += 0.25. History keeps the last 50 outcomes.
- Device key = `brand_id-model`, lower-case, `[a-z0-9_-]` only. No serial.

### API
- `GET /advice` → `{findings, suggestions, plan}` where `plan` is ready to POST to `/fix`.
- `POST /advice/feedback {action, accepted}`.
- `POST /fix` remembers the pending outcome; `POST /check` and `GET /advice` settle it.

## Testing
Unit tests per module with fixture reports; safety tests that try to smuggle protected / un-offered
packages and unknown actions through every path; corrupt and missing profile files; API tests
through the FakeAdb.
