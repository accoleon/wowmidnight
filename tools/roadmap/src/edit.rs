//! The writing commands on one item: add, done, record, verify, and the item notes. Each refuses a change that would add
//! a `check` finding before anything is written.
use crate::cli::Args;
use crate::db;
use crate::model::*;
use crate::util::*;
use crate::{Cx, die, flow, out, runs, say};
use rusqlite::{Connection, params};
use serde_json::{Value, json};

/// What a call's --note / --note-by / --supersede-note / --clear-note ask for.
struct NoteEdit {
    text: Option<String>,
    author: String,
    session: String,
    supersede: Vec<i64>,
    clear: bool,
}

impl NoteEdit {
    fn from(a: &Args) -> Res<NoteEdit> {
        let mut text = a.str("note").map(|t| t.trim().to_string());
        let mut clear = a.flag("clear-note");
        if text.as_deref() == Some("") {
            (text, clear) = (None, true);
        }
        if a.str("note-by").is_some() && text.is_none() {
            return die!("--note-by needs --note");
        }
        if text.as_ref().is_some_and(|t| t.contains('\n')) {
            return die!("--note must be a single line");
        }
        if clear && text.is_some() {
            return die!("--note and --clear-note are mutually exclusive");
        }
        let session = db::env_session();
        let author = a.str("note-by").unwrap_or(if session.is_empty() { "human" } else { "session" }).to_string();
        Ok(NoteEdit { text, author, session, supersede: parse_nums(a.str("supersede-note"), "--supersede-note")?, clear })
    }

    /// (whether the text becomes a new entry, the active entries to retire). A text equal to the newest active entry by
    /// the same author is not appended again, unless the call also retires entries.
    fn plan(&self, notes: &[Note]) -> (bool, Vec<i64>) {
        let retire = notes.iter().filter(|n| n.active() && (self.clear || self.supersede.contains(&n.id))).map(|n| n.id).collect();
        let repeat = !self.clear && self.supersede.is_empty()
            && notes.iter().rev().find(|n| n.active() && n.author == self.author).map(|n| &n.text) == self.text.as_ref();
        (self.text.is_some() && !repeat, retire)
    }

    /// Append and retire inside the caller's transaction; `rec` gets the notes as they are afterwards.
    fn apply(&self, con: &Connection, rec: &mut Item) -> Res<()> {
        let (append, retire) = self.plan(&db::notes(con, Some(rec.num))?);
        let mut new = 0;
        if append {
            con.execute("INSERT INTO item_notes (num, at, session, author, text) VALUES (?,?,?,?,?)",
                params![rec.num, now_ts(), self.session, self.author, self.text])?;
            new = con.last_insert_rowid();
        }
        for id in retire {
            con.execute("UPDATE item_notes SET superseded_by = ? WHERE id = ? AND superseded_by IS NULL", [new, id])?;
        }
        rec.notes = db::notes(con, Some(rec.num))?;
        Ok(())
    }
}

/// Name the items `rec` was the last unsettled dependency of.
fn say_unblocked(cx: &Cx, items: &[Item], i: usize) {
    if !items[i].is(SETTLED_LIFECYCLES) {
        return;
    }
    let ready: Vec<i64> = items[i].blocks.iter().copied().filter(|n| items.iter().any(|r| r.num == *n && r.waits.is_empty())).collect();
    if !ready.is_empty() {
        say!(cx, "now ready (no open dependency left): {}", hashes(&ready));
    }
}

fn single_line(fields: &[(&str, &str)]) -> Res<()> {
    match fields.iter().find(|(_, v)| v.contains('\n')) {
        Some((f, _)) => die!("--{f} must be a single line"),
        None => Ok(()),
    }
}

fn check_date(a: &Args) -> Res<()> {
    if a.str("date").is_some_and(|d| !is_date(d)) { die!("--date must be YYYY-MM-DD") } else { Ok(()) }
}

fn refuse_new_findings(before: &[String], items: &[Item], archives: &Archives) -> Res<()> {
    let new: Vec<String> = check_records(items, archives).0.into_iter().filter(|f| !before.contains(f)).collect();
    if new.is_empty() { Ok(()) } else { die!("refusing a master with new findings:\n  - {}", new.join("\n  - ")) }
}

