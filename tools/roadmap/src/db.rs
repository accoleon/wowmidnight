//! The master: opening it, reading records, and the one write path that logs every changed field.
use crate::Cx;
use crate::die;
use crate::model::*;
use crate::util::*;
use rusqlite::types::ValueRef;
use rusqlite::{Connection, OpenFlags, Params, params};
use serde_json::Value;
use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::path::Path;
use std::time::Duration;

fn open(cx: &Cx, write: bool) -> Res<Connection> {
    let path = cx.master();
    if !path.exists() {
        return die!("master not found: {} (rebuild it with `roadmap import <file>`, or `roadmap restore <stamp>` from {})",
            path.display(), cx.backup_dir().display());
    }
    let con = raw(&path, write)?;
    let version: i64 = con.query_row("PRAGMA user_version", [], |r| r.get(0))?;
    if version != SCHEMA_VERSION {
        return die!("{MASTER_REL}: schema version {version}, expected {SCHEMA_VERSION} (rebuild it with `roadmap import <file>`; \
this version upgrades no older master)");
    }
    Ok(con)
}

/// A connection without the version gate. Writers wait up to 10 s for each other; the journal mode stays DELETE, because
/// concurrent writers rely on sqlite's file locking.
pub fn raw(path: &Path, write: bool) -> Res<Connection> {
    let flags = if write { OpenFlags::SQLITE_OPEN_READ_WRITE | OpenFlags::SQLITE_OPEN_CREATE } else {
        // read-write, so that a reader can roll back the journal a killed writer left
        OpenFlags::SQLITE_OPEN_READ_WRITE
    };
    let con = Connection::open_with_flags(path, flags | OpenFlags::SQLITE_OPEN_NO_MUTEX)?;
    con.busy_timeout(Duration::from_secs(10))?;
    con.pragma_update(None, "foreign_keys", true)?;
    con.pragma_update(None, "mmap_size", 268_435_456i64)?;
    Ok(con)
}

pub fn reader(cx: &Cx) -> Res<Connection> {
    open(cx, false)
}
pub fn writer(cx: &Cx) -> Res<Connection> {
    open(cx, true)
}

pub fn json_of(v: ValueRef) -> Value {
    match v {
        ValueRef::Null => Value::Null,
        ValueRef::Integer(i) => i.into(),
        ValueRef::Real(f) => serde_json::Number::from_f64(f).map_or(Value::Null, Value::Number),
        ValueRef::Text(t) | ValueRef::Blob(t) => String::from_utf8_lossy(t).into_owned().into(),
    }
}

pub fn sql_of(v: &Value) -> rusqlite::types::Value {
    use rusqlite::types::Value as S;
    match v {
        Value::Null => S::Null,
        Value::Bool(b) => S::Integer(*b as i64),
        Value::Number(n) => n.as_i64().map_or_else(|| S::Real(n.as_f64().unwrap_or(0.0)), S::Integer),
        Value::String(s) => S::Text(s.clone()),
        other => S::Text(json_line(other)),
    }
}

/// The rows of a query, each column under its name.
pub fn rows(con: &Connection, sql: &str, params: impl Params) -> Res<Vec<Row>> {
    let mut st = con.prepare(sql)?;
    let names: Vec<String> = st.column_names().into_iter().map(String::from).collect();
    let mut out = vec![];
    let mut it = st.query(params)?;
    while let Some(r) = it.next()? {
        let mut m = Row::with_capacity(names.len());
        for (i, n) in names.iter().enumerate() {
            m.insert(n.clone(), json_of(r.get_ref(i)?));
        }
        out.push(m);
    }
    Ok(out)
}

/// The rows of a query as the indented JSON list `json_pretty` prints, without building the values.
pub fn print_json(con: &Connection, sql: &str, params: impl Params) -> Res<()> {
    let mut st = con.prepare(sql)?;
    let names: Vec<String> = st.column_names().into_iter().map(|n| format!("    \"{n}\": ")).collect();
    let mut out = String::from("[");
    let mut it = st.query(params)?;
    let mut any = false;
    while let Some(r) = it.next()? {
        out.push_str(if any { ",\n  {\n" } else { "\n  {\n" });
        any = true;
        for (i, n) in names.iter().enumerate() {
            out.push_str(if i > 0 { ",\n" } else { "" });
            out.push_str(n);
            match r.get_ref(i)? {
                ValueRef::Text(t) if std::str::from_utf8(t).is_ok() => json_str(&mut out, std::str::from_utf8(t).unwrap(), false),
                v => out.push_str(&json_line(&json_of(v))),
            }
        }
        out.push_str("\n  }");
    }
    out.push_str(if any { "\n]" } else { "]" });
    write_out(&out, true);
    Ok(())
}

