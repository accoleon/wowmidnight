//! The work flow around an item: the prompt hook's claim, transit, verification plans, the handoff prompt.
use crate::cli::Args;
use crate::db::{self, rows};
use crate::model::*;
use crate::util::*;
use crate::{Cx, die, edit, out, runs, say};
use fancy_regex::Regex;
use rusqlite::{Connection, params};
use serde_json::{Value, json};
use std::collections::BTreeSet;
use std::io::Read;
use std::process::{Command, Stdio};
use std::time::Duration;

fn rx(pattern: &str) -> Regex {
    Regex::new(pattern).expect("a constant pattern")
}

/// Re-cache the status line's facts now, detached, so that a lifecycle change shows at once.
pub fn refresh_statusline(cx: &Cx) {
    let argv = env("WOW_REFRESH_CMD").map_or_else(|| vec![cx.root.join("tools/hooks/statusline-refresh.sh").to_string_lossy().into_owned()], |c| words(&c));
    if let Some((cmd, args)) = argv.split_first() {
        let _ = detach(Command::new(cmd).args(args).stdout(Stdio::null()).stderr(Stdio::null()));
    }
}

fn read_stdin() -> Res<String> {
    let mut b = vec![];
    match std::io::stdin().read_to_end(&mut b) {
        Ok(_) => Ok(String::from_utf8_lossy(&b).into_owned()),
        Err(e) => die!("cannot read stdin: {e}"),
    }
}

/// The text of a file argument (`-` = stdin).
pub fn body(path: &str) -> Res<String> {
    if path == "-" {
        return read_stdin();
    }
    match std::fs::read(path) {
        Ok(b) => Ok(String::from_utf8_lossy(&b).into_owned()),
        Err(e) => die!("cannot read {path}: {e}"),
    }
}

// ---------------------------------------------------------------- the prompt hook

/// Every item number the prompt names (`item N`, `#N`, `work on N`); a bare number never counts.
fn named_items(prompt: &str) -> BTreeSet<i64> {
    rx(r"(?i)\b(?:item|roadmap|work(?:ing)? on)\s+#?(\d{2,4})\b|(?:^|[\s(])#(\d{2,4})\b").captures_iter(prompt).flatten()
        .filter_map(|c| c.get(1).or(c.get(2))?.as_str().parse().ok()).collect()
}

/// `Item N: <what>`, cut at a word boundary to at most 60 characters.
fn session_title(num: i64, what: &str) -> String {
    const LIMIT: usize = 60;
    let head = format!("Item {num}: ");
    let words: Vec<char> = flat(what).chars().collect();
    if head.len() + words.len() <= LIMIT {
        return head + &words.iter().collect::<String>();
    }
    let room = LIMIT - head.len() - 1;
    let mut cut: String = words[..room].iter().collect();
    if words[room] != ' '
        && let Some(at) = cut.rfind(' ') {
            cut.truncate(at);
        }
    format!("{head}{}…", cut.trim_end())
}

fn prompt_line(cx: &Cx) -> Res<Option<(String, Option<String>)>> {
    let Ok(Value::Object(data)) = serde_json::from_str(&read_stdin()?) else { return Ok(None) };
    let prompt = text(&data, "prompt");
    let named = named_items(prompt);
    if named.is_empty() {
        return Ok(None);
    }
    let con = db::reader(cx)?;
    let list = named.iter().map(i64::to_string).collect::<Vec<_>>().join(",");
    let open: Vec<Row> = rows(&con, &format!("SELECT num, lifecycle, what FROM items WHERE num IN ({list})"), [])?
        .into_iter().filter(|r| !TERMINAL_LIFECYCLES.contains(&text(r, "lifecycle"))).collect();
    let [rec] = &open[..] else { return Ok(None) };
    let (num, was) = (int(rec, "num").unwrap_or(0), text(rec, "lifecycle"));
    let work_on = rx(&format!(r"(?i)\bwork(?:ing)? on\s+#?{num}\b")).is_match(prompt).unwrap_or(false);
    let claimed = work_on && was == "open" && db::write(&con, cx, &[num], |con| db::set_lifecycle(con, num, "in-progress", &["open"]))?;
    let now = if claimed { "in-progress" } else { was };
    let title = (work_on && now == "in-progress").then(|| session_title(num, text(rec, "what"))).filter(|t| t != text(&data, "session_title"));
    let mut line = format!("[roadmap] item {num}: lifecycle {was}");
    if claimed {
        line += " -> in-progress (claimed for this session)";
    } else if now == "in-progress" || TRANSIT_LIFECYCLES.contains(&now) {
        line += " (held - unless this session took it, another session holds it: ask the user before touching it)";
    }
    if TRANSIT_LIFECYCLES.contains(&now) {
        line += "; a framework integrate/promote is running on it -> wait; do not integrate or promote it";
    } else if now == "integrated" {
        line += &format!("; on the bots branch, not live -> tools/framework/framework promotion promote --item {num}");
    } else if now == "open" {
        line += &format!("; a prompt saying `work on {num}` claims it (open -> in-progress)");
    }
    Ok(Some((line, title)))
}

