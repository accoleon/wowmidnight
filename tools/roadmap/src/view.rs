//! The reading commands and the table they print.
use crate::cli::Args;
use crate::db;
use crate::model::*;
use crate::util::*;
use crate::{Cx, die, flow, out, runs, say};
use rusqlite::Connection;
use serde_json::{Value, json};
use std::collections::{BTreeMap, HashSet};

/// (name, table header): one map serves the table, `--fields` and `--json`.
const COLUMNS: &[(&str, &str)] = &[("id", "#"), ("status", "status"), ("lifecycle", "lifecycle"), ("region", "region"), ("num", "num"),
    ("priority", "P"), ("depends_on", "waits on"), ("aliases", "aliases"), ("note", "note"), ("notes", "notes"),
    ("qualifier", "qualifier"), ("what", "what is left"), ("delivered", "delivered so far"), ("artifact", "artifact"), ("L", "L"),
    ("date", "date"), ("waits", "waits on")];
const COLUMN_ALIASES: &[(&str, &str)] = &[("#", "id"), ("pointer", "L"), ("ptr", "L"), ("P", "priority"), ("deps", "depends_on")];
const DEFAULT_COLUMNS: &[&str] = &["id", "priority", "status", "waits", "what", "delivered", "L"];
const BRIEF_COLUMNS: &[&str] = &["id", "priority", "status", "waits", "what", "L"];
const JSON_COLUMNS: &[&str] = &["num", "lifecycle", "priority", "depends_on", "region"];
const DEFAULT_WIDTH: i64 = 120;
/// `show` prints the newest notes and every active `decided:` note; `--full` prints every note.
const SHOW_NOTES: usize = 8;

fn header(col: &str) -> &'static str {
    COLUMNS.iter().find(|(n, _)| *n == col).map_or("", |(_, h)| h)
}

