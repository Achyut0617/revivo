//! Where the engine lives, which folder it uses, its token file, and a free port.
//!
//! Two ways to run:
//! * **Packaged:** `revivo-engine(.exe)` (the PyInstaller build of `engine/run.py`, shipped inside
//!   the installer) or the older `Revivo(.exe)` sits next to the desktop app. Its data folder
//!   (reports, backups, ADB, `.revivo/`) is the per-user app-data folder, because an installed
//!   app's own folder is read-only. A portable copy that already has `backups/` next to it keeps
//!   using that folder, so UNDO still finds earlier backups.
//! * **Source checkout:** `python run.py` in `engine/`, found through `$REVIVO_HOME` or by
//!   walking up from the working directory / the desktop executable. Data folder = `engine/`.

use std::ffi::OsString;
use std::net::TcpListener;
use std::path::{Path, PathBuf};

/// Port used by `python run.py --api` when started by hand; tried first for attaching.
pub const DEFAULT_PORT: u16 = 8765;

/// File names of a packaged engine next to the desktop app, preferred first: the installer's
/// sidecar, then the classic `Revivo` build.
pub fn engine_exe_names() -> [&'static str; 2] {
    if cfg!(windows) {
        ["revivo-engine.exe", "Revivo.exe"]
    } else {
        ["revivo-engine", "Revivo"]
    }
}

/// The classic engine build's file name (kept for callers and tests).
pub fn engine_exe_name() -> &'static str {
    engine_exe_names()[1]
}

/// The program that shows a folder in the system file manager.
pub fn folder_opener() -> &'static str {
    if cfg!(windows) {
        "explorer"
    } else if cfg!(target_os = "macos") {
        "open"
    } else {
        "xdg-open"
    }
}

/// Per-user folder for Revivo's data: `%LOCALAPPDATA%\Revivo` (Windows),
/// `~/Library/Application Support/Revivo` (macOS), `$XDG_DATA_HOME/revivo` or
/// `~/.local/share/revivo` (Linux and others). `None` if the environment names no home.
pub fn user_data_dir(env: &dyn Fn(&str) -> Option<String>) -> Option<PathBuf> {
    let var = |k: &str| env(k).filter(|v| !v.trim().is_empty()).map(PathBuf::from);
    if cfg!(windows) {
        var("LOCALAPPDATA").or_else(|| var("APPDATA")).map(|d| d.join("Revivo"))
    } else if cfg!(target_os = "macos") {
        var("HOME").map(|h| h.join("Library").join("Application Support").join("Revivo"))
    } else {
        var("XDG_DATA_HOME")
            .map(|d| d.join("revivo"))
            .or_else(|| var("HOME").map(|h| h.join(".local").join("share").join("revivo")))
    }
}

fn default_python() -> &'static str {
    if cfg!(windows) {
        "python"
    } else {
        "python3"
    }
}

/// How to start the engine and which folder it works in.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct EngineSpec {
    pub program: OsString,
    /// Arguments before `--api` (the script path in source mode, nothing when packaged).
    pub prefix: Vec<OsString>,
    /// Data folder: reports, backups, ADB and `.revivo/` (passed to the engine as `--data`).
    pub base: PathBuf,
}

impl EngineSpec {
    /// Full argument list for an API engine on `port` that exits when `parent_pid` is gone.
    pub fn args(&self, port: u16, parent_pid: u32) -> Vec<OsString> {
        let mut a = self.prefix.clone();
        for s in ["--api".to_string(), "--port".into(), port.to_string(), "--parent-pid".into(), parent_pid.to_string()] {
            a.push(s.into());
        }
        a.push("--data".into());
        a.push(self.base.clone().into_os_string());
        a
    }

    pub fn token_path(&self) -> PathBuf {
        token_path(&self.base)
    }
}

/// `<base>/.revivo/token`, written by the engine on every start.
pub fn token_path(base: &Path) -> PathBuf {
    base.join(".revivo").join("token")
}

/// The token in `<base>/.revivo/token`, or `None` if missing or empty.
pub fn read_token(base: &Path) -> Option<String> {
    let t = std::fs::read_to_string(token_path(base)).ok()?;
    let t = t.trim();
    (!t.is_empty()).then(|| t.to_string())
}

/// A port nobody is listening on right now (bind to 127.0.0.1:0, read it back, release it).
pub fn free_port() -> std::io::Result<u16> {
    Ok(TcpListener::bind(("127.0.0.1", 0))?.local_addr()?.port())
}

fn is_source_root(dir: &Path) -> bool {
    dir.join("run.py").is_file() && dir.join("revivo").join("api").join("server.py").is_file()
}

