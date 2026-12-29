//! The merge queue (item_queue): approving a head, and the client side of the queue daemon (`tools/queue/drain serve`).
//! `queue add` asks the daemon, which runs `queue add --direct` (the gate and the insert) and lands every queued head.
use crate::cli::Args;
use crate::db::{self, rows};
use crate::model::*;
use crate::util::*;
use crate::{Cx, die, flow, out, say};
use rusqlite::{Connection, params};
use serde_json::{Value, json};
use std::io::{BufRead, BufReader, ErrorKind, Write};
use std::os::linux::net::SocketAddrExt;
use std::os::unix::net::{SocketAddr, UnixStream};
use std::path::PathBuf;
use std::process::Command;
use std::time::{Duration, Instant};

const SOCKET: &str = "wowmidnight-merge-queue";
/// Directories a detached daemon needs on PATH (bun among them).
const DAEMON_PATH: &[&str] = &["/.bun/bin", "/.local/bin", "/.cargo/bin"];
/// What a slice head's companion branch may touch.
const COMPANION_PATHS: &[&str] = &["configs/", "tools/boss-event-compiler/"];

fn queue_rows(con: &Connection, num: Option<i64>) -> Res<Vec<Row>> {
    let filter = num.map_or(String::new(), |n| format!(" WHERE num = {n}"));
    rows(con, &format!("SELECT {} FROM item_queue{filter} ORDER BY id", QUEUE_FIELDS.join(",")), [])
}

/// The daemon's log, beside the master so that a fixture's stays in its own tree.
fn daemon_log(cx: &Cx) -> PathBuf {
    let master = cx.master();
    master.parent().and_then(|p| p.parent()).unwrap_or(&master).join("queue/daemon.log")
}

/// One JSON line to the daemon, one back; None when none is listening or it closed before reading.
fn call(req: &Value, timeout: u64) -> Option<Row> {
    let name = env("WOW_QUEUE_SOCKET").unwrap_or_else(|| SOCKET.into());
    let mut s = UnixStream::connect_addr(&SocketAddr::from_abstract_name(name).ok()?).ok()?;
    let _ = s.set_read_timeout(Some(Duration::from_secs(timeout)));
    s.write_all(format!("{}\n", json_ascii(req)).as_bytes()).ok()?;
    let refusal = |why: &str| json!({"ok": false, "error": why}).as_object().cloned();
    let mut line = String::new();
    match BufReader::new(s).read_line(&mut line) {
        Err(e) if matches!(e.kind(), ErrorKind::WouldBlock | ErrorKind::TimedOut) => return refusal(&format!("the queue daemon did not answer in {timeout} s")),
        Err(_) => return None,
        Ok(_) => {}
    }
    serde_json::from_str(&line).ok().or_else(|| refusal("the queue daemon closed the connection"))
}

fn spawn_daemon(cx: &Cx) -> std::io::Result<()> {
    let main = cx.main_checkout();
    let argv = env("WOW_QUEUE_DAEMON_CMD").map_or_else(|| vec![main.join("tools/queue/drain").to_string_lossy().into_owned(), "serve".into()], |c| words(&c));
    let log = daemon_log(cx);
    std::fs::create_dir_all(log.parent().unwrap_or(&main))?;
    let log = std::fs::OpenOptions::new().create(true).append(true).open(log)?;
    let mut path: Vec<String> = DAEMON_PATH.iter().map(|d| home() + d).collect();
    path.push(env("PATH").unwrap_or_else(|| "/usr/local/bin:/usr/bin:/bin".into()));
    let mut cmd = Command::new(&argv[0]);
    cmd.args(&argv[1..]).current_dir(&main).env("PATH", path.join(":")).stdout(log.try_clone()?).stderr(log);
    for (k, _) in std::env::vars_os().filter(|(k, _)| k.to_string_lossy().starts_with("CLAUDE")) {
        cmd.env_remove(k);
    }
    detach(&mut cmd)
}

/// Ask the daemon, starting it first when none is listening.
fn rpc(cx: &Cx, req: &Value) -> Res<Row> {
    if let Some(reply) = call(req, 600) {
        return Ok(reply);
    }
    if let Err(e) = spawn_daemon(cx) {
        return die!("the queue daemon did not start: {e}");
    }
    for delay in [0.1, 0.2, 0.4, 0.8, 1.5, 2.0, 2.0, 3.0] {
        sleep(delay);
        if let Some(reply) = call(req, 600) {
            return Ok(reply);
        }
    }
    die!("the queue daemon did not come up (see {})", daemon_log(cx).display())
}