pub fn insert(con: &Connection, table: &str, fields: &[&str], row: &Row) -> Res<i64> {
    let marks = vec!["?"; fields.len()].join(",");
    con.prepare_cached(&format!("INSERT INTO {table} ({}) VALUES ({marks})", fields.join(",")))?
        .execute(rusqlite::params_from_iter(fields.iter().map(|f| sql_of(row.get(*f).unwrap_or(&Value::Null)))))?;
    Ok(con.last_insert_rowid())
}

// ---------------------------------------------------------------- records

/// Every record without its text columns: numbers, lifecycles, priorities, aliases, dependencies.
pub fn index(con: &Connection) -> Res<Vec<Item>> {
    // the lifecycle, priority and aliases lie before the long columns, so no overflow page is read
    let mut st = con.prepare("SELECT num, aliases, lifecycle, priority FROM items ORDER BY num")?;
    let items = st.query_map([], |r| Ok(Item { num: r.get(0)?, aliases: r.get(1)?, lifecycle: r.get(2)?, priority: r.get(3)?, ..Item::default() }))?
        .collect::<Result<Vec<_>, _>>()?;
    with_deps(con, items, "")
}

/// The records of `nums`, what they wait on and what waits on them.
pub fn neighbours(con: &Connection, num: i64) -> Res<Vec<Item>> {
    let near = format!("(SELECT {num} UNION SELECT depends_on FROM item_deps WHERE num = {num} UNION SELECT num FROM item_deps WHERE depends_on = {num})");
    let mut st = con.prepare(&format!("SELECT num, aliases, lifecycle, priority FROM items WHERE num IN {near} ORDER BY num"))?;
    let items = st.query_map([], |r| Ok(Item { num: r.get(0)?, aliases: r.get(1)?, lifecycle: r.get(2)?, priority: r.get(3)?, ..Item::default() }))?
        .collect::<Result<Vec<_>, _>>()?;
    with_deps(con, items, &format!(" WHERE num = {num} OR depends_on = {num}"))
}

fn with_deps(con: &Connection, mut items: Vec<Item>, filter: &str) -> Res<Vec<Item>> {
    let at: HashMap<i64, usize> = items.iter().enumerate().map(|(i, r)| (r.num, i)).collect();
    let mut st = con.prepare(&format!("SELECT num, depends_on FROM item_deps{filter} ORDER BY num, depends_on"))?;
    let mut it = st.query([])?;
    while let Some(r) = it.next()? {
        if let Some(&i) = at.get(&r.get(0)?) {
            items[i].depends_on.push(r.get(1)?);
        }
    }
    annotate(&mut items);
    Ok(items)
}

const TEXT_SQL: &str = "SELECT num, qualifier, what, delivered, artifact, pointer, date FROM items";

fn take_text(item: &mut Item, r: &rusqlite::Row) -> rusqlite::Result<()> {
    item.qualifier = r.get(1)?;
    item.what = r.get(2)?;
    item.delivered = r.get(3)?;
    item.artifact = r.get(4)?;
    item.pointer = r.get(5)?;
    item.date = r.get(6)?;
    item.full = true;
    Ok(())
}

/// Read the text columns of the picked records.
pub fn fill(con: &Connection, items: &mut [Item], picked: &[usize]) -> Res<()> {
    let mut st = con.prepare(&format!("{TEXT_SQL} WHERE num = ?"))?;
    for &i in picked {
        st.query_row([items[i].num], |r| take_text(&mut items[i], r))?;
    }
    Ok(())
}

/// Every record with its text (no notes).
pub fn full(con: &Connection) -> Res<Vec<Item>> {
    let mut items = index(con)?;
    let mut st = con.prepare(&format!("{TEXT_SQL} ORDER BY num"))?;
    let mut it = st.query([])?;
    let mut i = 0;
    while let Some(r) = it.next()? {
        take_text(&mut items[i], r)?;
        i += 1;
    }
    Ok(items)
}

