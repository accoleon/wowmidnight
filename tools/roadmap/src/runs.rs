//! Run facts (item_runs, item_run_models), acceptance rows, the cost views, and what the usage tool measures.
use crate::cli::Args;
use crate::db::{self, rows};
use crate::model::*;
use crate::util::*;
use crate::view::{escape, table_row};
use crate::{Cx, die, out, say};
use rusqlite::{Connection, params};
use serde_json::{Value, json};
use std::path::PathBuf;
use std::process::Command;
use std::time::Duration;

/// A usage mark is consumed when the item reaches one of these.
pub const USAGE_FINAL: &[&str] = &["delivered", "verifying", "waiting", "auto-verify-failed", "verified", "closed"];
const COST_AGG: &str = "COALESCE(SUM(duration_s),0) AS total_s, SUM(usd_api) AS usd_api, CASE WHEN COALESCE(SUM(duration_s),0) > 0 \
THEN SUM(usd_api) / (SUM(duration_s) / 3600.0) END AS usd_api_per_hour";

pub fn sort_key(r: &Row) -> (i64, String, String, String) {
    (int(r, "num").unwrap_or(0), text(r, "started_at").into(), text(r, "phase").into(), text(r, "source").into())
}

/// The run rows with their per-model split under `models`.
pub fn read(con: &Connection, num: Option<i64>) -> Res<Vec<Row>> {
    let filter = num.map_or(String::new(), |n| format!(" WHERE num = {n}"));
    let mut runs = rows(con, &format!("SELECT id,{} FROM item_runs{filter} ORDER BY num, started_at, phase, source, id", RUN_FIELDS.join(",")), [])?;
    let mut models: std::collections::HashMap<i64, Vec<Value>> = Default::default();
    let split = format!("SELECT run_id,{} FROM item_run_models ORDER BY run_id, COALESCE(output_tokens,0) DESC, model_id", RUN_MODEL_FIELDS.join(","));
    for mut m in rows(con, &split, [])? {
        let id = m.shift_remove("run_id").and_then(|v| v.as_i64()).unwrap_or(0);
        models.entry(id).or_default().push(Value::Object(m));
    }
    for r in &mut runs {
        let id = r.shift_remove("id").and_then(|v| v.as_i64()).unwrap_or(0);
        r.insert("models".into(), models.remove(&id).unwrap_or_default().into());
    }
    Ok(runs)
}

fn number(v: Option<&Value>, name: &str, whole: bool) -> Res<Value> {
    let f = match v {
        None | Some(Value::Null) => return Ok(Value::Null),
        Some(Value::String(s)) if s.is_empty() => return Ok(Value::Null),
        Some(Value::Number(n)) => n.as_f64(),
        Some(Value::String(s)) => s.trim().parse().ok(),
        _ => None,
    };
    match f {
        None => die!("{name}: {} is not a number", json_line(v.unwrap())),
        Some(f) => Ok(if whole { json!(f as i64) } else { json!(f) }),
    }
}

/// A run's per-model split, the most output first; None leaves the stored split alone.
fn normalize_models(models: Option<&Value>) -> Res<Option<Vec<Row>>> {
    let list: Vec<Value> = match models {
        None | Some(Value::Null) => return Ok(None),
        Some(Value::Array(a)) => a.clone(),
        Some(Value::Object(m)) => m.iter().map(|(k, v)| {
            let mut row = v.as_object().cloned().unwrap_or_default();
            row.insert("model_id".into(), k.as_str().into());
            Value::Object(row)
        }).collect(),
        _ => return die!("run: models must be a list of {{model_id, input_tokens, ...}}"),
    };
    let mut out: Vec<Row> = vec![];
    for m in &list {
        let Some(m) = m.as_object().filter(|m| !text(m, "model_id").is_empty()) else {
            return die!("run: a models row needs a model_id ({})", json_line(m));
        };
        let mut row = Row::new();
        row.insert("model_id".into(), text(m, "model_id").into());
        for f in &RUN_MODEL_FIELDS[1..] {
            row.insert(f.to_string(), number(m.get(*f), f, *f != "usd_api")?);
        }
        out.push(row);
    }
    out.sort_by_key(|m| (-int(m, "output_tokens").unwrap_or(0), text(m, "model_id").to_string()));
    Ok(Some(out))
}

