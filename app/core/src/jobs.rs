//! Follow a background job (`/fix`, `/undo`, `/deepclean/clean`) until it ends, reporting each
//! new log line exactly once so the UI can show live progress.

use std::fmt;
use std::thread::sleep;
use std::time::{Duration, Instant};

use crate::client::{Client, ClientError};
use crate::types::{Job, JobStatus, Progress};

/// Anything that can fetch a job by id (the real client, or a script in tests).
pub trait JobSource {
    fn job(&self, id: &str) -> Result<Job, ClientError>;
}

impl JobSource for Client {
    fn job(&self, id: &str) -> Result<Job, ClientError> {
        Client::job(self, id)
    }
}

#[derive(Debug, Clone, PartialEq)]
pub enum JobError {
    /// Still running after the time limit; carries the last state seen.
    Timeout(Job),
    Client(ClientError),
}

impl fmt::Display for JobError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            JobError::Timeout(_) => write!(f, "The phone is taking too long. Check the cable and try again."),
            JobError::Client(e) => write!(f, "{e}"),
        }
    }
}

impl std::error::Error for JobError {}

/// How long to wait between polls and in total. FIX with app recompile can take many minutes.
#[derive(Debug, Clone, Copy)]
pub struct Poll {
    pub every: Duration,
    pub limit: Duration,
    /// Consecutive "engine unreachable" answers tolerated before giving up.
    pub retries: u32,
}

impl Default for Poll {
    fn default() -> Self {
        Poll { every: Duration::from_millis(400), limit: Duration::from_secs(30 * 60), retries: 5 }
    }
}

/// Poll until the job is `done` or `error`. `on_line` gets every new log line once, in order.
/// A finished job with status `error` is returned as `Ok` — the UI shows its log and results.
pub fn wait_job(src: &dyn JobSource, id: &str, poll: Poll, on_line: &mut dyn FnMut(&str)) -> Result<Job, JobError> {
    wait_job_with_progress(src, id, poll, on_line, &mut |_| {})
}

