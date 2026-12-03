//! Tauri shell: starts the engine, exposes one command per engine endpoint, streams job logs.
//!
//! The web view never sees the engine's port or token: it can only call the commands below, and
//! the capability file gives it nothing else (no shell, fs or http plugins).

use std::sync::Mutex;

use revivo_core::client::Client;
use revivo_core::config::{locate_engine_here, DEFAULT_PORT};
use revivo_core::engine::{Engine, START_TIMEOUT};
use revivo_core::jobs::{wait_job_with_progress, Poll};
use revivo_core::types::*;
use serde::Serialize;
use tauri::{AppHandle, Emitter, Manager, RunEvent, State, WindowEvent};

#[derive(Default)]
struct AppState {
    engine: Mutex<Option<Engine>>,
    /// Why the engine is not available, if it isn't (shown in the UI).
    error: Mutex<Option<String>>,
    /// Only one FIX / UNDO / clean at a time, like the engine's single worker.
    busy: Mutex<bool>,
}

#[derive(Clone, Serialize)]
struct EngineStatus {
    ready: bool,
    starting: bool,
    error: Option<String>,
    /// true if this app started the engine; false if it found one already running
    spawned: bool,
}

#[derive(Clone, Serialize)]
struct JobLine<'a> {
    line: &'a str,
}

fn status(state: &AppState) -> EngineStatus {
    let engine = state.engine.lock().unwrap();
    let error = state.error.lock().unwrap().clone();
    EngineStatus {
        ready: engine.is_some(),
        starting: engine.is_none() && error.is_none(),
        error,
        spawned: engine.as_ref().is_some_and(Engine::spawned),
    }
}

/// Locate and start (or attach to) the engine, then tell the window.
fn start_engine(app: &AppHandle) {
    let state = app.state::<AppState>();
    let result = locate_engine_here().and_then(|spec| Engine::start(&spec, Some(DEFAULT_PORT), START_TIMEOUT));
    match result {
        Ok(e) => {
            *state.engine.lock().unwrap() = Some(e);
            *state.error.lock().unwrap() = None;
        }
        Err(msg) => *state.error.lock().unwrap() = Some(msg),
    }
    let _ = app.emit("engine", status(&state));
}

fn client(state: &AppState) -> Result<Client, String> {
    if let Some(e) = state.engine.lock().unwrap().as_ref() {
        return Ok(e.client().clone());
    }
    Err(state.error.lock().unwrap().clone().unwrap_or_else(|| "Revivo engine is still starting…".into()))
}

/// Run a blocking engine call off the main thread.
async fn blocking<T, F>(state: &AppState, f: F) -> Result<T, String>
where
    T: Send + 'static,
    F: FnOnce(Client) -> Result<T, String> + Send + 'static,
{
    let c = client(state)?;
    tauri::async_runtime::spawn_blocking(move || f(c)).await.map_err(|e| e.to_string())?
}

/// Start a job with `start`, then follow it, emitting each log line as a `job-log` event.
async fn run_job<F>(app: AppHandle, state: &AppState, start: F) -> Result<Job, String>
where
    F: FnOnce(&Client) -> Result<JobRef, revivo_core::client::ClientError> + Send + 'static,
{
    {
        let mut busy = state.busy.lock().unwrap();
        if *busy {
            return Err("Another job (FIX, UNDO, DEEP CLEAN or Get ADB) is still running.".into());
        }
        *busy = true;
    }
    let c = client(state);
    let window_app = app.clone(); // `app` moves into the worker below
    let out = match c {
        Ok(c) => tauri::async_runtime::spawn_blocking(move || {
            let job = start(&c).map_err(|e| e.to_string())?;
            let progress_app = app.clone();
            wait_job_with_progress(
                &c,
                &job.job,
                Poll::default(),
                &mut |line| {
                    let _ = app.emit("job-log", JobLine { line });
                },
                &mut |p| {
                    let _ = progress_app.emit("job-progress", p);
                },
            )
            .map_err(|e| e.to_string())
        })
        .await
        .map_err(|e| e.to_string())
        .and_then(|r| r),
        Err(e) => Err(e),
    };
    *state.busy.lock().unwrap() = false;
    // A FIX or DEEP CLEAN can take minutes: if the user switched away, flash the taskbar entry.
    if let Some(w) = window_app.get_webview_window("main") {
        if !w.is_focused().unwrap_or(true) {
            let _ = w.request_user_attention(Some(tauri::UserAttentionType::Informational));
        }
    }
    out
}

