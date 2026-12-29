//! Output, errors, JSON text, time and child processes.
use serde_json::Value;
use std::cell::RefCell;
use std::io::{Read, Write};
use std::path::Path;
use std::process::{Command, Stdio};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

pub const OK: i32 = 0;
pub const FINDINGS: i32 = 1;
pub const USAGE: i32 = 2;

/// A refused call: the text for stderr; the exit code is always USAGE.
#[derive(Debug)]
pub struct Fail(pub String);
pub type Res<T> = Result<T, Fail>;

impl Fail {
    pub fn new(msg: impl AsRef<str>) -> Fail {
        Fail(format!("roadmap: {}", msg.as_ref()))
    }
    pub fn raw(msg: String) -> Fail {
        Fail(msg)
    }
}

impl From<rusqlite::Error> for Fail {
    fn from(e: rusqlite::Error) -> Fail {
        let text = match &e {
            rusqlite::Error::SqliteFailure(_, Some(msg)) => msg.clone(),
            _ => e.to_string(),
        };
        if e.sqlite_error_code() == Some(rusqlite::ErrorCode::ConstraintViolation) {
            return Fail::new(format!("refusing an inconsistent master: {text}"));
        }
        Fail::new(format!("{}: not a readable roadmap database ({text})", crate::model::MASTER_REL))
    }
}

/// `return die!("...")`: a usage error.
#[macro_export]
macro_rules! die {
    ($($t:tt)*) => { Err($crate::util::Fail::new(format!($($t)*))) };
}
/// A line on stdout, whatever the output mode.
#[macro_export]
macro_rules! out {
    ($($t:tt)*) => { $crate::util::write_out(&format!($($t)*), true) };
}
/// A line for the reader: stdout, or stderr when stdout carries JSON.
#[macro_export]
macro_rules! say {
    ($cx:expr, $($t:tt)*) => { if $cx.json { eprintln!($($t)*) } else { $crate::out!($($t)*) } };
}

thread_local!(static OUT: RefCell<Vec<u8>> = const { RefCell::new(Vec::new()) });

pub fn write_out(text: &str, newline: bool) {
    OUT.with_borrow_mut(|b| {
        b.extend_from_slice(text.as_bytes());
        if newline {
            b.push(b'\n');
        }
    });
}

pub fn flush() {
    OUT.with_borrow_mut(|b| {
        let mut so = std::io::stdout();
        let _ = so.write_all(b).and_then(|_| so.flush());
        b.clear();
    });
}

// ---------------------------------------------------------------- JSON text

/// Python's `repr(float)`, which the dump format uses.
pub fn float_text(f: f64) -> String {
    if f == 0.0 || (1e-4..1e16).contains(&f.abs()) {
        return format!("{f:?}");
    }
    let s = format!("{f:e}");
    let (m, e) = s.split_once('e').unwrap_or((&s, "0"));
    let (sign, digits) = if let Some(d) = e.strip_prefix('-') { ('-', d) } else { ('+', e) };
    format!("{m}e{sign}{digits:0>2}")
}

pub fn json_str(out: &mut String, s: &str, ascii: bool) {
    out.push('"');
    if s.bytes().all(|b| b >= 0x20 && b != b'"' && b != b'\\' && !(ascii && b > 0x7e)) {
        out.push_str(s);
        out.push('"');
        return;
    }
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            '\u{8}' => out.push_str("\\b"),
            '\u{c}' => out.push_str("\\f"),
            c if (c as u32) < 0x20 || (ascii && (c as u32) > 0x7e) => {
                let mut buf = [0u16; 2];
                for u in c.encode_utf16(&mut buf) {
                    out.push_str(&format!("\\u{u:04x}"));
                }
            }
            c => out.push(c),
        }
    }
    out.push('"');
}

fn json_into(out: &mut String, v: &Value, indent: Option<usize>, ascii: bool) {
    let (open, close, items): (char, char, Vec<(Option<&String>, &Value)>) = match v {
        Value::Null => return out.push_str("null"),
        Value::Bool(b) => return out.push_str(if *b { "true" } else { "false" }),
        Value::Number(n) if n.is_f64() => return out.push_str(&float_text(n.as_f64().unwrap_or(0.0))),
        Value::Number(n) => return out.push_str(&n.to_string()),
        Value::String(s) => return json_str(out, s, ascii),
        Value::Array(a) => ('[', ']', a.iter().map(|v| (None, v)).collect()),
        Value::Object(m) => ('{', '}', m.iter().map(|(k, v)| (Some(k), v)).collect()),
    };
    out.push(open);
    let inner = indent.map(|d| d + 2);
    for (i, (k, v)) in items.iter().enumerate() {
        if i > 0 {
            out.push_str(if indent.is_some() { "," } else { ", " });
        }
        if let Some(d) = inner {
            out.push('\n');
            out.extend(std::iter::repeat_n(' ', d));
        }
        if let Some(k) = k {
            json_str(out, k, ascii);
            out.push_str(": ");
        }
        json_into(out, v, inner, ascii);
    }
    if let (Some(d), false) = (indent, items.is_empty()) {
        out.push('\n');
        out.extend(std::iter::repeat_n(' ', d));
    }
    out.push(close);
}