/// The UserPromptSubmit hook: never fails, silent on any error.
pub fn prompt_context(cx: &Cx) -> Res<i32> {
    match prompt_line(cx) {
        Ok(Some((line, Some(title)))) => out!("{}", json_ascii(&json!({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
            "additionalContext": line, "sessionTitle": title}}))),
        Ok(Some((line, None))) => out!("{line}"),
        _ => {}
    }
    Ok(OK)
}

// ---------------------------------------------------------------- transit

/// The start time of a process in ticks; None when it is gone or a zombie.
fn proc_start(pid: i64) -> Option<i64> {
    let stat = std::fs::read_to_string(format!("/proc/{pid}/stat")).ok()?;
    let rest: Vec<&str> = stat[stat.rfind(')')? + 1..].split_whitespace().collect();
    if matches!(*rest.first()?, "Z" | "X") { None } else { rest.get(19)?.parse().ok() }
}

pub fn pid_alive(row: &Row) -> bool {
    let start = int(row, "pid").filter(|p| *p != 0).and_then(proc_start);
    start.is_some() && (row["pid_start"].is_null() || start == int(row, "pid_start"))
}

/// The item_transit rows. With `reconcile`, a row whose process is gone puts its item back and is dropped.
pub fn transit_rows(cx: &Cx, con: &Connection, reconcile: bool) -> Res<Vec<Row>> {
    let all = rows(con, &format!("SELECT {} FROM item_transit ORDER BY num", TRANSIT_FIELDS.join(",")), [])?;
    if !reconcile || all.iter().all(pid_alive) {
        return Ok(all);
    }
    let (live, dead): (Vec<Row>, Vec<Row>) = all.into_iter().partition(pid_alive);
    let nums: Vec<i64> = dead.iter().filter_map(|r| int(r, "num")).collect();
    db::write(con, cx, &nums, |con| {
        for (r, n) in dead.iter().zip(&nums) {
            db::set_lifecycle(con, *n, text(r, "prev"), &[text(r, "lifecycle")])?;
            con.execute("DELETE FROM item_transit WHERE num=?", [n])?;
        }
        Ok(())
    })?;
    for r in &dead {
        eprintln!("roadmap: item {} {} process gone (pid {}); back to {}", r["num"], text(r, "lifecycle"), r["pid"], text(r, "prev"));
    }
    Ok(live)
}

