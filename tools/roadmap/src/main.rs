//! roadmap - the one implementation of this repo's roadmap item rules. The master is $RUNTIME_ROOT/roadmap/items.sqlite
//! (outside git), shared by the main checkout and every linked worktree. README.md describes the commands;
//! docs/roadmap-format.md gives the rationale. Exit codes: 0 ok, 1 findings, 2 usage or master unreadable.
mod cli;
mod db;
mod edit;
mod flow;
mod model;
mod queue;
mod runs;
mod store;
mod util;
mod view;

use cli::Args;
use std::path::{Path, PathBuf};
use util::*;

/// One call's surroundings.
pub struct Cx {
    pub json: bool,
    /// The command as the event log names it.
    pub verb: String,
    /// The checkout this tool was called from (its `tools/roadmap/roadmap` is a link, so the program's own file is elsewhere).
    pub tool_root: PathBuf,
    /// `--root`, `$ROADMAP_ROOT` or `tool_root`.
    pub root: PathBuf,
    explicit_root: bool,
    db: Option<PathBuf>,
}

fn absolute(p: impl AsRef<Path>) -> PathBuf {
    std::path::absolute(p.as_ref()).unwrap_or_else(|_| p.as_ref().to_path_buf())
}
fn real(p: &Path) -> PathBuf {
    p.canonicalize().unwrap_or_else(|_| absolute(p))
}

/// The checkout: from the path this program was called by, else the nearest one above the working directory.
fn tool_root() -> Option<PathBuf> {
    let called = PathBuf::from(std::env::args_os().next()?);
    let dir = called.parent().filter(|d| !d.as_os_str().is_empty()).and_then(|d| d.canonicalize().ok());
    if let Some(root) = dir.filter(|d| d.ends_with("tools/roadmap")).and_then(|d| Some(d.parent()?.parent()?.to_path_buf())) {
        return Some(root);
    }
    let cwd = std::env::current_dir().ok()?;
    cwd.ancestors().find(|d| d.join("tools/roadmap/roadmap").symlink_metadata().is_ok()).map(Path::to_path_buf)
}

/// (git dir, common git dir) of the checkout at `root`; they differ in a linked worktree. None outside git.
fn git_dirs(root: &Path) -> Option<(PathBuf, PathBuf)> {
    let dot = root.ancestors().map(|d| d.join(".git")).find(|g| g.exists())?;
    if dot.is_dir() {
        return Some((real(&dot), real(&dot)));
    }
    let text = std::fs::read_to_string(&dot).ok()?;
    let dir = real(&dot.parent()?.join(text.trim().strip_prefix("gitdir:")?.trim()));
    let common = std::fs::read_to_string(dir.join("commondir")).map_or_else(|_| dir.clone(), |c| real(&dir.join(c.trim())));
    Some((dir, common))
}

impl Cx {
    /// The main checkout every linked worktree shares; the tree itself outside git.
    pub fn main_checkout(&self) -> PathBuf {
        git_dirs(&self.tool_root).and_then(|(_, common)| Some(common.parent()?.to_path_buf())).unwrap_or_else(|| self.tool_root.clone())
    }
    /// $RUNTIME_ROOT, else `wowmidnight-runtime` beside the main checkout (as tools/stack/runtime-trees.sh).
    pub fn runtime_root(&self) -> PathBuf {
        env("RUNTIME_ROOT").map_or_else(|| self.main_checkout().parent().unwrap_or(Path::new("/")).join("wowmidnight-runtime"), PathBuf::from)
    }
    fn shared_master(&self) -> PathBuf {
        self.runtime_root().join(model::MASTER_REL)
    }
    /// `--db` > $ROADMAP_DB > <root>/roadmap/items.sqlite with an explicit root > the shared master.
    pub fn master(&self) -> PathBuf {
        if let Some(db) = &self.db {
            return db.clone();
        }
        if let Some(db) = env("ROADMAP_DB") {
            return absolute(db);
        }
        if self.explicit_root { self.root.join(model::MASTER_REL) } else { self.shared_master() }
    }
    pub fn backup_dir(&self) -> PathBuf {
        self.runtime_root().join("roadmap/backups")
    }
}

