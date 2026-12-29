//! The closed vocabulary, the item record, the list order and `check`'s rules.
use crate::util::*;
use fancy_regex::Regex;
use serde_json::{Map, Value, json};
use std::collections::{BTreeSet, HashMap, HashSet};
use std::path::Path;

pub const MASTER_REL: &str = "roadmap/items.sqlite";
pub const SCHEMA_VERSION: i64 = 20;

pub const LIFECYCLES: &[&str] = &["open", "in-progress", "integrating", "integrated", "promoting", "parked", "deferred", "delivered",
    "verifying", "waiting", "auto-verify-failed", "verified", "closed", "gap"];
/// The open region. `delivered` stays in it until it is verified or settled on purpose.
pub const OPEN_LIFECYCLES: &[&str] = &["open", "in-progress", "integrating", "integrated", "promoting", "parked", "delivered",
    "verifying", "waiting", "auto-verify-failed"];
/// `list`'s default: the open region without `parked`.
pub const ACTIVE_LIFECYCLES: &[&str] = &["open", "in-progress", "integrating", "integrated", "promoting", "delivered", "verifying",
    "waiting", "auto-verify-failed"];
/// Shipped or settled: no more work runs on it.
pub const TERMINAL_LIFECYCLES: &[&str] = &["delivered", "verifying", "waiting", "auto-verify-failed", "verified", "closed", "gap"];
/// A dependency is met only by one of these.
pub const SETTLED_LIFECYCLES: &[&str] = &["verified", "closed", "gap"];
/// Held by a live process (item_transit); put back when it dies.
pub const TRANSIT_LIFECYCLES: &[&str] = &["integrating", "promoting"];
pub const LIFECYCLE_FLOW: &str = "open -> in-progress (`work on N`) -> integrating -> integrated (framework integrate --item N) -> \
promoting -> delivered (framework promote --item N; verifying when the item's plan is auto; waiting while it has an unsettled \
dependency) -> verified (verify N); a failed auto plan -> auto-verify-failed -> verified (verify N) | open (verify N --fail)";
pub const VERDICTS: &[&str] = &["auto", "human"];
pub const VRUN_RESULTS: &[&str] = &["pass", "fail"];
pub const DEFAULT_PRIORITY: i64 = 3;

pub const FIELDS: &[&str] = &["num", "qualifier", "aliases", "lifecycle", "priority", "depends_on", "what", "delivered", "artifact", "pointer", "date"];
pub const SEARCH_FIELDS: &[&str] = &["id", "aliases", "qualifier", "what", "delivered", "artifact"];
pub const NOTE_AUTHORS: &[&str] = &["human", "session", "queue"];
pub const NOTE_FIELDS: &[&str] = &["id", "num", "at", "session", "author", "text", "superseded_by"];
pub const RUN_PHASES: &[&str] = &["run", "orchestration"];
/// `deepseek` rows are history: read, never written.
pub const RUN_ROUTES: &[&str] = &["deepseek", "sonnet", "haiku", "opus", "main", "other"];
pub const NEW_RUN_ROUTES: &[&str] = &["sonnet", "haiku", "opus", "main", "other"];
pub const RUN_FIELDS: &[&str] = &["num", "phase", "route", "model", "model_id", "agent", "started_at", "ended_at", "duration_s", "tool_calls",
    "tokens", "cache_read", "cache_create", "usd_api", "pro_5h_pct", "pro_wk_pct", "denials", "source", "note"];
pub const RUN_MODEL_FIELDS: &[&str] = &["model_id", "input_tokens", "output_tokens", "cache_read", "cache_create", "usd_api"];
pub const RATE_DEFAULTS: &[(&str, f64, &str)] = &[
    ("pro_usd_per_month", 20.0, "Claude Pro subscription price (USD/month); the amortization base"),
    ("weeks_per_month", 4.345, "365.25/7/12 weeks: a month of Pro spread over the weekly quota window"),
];
pub const BRIEF_FIELDS: &[&str] = &["num", "rev", "created_at", "source", "body"];
pub const DISPATCH_STATES: &[&str] = &["ready", "running", "review", "failed"];
pub const DISPATCH_FIELDS: &[&str] = &["num", "state", "brief_rev", "agent", "model", "pid", "pid_start", "log", "worktree", "ready_at",
    "started_at", "ended_at", "exit_code", "error", "usage_reading", "effort"];
