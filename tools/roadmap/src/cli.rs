//! The command line: one static table of commands, and a parser with argparse's rules (options anywhere, unique
//! prefixes, `--x=v`, a value may start with `-` only when it is a number or contains a space). Errors exit 2.
use crate::model::*;
use crate::util::{Fail, Res};

#[derive(Clone, Copy, PartialEq)]
pub enum Kind {
    Flag,
    Str,
    Int,
    Float,
    /// A string option whose value may be left out (reads as "").
    OptStr,
    /// The removed `--rank`: names its replacement.
    Rank,
}

pub struct Opt {
    names: &'static [&'static str],
    kind: Kind,
    choices: &'static [&'static str],
    required: bool,
    help: &'static str,
}

#[derive(Clone, Copy, PartialEq)]
enum Many {
    One,
    Optional,
    Plus,
}

pub struct Pos {
    name: &'static str,
    kind: Kind,
    choices: &'static [&'static str],
    many: Many,
}

pub struct Cmd {
    pub name: &'static str,
    help: &'static str,
    opts: &'static [&'static [Opt]],
    pos: &'static [Pos],
    subs: &'static [Cmd],
    /// At most one of these options; `one_of_required` demands one.
    exclusive: &'static [&'static str],
    one_of_required: bool,
}

const fn o(names: &'static [&'static str], kind: Kind, help: &'static str) -> Opt {
    Opt { names, kind, choices: &[], required: false, help }
}
const fn choice(names: &'static [&'static str], choices: &'static [&'static str], help: &'static str) -> Opt {
    Opt { names, kind: Kind::Str, choices, required: false, help }
}
const fn required(opt: Opt) -> Opt {
    Opt { names: opt.names, kind: opt.kind, choices: opt.choices, required: true, help: opt.help }
}
const fn p(name: &'static str, kind: Kind, many: Many) -> Pos {
    Pos { name, kind, choices: &[], many }
}
const fn cmd(name: &'static str, help: &'static str, opts: &'static [&'static [Opt]], pos: &'static [Pos]) -> Cmd {
    Cmd { name, help, opts, pos, subs: &[], exclusive: &[], one_of_required: false }
}
const fn group(name: &'static str, help: &'static str, subs: &'static [Cmd]) -> Cmd {
    Cmd { name, help, opts: &[], pos: &[], subs, exclusive: &[], one_of_required: false }
}

use Kind::*;

/// Accepted before and after the command.
const COMMON: &[Opt] = &[
    o(&["--root"], Str, "repo root (default: $ROADMAP_ROOT, else the checkout this tool was called from); an explicit root reads <root>/roadmap/items.sqlite"),
    o(&["--db"], Str, "use this database instead of the resolved master"),
    o(&["--json"], Flag, "machine-readable output"),
];
const SELECT: &[Opt] = &[
    o(&["--status"], Str, "comma-separated lifecycles to include"),
    o(&["--all"], Flag, "every non-delivered item (adds parked/deferred)"),
    choice(&["--part"], &["open", "deferred", "done", "all"], "one region"),
    o(&["--limit"], Int, "keep the first N rows after ranking"),
];
const DISPLAY: &[Opt] = &[
    o(&["--fields"], Str, "comma-separated columns; `all` = the default set"),
    o(&["--width"], Int, "cap each cell at N characters (default 120; 0 = no cap)"),
    o(&["--full"], Flag, "no cell cap (same as --width 0); `show`: every note"),
];
const BRIEF: &[Opt] = &[o(&["--brief"], Flag, "short columns: id,priority,status,waits,what,L")];
const RANK: &[Opt] = &[o(&["--rank"], Rank, "")];
const NOTE_BY: Opt = choice(&["--note-by"], NOTE_AUTHORS, "the note's author (default: session when the environment names a session id, else human)");
const PRIORITY: Opt = Opt { names: &["--priority"], kind: Int, choices: &["1", "2", "3", "4", "5"], required: false, help: "1 (highest) .. 5" };
const NUM: Pos = p("num", Int, Many::One);
const OPT_NUM: Pos = p("num", Int, Many::Optional);
const KEY: Pos = p("key", Str, Many::One);
const NO_DRY_RUN: Opt = o(&["--no-dry-run"], Flag, "skip the dry run (EXPLAIN on live) of the plan's `observe db` SELECTs");

