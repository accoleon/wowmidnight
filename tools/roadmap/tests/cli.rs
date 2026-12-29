//! The tool as its callers use it: a process per call, on a master of the test's own, called through a link from a
//! checkout's tools/roadmap/ as in the real tree. The usage tool is absent there, so no call reads real quota data.
use rusqlite::Connection;
use serde_json::{Value, json};
use std::io::Write;
use std::os::unix::fs::{PermissionsExt, symlink};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicUsize, Ordering};

const PLAN: &str = "1. run `x`\nexpected: ok\n";
static NEXT: AtomicUsize = AtomicUsize::new(0);

struct Fx {
    dir: PathBuf,
    env: Vec<(String, String)>,
}

struct Ran {
    code: i32,
    out: String,
    err: String,
}

impl Ran {
    fn ok(self) -> String {
        assert_eq!(self.code, 0, "{}{}", self.out, self.err);
        self.out
    }
    fn json(self) -> Value {
        serde_json::from_str(&self.ok()).unwrap()
    }
    fn refused(self, why: &str) {
        assert!(self.code == 2 && self.err.contains(why), "exit {}, wanted {why:?} in: {}", self.code, self.err);
    }
}

fn item(num: i64, lifecycle: &str, more: Value) -> Value {
    let mut r = json!({"num": num, "lifecycle": lifecycle, "what": format!("item {num}")});
    if ["delivered", "verifying", "verified", "closed", "gap"].contains(&lifecycle) {
        r["delivered"] = format!("{num} shipped").into();
        r["date"] = "2026-01-01".into();
    }
    r.as_object_mut().unwrap().extend(more.as_object().cloned().unwrap_or_default());
    r
}
fn open(num: i64) -> Value {
    item(num, "open", json!({}))
}
fn plan(num: i64, verdict: &str, body: &str) -> Value {
    json!({"kind": "vplan", "num": num, "rev": 1, "verdict": verdict, "created_at": "t", "source": "", "body": body})
}

fn git(repo: &Path, args: &[&str]) -> String {
    let p = Command::new("git").arg("-C").arg(repo).args(["-c", "user.name=t", "-c", "user.email=t@t"]).args(args)
        .env_remove("GIT_DIR").env_remove("GIT_INDEX_FILE").output().unwrap();
    assert!(p.status.success(), "git {args:?}: {}", String::from_utf8_lossy(&p.stderr));
    String::from_utf8_lossy(&p.stdout).trim().to_string()
}
fn repo(path: &Path) {
    std::fs::create_dir_all(path).unwrap();
    git(path, &["init", "-q", "-b", "main"]);
    git(path, &["commit", "-q", "--allow-empty", "-m", "x"]);
}
fn script(path: &Path, text: &str) {
    std::fs::create_dir_all(path.parent().unwrap()).unwrap();
    std::fs::write(path, text).unwrap();
    std::fs::set_permissions(path, std::fs::Permissions::from_mode(0o755)).unwrap();
}