pub const TRANSIT_FIELDS: &[&str] = &["num", "lifecycle", "prev", "pid", "pid_start", "started_at"];
pub const VPLAN_FIELDS: &[&str] = &["num", "rev", "verdict", "created_at", "source", "body"];
pub const VRUN_FIELDS: &[&str] = &["num", "at", "result", "runner", "plan_rev", "evidence"];
pub const ACCEPTANCES: &[&str] = &["pass", "fail", "not-run"];
pub const ACCEPTANCE_FIELDS: &[&str] = &["num", "at", "acceptance", "source"];
pub const EVENT_FIELDS: &[&str] = &["id", "at", "session", "verb", "item", "field", "before", "after"];
pub const QUEUE_STATES: &[&str] = &["queued", "landing", "landed", "failed", "dropped"];
pub const QUEUE_FIELDS: &[&str] = &["id", "num", "kind", "branch", "sha", "approved_by", "approved_at", "state", "batch_id", "prev_sha", "log",
    "updated_at", "note", "conf_branch", "conf_sha"];
/// What a `pointer` addresses: `L<n>` / `D<n>` = line n of the archived open / delivered index.
pub const ARCHIVES: &[(&str, &str)] = &[
    ("L", "docs/history/roadmap-verbatim-2026-09-30.md"),
    ("D", "docs/history/roadmap-done-verbatim-2026-09-30.md"),
];
pub const WAITING_IS_DERIVED: &str = "`waiting` is set by the master itself (a verifying item with an unsettled dependency); \
record the item verifying - or delivered, which an auto plan makes verifying";

pub type Row = Map<String, Value>;

pub fn text<'a>(r: &'a Row, k: &str) -> &'a str {
    r.get(k).and_then(Value::as_str).unwrap_or("")
}
pub fn int(r: &Row, k: &str) -> Option<i64> {
    r.get(k).and_then(Value::as_i64)
}

#[derive(Clone, Debug)]
pub struct Note {
    pub id: i64,
    pub num: i64,
    pub at: String,
    pub session: String,
    pub author: String,
    pub text: String,
    pub superseded_by: Option<i64>,
}

impl Note {
    pub fn active(&self) -> bool {
        self.superseded_by.is_none()
    }
    pub fn json(&self) -> Value {
        json!({"id": self.id, "at": self.at, "session": self.session, "author": self.author, "text": self.text, "superseded_by": self.superseded_by})
    }
    /// `#id YYYY-MM-DD HH:MM author[ session-short]: text`, marked when retired.
    pub fn line(&self) -> String {
        let at: String = self.at.chars().take(16).collect::<String>().replace('T', " ");
        let session: String = self.session.chars().take(8).collect();
        let who = if session.is_empty() { self.author.clone() } else { format!("{} {session}", self.author) };
        let mark = match self.superseded_by {
            None => String::new(),
            Some(0) => "  (retired)".into(),
            Some(n) => format!("  (superseded by #{n})"),
        };
        format!("#{} {at} {who}: {}{mark}", self.id, self.text)
    }
}

#[derive(Clone, Default, Debug)]
pub struct Item {
    pub num: i64,
    pub qualifier: String,
    pub aliases: String,
    pub lifecycle: String,
    pub priority: i64,
    pub depends_on: Vec<i64>,
    pub what: String,
    pub delivered: String,
    pub artifact: String,
    pub pointer: String,
    pub date: Option<String>,
    pub notes: Vec<Note>,
    /// The dependencies not yet settled.
    pub waits: Vec<i64>,
    /// The items that wait on this one.
    pub blocks: Vec<i64>,
    /// Whether the text columns (`qualifier`, `what` .. `date`) were read; `check` skips their rules otherwise.
    pub full: bool,
}