/// The repository a head's branch lives in: the framework clone for a slice, else this repository.
fn repo_of(cx: &Cx, kind: &str) -> PathBuf {
    let main = || cx.main_checkout();
    if kind == "slice" { env("SRC").map_or_else(|| main().join("trinitycore"), PathBuf::from) }
    else { env("WOW_QUEUE_REPO").map_or_else(main, PathBuf::from) }
}

fn tip_of(cx: &Cx, kind: &str, branch: &str) -> Option<String> {
    let p = git(&repo_of(cx, kind), &["rev-parse", "--verify", "--quiet", &format!("refs/heads/{branch}")]);
    Some(p.out.trim().to_string()).filter(|t| p.code == 0 && !t.is_empty())
}

/// The item's repo head that exists: work/i<N>, else the older tooling/i<N>.
fn repo_branch(cx: &Cx, num: i64) -> Option<String> {
    ["work", "tooling"].iter().map(|p| format!("{p}/i{num}")).find(|b| tip_of(cx, "repo", b).is_some())
}

/// framework/lib/guards.mjs `integration --targets --branches B`: the refusal, or None.
fn integration_guard(cx: &Cx, branch: &str) -> Option<String> {
    let main = cx.main_checkout();
    let argv = env("WOW_QUEUE_GUARD_CMD").map_or_else(|| vec!["bun".into(), main.join("framework/lib/guards.mjs").to_string_lossy().into_owned()], |c| words(&c));
    let mut cmd = Command::new(&argv[0]);
    cmd.args(&argv[1..]).args(["integration", "--targets", "--branches", branch]).current_dir(&main);
    let Some(p) = run(&mut cmd, None, Duration::from_secs(300)) else {
        return Some("the guards did not run, or ran past 300 s".into());
    };
    if p.code == 0 && p.out.split_whitespace().any(|w| w == branch) {
        return None;
    }
    let text = if p.err.is_empty() { &p.out } else { &p.err };
    let lines: Vec<&str> = text.trim().lines().collect();
    let blocked: Vec<&str> = lines.iter().copied().filter(|l| l.starts_with("guards: blocked")).collect();
    Some(if !blocked.is_empty() { blocked.join("\n") }
        else if !lines.is_empty() { lines[lines.len().saturating_sub(5)..].join("\n") }
        else { format!("exit {}, {branch} not among the targets", p.code) })
}

/// A slice head's companion branch: it lives in this repository, is at the approved sha, and changes only
/// COMPANION_PATHS against main. -> its tip.
fn companion_gate(cx: &Cx, num: i64, kind: &str, branch: &str, sha: Option<&str>) -> Res<String> {
    if kind != "slice" {
        return die!("item {num}: --conf-branch rides a slice head; a repo head carries its configs/ change itself");
    }
    let repo = repo_of(cx, "repo");
    let Some(tip) = tip_of(cx, "repo", branch) else {
        return die!("item {num}: conf branch {branch} does not exist in {}", repo.display());
    };
    if let Some(sha) = sha.filter(|s| !tip.starts_with(s)) {
        return die!("item {num}: conf branch {branch} tip is {}, not the approved {}", short(&tip), short(sha));
    }
    let diff = git(&repo, &["diff", "--name-only", &format!("main...{branch}")]);
    if diff.code != 0 {
        return die!("item {num}: cannot diff {branch} against main: {}", diff.err.trim());
    }
    let files: Vec<&str> = diff.out.split_whitespace().collect();
    if files.is_empty() {
        return die!("item {num}: conf branch {branch} changes nothing against main");
    }
    let outside: Vec<&str> = files.into_iter().filter(|f| !COMPANION_PATHS.iter().any(|p| f.starts_with(p))).take(5).collect();
    if !outside.is_empty() {
        return die!("item {num}: conf branch {branch} touches files outside configs/ and tools/boss-event-compiler/ ({}); a full repo head \
is a separate `queue add --kind repo` row", outside.join(", "));
    }
    Ok(tip)
}

fn short(sha: &str) -> &str {
    sha.get(..12).unwrap_or(sha)
}