pub fn add(cx: &Cx, a: &Args) -> Res<i32> {
    let con = db::writer(cx)?;
    let mut items = db::index(&con)?;
    let lifecycle = a.str("lifecycle").unwrap_or("open");
    if lifecycle == "waiting" {
        return die!("{WAITING_IS_DERIVED}");
    }
    let num = a.int("num").unwrap_or_else(|| items.iter().map(|r| r.num).max().unwrap_or(0) + 1);
    if items.iter().any(|r| r.num == num) {
        return die!("item {num} already exists; choose a free --num");
    }
    check_date(a)?;
    let get = |f: &str| a.str(f).unwrap_or("").trim().to_string();
    let rec = Item {
        num,
        qualifier: get("qualifier"),
        lifecycle: lifecycle.into(),
        priority: a.int("priority").unwrap_or(DEFAULT_PRIORITY),
        depends_on: parse_nums(a.str("depends-on"), "--depends-on")?,
        what: get("what"),
        delivered: get("evidence"),
        artifact: get("artifact"),
        pointer: a.text("pointer").unwrap_or("—").trim().into(),
        date: Some(a.text("date").map_or_else(today, String::from)),
        full: true,
        ..Item::default()
    };
    single_line(&[("qualifier", &rec.qualifier), ("what", &rec.what), ("delivered", &rec.delivered), ("artifact", &rec.artifact), ("pointer", &rec.pointer)])?;
    let note = NoteEdit::from(a)?;
    let archives = load_archives(&cx.root);
    let before = check_records(&items, &archives).0;
    items.push(rec);
    annotate(&mut items);
    refuse_new_findings(&before, &items, &archives)?;
    let rec = items.last_mut().unwrap();
    db::write(&con, cx, &[num], |con| {
        db::write_item(con, rec)?;
        if note.text.is_some() { note.apply(con, rec) } else { Ok(()) }
    })?;
    let waits = if rec.depends_on.is_empty() { String::new() } else { format!(" waits on {}", hashes(&rec.depends_on)) };
    say!(cx, "add: {num} [{lifecycle}] priority={}{waits} -> {MASTER_REL}", rec.priority);
    if cx.json {
        out!("{}", json_pretty(&json!({"ok": true, "item": rec.json(), "num": num, "region": rec.region()})));
    }
    Ok(OK)
}

/// Print what `check` finds after a write; the exit code.
fn report_findings(cx: &Cx, bad: &[String]) -> i32 {
    bad.iter().for_each(|f| say!(cx, "  finding: {f}"));
    if bad.is_empty() { OK } else { FINDINGS }
}

pub fn done(cx: &Cx, a: &Args) -> Res<i32> {
    let evidence = a.str("evidence").unwrap_or("").trim();
    if evidence.is_empty() {
        return die!("done requires --evidence (the verbatim excerpt of what shipped)");
    }
    let con = db::writer(cx)?;
    let mut items = db::full(&con)?;
    let i = resolve(&items, a.str("key").unwrap_or(""))?;
    let rec = &mut items[i];
    let num = rec.num;
    if rec.is(TERMINAL_LIFECYCLES) {
        return die!("{num} is already {}; nothing to do", rec.lifecycle);
    }
    check_date(a)?;
    let when = a.text("date").map_or_else(today, String::from);
    rec.lifecycle = db::delivery_lifecycle(&con, num)?.into();
    rec.delivered = evidence.into();
    if let Some(art) = a.text("artifact") {
        rec.artifact = art.trim().into();
    } else if rec.artifact.is_empty() {
        rec.artifact = "—".into();
    }
    if let Some(p) = a.text("pointer") {
        rec.pointer = p.into();
    }
    rec.date = Some(when.clone());
    let note = NoteEdit::from(a)?;
    db::write(&con, cx, &[num], |con| {
        db::write_item(con, rec)?;
        if note.text.is_some() { note.apply(con, rec) } else { rec.notes = db::notes(con, Some(num))?; Ok(()) }
    })?;
    annotate(&mut items);
    let rec = &items[i];
    say!(cx, "done: {num} -> {} ({when}); master written to {MASTER_REL}", rec.lifecycle);
    if rec.lifecycle == "verifying" {
        flow::say_verifying(cx, num);
    }
    say_unblocked(cx, &items, i);
    let bad = check_records(&items, &Archives::new()).0;
    if cx.json {
        out!("{}", json_pretty(&json!({"ok": bad.is_empty(), "item": rec.json(), "num": num, "region": rec.region(), "date": rec.date, "findings": bad})));
    }
    Ok(report_findings(cx, &bad))
}