#[tauri::command]
fn engine_status(state: State<'_, AppState>) -> EngineStatus {
    status(&state)
}

#[tauri::command]
async fn restart_engine(app: AppHandle, state: State<'_, AppState>) -> Result<EngineStatus, String> {
    if *state.busy.lock().unwrap() {
        return Err("Wait for the running job to finish first.".into());
    }
    if let Some(mut old) = state.engine.lock().unwrap().take() {
        old.stop();
    }
    *state.error.lock().unwrap() = None;
    let a = app.clone();
    tauri::async_runtime::spawn_blocking(move || start_engine(&a)).await.map_err(|e| e.to_string())?;
    Ok(status(&state))
}

#[tauri::command]
async fn devices(state: State<'_, AppState>) -> Result<Devices, String> {
    blocking(&state, |c| c.devices().map_err(|e| e.to_string())).await
}

#[tauri::command]
async fn check(state: State<'_, AppState>) -> Result<Report, String> {
    blocking(&state, |c| c.check().map_err(|e| e.to_string())).await
}

#[tauri::command]
async fn checkup(state: State<'_, AppState>) -> Result<Checkup, String> {
    blocking(&state, |c| c.checkup().map_err(|e| e.to_string())).await
}

#[tauri::command]
async fn setup_adb(app: AppHandle, state: State<'_, AppState>) -> Result<Job, String> {
    run_job(app, &state, |c| c.setup_adb()).await
}

#[derive(Clone, Serialize)]
struct Versions {
    app: &'static str,
    /// `None` if the engine is not running or too old to say.
    engine: Option<String>,
}

#[tauri::command]
async fn versions(state: State<'_, AppState>) -> Result<Versions, String> {
    let engine = blocking(&state, |c| Ok(c.version().ok().map(|v| v.engine))).await.unwrap_or(None);
    Ok(Versions { app: env!("CARGO_PKG_VERSION"), engine })
}

/// Where reports, backups and ADB live (shown so the user can find saved reports).
#[tauri::command]
fn data_folder(state: State<'_, AppState>) -> Option<String> {
    state.engine.lock().unwrap().as_ref().map(|e| e.base().display().to_string())
}

#[tauri::command]
async fn advice(state: State<'_, AppState>) -> Result<Advice, String> {
    blocking(&state, |c| c.advice().map_err(|e| e.to_string())).await
}

#[tauri::command]
async fn feedback(state: State<'_, AppState>, action: String, accepted: bool) -> Result<(), String> {
    let fb = Feedback { action, accepted };
    blocking(&state, move |c| c.feedback(&fb).map(|_| ()).map_err(|e| e.to_string())).await
}

#[tauri::command]
async fn plan(state: State<'_, AppState>) -> Result<Plan, String> {
    blocking(&state, |c| c.plan().map_err(|e| e.to_string())).await
}

#[tauri::command]
async fn fix(app: AppHandle, state: State<'_, AppState>, body: FixBody) -> Result<Job, String> {
    if body.is_empty() {
        return Err("Nothing selected.".into());
    }
    run_job(app, &state, move |c| c.fix(&body)).await
}

#[tauri::command]
async fn undo(app: AppHandle, state: State<'_, AppState>) -> Result<Job, String> {
    run_job(app, &state, |c| c.undo()).await
}