/// A run row with every field present and typed: UTC stamps, and the duration or the end derived when one is missing.
fn normalize(row: &Row) -> Res<Row> {
    let mut run: Row = RUN_FIELDS.iter().map(|f| (f.to_string(), row.get(*f).cloned().unwrap_or(Value::Null))).collect();
    if int(&run, "num").is_none_or(|n| n <= 0) {
        return die!("run: num {} is not an item number", json_line(&run["num"]));
    }
    for (f, set) in [("phase", RUN_PHASES), ("route", RUN_ROUTES)] {
        if !set.contains(&text(&run, f)) {
            return die!("run: {f} {} not in ({})", json_line(&run[f]), set.join(", "));
        }
    }
    let stamp = |f: &str| match text(row, f) {
        "" => Ok(None),
        t => parse_ts(t).map(Some).ok_or_else(|| Fail::new(format!("run: bad timestamp ({}); use ISO-8601, e.g. 2026-10-09T13:20:00Z", quoted(t)))),
    };
    let Some(started) = stamp("started_at")? else {
        return die!("run: bad timestamp (none); use ISO-8601, e.g. 2026-10-09T13:20:00Z");
    };
    let mut ended = stamp("ended_at")?;
    if ended.is_some_and(|e| e < started) {
        return die!("run: ended_at is before started_at");
    }
    run["duration_s"] = number(row.get("duration_s"), "duration", true)?;
    match (ended, int(&run, "duration_s")) {
        (Some(e), None) => run["duration_s"] = ((e - started) / 1_000_000).into(),
        (None, Some(d)) => ended = Some(started + d * 1_000_000),
        _ => {}
    }
    let sec = |us: i64| fmt_ts(us.div_euclid(1_000_000));
    run["started_at"] = sec(started).into();
    run["ended_at"] = ended.map_or(Value::Null, |e| sec(e).into());
    for f in ["tool_calls", "tokens", "cache_read", "cache_create", "denials"] {
        run[f] = number(row.get(f), f, true)?;
    }
    for f in ["usd_api", "pro_5h_pct", "pro_wk_pct"] {
        run[f] = number(row.get(f), f, false)?;
    }
    let models = normalize_models(row.get("models"))?;
    if let Some(first) = models.as_ref().and_then(|m| m.first()) {
        if text(&run, "model_id").is_empty() {
            run["model_id"] = first["model_id"].clone();
        }
        for f in ["cache_read", "cache_create"] {
            if run[f].is_null() {
                run[f] = models.iter().flatten().map(|m| int(m, f).unwrap_or(0)).sum::<i64>().into();
            }
        }
    }
    for f in ["model", "model_id", "agent", "source", "note"] {
        if run[f].is_null() {
            run[f] = "".into();
        }
    }
    run.insert("models".into(), models.map_or(Value::Null, |m| json!(m)));
    Ok(run)
}

fn write_models(con: &Connection, id: i64, models: &Value) -> Res<()> {
    let Some(models) = models.as_array() else { return Ok(()) };
    con.execute("DELETE FROM item_run_models WHERE run_id = ?", [id])?;
    let fields: Vec<&str> = ["run_id"].into_iter().chain(RUN_MODEL_FIELDS.iter().copied()).collect();
    for m in models.iter().filter_map(Value::as_object) {
        let mut m = m.clone();
        m.insert("run_id".into(), id.into());
        db::insert(con, "item_run_models", &fields, &m)?;
    }
    Ok(())
}

pub fn insert(con: &Connection, row: &Row) -> Res<()> {
    let run = normalize(row)?;
    let id = db::insert(con, "item_runs", RUN_FIELDS, &run)?;
    write_models(con, id, &run["models"])
}

