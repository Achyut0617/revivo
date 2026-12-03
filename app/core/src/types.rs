//! Serde types for the engine's local API (`revivo/api/server.py`).
//!
//! The CHECK report is kept as raw JSON (`serde_json::Value`): the UI renders it, and new engine
//! fields must not break the desktop app. Everything the desktop app sends back (fix plans,
//! clean paths, feedback) is typed so a typo can't reach the engine.

use serde::{Deserialize, Serialize};
use serde_json::Value;

/// `GET /history`: the latest-checked phone's CHECKs over time (`phone` is None before any CHECK).
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct History {
    pub phone: Option<String>,
    pub points: Vec<HistoryPoint>,
}

/// One CHECK's numbers; any of them can be missing when the phone didn't report it.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct HistoryPoint {
    pub at: String,
    pub score: Option<i64>,
    pub storage_pct: Option<f64>,
    pub ram_free_pct: Option<f64>,
    pub battery_capacity_pct: Option<f64>,
    #[serde(default)]
    pub bloat: i64,
}

/// `GET /reports/{name}`
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ReportText {
    pub name: String,
    pub text: String,
}

/// `GET /version` (engines before 1.0.0 don't have it).
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Version {
    pub engine: String,
}

/// `GET /devices`. `adb` is false when ADB isn't installed yet (absent on older engines).
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Devices {
    pub serial: Option<String>,
    pub message: String,
    #[serde(default = "yes")]
    pub adb: bool,
    /// Every attached device and its state (`device`, `unauthorized`, ...); empty on older engines.
    #[serde(default)]
    pub devices: Vec<AttachedDevice>,
}

/// One row of `adb devices`.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct AttachedDevice {
    pub serial: String,
    pub state: String,
    /// Model name from `adb devices -l`, when adb reports it.
    #[serde(default)]
    pub model: Option<String>,
}

/// `POST /wireless/pair`
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Paired {
    pub ok: bool,
    pub message: String,
}

/// One app FIX can remove or restrict (`selection.Candidate`).
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Candidate {
    pub package: String,
    /// `remove` or `restrict`
    pub action: String,
    /// `tested` or `uad`
    pub source: String,
    pub removal: String,
    pub description: String,
    #[serde(default)]
    pub warning: Option<String>,
}

/// A default FIX action from the catalog (`GET /plan` → `actions`).
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CatalogAction {
    pub id: String,
    pub title: String,
    pub risk: String,
}

/// `GET /plan`. `actions` is absent on engines older than the desktop app.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Plan {
    pub ticked: Vec<Candidate>,
    pub unticked: Vec<Candidate>,
    #[serde(default)]
    pub actions: Vec<CatalogAction>,
}

/// Body of `POST /fix`; also the shape of `Advice::plan`.
#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
pub struct FixBody {
    #[serde(default)]
    pub remove: Vec<String>,
    #[serde(default)]
    pub restrict: Vec<String>,
    #[serde(default)]
    pub actions: Vec<String>,
}

impl FixBody {
    pub fn is_empty(&self) -> bool {
        self.remove.is_empty() && self.restrict.is_empty() && self.actions.is_empty()
    }
}

fn yes() -> bool {
    true
}

/// A problem the advisor found in a CHECK report.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Finding {
    pub id: String,
    /// `high`, `medium` or `low`
    pub severity: String,
    pub title: String,
    pub evidence: String,
    #[serde(default = "yes")]
    pub fixable: bool,
}

/// A ranked, catalog-only fix suggestion.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Suggestion {
    pub action: String,
    pub title: String,
    #[serde(default)]
    pub packages: Vec<String>,
    #[serde(default)]
    pub findings: Vec<String>,
    pub prior: f64,
    pub risk: String,
    pub reversible: bool,
    pub timeout: u64,
    pub severity: String,
    pub score: f64,
    pub why: String,
    #[serde(default)]
    pub hints: Vec<String>,
}

/// `GET /advice`
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Advice {
    pub findings: Vec<Finding>,
    pub suggestions: Vec<Suggestion>,
    #[serde(default)]
    pub hints: Vec<String>,
    pub plan: FixBody,
}