/// The mechanical gate and the insert -> the new row.
fn approve(cx: &Cx, a: &Args, num: i64, conf: Option<&str>) -> Res<Row> {
    let con = db::writer(cx)?;
    db::require_item(&con, num)?;
    let kind = match (a.str("kind"), a.text("branch")) {
        (Some("tooling"), _) => "repo",
        (Some(k), _) => k,
        (None, Some(b)) => if b.starts_with("slice/") { "slice" } else { "repo" },
        (None, None) => match (tip_of(cx, "slice", &format!("slice/i{num}")).is_some(), repo_branch(cx, num).is_some()) {
            (true, true) => return die!("item {num}: both a repo head (work/i{num}) and slice/i{num} exist; name the head with --kind repo|slice"),
            (true, false) => "slice",
            _ => "repo",
        },
    };
    let branch = a.text("branch").map(String::from).unwrap_or_else(|| {
        if kind == "slice" { format!("slice/i{num}") } else { repo_branch(cx, num).unwrap_or_else(|| format!("work/i{num}")) }
    });
    let plan = db::latest_vplan(&con, num)?;
    let verdict = plan.as_ref().map_or("none", |p| text(p, "verdict"));
    if a.flag("auto") && verdict != "auto" {
        return die!("item {num}: --auto needs the latest vplan verdict to be auto (it is {verdict})");
    }
    if let Some(p) = &plan {
        let errors = flow::plan_errors(cx, text(p, "body"), verdict)?;
        if !errors.is_empty() {
            return die!("item {num}: plan rev {} fails `vplan check`: {}", p["rev"], errors.join("; "));
        }
    }
    let Some(tip) = tip_of(cx, kind, &branch) else {
        return die!("item {num}: branch {branch} does not exist in {}", repo_of(cx, kind).display());
    };
    if let Some(sha) = a.text("sha").filter(|s| !tip.starts_with(s)) {
        return die!("item {num}: branch {branch} tip is {}, not the approved {}", short(&tip), short(sha));
    }
    if kind == "slice"
        && let Some(why) = integration_guard(cx, &branch) {
            return die!("item {num}: the integration guards refuse {branch}:\n{why}");
        }
    let conf_tip = match conf {
        Some(c) => companion_gate(cx, num, kind, c, a.text("conf-sha"))?,
        None => String::new(),
    };
    let by = if a.flag("auto") { "auto" } else { a.str("by").unwrap_or("main") };
    let id = db::write(&con, cx, &[], |con| {
        if con.prepare("SELECT 1 FROM item_queue WHERE num = ? AND state IN ('queued','landing')")?.exists([num])? {
            return die!("item {num}: already in the queue");
        }
        let now = now_ts();
        con.execute("INSERT INTO item_queue (num,kind,branch,sha,approved_by,approved_at,state,updated_at,conf_branch,conf_sha) \
VALUES (?,?,?,?,?,?,'queued',?,?,?)", params![num, kind, branch, tip, by, now, now, conf.unwrap_or(""), conf_tip])?;
        Ok(con.last_insert_rowid())
    })?;
    Ok(queue_rows(&con, Some(num))?.into_iter().find(|r| int(r, "id") == Some(id)).unwrap_or_default())
}

fn headline(r: &Row) -> String {
    let note = if text(r, "note").is_empty() { String::new() } else { format!(" - {}", text(r, "note")) };
    format!("queue #{} item {} {}{note}", r["id"], r["num"], text(r, "state"))
}

fn latest(con: &Connection, num: i64) -> Res<Row> {
    queue_rows(con, Some(num))?.pop().ok_or_else(|| Fail::new(format!("item {num} has no queue row")))
}

/// Block until the item's latest row is landed, failed or dropped: OK only when it landed. A daemon that is gone on two
/// reads in a row ends the wait (once can be a respawn between batches).
fn wait(cx: &Cx, num: i64, timeout: i64, poll: f64) -> Res<i32> {
    let id = latest(&db::reader(cx)?, num)?["id"].clone();
    let (end, mut gone) = (deadline(timeout), 0);
    let row = loop {
        let row = queue_rows(&db::reader(cx)?, Some(num))?.into_iter().find(|r| r["id"] == id).unwrap_or_default();
        let state = text(&row, "state");
        if !matches!(state, "queued" | "landing") {
            break row;
        }
        gone = if call(&json!({"op": "status"}), 10).is_some() { 0 } else { gone + 1 };
        if gone >= 2 {
            say!(cx, "queue #{id} item {num} {state} - the queue daemon is not running (see {})", daemon_log(cx).display());
            return Ok(FINDINGS);
        }
        if Instant::now() >= end {
            say!(cx, "queue #{id} item {num} still {state} after {timeout}s - timed out (`roadmap queue status`)");
            return Ok(FINDINGS);
        }
        sleep(poll);
    };
    say!(cx, "{}", headline(&row));
    if text(&row, "state") == "landed" {
        return Ok(OK);
    }
    let marks = fancy_regex::Regex::new(r"(?i)^(fail|health|watch|verdict)\b|FAILED|offending|^\s+(Server|Bots)\.log:|error").unwrap();
    if let Ok(log) = std::fs::read(text(&row, "log")) {
        for line in String::from_utf8_lossy(&log).lines().filter(|l| marks.is_match(l).unwrap_or(false)) {
            say!(cx, "{}", line.chars().take(300).collect::<String>());
        }
    }
    Ok(FINDINGS)
}