/// Like [`wait_job`], and also calls `on_progress` whenever the step count changes.
pub fn wait_job_with_progress(
    src: &dyn JobSource,
    id: &str,
    poll: Poll,
    on_line: &mut dyn FnMut(&str),
    on_progress: &mut dyn FnMut(Progress),
) -> Result<Job, JobError> {
    let start = Instant::now();
    let mut last: Option<Progress> = None;
    let mut seen = 0usize;
    let mut misses = 0u32;
    loop {
        match src.job(id) {
            Ok(job) => {
                misses = 0;
                if job.log.len() < seen {
                    seen = 0; // never expected; replay rather than drop lines
                }
                for line in &job.log[seen..] {
                    on_line(line);
                }
                seen = job.log.len();
                if job.progress.is_some() && job.progress != last {
                    last = job.progress;
                    on_progress(job.progress.unwrap());
                }
                if job.status != JobStatus::Running {
                    return Ok(job);
                }
                if start.elapsed() >= poll.limit {
                    return Err(JobError::Timeout(job));
                }
            }
            Err(ClientError::Unreachable(_)) if misses < poll.retries => misses += 1,
            Err(e) => return Err(JobError::Client(e)),
        }
        sleep(poll.every);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::cell::RefCell;

    struct Script(RefCell<Vec<Result<Job, ClientError>>>);

    impl JobSource for Script {
        fn job(&self, _id: &str) -> Result<Job, ClientError> {
            let mut v = self.0.borrow_mut();
            if v.len() > 1 {
                v.remove(0)
            } else {
                v[0].clone()
            }
        }
    }

    fn job(status: JobStatus, log: &[&str]) -> Result<Job, ClientError> {
        Ok(Job { status, log: log.iter().map(|s| s.to_string()).collect(), results: Some(vec![]), progress: None })
    }

    fn at(status: JobStatus, done: u32, total: u32) -> Result<Job, ClientError> {
        let mut j = job(status, &[]).unwrap();
        j.progress = Some(Progress { done, total });
        Ok(j)
    }

    #[test]
    fn progress_is_reported_once_per_change() {
        use JobStatus::*;
        let s = Script(RefCell::new(vec![job(Running, &[]), at(Running, 0, 3), at(Running, 0, 3), at(Running, 2, 3), at(Done, 3, 3)]));
        let mut seen = vec![];
        wait_job_with_progress(&s, "x", fast(), &mut |_| {}, &mut |p| seen.push((p.done, p.total))).unwrap();
        assert_eq!(seen, [(0, 3), (2, 3), (3, 3)]);
    }

    fn fast() -> Poll {
        Poll { every: Duration::from_millis(1), limit: Duration::from_secs(5), retries: 2 }
    }

    #[test]
    fn each_line_once_in_order() {
        use JobStatus::*;
        let s = Script(RefCell::new(vec![
            job(Running, &[]),
            job(Running, &["a"]),
            job(Running, &["a", "b"]),
            job(Running, &["a", "b"]),
            job(Done, &["a", "b", "c"]),
        ]));
        let mut lines = vec![];
        let j = wait_job(&s, "x", fast(), &mut |l| lines.push(l.to_string())).unwrap();
        assert_eq!(j.status, Done);
        assert_eq!(lines, ["a", "b", "c"]);
    }

    #[test]
    fn error_job_is_returned_not_raised() {
        let s = Script(RefCell::new(vec![job(JobStatus::Error, &["error: USB gone"])]));
        let mut lines = vec![];
        let j = wait_job(&s, "x", fast(), &mut |l| lines.push(l.to_string())).unwrap();
        assert_eq!(j.status, JobStatus::Error);
        assert_eq!(lines, ["error: USB gone"]);
    }

    #[test]
    fn times_out_with_last_state() {
        let s = Script(RefCell::new(vec![job(JobStatus::Running, &["still"])]));
        let p = Poll { limit: Duration::from_millis(20), ..fast() };
        match wait_job(&s, "x", p, &mut |_| {}) {
            Err(JobError::Timeout(j)) => assert_eq!(j.log, ["still"]),
            other => panic!("{other:?}"),
        }
    }

    #[test]
    fn short_engine_hiccup_is_tolerated() {
        let down = || Err(ClientError::Unreachable("reset".into()));
        let s = Script(RefCell::new(vec![down(), down(), job(JobStatus::Done, &["ok"])]));
        assert!(wait_job(&s, "x", fast(), &mut |_| {}).is_ok());
    }

    #[test]
    fn engine_gone_for_good_fails() {
        let s = Script(RefCell::new(vec![Err(ClientError::Unreachable("refused".into()))]));
        assert!(matches!(wait_job(&s, "x", fast(), &mut |_| {}), Err(JobError::Client(ClientError::Unreachable(_)))));
    }

    #[test]
    fn unknown_job_fails_at_once() {
        let s = Script(RefCell::new(vec![Err(ClientError::Api { status: 404, message: "No such job".into() })]));
        let e = wait_job(&s, "x", fast(), &mut |_| {}).unwrap_err();
        assert_eq!(e.to_string(), "No such job");
    }

    #[test]
    fn works_against_http() {
        use crate::client::testserver::serve;
        let (port, _rx) = serve(vec![
            (200, r#"{"status":"running","log":["Remove a ..."],"results":null}"#.into()),
            (200, r#"{"status":"done","log":["Remove a ...","  ok"],"results":[{"name":"Remove a","status":"ok","detail":"Success"}]}"#.into()),
        ]);
        let c = Client::new(port, "t");
        let mut lines = vec![];
        let j = wait_job(&c, "abc123", fast(), &mut |l| lines.push(l.to_string())).unwrap();
        assert_eq!(lines, ["Remove a ...", "  ok"]);
        assert_eq!(j.results.unwrap()[0].detail, "Success");
    }
}