pub fn transit(cx: &Cx, a: &Args, op: &str) -> Res<i32> {
    let con = db::writer(cx)?;
    if op == "status" {
        let rows = transit_rows(cx, &con, true)?;
        if cx.json {
            out!("{}", json_pretty(&json!(rows)));
        } else if rows.is_empty() {
            out!("(no item in transit)");
        }
        for r in rows.iter().filter(|_| !cx.json) {
            out!("item {}: {} (pid {}, since {}, back to {} on failure)", r["num"], text(r, "lifecycle"), r["pid"], text(r, "started_at"), text(r, "prev"));
        }
        return Ok(OK);
    }
    let nums = parse_nums(a.str("nums"), "N")?;
    if nums.is_empty() {
        return die!("transit needs at least one item number");
    }
    let held = transit_rows(cx, &con, true)?;
    let holder = |n: i64| held.iter().find(|r| int(r, "num") == Some(n));
    let items = db::index(&con)?;
    if op == "begin" {
        let to = a.str("to").unwrap_or("");
        let mut prev = vec![];
        for &n in &nums {
            let Some(r) = items.iter().find(|r| r.num == n) else { return die!("no item {n}") };
            if let Some(h) = holder(n) {
                return die!("item {n} is already {} (pid {}, since {}); another session is on it - wait, or ask the user",
                    text(h, "lifecycle"), h["pid"], text(h, "started_at"));
            }
            if r.is(TERMINAL_LIFECYCLES) || r.lifecycle == "deferred" {
                return die!("item {n} is {}; only an open item can be {to}", r.lifecycle);
            }
            prev.push(r.lifecycle.clone());
        }
        let pid = a.int("pid").filter(|p| *p != 0).unwrap_or_else(|| std::os::unix::process::parent_id() as i64);
        db::write(&con, cx, &nums, |con| {
            for (n, prev) in nums.iter().zip(&prev) {
                con.execute("INSERT INTO item_transit (num,lifecycle,prev,pid,pid_start,started_at) VALUES (?,?,?,?,?,?)",
                    params![n, to, prev, pid, proc_start(pid), now_ts()])?;
                db::set_lifecycle(con, *n, to, &[])?;
            }
            Ok(())
        })?;
        say!(cx, "transit: {} {to} (pid {pid})", hashes(&nums));
        refresh_statusline(cx);
        return Ok(OK);
    }
    let missing: Vec<i64> = nums.iter().copied().filter(|n| holder(*n).is_none()).collect();
    if !missing.is_empty() {
        return die!("no transit row for {} (begin was never run, or the process died and the item was already put back)", hashes(&missing));
    }
    let (ok, stamp) = (a.flag("ok"), now_ts());
    let moved = db::write(&con, cx, &nums, |con| {
        let mut moved = vec![];
        for &n in &nums {
            let h = holder(n).unwrap();
            let (from, prev) = (text(h, "lifecycle"), text(h, "prev"));
            let mut to = prev;
            if ok {
                let (umbrella, old): (bool, String) = con.query_row("SELECT qualifier = 'umbrella', delivered FROM items WHERE num = ?", [n],
                    |r| Ok((r.get(0)?, r.get(1)?)))?;
                let mut label = if from == "integrating" { "integrated" } else { "delivered" };
                if !umbrella {   // one landing does not meet an umbrella's goal: its evidence is recorded, its lifecycle stays
                    if label == "delivered" {
                        label = db::delivery_lifecycle(con, n)?;
                    }
                    to = label;
                }
                let line = format!("{label} {stamp}{}", a.text("evidence").map_or(String::new(), |e| format!(" ({e})")));
                let date = TERMINAL_LIFECYCLES.contains(&to).then(today);
                con.execute("UPDATE items SET lifecycle=?, delivered=?, date=COALESCE(?, date) WHERE num=?", params![to, edit::join(&old, &line), date, n])?;
            } else {
                db::set_lifecycle(con, n, to, &[from])?;
            }
            con.execute("DELETE FROM item_transit WHERE num=?", [n])?;
            moved.push((n, from.to_string(), to.to_string()));
        }
        Ok(moved)
    })?;
    for (n, from, to) in &moved {
        say!(cx, "transit: #{n} {from} -> {to}");
        if to == "verifying" {
            say_verifying(cx, *n);
        }
    }
    for (n, _, _) in moved.iter().filter(|(_, _, to)| ok && runs::USAGE_FINAL.contains(&to.as_str())) {
        runs::record_from_usage(cx, &con, *n);
    }
    refresh_statusline(cx);
    Ok(OK)
}

// ---------------------------------------------------------------- verification plans

pub fn say_verifying(cx: &Cx, num: i64) {
    say!(cx, "verify: #{num} has an auto plan -> verifying. Run it (`roadmap vplan show {num}`; after the live watch when it was promoted), \
then `roadmap verify {num} --auto -m \"<evidence>\"` on a pass or `roadmap verify {num} --auto --fail -m \"<what failed>\"` (-> \
auto-verify-failed, for a person to settle)");
}

/// The step parser the queue drainer runs plans with (tools/lib/vplan_steps.py), asked for one of its lists: a plan that
/// passes the check here runs there as written.
fn plan_steps(cx: &Cx, function: &str, plan: &str) -> Res<Vec<String>> {
    const CALL: &str = "import sys, json; sys.path.insert(0, sys.argv[1]); import vplan_steps; \
print(json.dumps(getattr(vplan_steps, sys.argv[2])(sys.stdin.read())))";
    let lib = cx.tool_root.join("tools/lib");
    let p = run(Command::new("python3").arg("-c").arg(CALL).arg(lib).arg(function), Some(plan), Duration::from_secs(300));
    match p.as_ref().filter(|p| p.code == 0).and_then(|p| serde_json::from_str(&p.out).ok()) {
        Some(list) => Ok(list),
        None => die!("tools/lib/vplan_steps.py {function} did not run: {}", p.map_or("no answer".into(), |p| one_line(&p.err, 300))),
    }
}

