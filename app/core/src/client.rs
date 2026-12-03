//! Blocking HTTP client for the engine. Only ever talks to `127.0.0.1`, always sends the token,
//! ignores proxy settings, and turns engine errors (`{"error": "..."}`) into plain text.
//!
//! The token lives only in this struct; it is never returned to the UI or printed (`Debug` hides it).

use std::fmt;
use std::time::Duration;

use serde::de::DeserializeOwned;
use serde::Serialize;
use serde_json::Value;

use crate::types::*;

/// Why an engine call failed.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ClientError {
    /// Nothing answers on the port (engine not started yet, or gone).
    Unreachable(String),
    /// 401: wrong or stale token.
    Unauthorized,
    /// Any other non-2xx answer, with the engine's own message.
    Api { status: u16, message: String },
    /// The answer was not the JSON we expected.
    BadResponse(String),
}

impl fmt::Display for ClientError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            ClientError::Unreachable(e) => write!(f, "Revivo engine is not answering ({e})."),
            ClientError::Unauthorized => write!(f, "Revivo engine refused the token. Restart the app."),
            ClientError::Api { message, .. } => write!(f, "{message}"),
            ClientError::BadResponse(e) => write!(f, "Unexpected answer from the engine: {e}"),
        }
    }
}

impl std::error::Error for ClientError {}

pub type Result<T> = std::result::Result<T, ClientError>;

#[derive(Clone)]
pub struct Client {
    base: String,
    port: u16,
    token: String,
    agent: ureq::Agent,
}

impl fmt::Debug for Client {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("Client").field("port", &self.port).field("token", &"<hidden>").finish()
    }
}

/// CHECK and advice run a dozen adb commands; slow phones need a long read timeout.
const READ_TIMEOUT: Duration = Duration::from_secs(180);
const CONNECT_TIMEOUT: Duration = Duration::from_secs(2);

impl Client {
    pub fn new(port: u16, token: impl Into<String>) -> Self {
        Self::with_timeout(port, token, READ_TIMEOUT)
    }

    pub fn with_timeout(port: u16, token: impl Into<String>, read: Duration) -> Self {
        let agent = ureq::AgentBuilder::new()
            .timeout_connect(CONNECT_TIMEOUT)
            .timeout_read(read)
            .try_proxy_from_env(false) // localhost must never go through a proxy
            .redirects(0)
            .build();
        Client { base: format!("http://127.0.0.1:{port}"), port, token: token.into(), agent }
    }

    pub fn port(&self) -> u16 {
        self.port
    }

    fn call<T: DeserializeOwned>(&self, method: &str, path: &str, body: Option<Value>) -> Result<T> {
        let req = self
            .agent
            .request(method, &format!("{}{}", self.base, path))
            .set("X-Revivo-Token", &self.token)
            .set("Accept", "application/json");
        let res = match body {
            Some(b) => req.send_json(b),
            None => req.call(),
        };
        match res {
            Ok(r) => r.into_json::<T>().map_err(|e| ClientError::BadResponse(e.to_string())),
            Err(ureq::Error::Status(401, _)) => Err(ClientError::Unauthorized),
            Err(ureq::Error::Status(status, r)) => {
                let text = r.into_string().unwrap_or_default();
                let message = serde_json::from_str::<ApiError>(&text)
                    .map(|e| e.error)
                    .unwrap_or_else(|_| format!("Engine error {status}"));
                Err(ClientError::Api { status, message })
            }
            Err(ureq::Error::Transport(t)) => Err(ClientError::Unreachable(t.kind().to_string())),
        }
    }

    fn get<T: DeserializeOwned>(&self, path: &str) -> Result<T> {
        self.call("GET", path, None)
    }

    fn post<T: DeserializeOwned, B: Serialize>(&self, path: &str, body: Option<&B>) -> Result<T> {
        let v = match body {
            Some(b) => Some(serde_json::to_value(b).map_err(|e| ClientError::BadResponse(e.to_string()))?),
            None => None,
        };
        self.call("POST", path, v)
    }

    /// Work on this phone when several are connected.
    pub fn select(&self, serial: &str) -> Result<Devices> {
        self.post("/select", Some(&serde_json::json!({ "serial": serial })))
    }

    /// Wi-Fi debugging step 1: the address and 6-digit code from "Pair with pairing code".
    pub fn wireless_pair(&self, address: &str, code: &str) -> Result<Paired> {
        self.post("/wireless/pair", Some(&serde_json::json!({ "address": address, "code": code })))
    }

    /// Wi-Fi debugging step 2: the address on the Wireless debugging screen.
    pub fn wireless_connect(&self, address: &str) -> Result<Devices> {
        self.post("/wireless/connect", Some(&serde_json::json!({ "address": address })))
    }

    pub fn history(&self) -> Result<History> {
        self.get("/history")
    }

    pub fn version(&self) -> Result<Version> {
        self.get("/version")
    }

    pub fn devices(&self) -> Result<Devices> {
        self.get("/devices")
    }