impl Item {
    pub fn is(&self, set: &[&str]) -> bool {
        set.contains(&self.lifecycle.as_str())
    }
    pub fn region(&self) -> &'static str {
        match self.lifecycle.as_str() {
            "deferred" => "deferred",
            _ if self.is(OPEN_LIFECYCLES) => "open",
            _ => "done",
        }
    }
    fn region_rank(&self) -> usize {
        match self.region() {
            "open" => 0,
            "deferred" => 1,
            _ => 2,
        }
    }
    /// The text of the newest note that is not retired.
    pub fn note(&self) -> &str {
        self.notes.iter().rev().find(|n| n.active()).map_or("", |n| &n.text)
    }
    pub fn alias_list(&self) -> impl Iterator<Item = &str> {
        self.aliases.split(',').map(str::trim).filter(|a| !a.is_empty())
    }
    pub fn stored(&self) -> Row {
        let v = json!({"num": self.num, "qualifier": self.qualifier, "aliases": self.aliases, "lifecycle": self.lifecycle,
            "priority": self.priority, "depends_on": self.depends_on, "what": self.what, "delivered": self.delivered,
            "artifact": self.artifact, "pointer": self.pointer, "date": self.date});
        match v {
            Value::Object(m) => m,
            _ => unreachable!(),
        }
    }
    /// Every stored field and the derived ones.
    pub fn json(&self) -> Value {
        let mut m = Row::new();
        m.insert("id".into(), self.num.to_string().into());
        m.extend(self.stored());
        m.insert("note".into(), self.note().into());
        m.insert("notes".into(), self.notes.iter().map(Note::json).collect());
        m.insert("region".into(), self.region().into());
        m.insert("waits_on".into(), json!(self.waits));
        m.insert("blocks".into(), json!(self.blocks));
        Value::Object(m)
    }
    pub fn pointer_target(&self) -> Option<&'static str> {
        let digits = self.pointer.get(1..)?;
        let (_, path) = ARCHIVES.iter().find(|(p, _)| self.pointer.starts_with(p))?;
        (!digits.is_empty() && digits.bytes().all(|b| b.is_ascii_digit())).then_some(path)
    }
}

/// Fill `waits` and `blocks`.
pub fn annotate(items: &mut [Item]) {
    let at: HashMap<i64, usize> = items.iter().enumerate().map(|(i, r)| (r.num, i)).collect();
    let settled: HashSet<i64> = items.iter().filter(|r| r.is(SETTLED_LIFECYCLES)).map(|r| r.num).collect();
    let mut edges = vec![];
    for r in items.iter_mut() {
        r.blocks.clear();
        r.waits = r.depends_on.iter().copied().filter(|d| !settled.contains(d)).collect();
        edges.extend(r.depends_on.iter().map(|d| (r.num, *d)));
    }
    for (num, dep) in edges {
        if let Some(&i) = at.get(&dep) {
            items[i].blocks.push(num);
        }
    }
}

pub fn parse_nums(spec: Option<&str>, flag: &str) -> Res<Vec<i64>> {
    let mut out = vec![];
    for tok in spec.unwrap_or("").split(|c: char| c == ',' || c.is_whitespace()) {
        let tok = tok.trim_start_matches('#');
        if tok.is_empty() {
            continue;
        }
        match tok.parse::<i64>() {
            Ok(n) if n > 0 && tok.bytes().all(|b| b.is_ascii_digit()) => {
                if !out.contains(&n) {
                    out.push(n)
                }
            }
            _ => return crate::die!("{flag}: {} is not an item number", quoted(tok)),
        }
    }
    Ok(out)
}

/// `[555, 556, 557, 600]` -> `#555–557, #600`.
pub fn num_runs(nums: &[i64]) -> String {
    let mut runs: Vec<(i64, i64)> = vec![];
    for n in nums.iter().copied().collect::<BTreeSet<_>>() {
        match runs.last_mut() {
            Some(r) if r.1 + 1 == n => r.1 = n,
            _ => runs.push((n, n)),
        }
    }
    runs.iter().map(|(a, b)| if a == b { format!("#{a}") } else { format!("#{a}–{b}") }).collect::<Vec<_>>().join(", ")
}

fn slugify(s: &str) -> String {
    let mut out = String::new();
    for c in s.trim().to_lowercase().chars() {
        if c.is_ascii_alphanumeric() {
            out.push(c);
        } else if !out.is_empty() && !out.ends_with('-') {
            out.push('-');
        }
    }
    let out = out.trim_end_matches('-');
    if out.is_empty() { "item".into() } else { out.into() }
}

/// The number a key names (`401`, `#401`).
pub fn key_num(want: &str) -> Option<i64> {
    let bare = want.trim().trim_start_matches('#');
    (!bare.is_empty() && bare.bytes().all(|b| b.is_ascii_digit())).then(|| bare.parse().ok()).flatten()
}

/// The records a key addresses: the number, else a legacy alias.
pub fn matches(items: &[Item], want: &str) -> Vec<usize> {
    let want = want.trim();
    if let Some(n) = key_num(want)
        && let Some(i) = items.iter().position(|r| r.num == n) {
            return vec![i];
        }
    let slug = slugify(want);
    (0..items.len()).filter(|&i| items[i].alias_list().any(|a| a == want || slugify(a) == slug)).collect()
}