impl Fx {
    /// A checkout with the tool and a master of these dump lines (no master when there are none).
    fn new(lines: &[Value]) -> Fx {
        let n = NEXT.fetch_add(1, Ordering::Relaxed);
        let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(format!("cli-{}-{n}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        let tools = dir.join("main/tools");
        std::fs::create_dir_all(tools.join("roadmap")).unwrap();
        symlink(env!("CARGO_BIN_EXE_roadmap"), tools.join("roadmap/roadmap")).unwrap();
        symlink(Path::new(env!("CARGO_MANIFEST_DIR")).join("../lib"), tools.join("lib")).unwrap();
        let at = |p: &str| dir.join(p).to_string_lossy().into_owned();
        let env = [("RUNTIME_ROOT", at("runtime")), ("WOW_STATE_DIR", at("state")), ("WOW_REFRESH_CMD", "true".into()),
            ("ROADMAP_SESSION", "test-session".into()), ("WOW_QUEUE_DIRECT", "1".into()), ("WOW_QUEUE_REPO", at("repo")), ("SRC", at("clone")),
            ("WOW_QUEUE_SOCKET", at("no-daemon")), ("WOW_QUEUE_GUARD_CMD", at("guard")), ("ROADMAP_SYSTEMCTL", "true".into()),
            ("ROADMAP_SYSTEMD_USER_DIR", at("units"))].map(|(k, v)| (k.to_string(), v)).to_vec();
        let fx = Fx { dir, env };
        if !lines.is_empty() {
            fx.import(lines).ok();
        }
        fx
    }
    fn import(&self, lines: &[Value]) -> Ran {
        self.feed(&["import"], &lines.iter().map(|l| format!("{l}\n")).collect::<String>())
    }
    fn command(&self, checkout: &str) -> Command {
        let mut c = Command::new(self.dir.join(checkout).join("tools/roadmap/roadmap"));
        c.current_dir(&self.dir);
        for k in ["ROADMAP_ROOT", "ROADMAP_DB", "CLAUDE_CODE_SESSION_ID", "CLAUDE_SESSION_ID", "PI_SESSION_ID", "GIT_DIR"] {
            c.env_remove(k);
        }
        c.envs(self.env.iter().map(|(k, v)| (k, v)));
        c
    }
    fn from(&self, checkout: &str, args: &[&str], stdin: &str) -> Ran {
        let mut p = self.command(checkout).args(args).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped()).spawn().unwrap();
        let _ = p.stdin.take().unwrap().write_all(stdin.as_bytes());
        let o = p.wait_with_output().unwrap();
        let s = |b: &[u8]| String::from_utf8(b.to_vec()).unwrap();
        Ran { code: o.status.code().unwrap(), out: s(&o.stdout), err: s(&o.stderr) }
    }
    fn feed(&self, args: &[&str], stdin: &str) -> Ran {
        self.from("main", args, stdin)
    }
    fn run(&self, line: &str) -> Ran {
        self.feed(&line.split_whitespace().collect::<Vec<_>>(), "")
    }
    fn args(&self, args: &[&str]) -> Ran {
        self.feed(args, "")
    }
    fn item(&self, num: i64) -> Value {
        self.run(&format!("show {num} --json")).json()[0].clone()
    }
    fn lifecycle(&self, num: i64) -> String {
        self.item(num)["lifecycle"].as_str().unwrap().into()
    }
    fn db(&self) -> Connection {
        Connection::open(self.dir.join("runtime/roadmap/items.sqlite")).unwrap()
    }
    fn count(&self, sql: &str) -> i64 {
        self.db().query_row(sql, [], |r| r.get(0)).unwrap()
    }
    fn file(&self, name: &str, text: &str) -> String {
        let p = self.dir.join(name);
        std::fs::write(&p, text).unwrap();
        p.to_string_lossy().into_owned()
    }
    fn prompt(&self, text: &str) -> String {
        self.feed(&["prompt-context"], &json!({"prompt": text}).to_string()).ok()
    }
    /// (item, field, before, after) of the last write.
    fn last_events(&self, num: i64) -> Vec<(String, Value, Value)> {
        self.run(&format!("log {num} --limit 1 --json")).json().as_array().unwrap().iter()
            .map(|r| (r["field"].as_str().unwrap().into(), r["before"].clone(), r["after"].clone())).collect()
    }
}

impl Drop for Fx {
    fn drop(&mut self) {
        if !std::thread::panicking() {
            let _ = std::fs::remove_dir_all(&self.dir);
        }
    }
}

// ---------------------------------------------------------------- the command line

#[test]
fn options_are_accepted_anywhere_and_errors_exit_2() {
    let fx = Fx::new(&[open(10)]);
    let db = fx.dir.join("runtime/roadmap/items.sqlite").to_string_lossy().into_owned();
    for args in [&["--db", &db, "ids"][..], &["ids", "--db", &db], &["ids", &format!("--db={db}")]] {
        assert_eq!(fx.args(args).ok(), "10\topen\tP3\n");
    }
    assert!(fx.args(&["record", "10", "--append-ev", "- a value with a space"]).ok().contains("delivered=- a value"));
    for (line, why) in [("record 10 --rank 2", "--rank is gone"), ("record 10 --priority 9", "invalid choice"), ("record 10 --note", "expected one argument"),
        ("record 10 --no", "ambiguous option"), ("done 10 --frob", "unrecognized arguments"), ("next-id 5", "unrecognized arguments"), ("frob", "invalid choice"),
        ("run", "arguments are required"), ("queue add x", "invalid int value"), ("transit end 10 --ok --fail", "not allowed with"), ("transit end 10", "is required")] {
        fx.run(line).refused(why);
    }
    assert!(fx.run("record --help").ok().contains("--append-evidence"));
}

#[test]
fn the_master_is_the_runtime_one_unless_a_root_or_a_database_is_named() {
    let fx = Fx::new(&[]);
    let at = |p: &str| format!("{}\n", fx.dir.join(p).display());
    assert_eq!(fx.run("where").ok(), at("runtime/roadmap/items.sqlite"));
    assert_eq!(fx.run("--where --root other").ok(), at("other/roadmap/items.sqlite"));
    assert_eq!(fx.run("where --root other --db x.sqlite").ok(), at("x.sqlite"));
    fx.run("list").refused("master not found");
}

#[test]
fn another_schema_version_is_refused_and_left_alone() {
    let fx = Fx::new(&[open(1)]);
    fx.db().execute_batch("PRAGMA user_version = 19").unwrap();
    for line in ["show 1", "record 1 --note x", "check"] {
        fx.run(line).refused("schema version 19, expected 20");
    }
    fx.import(&[open(2)]).refused("schema version 19");
    assert_eq!(fx.count("SELECT num FROM items"), 1);
}

// ---------------------------------------------------------------- writes

#[test]
fn add_mints_the_next_number_and_refuses_a_record_with_findings() {
    let fx = Fx::new(&[open(10), item(17, "verified", json!({}))]);
    assert!(fx.args(&["add", "--what", "a minted item", "--qualifier", "q", "--note", "first"]).ok().contains("add: 18 [open] priority=3"));
    let r = fx.item(18);
    assert_eq!((&r["what"], &r["pointer"], &r["note"]), (&json!("a minted item"), &json!("—"), &json!("first")));
    assert_eq!(r["date"].as_str().unwrap().len(), 10);
    for (line, why) in [("add --what x --num 10", "already exists"), ("add", "requires `what`"), ("add --lifecycle delivered --what x", "requires a delivered excerpt"),
        ("add --what x --depends-on 99", "depends on #99"), ("add --what x --date Jan", "YYYY-MM-DD"), ("add --what x --lifecycle waiting", "set by the master itself")] {
        fx.run(line).refused(why);
    }
    assert_eq!(fx.count("SELECT COUNT(*) FROM items"), 3);
}

#[test]
fn record_changes_only_the_named_fields_and_logs_each() {
    let fx = Fx::new(&[item(10, "open", json!({"delivered": "a", "priority": 2})), open(11)]);
    fx.run("record 10 --append-evidence b --depends-on 11 --note seen").ok();
    let r = fx.item(10);
    assert_eq!((&r["delivered"], &r["depends_on"], &r["priority"], &r["what"], &r["note"]), (&json!("a; b"), &json!([11]), &json!(2), &json!("item 10"), &json!("seen")));
    assert_eq!(fx.last_events(10), [("note".into(), Value::Null, json!("seen")), ("depends_on".into(), json!(""), json!("11")), ("delivered".into(), json!("a"), json!("a; b"))]);
    assert_eq!(fx.count("SELECT COUNT(*) FROM item_events WHERE verb='record' AND session='test-session' AND item=10"), 3);
    fx.run("record 10 --no-depends-on 11 --clear-evidence").ok();
    assert_eq!((&fx.item(10)["delivered"], &fx.item(10)["depends_on"]), (&json!(""), &json!([])));
    assert!(fx.run("record 10 --priority 2").ok().contains("unchanged"));
}

#[test]
fn record_refuses_before_writing() {
    let fx = Fx::new(&[open(10), item(11, "open", json!({"depends_on": [10]}))]);
    let was = fx.run("dump").ok();
    for (line, why) in [("record 10", "at least one field flag"), ("record 10 --note a --clear-note", "mutually exclusive"),
        ("record 10 --evidence a --append-evidence b", "mutually exclusive"), ("record 10 --lifecycle verified", "requires a delivered excerpt"),
        ("record 10 --depends-on 10", "depends on itself"), ("record 10 --depends-on 99", "depends on #99"), ("record 10 --depends-on 11", "dependency cycle"),
        ("record 10 --aliases 11", "another item's number"), ("record 10 --pointer X1", "must be L<digits>"), ("record 10 --supersede-note 7", "has no note #7"),
        ("record 10 --note-by queue --what x", "--note-by needs --note"), ("record 99 --what x", "no item matches")] {
        fx.run(line).refused(why);
    }
    fx.args(&["record", "10", "--what", "a\nb"]).refused("single line");
    assert_eq!(fx.run("dump").ok(), was);
}

#[test]
fn settling_the_last_dependency_reports_and_logs_the_waiting_item() {
    let fx = Fx::new(&[item(10, "delivered", json!({})), item(11, "delivered", json!({})), item(21, "verifying", json!({"depends_on": [10, 11]}))]);
    assert_eq!(fx.lifecycle(21), "waiting");   // set by the database
    assert!(!fx.run("record 10 --lifecycle verified").ok().contains("now ready"));
    assert!(fx.run("record 11 --lifecycle closed").ok().contains("now ready (no open dependency left): #21"));
    assert_eq!(fx.lifecycle(21), "verifying");
    assert_eq!(fx.last_events(21), [("lifecycle".into(), json!("waiting"), json!("verifying"))]);
}

#[test]
fn done_follows_the_items_plan() {
    let fx = Fx::new(&[open(1), open(2), open(3), plan(2, "human", "expected: ok"), plan(3, "auto", PLAN)]);
    for (n, lifecycle) in [(1, "verified"), (2, "delivered"), (3, "verifying")] {
        fx.run(&format!("done {n} --evidence shipped --artifact abc")).ok();
        let r = fx.item(n);
        assert_eq!((&r["lifecycle"], &r["delivered"], &r["artifact"]), (&json!(lifecycle), &json!("shipped"), &json!("abc")));
    }
    fx.run("done 1 --evidence x").refused("already verified");
    fx.run("done 1").refused("requires --evidence");
}

#[test]
fn verify_is_all_or_nothing_and_records_each_attempt() {
    let fx = Fx::new(&[item(1, "delivered", json!({})), open(2), item(3, "verifying", json!({})), item(4, "delivered", json!({})), plan(3, "auto", PLAN)]);
    fx.run("verify 1 2").refused("2 is open");
    assert_eq!(fx.lifecycle(1), "delivered");
    fx.run("verify 3 --auto --fail").refused("need -m");
    fx.run("verify 3 --auto --fail -m broken").ok();
    assert_eq!(fx.lifecycle(3), "auto-verify-failed");
    fx.run("verify 1 3 -m seen").ok();
    fx.run("verify 4 --fail -m broken").ok();
    assert_eq!([1, 3, 4].map(|n| fx.lifecycle(n)), ["verified", "verified", "open"]);
    assert!(fx.item(1)["delivered"].as_str().unwrap().ends_with("(user): seen"));
    let tries = fx.run("vplan log 3 --json").json()["attempts"].clone();
    assert_eq!(tries.as_array().unwrap().iter().map(|t| (t["result"].as_str().unwrap(), t["runner"].as_str().unwrap(), t["plan_rev"].as_i64())).collect::<Vec<_>>(),
        [("fail", "auto", Some(1)), ("pass", "user", Some(1))]);
}

#[test]
fn notes_are_appended_retired_and_never_deleted() {
    let fx = Fx::new(&[open(5)]);
    for text in ["one", "two", "two"] {   // a repeat of the newest is not added
        fx.args(&["record", "5", "--note", text]).ok();
    }
    fx.args(&["record", "5", "--note-by", "queue", "--note", "two"]).ok();
    let notes = |fx: &Fx| fx.item(5)["notes"].as_array().unwrap().iter().map(|n| (n["author"].as_str().unwrap().to_string(),
        n["text"].as_str().unwrap().to_string(), n["superseded_by"].as_i64())).collect::<Vec<_>>();
    let row = |a: &str, t: &str, s: Option<i64>| (a.to_string(), t.to_string(), s);
    assert_eq!(notes(&fx), [row("session", "one", None), row("session", "two", None), row("queue", "two", None)]);
    fx.run("record 5 --supersede-note 1").ok();
    fx.run("record 5 --supersede-note 2 --note corrected").ok();
    fx.args(&["record", "5", "--note", ""]).ok();
    assert_eq!(notes(&fx), [row("session", "one", Some(0)), row("session", "two", Some(4)), row("queue", "two", Some(0)), row("session", "corrected", Some(0))]);
    let shown = fx.run("show 5").ok();
    assert!(shown.contains("one  (retired)") && shown.contains("two  (superseded by #4)") && shown.contains(" session test-ses: corrected"));
    assert!(fx.last_events(5).contains(&("note.retired".into(), json!("corrected"), json!("retired"))));
    assert!(fx.run("record 5 --clear-note").ok().contains("unchanged"));
}

#[test]
fn concurrent_writers_all_succeed_and_every_write_is_logged() {
    let fx = Fx::new(&[open(1)]);
    let all: Vec<_> = (0..20).map(|i| fx.command("main").args(["record", "1", "--no-usage", "--note", &format!("n{i}")]).stdout(Stdio::null()).spawn().unwrap()).collect();
    for mut p in all {
        assert!(p.wait().unwrap().success());
    }
    assert_eq!(fx.count("SELECT COUNT(*) FROM item_events WHERE field = 'note'"), 20);
    assert_eq!(fx.count("SELECT COUNT(*) FROM item_notes"), 20);
}

// ---------------------------------------------------------------- reads

#[test]
fn list_ranks_dependencies_first_by_the_best_priority_that_waits_on_them() {
    let p = |n: i64, priority: i64, deps: Value| item(n, "open", json!({"priority": priority, "depends_on": deps}));
    let fx = Fx::new(&[p(1, 1, json!([2, 7])), p(2, 5, json!([3])), p(3, 5, json!([])), p(4, 2, json!([])), p(5, 1, json!([])),
        item(6, "verifying", json!({"priority": 1, "depends_on": [4]})), item(7, "verified", json!({})), item(8, "parked", json!({"priority": 1}))]);
    let nums = |line: &str| fx.run(line).json().as_array().unwrap().iter().map(|r| r["num"].as_i64().unwrap()).collect::<Vec<_>>();
    assert_eq!(nums("list --json"), [3, 4, 5, 2, 1, 6]);
    assert_eq!(nums("list --json --reverse --limit 2"), [4, 3]);
    assert_eq!(nums("list --json --status verified,parked"), [8, 7]);
    let table = fx.run("list --brief").ok();
    assert!(table.contains("| 1 | 1 | open | #2 | item 1 | — |"), "{table}");
    assert!(fx.run("show 2").ok().contains("  waits on  : #3 (open)\n  blocks    : #1\n"));
}

#[test]
fn search_reaches_every_region() {
    let fx = Fx::new(&[item(10, "open", json!({"what": "Först | thing", "aliases": "old-name"})), item(17, "verified", json!({"delivered": "seventeen shipped"}))]);
    assert!(fx.run("search SEVENTEEN").ok().contains("| 17 |"));
    assert!(fx.args(&["search", "f(?=ö)"]).ok().contains("Först \\| thing"));
    assert!(fx.run("show old-name").ok().starts_with("# 10  [open]"));
    fx.run("search (").refused("bad regex");
}

#[test]
fn check_reports_a_broken_note_and_a_transit_nobody_holds() {
    let fx = Fx::new(&[open(1), item(2, "promoting", json!({}))]);
    fx.run("record 1 --note a").ok();
    fx.db().execute_batch("UPDATE item_notes SET superseded_by = 77").unwrap();
    let r = fx.run("check");
    assert_eq!(r.code, 1);
    assert!(r.out.contains("superseded_by #77 points nowhere") && r.out.contains("item 2: promoting with no live process"));
}

// ---------------------------------------------------------------- the whole master

#[test]
fn a_dump_imports_back_exactly_and_the_event_log_stays() {
    let lines = [open(1), item(2, "open", json!({"depends_on": [1]})), item(3, "verified", json!({"what": "quote \" tab \t é \u{1f600}"})),
        json!({"kind": "note", "id": 4, "num": 1, "at": "t", "session": "", "author": "human", "text": "n", "superseded_by": 0}),
        json!({"kind": "run", "num": 1, "phase": "run", "route": "sonnet", "started_at": "2026-01-01T00:00:00Z", "duration_s": 60, "source": "agent:a",
            "usd_api": 1.2297546000000001, "models": [{"model_id": "m", "output_tokens": 5, "usd_api": 0.00001}]}),
        json!({"kind": "rate", "key": "pro_usd_per_month", "value": 100.0, "note": "max"}),
        json!({"kind": "brief", "num": 1, "rev": 1, "created_at": "t", "source": "main", "body": "b"}), plan(1, "human", "expected"),
        json!({"kind": "vrun", "num": 1, "at": "t", "result": "pass", "runner": "auto", "plan_rev": 1, "evidence": "e"}),
        json!({"kind": "acceptance", "num": 1, "at": "t", "acceptance": "not-run", "source": "s"})];
    let fx = Fx::new(&lines);
    let dump = fx.run("dump").ok();
    assert!(dump.contains("\"usd_api\": 1.2297546000000001,") && dump.contains("\"usd_api\": 1e-05}]}") && dump.contains("\"value\": 100.0"));
    assert!(!dump.contains("weeks_per_month") && dump.contains("\\t é \u{1f600}"));
    let events = fx.count("SELECT COUNT(*) FROM item_events");
    fx.feed(&["import"], &dump).ok();
    assert_eq!(fx.run("dump").ok(), dump);
    assert_eq!(fx.count("SELECT COUNT(*) FROM item_events"), events);   // an equal master logs nothing
    fx.run("check").ok();
}

#[test]
fn import_refuses_a_bad_stream_and_keeps_the_master() {
    let fx = Fx::new(&[open(1)]);
    for (line, why) in [(json!({"num": 1, "lifecycle": "open", "what": "x", "depends_on": [9]}), "depends on #9"),
        (json!({"num": 1, "lifecycle": "open", "what": "x", "rank": 3}), "unknown field(s) rank"), (json!({"num": 1, "lifecycle": "ready", "what": "x"}), "lifecycle 'ready' not in"),
        (json!({"kind": "note", "id": 1, "num": 1}), "a note line is"), (json!({"kind": "acceptance", "num": 9, "at": "t", "acceptance": "pass", "source": ""}), "missing item #9"),
        (json!({"kind": "run", "num": 1, "phase": "run", "route": "sonnet", "started_at": "yesterday"}), "not ISO-8601")] {
        fx.import(&[open(1), open(3), line]).refused(why);
    }
    assert_eq!(fx.run("ids").ok(), "1\topen\tP3\n");
}

#[test]
fn restore_brings_a_backup_back_and_keeps_the_later_events() {
    let fx = Fx::new(&[open(1)]);
    fx.run("record 1 --note before").ok();
    let stamp = fx.run("backup --json").json()["stamp"].as_str().unwrap().to_string();
    fx.run("record 1 --note after").ok();
    fx.run(&format!("restore {stamp} --dry-run")).ok();
    assert_eq!(fx.item(1)["note"], "after");
    let saved = fx.run(&format!("restore items-{stamp}.sqlite --json")).json()["saved"].as_str().unwrap().to_string();
    assert_eq!(fx.item(1)["note"], "before");
    assert_eq!(fx.count("SELECT COUNT(*) FROM item_events WHERE field = 'note' AND after = 'after'"), 1);
    assert_eq!(fx.count(&format!("SELECT COUNT(*) FROM item_events WHERE verb = 'restore' AND before = '{saved}' AND after = '{stamp}'")), 1);
    fx.run("restore 20200101T000000Z").refused("no backup");
}

#[test]
fn the_backup_timer_runs_the_main_checkouts_tool() {
    let fx = Fx::new(&[open(1)]);
    fx.run("backup --install").ok();
    let unit = std::fs::read_to_string(fx.dir.join("units/wow-roadmap-backup.service")).unwrap();
    assert!(unit.contains(&format!("ExecStart={}/tools/roadmap/roadmap backup", fx.dir.join("main").display())), "{unit}");
}

#[test]
fn a_linked_worktree_writes_only_a_runs_own_facts() {
    let fx = Fx::new(&[open(1)]);
    let main = fx.dir.join("main");
    git(&main, &["init", "-q", "-b", "main"]);
    git(&main, &["add", "-A"]);
    git(&main, &["commit", "-q", "-m", "x"]);
    git(&main, &["worktree", "add", "-q", "../wt"]);
    let mut env = fx.env.clone();
    env.retain(|(k, _)| k != "RUNTIME_ROOT");   // both checkouts find the runtime dir beside the main one
    std::fs::rename(fx.dir.join("runtime"), fx.dir.join("wowmidnight-runtime")).unwrap();
    let fx = Fx { dir: fx.dir.clone(), env };
    let wt = |line: &str| fx.from("wt", &line.split_whitespace().collect::<Vec<_>>(), "");
    assert_eq!(wt("where").ok(), fx.run("where").ok());
    for line in ["record 1 --note x", "add --what x", "queue drop 1", "transit begin 1 --to integrating"] {
        wt(line).refused("through the main checkout");
    }
    wt("run acceptance 1 pass").ok();
    wt("run add 1 --route sonnet").ok();
    wt("show 1").ok();
    wt("add --what x --root fixture").refused("master not found");   // a master of its own is not gated
    fx.run("record 1 --note x").ok();
}

// ---------------------------------------------------------------- the work flow

#[test]
fn a_prompt_claims_an_open_item_once() {
    let fx = Fx::new(&[item(500, "open", json!({"what": "Fix   the thing — é"})), item(501, "integrated", json!({})), item(502, "verified", json!({}))]);
    assert_eq!(fx.prompt("fix the 500 timeout"), "");
    assert_eq!(fx.prompt("item 500 and #501"), "");
    assert_eq!(fx.prompt("item 502"), "");
    assert_eq!(fx.feed(&["prompt-context"], "not json").ok(), "");
    assert_eq!(fx.prompt("item 500?"), "[roadmap] item 500: lifecycle open; a prompt saying `work on 500` claims it (open -> in-progress)\n");
    assert!(fx.prompt("#501").contains("framework promotion promote --item 501"));
    let claim = fx.prompt("work on 500 and see #502");
    assert!(claim.is_ascii());
    let claim: Value = serde_json::from_str(&claim).unwrap();
    assert_eq!(claim["hookSpecificOutput"], json!({"hookEventName": "UserPromptSubmit",
        "additionalContext": "[roadmap] item 500: lifecycle open -> in-progress (claimed for this session)", "sessionTitle": "Item 500: Fix the thing — é"}));
    assert_eq!(fx.lifecycle(500), "in-progress");
    assert!(fx.prompt("working on #500").contains("(held - unless this session took it"));
    let same = json!({"prompt": "work on 500", "session_title": "Item 500: Fix the thing — é"}).to_string();
    assert!(fx.feed(&["prompt-context"], &same).ok().starts_with("[roadmap] item 500: lifecycle in-progress"));
}

#[test]
fn transit_holds_an_item_until_it_ends_or_its_process_dies() {
    let fx = Fx::new(&[item(1, "in-progress", json!({})), item(2, "in-progress", json!({"qualifier": "umbrella"})), open(3), plan(3, "auto", PLAN)]);
    let me = std::process::id();
    fx.run(&format!("transit begin 1,2 --to integrating --pid {me}")).ok();
    fx.run(&format!("transit begin 1 --to integrating --pid {me}")).refused("already integrating");
    fx.run("transit end 1 --fail").ok();
    assert_eq!((fx.lifecycle(1), fx.lifecycle(2)), ("in-progress".into(), "integrating".into()));
    fx.run("transit end 2 --ok --evidence rev").ok();
    let r = fx.item(2);   // an umbrella keeps its lifecycle
    assert!(r["lifecycle"] == "in-progress" && r["delivered"].as_str().unwrap().starts_with("integrated ") && r["delivered"].as_str().unwrap().ends_with(" (rev)"));
    fx.run(&format!("transit begin 1,3 --to promoting --pid {me}")).ok();
    fx.run("transit end 1,3 --ok").ok();
    assert_eq!((fx.lifecycle(1), fx.lifecycle(3)), ("verified".into(), "verifying".into()));
    fx.run("transit end 1 --ok").refused("no transit row for #1");

    let fx = Fx::new(&[item(1, "in-progress", json!({}))]);
    let mut gone = Command::new("true").spawn().unwrap();
    gone.wait().unwrap();
    fx.run(&format!("transit begin 1 --to promoting --pid {}", gone.id())).ok();
    let r = fx.run("list");
    assert!(r.err.contains("process gone") && r.ok().contains("in-progress"));
    assert_eq!(fx.count("SELECT COUNT(*) FROM item_transit"), 0);
}

#[test]
fn a_plan_is_checked_versioned_and_moves_a_delivered_item() {
    let fx = Fx::new(&[item(1, "delivered", json!({}))]);
    script(&fx.dir.join("main/tools/observe/observe"), "#!/bin/sh\ncase \"$*\" in *account*) echo \"ERROR 1146 (42S02): no table\"; exit 1;; esac\n");
    let set = |verdict: &str, body: &str| fx.args(&["vplan", "set", "1", "--verdict", verdict, "--file", &fx.file("plan.md", body)]);
    set("auto", "expected: ok").refused("has no command");
    set("auto", "look at `x`, expected 0").refused("no numbered steps");
    set("human", "look").refused("no \"expected\"");
    set("auto", PLAN).ok();
    assert_eq!(fx.lifecycle(1), "verifying");
    set("human", "expected: x").ok();
    assert_eq!(fx.lifecycle(1), "delivered");
    let r = set("auto", "1. `observe live db \"SELECT 1 FROM account\"`\nExpected: 0\n2. `observe live db \"DELETE FROM account\"`\nExpected: 0\n");
    assert_eq!(r.err.matches("warn: plan query").count(), 1, "{}", r.err);
    r.ok();
    assert_eq!(fx.count("SELECT MAX(rev) FROM item_verify_plans"), 3);
    assert!(fx.run("vplan show 1 --rev 1").ok().ends_with(PLAN));
}

#[test]
fn run_facts_are_rewritten_by_source_and_acceptance_is_appended() {
    let fx = Fx::new(&[open(1)]);
    fx.run("run add 1 --route sonnet --source agent:a --started 2026-01-01T01:00:00+01:00 --duration 90").ok();
    fx.run("run add 1 --route opus --source agent:a --started 2026-01-01T00:00:00Z --ended 2026-01-01T00:02:00Z --usd 1.5").ok();
    fx.run("run add 1 --route main").ok();
    let runs = fx.run("run list 1 --json").json();
    assert_eq!(runs.as_array().unwrap().len(), 2);
    assert_eq!((&runs[0]["route"], &runs[0]["duration_s"], &runs[0]["started_at"]), (&json!("opus"), &json!(120), &json!("2026-01-01T00:00:00Z")));
    fx.run("run add 1 --route deepseek").refused("invalid choice");
    assert_eq!(fx.run("run status 1 --json").json(), json!({"runs": 2, "last_acceptance": null}));
    fx.run("run acceptance 1 fail --source hook:1").ok();
    fx.run("run acceptance 1 pass").ok();
    let last = fx.run("run status 1 --json").json()["last_acceptance"].clone();
    assert_eq!((&last["acceptance"], &last["source"]), (&json!("pass"), &json!("manual")));
    assert_eq!(fx.count("SELECT COUNT(*) FROM item_acceptance"), 2);
    fx.run("run acceptance 9 pass").refused("no item 9");
    assert!(fx.run("cost 1").ok().contains("| 1 | 2 | 120 | 0 | 120 | 1.5 | 45 |"));
}

// ---------------------------------------------------------------- the merge queue

/// The two repositories a head can come from, and an integration guard that accepts.
fn with_repos(lines: &[Value]) -> Fx {
    let fx = Fx::new(lines);
    repo(&fx.dir.join("repo"));
    repo(&fx.dir.join("clone"));
    script(&fx.dir.join("guard"), "#!/bin/bash\necho \"${@: -1}\"\n");
    fx
}
fn commit_on(repo: &Path, branch: &str, file: &str) -> String {
    git(repo, &["checkout", "-q", "-b", branch, "main"]);
    script(&repo.join(file), "x\n");
    git(repo, &["add", "-A"]);
    git(repo, &["commit", "-q", "-m", branch]);
    let sha = git(repo, &["rev-parse", "HEAD"]);
    git(repo, &["checkout", "-q", "main"]);
    sha
}

#[test]
fn queue_add_approves_the_named_tip_once() {
    let fx = with_repos(&[item(1, "in-progress", json!({})), item(2, "in-progress", json!({})), item(3, "in-progress", json!({})),
        plan(1, "auto", PLAN), plan(2, "human", "expected"), plan(3, "auto", "- `true`\nExpected: 0")]);
    let r = fx.dir.join("repo");
    for b in ["tooling/i1", "work/i2", "work/i3"] {
        git(&r, &["branch", b]);
    }
    let sha = git(&r, &["rev-parse", "main"]);
    fx.run("queue add 1 --sha 0000000").refused("not the approved");
    fx.run("queue add 1 --branch nope").refused("does not exist");
    fx.run("queue add 2 --auto").refused("needs the latest vplan verdict to be auto");
    fx.run("queue add 3").refused("fails `vplan check`");
    fx.run(&format!("queue add 1 --kind tooling --sha {}", &sha[..10])).ok();
    let row = fx.run("queue status --json").json()[0].clone();
    assert_eq!((&row["state"], &row["kind"], &row["branch"], &row["sha"]), (&json!("queued"), &json!("repo"), &json!("tooling/i1"), &json!(sha)));
    fx.run("queue add 1").refused("already in the queue");
    fx.run("queue drop 1").ok();
    fx.run("queue drop 1").refused("no queued head");
    git(&fx.dir.join("clone"), &["branch", "slice/i2"]);
    fx.run("queue add 2").refused("--kind repo|slice");
    script(&fx.dir.join("guard"), "#!/bin/sh\necho 'guards: blocked by x' >&2\nexit 1\n");
    fx.run("queue add 2 --kind slice").refused("guards: blocked by x");
    assert_eq!(fx.count("SELECT COUNT(*) FROM item_queue"), 1);
}

#[test]
fn a_companion_branch_changes_only_the_configuration() {
    let fx = with_repos(&[item(1, "in-progress", json!({})), item(2, "in-progress", json!({})), item(3, "in-progress", json!({}))]);
    let r = fx.dir.join("repo");
    for n in 1..=3 {
        git(&fx.dir.join("clone"), &["branch", &format!("slice/i{n}")]);
    }
    let conf = commit_on(&r, "work/i1", "configs/worldserver.conf");
    commit_on(&r, "work/i2", "README.md");
    git(&r, &["branch", "work/i3"]);
    fx.run("queue add 1 --kind slice --conf-branch --conf-sha deadbeef").refused("not the approved");
    fx.run("queue add 1 --kind repo --conf-branch work/i1").refused("rides a slice head");
    fx.run("queue add 2 --kind slice --conf-branch").refused("outside configs/");
    fx.run("queue add 3 --kind slice --conf-branch").refused("changes nothing");
    fx.run(&format!("queue add 1 --kind slice --conf-branch --conf-sha {}", &conf[..10])).ok();
    let row = fx.run("queue status --json").json()[0].clone();
    assert_eq!((&row["conf_branch"], &row["conf_sha"]), (&json!("work/i1"), &json!(conf)));
}

#[test]
fn queue_wait_ends_with_the_rows_outcome() {
    let fx = with_repos(&[item(1, "in-progress", json!({}))]);
    git(&fx.dir.join("repo"), &["branch", "work/i1"]);
    fx.run("queue add 1").ok();
    let r = fx.run("queue wait 1 --poll 0");
    assert!(r.code == 1 && r.out.contains("daemon is not running"));
    let log = fx.file("q.log", "=== Re-standing ===\nwatch: FAILED - 1 line\n  Server.log: boom\nnoise\n");
    fx.args(&["queue", "set", "1", "--state", "failed", "--log", &log, "--note", "live watch failed"]).ok();
    let r = fx.run("queue wait 1 --poll 0");
    assert!(r.code == 1 && r.out.contains("item 1 failed - live watch failed\nwatch: FAILED - 1 line\n  Server.log: boom\n") && !r.out.contains("noise"));
    fx.run("queue set 1 --state landed").ok();
    fx.run("queue wait 1 --poll 0").ok();
}

#[test]
fn a_running_daemon_answers_queue_add() {
    use std::io::{BufRead, BufReader};
    use std::os::linux::net::SocketAddrExt;
    let mut fx = with_repos(&[item(1, "in-progress", json!({}))]);
    fx.env.retain(|(k, _)| k != "WOW_QUEUE_DIRECT");
    let name = &fx.env.iter().find(|(k, _)| k == "WOW_QUEUE_SOCKET").unwrap().1;
    let daemon = std::os::unix::net::UnixListener::bind_addr(&std::os::unix::net::SocketAddr::from_abstract_name(name).unwrap()).unwrap();
    let serve = std::thread::spawn(move || {
        let (mut s, _) = daemon.accept().unwrap();
        let mut line = String::new();
        BufReader::new(s.try_clone().unwrap()).read_line(&mut line).unwrap();
        s.write_all(b"{\"ok\": false, \"error\": \"item 1: no\"}\n").unwrap();
        serde_json::from_str::<Value>(&line).unwrap()
    });
    fx.run("queue add 1 --sha abc --conf-branch").refused("roadmap: item 1: no");
    assert_eq!(serve.join().unwrap(), json!({"op": "enqueue", "num": 1, "sha": "abc", "kind": null, "branch": null, "auto": false,
        "conf_branch": "work/i1", "conf_sha": null}));
}

// ---------------------------------------------------------------- handoff

#[test]
fn handoff_carries_the_branch_the_evidence_and_the_stage_files() {
    let fx = Fx::new(&[item(7, "in-progress", json!({"what": "the goal"}))]);
    fx.args(&["record", "7", "--note", "run on i7b used wave.stage"]).ok();
    let clone = fx.dir.join("main/trinitycore");
    repo(&clone);
    git(&clone, &["branch", "bots"]);
    git(&clone, &["checkout", "-q", "-b", "slice/i7b"]);
    script(&clone.join("docs/evidence/i7/README.md"), "# x\n## Next\nold\n## Next round\ndo this\n## Files\n");
    script(&clone.join("stages/wave.stage"), "x");
    git(&clone, &["add", "-A"]);
    git(&clone, &["commit", "-q", "-m", "the change"]);
    let text = fx.run("handoff 7 --slice i7b").ok();
    for want in ["the goal", "run on i7b used wave.stage", " the change\n", "- `docs/evidence/i7/README.md` (on slice/i7b", "\n## Next round\ndo this\n\n## Stage files",
        "- `wave.stage` (on slice/i7b: stages/wave.stage)"] {
        assert!(text.contains(want), "{want:?} not in {text}");
    }
    fx.run("handoff 7 --slice nope").refused("no branch slice/nope");
}