/// `POST /checkup`: CHECK and Advice from one read of the phone; `saved` is the report file name.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Checkup {
    pub report: Value,
    /// `None` if the advisor failed; the CHECK itself still worked.
    #[serde(default)]
    pub advice: Option<Advice>,
    pub saved: String,
    /// The saved report's text (for copying).
    #[serde(default)]
    pub text: String,
    /// This phone's previous CHECK, if any (engines before 1.0.0 don't send it).
    #[serde(default)]
    pub previous: Option<PreviousCheck>,
}

/// Score and time of a phone's previous CHECK.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct PreviousCheck {
    pub score: i64,
    /// ISO date and time, e.g. `2026-11-29T18:02:11`
    pub at: String,
}

/// Body of `POST /advice/feedback`.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Feedback {
    pub action: String,
    pub accepted: bool,
}

/// `{"job": "<id>"}` returned by `/fix`, `/undo`, `/deepclean/clean`.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct JobRef {
    pub job: String,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum JobStatus {
    Running,
    Done,
    Error,
}

/// One step of a FIX / UNDO / clean job (`fixes.StepResult`).
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct StepResult {
    pub name: String,
    /// `ok`, `failed`, `blocked` or `skipped`
    pub status: String,
    pub detail: String,
}

/// `GET /jobs/{id}`
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Job {
    pub status: JobStatus,
    #[serde(default)]
    pub log: Vec<String>,
    #[serde(default)]
    pub results: Option<Vec<StepResult>>,
    /// Step N of M, when the engine knows how many steps the job has.
    #[serde(default)]
    pub progress: Option<Progress>,
}

/// `done` of `total` steps finished.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct Progress {
    pub done: u32,
    pub total: u32,
}

/// One deletable item from `POST /deepclean/scan`.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CleanItem {
    pub path: String,
    pub kb: u64,
    /// `cache`, `thumbnails`, `leftover` or `brand`
    pub kind: String,
}

/// Body of `POST /deepclean/clean`.
#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
pub struct CleanBody {
    pub paths: Vec<String>,
}

/// `{"error": "..."}` on any non-2xx answer.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ApiError {
    pub error: String,
}

/// The CHECK report, passed through to the UI unchanged.
pub type Report = Value;

#[cfg(test)]
mod tests {
    use super::*;

    fn fixture(name: &str) -> String {
        let p = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/fixtures").join(name);
        std::fs::read_to_string(&p).unwrap_or_else(|e| panic!("{}: {e}", p.display()))
    }

    #[test]
    fn devices_connected_and_not() {
        let d: Devices = serde_json::from_str(&fixture("devices.json")).unwrap();
        assert_eq!(d.serial.as_deref(), Some("abc"));
        let none: Devices = serde_json::from_str(r#"{"serial": null, "message": "No phone found."}"#).unwrap();
        assert!(none.serial.is_none());
        assert!(none.adb, "older engines don't send adb; assume it is there");
        let no_adb: Devices = serde_json::from_str(r#"{"serial": null, "message": "ADB is not installed", "adb": false}"#).unwrap();
        assert!(!no_adb.adb);
        assert!(no_adb.devices.is_empty());
        let two: Devices = serde_json::from_str(
            r#"{"serial": null, "message": "2 phones connected.", "adb": true,
                "devices": [{"serial": "A", "state": "device"}, {"serial": "B", "state": "unauthorized"}]}"#,
        )
        .unwrap();
        assert_eq!(two.devices[1], AttachedDevice { serial: "B".into(), state: "unauthorized".into(), model: None });
    }

    #[test]
    fn history_points_allow_gaps() {
        let h: History = serde_json::from_str(
            r#"{"phone": "xiaomi-21091116AI", "points": [
                {"at": "2026-12-01T10:00:00", "score": 21, "storage_pct": 91, "ram_free_pct": 13,
                 "battery_capacity_pct": 46, "bloat": 14},
                {"at": "2026-12-02T10:00:00", "score": 49, "storage_pct": null, "ram_free_pct": null,
                 "battery_capacity_pct": null}]}"#,
        )
        .unwrap();
        assert_eq!(h.points[0].storage_pct, Some(91.0));
        assert_eq!(h.points[1].storage_pct, None);
        assert_eq!(h.points[1].bloat, 0);
        let none: History = serde_json::from_str(r#"{"phone": null, "points": []}"#).unwrap();
        assert!(none.phone.is_none() && none.points.is_empty());
    }