/// Insert, or rewrite in place the row with the same (num, phase, source). A `manual` or missing source is always a new
/// fact. -> "inserted" | "updated".
fn upsert(con: &Connection, row: &Row) -> Res<&'static str> {
    let run = normalize(row)?;
    let source = text(&run, "source");
    if !source.is_empty() && source != "manual" {
        let hit = rows(con, "SELECT id FROM item_runs WHERE num=? AND phase=? AND source=?", params![int(&run, "num"), text(&run, "phase"), source])?;
        if let Some(id) = hit.first().and_then(|r| int(r, "id")) {
            let sets = RUN_FIELDS.iter().map(|f| format!("{f}=?")).collect::<Vec<_>>().join(",");
            let vals = RUN_FIELDS.iter().map(|f| db::sql_of(&run[*f])).chain([rusqlite::types::Value::Integer(id)]);
            con.execute(&format!("UPDATE item_runs SET {sets} WHERE id=?"), rusqlite::params_from_iter(vals))?;
            write_models(con, id, &run["models"])?;
            return Ok("updated");
        }
    }
    insert(con, &run)?;
    Ok("inserted")
}

fn cell(v: &Value) -> String {
    match v {
        Value::Null => "—".into(),
        Value::String(s) => s.clone(),
        Value::Number(n) if n.is_f64() => short_float(n.as_f64().unwrap_or(0.0)),
        v => json_line(v),
    }
}

/// Four decimals at most, six significant digits, no trailing zeros.
fn short_float(f: f64) -> String {
    let f: f64 = format!("{f:.4}").parse().unwrap_or(f);
    if f == 0.0 {
        return "0".into();
    }
    let sci = format!("{f:.5e}");
    let (mantissa, exp) = sci.split_once('e').unwrap_or((&sci, "0"));
    let exp: i32 = exp.parse().unwrap_or(0);
    let trim = |s: &str| if s.contains('.') { s.trim_end_matches('0').trim_end_matches('.').to_string() } else { s.to_string() };
    if !(-4..6).contains(&exp) {
        return format!("{}e{}{:02}", trim(mantissa), if exp < 0 { '-' } else { '+' }, exp.abs());
    }
    trim(&format!("{f:.*}", (5 - exp).max(0) as usize))
}

fn print_rows(rows: &[Row], cols: &[&str]) {
    out!("{}\n|{}|", table_row(cols.iter().map(|c| c.to_string())), vec!["---"; cols.len()].join("|"));
    for r in rows {
        out!("{}", table_row(cols.iter().map(|c| escape(&cell(r.get(*c).unwrap_or(&Value::Null))))));
    }
}

fn duration(s: i64) -> String {
    let (h, m) = (s / 3600, s % 3600 / 60);
    if h > 0 { format!("{h}h{m:02}m") } else { format!("{m}m{:02}s", s % 60) }
}

/// The one-line cost of an item for `show`; None when it has no runs.
pub fn cost_summary(con: &Connection, num: i64) -> Res<Option<String>> {
    let (runs, total, usd): (i64, i64, Option<f64>) = con.query_row(
        "SELECT COUNT(*), COALESCE(SUM(duration_s),0), SUM(usd_api) FROM item_runs WHERE num = ?", [num], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)))?;
    let usd = usd.map_or(String::new(), |u| format!(", ${u:.2} api-equiv"));
    Ok((runs > 0).then(|| format!("{runs} run(s), {}{usd}", duration(total))))
}