pub const COMMANDS: &[Cmd] = &[
    cmd("list", "the ranked open items (default: open .. promoting)",
        &[SELECT, DISPLAY, BRIEF, &[o(&["--reverse"], Flag, "print the ranking bottom-up: highest priority last")]], &[]),
    cmd("search", "records matching a case-insensitive regex, across ALL regions", &[SELECT, DISPLAY, BRIEF], &[p("pattern", Str, Many::One)]),
    cmd("ids", "one line per record: num, lifecycle, priority", &[SELECT], &[]),
    cmd("show", "one record, all fields", &[DISPLAY], &[KEY]),
    cmd("handoff", "print a fresh wow_slice prompt for sending a reviewed slice back (reads only)",
        &[&[required(o(&["--slice"], Str, "the slice name (branch slice/<name> in trinitycore)")),
            o(&["--notes"], Int, "most notes to print (default 5)")]], &[NUM]),
    cmd("add", "mint a new item (the one create verb)",
        &[RANK, &[o(&["--num"], Int, "the item number (default: next-id)"),
            o(&["--qualifier"], Str, "the parenthetical part of the id"),
            choice(&["--lifecycle"], LIFECYCLES, "the lifecycle (default: open)"),
            o(&["--note"], Str, "the item's first note"), NOTE_BY,
            o(&["--what"], Str, "what is left to do (required for a non-terminal lifecycle)"),
            o(&["--evidence"], Str, "verbatim excerpt of what shipped (sets `delivered`)"),
            o(&["--artifact"], Str, "what carries it"),
            o(&["--pointer"], Str, "L<n> / D<n> / — (default: —)"), PRIORITY,
            o(&["--depends-on"], Str, "item numbers this one waits on, e.g. 12,40"),
            o(&["--date"], Str, "YYYY-MM-DD (default: today)")]], &[]),
    cmd("done", "mark an item delivered in the master",
        &[&[o(&["--evidence"], Str, "verbatim excerpt of what shipped (required)"),
            o(&["--date"], Str, "YYYY-MM-DD (default: today)"),
            o(&["--artifact"], Str, "the branch/SQL file that carries it"),
            o(&["--pointer"], Str, "L<n> into the verbatim archive (default: unchanged)"),
            o(&["--note"], Str, "append a note to the item's note history"), NOTE_BY]], &[KEY]),
    cmd("verify", "delivered|verifying|auto-verify-failed -> verified (--fail reopens, --auto --fail -> auto-verify-failed), all or nothing",
        &[&[o(&["--force"], Flag, "accept any lifecycle"),
            o(&["--auto"], Flag, "an agent ran the item's plan: stamp `(auto)` instead of `(user)` (needs -m)"),
            o(&["--fail"], Flag, "the verification failed: stamp `verify failed DATE (...)` (needs -m)"),
            o(&["-m", "--message"], Str, "appended to the stamp")]], &[p("key", Str, Many::Plus)]),
    cmd("record", "update one record's fields by number",
        &[RANK, &[choice(&["--lifecycle"], LIFECYCLES, "set the lifecycle"),
            o(&["--note"], Str, "APPEND a note (a repeat of the newest active note by the same author is a no-op; '' = --clear-note)"), NOTE_BY,
            o(&["--supersede-note"], Str, "ID[,ID]: retire these notes (by the new note when --note is given)"),
            o(&["--clear-note"], Flag, "retire every active note of the item (none is deleted)"),
            o(&["--evidence"], Str, "replace `delivered` with this excerpt"),
            o(&["--append-evidence"], Str, "append to `delivered`, joined with '; '"),
            o(&["--clear-evidence"], Flag, "empty `delivered`"),
            o(&["--qualifier"], Str, "set the parenthetical part of the id"),
            o(&["--what"], Str, "set what is left to do"),
            o(&["--artifact"], Str, "set the carrying artifact"),
            o(&["--pointer"], Str, "set L<n> / D<n> / —"), PRIORITY,
            o(&["--depends-on"], Str, "add dependencies, e.g. 12,40"),
            o(&["--no-depends-on"], Str, "remove dependencies, e.g. 12"),
            o(&["--aliases"], Str, "set the legacy labels (comma-separated)"),
            o(&["--date"], Str, "set YYYY-MM-DD"),
            o(&["--no-usage"], Flag, "leave the usage segment untouched and capture no runs")]], &[KEY]),
    cmd("import", "replace the master from a canonical JSONL stream (recovery); - or nothing = stdin", &[], &[p("source", Str, Many::Optional)]),
    cmd("dump", "the master as canonical JSONL", &[], &[]),
    cmd("check", "validate the master", &[&[o(&["--quiet"], Flag, "suppress the warning block (findings still print)")]], &[]),
    cmd("next-id", "the next free item number", &[], &[]),
    cmd("stats", "counts per region/lifecycle", &[], &[]),
    group("run", "per-run cost + time facts (item_runs)", &[
        cmd("add", "record one run (or rewrite it, same source)",
            &[&[choice(&["--phase"], RUN_PHASES, "run (the work) | orchestration (after)"),
                required(choice(&["--route"], NEW_RUN_ROUTES, "the billing class")),
                o(&["--model"], Str, "the model asked for (alias or id)"),
                o(&["--model-id"], Str, "the exact model id that ran (default: the --models row with the most output)"),
                o(&["--cache-read"], Int, "cache-read input tokens (default: the --models sum)"),
                o(&["--cache-create"], Int, "cache-creation input tokens (default: the --models sum)"),
                o(&["--denials"], Int, "tool calls the run was refused"),
                o(&["--models"], Str, "per-model split, JSON: [{model_id, input_tokens, output_tokens, cache_read, cache_create, usd_api}]"),
                o(&["--agent"], Str, "who ran it: wow_tooling | wow_slice | main | Explore | ..."),
                o(&["--started"], Str, "ISO-8601 UTC (default: now)"),
                o(&["--ended"], Str, "ISO-8601 UTC (omit = open, unless --duration)"),
                o(&["--duration"], Int, "seconds (derived from --started/--ended when omitted)"),
                o(&["--calls"], Int, "tool/model calls"),
                o(&["--tokens"], Int, "input + output tokens"),
                o(&["--usd"], Float, "usd_api: API-equivalent $"),
                o(&["--pro-5h"], Float, "5h quota points used"),
                o(&["--pro-wk"], Float, "weekly quota points used"),
                o(&["--source"], Str, "mark:<t> | agent:<id> | manual (default); a repeated non-manual source rewrites its row"),
                o(&["--note"], Str, "")]], &[NUM]),
        cmd("backfill-models", "fill model_id + per-model split of Claude rows from transcripts still on disk",
            &[&[o(&["--dry-run"], Flag, "write nothing")]], &[OPT_NUM]),
        cmd("list", "the run rows (all, or one item's)", &[], &[OPT_NUM]),
        cmd("acceptance", "append the run's acceptance result (a linked worktree may)",
            &[&[o(&["--source"], Str, "who reported it (default manual)")]],
            &[NUM, Pos { name: "acceptance", kind: Str, choices: ACCEPTANCES, many: Many::One }]),
        cmd("status", "the item's run count and its newest acceptance row (read-only)", &[], &[NUM]),
    ]),
    cmd("cost", "$ and time per item, route, agent or model",
        &[&[o(&["--by-route"], Flag, "group by route and phase"),
            o(&["--by-agent"], Flag, "group by agent, model and phase"),
            o(&["--by-model"], Flag, "tokens per exact model id, agent and phase")]], &[OPT_NUM]),
    group("transit", "integrating/promoting held by a live process (item_transit)", &[
        cmd("begin", "set the items integrating|promoting, held by --pid",
            &[&[required(choice(&["--to"], TRANSIT_LIFECYCLES, "the stage")),
                o(&["--pid"], Int, "the process holding them (default: the caller)")]], &[p("nums", Str, Many::One)]),
        Cmd { name: "end", help: "--ok: integrating -> integrated, promoting -> delivered; --fail: back to the prior lifecycle",
            opts: &[&[o(&["--ok"], Flag, "it succeeded"), o(&["--fail"], Flag, "it failed"),
                o(&["--evidence"], Str, "appended to `delivered` with the stamp on --ok")]],
            pos: &[p("nums", Str, Many::One)], subs: &[], exclusive: &["--ok", "--fail"], one_of_required: true },
        cmd("status", "the items in transit (a dead holder is reverted first)", &[], &[]),
    ]),
    group("queue", "the local merge queue of approved heads (item_queue)", &[
        cmd("add", "approve + enqueue a head (mechanical gate; exit 2 = refused)",
            &[&[o(&["--sha"], Str, "the tip being approved (default: the branch's current tip)"),
                choice(&["--kind"], &["slice", "repo", "tooling"], "slice (a branch of the framework clone) | repo (a work/ worktree branch; `tooling` is the old name)"),
                o(&["--branch"], Str, "default slice/i<N> | work/i<N> (or an existing tooling/i<N>)"),
                o(&["--conf-branch", "--tool-branch"], OptStr, "a slice head's companion root-repo branch (default work/i<N>) whose diff against main touches only configs/ and tools/boss-event-compiler/"),
                o(&["--conf-sha"], Str, "the companion branch's tip being approved (default: its current tip)"),
                o(&["--auto"], Flag, "also needs the latest vplan verdict auto"),
                o(&["--direct"], Flag, ""), o(&["--by"], Str, "")]], &[NUM]),
        cmd("status", "queued/landing heads", &[&[o(&["--all"], Flag, "every row")]], &[]),
        cmd("log", "the latest queue row's saved log of an item", &[], &[NUM]),
        cmd("wait", "block until the item's latest queue row lands or fails (exit 0 landed, 1 otherwise)",
            &[&[o(&["--timeout"], Int, "seconds before giving up (default 2700)"),
                o(&["--poll"], Float, "seconds between reads (default 30)")]], &[NUM]),
        cmd("drop", "withdraw a queued head", &[], &[NUM]),
        cmd("set", "(the drainer's) update the item's latest queue row",
            &[&[choice(&["--state"], QUEUE_STATES, ""), o(&["--batch-id"], Str, ""), o(&["--prev-sha"], Str, ""),
                o(&["--log"], Str, ""), o(&["--note"], Str, "")]], &[NUM]),
    ]),
    group("vplan", "the versioned live-verification plan + attempts", &[
        cmd("show", "print the latest (or --rev R) plan with its verdict", &[&[o(&["--rev"], Int, "")]], &[NUM]),
        cmd("set", "save a new rev from --file; a delivered/verifying item follows the verdict; warns for an `observe db` SELECT that live cannot EXPLAIN",
            &[&[required(choice(&["--verdict"], VERDICTS, "auto: an agent verifies alone; human: the user in a client")),
                required(o(&["--file"], Str, "- = stdin")),
                o(&["--source"], Str, "who wrote it (default main)"), NO_DRY_RUN]], &[NUM]),
        cmd("check", "the format gate: exit 1 without an \"expected\" (auto: and a command per step)",
            &[&[o(&["--file"], Str, "check this file (- = stdin) instead of the latest rev"),
                choice(&["--verdict"], VERDICTS, "with --file: the verdict to check it as"), NO_DRY_RUN]], &[NUM]),
        cmd("log", "one line per plan rev, then one per attempt", &[], &[NUM]),
    ]),
    cmd("prompt-context", "UserPromptSubmit hook: one `[roadmap] item N: …` line (stdin JSON {prompt}); `work on N` claims", &[], &[]),
    cmd("vocab", "the closed lifecycle enum, record fields and table columns", &[], &[]),
    cmd("where", "print the master this invocation resolves (also --where)", &[], &[]),
    cmd("log", "an item's item_events (one row per changed field), newest first",
        &[&[o(&["--limit"], Int, "the K newest writes (one write = one invocation)")]], &[NUM]),
    Cmd { name: "backup", help: "online backup to $RUNTIME_ROOT/roadmap/backups (48 hourly + 14 daily kept); timer control",
        opts: &[&[o(&["--install"], Flag, "install + enable wow-roadmap-backup.timer (systemd --user, hourly)"),
            o(&["--uninstall"], Flag, "disable the timer and remove its units"),
            o(&["--status"], Flag, "the timer state and the backup count"), o(&["--prune-only"], Flag, "")]],
        pos: &[], subs: &[], exclusive: &["--install", "--uninstall", "--status", "--prune-only"], one_of_required: false },
    cmd("restore", "back up the current master, then restore a backup (YYYYmmddTHHMMSSZ or its file name)",
        &[&[o(&["--dry-run"], Flag, "write nothing")]], &[p("stamp", Str, Many::One)]),
];

