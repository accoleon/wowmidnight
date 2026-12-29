//! The master as a whole: canonical JSONL out and in, backups, restore.
use crate::cli::Args;
use crate::db::{self, rows};
use crate::model::*;
use crate::util::*;
use crate::{Cx, die, flow, out, runs, say};
use rusqlite::Connection;
use rusqlite::backup::{Backup, StepResult};
use serde_json::{Value, json};
use std::collections::{BTreeMap, BTreeSet, HashSet};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::Duration;

fn kind_line(kind: &str, fields: &[&str], r: &Row) -> String {
    let mut m = Row::new();
    m.insert("kind".into(), kind.into());
    m.extend(fields.iter().map(|f| (f.to_string(), r.get(*f).cloned().unwrap_or(Value::Null))));
    json_line(&Value::Object(m))
}

/// One record per line: the items by number, then the notes, runs, edited rates, briefs, dispatch rows, plans, attempts
/// and acceptance rows, each as `{"kind": …}`.
pub fn dump(cx: &Cx) -> Res<i32> {
    let con = db::reader(cx)?;
    for r in db::full(&con)? {
        out!("{}", json_line(&Value::Object(r.stored())));
    }
    let table = |kind: &str, table: &str, fields: &[&str], order: &str| -> Res<()> {
        for r in rows(&con, &format!("SELECT {} FROM {table} ORDER BY {order}", fields.join(",")), [])? {
            out!("{}", kind_line(kind, fields, &r));
        }
        Ok(())
    };
    table("note", "item_notes", NOTE_FIELDS, "id")?;
    let with_models: Vec<&str> = RUN_FIELDS.iter().copied().chain(["models"]).collect();
    for r in runs::read(&con, None)? {
        let split = r["models"].as_array().is_some_and(|m| !m.is_empty());
        out!("{}", kind_line("run", if split { &with_models } else { RUN_FIELDS }, &r));
    }
    for r in rows(&con, "SELECT key, value, note FROM cost_rates ORDER BY key", [])? {
        // `import` seeds the default rates, so only an edited one is written
        if !RATE_DEFAULTS.iter().any(|(k, v, n)| text(&r, "key") == *k && r["value"].as_f64() == Some(*v) && text(&r, "note") == *n) {
            out!("{}", kind_line("rate", &["key", "value", "note"], &r));
        }
    }
    table("brief", "item_briefs", BRIEF_FIELDS, "num, rev")?;
    table("dispatch", "item_dispatch", DISPATCH_FIELDS, "num")?;
    table("vplan", "item_verify_plans", VPLAN_FIELDS, "num, rev")?;
    table("vrun", "item_verify_runs", VRUN_FIELDS, "num, at, result, evidence, id")?;
    table("acceptance", "item_acceptance", ACCEPTANCE_FIELDS, "id")?;
    Ok(OK)
}

#[derive(Default)]
struct Stream {
    items: Vec<Item>,
    notes: Vec<Note>,
    /// Every other kind's rows, in stream order.
    kinds: BTreeMap<&'static str, Vec<Row>>,
}