pub fn add(cx: &Cx, a: &Args) -> Res<i32> {
    let num = a.int("num").unwrap_or(0);
    let models: Value = match a.text("models").map(serde_json::from_str) {
        None => Value::Null,
        Some(Ok(v)) => v,
        Some(Err(e)) => return die!("run: --models is not JSON ({e})"),
    };
    let row = json!({"num": num, "phase": a.str("phase").unwrap_or("run"), "route": a.str("route"), "model": a.str("model"),
        "agent": a.str("agent"), "model_id": a.str("model-id"), "started_at": a.text("started").map_or_else(now_ts, String::from),
        "ended_at": a.str("ended"), "duration_s": a.int("duration"), "tool_calls": a.int("calls"), "tokens": a.int("tokens"),
        "cache_read": a.int("cache-read"), "cache_create": a.int("cache-create"), "usd_api": a.float("usd"),
        "pro_5h_pct": a.float("pro-5h"), "pro_wk_pct": a.float("pro-wk"), "denials": a.int("denials"),
        "source": a.text("source").unwrap_or("manual"), "note": a.str("note"), "models": models});
    let con = db::writer(cx)?;
    db::require_item(&con, num)?;
    let run = normalize(row.as_object().unwrap())?;
    let how = db::write(&con, cx, &[num], |con| upsert(con, &run))?;
    let dash = |s: &str| if s.is_empty() { "-".to_string() } else { s.to_string() };
    let model = if text(&run, "model_id").is_empty() { text(&run, "model") } else { text(&run, "model_id") };
    say!(cx, "run: item {num} {} {} {} {} {how} ({}, {} s, usd {})", text(&run, "phase"), text(&run, "route"), dash(text(&run, "agent")),
        dash(model), text(&run, "started_at"), cell(&run["duration_s"]), cell(&run["usd_api"]));
    if cx.json {
        out!("{}", json_pretty(&json!({"ok": true, "run": run, "result": how})));
    }
    Ok(OK)
}

pub fn list(cx: &Cx, a: &Args) -> Res<i32> {
    let mut runs = read(&db::reader(cx)?, a.int("num"))?;
    if cx.json {
        out!("{}", json_pretty(&json!(runs)));
        return Ok(OK);
    }
    if runs.is_empty() {
        out!("(no runs)");
        return Ok(OK);
    }
    for r in &mut runs {
        let d = int(r, "duration_s").map_or(Value::Null, |s| duration(s).into());
        r.insert("duration".into(), d);
    }
    print_rows(&runs, &["num", "phase", "route", "agent", "model_id", "started_at", "duration", "tool_calls", "cache_read", "usd_api",
        "pro_5h_pct", "pro_wk_pct", "denials", "source", "note"]);
    Ok(OK)
}

/// The item's run count and its newest acceptance row.
pub fn status(cx: &Cx, a: &Args) -> Res<i32> {
    let con = db::reader(cx)?;
    let num = a.int("num").unwrap_or(0);
    db::require_item(&con, num)?;
    let runs: i64 = con.query_row("SELECT COUNT(*) FROM item_runs WHERE num = ? AND phase = 'run'", [num], |r| r.get(0))?;
    let last = rows(&con, &format!("SELECT {} FROM item_acceptance WHERE num = ? ORDER BY id DESC LIMIT 1", ACCEPTANCE_FIELDS.join(",")), [num])?.pop();
    if cx.json {
        out!("{}", json_pretty(&json!({"runs": runs, "last_acceptance": last})));
        return Ok(OK);
    }
    let last = last.map_or("none".into(), |r| {
        let source = if text(&r, "source").is_empty() { "-" } else { text(&r, "source") };
        format!("{} ({}, {source})", text(&r, "acceptance"), text(&r, "at"))
    });
    out!("runs: {runs}\nlast_acceptance: {last}");
    Ok(OK)
}

pub fn acceptance(cx: &Cx, a: &Args) -> Res<i32> {
    let con = db::writer(cx)?;
    let num = a.int("num").unwrap_or(0);
    db::require_item(&con, num)?;
    let row = json!({"num": num, "at": now_ts(), "acceptance": a.str("acceptance"), "source": a.text("source").unwrap_or("manual")});
    let row = row.as_object().unwrap();
    db::write(&con, cx, &[num], |con| db::insert(con, "item_acceptance", ACCEPTANCE_FIELDS, row))?;
    say!(cx, "acceptance: item {num} {} ({}, {})", text(row, "acceptance"), text(row, "source"), text(row, "at"));
    if cx.json {
        out!("{}", json_pretty(&json!({"ok": true, "row": row})));
    }
    Ok(OK)
}