/// From a linked worktree only a run's own facts may be written to the shared master.
fn worktree_gate(cx: &Cx, a: &Args) -> Res<()> {
    let writes = match (a.cmd, a.sub) {
        ("add" | "done" | "verify" | "record" | "import" | "restore", _) => true,
        ("transit", "begin" | "end") | ("vplan", "set") | ("queue", "add" | "drop" | "set") => true,
        ("run", "backfill-models") => !a.flag("dry-run"),
        _ => false,
    };
    if !writes || !git_dirs(&cx.tool_root).is_some_and(|(dir, common)| dir != common) {
        return Ok(());
    }
    let master = real(&cx.master());
    if master == real(&cx.shared_master()) || master == real(&cx.main_checkout().join(model::MASTER_REL)) {
        return die!("linked worktree: roadmap writes go through the main checkout (allowed here: run add, run acceptance)");
    }
    Ok(())
}

fn call(argv: Vec<String>) -> Res<i32> {
    let args = match cli::parse(&argv)? {
        Ok(a) => a,
        Err(help) => {
            write_out(&help, false);
            return Ok(OK);
        }
    };
    let explicit = args.text("root").map(String::from).or_else(|| env("ROADMAP_ROOT"));
    let tool = tool_root().or_else(|| explicit.as_ref().map(absolute));
    let Some(tool_root) = tool else {
        return die!("not called from a checkout of the repository; pass --root");
    };
    let cx = Cx {
        json: args.flag("json"),
        verb: args.verb(),
        root: explicit.as_ref().map_or_else(|| tool_root.clone(), absolute),
        tool_root,
        explicit_root: explicit.is_some(),
        db: args.text("db").map(absolute),
    };
    worktree_gate(&cx, &args)?;
    let (cx, a) = (&cx, &args);
    match (a.cmd, a.sub) {
        ("list", _) => view::list(cx, a),
        ("search", _) => view::search(cx, a),
        ("ids", _) => view::ids(cx, a),
        ("show", _) => view::show(cx, a),
        ("check", _) => view::check(cx, a),
        ("next-id", _) => view::next_id(cx),
        ("stats", _) => view::stats(cx),
        ("vocab", _) => view::vocab(cx),
        ("log", _) => view::log(cx, a),
        ("where", _) => {
            out!("{}", cx.master().display());
            Ok(OK)
        }
        ("add", _) => edit::add(cx, a),
        ("done", _) => edit::done(cx, a),
        ("verify", _) => edit::verify(cx, a),
        ("record", _) => edit::record(cx, a),
        ("handoff", _) => flow::handoff(cx, a),
        ("prompt-context", _) => flow::prompt_context(cx),
        ("transit", op) => flow::transit(cx, a, op),
        ("vplan", op) => flow::vplan(cx, a, op),
        ("queue", op) => queue::queue(cx, a, op),
        ("run", "add") => runs::add(cx, a),
        ("run", "list") => runs::list(cx, a),
        ("run", "status") => runs::status(cx, a),
        ("run", "acceptance") => runs::acceptance(cx, a),
        ("run", _) => runs::backfill(cx, a),
        ("cost", _) => runs::cost(cx, a),
        ("import", _) => store::import(cx, a),
        ("dump", _) => store::dump(cx),
        ("backup", _) => store::backup(cx, a),
        ("restore", _) => store::restore(cx, a),
        (other, _) => die!("unknown command {other}"),
    }
}

fn main() {
    // SAFETY: a closed pipe ends the program quietly, as it does any other filter.
    unsafe { libc::signal(libc::SIGPIPE, libc::SIG_DFL) };
    let argv = std::env::args_os().skip(1).map(|a| a.to_string_lossy().into_owned())
        .map(|a| if a == "--where" { "where".into() } else { a }).collect();
    let code = call(argv).unwrap_or_else(|Fail(msg)| {
        flush();
        eprintln!("{msg}");
        USAGE
    });
    flush();
    std::process::exit(code);
}