#[tauri::command]
async fn deepclean_scan(state: State<'_, AppState>) -> Result<Vec<CleanItem>, String> {
    blocking(&state, |c| c.deepclean_scan().map_err(|e| e.to_string())).await
}

#[tauri::command]
async fn deepclean_clean(app: AppHandle, state: State<'_, AppState>, paths: Vec<String>) -> Result<Job, String> {
    if paths.is_empty() {
        return Err("Nothing selected.".into());
    }
    let body = CleanBody { paths };
    run_job(app, &state, move |c| c.deepclean_clean(&body)).await
}

#[tauri::command]
async fn reports(state: State<'_, AppState>) -> Result<Vec<String>, String> {
    blocking(&state, |c| c.reports().map_err(|e| e.to_string())).await
}

#[tauri::command]
async fn select_phone(state: State<'_, AppState>, serial: String) -> Result<Devices, String> {
    blocking(&state, move |c| c.select(&serial).map_err(|e| e.to_string())).await
}

#[tauri::command]
async fn wireless_pair(state: State<'_, AppState>, address: String, code: String) -> Result<Paired, String> {
    blocking(&state, move |c| c.wireless_pair(address.trim(), code.trim()).map_err(|e| e.to_string())).await
}

#[tauri::command]
async fn wireless_connect(state: State<'_, AppState>, address: String) -> Result<Devices, String> {
    blocking(&state, move |c| c.wireless_connect(address.trim()).map_err(|e| e.to_string())).await
}

/// Show the data folder (or one of its subfolders: "reports", "backups") in the file manager.
#[tauri::command]
fn open_data_folder(state: State<'_, AppState>, sub: Option<String>) -> Result<(), String> {
    let base = state.engine.lock().unwrap().as_ref().map(|e| e.base().to_path_buf()).ok_or("The engine isn't running.")?;
    let dir = match sub.as_deref() {
        None => base,
        Some(s @ ("reports" | "backups")) => base.join(s),
        Some(_) => return Err("Unknown folder.".into()),
    };
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    std::process::Command::new(revivo_core::config::folder_opener())
        .arg(&dir)
        .spawn()
        .map(|_| ())
        .map_err(|e| format!("Could not open {}: {e}", dir.display()))
}

#[tauri::command]
async fn history(state: State<'_, AppState>) -> Result<History, String> {
    blocking(&state, |c| c.history().map_err(|e| e.to_string())).await
}

#[tauri::command]
async fn report_text(state: State<'_, AppState>, name: String) -> Result<ReportText, String> {
    blocking(&state, move |c| c.report(&name).map_err(|e| e.to_string())).await
}

pub fn run() {
    let app = tauri::Builder::default()
        .manage(AppState::default())
        .setup(|app| {
            let handle = app.handle().clone();
            std::thread::spawn(move || start_engine(&handle)); // window shows at once; UI waits for "engine"
            Ok(())
        })
        .on_window_event(|window, event| {
            // Closing mid-job would stop the engine while it is changing the phone.
            if let WindowEvent::CloseRequested { api, .. } = event {
                if *window.state::<AppState>().busy.lock().unwrap() {
                    api.prevent_close();
                    let _ = window.emit("close-blocked", ());
                }
            }
        })
        .invoke_handler(tauri::generate_handler![
            engine_status,
            restart_engine,
            devices,
            check,
            checkup,
            setup_adb,
            data_folder,
            versions,
            advice,
            feedback,
            plan,
            fix,
            undo,
            deepclean_scan,
            deepclean_clean,
            reports,
            report_text,
            select_phone,
            wireless_pair,
            wireless_connect,
            history,
            open_data_folder
        ])
        .build(tauri::generate_context!())
        .expect("error while building Revivo");

    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            if let Some(mut e) = handle.state::<AppState>().engine.lock().unwrap().take() {
                e.stop(); // only kills an engine we started; --parent-pid covers crashes
            }
        }
    });
}