pub fn queue(cx: &Cx, a: &Args, op: &str) -> Res<i32> {
    let num = a.int("num").unwrap_or(0);
    match op {
        "add" => {
            let conf = a.str("conf-branch").map(|b| if b.is_empty() { format!("work/i{num}") } else { b.to_string() });
            if a.text("conf-sha").is_some() && conf.is_none() {
                return die!("--conf-sha needs --conf-branch");
            }
            let row = if a.flag("direct") || env("WOW_QUEUE_DIRECT").is_some() {
                approve(cx, a, num, conf.as_deref())?
            } else {
                let reply = rpc(cx, &json!({"op": "enqueue", "num": num, "sha": a.str("sha"), "kind": a.str("kind"), "branch": a.str("branch"),
                    "auto": a.flag("auto"), "conf_branch": conf, "conf_sha": a.str("conf-sha")}))?;
                match reply.get("row").and_then(Value::as_object).filter(|_| reply["ok"] == true) {
                    Some(row) => row.clone(),
                    None => return die!("{}", Some(text(&reply, "error")).filter(|e| !e.is_empty()).unwrap_or("the queue daemon refused")),
                }
            };
            let conf = if text(&row, "conf_branch").is_empty() { String::new() }
                else { format!(" + conf {} @ {}", text(&row, "conf_branch"), short(text(&row, "conf_sha"))) };
            say!(cx, "queue: item {num} enqueued ({} {} @ {}, {}){conf}", text(&row, "kind"), text(&row, "branch"), short(text(&row, "sha")), text(&row, "approved_by"));
        }
        "status" => {
            let con = db::reader(cx)?;
            if cx.json {
                db::print_json(&con, &format!("SELECT {} FROM item_queue ORDER BY id", QUEUE_FIELDS.join(",")), [])?;
                return Ok(OK);
            }
            let all = queue_rows(&con, None)?;
            let live = |r: &&Row| matches!(text(r, "state"), "queued" | "landing");
            for r in all.iter().filter(|r| a.flag("all") || live(r)) {
                let batch = if text(r, "batch_id").is_empty() { String::new() } else { format!(" batch {}", text(r, "batch_id")) };
                out!("#{} item {} {} {}@{} {}{batch}", r["id"], r["num"], text(r, "kind"), text(r, "branch"), short(text(r, "sha")), text(r, "state"));
            }
            if !all.iter().any(|r| live(&r)) {
                out!("(queue empty)");
            }
            let daemon = call(&json!({"op": "status"}), 10).filter(|d| d.get("ok") == Some(&Value::Bool(true)));
            out!("daemon: {}", daemon.map_or("not running".into(), |d| {
                let batch = d.get("batch").and_then(Value::as_str).filter(|b| !b.is_empty()).map_or(String::new(), |b| format!(" batch {b}"));
                format!("pid {}, {}{batch}", json_line(d.get("pid").unwrap_or(&Value::Null)), text(&d, "phase"))
            }));
        }
        "log" => {
            let row = latest(&db::reader(cx)?, num)?;
            say!(cx, "{}", headline(&row));
            match std::fs::read(text(&row, "log")) {
                Ok(b) => write_out(&String::from_utf8_lossy(&b), false),
                Err(_) => say!(cx, "(no log)"),
            }
        }
        "wait" => return wait(cx, num, a.int("timeout").unwrap_or(2700), a.float("poll").unwrap_or(30.0)),
        "drop" => {
            let con = db::writer(cx)?;
            if con.execute("UPDATE item_queue SET state='dropped', updated_at=? WHERE num=? AND state='queued'", params![now_ts(), num])? == 0 {
                return die!("item {num} has no queued head (landing or finished heads are not dropped)");
            }
            say!(cx, "queue: item {num} dropped");
        }
        _ => {   // set: the drainer's write
            let con = db::writer(cx)?;
            let id = latest(&con, num)?["id"].clone();
            let given = [("state", "state"), ("batch_id", "batch-id"), ("prev_sha", "prev-sha"), ("log", "log"), ("note", "note")];
            let (mut sets, mut vals) = (vec!["updated_at=?".to_string()], vec![Value::from(now_ts())]);
            for (col, v) in given.iter().filter_map(|(col, f)| Some((col, a.str(f)?))) {
                sets.push(format!("{col}=?"));
                vals.push(v.into());
            }
            vals.push(id);
            con.execute(&format!("UPDATE item_queue SET {} WHERE id=?", sets.join(", ")), rusqlite::params_from_iter(vals.iter().map(db::sql_of)))?;
        }
    }
    Ok(OK)
}