pub fn notes(con: &Connection, num: Option<i64>) -> Res<Vec<Note>> {
    let filter = num.map_or(String::new(), |n| format!(" WHERE num = {n}"));
    let mut st = con.prepare(&format!("SELECT {} FROM item_notes{filter} ORDER BY id", NOTE_FIELDS.join(",")))?;
    let out = st.query_map([], |r| Ok(Note { id: r.get(0)?, num: r.get(1)?, at: r.get(2)?, session: r.get(3)?, author: r.get(4)?,
        text: r.get(5)?, superseded_by: r.get(6)? }))?.collect::<Result<_, _>>()?;
    Ok(out)
}

pub fn fill_notes(con: &Connection, items: &mut [Item], picked: &[usize]) -> Res<()> {
    for &i in picked {
        items[i].notes = notes(con, Some(items[i].num))?;
    }
    Ok(())
}

/// The one record a key names, with its text and notes, among its neighbours; -> (records, its place).
pub fn load_one(con: &Connection, key: &str) -> Res<(Vec<Item>, usize)> {
    let mut items = match key_num(key) {
        Some(n) => neighbours(con, n)?,
        None => vec![],
    };
    if matches(&items, key).is_empty() || !items.iter().any(|r| Some(r.num) == key_num(key)) {
        items = index(con)?;
    }
    let i = resolve(&items, key)?;
    fill(con, &mut items, &[i])?;
    fill_notes(con, &mut items, &[i])?;
    Ok((items, i))
}

pub fn require_item(con: &Connection, num: i64) -> Res<()> {
    if con.prepare("SELECT 1 FROM items WHERE num = ?")?.exists([num])? { Ok(()) } else { die!("no item {num}") }
}

pub fn latest_vplan(con: &Connection, num: i64) -> Res<Option<Row>> {
    Ok(rows(con, &format!("SELECT {} FROM item_verify_plans WHERE num = ? ORDER BY rev DESC LIMIT 1", VPLAN_FIELDS.join(",")), [num])?.pop())
}

/// What `delivered` means for the item: `verifying` when its latest plan is auto, `delivered` (awaiting the user) when it
/// is human, `verified` when there is no plan - nothing to check on live.
pub fn delivery_lifecycle(con: &Connection, num: i64) -> Res<&'static str> {
    Ok(match latest_vplan(con, num)? {
        None => "verified",
        Some(p) if text(&p, "verdict") == "auto" => "verifying",
        Some(_) => "delivered",
    })
}

// ---------------------------------------------------------------- writes and the event log

/// The tracked state of some items: every column, the newest brief and plan rev, the run and acceptance rows, the notes.
#[derive(Default)]
pub struct Snapshot {
    items: BTreeMap<i64, BTreeMap<String, Option<String>>>,
    dispatch: BTreeMap<i64, Vec<Option<String>>>,
    revs: [BTreeMap<i64, (i64, String)>; 2],
    runs: BTreeSet<(i64, i64, String)>,
    acceptance: BTreeSet<(i64, i64, String, String)>,
    notes: BTreeMap<i64, (i64, Option<i64>, String)>,
}

fn has_table(con: &Connection, name: &str) -> Res<bool> {
    Ok(con.prepare("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?")?.exists([name])?)
}

fn as_text(v: ValueRef) -> Option<String> {
    match json_of(v) {
        Value::Null => None,
        Value::String(s) => Some(s),
        other => Some(json_line(&other)),
    }
}