#[derive(Debug, Clone, PartialEq)]
pub enum Val {
    Flag,
    Str(String),
    Int(i64),
    Float(f64),
}

/// The parsed call: the command, its subcommand and every value by its long option (without dashes) or position name.
#[derive(Default)]
pub struct Args {
    pub cmd: &'static str,
    pub sub: &'static str,
    vals: Vec<(&'static str, Val)>,
    pub keys: Vec<String>,
}

impl Args {
    fn set(&mut self, name: &'static str, v: Val) {
        self.vals.retain(|(n, _)| *n != name);
        self.vals.push((name, v));
    }
    fn get(&self, name: &str) -> Option<&Val> {
        self.vals.iter().find(|(n, _)| *n == name).map(|(_, v)| v)
    }
    pub fn flag(&self, name: &str) -> bool {
        self.get(name).is_some()
    }
    pub fn str(&self, name: &str) -> Option<&str> {
        match self.get(name) {
            Some(Val::Str(s)) => Some(s),
            _ => None,
        }
    }
    /// A string option, an empty one counting as absent.
    pub fn text(&self, name: &str) -> Option<&str> {
        self.str(name).filter(|s| !s.is_empty())
    }
    pub fn int(&self, name: &str) -> Option<i64> {
        match self.get(name) {
            Some(Val::Int(i)) => Some(*i),
            _ => None,
        }
    }
    pub fn float(&self, name: &str) -> Option<f64> {
        match self.get(name) {
            Some(Val::Float(f)) => Some(*f),
            _ => None,
        }
    }
    /// The command and its subcommand, as the event log names them.
    pub fn verb(&self) -> String {
        if self.sub.is_empty() { self.cmd.to_string() } else { format!("{} {}", self.cmd, self.sub) }
    }
}

fn dest(opt: &Opt) -> &'static str {
    opt.names.iter().find(|n| n.starts_with("--")).unwrap_or(&opt.names[0]).trim_start_matches('-')
}