pub fn cost(cx: &Cx, a: &Args) -> Res<i32> {
    let con = db::reader(cx)?;
    let filter = a.int("num").map_or(String::new(), |n| format!(" WHERE num = {n}"));
    let by = |keys: &str| format!("SELECT {keys}, COUNT(*) AS runs, {COST_AGG} FROM item_runs{filter} GROUP BY {keys} ORDER BY {keys}");
    let (sql, cols): (String, &[&str]) = if a.flag("by-model") {
        (format!("SELECT m.model_id, r.agent, r.phase, COUNT(*) AS runs, SUM(m.input_tokens) AS input_tokens, SUM(m.output_tokens) AS output_tokens, \
SUM(m.cache_read) AS cache_read, SUM(m.cache_create) AS cache_create, SUM(m.usd_api) AS usd_api FROM item_run_models m JOIN item_runs r \
ON r.id = m.run_id{} GROUP BY 1, 2, 3 ORDER BY 1, 2, 3", filter.replace("num", "r.num")),
            &["model_id", "agent", "phase", "runs", "input_tokens", "output_tokens", "cache_read", "cache_create", "usd_api"])
    } else if a.flag("by-agent") {
        (by("agent, model, phase"), &["agent", "model", "phase", "runs", "total_s", "usd_api", "usd_api_per_hour"])
    } else if a.flag("by-route") {
        (by("route, phase"), &["route", "phase", "runs", "total_s", "usd_api", "usd_api_per_hour"])
    } else {
        (format!("SELECT * FROM item_cost{filter} ORDER BY num"), &["num", "runs", "run_s", "orch_s", "total_s", "usd_api", "usd_api_per_hour"])
    };
    let rows = rows(&con, &sql, [])?;
    if cx.json {
        out!("{}", json_pretty(&json!(rows)));
    } else if rows.is_empty() {
        out!("(no runs)");
    } else {
        print_rows(&rows, cols);
    }
    Ok(OK)
}

// ---------------------------------------------------------------- the usage tool

fn usage_tool(cx: &Cx, args: &[&str], input: Option<&str>, timeout: u64) -> Option<Output> {
    let tool = cx.tool_root.join("tools/usage/usage");
    if !tool.exists() {
        return None;
    }
    run(Command::new("python3").arg(tool).args(args), input, Duration::from_secs(timeout))
}

fn mark_path(num: i64) -> PathBuf {
    env("WOW_STATE_DIR").map_or_else(|| PathBuf::from(home()).join(".cache/wowmidnight"), PathBuf::from).join(format!("usage-marks/{num}.json"))
}

pub fn usage_consume(num: i64) {
    let _ = std::fs::remove_file(mark_path(num));
}

/// (the quota segment since the item's start mark, its tag). Without a mark one is opened at this session's first prompt
/// naming the item; None when there is still none.
pub fn usage_segment(cx: &Cx, num: i64) -> Option<(String, String)> {
    let path = mark_path(num);
    if !path.exists() {
        usage_tool(cx, &["mark", &num.to_string(), "start", "--from-transcript"], None, 30);
    }
    let mark: Value = serde_json::from_str(&std::fs::read_to_string(path).ok()?).ok()?;
    let ts = mark.get("ts")?.as_f64()? as i64;
    let p = usage_tool(cx, &["delta", &num.to_string()], None, 30).filter(|p| p.code == 0)?;
    let line = p.out.trim().lines().next()?.to_string();
    let tag = format!("[mark {}]", local_minute(ts));
    Some((format!("{line} {tag}"), tag))
}

/// `delivered` with the segment that ends in `tag` replaced, or `segment` appended.
pub fn with_segment(delivered: &str, segment: &str, tag: &str) -> String {
    let mut parts: Vec<&str> = delivered.trim().split("; ").filter(|p| !p.is_empty()).collect();
    match parts.iter().position(|p| p.ends_with(tag)) {
        Some(i) => parts[i] = segment,
        None => parts.push(segment),
    }
    parts.join("; ")
}

/// Says when part of a split's output counts are lower bounds taken at stream start.
fn models_note(models: Option<&Value>) -> Option<String> {
    let sum = |f: &str| models.and_then(Value::as_array).into_iter().flatten().filter_map(|m| m.get(f)?.as_i64()).sum::<i64>();
    let part = sum("partial_calls");
    (part > 0).then(|| format!("output_tokens lower bound ({part}/{} msgs counted at stream start)", sum("calls")))
}