pub fn resolve(items: &[Item], want: &str) -> Res<usize> {
    match matches(items, want)[..] {
        [] => crate::die!("no item matches {}", quoted(want)),
        [i] => Ok(i),
        ref hits => crate::die!("{} matches {} items ({}); use the number", quoted(want), hits.len(),
            hits.iter().map(|&i| items[i].num.to_string()).collect::<Vec<_>>().join(", ")),
    }
}

/// `list`'s order: region; outside `done`, `waiting` rows last; chain priority = the best priority of the item and of
/// every item that waits on it, directly or not; depth = the longest waits-on path below it; num. Only an edge inside
/// one region orders anything, so a row lists after what it waits on - except a waiter of a `waiting` item.
pub fn sort_ranked(picked: &mut [usize], items: &[Item]) {
    let at: HashMap<i64, usize> = items.iter().enumerate().map(|(i, r)| (r.num, i)).collect();
    let n = items.len();
    let (mut below, mut above) = (vec![vec![]; n], vec![vec![]; n]);
    for (i, r) in items.iter().enumerate().filter(|(_, r)| r.region() != "done") {
        for &j in r.depends_on.iter().filter_map(|d| at.get(d)).filter(|&&j| items[j].region() == r.region()) {
            below[i].push(j);
            above[j].push(i);
        }
    }
    // the graph is acyclic (the database refuses a cycle)
    fn fold(i: usize, next: &[Vec<usize>], memo: &mut [Option<i64>], leaf: &dyn Fn(usize) -> i64, join: &dyn Fn(i64, i64) -> i64) -> i64 {
        if let Some(v) = memo[i] {
            return v;
        }
        let mut v = leaf(i);
        memo[i] = Some(v);
        for &j in &next[i] {
            v = join(v, fold(j, next, memo, leaf, join));
        }
        memo[i] = Some(v);
        v
    }
    let (mut chain, mut depth) = (vec![None; n], vec![None; n]);
    picked.sort_by_cached_key(|&i| {
        let r = &items[i];
        if r.region() == "done" {
            return (2, false, 0, 0, r.num);
        }
        let best = fold(i, &above, &mut chain, &|k| items[k].priority, &|a, b| a.min(b));
        let deep = fold(i, &below, &mut depth, &|_| 0, &|a, b| a.max(b + 1));
        (r.region_rank(), r.lifecycle == "waiting", best, deep, r.num)
    });
}

// ---------------------------------------------------------------- check