fn err<T>(prog: &str, msg: String) -> Res<T> {
    Err(Fail::raw(format!("usage: {prog} [options] (`{prog} --help`)\n{prog}: error: {msg}")))
}

fn convert(prog: &str, label: &str, kind: Kind, choices: &[&str], raw: &str) -> Res<Val> {
    let v = match kind {
        Int => match raw.trim().parse::<i64>() {
            Ok(i) => Val::Int(i),
            Err(_) => return err(prog, format!("argument {label}: invalid int value: '{raw}'")),
        },
        Float => match raw.trim().parse::<f64>() {
            Ok(f) => Val::Float(f),
            Err(_) => return err(prog, format!("argument {label}: invalid float value: '{raw}'")),
        },
        _ => Val::Str(raw.to_string()),
    };
    if !choices.is_empty() && !choices.contains(&raw.trim()) {
        return err(prog, format!("argument {label}: invalid choice: '{raw}' (choose from {})", choices.join(", ")));
    }
    Ok(v)
}

/// Whether the token can only be an option: `-x…` that is no number and holds no space.
fn option_like(tok: &str) -> bool {
    tok.len() > 1 && tok.starts_with('-') && tok.parse::<f64>().is_err() && !tok.contains(' ')
}

enum Match<'a> {
    Found(&'static Opt, Option<&'a str>),
    None,
}