/// Only the stored columns of a transcript-derived split.
fn split_of(models: Option<&Value>) -> Value {
    let Some(list) = models.and_then(Value::as_array) else { return Value::Null };
    list.iter().map(|m| Value::Object(RUN_MODEL_FIELDS.iter().map(|f| (f.to_string(), m.get(*f).cloned().unwrap_or(Value::Null))).collect())).collect()
}

fn joined(parts: &[Option<String>]) -> String {
    parts.iter().flatten().filter(|p| !p.is_empty()).cloned().collect::<Vec<_>>().join("; ")
}

/// Mirror the item's usage mark into item_runs: one row per main segment (`mark:<first start>#<i>`) and one per subagent
/// transcript naming the item (`agent:<id>`). An error is a line on stderr, never a failed call.
pub fn record_from_usage(cx: &Cx, con: &Connection, num: i64) {
    let mirror = || -> Res<()> {
        let n = num.to_string();
        let Some(p) = usage_tool(cx, &["delta", &n, "--json"], None, 30).filter(|p| p.code == 0 && !p.out.trim().is_empty()) else {
            return Ok(());
        };
        let bad = |what: &str| Fail::raw(format!("the usage tool's {what} is not what this tool reads"));
        let d: Value = serde_json::from_str(&p.out).map_err(|_| bad("delta"))?;
        let first = d["started_at"].as_str().ok_or_else(|| bad("delta"))?;
        let mut found: Vec<Value> = vec![];
        for (i, s) in d["segments"].as_array().ok_or_else(|| bad("delta"))?.iter().enumerate() {
            let models = s.get("models").filter(|m| !m.is_null());
            let open = s["ended_at"].as_str().unwrap_or("").is_empty();
            let model = s["model"].as_str().filter(|m| !m.is_empty()).or(d["now_model"].as_str()).unwrap_or("");
            found.push(json!({"num": num, "phase": "run", "route": "main", "agent": "main", "model": model, "models": split_of(models),
                "started_at": s["started_at"], "ended_at": if open { &d["now"] } else { &s["ended_at"] }, "duration_s": s.get("duration_s"),
                "usd_api": s.get("usd"), "source": format!("mark:{first}#{i}"),
                "note": joined(&[s["note"].as_str().map(String::from), open.then(|| "segment open at record".into()), models_note(models)])}));
        }
        if let Some(p) = usage_tool(cx, &["agents", &n, "--json"], None, 30).filter(|p| p.code == 0 && !p.out.trim().is_empty()) {
            let list: Value = serde_json::from_str(&p.out).map_err(|_| bad("agents"))?;
            for a in list["agents"].as_array().ok_or_else(|| bad("agents"))? {
                let models = a.get("models").filter(|m| m.is_array()).cloned().unwrap_or_else(|| json!([]));
                let tokens: i64 = models.as_array().unwrap().iter()
                    .map(|m| m["input_tokens"].as_i64().unwrap_or(0) + m["output_tokens"].as_i64().unwrap_or(0)).sum();
                let note = if a["in_main_segment"].as_bool() == Some(true) { "$ in the session's main segment" }
                    else { "$ not attributed: no main segment of this item in its session" };
                let route = a["route"].as_str().filter(|r| !r.is_empty()).unwrap_or("other");
                found.push(json!({"num": num, "phase": "run", "route": route, "agent": a["agent"], "model": a["model"],
                    "models": split_of(Some(&models)), "started_at": a["started_at"], "ended_at": a["ended_at"], "duration_s": a["duration_s"],
                    "tool_calls": a["tool_calls"], "tokens": if tokens > 0 { json!(tokens) } else { Value::Null },
                    "source": format!("agent:{}", a["agent_id"].as_str().ok_or_else(|| bad("agents"))?),
                    "note": joined(&[Some(note.into()), models_note(Some(&models))])}));
            }
        }
        db::write(con, cx, &[num], |con| found.iter().filter_map(Value::as_object).try_for_each(|r| upsert(con, r).map(|_| ())))
    };
    if let Err(Fail(msg)) = mirror() {
        eprintln!("roadmap: run rows skipped ({msg})");
    }
}