/// The live confirmation, all or nothing. A pass -> verified; an agent's fail -> auto-verify-failed (shipped, a person
/// settles it); a person's fail -> open. Each item gets an item_verify_runs row.
pub fn verify(cx: &Cx, a: &Args) -> Res<i32> {
    let con = db::writer(cx)?;
    let mut items = db::full(&con)?;
    let mut picked: Vec<usize> = vec![];
    for key in &a.keys {
        let i = resolve(&items, key)?;
        if !picked.contains(&i) {
            picked.push(i);
        }
    }
    let bad: Vec<String> = picked.iter().map(|&i| &items[i]).filter(|r| !r.is(&["delivered", "verifying", "auto-verify-failed"]))
        .map(|r| format!("{} is {}", r.num, r.lifecycle)).collect();
    if !bad.is_empty() && !a.flag("force") {
        return die!("verify takes delivered/verifying/auto-verify-failed items only (--force for any): {}; nothing written", bad.join(", "));
    }
    let (auto, fail) = (a.flag("auto"), a.flag("fail"));
    let note = a.str("message").unwrap_or("").trim();
    if (auto || fail) && note.is_empty() {
        return die!("--auto/--fail need -m (the evidence lines, or what failed)");
    }
    let (when, runner) = (today(), if auto { "auto" } else { "user" });
    let stamp = format!("{} {when} ({runner}){}", if fail { "verify failed" } else { "verified" },
        if note.is_empty() { String::new() } else { format!(": {note}") });
    let to = match (fail, auto) {
        (false, _) => "verified",
        (true, true) => "auto-verify-failed",
        (true, false) => "open",
    };
    let nums: Vec<i64> = picked.iter().map(|&i| items[i].num).collect();
    db::write(&con, cx, &nums, |con| {
        for &i in &picked {
            let r = &mut items[i];
            let rev = db::latest_vplan(con, r.num)?.and_then(|p| int(&p, "rev"));
            r.lifecycle = to.into();
            r.delivered = join(&r.delivered, &stamp);
            db::write_item(con, r)?;
            con.execute("INSERT INTO item_verify_runs (num, at, result, runner, plan_rev, evidence) VALUES (?,?,?,?,?,?)",
                params![r.num, now_ts(), if fail { "fail" } else { "pass" }, runner, rev, note])?;
        }
        Ok(())
    })?;
    annotate(&mut items);
    for &i in &picked {
        let num = items[i].num;
        if !fail {
            runs::record_from_usage(cx, &con, num);
            runs::usage_consume(num);
        }
        say!(cx, "verify: {num} -> {to} ({when}, {runner}{})", if fail { ", failed" } else { "" });
        say_unblocked(cx, &items, i);
    }
    let bad = check_records(&items, &Archives::new()).0;
    flow::refresh_statusline(cx);
    if cx.json {
        out!("{}", json_pretty(&json!({"ok": bad.is_empty(), "nums": nums, "findings": bad})));
    }
    Ok(report_findings(cx, &bad))
}

/// Two evidence texts joined with "; ", an empty one left out.
pub fn join(old: &str, new: &str) -> String {
    let parts: Vec<&str> = [old.trim(), new.trim()].into_iter().filter(|s| !s.is_empty()).collect();
    parts.join("; ")
}