    pub fn check(&self) -> Result<Report> {
        self.post::<_, ()>("/check", None)
    }

    /// CHECK + Advice from one read of the phone; the engine saves the text report.
    pub fn checkup(&self) -> Result<Checkup> {
        self.post::<_, ()>("/checkup", None)
    }

    /// Start downloading Google's platform-tools (ADB) into the data folder.
    pub fn setup_adb(&self) -> Result<JobRef> {
        self.post::<_, ()>("/setup/adb", None)
    }

    pub fn advice(&self) -> Result<Advice> {
        self.get("/advice")
    }

    pub fn feedback(&self, fb: &Feedback) -> Result<Value> {
        self.post("/advice/feedback", Some(fb))
    }

    pub fn plan(&self) -> Result<Plan> {
        self.get("/plan")
    }

    pub fn fix(&self, body: &FixBody) -> Result<JobRef> {
        self.post("/fix", Some(body))
    }

    pub fn undo(&self) -> Result<JobRef> {
        self.post::<_, ()>("/undo", None)
    }

    pub fn deepclean_scan(&self) -> Result<Vec<CleanItem>> {
        self.post::<_, ()>("/deepclean/scan", None)
    }

    pub fn deepclean_clean(&self, body: &CleanBody) -> Result<JobRef> {
        self.post("/deepclean/clean", Some(body))
    }

    pub fn job(&self, id: &str) -> Result<Job> {
        if id.is_empty() || !id.chars().all(|c| c.is_ascii_alphanumeric()) {
            return Err(ClientError::BadResponse(format!("bad job id {id:?}")));
        }
        self.get(&format!("/jobs/{id}"))
    }

    /// One saved report's text. The name must look like `20261202-101500-check.txt`.
    pub fn report(&self, name: &str) -> Result<ReportText> {
        let stem = name.strip_suffix(".txt").unwrap_or("");
        if stem.is_empty() || !stem.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_') {
            return Err(ClientError::BadResponse(format!("bad report name {name:?}")));
        }
        self.get(&format!("/reports/{name}"))
    }

    pub fn reports(&self) -> Result<Vec<String>> {
        self.get("/reports")
    }
}

#[cfg(test)]
pub(crate) mod testserver {
    //! A one-thread HTTP server for tests: answers each request with the next canned reply and
    //! hands the raw request (head + body) back to the test.
    use std::io::{BufRead, BufReader, Read, Write};
    use std::net::TcpListener;
    use std::sync::mpsc::{channel, Receiver};
    use std::thread;

    pub fn serve(replies: Vec<(u16, String)>) -> (u16, Receiver<String>) {
        let l = TcpListener::bind("127.0.0.1:0").unwrap();
        let port = l.local_addr().unwrap().port();
        let (tx, rx) = channel();
        thread::spawn(move || {
            for (status, body) in replies {
                let (mut s, _) = match l.accept() {
                    Ok(x) => x,
                    Err(_) => return,
                };
                let mut r = BufReader::new(s.try_clone().unwrap());
                let mut head = String::new();
                let mut len = 0usize;
                loop {
                    let mut line = String::new();
                    if r.read_line(&mut line).unwrap_or(0) == 0 || line == "\r\n" {
                        break;
                    }
                    if let Some(v) = line.to_ascii_lowercase().strip_prefix("content-length:") {
                        len = v.trim().parse().unwrap_or(0);
                    }
                    head.push_str(&line);
                }
                let mut b = vec![0; len];
                r.read_exact(&mut b).unwrap();
                let _ = tx.send(format!("{head}\r\n{}", String::from_utf8_lossy(&b)));
                let msg = format!(
                    "HTTP/1.1 {status} X\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
                    body.len()
                );
                let _ = s.write_all(msg.as_bytes());
            }
        });
        (port, rx)
    }
}

#[cfg(test)]
mod tests {
    use super::testserver::serve;
    use super::*;

    fn one(status: u16, body: &str) -> (Client, std::sync::mpsc::Receiver<String>) {
        let (port, rx) = serve(vec![(status, body.to_string())]);
        (Client::new(port, "s3cret"), rx)
    }