/// One-line JSON with `, ` and `: `.
pub fn json_line(v: &Value) -> String {
    let mut s = String::new();
    json_into(&mut s, v, None, false);
    s
}
/// One-line JSON, every non-ASCII character escaped.
pub fn json_ascii(v: &Value) -> String {
    let mut s = String::new();
    json_into(&mut s, v, None, true);
    s
}
/// JSON indented by two spaces.
pub fn json_pretty(v: &Value) -> String {
    let mut s = String::new();
    json_into(&mut s, v, Some(0), false);
    s
}

/// A string as Python's `repr` quotes it.
pub fn quoted(s: &str) -> String {
    let q = if s.contains('\'') && !s.contains('"') { '"' } else { '\'' };
    let mut out = String::from(q);
    for c in s.chars() {
        match c {
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if c == q => { out.push('\\'); out.push(c) }
            c if (c as u32) < 0x20 || c as u32 == 0x7f => out.push_str(&format!("\\x{:02x}", c as u32)),
            c => out.push(c),
        }
    }
    out.push(q);
    out
}

/// The first `limit` characters, right-trimmed, with `…` when cut.
pub fn cut(text: &str, limit: usize) -> String {
    match text.char_indices().nth(limit) {
        Some((at, _)) => format!("{}…", text[..at].trim_end()),
        None => text.to_string(),
    }
}

pub fn flat(text: &str) -> String {
    text.split_whitespace().collect::<Vec<_>>().join(" ")
}

pub fn one_line(text: &str, limit: usize) -> String {
    cut(&flat(text), limit)
}

pub fn hashes(nums: &[i64]) -> String {
    nums.iter().map(|n| format!("#{n}")).collect::<Vec<_>>().join(", ")
}

// ---------------------------------------------------------------- time

fn civil(days: i64) -> (i64, i64, i64) {
    let z = days + 719468;
    let era = z.div_euclid(146097);
    let doe = z.rem_euclid(146097);
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    (yoe + era * 400 + (m <= 2) as i64, m, doy - (153 * mp + 2) / 5 + 1)
}

fn days(y: i64, m: i64, d: i64) -> i64 {
    let y = if m <= 2 { y - 1 } else { y };
    let era = y.div_euclid(400);
    let yoe = y.rem_euclid(400);
    let doy = (153 * (if m > 2 { m - 3 } else { m + 9 }) + 2) / 5 + d - 1;
    era * 146097 + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719468
}

pub fn now() -> i64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_secs() as i64)
}

/// `YYYY-MM-DDTHH:MM:SSZ` of a unix time.
pub fn fmt_ts(t: i64) -> String {
    let (y, m, d) = civil(t.div_euclid(86400));
    let s = t.rem_euclid(86400);
    format!("{y:04}-{m:02}-{d:02}T{:02}:{:02}:{:02}Z", s / 3600, s / 60 % 60, s % 60)
}

pub fn now_ts() -> String {
    fmt_ts(now())
}

fn local(t: i64) -> libc::tm {
    // SAFETY: localtime_r fills the zeroed struct it is given.
    unsafe {
        let mut tm: libc::tm = std::mem::zeroed();
        libc::localtime_r(&t, &mut tm);
        tm
    }
}

/// `YYYY-MM-DDTHH:MM` in the host's time zone.
pub fn local_minute(t: i64) -> String {
    let tm = local(t);
    format!("{:04}-{:02}-{:02}T{:02}:{:02}", tm.tm_year + 1900, tm.tm_mon + 1, tm.tm_mday, tm.tm_hour, tm.tm_min)
}

/// Today's date in the host's time zone.
pub fn today() -> String {
    local_minute(now())[..10].to_string()
}

pub fn is_date(s: &str) -> bool {
    s.len() == 10 && s.bytes().enumerate().all(|(i, b)| if i == 4 || i == 7 { b == b'-' } else { b.is_ascii_digit() })
}