/// The nearest engine folder: each start and its ancestors, or their `engine/` subfolder
/// (the repo keeps the Python engine in `engine/` next to `app/`).
pub fn find_source_root(starts: &[&Path]) -> Option<PathBuf> {
    starts.iter().flat_map(|s| s.ancestors()).find_map(|d| {
        [d.to_path_buf(), d.join("engine")].into_iter().find(|c| is_source_root(c))
    })
}

pub const NOT_FOUND: &str = "Revivo engine not found. Reinstall Revivo, or set REVIVO_HOME \
to the folder that has run.py.";

/// Where a packaged engine in `dir` keeps its data: `dir` itself for a portable copy that already
/// has backups there, else the per-user data folder (falling back to `dir`).
fn packaged_base(dir: &Path, env: &dyn Fn(&str) -> Option<String>) -> PathBuf {
    if dir.join("backups").is_dir() {
        return dir.to_path_buf();
    }
    user_data_dir(env).unwrap_or_else(|| dir.to_path_buf())
}

/// Find the engine. `env` looks up environment variables (injected for tests).
pub fn locate_engine(
    exe_dir: Option<&Path>,
    cwd: Option<&Path>,
    env: &dyn Fn(&str) -> Option<String>,
) -> Result<EngineSpec, String> {
    if let Some(dir) = exe_dir {
        if let Some(exe) = engine_exe_names().iter().map(|n| dir.join(n)).find(|p| p.is_file()) {
            return Ok(EngineSpec { program: exe.into_os_string(), prefix: vec![], base: packaged_base(dir, env) });
        }
    }
    let root = match env("REVIVO_HOME").filter(|s| !s.trim().is_empty()) {
        Some(home) => {
            let home = PathBuf::from(home.trim());
            [home.clone(), home.join("engine")]
                .into_iter()
                .find(|c| is_source_root(c))
                .ok_or_else(|| format!("REVIVO_HOME={} has no run.py and revivo/ package.", home.display()))?
        }
        None => {
            let starts: Vec<&Path> = cwd.into_iter().chain(exe_dir).collect();
            find_source_root(&starts).ok_or_else(|| NOT_FOUND.to_string())?
        }
    };
    let python = env("REVIVO_PYTHON").filter(|s| !s.trim().is_empty()).unwrap_or_else(|| default_python().into());
    Ok(EngineSpec {
        program: python.trim().into(),
        prefix: vec![root.join("run.py").into_os_string()],
        base: root,
    })
}