    #[test]
    fn sends_token_and_loopback_host() {
        let (c, rx) = one(200, r#"{"serial":"abc","message":"Connected (abc)"}"#);
        assert_eq!(c.devices().unwrap().serial.as_deref(), Some("abc"));
        let req = rx.recv().unwrap().to_ascii_lowercase();
        assert!(req.starts_with("get /devices http/1.1"), "{req}");
        assert!(req.contains("x-revivo-token: s3cret"));
        assert!(req.contains(&format!("host: 127.0.0.1:{}", c.port())));
    }

    #[test]
    fn fix_posts_the_plan_as_json() {
        let (c, rx) = one(200, r#"{"job":"abc123"}"#);
        let body = FixBody { remove: vec!["com.x.y".into()], restrict: vec![], actions: vec!["anim_half".into()] };
        assert_eq!(c.fix(&body).unwrap().job, "abc123");
        let req = rx.recv().unwrap();
        let json: Value = serde_json::from_str(req.split("\r\n\r\n").nth(1).unwrap()).unwrap();
        assert_eq!(json["remove"][0], "com.x.y");
        assert_eq!(json["actions"][0], "anim_half");
    }

    #[test]
    fn checkup_and_setup_adb_hit_their_endpoints() {
        let (c, rx) = one(200, r#"{"report":{"score":80},"advice":null,"saved":"a-check.txt","text":"t"}"#);
        let r = c.checkup().unwrap();
        assert_eq!(r.report["score"], 80);
        assert!(r.advice.is_none());
        assert!(rx.recv().unwrap().to_ascii_lowercase().starts_with("post /checkup http/1.1"));
        let (c, rx) = one(200, r#"{"job":"dl1"}"#);
        assert_eq!(c.setup_adb().unwrap().job, "dl1");
        assert!(rx.recv().unwrap().to_ascii_lowercase().starts_with("post /setup/adb http/1.1"));
    }

    #[test]
    fn report_name_is_checked_before_sending() {
        let (c, rx) = one(200, r#"{"name":"20261202-101500-check.txt","text":"Score: 90/100"}"#);
        assert_eq!(c.report("20261202-101500-check.txt").unwrap().text, "Score: 90/100");
        assert!(rx.recv().unwrap().starts_with("GET /reports/20261202-101500-check.txt "));
        let c = Client::new(1, "t"); // nothing listens on port 1: a bad name must fail before connecting
        for bad in ["", ".txt", "../token", "a/b.txt", "a.json", "a b.txt"] {
            assert!(matches!(c.report(bad), Err(ClientError::BadResponse(_))), "{bad}");
        }
    }

    #[test]
    fn select_and_wireless_send_json() {
        let (c, rx) = one(200, r#"{"serial":"B","message":"Connected (B)","devices":[]}"#);
        assert_eq!(c.select("B").unwrap().serial.as_deref(), Some("B"));
        let req = rx.recv().unwrap();
        assert!(req.starts_with("POST /select "));
        assert!(req.ends_with(r#"{"serial":"B"}"#));
        let (c, rx) = one(200, r#"{"ok":true,"message":"Successfully paired"}"#);
        assert!(c.wireless_pair("192.168.1.5:37011", "123456").unwrap().ok);
        assert!(rx.recv().unwrap().contains(r#""code":"123456""#));
        let (c, rx) = one(400, r#"{"error":"failed to connect to 1.2.3.4:5"}"#);
        let e = c.wireless_connect("1.2.3.4:5").unwrap_err().to_string();
        assert!(e.contains("failed to connect"), "{e}");
        assert!(rx.recv().unwrap().starts_with("POST /wireless/connect "));
    }

    #[test]
    fn version_call() {
        let (c, rx) = one(200, r#"{"engine":"1.0.0"}"#);
        assert_eq!(c.version().unwrap().engine, "1.0.0");
        assert!(rx.recv().unwrap().to_ascii_lowercase().starts_with("get /version http/1.1"));
    }

    #[test]
    fn engine_error_text_comes_through() {
        let (c, _rx) = one(409, r#"{"error":"No phone found. Connect USB and turn on USB debugging."}"#);
        let e = c.check().unwrap_err();
        assert_eq!(e, ClientError::Api { status: 409, message: "No phone found. Connect USB and turn on USB debugging.".into() });
        assert!(e.to_string().starts_with("No phone found"));
    }

    #[test]
    fn non_json_error_and_401() {
        let (c, _rx) = one(500, "boom");
        assert_eq!(c.plan().unwrap_err(), ClientError::Api { status: 500, message: "Engine error 500".into() });
        let (c, _rx) = one(401, r#"{"error":"Missing or wrong X-Revivo-Token"}"#);
        assert_eq!(c.devices().unwrap_err(), ClientError::Unauthorized);
    }

    #[test]
    fn wrong_shape_is_bad_response() {
        let (c, _rx) = one(200, r#"{"nope":1}"#);
        assert!(matches!(c.advice().unwrap_err(), ClientError::BadResponse(_)));
    }

    #[test]
    fn nobody_listening_is_unreachable() {
        let port = crate::config::free_port().unwrap();
        let e = Client::new(port, "t").devices().unwrap_err();
        assert!(matches!(e, ClientError::Unreachable(_)), "{e:?}");
    }

    #[test]
    fn job_id_is_checked_before_sending() {
        let c = Client::new(1, "t");
        assert!(matches!(c.job("../reports").unwrap_err(), ClientError::BadResponse(_)));
        assert!(matches!(c.job("").unwrap_err(), ClientError::BadResponse(_)));
    }

    #[test]
    fn debug_hides_token() {
        let c = Client::new(1, "very-secret");
        assert!(!format!("{c:?}").contains("very-secret"));
    }
}