/// The plan format: an "expected" statement always; an `auto` plan also needs numbered steps, each with its own command
/// and its own expected text. A `human` plan may be client steps alone.
pub fn plan_errors(cx: &Cx, plan: &str, verdict: &str) -> Res<Vec<String>> {
    let mut errors = vec![];
    if plan.trim().is_empty() {
        errors.push("the plan is empty".to_string());
    }
    if !plan.to_lowercase().contains("expected") {
        errors.push("the plan has no \"expected\" output statement".into());
    }
    if verdict == "auto" {
        if !plan.contains("```") && !rx(r"`[^`\n]+`").is_match(plan).unwrap_or(false) {
            errors.push("an auto plan has no command (a fenced block or a `backticked` line)".into());
        } else {
            errors.extend(plan_steps(cx, "step_errors", plan)?);
        }
    }
    Ok(errors)
}

/// The plan's `observe db` SELECTs explained on live: warnings, never a refusal.
fn plan_warnings(cx: &Cx, plan: &str, a: &Args) -> Vec<String> {
    if a.flag("no-dry-run") || !plan.contains("observe") {
        return vec![];
    }
    plan_steps(cx, "dry_run_warnings", plan).unwrap_or_else(|Fail(e)| vec![format!("note: {e}")])
}

pub fn vplan_summary(con: &Connection, num: i64) -> Res<String> {
    let Some(plan) = db::latest_vplan(con, num)? else {
        return Ok("no plan (`roadmap vplan set N --verdict auto|human --file F`)".into());
    };
    let last = attempts(con, num)?.pop().map_or(String::new(), |t| format!("; last attempt {} {} ({})", text(&t, "result"), text(&t, "at"), text(&t, "runner")));
    Ok(format!("{} (plan rev {}, `roadmap vplan show {num}`){last}", text(&plan, "verdict"), plan["rev"]))
}

fn attempts(con: &Connection, num: i64) -> Res<Vec<Row>> {
    rows(con, &format!("SELECT {} FROM item_verify_runs WHERE num = ? ORDER BY at, id", VRUN_FIELDS.join(",")), [num])
}