/// An ISO-8601 stamp (no zone = UTC) as unix microseconds.
pub fn parse_ts(text: &str) -> Option<i64> {
    let t = text.trim();
    let num = |s: &str| (!s.is_empty() && s.bytes().all(|b| b.is_ascii_digit())).then(|| s.parse::<i64>().ok()).flatten();
    if !t.is_ascii() || t.len() < 10 || !is_date(&t[..10]) {
        return None;
    }
    let (y, m, d) = (num(&t[..4])?, num(&t[5..7])?, num(&t[8..10])?);
    if !(1..=12).contains(&m) || d < 1 || civil(days(y, m, d)) != (y, m, d) {
        return None;
    }
    let mut us = days(y, m, d) * 86_400_000_000;
    if t.len() == 10 {
        return Some(us);
    }
    let rest = &t[11..];
    let zone_at = rest.find(['Z', '+', '-']).unwrap_or(rest.len());
    let (clock, zone) = rest.split_at(zone_at);
    let (hms, frac) = clock.split_once('.').unwrap_or((clock, ""));
    let parts: Vec<i64> = hms.split(':').map(|p| if p.len() == 2 { num(p) } else { None }).collect::<Option<_>>()?;
    let (h, mi, s) = match parts[..] {
        [h] => (h, 0, 0),
        [h, m] => (h, m, 0),
        [h, m, s] => (h, m, s),
        _ => return None,
    };
    if h > 23 || mi > 59 || s > 59 {
        return None;
    }
    us += (h * 3600 + mi * 60 + s) * 1_000_000;
    if !frac.is_empty() {
        us += num(&format!("{frac:0<6}")[..6])?;
    }
    if !zone.is_empty() && zone != "Z" {
        let z = zone[1..].replace(':', "");
        if z.len() != 4 {
            return None;
        }
        let off = (num(&z[..2])? * 3600 + num(&z[2..])? * 60) * 1_000_000;
        us -= if zone.starts_with('-') { -off } else { off };
    }
    Some(us)
}

// ---------------------------------------------------------------- child processes

pub struct Output {
    pub code: i32,
    pub out: String,
    pub err: String,
}

/// Run to the end, killed after `timeout`; None when it cannot start or ran out of time.
pub fn run(cmd: &mut Command, input: Option<&str>, timeout: Duration) -> Option<Output> {
    let mut child = cmd
        .stdin(if input.is_some() { Stdio::piped() } else { Stdio::inherit() })
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .ok()?;
    if let (Some(text), Some(mut pipe)) = (input, child.stdin.take()) {
        let text = text.to_string();
        std::thread::spawn(move || pipe.write_all(text.as_bytes()));
    }
    let slurp = |r: Option<Box<dyn Read + Send>>| {
        std::thread::spawn(move || {
            let mut b = vec![];
            if let Some(mut r) = r {
                let _ = r.read_to_end(&mut b);
            }
            String::from_utf8_lossy(&b).into_owned()
        })
    };
    let so = slurp(child.stdout.take().map(|s| Box::new(s) as _));
    let se = slurp(child.stderr.take().map(|s| Box::new(s) as _));
    // SAFETY: the pid is this process's unreaped child; `wait` below is the only reaper.
    let pid = child.id() as i32;
    let (tx, rx) = std::sync::mpsc::channel::<()>();
    let killer = std::thread::spawn(move || {
        let late = matches!(rx.recv_timeout(timeout), Err(std::sync::mpsc::RecvTimeoutError::Timeout));
        if late {
            unsafe { libc::kill(pid, libc::SIGKILL) };
        }
        late
    });
    let (out, err) = (so.join().ok()?, se.join().ok()?);
    let status = child.wait().ok()?;
    drop(tx);
    if killer.join().ok()? {
        return None;
    }
    Some(Output { code: status.code().unwrap_or(-1), out, err })
}

/// Start in a session of its own and do not wait.
pub fn detach(cmd: &mut Command) -> std::io::Result<()> {
    use std::os::unix::process::CommandExt;
    // SAFETY: setsid is async-signal-safe.
    unsafe {
        cmd.pre_exec(|| {
            libc::setsid();
            Ok(())
        });
    }
    cmd.stdin(Stdio::null()).spawn().map(|_| ())
}

pub fn git(repo: &Path, args: &[&str]) -> Output {
    run(Command::new("git").arg("-C").arg(repo).args(args), None, Duration::from_secs(60))
        .unwrap_or(Output { code: 127, out: String::new(), err: "git did not run".into() })
}

/// A command line from the environment, split at spaces (quotes group words).
pub fn words(text: &str) -> Vec<String> {
    let (mut out, mut cur, mut quote, mut any) = (vec![], String::new(), None, false);
    for c in text.chars() {
        match (quote, c) {
            (Some(q), c) if c == q => quote = None,
            (None, '\'' | '"') => (quote, any) = (Some(c), true),
            (None, c) if c.is_whitespace() => {
                if any || !cur.is_empty() {
                    out.push(std::mem::take(&mut cur));
                }
                any = false;
            }
            (_, c) => cur.push(c),
        }
    }
    if any || !cur.is_empty() {
        out.push(cur);
    }
    out
}

pub fn env(name: &str) -> Option<String> {
    std::env::var(name).ok().filter(|v| !v.is_empty())
}

pub fn home() -> String {
    env("HOME").unwrap_or_else(|| "/".into())
}

pub fn sleep(seconds: f64) {
    std::thread::sleep(Duration::from_secs_f64(seconds.max(0.0)));
}

pub fn deadline(seconds: i64) -> Instant {
    Instant::now() + Duration::from_secs(seconds.max(0) as u64)
}
