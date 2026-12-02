# Developing Revivo

## Run from source

```bash
pip install -r engine/requirements.txt
cd app && cargo run -p revivo-desktop        # desktop app; starts engine/run.py by itself
```

The desktop app finds `engine/` by walking up from the current folder. Set `REVIVO_HOME` (repo root or
`engine/`) or `REVIVO_PYTHON` (which Python) if needed. Linux needs `libwebkit2gtk-4.1-dev` to build.
In source mode, reports, backups and ADB go in `engine/` (ignored by git).

Other ways to run the engine:
- `cd engine && python run.py`: the classic Tkinter window (Windows-first, same four buttons)
- `cd engine && python run.py --api [--port 8765] [--data DIR]`: the local API only (see [API.md](API.md))

## Try it without a phone

`engine/tools/fake_phone/adb` pretends to be the Redmi Note 11T the project was tested on (Linux, macOS):

```bash
cd app && PATH="$PWD/../engine/tools/fake_phone:$PATH" cargo run -p revivo-desktop
```

CHECK, FIX, UNDO and DEEP CLEAN all work against it, and it remembers what FIX changed, so the
next CHECK scores higher. Delete `/tmp/revivo-fake-phone.json` to reset it.

## Tests

| What | Command |
|---|---|
| Engine (Python) | `cd engine && python -m pytest -q` |
| Desktop core (Rust) | `cd app && cargo test -p revivo-core` |
| Desktop screens (JS helpers) | `node --test app/ui-tests/*.test.mjs` |

CI runs all three on every push, the Rust and JS ones on Windows, macOS and Linux.

## Build an installer on your machine

```bash
pip install -r engine/requirements.txt
python scripts/build_engine.py      # engine → app/src-tauri/binaries/revivo-engine-<target>
python scripts/smoke_engine.py      # starts that program and checks it answers
cd app && npx @tauri-apps/cli@2 build --config src-tauri/tauri.release.conf.json
```

The installers land in `app/target/release/bundle/` (`nsis/` on Windows, `dmg/` on macOS,
`deb/` and `appimage/` on Linux). Each one carries the engine as `revivo-engine` next to the app.

## Release

1. Bump the version in `app/Cargo.toml` and `app/src-tauri/tauri.conf.json`.
2. Push a tag: `git tag v1.0.1 && git push origin v1.0.1`.
3. The **Release** workflow builds all installers and creates a **draft** release with them attached.
   Check it on GitHub, then press **Publish**.

To get installers without a release, run the **Release** workflow by hand (Actions → Release → Run workflow)
and download them from the run's artifacts.

Not done yet: code signing (Windows shows an "unknown publisher" warning; macOS is ad-hoc signed only) and auto-update.

## Folder guide

| Folder | What's there |
|---|---|
| `engine/revivo/engine/` | detect, selection, checks, fixes, backup/undo, deep clean, report text |
| `engine/revivo/engine/ai/` | advisor: findings, suggestions, ranking, per-phone learning |
| `engine/revivo/api/` | local API (FastAPI) and the parent-process watchdog |
| `engine/revivo/gui/` | classic Tkinter window |
| `engine/rulebook/` | brand profiles, app lists, overrides, protected list, action catalog, remedies, JSON schemas |
| `engine/tools/update_rulebook.py` | refresh the UAD-ng list (records the commit in `rulebook/SOURCE.md`) |
| `app/core/` | Rust: engine client, finding/starting/stopping the engine, jobs |
| `app/src-tauri/` | Tauri shell: one command per engine call; window settings; installer settings |
| `app/ui/` | the screens: plain HTML/CSS/JS, no build step |
| `scripts/` | build and smoke-test the bundled engine |
| `docs/design/` | the design specs and step-by-step plans for each project |