pub fn vplan(cx: &Cx, a: &Args, op: &str) -> Res<i32> {
    let con = db::writer(cx)?;
    let num = a.int("num").unwrap_or(0);
    db::require_item(&con, num)?;
    let plans = rows(&con, &format!("SELECT {} FROM item_verify_plans WHERE num = ? ORDER BY rev", VPLAN_FIELDS.join(",")), [num])?;
    let none = || Fail::new(format!("item {num} has no verification plan"));
    let source = |r: &Row| if text(r, "source").is_empty() { "-".to_string() } else { text(r, "source").to_string() };
    match op {
        "show" => {
            let row = match a.int("rev") {
                None => plans.last().ok_or_else(none)?,
                Some(_) if plans.is_empty() => return Err(none()),
                Some(rev) => match plans.iter().find(|p| int(p, "rev") == Some(rev)) {
                    Some(p) => p,
                    None => return die!("item {num} has no plan rev {rev}"),
                },
            };
            if cx.json {
                out!("{}", json_pretty(&json!(row)));
                return Ok(OK);
            }
            out!("# item {num} live verification - plan rev {}, verdict {} ({}, {})", row["rev"], text(row, "verdict"), text(row, "created_at"), source(row));
            let body = text(row, "body");
            write_out(body, !body.ends_with('\n'));
        }
        "set" => {
            let (plan, verdict) = (body(a.str("file").unwrap_or("-"))?, a.str("verdict").unwrap_or(""));
            let source = a.str("source").unwrap_or("main");
            let errors = plan_errors(cx, &plan, verdict)?;
            if !errors.is_empty() {
                return die!("refusing the plan: {}", errors.join("; "));
            }
            let (rev, was, moved) = db::write(&con, cx, &[num], |con| {
                let rev: i64 = con.query_row("SELECT COALESCE(MAX(rev), 0) + 1 FROM item_verify_plans WHERE num = ?", [num], |r| r.get(0))?;
                con.execute("INSERT INTO item_verify_plans (num,rev,verdict,created_at,source,body) VALUES (?,?,?,?,?,?)",
                    params![num, rev, verdict, now_ts(), source, plan])?;
                // a plan set after delivery moves the item at once: delivered <-> verifying
                let was: String = con.query_row("SELECT lifecycle FROM items WHERE num = ?", [num], |r| r.get(0))?;
                let to = db::delivery_lifecycle(con, num)?;
                let moved = was != to && db::set_lifecycle(con, num, to, &["delivered", "verifying"])?;
                Ok((rev, was, moved.then_some(to)))
            })?;
            plan_warnings(cx, &plan, a).iter().for_each(|w| eprintln!("{w}"));
            say!(cx, "vplan: item {num} rev {rev} ({verdict}, {source})");
            if let Some(to) = moved {
                say!(cx, "vplan: #{num} {was} -> {to}");
                if to == "verifying" {
                    say_verifying(cx, num);
                }
            }
            refresh_statusline(cx);
        }
        "check" => {
            let (plan, verdict) = match (a.text("file"), plans.last()) {
                (Some(f), _) => match a.str("verdict") {
                    Some(v) => (body(f)?, v.to_string()),
                    None => return die!("check --file needs --verdict auto|human"),
                },
                (None, Some(p)) => (text(p, "body").to_string(), text(p, "verdict").to_string()),
                (None, None) => return Err(none()),
            };
            let errors = plan_errors(cx, &plan, &verdict)?;
            let warnings = if errors.is_empty() { plan_warnings(cx, &plan, a) } else { vec![] };
            if cx.json {
                out!("{}", json_pretty(&json!({"ok": errors.is_empty(), "errors": errors, "warnings": warnings})));
            } else if errors.is_empty() {
                out!("ok: plan #{num} ({verdict})");
                warnings.iter().for_each(|w| out!("{w}"));
            } else {
                out!("plan #{num}: {} finding(s):", errors.len());
                errors.iter().for_each(|e| out!("  - {e}"));
            }
            return Ok(if errors.is_empty() { OK } else { FINDINGS });
        }
        _ => {
            let tries = attempts(&con, num)?;
            if cx.json {
                let bare: Vec<Row> = plans.into_iter().map(|mut p| { p.shift_remove("body"); p }).collect();
                out!("{}", json_pretty(&json!({"plans": bare, "attempts": tries})));
                return Ok(OK);
            }
            for p in &plans {
                let first = text(p, "body").lines().map(str::trim).find(|l| !l.is_empty()).unwrap_or("");
                out!("rev {}  {}  {}  {}  {}", p["rev"], text(p, "created_at"), text(p, "verdict"), source(p), first.chars().take(60).collect::<String>());
            }
            for t in &tries {
                let rev = int(t, "plan_rev").filter(|r| *r != 0).map_or("-".into(), |r| r.to_string());
                out!("attempt {}  {}  {}  plan rev {rev}  {}", text(t, "at"), text(t, "result"), text(t, "runner"), one_line(text(t, "evidence"), 60));
            }
            if plans.is_empty() && tries.is_empty() {
                out!("item {num}: no plan, no attempt");
            }
        }
    }
    Ok(OK)
}

// ---------------------------------------------------------------- handoff

/// `i1847d` -> [`i1847d`, `i1847`]: the slice, then each shorter name its evidence directory may carry.
fn slice_bases(name: &str) -> Vec<String> {
    let mut names = vec![name.to_string()];
    loop {
        let last = names.last().unwrap();
        let Some(end) = last.chars().last().filter(char::is_ascii_alphanumeric) else { return names };
        let short = &last[..last.len() - end.len_utf8()];
        let short = short.strip_suffix(['-', '_']).unwrap_or(short).to_string();
        if !short.bytes().any(|b| b.is_ascii_digit()) {
            return names;
        }
        names.push(short);
    }
}