/// `scope` None = the whole master.
pub fn snapshot(con: &Connection, scope: Option<&[i64]>) -> Res<Snapshot> {
    let mut s = Snapshot::default();
    let within = scope.map_or("1".to_string(), |n| format!("num IN ({})", n.iter().map(i64::to_string).collect::<Vec<_>>().join(",")));
    if has_table(con, "items")? {
        let mut st = con.prepare(&format!("SELECT * FROM items WHERE {within}"))?;
        let names: Vec<String> = st.column_names().into_iter().map(String::from).collect();
        let mut it = st.query([])?;
        while let Some(r) = it.next()? {
            let mut m = BTreeMap::new();
            for (i, n) in names.iter().enumerate().skip(1) {
                m.insert(n.clone(), as_text(r.get_ref(i)?));
            }
            m.insert("depends_on".into(), Some(String::new()));
            s.items.insert(r.get(0)?, m);
        }
    }
    if has_table(con, "item_deps")? {
        let mut st = con.prepare(&format!("SELECT num, depends_on FROM item_deps WHERE {within} ORDER BY num, depends_on"))?;
        let mut it = st.query([])?;
        while let Some(r) = it.next()? {
            let dep: i64 = r.get(1)?;
            if let Some(Some(d)) = s.items.get_mut(&r.get(0)?).and_then(|m| m.get_mut("depends_on")) {
                *d = if d.is_empty() { dep.to_string() } else { format!("{d},{dep}") };
            }
        }
    }
    if has_table(con, "item_dispatch")? {
        for r in rows(con, &format!("SELECT * FROM item_dispatch WHERE {within}"), [])? {
            let vals = DISPATCH_FIELDS[1..].iter().map(|f| match r.get(*f) {
                None | Some(Value::Null) => None,
                Some(Value::String(t)) => Some(t.clone()),
                Some(v) => Some(json_line(v)),
            }).collect();
            s.dispatch.insert(int(&r, "num").unwrap_or(0), vals);
        }
    }
    for (i, table) in ["item_briefs", "item_verify_plans"].iter().enumerate() {
        if has_table(con, table)? {
            let mut st = con.prepare(&format!("SELECT num, rev, source FROM {table} WHERE {within} ORDER BY num, rev"))?;
            let mut it = st.query([])?;
            while let Some(r) = it.next()? {
                s.revs[i].insert(r.get(0)?, (r.get(1)?, r.get(2)?));   // the newest rev is written last
            }
        }
    }
    if has_table(con, "item_runs")? {
        let mut st = con.prepare(&format!("SELECT id, num, route FROM item_runs WHERE {within}"))?;
        s.runs = st.query_map([], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)))?.collect::<Result<_, _>>()?;
    }
    if has_table(con, "item_acceptance")? {
        let mut st = con.prepare(&format!("SELECT id, num, acceptance, source FROM item_acceptance WHERE {within}"))?;
        s.acceptance = st.query_map([], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?)))?.collect::<Result<_, _>>()?;
    }
    if has_table(con, "item_notes")? {
        let mut st = con.prepare(&format!("SELECT id, num, superseded_by, text FROM item_notes WHERE {within}"))?;
        s.notes = st.query_map([], |r| Ok((r.get(0)?, (r.get(1)?, r.get(2)?, r.get(3)?))))?.collect::<Result<_, _>>()?;
    }
    Ok(s)
}

type Change = (i64, String, Option<String>, Option<String>);

pub fn diff(before: &Snapshot, after: &Snapshot) -> Vec<Change> {
    let mut out: Vec<Change> = vec![];
    let nums: BTreeSet<i64> = before.items.keys().chain(after.items.keys()).copied().collect();
    let none = BTreeMap::new();
    for num in nums {
        let (b, a) = (before.items.get(&num), after.items.get(&num));
        let fields: BTreeSet<&String> = b.unwrap_or(&none).keys().chain(a.unwrap_or(&none).keys()).collect();
        for f in fields {
            let bv = b.and_then(|m| m.get(f).cloned().flatten());
            let av = a.and_then(|m| m.get(f).cloned().flatten());
            if bv != av && !(b.is_none() && av.as_deref().unwrap_or("").is_empty()) {
                out.push((num, f.clone(), bv, av));
            }
        }
    }
    let nums: BTreeSet<i64> = before.dispatch.keys().chain(after.dispatch.keys()).copied().collect();
    for num in nums {
        let b = before.dispatch.get(&num);
        let Some(a) = after.dispatch.get(&num) else {
            out.push((num, "dispatch.state".into(), b.and_then(|b| b[0].clone()), None));
            continue;
        };
        for (i, f) in DISPATCH_FIELDS[1..].iter().enumerate() {
            let bv = b.and_then(|b| b[i].clone());
            if bv != a[i] {
                out.push((num, format!("dispatch.{f}"), bv, a[i].clone()));
            }
        }
    }
    for (i, key) in ["brief", "vplan"].iter().enumerate() {
        for (num, a) in &after.revs[i] {
            let b = before.revs[i].get(num);
            if b != Some(a) {
                let show = |r: &(i64, String)| format!("rev {} ({})", r.0, r.1);
                out.push((*num, key.to_string(), b.map(show), Some(show(a))));
            }
        }
    }
    for (id, num, route) in after.runs.difference(&before.runs) {
        out.push((*num, "run".into(), None, Some(format!("run {id} ({route})"))));
    }
    for (_, num, acc, source) in after.acceptance.difference(&before.acceptance) {
        out.push((*num, "acceptance".into(), None, Some(format!("{acc} ({})", if source.is_empty() { "-" } else { source }))));
    }
    for (id, (num, sup, text)) in &after.notes {
        match before.notes.get(id) {
            None => out.push((*num, "note".into(), None, Some(text.clone()))),
            Some((_, old, _)) if old != sup => {
                let how = sup.filter(|s| *s != 0).map_or("retired".into(), |s| format!("superseded by #{s}"));
                out.push((*num, "note.retired".into(), Some(text.clone()), Some(how)));
            }
            _ => {}
        }
    }
    out
}