fn find<'a>(prog: &str, groups: &[&'static [Opt]], tok: &'a str) -> Res<Match<'a>> {
    let all = || groups.iter().flat_map(|g| g.iter());
    if let Some(opt) = all().find(|o| o.names.contains(&tok)) {
        return Ok(Match::Found(opt, None));
    }
    if !tok.starts_with("--") {
        // a short option with its value attached (-mTEXT)
        if tok.len() > 2 && tok.starts_with('-') && tok.is_char_boundary(2)
            && let Some(opt) = all().find(|o| o.kind != Flag && o.names.contains(&&tok[..2])) {
                return Ok(Match::Found(opt, Some(&tok[2..])));
            }
        return Ok(Match::None);
    }
    let (name, value) = match tok.split_once('=') {
        Some((n, v)) => (n, Some(v)),
        None => (tok, None),
    };
    if name.len() < 3 || name.contains(' ') {
        return Ok(Match::None);
    }
    if let Some(opt) = all().find(|o| o.names.contains(&name)) {
        return Ok(Match::Found(opt, value));
    }
    let hits: Vec<&'static Opt> = all().filter(|o| o.names.iter().any(|n| n.starts_with(name))).collect();
    match hits.len() {
        0 => Ok(Match::None),
        1 => Ok(Match::Found(hits[0], value)),
        _ => err(prog, format!("ambiguous option: {tok} could match {}",
            hits.iter().map(|o| o.names[0]).collect::<Vec<_>>().join(", "))),
    }
}