/// (kind, its table, its fields, a closed field and its values).
type Kind = (&'static str, &'static str, &'static [&'static str], Option<(&'static str, &'static [&'static str])>);
const KINDS: &[Kind] = &[
    ("brief", "item_briefs", BRIEF_FIELDS, None),
    ("dispatch", "item_dispatch", DISPATCH_FIELDS, Some(("state", DISPATCH_STATES))),
    ("vplan", "item_verify_plans", VPLAN_FIELDS, Some(("verdict", VERDICTS))),
    ("vrun", "item_verify_runs", VRUN_FIELDS, Some(("result", VRUN_RESULTS))),
    ("acceptance", "item_acceptance", ACCEPTANCE_FIELDS, Some(("acceptance", ACCEPTANCES))),
    ("note", "item_notes", NOTE_FIELDS, Some(("author", NOTE_AUTHORS))),
];

fn parse_item(mut rec: Row, at: &str) -> Res<(Item, Option<String>)> {
    let legacy = rec.shift_remove("note").and_then(|n| n.as_str().map(|s| s.trim().to_string())).filter(|n| !n.is_empty());
    let extra: BTreeSet<&str> = rec.keys().map(String::as_str).filter(|k| !FIELDS.contains(k)).collect();
    if !extra.is_empty() {
        return die!("{at}: unknown field(s) {} (schema {SCHEMA_VERSION} fields: {})", extra.into_iter().collect::<Vec<_>>().join(", "), FIELDS.join(", "));
    }
    let Some(num) = int(&rec, "num") else {
        return die!("{at}: num {} must be a positive integer", json_line(rec.get("num").unwrap_or(&Value::Null)));
    };
    let deps = match rec.get("depends_on") {
        None | Some(Value::Null) => vec![],
        Some(v) => match v.as_array().and_then(|a| a.iter().map(Value::as_i64).collect::<Option<Vec<_>>>()) {
            Some(d) => d,
            None => return die!("{at}: item {num}: depends_on must be a list of item numbers"),
        },
    };
    let priority = match rec.get("priority") {
        None | Some(Value::Null) => DEFAULT_PRIORITY,
        Some(p) => match p.as_i64() {
            Some(p) => p,
            None => return die!("{at}: item {num}: priority {} not in 1..5", json_line(p)),
        },
    };
    let get = |f: &str| text(&rec, f).to_string();
    let item = Item { num, qualifier: get("qualifier"), aliases: get("aliases"), lifecycle: get("lifecycle"), priority, depends_on: deps,
        what: get("what"), delivered: get("delivered"), artifact: get("artifact"), pointer: get("pointer"),
        date: rec.get("date").and_then(Value::as_str).map(String::from), full: true, ..Item::default() };
    Ok((item, legacy))
}

fn parse_stream(body: &str, whence: &str) -> Res<Stream> {
    let mut s = Stream::default();
    for (n, line) in body.lines().enumerate().filter(|(_, l)| !l.trim().is_empty()) {
        let at = format!("{whence}:{}", n + 1);
        let mut rec = match serde_json::from_str::<Value>(line) {
            Ok(Value::Object(m)) => m,
            Ok(_) => return die!("{at}: not a JSON object"),
            Err(e) => return die!("{at}: not JSON ({e})"),
        };
        let Some(kind) = rec.shift_remove("kind").filter(|k| !k.is_null()) else {
            let (item, legacy) = parse_item(rec, &at)?;
            if let Some(text) = legacy {   // an older dump carries one note on the item line
                s.notes.push(Note { id: 0, num: item.num, at: String::new(), session: String::new(), author: "human".into(), text, superseded_by: None });
            }
            s.items.push(item);
            continue;
        };
        let kind = kind.as_str().unwrap_or("").to_string();
        let keys: BTreeSet<&str> = rec.keys().map(String::as_str).collect();
        match kind.as_str() {
            "run" => {
                let extra: Vec<&str> = keys.into_iter().filter(|k| !RUN_FIELDS.contains(k) && *k != "models").collect();
                if !extra.is_empty() {
                    return die!("{at}: unknown run field(s) {}", extra.join(", "));
                }
                s.kinds.entry("run").or_default().push(rec);
                continue;
            }
            "rate" => {
                if !rec.contains_key("key") || !rec.contains_key("value") || keys.iter().any(|k| !["key", "value", "note"].contains(k)) {
                    return die!("{at}: a rate line is {{key, value, note}}");
                }
                s.kinds.entry("rate").or_default().push(rec);
                continue;
            }
            _ => {}
        }
        let Some((kind, _, fields, closed)) = KINDS.iter().find(|k| k.0 == kind) else {
            return die!("{at}: unknown record kind {}", quoted(&kind));
        };
        if *kind == "dispatch" {
            rec.entry("effort").or_insert(Value::Null);
        }
        if rec.len() != fields.len() || fields.iter().any(|f| !rec.contains_key(*f)) {
            return die!("{at}: a {kind} line is {{{}}}", fields.join(", "));
        }
        if let Some((f, set)) = closed.filter(|(f, set)| !set.contains(&text(&rec, f))) {
            return die!("{at}: {kind} {f} {} not in {}", json_line(&rec[f]), set.join(", "));
        }
        if *kind == "note" {
            let get = |f: &str| text(&rec, f).to_string();
            s.notes.push(Note { id: int(&rec, "id").unwrap_or(0), num: int(&rec, "num").unwrap_or(0), at: get("at"), session: get("session"),
                author: get("author"), text: get("text"), superseded_by: int(&rec, "superseded_by") });
        } else {
            s.kinds.entry(kind).or_default().push(rec);
        }
    }
    s.items.sort_by_key(|r| r.num);
    Ok(s)
}

/// Rebuild the master from a dump. `item_events` and `item_queue` are never dropped: the import is one more logged write.
pub fn import(cx: &Cx, a: &Args) -> Res<i32> {
    let src = a.text("source").unwrap_or("-");
    let whence = if src == "-" { "<stdin>" } else { src };
    let mut s = parse_stream(&flow::body(src)?, whence)?;
    if s.items.is_empty() {
        return die!("{whence}: no records");
    }
    let known: HashSet<i64> = s.items.iter().map(|r| r.num).collect();
    let empty = vec![];
    let of = |k: &str| s.kinds.get(k).unwrap_or(&empty);
    let mut bad = check_records(&s.items, &load_archives(&cx.root)).0;
    of("run").iter().enumerate().for_each(|(i, r)| RunFacts::of(r).check(i + 1, &known, &mut bad));
    bad.extend(check_briefs(of("brief"), &known));
    bad.extend(check_notes(&s.notes, &known));
    for kind in ["dispatch", "vplan", "vrun", "acceptance"] {
        bad.extend(of(kind).iter().filter_map(|r| int(r, "num")).filter(|n| !known.contains(n)).map(|n| format!("{kind} row for missing item #{n}")));
    }
    if !bad.is_empty() {
        return die!("refusing to import a master with findings:\n  - {}", bad.join("\n  - "));
    }
    let count = |k: &str| of(k).len();
    let label = format!("import: {} record(s), {} note(s), {} run(s), {} rate(s), {} brief(s), {} dispatch row(s), {} plan(s), {} attempt(s), \
{} acceptance row(s) from {whence} -> {MASTER_REL}", s.items.len(), s.notes.len(), count("run"), count("rate"), count("brief"), count("dispatch"),
        count("vplan"), count("vrun"), count("acceptance"));
    if let Some(r) = s.kinds.get_mut("run") {
        r.sort_by_key(runs::sort_key);
    }
    let path = cx.master();
    if let Some(dir) = path.parent() {
        std::fs::create_dir_all(dir).map_err(|e| Fail::new(format!("cannot write {}: {e}", dir.display())))?;
    }
    let con = db::raw(&path, true)?;
    let version: i64 = con.query_row("PRAGMA user_version", [], |r| r.get(0))?;
    if version != 0 && version != SCHEMA_VERSION {
        return die!("{MASTER_REL}: schema version {version}, expected {SCHEMA_VERSION}; move that file away, then import");
    }
    con.execute_batch("BEGIN IMMEDIATE")?;
    // an error returns with the transaction open; closing the connection rolls it back
    let before = db::snapshot(&con, None)?;
    con.execute_batch(include_str!("schema.sql"))?;
    for r in &mut s.items {
        let deps = std::mem::take(&mut r.depends_on);   // every item first, so that no dependency names a later one
        db::write_item(&con, r)?;
        r.depends_on = deps;
    }
    for r in &s.items {
        for d in &r.depends_on {
            con.prepare_cached("INSERT INTO item_deps (num, depends_on) VALUES (?, ?)")?.execute([r.num, *d])?;
        }
    }
    s.notes.sort_by_key(|n| if n.id == 0 { i64::MAX } else { n.id });
    let mut top = 0;
    for n in &s.notes {
        top = if n.id == 0 { top + 1 } else { n.id };
        let at = if n.at.is_empty() { now_ts() } else { n.at.clone() };
        con.prepare_cached("INSERT INTO item_notes (id,num,at,session,author,text,superseded_by) VALUES (?,?,?,?,?,?,?)")?
            .execute(rusqlite::params![top, n.num, at, n.session, n.author, n.text, n.superseded_by])?;
    }
    for (kind, list) in &s.kinds {
        for r in list {
            match *kind {
                "run" => runs::insert(&con, r)?,
                "rate" => {
                    con.execute("INSERT OR REPLACE INTO cost_rates (key, value, note) VALUES (?, ?, ?)",
                        rusqlite::params![text(r, "key"), db::sql_of(&r["value"]), text(r, "note")])?;
                }
                _ => {
                    let (_, table, fields, _) = KINDS.iter().find(|k| k.0 == *kind).unwrap();
                    db::insert(&con, table, fields, r)?;
                }
            }
        }
    }
    db::log_events(&con, cx, &db::diff(&before, &db::snapshot(&con, None)?))?;
    con.execute_batch("COMMIT; VACUUM")?;
    say!(cx, "{label}");
    if cx.json {
        out!("{}", json_pretty(&json!({"ok": true, "records": s.items.len(), "master": MASTER_REL})));
    }
    Ok(OK)
}

// ---------------------------------------------------------------- backups

const HOURLY: usize = 48;
const DAILY: usize = 14;
const TIMER: &str = "wow-roadmap-backup.timer";
const UNITS: &[(&str, &str)] = &[
    ("wow-roadmap-backup.service", include_str!("../systemd/wow-roadmap-backup.service")),
    (TIMER, include_str!("../systemd/wow-roadmap-backup.timer")),
];

/// `items-YYYYmmddTHHMMSSZ.sqlite` -> its stamp.
fn stamp_of(name: &str) -> Option<&str> {
    let s = name.strip_prefix("items-")?.strip_suffix(".sqlite")?;
    let ok = s.len() == 16 && s.bytes().enumerate().all(|(i, b)| match i {
        8 => b == b'T',
        15 => b == b'Z',
        _ => b.is_ascii_digit(),
    });
    ok.then_some(s)
}

/// Newest first.
fn stamps(cx: &Cx) -> Vec<String> {
    let mut out: Vec<String> = std::fs::read_dir(cx.backup_dir()).into_iter().flatten().flatten()
        .filter_map(|e| stamp_of(e.file_name().to_str()?).map(String::from)).collect();
    out.sort_unstable_by(|a, b| b.cmp(a));
    out
}

fn backup_file(cx: &Cx, stamp: &str) -> PathBuf {
    cx.backup_dir().join(format!("items-{stamp}.sqlite"))
}

/// What a prune keeps of the stamps (newest first): the newest HOURLY, and the newest of each of the newest DAILY days.
fn keep(stamps: &[String]) -> BTreeSet<String> {
    let mut days: Vec<&str> = vec![];
    let mut out: BTreeSet<String> = stamps.iter().take(HOURLY).cloned().collect();
    for s in stamps {
        if !days.contains(&&s[..8]) && days.len() < DAILY {
            days.push(&s[..8]);
            out.insert(s.clone());
        }
    }
    out
}

/// sqlite's online backup: consistent while others write.
fn copy(src: &Path, dst: &Path) -> Res<()> {
    let from = Connection::open_with_flags(src, rusqlite::OpenFlags::SQLITE_OPEN_READ_ONLY)?;
    from.busy_timeout(Duration::from_secs(10))?;
    let mut to = Connection::open(dst)?;
    to.busy_timeout(Duration::from_secs(10))?;
    let job = Backup::new(&from, &mut to)?;
    let end = deadline(30);
    while job.step(-1)? != StepResult::Done {
        if std::time::Instant::now() >= end {
            return die!("{} stayed locked for 30 s", src.display());
        }
        sleep(0.05);
    }
    Ok(())
}

fn take(cx: &Cx) -> Res<String> {
    let src = cx.master();
    if !src.exists() {
        return die!("master not found: {}", src.display());
    }
    let io = |e: std::io::Error| Fail::new(format!("cannot write in {}: {e}", cx.backup_dir().display()));
    std::fs::create_dir_all(cx.backup_dir()).map_err(io)?;
    loop {
        let stamp = now_ts().replace(['-', ':'], "");
        let path = backup_file(cx, &stamp);
        if path.exists() {   // one backup a second
            sleep(0.2);
            continue;
        }
        let part = path.with_extension("sqlite.part");
        copy(&src, &part)?;
        std::fs::rename(&part, &path).map_err(io)?;
        return Ok(stamp);
    }
}

fn systemctl(args: &[&str]) -> Output {
    let cmd = words(&env("ROADMAP_SYSTEMCTL").unwrap_or_else(|| "systemctl".into()));
    run(Command::new(&cmd[0]).args(&cmd[1..]).arg("--user").args(args), None, Duration::from_secs(30))
        .unwrap_or(Output { code: 1, out: String::new(), err: "systemctl did not run".into() })
}

fn unit_dir() -> PathBuf {
    env("ROADMAP_SYSTEMD_USER_DIR").map_or_else(
        || env("XDG_CONFIG_HOME").map_or_else(|| PathBuf::from(home()).join(".config"), PathBuf::from).join("systemd/user"), PathBuf::from)
}

fn install(cx: &Cx) -> Res<()> {
    let dir = unit_dir();
    let io = |e: std::io::Error| Fail::new(format!("cannot write in {}: {e}", dir.display()));
    std::fs::create_dir_all(&dir).map_err(io)?;
    for (name, unit) in UNITS {
        let _ = std::fs::remove_file(dir.join(name));   // a link would be written through
        std::fs::write(dir.join(name), unit.replace("%h/wowmidnight", &cx.main_checkout().to_string_lossy())).map_err(io)?;
    }
    for step in [&["daemon-reload"][..], &["enable", "--now", TIMER]] {
        let p = systemctl(step);
        if p.code != 0 {
            return die!("systemctl --user {} failed: {}", step.join(" "), if p.err.is_empty() { p.out.trim() } else { p.err.trim() });
        }
    }
    say!(cx, "backup: timer installed ({TIMER}, hourly, Persistent=true; units in {})", dir.display());
    Ok(())
}

pub fn backup(cx: &Cx, a: &Args) -> Res<i32> {
    if a.flag("install") {
        install(cx)?;
        return Ok(OK);
    }
    if a.flag("uninstall") {
        systemctl(&["disable", "--now", TIMER]);
        for (name, _) in UNITS {
            let _ = std::fs::remove_file(unit_dir().join(name));
        }
        systemctl(&["daemon-reload"]);
        say!(cx, "backup: timer uninstalled");
        return Ok(OK);
    }
    if a.flag("status") {
        let all = stamps(cx);
        let active = systemctl(&["is-active", TIMER]).out.trim().to_string();
        let info = json!({"timer": if active.is_empty() { "unknown" } else { &active },
            "next": systemctl(&["show", TIMER, "-p", "NextElapseUSecRealtime", "--value"]).out.trim(),
            "dir": cx.backup_dir().to_string_lossy(), "backups": all.len(), "newest": all.first(), "oldest": all.last()});
        if cx.json {
            out!("{}", json_pretty(&info));
        } else {
            for (k, v) in info.as_object().unwrap() {
                out!("{k}: {}", match v { Value::Null => "-".into(), Value::String(s) if s.is_empty() => "-".into(), Value::String(s) => s.clone(), v => json_line(v) });
            }
        }
        return Ok(OK);
    }
    let stamp = if a.flag("prune-only") { None } else { Some(take(cx)?) };
    let all = stamps(cx);
    let kept = keep(&all);
    let gone: Vec<&String> = all.iter().filter(|s| !kept.contains(*s)).collect();
    for s in &gone {
        let _ = std::fs::remove_file(backup_file(cx, s));
    }
    if cx.json {
        out!("{}", json_pretty(&json!({"ok": true, "stamp": stamp, "kept": kept.iter().rev().collect::<Vec<_>>(), "pruned": gone,
            "dir": cx.backup_dir().to_string_lossy()})));
    } else {
        if let Some(s) = &stamp {
            out!("backup: {}", backup_file(cx, s).display());
        }
        out!("backup: {} kept, {} pruned ({HOURLY} hourly + {DAILY} daily)", kept.len(), gone.len());
    }
    Ok(OK)
}

/// Back up the current master, then restore a backup over it. The event log stays append-only: the events written after
/// that backup are carried over, plus one `restore` event.
pub fn restore(cx: &Cx, a: &Args) -> Res<i32> {
    let given = a.str("stamp").unwrap_or("");
    let stamp = stamp_of(given.rsplit('/').next().unwrap_or(given)).unwrap_or(given);
    let (from, path) = (backup_file(cx, stamp), cx.master());
    if !from.exists() {
        return die!("no backup {stamp} in {} (`roadmap backup --status`; newest: {})", cx.backup_dir().display(),
            stamps(cx).into_iter().take(3).collect::<Vec<_>>().join(", "));
    }
    let version: i64 = db::raw(&from, false)?.query_row("PRAGMA user_version", [], |r| r.get(0))?;
    if version != SCHEMA_VERSION {
        return die!("backup {stamp} has schema version {version}, expected {SCHEMA_VERSION}; this version upgrades no older master");
    }
    if a.flag("dry-run") {
        say!(cx, "restore (dry run): would save {} as a new backup, then restore {}", path.display(), from.display());
        return Ok(OK);
    }
    let saved = take(cx)?;
    copy(&from, &path)?;
    let con = db::raw(&path, true)?;
    con.execute("ATTACH ? AS saved", [backup_file(cx, &saved).to_string_lossy()])?;
    con.execute_batch("BEGIN IMMEDIATE")?;
    con.execute("INSERT INTO main.item_events SELECT * FROM saved.item_events WHERE id > (SELECT COALESCE(MAX(id), 0) FROM main.item_events)", [])?;
    con.execute("INSERT INTO main.item_events (at, session, verb, item, field, before, after) VALUES (?,?,'restore',NULL,'master',?,?)",
        rusqlite::params![now_ts(), db::event_session(), saved, stamp])?;
    con.execute_batch("COMMIT")?;
    say!(cx, "restore: saved the current master as {saved}; restored {stamp}");
    if cx.json {
        out!("{}", json_pretty(&json!({"ok": true, "saved": saved, "restored": stamp})));
    }
    Ok(OK)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_prune_keeps_48_and_the_newest_of_each_of_14_days() {
        // a backup every 5 hours for 40 days, newest first
        let all: Vec<String> = (0..192).map(|i| fmt_ts(1_770_000_000 - i * 5 * 3600).replace(['-', ':'], "")).collect();
        let kept = keep(&all);
        assert!(all[..48].iter().all(|s| kept.contains(s)));
        let days: BTreeSet<&str> = all.iter().map(|s| &s[..8]).collect();
        let newest: Vec<&String> = days.iter().rev().take(14).map(|d| all.iter().find(|s| s.starts_with(d)).unwrap()).collect();
        assert!(newest.iter().all(|s| kept.contains(*s)));
        assert!(kept.iter().all(|s| all[..48].contains(s) || newest.contains(&s)));
    }
}