/// Change only the fields the call names. Every record also rewrites the item's usage segment (`--no-usage` opts out).
pub fn record(cx: &Cx, a: &Args) -> Res<i32> {
    let con = db::writer(cx)?;
    let mut items = db::index(&con)?;
    let i = resolve(&items, a.str("key").unwrap_or(""))?;
    db::fill(&con, &mut items, &[i])?;
    db::fill_notes(&con, &mut items, &[i])?;
    let num = items[i].num;
    let note = NoteEdit::from(a)?;
    let unknown: Vec<i64> = note.supersede.iter().copied().filter(|id| !items[i].notes.iter().any(|n| n.id == *id)).collect();
    if !unknown.is_empty() {
        return die!("item {num} has no note {} (`roadmap show {num}`)", hashes(&unknown));
    }
    let (append, retire) = note.plan(&items[i].notes);
    let note_effect = append || !retire.is_empty();
    let note_flags = a.str("note").is_some() || a.flag("clear-note") || a.text("supersede-note").is_some();
    let given = a.str("evidence").is_some() as u8 + a.str("append-evidence").is_some() as u8;
    if given > 1 {
        return die!("--evidence and --append-evidence are mutually exclusive");
    }
    if given > 0 && a.flag("clear-evidence") {
        return die!("--evidence/--append-evidence and --clear-evidence are mutually exclusive");
    }
    check_date(a)?;
    if a.str("lifecycle") == Some("waiting") {
        return die!("{WAITING_IS_DERIVED}");
    }

    let old = items[i].clone();
    let mut new = old.clone();
    let mut edits: Vec<&str> = vec![];
    if let Some(lc) = a.str("lifecycle") {
        new.lifecycle = if lc == "delivered" { db::delivery_lifecycle(&con, num)?.into() } else { lc.into() };
        edits.push("lifecycle");
    }
    if a.flag("clear-evidence") {
        new.delivered.clear();
        edits.push("delivered");
    } else if let Some(e) = a.str("evidence") {
        new.delivered = e.trim().into();
        edits.push("delivered");
    } else if let Some(e) = a.str("append-evidence") {
        new.delivered = join(&old.delivered, e);
        edits.push("delivered");
    }
    let mut texts = vec![("delivered", new.delivered.clone())];
    for (f, slot) in [("qualifier", &mut new.qualifier), ("aliases", &mut new.aliases), ("what", &mut new.what),
        ("artifact", &mut new.artifact), ("pointer", &mut new.pointer)] {
        if let Some(v) = a.str(f) {
            *slot = v.trim().into();
            texts.push((f, slot.clone()));
            edits.push(f);
        }
    }
    if let Some(d) = a.str("date") {
        new.date = Some(d.into());
        edits.push("date");
    }
    if let Some(p) = a.int("priority") {
        new.priority = p;
        edits.push("priority");
    }
    if a.str("depends-on").is_some() || a.str("no-depends-on").is_some() {
        let (more, less) = (parse_nums(a.str("depends-on"), "--depends-on")?, parse_nums(a.str("no-depends-on"), "--no-depends-on")?);
        new.depends_on.extend(more.into_iter().filter(|d| !old.depends_on.contains(d)));
        new.depends_on.retain(|d| !less.contains(d));
        edits.push("depends_on");
    }
    if edits.is_empty() && !note_flags {
        return die!("record needs at least one field flag (--lifecycle, --priority, --depends-on, --note, --evidence, …); see --help");
    }
    if edits.contains(&"delivered") {
        single_line(&[("delivered", &new.delivered)])?;
    }
    single_line(&texts[1..].iter().map(|(f, v)| (*f, v.as_str())).collect::<Vec<_>>())?;

    let (was, is) = (old.stored(), new.stored());
    let changes: Vec<&str> = edits.into_iter().filter(|f| was[*f] != is[*f]).collect();
    if changes.is_empty() && !note_effect {
        say!(cx, "record: {num} unchanged (nothing to write)");
        if cx.json {
            out!("{}", json_pretty(&json!({"ok": true, "record": old.json(), "changed": {}, "written": false})));
        }
        return Ok(OK);
    }
    let archives = load_archives(&cx.root);
    let before = check_records(&items, &archives).0;
    items[i] = new;
    refuse_new_findings(&before, &items, &archives)?;

    // The quota delta since `usage mark N start`: each record rewrites that mark's own segment, and the mark is consumed
    // only when the item lands.
    let usage = if a.flag("no-usage") { None } else { runs::usage_segment(cx, num) };
    if let Some((segment, tag)) = &usage {
        items[i].delivered = runs::with_segment(&items[i].delivered, segment, tag);
    }
    let rec = &mut items[i];
    db::write(&con, cx, &[num], |con| {
        db::write_item(con, rec)?;
        if note_flags { note.apply(con, rec) } else { Ok(()) }
    })?;
    annotate(&mut items);
    let rec = &items[i];
    if usage.is_some() {
        runs::record_from_usage(cx, &con, num);
        if rec.is(runs::USAGE_FINAL) {
            runs::usage_consume(num);
        }
    }
    let mut summary: Vec<String> = changes.iter().map(|f| match &is[*f] {
        Value::String(s) => format!("{f}={}", one_line(s, 40)),
        v => format!("{f}={}", json_line(v)),
    }).collect();
    if append {
        summary.push(format!("note={}", one_line(note.text.as_deref().unwrap_or(""), 40)));
    }
    if !retire.is_empty() {
        summary.push(format!("retired {}", hashes(&retire)));
    }
    say!(cx, "record: {num} <- {}\nmaster written to {}", summary.join(", "), cx.master().display());
    if changes.contains(&"lifecycle") {
        say_unblocked(cx, &items, i);
        if rec.lifecycle == "verifying" {
            flow::say_verifying(cx, num);
        }
    }
    if cx.json {
        let now = rec.stored();
        let mut changed: Row = changes.iter().map(|f| (f.to_string(), now[*f].clone())).collect();
        if note_effect {
            changed.insert("note".into(), rec.note().into());
        }
        out!("{}", json_pretty(&json!({"ok": true, "record": rec.json(), "changed": changed, "written": true})));
    }
    Ok(OK)
}