fn help(prog: &str, c: Option<&Cmd>) -> String {
    let mut s = String::new();
    let subs = c.map_or(COMMANDS, |c| c.subs);
    let pos: String = c.map_or(String::new(), |c| c.pos.iter().map(|p| match p.many {
        Many::One => format!(" {}", p.name),
        Many::Optional => format!(" [{}]", p.name),
        Many::Plus => format!(" {0} [{0} ...]", p.name),
    }).collect());
    s += &format!("usage: {prog} [options]{}{pos}\n\n{}\n", if subs.is_empty() { "" } else { " <command> ..." },
        c.map_or("roadmap - the ONE implementation of this repo's roadmap item rules.", |c| c.help));
    let row = |s: &mut String, left: String, help: &str| {
        if left.len() > 24 { *s += &format!("  {left}\n  {:24}{help}\n", "") } else { *s += &format!("  {left:<24}{help}\n") }
    };
    if !subs.is_empty() {
        s += "\ncommands:\n";
        subs.iter().for_each(|c| row(&mut s, c.name.to_string(), c.help));
    }
    s += "\noptions:\n";
    let own: &[&[Opt]] = c.map_or(&[], |c| c.opts);
    for opt in own.iter().flat_map(|g| g.iter()).chain(COMMON) {
        if opt.help.is_empty() && matches!(opt.names[0], "--rank" | "--direct" | "--by" | "--prune-only") {
            continue;
        }
        let value = match (opt.kind, opt.choices.is_empty()) {
            (Flag | Rank, _) => String::new(),
            (OptStr, _) => " [VALUE]".into(),
            (_, true) => format!(" {}", dest(opt).to_uppercase()),
            _ => format!(" {{{}}}", opt.choices.join(",")),
        };
        row(&mut s, format!("{}{value}", opt.names.join(", ")), &format!("{}{}", opt.help, if opt.required { " (required)" } else { "" }));
    }
    s + "\nexit codes: 0 ok, 1 findings, 2 usage or master unreadable\n"
}