/// Fill model_id and the per-model split of Claude run rows that have none, from the transcripts still on disk.
pub fn backfill(cx: &Cx, a: &Args) -> Res<i32> {
    let con = db::writer(cx)?;
    let only = a.int("num").map_or(String::new(), |n| format!(" AND r.num = {n}"));
    let todo = rows(&con, &format!("SELECT r.* FROM item_runs r WHERE r.route IN ('sonnet','haiku','opus','main') AND r.source NOT LIKE 'delegate:%' \
AND r.source NOT LIKE 'agent:%' AND NOT EXISTS (SELECT 1 FROM item_run_models m WHERE m.run_id = r.id){only} ORDER BY r.id"), [])?;
    let reqs: Vec<Value> = todo.iter().map(|r| {
        let main = text(r, "agent") == "main" || text(r, "route") == "main";
        json!({"key": r["id"], "item": r["num"], "since": r["started_at"], "until": r["ended_at"], "kind": if main { "main" } else { "sub" }})
    }).collect();
    let p = usage_tool(cx, &["models", "--rows", "-"], Some(&json_ascii(&reqs.into())), 600);
    let found: Value = match p {
        Some(p) if p.code == 0 => serde_json::from_str(&p.out).map_err(|e| Fail::new(format!("backfill-models: {e}")))?,
        p => return die!("backfill-models: usage models failed ({})", p.map_or(String::new(), |p| p.err.trim().to_string())),
    };
    let hits: Vec<(&Row, &Value)> = todo.iter()
        .filter_map(|r| Some((r, found.get(json_line(&r["id"]))?))).filter(|(_, m)| m.as_array().is_some_and(|m| !m.is_empty())).collect();
    if !a.flag("dry-run") {
        let nums: Vec<i64> = hits.iter().filter_map(|(r, _)| int(r, "num")).collect();
        db::write(&con, cx, &nums, |con| {
            for (r, models) in &hits {
                let split = normalize_models(Some(&split_of(Some(models))))?.unwrap_or_default();
                let sum = |f: &str| split.iter().map(|m| int(m, f).unwrap_or(0)).sum::<i64>();
                let note = joined(&[Some(text(r, "note").into()), Some("models backfilled from transcripts".into()), models_note(Some(models))]);
                let model = if text(r, "model_id").is_empty() { text(&split[0], "model_id") } else { text(r, "model_id") };
                let id = int(r, "id").unwrap_or(0);
                con.execute("UPDATE item_runs SET model_id = ?, cache_read = COALESCE(cache_read, ?), cache_create = COALESCE(cache_create, ?), note = ? WHERE id = ?",
                    params![model, sum("cache_read"), sum("cache_create"), note, id])?;
                write_models(con, id, &json!(split))?;
            }
            Ok(())
        })?;
    }
    say!(cx, "backfill-models: {}/{} Claude run rows matched a transcript{}", hits.len(), todo.len(),
        if a.flag("dry-run") { " (dry run, nothing written)" } else { "" });
    Ok(OK)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_record_rewrites_its_own_usage_segment_in_place() {
        let tag = "[mark 2026-01-01T10:00]";
        let (one, two) = (format!("pro 5h 1→2% wk 3→3% {tag}"), format!("pro 5h 1→5% wk 3→4% {tag}"));
        assert_eq!(with_segment("shipped", &one, tag), format!("shipped; {one}"));
        assert_eq!(with_segment(&format!("shipped; {one}; later"), &two, tag), format!("shipped; {two}; later"));
        assert_eq!(with_segment("", &one, tag), one);
    }

    #[test]
    fn floats_print_like_the_stored_reports() {
        for (f, want) in [(0.0, "0"), (12.0, "12"), (0.12345678, "0.1235"), (0.72915, "0.7291"), (1234.5678, "1234.57"), (1234567.0, "1.23457e+06"), (0.0001, "0.0001")] {
            assert_eq!(short_float(f), want);
        }
    }
}
