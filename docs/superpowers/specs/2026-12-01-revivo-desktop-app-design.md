# Revivo v2 — Project #3: Rust + Tauri Desktop App (Design)

Date: 2026-12-01 · Status: approved direction (architecture A, agreed in project #1)
Builds on: `2026-11-29-revivo-multibrand-engine-design.md` (#1 engine + local API),
`2026-11-30-revivo-local-ai-layer-design.md` (#2 advisor)

## Intent
The Tkinter window works but is Windows-first, plain, and has no way to tell the advisor
"that suggestion was useful / not useful". Project #3 adds a desktop app in Rust + Tauri that
runs on Windows, Mac and Linux and drives the existing Python engine through its local API.
The engine, rulebook and safety rules do not move: the desktop app is only a new face.

## Goals
1. **Start the engine for the user.** The app finds the engine (packaged `Revivo.exe` next to it,
   or `python run.py` in a source checkout), starts it on a free `127.0.0.1` port, waits until it
   answers, and stops it on exit. If the app crashes, the engine notices and exits by itself.
2. **Same four buttons as the Tkinter app:** CHECK (with Advice), FIX (checklist + confirm),
   UNDO, DEEP CLEAN (scan + confirm). Same wording, same confirmations.
3. **Advice feedback buttons.** Each ranked suggestion gets 👍 / 👎, sent to
   `POST /advice/feedback` — closes the "GUI feedback buttons" gap in STATUS.
4. **Live job progress.** FIX, UNDO and DEEP CLEAN show the engine's log lines as they arrive.
5. Cross-platform build in CI (Windows, macOS, Linux).

## Non-goals (this project)
Code signing, auto-update, installers with a bundled Python runtime, the Kotlin phone app,
new engine features beyond the two small API additions below.

## Anti-goals (failure even if it works)
- The API token reaching the web view or being logged.
- The web view loading anything remote, or being able to call the engine directly.
- FIX or DEEP CLEAN running without the same confirmation step the Tkinter app has.
- An engine process left running after the app is closed or killed.
- The desktop app offering an action or package the engine did not offer (it only echoes
  what `/plan`, `/advice` and `/deepclean/scan` returned; the engine re-checks anyway).

## Approaches considered
| | Approach | Trade-off |
|---|---|---|
| **A ✔** | Tauri 2; all HTTP in Rust; web view calls Tauri commands only; plain HTML/JS UI, no npm build | Token stays in Rust; tiny supply chain; UI is hand-written |
| B | Tauri + React/Vite; web view calls the API with `fetch` | Nicer UI tooling; token in JS, CORS needed, npm dependency tree |
| C | Pure Rust UI (egui/iced) | One language; no web skills reuse, weaker text/table layout |

## Design

### Layout
```
desktop/
  Cargo.toml          workspace: core, src-tauri
  core/               revivo-core — plain Rust, no webview, fully unit-tested
    types.rs          serde types for /devices, /plan, /advice, /jobs, /deepclean/scan
    config.rs         where the engine is, base dir, token file, free port
    client.rs         blocking HTTP client: token + Host headers, errors mapped to text
    jobs.rs           poll /jobs/{id} until done, report new log lines once each
    engine.rs         spawn / wait-ready / stop the engine child process
  src-tauri/          revivo-desktop — thin Tauri shell, one command per endpoint
  ui/                 index.html, style.css, app.js, logic.js (pure helpers, node-tested)
```

### Engine lifecycle
1. **Attach first:** if `<base>/.revivo/token` exists and `GET /devices` on port 8765 answers
   200 with it, use that engine (the user started `python run.py --api` by hand).
2. **Else spawn:** pick a free port by binding `127.0.0.1:0`; run
   `<engine> --api --port P --parent-pid <our pid>`. Engine = `Revivo(.exe)` next to the desktop
   executable (base = that folder), else `$REVIVO_PYTHON` / `python` / `python3` with `run.py` from
   `$REVIVO_HOME` or the nearest ancestor of the cwd / executable that has `run.py` (base = there).
3. **Ready =** token file readable *and* `GET /devices` returns 200 with it. A 401 means the file
   still holds the previous run's token, so it is re-read on every try. Give up after 20 s with the
   engine's own stderr tail in the message.
4. **Stop:** the child is killed when the app exits (`Drop`). `--parent-pid` makes the engine poll
   its parent every 2 s and exit if it has gone — covers crashes and Task Manager kills.

### Two engine additions (backwards compatible)
- `GET /plan` also returns `"actions"`: the default FIX actions that exist in the catalog and
  apply to the phone's brand, as `{id, title, risk}`. The desktop checklist needs them; the
  Tkinter app keeps using `DEFAULT_ACTIONS` directly.
- `run.py --api --parent-pid N`: watchdog thread, exits the engine when process N is gone
  (Windows: `OpenProcess` + `GetExitCodeProcess`; POSIX: `os.kill(N, 0)`).

### Security
- The web view never sees the token or port. Every engine call is a Tauri command in Rust.
- CSP `default-src 'self'`; no remote URLs; capability file grants only `core:default`
  (window + events). No shell, fs or http plugins.
- The client always sends `Host: 127.0.0.1:<port>`, so the engine's Host guard keeps working.

### UI
One window, four big buttons on top (CHECK, FIX, UNDO, DEEP CLEAN), a phone line, and one
content pane:
- **CHECK** → score, storage, RAM, battery, heat, animations, biggest apps, then **Advice**:
  findings by severity and ranked suggestions with their one-line reason and 👍 / 👎.
- **FIX** → checklist from `/plan` (ticked = pre-ticked, ⚠ warnings shown) plus the default
  actions; a confirm dialog shows "N apps will be removed, M restricted" — same text as Tkinter.
- **UNDO** → confirm, then live log.
- **DEEP CLEAN** → scan list with sizes and kinds, all ticked, total shown; confirm says the
  deletion cannot be undone.

### Testing
- `cargo test -p revivo-core`: types parse real engine JSON; client against a tiny in-test
  HTTP server (headers, 401/409 mapping); job polling; engine locator; spawn + ready + stop
  with a fake engine script.
- `node --test desktop/ui`: summary text, size text, plan building, severity sort.
- `pytest`: `/plan` actions, `--parent-pid` watchdog.
- CI builds the Tauri app on all three OSes.