/// `locate_engine` with the real executable folder, working directory and environment.
pub fn locate_engine_here() -> Result<EngineSpec, String> {
    let exe_dir = std::env::current_exe().ok().and_then(|p| p.parent().map(Path::to_path_buf));
    let cwd = std::env::current_dir().ok();
    locate_engine(exe_dir.as_deref(), cwd.as_deref(), &|k| std::env::var(k).ok())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashMap;
    use std::fs;

    fn source_tree(root: &Path) {
        fs::create_dir_all(root.join("revivo/api")).unwrap();
        fs::write(root.join("run.py"), "").unwrap();
        fs::write(root.join("revivo/api/server.py"), "").unwrap();
    }

    fn env_of(pairs: &[(&str, &str)]) -> impl Fn(&str) -> Option<String> {
        let m: HashMap<String, String> = pairs.iter().map(|(k, v)| (k.to_string(), v.to_string())).collect();
        move |k| m.get(k).cloned()
    }

    #[test]
    fn packaged_engine_next_to_app_wins() {
        let t = tempfile::tempdir().unwrap();
        fs::write(t.path().join(engine_exe_name()), "").unwrap();
        source_tree(&t.path().join("src")); // even with a checkout around
        let s = locate_engine(Some(t.path()), Some(&t.path().join("src")), &env_of(&[])).unwrap();
        assert_eq!(PathBuf::from(&s.program), t.path().join(engine_exe_name()));
        assert!(s.prefix.is_empty());
        assert_eq!(s.base, t.path()); // no home in the environment: falls back to the app folder
    }

    #[test]
    fn installed_engine_uses_the_user_data_folder() {
        let t = tempfile::tempdir().unwrap();
        let app = t.path().join("app");
        fs::create_dir_all(&app).unwrap();
        fs::write(app.join(engine_exe_names()[0]), "").unwrap();
        fs::write(app.join(engine_exe_names()[1]), "").unwrap();
        let home = t.path().join("home");
        let h = home.to_str().unwrap();
        let env = env_of(&[("HOME", h), ("LOCALAPPDATA", h), ("XDG_DATA_HOME", h)]);
        let s = locate_engine(Some(&app), None, &env).unwrap();
        assert_eq!(PathBuf::from(&s.program), app.join(engine_exe_names()[0])); // sidecar first
        assert_eq!(Some(s.base.clone()), user_data_dir(&env));
        assert!(s.base.starts_with(&home));
    }

    #[test]
    fn portable_copy_with_backups_keeps_its_folder() {
        let t = tempfile::tempdir().unwrap();
        fs::write(t.path().join(engine_exe_name()), "").unwrap();
        fs::create_dir_all(t.path().join("backups")).unwrap();
        let h = t.path().join("home");
        let env = env_of(&[("HOME", h.to_str().unwrap()), ("LOCALAPPDATA", h.to_str().unwrap())]);
        assert_eq!(locate_engine(Some(t.path()), None, &env).unwrap().base, t.path());
    }

    #[test]
    fn folder_opener_per_os() {
        let o = folder_opener();
        if cfg!(windows) {
            assert_eq!(o, "explorer");
        } else if cfg!(target_os = "macos") {
            assert_eq!(o, "open");
        } else {
            assert_eq!(o, "xdg-open");
        }
    }

    #[test]
    fn user_data_dir_per_os() {
        let d = user_data_dir(&env_of(&[("HOME", "/h"), ("LOCALAPPDATA", "C:/L"), ("XDG_DATA_HOME", "")])).unwrap();
        if cfg!(windows) {
            assert_eq!(d, PathBuf::from("C:/L").join("Revivo"));
        } else if cfg!(target_os = "macos") {
            assert_eq!(d, PathBuf::from("/h/Library/Application Support/Revivo"));
        } else {
            assert_eq!(d, PathBuf::from("/h/.local/share/revivo")); // empty XDG_DATA_HOME is ignored
        }
        assert!(user_data_dir(&env_of(&[])).is_none());
    }

    #[test]
    fn source_root_found_from_nested_cwd() {
        let t = tempfile::tempdir().unwrap();
        source_tree(t.path());
        let deep = t.path().join("tools/sub");
        fs::create_dir_all(&deep).unwrap();
        let s = locate_engine(None, Some(&deep), &env_of(&[])).unwrap();
        assert_eq!(s.base, t.path());
        assert_eq!(s.prefix, vec![t.path().join("run.py").into_os_string()]);
        assert_eq!(s.program, OsString::from(default_python()));
    }

    #[test]
    fn engine_folder_found_from_app_folder() {
        let t = tempfile::tempdir().unwrap();
        source_tree(&t.path().join("engine"));
        let deep = t.path().join("app/src-tauri");
        fs::create_dir_all(&deep).unwrap();
        let s = locate_engine(None, Some(&deep), &env_of(&[])).unwrap();
        assert_eq!(s.base, t.path().join("engine"));
    }

    #[test]
    fn revivo_home_and_python_override() {
        let t = tempfile::tempdir().unwrap();
        source_tree(t.path());
        let home = t.path().to_str().unwrap();
        let s = locate_engine(None, None, &env_of(&[("REVIVO_HOME", home), ("REVIVO_PYTHON", "/opt/py/bin/python")])).unwrap();
        assert_eq!(s.base, t.path());
        assert_eq!(s.program, OsString::from("/opt/py/bin/python"));
    }

    #[test]
    fn bad_revivo_home_is_a_clear_error() {
        let t = tempfile::tempdir().unwrap();
        let e = locate_engine(None, None, &env_of(&[("REVIVO_HOME", t.path().to_str().unwrap())])).unwrap_err();
        assert!(e.contains("REVIVO_HOME"), "{e}");
    }

    #[test]
    fn nothing_found() {
        let t = tempfile::tempdir().unwrap();
        let e = locate_engine(Some(t.path()), Some(t.path()), &env_of(&[])).unwrap_err();
        assert_eq!(e, NOT_FOUND);
    }

    #[test]
    fn args_and_token() {
        let t = tempfile::tempdir().unwrap();
        let s = EngineSpec { program: "py".into(), prefix: vec!["run.py".into()], base: t.path().into() };
        let a: Vec<String> = s.args(9000, 42).into_iter().map(|x| x.into_string().unwrap()).collect();
        let base = t.path().to_str().unwrap();
        assert_eq!(a, ["run.py", "--api", "--port", "9000", "--parent-pid", "42", "--data", base]);
        assert_eq!(read_token(t.path()), None);
        fs::create_dir_all(t.path().join(".revivo")).unwrap();
        fs::write(s.token_path(), "  \n").unwrap();
        assert_eq!(read_token(t.path()), None);
        fs::write(s.token_path(), "abc123\n").unwrap();
        assert_eq!(read_token(t.path()).as_deref(), Some("abc123"));
    }

    #[test]
    fn free_port_is_bindable() {
        let p = free_port().unwrap();
        assert!(p > 0);
        TcpListener::bind(("127.0.0.1", p)).unwrap();
    }
}