fn parse_columns(spec: &str, default: &[&'static str]) -> Res<Vec<&'static str>> {
    let mut names = vec![];
    for raw in spec.split(',').map(str::trim).filter(|s| !s.is_empty()) {
        let name = COLUMN_ALIASES.iter().find(|(a, _)| *a == raw).map_or(raw, |(_, n)| n);
        if name == "all" {
            return Ok(default.to_vec());
        }
        let Some((name, _)) = COLUMNS.iter().find(|(n, _)| *n == name) else {
            let list = |m: &[(&str, &str)]| m.iter().map(|(n, _)| *n).collect::<Vec<_>>().join(", ");
            return die!("unknown field {}; choose from {} (aliases: {})", quoted(raw), list(COLUMNS), list(COLUMN_ALIASES));
        };
        if !names.contains(name) {
            names.push(*name);
        }
    }
    Ok(if names.is_empty() { default.to_vec() } else { names })
}

fn value(r: &Item, col: &str) -> Value {
    match col {
        "id" => r.num.to_string().into(),
        "status" | "lifecycle" => r.lifecycle.as_str().into(),
        "region" => r.region().into(),
        "num" => r.num.into(),
        "priority" => r.priority.into(),
        "depends_on" => json!(r.depends_on),
        "aliases" => r.aliases.as_str().into(),
        "note" => r.note().into(),
        "notes" => r.notes.iter().map(Note::json).collect(),
        "qualifier" => r.qualifier.as_str().into(),
        "what" => r.what.as_str().into(),
        "delivered" => r.delivered.as_str().into(),
        "artifact" => r.artifact.as_str().into(),
        "L" => r.pointer.as_str().into(),
        "date" => r.date.as_deref().map_or(Value::Null, Value::from),
        _ => if r.region() == "done" { "".into() } else { num_runs(&r.waits).into() },
    }
}

fn cell(r: &Item, col: &str, width: usize) -> String {
    let text = match (col, value(r, col)) {
        ("notes", _) => r.notes.iter().map(Note::line).collect::<Vec<_>>().join(" | "),
        ("depends_on", _) => hashes(&r.depends_on),
        (_, Value::String(s)) => s,
        (_, Value::Null) => String::new(),
        (_, v) => json_line(&v),
    };
    if text.trim().is_empty() {
        "—".into()
    } else if width > 0 {
        cut(&text, width)
    } else {
        text
    }
}

pub fn escape(text: &str) -> String {
    text.replace('|', "\\|").replace('\n', " ").trim().to_string()
}

pub fn table_row(cells: impl Iterator<Item = String>) -> String {
    format!("| {} |", cells.collect::<Vec<_>>().join(" | "))
}

fn width(a: &Args, default: i64) -> Res<usize> {
    let w = if a.flag("full") { 0 } else { a.int("width").unwrap_or(default) };
    if w < 0 { die!("--width must be >= 0 (0 = no cap)") } else { Ok(w as usize) }
}

/// Read what the columns print and no more.
fn load_columns(con: &Connection, items: &mut [Item], picked: &[usize], cols: &[&str]) -> Res<()> {
    let has = |set: &[&str]| cols.iter().any(|c| set.contains(c));
    if has(&["qualifier", "what", "delivered", "artifact", "L", "date"]) && !picked.iter().all(|&i| items[i].full) {
        db::fill(con, items, picked)?;
    }
    if has(&["note", "notes"]) {
        db::fill_notes(con, items, picked)?;
    }
    Ok(())
}

fn emit_json(con: &Connection, items: &mut [Item], picked: &[usize], a: &Args, every_field: bool) -> Res<()> {
    let spec = a.str("fields").unwrap_or("").trim();
    let rows: Vec<Value> = if spec == "all" || (spec.is_empty() && every_field) {
        load_columns(con, items, picked, &["what", "notes"])?;
        picked.iter().map(|&i| items[i].json()).collect()
    } else {
        let cols = parse_columns(spec, JSON_COLUMNS)?;
        load_columns(con, items, picked, &cols)?;
        picked.iter().map(|&i| Value::Object(cols.iter().map(|c| (c.to_string(), value(&items[i], c))).collect())).collect()
    };
    out!("{}", json_pretty(&rows.into()));
    Ok(())
}

fn emit_table(cx: &Cx, con: &Connection, items: &mut [Item], picked: &[usize], a: &Args, label: &str) -> Res<()> {
    let spec = a.str("fields").unwrap_or("");
    let cols = if a.flag("brief") && spec.is_empty() { BRIEF_COLUMNS.to_vec() } else { parse_columns(spec, DEFAULT_COLUMNS)? };
    let width = width(a, DEFAULT_WIDTH)?;
    load_columns(con, items, picked, &cols)?;
    say!(cx, "{label}");
    say!(cx, "{}", table_row(cols.iter().map(|c| header(c).to_string())));
    say!(cx, "|{}|", vec!["---"; cols.len()].join("|"));
    for &i in picked {
        say!(cx, "{}", table_row(cols.iter().map(|c| escape(&cell(&items[i], c, width)))));
    }
    Ok(())
}

/// The row filter: --status, else --all, else `default`; then --part, the ranking and --limit.
fn select(items: &[Item], a: &Args, default: &[&str], keep: impl Fn(&Item) -> bool) -> Res<Vec<usize>> {
    let status: Option<Vec<&str>> = a.text("status").map(|s| s.split(',').map(str::trim).filter(|s| !s.is_empty()).collect());
    if let Some(bad) = status.iter().flatten().find(|s| !LIFECYCLES.contains(s)) {
        return die!("unknown lifecycle {}; choose from {}", quoted(bad), LIFECYCLES.join(", "));
    }
    if a.int("limit").is_some_and(|l| l < 0) {
        return die!("--limit must be >= 0");
    }
    let part = a.text("part").filter(|p| *p != "all");
    let mut picked: Vec<usize> = (0..items.len()).filter(|&i| {
        let r = &items[i];
        let wanted = match &status {
            Some(s) => r.is(s),
            None if a.flag("all") => r.region() != "done",
            None => r.is(default),
        };
        wanted && part.is_none_or(|p| r.region() == p) && keep(r)
    }).collect();
    sort_ranked(&mut picked, items);
    Ok(picked)
}

fn limit(picked: &mut Vec<usize>, a: &Args) {
    if let Some(l) = a.int("limit") {
        picked.truncate(l as usize);
    }
}

pub fn list(cx: &Cx, a: &Args) -> Res<i32> {
    let con = db::reader(cx)?;
    flow::transit_rows(cx, &con, true)?;   // a dead integrate/promote puts its items back before they are shown
    let mut items = db::index(&con)?;
    let mut picked = select(&items, a, ACTIVE_LIFECYCLES, |_| true)?;
    limit(&mut picked, a);
    if a.flag("reverse") {
        picked.reverse();
    }
    if cx.json {
        emit_json(&con, &mut items, &picked, a, false)?;
        return Ok(OK);
    }
    if picked.is_empty() {
        out!("(no items)");
        return Ok(OK);
    }
    let order = if a.flag("reverse") { "reversed: highest-ranked last" } else { "dependencies first (then priority)" };
    let label = format!("{} open item(s), {order} (lifecycle: open .. promoting unless overridden)", picked.len());
    emit_table(cx, &con, &mut items, &picked, a, &label)?;
    out!("\ndetail: `roadmap show <#>`   ·   vocabulary: docs/roadmap-format.md");
    Ok(OK)
}

pub fn search(cx: &Cx, a: &Args) -> Res<i32> {
    let con = db::reader(cx)?;
    let pattern = a.str("pattern").unwrap_or("");
    let rx = match fancy_regex::Regex::new(&format!("(?i){pattern}")) {
        Ok(rx) => rx,
        Err(e) => return die!("bad regex {}: {e}", quoted(pattern)),
    };
    let mut items = db::full(&con)?;
    let hit = |t: &str| rx.is_match(t).unwrap_or(false);
    // --limit cuts the ranked rows before the regex filters them
    let mut hits = select(&items, a, LIFECYCLES, |_| true)?;
    limit(&mut hits, a);
    hits.retain(|&i| {
        let r = &items[i];
        hit(&r.num.to_string()) || [&r.aliases, &r.qualifier, &r.what, &r.delivered, &r.artifact].into_iter().any(|t| hit(t))
    });
    if cx.json {
        emit_json(&con, &mut items, &hits, a, false)?;
        return Ok(OK);
    }
    let label = format!("{} match(es) for /{pattern}/", hits.len());
    if hits.is_empty() {
        out!("{label}\n(no items)");
        return Ok(OK);
    }
    emit_table(cx, &con, &mut items, &hits, a, &label)?;
    Ok(OK)
}

pub fn ids(cx: &Cx, a: &Args) -> Res<i32> {
    let items = db::index(&db::reader(cx)?)?;
    let mut picked = select(&items, a, LIFECYCLES, |_| true)?;
    limit(&mut picked, a);
    let recs = picked.iter().map(|&i| &items[i]);
    if cx.json {
        let rows: Vec<Value> = recs.map(|r| json!({"num": r.num, "lifecycle": r.lifecycle, "priority": r.priority})).collect();
        out!("{}", json_pretty(&rows.into()));
    } else {
        recs.for_each(|r| out!("{}\t{}\tP{}", r.num, r.lifecycle, r.priority));
    }
    Ok(OK)
}

pub fn show(cx: &Cx, a: &Args) -> Res<i32> {
    let con = db::reader(cx)?;
    let want = a.str("key").unwrap_or("").trim();
    let mut items = match key_num(want) {
        Some(n) => db::neighbours(&con, n)?,
        None => vec![],
    };
    if !items.iter().any(|r| Some(r.num) == key_num(want)) {
        items = db::index(&con)?;
    }
    let hits = matches(&items, want);
    if hits.is_empty() {
        return die!("no item matches {}", quoted(want));
    }
    if cx.json {
        emit_json(&con, &mut items, &hits, a, true)?;
        return Ok(OK);
    }
    let spec = a.str("fields").unwrap_or("").trim();
    let projected = if spec.is_empty() || spec == "all" { vec![] } else { parse_columns(spec, &[])? };
    let width = width(a, 0)?;
    db::fill(&con, &mut items, &hits)?;
    db::fill_notes(&con, &mut items, &hits)?;
    for r in hits.iter().map(|&i| &items[i]) {
        let n = r.num;
        out!("# {n}  [{}]  region={}  priority={}", r.lifecycle, r.region(), r.priority);
        if !projected.is_empty() {
            for c in &projected {
                out!("  {:<9} : {}", header(c), cell(r, c, width));
            }
            out!("");
            continue;
        }
        for (label, v) in [("qualifier", r.qualifier.as_str()), ("aliases  ", &r.aliases), ("date     ", r.date.as_deref().unwrap_or(""))] {
            if !v.is_empty() {
                out!("  {label} : {v}");
            }
        }
        if !r.depends_on.is_empty() {
            let deps = r.depends_on.iter().map(|d| {
                format!("#{d} ({})", items.iter().find(|x| x.num == *d).map_or("missing", |x| &x.lifecycle))
            });
            out!("  waits on  : {}", deps.collect::<Vec<_>>().join(", "));
        }
        if !r.blocks.is_empty() {
            out!("  blocks    : {}", hashes(&r.blocks));
        }
        if !r.notes.is_empty() {
            let recent = r.notes.len().saturating_sub(SHOW_NOTES);
            let shown: Vec<&Note> = r.notes.iter().enumerate()
                .filter(|(i, n)| a.flag("full") || *i >= recent || (n.active() && n.text.contains("decided:"))).map(|(_, n)| n).collect();
            out!("  notes     :");
            if shown.len() < r.notes.len() {
                out!("    ({} older notes hidden: `roadmap show {n} --full`)", r.notes.len() - shown.len());
            }
            shown.iter().for_each(|n| out!("    {}", n.line()));
        }
        out!("  what      : {}\n  delivered : {}\n  artifact  : {}", r.what, r.delivered, r.artifact);
        out!("  L         : {}{}", r.pointer, r.pointer_target().map_or(String::new(), |t| format!("  ({t})")));
        if let Some(cost) = runs::cost_summary(&con, n)? {
            out!("  cost      : {cost}   (`roadmap cost {n}`)");
        }
        out!("  verify    : {}\n", flow::vplan_summary(&con, n)?);
    }
    Ok(OK)
}

pub fn check(cx: &Cx, a: &Args) -> Res<i32> {
    let con = db::reader(cx)?;
    let items = db::full(&con)?;
    let known: HashSet<i64> = items.iter().map(|r| r.num).collect();
    let (mut bad, warn) = check_records(&items, &load_archives(&cx.root));
    let run = "SELECT num, phase, route, source, started_at, ended_at, duration_s FROM item_runs ORDER BY num, started_at, phase, source, id";
    let mut st = con.prepare(run)?;
    let mut it = st.query([])?;
    let mut nth = 0;
    while let Some(r) = it.next()? {
        nth += 1;
        let t = |i: usize| Ok::<_, Fail>(r.get_ref(i)?.as_str_or_null().ok().flatten().unwrap_or(""));
        RunFacts { num: r.get(0)?, phase: t(1)?, route: t(2)?, source: t(3)?, started_at: t(4)?, ended_at: t(5)?, duration_s: r.get(6)? }
            .check(nth, &known, &mut bad);
    }
    bad.extend(check_briefs(&db::rows(&con, "SELECT num, rev FROM item_briefs ORDER BY num, rev", [])?, &known));
    bad.extend(check_notes(&db::notes(&con, None)?, &known));
    let live: HashSet<i64> = flow::transit_rows(cx, &con, false)?.iter().filter(|t| flow::pid_alive(t)).filter_map(|t| int(t, "num")).collect();
    bad.extend(items.iter().filter(|r| r.is(TRANSIT_LIFECYCLES) && !live.contains(&r.num)).map(|r| {
        format!("item {}: {} with no live process holding it (`roadmap transit status` puts it back)", r.num, r.lifecycle)
    }));
    let code = if bad.is_empty() { OK } else { FINDINGS };
    if cx.json {
        out!("{}", json_pretty(&json!({"ok": bad.is_empty(), "records": items.len(), "path": cx.master().to_string_lossy(),
            "findings": bad, "warnings": warn})));
        return Ok(code);
    }
    if !bad.is_empty() {
        out!("{} finding(s):", bad.len());
        bad.iter().for_each(|f| out!("  - {f}"));
        return Ok(code);
    }
    if !a.flag("quiet") {
        warn.iter().take(5).for_each(|w| out!("warning: {w}"));
        if warn.len() > 5 {
            out!("warning: … and {} more (--json for the full list)", warn.len() - 5);
        }
    }
    out!("ok: {} record(s){}", items.len(), if warn.is_empty() { String::new() } else { format!(", {} warning(s)", warn.len()) });
    Ok(code)
}

pub fn next_id(cx: &Cx) -> Res<i32> {
    let top: Option<i64> = db::reader(cx)?.query_row("SELECT MAX(num) FROM items", [], |r| r.get(0))?;
    let next = top.unwrap_or(0) + 1;
    if cx.json {
        out!("{}", json_line(&json!({"next_id": next, "highest": top})));
    } else {
        out!("{next}");
    }
    Ok(OK)
}

pub fn stats(cx: &Cx) -> Res<i32> {
    let con = db::reader(cx)?;
    let mut st = con.prepare("SELECT lifecycle FROM items ORDER BY num")?;
    let all: Vec<Item> = st.query_map([], |r| Ok(Item { lifecycle: r.get(0)?, ..Item::default() }))?.collect::<Result<_, _>>()?;
    let (mut region, mut life) = (Row::new(), Row::new());   // in order of first sight
    for r in &all {
        for (m, k) in [(&mut region, r.region()), (&mut life, r.lifecycle.as_str())] {
            let n = m.get(k).and_then(Value::as_i64).unwrap_or(0) + 1;
            m.insert(k.into(), n.into());
        }
    }
    if cx.json {
        out!("{}", json_pretty(&json!({"records": all.len(), "by_region": region, "by_lifecycle": life})));
    } else {
        let line = |m: &Row| m.iter().collect::<BTreeMap<_, _>>().iter().map(|(k, v)| format!("{k}={v}")).collect::<Vec<_>>().join(", ");
        out!("records: {}\nby region   : {}\nby lifecycle: {}", all.len(), line(&region), line(&life));
    }
    Ok(OK)
}

pub fn log(cx: &Cx, a: &Args) -> Res<i32> {
    let con = db::reader(cx)?;
    let num = a.int("num").unwrap_or(0);
    let mut rows = db::rows(&con, &format!("SELECT {} FROM item_events WHERE item = ? ORDER BY id DESC", EVENT_FIELDS.join(",")), [num])?;
    if let Some(limit) = a.int("limit") {
        // a write = one invocation: the same at/session/verb
        let mut writes: Vec<[String; 3]> = vec![];
        let keep = rows.iter().take_while(|r| {
            let key = ["at", "session", "verb"].map(|k| text(r, k).to_string());
            let new = !writes.contains(&key);
            if new && writes.len() as i64 >= limit {
                return false;
            }
            if new {
                writes.push(key);
            }
            true
        }).count();
        rows.truncate(keep);
    }
    if cx.json {
        out!("{}", json_pretty(&json!(rows)));
        return Ok(OK);
    }
    if rows.is_empty() {
        out!("log: no events for item {num}");
    }
    let show = |v: &Value| v.as_str().map_or("∅".into(), |s| quoted(&one_line(s, 60)));
    for r in &rows {
        let verb = if text(r, "verb").is_empty() { "-" } else { text(r, "verb") };
        out!("{}  {verb}  {}  {}: {} -> {}", text(r, "at"), text(r, "session"), text(r, "field"), show(&r["before"]), show(&r["after"]));
    }
    Ok(OK)
}

/// (region, the headers of its five-cell rows).
const REGION_COLUMNS: &[(&str, [&str; 5])] = &[
    ("open", ["#", "status", "what is left", "delivered so far", "L"]),
    ("deferred", ["#", "status", "why it is not work", "delivered so far", "L"]),
    ("done", ["#", "status", "delivered (verbatim excerpt)", "artifact", "L"]),
];

/// The closed vocabulary as data; needs no master.
pub fn vocab(cx: &Cx) -> Res<i32> {
    let archives: Row = ARCHIVES.iter().map(|(k, v)| (k.to_string(), Value::from(*v))).collect();
    let columns: Row = REGION_COLUMNS.iter().map(|(k, v)| (k.to_string(), json!(v))).collect();
    if cx.json {
        out!("{}", json_pretty(&json!({
            "lifecycle": LIFECYCLES,
            "priority": {"values": [1, 2, 3, 4, 5], "highest": 1, "default": DEFAULT_PRIORITY, "order": "region, dependencies first, priority, num"},
            "region_map": {"open": OPEN_LIFECYCLES, "deferred": ["deferred"], "done": SETTLED_LIFECYCLES},
            "fields": FIELDS,
            "default_projection": DEFAULT_COLUMNS,
            "brief_projection": BRIEF_COLUMNS,
            "search_fields": SEARCH_FIELDS,
            "columns": columns,
            "pointer_archives": archives,
            "runs": {"phases": RUN_PHASES, "routes": RUN_ROUTES, "fields": RUN_FIELDS, "sources": "mark:<start>#<i>|agent:<agentId>|manual",
                "units": "usd_api = API-equivalent $ (a main segment's status-line cost delta; NULL on an agent row, whose $ is in its session's main segment)",
                "views": ["item_cost", "route_cost"]},
            "notes": {"table": "item_notes", "fields": NOTE_FIELDS, "authors": NOTE_AUTHORS,
                "write": "record N --note TEXT [--note-by human|session|queue] appends; --supersede-note ID[,ID] and --clear-note retire entries (no delete)",
                "read": "show N prints every entry; --json carries `notes` and `note` (the newest active text)"},
            "acceptance": {"table": "item_acceptance", "fields": ACCEPTANCE_FIELDS, "values": ACCEPTANCES,
                "write": "run acceptance N pass|fail|not-run [--source S] (append-only)",
                "read": "run status N: runs + last_acceptance (the newest row)"},
            "history_tables": {"item_briefs": BRIEF_FIELDS, "item_dispatch": DISPATCH_FIELDS,
                "note": "no longer written; `dump` prints their rows and `import` reads them back"},
            "transit": {"table": "item_transit", "fields": TRANSIT_FIELDS, "lifecycles": TRANSIT_LIFECYCLES, "transitions": LIFECYCLE_FLOW},
            "status_cell": "the lifecycle word alone; open dependencies are the `waits` column",
        })));
        return Ok(OK);
    }
    out!("roadmap vocabulary - the closed sets (docs/roadmap-format.md is the rationale)\n");
    out!("lifecycle (closed): {}\nwork flow         : {LIFECYCLE_FLOW}", LIFECYCLES.join(" | "));
    out!("region (derived)  : {} -> open; deferred -> deferred; {} -> done", OPEN_LIFECYCLES.join("|"), SETTLED_LIFECYCLES.join("|"));
    out!("priority          : 1..5, 1 = highest, default {DEFAULT_PRIORITY}; list order = region, dependencies first, priority, num");
    out!("depends_on        : item numbers this one waits on (item_deps); `#N` in the `waits` column until #N is verified/closed/gap (delivered still waits on the user's QA)\n");
    out!("records: {}   (+ notes, item_notes: {})", FIELDS.join(", "), NOTE_FIELDS.join(", "));
    out!("default projection: {}\nbrief projection  : {}\nsearch fields     : {}\n", DEFAULT_COLUMNS.join(", "), BRIEF_COLUMNS.join(", "), SEARCH_FIELDS.join(", "));
    out!("columns (fixed five-cell rows):");
    for (name, cols) in REGION_COLUMNS {
        out!("  {name:<8} | {} |", cols.join(" | "));
    }
    out!("\nruns (item_runs): {}\n  phase {}   route {}", RUN_FIELDS.join(", "), RUN_PHASES.join(" | "), RUN_ROUTES.join(" | "));
    out!("  usd_api = API-equivalent $ (a main segment's status-line cost delta); views item_cost, route_cost, agent_cost\n");
    out!("acceptance (item_acceptance): {}   acceptance {}   (run acceptance N …; run status N reads the newest)\n",
        ACCEPTANCE_FIELDS.join(", "), ACCEPTANCES.join(" | "));
    out!("history (no longer written; `dump` prints them): item_briefs, item_dispatch\n");
    out!("pointer: {}   — = no archived line", ARCHIVES.iter().map(|(k, v)| format!("{k}<n> = {v}")).collect::<Vec<_>>().join("   "));
    Ok(OK)
}
