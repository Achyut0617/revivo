# Revivo v2 #3 — Rust + Tauri Desktop App Implementation Plan

**Goal:** A cross-platform desktop app that starts the Python engine, drives CHECK / FIX / UNDO /
DEEP CLEAN through the local API, and adds feedback buttons for the advisor.

**Spec:** `docs/superpowers/specs/2026-12-01-revivo-desktop-app-design.md`

**Tech:** Rust 2021, Tauri 2, serde, ureq (blocking HTTP); plain HTML/CSS/JS (no npm build);
node's built-in test runner for UI helpers; pytest for the two engine additions.

## Global constraints
- The API token never leaves Rust (not in the web view, not in logs).
- All HTTP goes to `127.0.0.1` with the `X-Revivo-Token` and `Host` headers.
- The UI only sends back packages/actions/paths the engine offered; the engine re-checks anyway.
- FIX, UNDO and DEEP CLEAN always confirm first, with the Tkinter app's wording.
- No engine process outlives the app.
- All existing Python tests keep passing.

## Tasks (one commit each)
- [ ] 1. Design spec
- [ ] 2. This plan
- [ ] 3. `desktop/` Cargo workspace; `revivo-core::types` (serde types for every endpoint) + tests
- [ ] 4. `revivo-core::config` — engine locator, base dir, token file, free port + tests
- [ ] 5. `revivo-core::client` — blocking client, token + Host headers, error mapping + tests
- [ ] 6. `revivo-core::jobs` — poll `/jobs/{id}`, new log lines once, timeout + tests
- [ ] 7. `revivo-core::engine` — attach-or-spawn, wait ready, stop on drop + tests
- [ ] 8. API: `GET /plan` returns the default catalog actions for the brand + tests
- [ ] 9. Engine: `--parent-pid` watchdog + tests
- [ ] 10. `src-tauri` shell: state, one command per endpoint, job-log events, CSP, capabilities
- [ ] 11. UI: layout, phone line, CHECK report and Advice with 👍 / 👎 + node tests
- [ ] 12. UI: FIX checklist + confirm, UNDO, DEEP CLEAN scan + confirm, live log + node tests
- [ ] 13. CI workflow (tests + Tauri build on 3 OSes), README + STATUS

## Review focus
1. Stale token file from the last run → client keeps re-reading until 200, never uses it blindly.
2. Engine fails to start (no Python) → clear message in the app, no hang.
3. App killed → engine exits within a few seconds (`--parent-pid`).
4. Job that errors → UI shows the error line and re-enables the buttons.
