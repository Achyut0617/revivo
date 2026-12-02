//! Start (or attach to) the Python engine and stop it again.
//!
//! * Attach: an engine the user started by hand (`python run.py --api`) is reused when the token
//!   in `<base>/.revivo/token` works on the default port.
//! * Spawn: otherwise start `<engine> --api --port <free> --parent-pid <us>` in the base folder and
//!   wait until `/devices` answers 200 with the token file's *current* content. A 401 means the file
//!   still has the previous run's token, so it is read again on every try.
//! * Stop: the child is killed when `Engine` is dropped; `--parent-pid` makes the engine exit by
//!   itself if this process dies without running `Drop`.

use std::collections::VecDeque;
use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::thread::{self, sleep};
use std::time::{Duration, Instant};

use crate::client::{Client, ClientError};
use crate::config::{free_port, read_token, EngineSpec};

/// Default time allowed for a cold start (PyInstaller unpacking can be slow on first run).
pub const START_TIMEOUT: Duration = Duration::from_secs(20);
const PROBE_TIMEOUT: Duration = Duration::from_secs(2);
const STDERR_LINES: usize = 20;

pub struct Engine {
    client: Client,
    child: Option<Child>,
    base: PathBuf,
}

impl std::fmt::Debug for Engine {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("Engine")
            .field("port", &self.client.port())
            .field("spawned", &self.child.is_some())
            .field("base", &self.base)
            .finish()
    }
}

/// A client for an engine already answering on `port` with the token in `base`, if any.
pub fn try_attach(base: &Path, port: u16) -> Option<Client> {
    let token = read_token(base)?;
    Client::with_timeout(port, token.clone(), PROBE_TIMEOUT).devices().ok()?;
    Some(Client::new(port, token))
}

fn tail(buf: &Mutex<VecDeque<String>>) -> String {
    let b = buf.lock().unwrap();
    if b.is_empty() {
        String::new()
    } else {
        format!("\n{}", b.iter().cloned().collect::<Vec<_>>().join("\n"))
    }
}

impl Engine {
    /// Attach to `attach_port` if an engine there accepts our token, else spawn one.
    pub fn start(spec: &EngineSpec, attach_port: Option<u16>, wait: Duration) -> Result<Engine, String> {
        if let Some(c) = attach_port.and_then(|p| try_attach(&spec.base, p)) {
            return Ok(Engine { client: c, child: None, base: spec.base.clone() });
        }
        Self::spawn(spec, wait)
    }

    /// Start a new engine on a free port and wait until it answers.
    pub fn spawn(spec: &EngineSpec, wait: Duration) -> Result<Engine, String> {
        let port = free_port().map_err(|e| format!("No free local port: {e}"))?;
        std::fs::create_dir_all(&spec.base)
            .map_err(|e| format!("Could not create Revivo's data folder {}: {e}", spec.base.display()))?;
        let mut cmd = Command::new(&spec.program);
        cmd.args(spec.args(port, std::process::id()))
            .current_dir(&spec.base)
            .env("PYTHONUNBUFFERED", "1")
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::piped());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            cmd.creation_flags(CREATE_NO_WINDOW);
        }
        let mut child = cmd.spawn().map_err(|e| {
            format!("Could not start the Revivo engine ({}): {e}", PathBuf::from(&spec.program).display())
        })?;

        // Keep the last lines of stderr for error messages; reading also stops the pipe filling up.
        let errs = Arc::new(Mutex::new(VecDeque::new()));
        if let Some(stderr) = child.stderr.take() {
            let errs = Arc::clone(&errs);
            thread::spawn(move || {
                for line in BufReader::new(stderr).lines().map_while(Result::ok) {
                    let mut b = errs.lock().unwrap();
                    if b.len() == STDERR_LINES {
                        b.pop_front();
                    }
                    b.push_back(line);
                }
            });
        }

        let mut engine = Engine { client: Client::new(port, ""), child: Some(child), base: spec.base.clone() };
        let deadline = Instant::now() + wait;
        loop {
            if let Some(status) = engine.child.as_mut().and_then(|c| c.try_wait().ok().flatten()) {
                engine.child = None;
                sleep(Duration::from_millis(50)); // let the reader thread catch the last lines
                return Err(format!("Revivo engine stopped while starting ({status}).{}", tail(&errs)));
            }
            if let Some(token) = read_token(&spec.base) {
                match Client::with_timeout(port, token.clone(), PROBE_TIMEOUT).devices() {
                    Ok(_) => {
                        engine.client = Client::new(port, token);
                        return Ok(engine);
                    }
                    Err(ClientError::Unauthorized) | Err(ClientError::Unreachable(_)) => {} // stale token / not up yet
                    Err(e) => return Err(format!("Revivo engine answered strangely: {e}")),
                }
            }
            if Instant::now() >= deadline {
                engine.stop();
                return Err(format!("Revivo engine did not start within {} s.{}", wait.as_secs(), tail(&errs)));
            }
            sleep(Duration::from_millis(150));
        }
    }

    pub fn client(&self) -> &Client {
        &self.client
    }

    /// True if this app started the engine (and will stop it); false if it attached.
    pub fn spawned(&self) -> bool {
        self.child.is_some()
    }

    pub fn base(&self) -> &Path {
        &self.base
    }

    /// Kill the engine if we started it. Safe to call twice.
    pub fn stop(&mut self) {
        if let Some(mut c) = self.child.take() {
            let _ = c.kill();
            let _ = c.wait();
        }
    }
}