pub type Archives = HashMap<char, (&'static str, Vec<String>)>;

/// The archive files a pointer can address that are present under `root`.
pub fn load_archives(root: &Path) -> Archives {
    ARCHIVES.iter().filter_map(|(p, rel)| {
        let text = std::fs::read_to_string(root.join(rel)).ok()?;
        Some((p.chars().next()?, (*rel, text.split('\n').map(String::from).collect())))
    }).collect()
}

/// True when the archive line is the item's own table row, or names one of its numbers in backticks.
fn pointer_names(line: &str, rec: &Item) -> bool {
    let mut numbers: HashSet<i64> = HashSet::from([rec.num]);
    let digits = Regex::new(r"(?<![-\d])\d+").unwrap();
    for a in rec.alias_list() {
        numbers.extend(digits.find_iter(a.split('(').next().unwrap_or("")).flatten().filter_map(|m| m.as_str().parse::<i64>().ok()));
    }
    if let Ok(Some(m)) = Regex::new(r"^\|\s*(\d+)(?:\s*/\s*(\d+))?\s*\|").unwrap().captures(line.trim())
        && [1, 2].iter().filter_map(|&g| m.get(g)?.as_str().parse().ok()).any(|n: i64| numbers.contains(&n)) {
            return true;
        }
    numbers.iter().any(|n| line.contains(&format!("`{n}`")))
}

/// (findings, warnings): findings fail `check`.
pub fn check_records(items: &[Item], archives: &Archives) -> (Vec<String>, Vec<String>) {
    let (mut bad, mut warn) = (vec![], vec![]);
    let known: HashSet<i64> = items.iter().map(|r| r.num).collect();
    let mut seen = HashSet::new();
    let mut aliases: HashMap<&str, i64> = HashMap::new();
    for r in items {
        let n = r.num;
        if n <= 0 {
            bad.push(format!("record with num {n}: num must be a positive integer"));
            continue;
        }
        if !seen.insert(n) {
            bad.push(format!("duplicate num {n}"));
        }
        if !r.is(LIFECYCLES) {
            bad.push(format!("item {n}: lifecycle {} not in ({})", quoted(&r.lifecycle),
                LIFECYCLES.iter().map(|l| quoted(l)).collect::<Vec<_>>().join(", ")));
            continue;
        }
        if !(1..=5).contains(&r.priority) {
            bad.push(format!("item {n}: priority {} not in 1..5", r.priority));
        }
        for a in r.alias_list() {
            if key_num(a).is_some_and(|k| !a.starts_with('#') && known.contains(&k)) {
                bad.push(format!("item {n}: alias {} is another item's number", quoted(a)));
            } else if let Some(other) = aliases.get(a).filter(|o| **o != n) {
                bad.push(format!("item {n}: alias {} is also an alias of {other}", quoted(a)));
            }
            aliases.entry(a).or_insert(n);
        }
        for d in &r.depends_on {
            if *d == n {
                bad.push(format!("item {n}: depends on itself"));
            } else if !known.contains(d) {
                bad.push(format!("item {n}: depends on #{d}, which does not exist"));
            }
        }
        if !r.full {
            continue;
        }
        let ptr = r.pointer.as_str();
        if !matches!(ptr, "" | "-" | "—") {
            match r.pointer_target() {
                None => bad.push(format!("item {n}: pointer {} must be L<digits>, D<digits> or —", quoted(ptr))),
                Some(_) => if let Some((rel, lines)) = archives.get(&ptr.chars().next().unwrap()) {
                    match ptr[1..].parse::<usize>().ok().filter(|k| (1..=lines.len()).contains(k)) {
                        None => bad.push(format!("item {n}: pointer {ptr} is past the end of {rel} ({} lines)", lines.len())),
                        Some(k) if !pointer_names(&lines[k - 1], r) => bad.push(format!("item {n}: pointer {ptr} ({rel}) does not name the item")),
                        _ => {}
                    }
                },
            }
        }
        for (f, v) in [("qualifier", &r.qualifier), ("aliases", &r.aliases), ("what", &r.what), ("delivered", &r.delivered),
            ("artifact", &r.artifact), ("pointer", &r.pointer)] {
            if v.contains('\n') {
                bad.push(format!("item {n}: field {f} contains a newline"));
            }
        }
        if r.is(TERMINAL_LIFECYCLES) {
            if r.delivered.trim().is_empty() {
                bad.push(format!("item {n}: lifecycle {} requires a delivered excerpt", r.lifecycle));
            }
            match r.date.as_deref() {
                None | Some("") => warn.push(format!("item {n}: {} with no date (legacy import; new deliveries always carry one)", r.lifecycle)),
                Some(d) if !is_date(d) => bad.push(format!("item {n}: date {} is not YYYY-MM-DD", quoted(d))),
                _ => {}
            }
        } else if r.what.trim().is_empty() {
            bad.push(format!("item {n}: lifecycle {} requires `what` (what is left)", r.lifecycle));
        }
    }
    bad.extend(cycles(items).iter().map(|c| format!("dependency cycle: {}", c.iter().map(|n| format!("#{n}")).collect::<Vec<_>>().join(" -> "))));
    (bad, warn)
}

/// Each cycle in the waits-on graph once, as [a, b, …, a].
fn cycles(items: &[Item]) -> Vec<Vec<i64>> {
    let graph: std::collections::BTreeMap<i64, &[i64]> = items.iter().map(|r| (r.num, r.depends_on.as_slice())).collect();
    fn visit(n: i64, graph: &std::collections::BTreeMap<i64, &[i64]>, done: &mut HashMap<i64, bool>, path: &mut Vec<i64>, out: &mut Vec<Vec<i64>>) {
        done.insert(n, false);
        path.push(n);
        for &d in graph.get(&n).copied().unwrap_or(&[]) {
            match done.get(&d) {
                Some(false) => {
                    let from = path.iter().position(|p| *p == d).unwrap_or(0);
                    out.push(path[from..].iter().copied().chain([d]).collect());
                }
                None if graph.contains_key(&d) => visit(d, graph, done, path, out),
                _ => {}
            }
        }
        path.pop();
        done.insert(n, true);
    }
    let (mut done, mut out) = (HashMap::new(), vec![]);
    for &n in graph.keys() {
        if !done.contains_key(&n) {
            visit(n, &graph, &mut done, &mut vec![], &mut out);
        }
    }
    out
}

/// Findings for notes whose item or retiring entry does not exist.
pub fn check_notes(notes: &[Note], known: &HashSet<i64>) -> Vec<String> {
    let by_id: HashMap<i64, i64> = notes.iter().filter(|n| n.id != 0).map(|n| (n.id, n.num)).collect();
    let mut out = vec![];
    for n in notes {
        let label = if n.id != 0 { format!("note #{}", n.id) } else { format!("a note of item #{}", n.num) };
        if !known.contains(&n.num) {
            out.push(format!("{label}: no such item #{}", n.num));
        }
        if let Some(sup) = n.superseded_by.filter(|s| *s != 0) {
            match by_id.get(&sup) {
                None => out.push(format!("{label}: superseded_by #{sup} points nowhere")),
                Some(num) if *num != n.num => out.push(format!("{label}: superseded_by #{sup} belongs to item #{num}")),
                _ => {}
            }
        }
    }
    out
}

/// Findings for brief rows: each names an existing item, revs are 1..n without a gap.
pub fn check_briefs(briefs: &[Row], known: &HashSet<i64>) -> Vec<String> {
    let mut out = vec![];
    let mut revs: std::collections::BTreeMap<i64, Vec<i64>> = Default::default();
    for b in briefs {
        let num = int(b, "num").unwrap_or(0);
        if !known.contains(&num) {
            out.push(format!("brief #{num} rev {}: no such item", json_line(&b["rev"])));
        }
        match int(b, "rev").filter(|r| *r >= 1) {
            Some(rev) => revs.entry(num).or_default().push(rev),
            None => out.push(format!("brief #{num}: rev {} is not a positive integer", json_line(&b["rev"]))),
        }
    }
    for (num, mut rs) in revs {
        rs.sort();
        if !rs.iter().copied().eq(1..=rs.len() as i64) {
            out.push(format!("brief #{num}: revs {rs:?} are not 1..{} contiguous", rs.len()));
        }
    }
    out
}

/// The columns of a run row that `check` judges.
#[derive(Default)]
pub struct RunFacts<'a> {
    pub num: i64,
    pub phase: &'a str,
    pub route: &'a str,
    pub source: &'a str,
    pub started_at: &'a str,
    pub ended_at: &'a str,
    pub duration_s: Option<i64>,
}