pub fn log_events(con: &Connection, cx: &Cx, changes: &[Change]) -> Res<()> {
    let (at, session) = (now_ts(), event_session());
    let mut st = con.prepare("INSERT INTO item_events (at, session, verb, item, field, before, after) VALUES (?,?,?,?,?,?,?)")?;
    for (num, field, b, a) in changes {
        st.execute(params![at, session, cx.verb, num, field, b, a])?;
    }
    Ok(())
}

/// The harness session id the environment carries, else "".
pub fn env_session() -> String {
    ["ROADMAP_SESSION", "CLAUDE_CODE_SESSION_ID", "CLAUDE_SESSION_ID", "PI_SESSION_ID"].iter().find_map(|n| env(n)).unwrap_or_default()
}

pub fn event_session() -> String {
    let s = env_session();
    if s.is_empty() { format!("pid:{}", std::os::unix::process::parent_id()) } else { s }
}

/// One IMMEDIATE transaction that changes the items `nums` and logs each changed field. The triggers move a waiting or
/// verifying item when one it waits on changes, so the log covers the direct dependents too.
pub fn write<T>(con: &Connection, cx: &Cx, nums: &[i64], body: impl FnOnce(&Connection) -> Res<T>) -> Res<T> {
    con.execute_batch("BEGIN IMMEDIATE")?;
    let run = || -> Res<T> {
        let mut scope: Vec<i64> = nums.to_vec();
        let mut st = con.prepare("SELECT num FROM item_deps WHERE depends_on = ?")?;
        for n in nums {
            scope.extend(st.query_map([n], |r| r.get::<_, i64>(0))?.collect::<Result<Vec<_>, _>>()?);
        }
        let before = snapshot(con, Some(&scope))?;
        let out = body(con)?;
        log_events(con, cx, &diff(&before, &snapshot(con, Some(&scope))?))?;
        con.execute_batch("COMMIT")?;
        Ok(out)
    };
    let out = run();
    if out.is_err() && !con.is_autocommit() {
        let _ = con.execute_batch("ROLLBACK");
    }
    out
}

/// Upsert one item row and its dependencies. Never REPLACE: it would cascade the dependencies away.
pub fn write_item(con: &Connection, r: &Item) -> Res<()> {
    con.prepare_cached("INSERT INTO items (num,qualifier,aliases,lifecycle,priority,what,delivered,artifact,pointer,date) VALUES (?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(num) DO UPDATE SET qualifier=excluded.qualifier, aliases=excluded.aliases, lifecycle=excluded.lifecycle,
        priority=excluded.priority, what=excluded.what, delivered=excluded.delivered, artifact=excluded.artifact,
        pointer=excluded.pointer, date=excluded.date")?
        .execute(params![r.num, r.qualifier, r.aliases, r.lifecycle, r.priority, r.what, r.delivered, r.artifact, r.pointer, r.date])?;
    con.prepare_cached("DELETE FROM item_deps WHERE num = ?")?.execute([r.num])?;
    for d in &r.depends_on {
        con.prepare_cached("INSERT INTO item_deps (num, depends_on) VALUES (?, ?)")?.execute([r.num, *d])?;
    }
    Ok(())
}

/// Move an item's lifecycle, only from one of `from` when given; whether the row changed.
pub fn set_lifecycle(con: &Connection, num: i64, to: &str, from: &[&str]) -> Res<bool> {
    let only = if from.is_empty() { String::new() } else { format!(" AND lifecycle IN ('{}')", from.join("','")) };
    Ok(con.execute(&format!("UPDATE items SET lifecycle=? WHERE num=?{only}"), params![to, num])? > 0)
}