    #[test]
    fn checkup_with_and_without_advice() {
        let c: Checkup = serde_json::from_value(serde_json::json!({
            "report": serde_json::from_str::<Value>(&fixture("check.json")).unwrap(),
            "advice": serde_json::from_str::<Value>(&fixture("advice.json")).unwrap(),
            "saved": "20261202-101500-check.txt",
            "text": "Score: 99/100"
        }))
        .unwrap();
        assert_eq!(c.report["score"], 99);
        assert_eq!(c.advice.unwrap().suggestions[0].action, "anim_half");
        assert!(c.saved.ends_with("-check.txt"));
        assert_eq!(c.text, "Score: 99/100");
        let bare: Checkup = serde_json::from_str(r#"{"report": {}, "advice": null, "saved": "x.txt"}"#).unwrap();
        assert!(bare.advice.is_none());
        assert!(bare.previous.is_none());
        let again: Checkup = serde_json::from_str(
            r#"{"report": {}, "saved": "x.txt", "previous": {"score": 71, "at": "2026-11-29T18:02:11"}}"#,
        )
        .unwrap();
        assert_eq!(again.previous.unwrap().score, 71);
    }

    #[test]
    fn plan_from_engine_and_without_actions() {
        let p: Plan = serde_json::from_str(&fixture("plan.json")).unwrap();
        assert_eq!(p.ticked[0].package, "com.miui.msa.global");
        assert_eq!(p.ticked[0].action, "remove");
        assert!(p.ticked[0].warning.is_none());
        let ids: Vec<&str> = p.actions.iter().map(|a| a.id.as_str()).collect();
        assert_eq!(ids, ["anim_half", "trim_caches", "fstrim", "recompile"]);
        // engines from before the desktop app have no "actions" key
        let old: Plan = serde_json::from_str(r#"{"ticked": [], "unticked": []}"#).unwrap();
        assert!(old.actions.is_empty());
    }

    #[test]
    fn advice_round_trip_keeps_plan() {
        let a: Advice = serde_json::from_str(&fixture("advice.json")).unwrap();
        assert_eq!(a.findings.len(), 2);
        assert_eq!(a.suggestions[0].action, "anim_half");
        assert!(a.suggestions[0].score >= a.suggestions[1].score);
        assert_eq!(a.plan.remove, vec!["com.miui.msa.global"]);
        let back: Advice = serde_json::from_value(serde_json::to_value(&a).unwrap()).unwrap();
        assert_eq!(a, back);
    }

    #[test]
    fn job_done_with_results() {
        let j: Job = serde_json::from_str(&fixture("job_done.json")).unwrap();
        assert_eq!(j.status, JobStatus::Done);
        let res = j.results.unwrap();
        assert!(res.iter().all(|r| r.status == "ok"));
        assert_eq!(res.last().unwrap().name, "Remove com.miui.msa.global");
    }

    #[test]
    fn job_running_has_no_results() {
        let j: Job = serde_json::from_str(r#"{"status":"running","log":["a"],"results":null}"#).unwrap();
        assert_eq!(j.status, JobStatus::Running);
        assert!(j.results.is_none());
        assert!(serde_json::from_str::<Job>(r#"{"status":"weird"}"#).is_err());
    }

    #[test]
    fn scan_items_and_error() {
        let s: Vec<CleanItem> = serde_json::from_str(&fixture("scan.json")).unwrap();
        assert_eq!(s[0].kind, "cache");
        assert_eq!(s[0].kb, 100);
        let e: ApiError = serde_json::from_str(&fixture("error_no_phone.json")).unwrap();
        assert!(e.error.starts_with("No phone found"));
    }

    #[test]
    fn report_stays_raw_json() {
        let r: Report = serde_json::from_str(&fixture("check.json")).unwrap();
        assert_eq!(r["device"]["brand_id"], "xiaomi");
        assert_eq!(r["score"], 99);
    }

    #[test]
    fn fix_body_serializes_all_keys() {
        let f = FixBody { remove: vec!["a.b".into()], ..Default::default() };
        assert!(!f.is_empty());
        assert!(FixBody::default().is_empty());
        let v = serde_json::to_value(&f).unwrap();
        assert_eq!(v, serde_json::json!({"remove": ["a.b"], "restrict": [], "actions": []}));
    }
}