/// `Ok(Err(text))` is a help request.
pub fn parse(argv: &[String]) -> Res<Result<Args, String>> {
    let mut args = Args::default();
    let mut prog = "roadmap".to_string();
    let mut cur: Option<&'static Cmd> = None;
    let mut level: &'static [Cmd] = COMMANDS;
    let (mut free, mut extra, mut ended): (Vec<&str>, Vec<&str>, bool) = (vec![], vec![], false);
    let mut i = 0;
    while i < argv.len() {
        let tok = argv[i].as_str();
        i += 1;
        if !ended && tok == "--" {
            ended = true;
            continue;
        }
        if !ended && tok.len() > 1 && tok.starts_with('-') {
            if tok == "-h" || tok == "--help" {
                return Ok(Err(help(&prog, cur)));
            }
            let mut groups: Vec<&'static [Opt]> = vec![COMMON];
            if let Some(c) = cur {
                groups.extend(c.opts);
            }
            if let Match::Found(opt, attached) = find(&prog, &groups, tok)? {
                let label = opt.names.join("/");
                let next = argv.get(i).map(String::as_str).filter(|t| !option_like(t) && *t != "--");
                let val = match opt.kind {
                    Rank => return err(&prog, "--rank is gone (schema 2): order is --priority 1..5 (1 = highest), ties by number; a lifecycle change never needs it".into()),
                    Flag if attached.is_some() => return err(&prog, format!("argument {label}: ignored explicit argument '{}'", attached.unwrap())),
                    Flag => Val::Flag,
                    kind => match attached.or_else(|| { i += next.is_some() as usize; next }) {
                        Some(raw) => convert(&prog, &label, kind, opt.choices, raw)?,
                        None if kind == OptStr => Val::Str(String::new()),
                        None => return err(&prog, format!("argument {label}: expected one argument")),
                    },
                };
                args.set(dest(opt), val);
                continue;
            }
            if option_like(tok) {
                extra.push(tok);
                continue;
            }
        }
        if !level.is_empty() {
            let Some(c) = level.iter().find(|c| c.name == tok) else {
                return err(&prog, format!("argument {}: invalid choice: '{tok}' (choose from {})", if cur.is_none() { "cmd" } else { "subcommand" },
                    level.iter().map(|c| c.name).collect::<Vec<_>>().join(", ")));
            };
            if cur.is_none() { args.cmd = c.name } else { args.sub = c.name }
            prog = format!("{prog} {tok}");
            cur = Some(c);
            level = c.subs;
        } else {
            free.push(tok);
        }
    }
    let Some(c) = cur.filter(|_| level.is_empty()) else {
        return err(&prog, "the following arguments are required: command".into());
    };
    let mut free = free.into_iter();
    let mut missing: Vec<&str> = vec![];
    for pos in c.pos {
        match (free.next(), pos.many) {
            (None, Many::Optional) => {}
            (None, _) => missing.push(pos.name),
            (Some(raw), Many::Plus) => args.keys = std::iter::once(raw).chain(free.by_ref()).map(String::from).collect(),
            (Some(raw), _) => {
                let v = convert(&prog, pos.name, pos.kind, pos.choices, raw)?;
                args.set(pos.name, v);
            }
        }
    }
    missing.extend(c.opts.iter().flat_map(|g| g.iter()).filter(|o| o.required && !args.flag(dest(o))).map(|o| o.names[0]));
    if !missing.is_empty() {
        return err(&prog, format!("the following arguments are required: {}", missing.join(", ")));
    }
    let given: Vec<&str> = c.exclusive.iter().copied().filter(|n| args.flag(n.trim_start_matches('-'))).collect();
    if given.len() > 1 {
        return err(&prog, format!("argument {}: not allowed with argument {}", given[1], given[0]));
    }
    if c.one_of_required && given.is_empty() {
        return err(&prog, format!("one of the arguments {} is required", c.exclusive.join(" ")));
    }
    extra.extend(free);
    if !extra.is_empty() {
        return err("roadmap", format!("unrecognized arguments: {}", extra.join(" ")));
    }
    Ok(Ok(args))
}