impl<'a> RunFacts<'a> {
    pub fn of(r: &'a Row) -> RunFacts<'a> {
        RunFacts { num: int(r, "num").unwrap_or(0), phase: text(r, "phase"), route: text(r, "route"), source: text(r, "source"),
            started_at: text(r, "started_at"), ended_at: text(r, "ended_at"), duration_s: int(r, "duration_s") }
    }

    /// Findings for the `nth` run row: the item, the closed sets, and a duration that agrees with the stamps within a second.
    pub fn check(&self, nth: usize, known: &HashSet<i64>, out: &mut Vec<String>) {
        let set = |s: &[&str]| s.iter().map(|x| quoted(x)).collect::<Vec<_>>().join(", ");
        let mut bad = |what: String| {
            let source = if self.source.is_empty() { "no source" } else { self.source };
            out.push(format!("run {nth} (item {}, {}, {source}): {what}", self.num, self.phase));
        };
        if !known.contains(&self.num) {
            bad(format!("item {} does not exist", self.num));
        }
        if !RUN_PHASES.contains(&self.phase) {
            bad(format!("phase {} not in ({})", quoted(self.phase), set(RUN_PHASES)));
        }
        if !RUN_ROUTES.contains(&self.route) {
            bad(format!("route {} not in ({})", quoted(self.route), set(RUN_ROUTES)));
        }
        let ended = parse_ts(self.ended_at);
        let Some(started) = parse_ts(self.started_at).filter(|_| self.ended_at.is_empty() || ended.is_some()) else {
            return bad("started_at/ended_at is not ISO-8601".into());
        };
        let Some(took) = ended.map(|e| e - started) else { return };
        if took < 0 {
            bad("ended_at is before started_at".into());
        } else if let Some(d) = self.duration_s.filter(|d| (took - d * 1_000_000).abs() > 1_000_000) {
            bad(format!("duration_s {d} disagrees with started_at..ended_at ({} s)", took / 1_000_000));
        }
    }
}