/// The prompt for a fresh run on a reviewed slice: Done-when, the newest notes, the branch and its commits, the evidence
/// README's last `## Next` section, the stage files.
pub fn handoff(cx: &Cx, a: &Args) -> Res<i32> {
    let con = db::reader(cx)?;
    let (items, i) = db::load_one(&con, &a.int("num").unwrap_or(0).to_string())?;
    let (rec, name) = (&items[i], a.str("slice").unwrap_or(""));
    let count = a.int("notes").unwrap_or(5).max(0) as usize;
    let tree = cx.root.join("trinitycore");
    let git_out = |args: &[&str]| Some(git(&tree, args)).filter(|p| p.code == 0).map(|p| p.out);
    let branch = format!("slice/{name}");
    let tip = git_out(&["rev-parse", &branch]).unwrap_or_default().trim().to_string();
    if tip.is_empty() {
        return die!("no branch {branch} in {}", tree.display());
    }
    let commits = git_out(&["log", "--oneline", "--cherry-pick", "--right-only", "--no-merges", &format!("bots...{branch}")]).unwrap_or_default();
    let commits: Vec<&str> = commits.trim().lines().collect();
    let evidence = slice_bases(name).iter().find_map(|base| {
        let rel = format!("docs/evidence/{base}/README.md");
        git_out(&["show", &format!("{branch}:{rel}")]).map(|text| (rel, text))
    });
    let notes: Vec<&Note> = rec.notes.iter().filter(|n| n.active()).collect();
    // the last `count` notes, reaching back to the first note naming the slice, at most twice `count`
    let names_slice = rx(&format!(r"\b{}\b", fancy_regex::escape(name)));
    let first = notes.iter().position(|n| names_slice.is_match(&n.text).unwrap_or(false)).unwrap_or(usize::MAX);
    let start = notes.len().saturating_sub(count).min(first).max(notes.len().saturating_sub(2 * count));
    let shown = &notes[start..];
    let stage = rx(r"[\w./-]+\.stage\b");
    let mut files: Vec<String> = vec![];
    for t in evidence.iter().map(|(_, t)| t.as_str()).chain(shown.iter().map(|n| n.text.as_str())) {
        for f in stage.find_iter(t).flatten().map(|m| m.as_str().to_string()) {
            if !files.contains(&f) {
                files.push(f);
            }
        }
    }
    let tracked = git_out(&["ls-tree", "-r", "--name-only", &branch]).unwrap_or_default();
    out!("# Fresh round for item {}, slice {name}\n\nContinue the work of an earlier wow_slice run on this item; its transcript is not \
available, so this prompt carries what it left.\n\n## Done-when\n\n{}\n\n## Latest notes (newest last)\n", rec.num, rec.what);
    if shown.is_empty() {
        out!("(none)");
    }
    shown.iter().for_each(|n| out!("{}", n.line()));
    out!("\n## Branch\n\n- branch `{branch}` in trinitycore, tip {tip}\n- on {branch}, not on bots ({}):", commits.len());
    commits.iter().for_each(|c| out!("  - {c}"));
    out!("\n## Evidence\n");
    match &evidence {
        None => out!("- no docs/evidence/<slice>/README.md on {branch}"),
        Some((rel, readme)) => {
            out!("- `{rel}` (on {branch}; `git -C trinitycore show {branch}:{rel}`)");
            match rx(r"(?ms)^##\s+Next\b.*?(?=^##\s|\z)").find_iter(readme).flatten().last() {
                Some(m) => out!("\n{}", m.as_str().trim_end()),
                None => out!("- no `## Next` section in it"),
            }
        }
    }
    out!("\n## Stage files\n");
    for f in &files {
        let tail = format!("/{}", f.rsplit('/').next().unwrap_or(f));
        let at = tracked.lines().find(|t| *t == f || t.ends_with(&tail)).map_or(String::new(), |t| format!(" (on {branch}: {t})"));
        out!("- `{f}`{at}");
    }
    if files.is_empty() {
        out!("- none named in the README or the notes shown");
    }
    out!("\n## Task\n\n(fill in: the review's findings and what this round changes)\n");
    Ok(OK)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_prompt_names_items_only_by_phrase_or_hash() {
        let named = |t: &str| named_items(t).into_iter().collect::<Vec<_>>();
        assert_eq!(named("work on 500 please"), [500]);
        assert_eq!(named("item #12 and #511"), [12, 511]);
        assert_eq!(named("item #12 and 511"), [12]);
        assert_eq!(named("#511?"), [511]);
        assert!(named("12.5% at 10:00, wait 530 s, then check 511").is_empty());
    }

    #[test]
    fn a_session_title_is_cut_at_a_word_boundary_within_60_characters() {
        let t = session_title(500, "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu");
        assert_eq!(t, "Item 500: alpha beta gamma delta epsilon zeta eta theta…");
        assert_eq!(session_title(1, &"x".repeat(100)), format!("Item 1: {}…", "x".repeat(51)));
        assert_eq!(session_title(1, &"a".repeat(52)), format!("Item 1: {}", "a".repeat(52)));
    }

    #[test]
    fn a_slice_name_shortens_while_it_holds_a_digit() {
        assert_eq!(slice_bases("i1847d"), ["i1847d", "i1847", "i184", "i18", "i1"]);
    }
}