impl Drop for Engine {
    fn drop(&mut self) {
        self.stop();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::ffi::OsString;
    use std::fs;

    /// A tiny stand-in for `run.py --api`, so these tests don't need the real engine's packages.
    const FAKE: &str = r#"
import os, sys, time, http.server, socketserver
mode = os.environ.get("FAKE_MODE", "ok")
port = int(sys.argv[sys.argv.index("--port") + 1])
assert "--parent-pid" in sys.argv and "--api" in sys.argv
os.makedirs(".revivo", exist_ok=True)
if mode == "crash":
    print("Traceback: engine exploded", file=sys.stderr, flush=True); sys.exit(3)
if mode == "hang":
    time.sleep(60)
if mode == "stale":
    open(".revivo/token", "w").write("old")
token = "fresh-token"
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        ok = self.headers.get("X-Revivo-Token") == token
        self.send_response(200 if ok else 401); self.send_header("Content-Type", "application/json"); self.end_headers()
        self.wfile.write(b'{"serial": null, "message": "No phone"}' if ok else b'{"error": "bad token"}')
class S(http.server.HTTPServer):
    def server_bind(self):  # skip HTTPServer's getfqdn(): reverse DNS can hang ~30 s on macOS runners
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "127.0.0.1", port
srv = S(("127.0.0.1", port), H)
if mode == "stale":
    time.sleep(0.6)
open(".revivo/token", "w").write(token)
srv.serve_forever()
"#;

    fn python() -> Option<String> {
        ["python3", "python"].into_iter().map(String::from).find(|p| {
            Command::new(p).arg("--version").stdout(Stdio::null()).stderr(Stdio::null()).status().is_ok_and(|s| s.success())
        })
    }

    fn fake_spec(dir: &Path, mode: &str) -> Option<EngineSpec> {
        let py = python()?;
        fs::write(dir.join("fake_engine.py"), FAKE.replace("os.environ.get(\"FAKE_MODE\", \"ok\")", &format!("{mode:?}"))).unwrap();
        Some(EngineSpec { program: py.into(), prefix: vec![dir.join("fake_engine.py").into_os_string()], base: dir.into() })
    }

    #[test]
    fn spawns_waits_and_stops() {
        let t = tempfile::tempdir().unwrap();
        let Some(spec) = fake_spec(t.path(), "ok") else { return eprintln!("no python, skipped") };
        let mut e = Engine::start(&spec, None, START_TIMEOUT).unwrap();
        assert!(e.spawned());
        assert_eq!(e.client().devices().unwrap().message, "No phone");
        let port = e.client().port();
        e.stop();
        assert!(Client::with_timeout(port, "fresh-token", PROBE_TIMEOUT).devices().is_err());
    }

    #[test]
    fn stale_token_is_reread_until_it_works() {
        let t = tempfile::tempdir().unwrap();
        let Some(spec) = fake_spec(t.path(), "stale") else { return };
        let e = Engine::spawn(&spec, START_TIMEOUT).unwrap();
        assert!(e.client().devices().is_ok());
    }

    #[test]
    fn crash_reports_stderr() {
        let t = tempfile::tempdir().unwrap();
        let Some(spec) = fake_spec(t.path(), "crash") else { return };
        let err = Engine::spawn(&spec, START_TIMEOUT).unwrap_err();
        assert!(err.contains("stopped while starting"), "{err}");
        assert!(err.contains("engine exploded"), "{err}");
    }

    #[test]
    fn hang_times_out_and_kills() {
        let t = tempfile::tempdir().unwrap();
        let Some(spec) = fake_spec(t.path(), "hang") else { return };
        let started = Instant::now();
        let err = Engine::spawn(&spec, Duration::from_millis(800)).unwrap_err();
        assert!(err.contains("did not start"), "{err}");
        assert!(started.elapsed() < Duration::from_secs(10));
    }

    #[test]
    fn missing_program_is_a_clear_error() {
        let t = tempfile::tempdir().unwrap();
        let spec = EngineSpec { program: OsString::from("revivo-no-such-python"), prefix: vec![], base: t.path().into() };
        let err = Engine::spawn(&spec, START_TIMEOUT).unwrap_err();
        assert!(err.starts_with("Could not start the Revivo engine"), "{err}");
    }

    #[test]
    fn attaches_to_a_running_engine() {
        let t = tempfile::tempdir().unwrap();
        let Some(spec) = fake_spec(t.path(), "ok") else { return };
        let first = Engine::spawn(&spec, START_TIMEOUT).unwrap();
        let second = Engine::start(&spec, Some(first.client().port()), START_TIMEOUT).unwrap();
        assert!(!second.spawned());
        assert_eq!(second.client().port(), first.client().port());
        drop(second); // attaching must not kill the other engine
        assert!(first.client().devices().is_ok());
    }

    #[test]
    fn creates_a_missing_data_folder() {
        let t = tempfile::tempdir().unwrap();
        let Some(mut spec) = fake_spec(t.path(), "ok") else { return };
        spec.base = t.path().join("fresh/data");
        let e = Engine::spawn(&spec, START_TIMEOUT).unwrap();
        assert!(e.base().join(".revivo/token").is_file());
    }

    #[test]
    fn attach_needs_a_working_token() {
        let t = tempfile::tempdir().unwrap();
        assert!(try_attach(t.path(), free_port().unwrap()).is_none()); // no token file
        fs::create_dir_all(t.path().join(".revivo")).unwrap();
        fs::write(t.path().join(".revivo/token"), "x").unwrap();
        assert!(try_attach(t.path(), free_port().unwrap()).is_none()); // nobody listening
    }
}
