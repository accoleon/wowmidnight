/**
 * wow-integration - replay the finished `slice/*` branches onto `bots` and re-export the series.
 *
 * The workflow it encodes is "parallel implementation, serial integration": each slice agent
 * commits on its own `slice/<name>` branch (its own worktree, its own stack), and integration is
 * `local_sql_fixes/cpp/work.sh integrate` - cherry-pick those commits onto `bots` in order, then
 * `publish` the series, which `work.sh` also runs. This tool does not reimplement any of that; it
 * computes the replay set and refuses to move while a slice is still live, because running
 * `work.sh integrate` blind is how this repository's own failures happened:
 *
 *   * **a slice still working** - a branch checked out in a worktree under `stacks/<slice>/tree`
 *     (and, if that worktree is dirty, a commit that is not final) is left alone: its agent owns
 *     the branch until it commits and tears the stack down;
 *   * **an active slice** - a branch whose stack is *running* (`./stack.sh list`) is in flight even
 *     when its worktree is clean, and 2026-09-29 found four stacks nobody owned running for 3-16 h;
 *   * **a leaked config** - the *outer* repository's `git status --porcelain` is printed before
 *     anything moves, split into the two classes that matter. On 2026-09-29 a slice agent wrote its
 *     new `Bot.Dungeon.Wipe*` keys into the live `configs/worldserver.conf` (not its slice conf) and
 *     a `git add -A` records commit swept them in. That is a **live-surface** stray - `configs/*.conf`
 *     is bind-mounted into the live worldserver, `docker-compose.yml` defines it, and `trinitycore/`
 *     (or its dirt) is what the build and this merge read - and it refuses, naming the file.
 *     Everything else (a new tool file, a doc edit, a scratch file, the series `publish` just
 *     rewrote) is **warned** loudly but not refused: a working session always has those, and a
 *     refusal on a routinely-true condition is a refusal that gets worked around;
 *   * **an orphaned slice branch** - the report says of every `slice/*` branch whether it is ready,
 *     in flight, or already contained in `bots` (`git cherry -v bots <branch>`), so the ones whose
 *     work landed are visible and `wow-prune-slices` can reap them;
 *   * **a conflict mid-replay** - `work.sh`'s own `git cherry-pick --continue` instructions are
 *     reported verbatim, with the branch it was replaying.
 *
 *   op=report (default)      classify the slice branches, print what an integrate would replay
 *   op=check                 the same checks, with a verdict line
 *   op=integrate [branch…]   replay the ready branches (or the named ones), then verify the export
 *
 * `integrate` with no branch names replays the branches that are **ready** - commits ahead of
 * `bots` by patch-id, no worktree, no running stack, nothing uncommitted - never "every `slice/*`
 * branch", and it prints exactly which ones it picked. `work.sh integrate`'s own default *is* every
 * branch, which is the trap this tool exists to close. Nothing is pushed; the series is committed
 * by whoever runs this (which is also why a live-surface stray is a refusal: an unowned write in the
 * live conf would ride along in the next `git add -A`).
 */

import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";

const SLICE_PREFIX = "slice/";
const SERIES_DIR = "local_sql_fixes/cpp";
const UPSTREAM = "origin/master";
const MAX_SUBJECTS = 12;
const MAX_BRANCHES = 20;

/// `./stack.sh list`'s STATE column (its header row and its trailing `template:` line are not rows).
const STACK_STATES: Record<string, true> = {
  running: true,
  exited: true,
  created: true,
  paused: true,
  restarting: true,
  removing: true,
  dead: true,
  stopped: true,
};

type Run = { code: number; out: string; err: string };

type Series = {
  tip: string;
  upstream: string;
  ahead: number;
  behind: number;
  patches: number;
  indexRows: number;
  applies: boolean;
  appliesLine: string;
};

type Slice = {
  name: string; // slice/<slice>
  short: string; // <slice>
  pending: number; // commits `git cherry -v bots <name>` marks `+`
  subjects: string[]; // their subjects, in branch order
  worktree: string | null; // the worktree holding the branch, if any
  worktreeDirty: boolean;
  stack: string | null; // the stack registered for it, if any
  state: "ready" | "in-flight" | "integrated";
  why: string;
};

type Stray = { code: string; path: string; line: string; series: boolean; live: boolean };
type StackRow = { slice: string; branch: string; state: string };
type Patch = { number: string; subject: string };

/// The dashboard every op renders: the slice branches, the series, the outer repo, the stacks.
type Snapshot = {
  slices: Slice[];
  series: Series;
  strays: Stray[];
  tree: { branch: string; sha: string; dirty: string[] };
  stackRows: StackRow[];
  stackError: string | null;
};

type SnapshotResult = { snapshot: Snapshot; error: null } | { snapshot: null; error: string };

const factory: CustomToolFactory = (pi) => {
  // Every command the tool runs is printed, once, so a step can be reproduced by hand.
  const commands: string[] = [];
  const seen = new Set<string>();

  async function exec(file: string, args: string[], signal?: AbortSignal, cwd?: string): Promise<Run> {
    const cmd = [file, ...args]
      .map((a) => (/^[A-Za-z0-9_@%+=:,./-]+$/.test(a) ? a : `'${a.replace(/'/g, `'\\''`)}'`))
      .join(" ");
    if (!seen.has(cmd)) {
      seen.add(cmd);
      commands.push(cmd);
    }
    const r = await pi.exec(file, args, { cwd: cwd ?? pi.cwd, signal });
    return { code: r.code, out: (r.stdout ?? "").trimEnd(), err: (r.stderr ?? "").trim() };
  }

  const gitc = (args: string[], signal?: AbortSignal) => exec("git", ["-C", "trinitycore", ...args], signal);

  async function gather(signal?: AbortSignal): Promise<SnapshotResult> {
    const head = await gitc(["rev-parse", "--abbrev-ref", "HEAD"], signal);
    if (head.code !== 0)
      return { snapshot: null, error: `cannot read the trinitycore/ checkout (${head.err || head.code})` };

    const tree = {
      branch: head.out,
      sha: (await gitc(["rev-parse", "--short=12", "HEAD"], signal)).out,
      dirty: (await gitc(["status", "--porcelain"], signal)).out.split("\n").filter(Boolean),
    };

    // `./stack.sh list` is the whole inventory of slices (a dir without .env is not a stack).
    const stackRows: StackRow[] = [];
    const list = await exec("./stack.sh", ["list"], signal);
    let stackError: string | null = null;
    if (list.code !== 0) stackError = list.err || `./stack.sh list exited ${list.code}`;
    else
      for (const line of list.out.split("\n")) {
        const cols = line.trim().split(/\s+/);
        if (cols.length >= 3 && STACK_STATES[cols[2]!])
          stackRows.push({ slice: cols[0]!, branch: cols[1]!, state: cols[2]! });
      }

    // Which branch each worktree holds (a slice's tree is stacks/<slice>/tree).
    const worktrees = new Map<string, string>();
    for (const line of (await gitc(["worktree", "list", "--porcelain"], signal)).out.split("\n")) {
      if (line.startsWith("worktree ")) worktrees.set("__path__", line.slice("worktree ".length).trim());
      else if (line.startsWith("branch refs/heads/"))
        worktrees.set(line.slice("branch refs/heads/".length).trim(), worktrees.get("__path__") ?? "");
    }

    const slices: Slice[] = [];
    // `--sort=creatordate` is `work.sh integrate`'s own default order (oldest branch first).
    for (const name of (await gitc(["branch", "--list", "--sort=creatordate", "slice/*"], signal)).out
      .split("\n")
      .map((line) => line.replace(/^[*+]\s*/, "").trim())
      .filter(Boolean)) {
      const short = name.startsWith(SLICE_PREFIX) ? name.slice(SLICE_PREFIX.length) : name;
      const cherries = (await gitc(["cherry", "-v", "bots", name], signal)).out
        .split("\n")
        .filter((line) => line.startsWith("+") || line.startsWith("-"));
      const pending = cherries.filter((line) => line.startsWith("+"));
      const subjects = pending.map((line) => line.split(/\s+/).slice(2).join(" ").trim());

      const worktree = worktrees.get(name) ?? null;
      const worktreeDirty = worktree
        ? (await exec("git", ["-C", worktree, "status", "--porcelain"], signal)).out.length > 0
        : false;
      const row = stackRows.find((r) => r.branch === name) ?? stackRows.find((r) => r.slice === short);
      const stack = row?.slice ?? null;

      let state: Slice["state"] = "ready";
      let why = `${pending.length} commit(s) ahead of bots`;
      if (worktree && row?.state === "running")
        why = `worktree ${worktree}${worktreeDirty ? " (dirty: a slice still committing)" : ""} + stack ${stack} running`;
      else if (worktree)
        why = `checked out in ${worktree}${worktreeDirty ? " (dirty: a slice still committing)" : " (a slice in flight)"}`;
      else if (row?.state === "running") why = `stack ${stack} is running`;

      if (worktree || row?.state === "running") state = "in-flight";
      else if (pending.length === 0) {
        state = "integrated";
        why = cherries.length
          ? `no commit ahead of bots (${cherries.length} already contained by patch-id)`
          : "no commit ahead of bots (the branch is an ancestor of bots)";
      }

      slices.push({
        name,
        short,
        pending: pending.length,
        subjects,
        worktree,
        worktreeDirty,
        stack,
        state,
        why,
      });
    }

    // The series: `bots` vs upstream, the published patch count, and the series' own --check.
    const tip = (await gitc(["rev-parse", "--short=12", "bots"], signal)).out;
    const upstream = (await gitc(["rev-parse", "--short=12", UPSTREAM], signal)).out;
    const ahead = Number((await gitc(["rev-list", "--count", `${UPSTREAM}..bots`], signal)).out || "0");
    const behind = Number((await gitc(["rev-list", "--count", `bots..${UPSTREAM}`], signal)).out || "0");
    const listed = await exec("ls", ["-1", `${SERIES_DIR}/patches`], signal);
    const patches = listed.out.split("\n").filter((f) => f.endsWith(".patch")).length;
    const check = await exec(`${SERIES_DIR}/apply-patches.sh`, ["--check"], signal);
    const checkLines = `${check.out}\n${check.err}`.split("\n").filter(Boolean);
    const index = await exec("cut", ["-f1", `${SERIES_DIR}/patch-index.tsv`], signal);

    // The outer repo: a stray write here is a subagent outside its worktree. Two classes, because
    // only one of them can change what the live stack runs (the leaked-conf trap):
    //   * live-surface - `configs/*.conf` is bind-mounted into the live worldserver (2026-09-29: a
    //     slice agent wrote `Bot.Dungeon.Wipe*` into the live conf and a `git add -A` records commit
    //     swept it in), `docker-compose.yml` defines that stack, and `trinitycore/` is the tree the
    //     build and the merge read. These refuse.
    //   * other - a new tool, a doc edit, a scratch file: a working session always has these, so
    //     they are warned about, never a refusal (`publish`'s own output - patches/ +
    //     patch-index.tsv - is in this class too, and committing it is the workflow's next step).
    const strays: Stray[] = (await exec("git", ["status", "--porcelain"], signal)).out
      .split("\n")
      .filter(Boolean)
      .map((line) => {
        const code = line.slice(0, 2);
        let path = line.slice(3).trim();
        if (path.startsWith('"') && path.endsWith('"')) path = path.slice(1, -1);
        const arrow = path.indexOf(" -> ");
        if (arrow >= 0) path = path.slice(arrow + 4);
        return {
          code,
          path,
          line,
          series: path === `${SERIES_DIR}/patch-index.tsv` || path.startsWith(`${SERIES_DIR}/patches/`),
          live:
            /^configs\/.*\.conf$/.test(path) || path === "docker-compose.yml" || path.startsWith("trinitycore/") ||
            // Only the four DB directories that are bind-mounted as `sql/custom/<db>` - NOT the whole prefix:
            // `local_sql_fixes/cpp/` is the series export every `publish` rewrites, and both tools deliberately
            // keep that a warned-but-not-blocking class.
            /^local_sql_fixes\/(world|characters)\//.test(path),
        };
      })
      // `stacks/*/` is per-slice state and gitignored; only top-level stacks/ paths are tracked.
      .filter((s) => !(s.path.startsWith("stacks/") && s.code.trim() === "??"));

    return {
      snapshot: {
        slices,
        series: {
          tip,
          upstream,
          ahead,
          behind,
          patches,
          indexRows: index.code === 0 ? index.out.split("\n").filter((l) => /^\d{4}$/.test(l)).length : -1,
          applies: check.code === 0,
          appliesLine: checkLines.length ? checkLines[checkLines.length - 1]! : `exit ${check.code}`,
        },
        strays,
        tree,
        stackRows,
        stackError,
      },
      error: null,
    };
  }

  async function patchIndex(signal?: AbortSignal): Promise<Patch[] | null> {
    const r = await exec("cut", ["-f1,2", `${SERIES_DIR}/patch-index.tsv`], signal);
    if (r.code !== 0) return null;
    return r.out
      .split("\n")
      .slice(1)
      .filter(Boolean)
      .map((line) => {
        const [number = "", ...rest] = line.split("\t");
        return { number, subject: rest.join("\t") };
      })
      .filter((p) => /^\d{4}$/.test(p.number));
  }

  /** The report body, shared by report / check / integrate's preflight. */
  function reportLines(d: Snapshot): string[] {
    const lines: string[] = [];
    const ready = d.slices.filter((s) => s.state === "ready");
    const inFlight = d.slices.filter((s) => s.state === "in-flight");
    const integrated = d.slices.filter((s) => s.state === "integrated");

    lines.push(
      `slice branches: ${d.slices.length} (${ready.length} ready, ${inFlight.length} in flight, ${integrated.length} integrated)`,
    );
    if (!d.slices.length) lines.push("  (none - no slice/* branch exists)");
    for (const s of [...ready, ...inFlight, ...integrated]) {
      const tag = s.state === "ready" ? "ready     " : s.state === "in-flight" ? "in-flight " : "integrated";
      lines.push(
        `  ${tag} ${s.name.padEnd(28)} ${s.state === "ready" ? `${s.pending} commit(s) to replay` : s.why}`,
      );
    }
    for (const s of [...ready, ...inFlight]) {
      if (s.pending === 0) continue;
      lines.push(`      ${s.name}: ${s.pending} commit(s)`);
      for (const subject of s.subjects.slice(0, MAX_SUBJECTS)) lines.push(`        + ${subject}`);
      if (s.subjects.length > MAX_SUBJECTS) lines.push(`        … and ${s.subjects.length - MAX_SUBJECTS} more`);
    }

    lines.push("", "=== what an integrate would replay ===");
    if (!ready.length)
      lines.push(
        "  (nothing) - every slice/* branch is in flight or already in bots; `work.sh integrate` on its own would",
        `  still replay *every* branch (and would try the ${inFlight.length} in-flight branch(es)) - that is the trap.`,
      );
    else
      for (const s of ready)
        lines.push(`  ${s.name} (${s.pending} commit(s))${s.subjects[0] ? `: ${s.subjects[0]}` : ""}`);

    lines.push("", "=== outer repo (a slice must not touch the live surface) ===");
    const liveStrays = d.strays.filter((s) => s.live);
    const otherStrays = d.strays.filter((s) => !s.live);
    if (!d.strays.length) lines.push("  clean - `git status --porcelain` is empty");
    else {
      lines.push(
        `  ${d.strays.length} stray write(s): ${liveStrays.length} live-surface (refuses), ${otherStrays.length} other (warned)`,
        "  live-surface - the live stack's own inputs (configs/*.conf, docker-compose.yml, trinitycore/, local_sql_fixes/{world,characters}/):",
      );
      if (!liveStrays.length) lines.push("    (none)");
      for (const s of liveStrays) lines.push(`    ${s.line}`);
      lines.push("  other - warned, not blocking (a `git add -A` records commit sweeps these in):");
      if (!otherStrays.length) lines.push("    (none)");
      for (const s of otherStrays)
        lines.push(`    ${s.line}${s.series ? "   (the series `publish` rewrites - commit it)" : ""}`);
    }

    lines.push("", "=== series (local_sql_fixes/cpp) ===");
    lines.push(
      `  branch      : bots @ ${d.series.tip} (${UPSTREAM} ${d.series.upstream}; ${d.series.ahead} ahead, ${d.series.behind} behind)`,
    );
    lines.push(
      `  tree        : trinitycore @ ${d.tree.branch} ${d.tree.sha}${d.tree.dirty.length ? ` - DIRTY (${d.tree.dirty.length} file(s))` : " (clean)"}`,
    );
    lines.push(
      `  patches     : ${d.series.patches} file(s) in patches/, ${d.series.indexRows < 0 ? "patch-index.tsv absent" : `${d.series.indexRows} row(s) in patch-index.tsv`}`,
    );
    lines.push(`  applies     : ${d.series.appliesLine}`);
    if (!d.series.applies)
      lines.push(`  … ${SERIES_DIR}/apply-patches.sh --check exited non-zero - fix the series before integrating`);

    const running = d.stackRows.filter((r) => r.state === "running");
    lines.push("", "=== slice stacks ===");
    if (d.stackError) lines.push(`  ./stack.sh list failed: ${d.stackError}`);
    else if (!running.length) lines.push("  none running");
    else for (const r of running) lines.push(`  running    : ${r.slice} (${r.branch})`);
    return lines;
  }

  /** Every reason integrating now would be wrong, loudest first. */
  function blockers(d: Snapshot, targets: Slice[] | null): string[] {
    const out: string[] = [];
    if (!d.series.applies)
      out.push(
        `the series does not apply to ${UPSTREAM} (\`${d.series.appliesLine}\`); run \`${SERIES_DIR}/apply-patches.sh --check\` and fix it`,
      );
    if (d.strays.length) {
      const liveStrays = d.strays.filter((s) => s.live);
      if (liveStrays.length)
        out.push(
          `${liveStrays.length} live-surface stray write(s) in the outer repo (${liveStrays
            .slice(0, 5)
            .map((s) => s.path)
            .join(", ")}${liveStrays.length > 5 ? ", …" : ""}): configs/*.conf is bind-mounted into the live worldserver (the 2026-09-29 \`Bot.Dungeon.Wipe*\` leak), docker-compose.yml defines it, and local_sql_fixes/{world,characters}/ is mounted as sql/custom/<db>, which the DBUpdater reads - commit or revert, then retry`,
        );
    }
    if (d.tree.dirty.length)
      out.push(
        `trinitycore/ has ${d.tree.dirty.length} uncommitted change(s) on ${d.tree.branch} (live-surface: the tree is what the build and the merge read, and \`work.sh integrate\` refuses with require_clean) - ${d.tree.dirty
          .slice(0, 3)
          .join(" / ")}${d.tree.dirty.length > 3 ? " / …" : ""}; commit them, then retry`,
      );
    for (const s of targets ?? []) {
      if (s.worktreeDirty)
        out.push(
          `${s.name}'s worktree ${s.worktree} has uncommitted changes - a slice is still working there (let it commit and \`./stack.sh rm ${s.short}\`)`,
        );
      else if (s.state === "in-flight") out.push(`${s.name} is in flight: ${s.why}`);
      else if (s.state === "integrated")
        // Named targets bypass the "ready only" default, and `work.sh integrate`'s own per-branch
        // guard is `git rev-list bots..<branch>` - still non-empty for a cherry-picked branch, so it
        // would re-apply commits that are already in `bots`, stop on the first empty pick and leave
        // `trinitycore/` mid-cherry-pick (CHERRY_PICK_HEAD). Verified 2026-09-29 in a scratch repo.
        out.push(
          `${s.name} has nothing to replay (${s.why}) - replaying it would re-apply commits already in bots: \`work.sh integrate\` guards a branch with \`git rev-list bots..<branch>\`, which stays non-empty after a cherry-pick, so it would stop on an empty pick and leave trinitycore/ mid-\`cherry-pick\` (CHERRY_PICK_HEAD); if the slice has new work, commit it on the branch and push the branch past bots, then retry`,
        );
    }
    return out;
  }

  /**
   * Loud, never blocking: the class of stray a working session always has (a new tool file, a doc
   * edit, a scratch file, the series `publish` just rewrote). Refusing on these is a refusal that
   * gets worked around; warning is what keeps them visible before a `git add -A` records commit.
   */
  function warnings(d: Snapshot): string[] {
    const other = d.strays.filter((s) => !s.live);
    if (!other.length) return [];
    return [
      `${other.length} other stray write(s) in the outer repo (${other
        .slice(0, 5)
        .map((s) => s.path)
        .join(", ")}${other.length > 5 ? ", …" : ""})${
        other.some((s) => s.series) ? " - including the series `publish` rewrites" : ""
      }: not blocking, but a \`git add -A\` records commit will sweep them in if unintended`,
    ];
  }

  return {
    name: "wow-integration",
    label: "Integrate slices",
    description:
      "Replay finished `slice/*` branches onto `bots` and re-export the patch series " +
      "(`local_sql_fixes/cpp/work.sh integrate`), with the checks that stop this repo's recurring " +
      "failures. `report` (the default) classifies every slice branch (ready / in flight / already " +
      "in bots, from `git cherry -v bots <branch>`), prints the commits an integrate would replay, " +
      "the outer repo's `git status --porcelain` (split into live-surface strays - `configs/*.conf`, " +
      "`docker-compose.yml`, `trinitycore/` - which block, and other strays, which are warned) and " +
      "the series state (`bots` vs origin/master, patch count, " +
      "`apply-patches.sh --check`). `check` is the same with a verdict line. `integrate` replays " +
      "the ready branches - or the named ones - prints exactly which, then verifies the new patch " +
      "numbers (patch-index.tsv), the new series count and that the series still applies; a branch " +
      "that is in flight, a dirty worktree, a live-surface stray write and a conflict mid-replay all " +
      "stop it, with `work.sh`'s own `cherry-pick --continue` instructions reported verbatim.",
    parameters: pi.zod.object({
      op: pi.zod
        .enum(["report", "check", "integrate"])
        .optional()
        .describe("report (default): classify and print only · check: the same checks with a verdict · integrate: replay and verify"),
      branches: pi.zod
        .array(pi.zod.string())
        .optional()
        .describe(
          "integrate only: branch names to replay (`slice/<slice>` or `<slice>`), in order. Default: the ready ones - never every slice/*",
        ),
    }),

    async execute(toolCallId, params, onUpdate, _ctx, signal) {
      const op = params.op ?? "report";
      onUpdate?.({ content: [{ type: "text", text: `wow-integration ${op}` }], details: { phase: "scan" } });

      const gathered = await gather(signal);
      if (gathered.error) {
        return {
          content: [{ type: "text", text: `wow-integration: ${gathered.error}` }],
          details: { op, error: gathered.error, commands },
          isError: true,
        };
      }
      const d = gathered.snapshot;

      const lines = [`wow-integration ${op}`, "", ...reportLines(d)];

      // Which branches this run targets (integrate only).
      const named = (params.branches ?? []).map((raw) => raw.trim()).filter(Boolean);
      const targets: Slice[] = [];
      const unknown: string[] = [];
      if (op === "integrate") {
        if (named.length) {
          for (const raw of named) {
            const full = raw.startsWith(SLICE_PREFIX) ? raw : `${SLICE_PREFIX}${raw}`;
            const found = d.slices.find((s) => s.name === raw || s.name === full);
            if (found) targets.push(found);
            else unknown.push(raw);
          }
        } else
          for (const s of d.slices) if (s.state === "ready") targets.push(s);
      }

      const reasons = blockers(d, op === "integrate" ? targets : null);
      for (const raw of unknown) reasons.push(`no such branch: ${raw} (use \`report\` for the list)`);
      const warns = warnings(d);
      const liveStrays = d.strays.filter((s) => s.live);

      const strayNote = liveStrays.length
        ? `${liveStrays.length} live-surface stray write(s)`
        : "no live-surface strays";
      const verdict = reasons.length ? "blocked" : "ok";

      if (op === "check") {
        const ready = d.slices.filter((s) => s.state === "ready").length;
        lines.push(
          "",
          reasons.length
            ? `VERDICT: blocked - ${reasons.join("; ")}`
            : `VERDICT: ok - ${ready} ready branch(es); series applies to ${UPSTREAM}; ${strayNote}`,
          ...warns.map((w) => `WARNING: ${w}`),
        );
      }

      if (op !== "integrate") {
        lines.push("", ...commands.map((c) => `$ ${c}`));
        return {
          content: [{ type: "text", text: lines.join("\n") }],
          details: {
            op,
            verdict,
            reasons,
            warnings: warns,
            strays: d.strays.map((s) => s.line),
            liveStrays: liveStrays.map((s) => s.path),
            ready: d.slices.filter((s) => s.state === "ready").map((s) => s.name),
            inFlight: d.slices.filter((s) => s.state === "in-flight").map((s) => `${s.name}: ${s.why}`),
            integrated: d.slices.filter((s) => s.state === "integrated").map((s) => s.name),
            series: d.series,
            tree: d.tree,
            commands,
          },
          isError: op === "check" && reasons.length > 0,
        };
      }

      // ---- integrate -------------------------------------------------------------------------
      lines.push("", "=== preflight ===");
      for (const u of unknown) lines.push(`  unknown branch: ${u}`);
      if (!targets.length)
        lines.push("  no ready branch to replay - nothing to integrate (name one with `branches` to force it)");
      else
        lines.push(
          `  replaying ${targets.length} branch(es):`,
          ...targets.map((s) => `  ${s.name} (${s.pending} commit(s))`),
        );
      for (const w of warns) lines.push(`  WARNING: ${w}`);

      if (reasons.length || !targets.length) {
        lines.push(
          "",
          `REFUSED - nothing was replayed (${reasons.length ? "the checks failed" : "no target"}):`,
          ...reasons.map((r) => `  - ${r}`),
          "",
          ...commands.map((c) => `$ ${c}`),
        );
        return {
          content: [{ type: "text", text: lines.join("\n") }],
          details: {
            op,
            verdict: "blocked",
            reasons,
            warnings: warns,
            refused: true,
            targets: targets.map((t) => t.name),
            commands,
          },
          isError: true,
        };
      }

      const beforeIndex = await patchIndex(signal);
      const beforeNumbers = new Set((beforeIndex ?? []).map((p) => p.number));
      const beforeCount = d.series.patches;
      const beforeTip = d.series.tip;
      const argv = targets.map((t) => t.name);

      onUpdate?.({
        content: [{ type: "text", text: `work.sh integrate ${argv.join(" ")}` }],
        details: { phase: "integrate" },
      });
      const run = await exec(`./${SERIES_DIR}/work.sh`, ["integrate", ...argv], signal);
      const verbatim = `${run.out}${run.err ? `\n${run.err}` : ""}`.trim();

      lines.push("", `=== ./${SERIES_DIR}/work.sh integrate ${argv.join(" ")} (exit ${run.code}) ===`, "", verbatim || "(no output)");

      const afterGathered = await gather(signal);
      if (afterGathered.error) {
        lines.push("", `postflight failed: ${afterGathered.error}`);
        return {
          content: [{ type: "text", text: lines.join("\n") }],
          details: { op, exitCode: run.code, output: verbatim, error: afterGathered.error, commands },
          isError: true,
        };
      }
      const a = afterGathered.snapshot;
      const afterIndex = await patchIndex(signal);
      const newPatches = (afterIndex ?? []).filter((p) => !beforeNumbers.has(p.number));
      const replayed = a.slices.filter((s) => argv.includes(s.name));

      lines.push(
        "",
        "=== after ===",
        `  bots        : ${beforeTip} -> ${a.series.tip}`,
        `  series      : ${beforeCount} -> ${a.series.patches} patch(es)`,
        `  applies     : ${a.series.appliesLine}`,
      );
      if (newPatches.length) {
        lines.push(`  new patches (${newPatches.length}):`);
        for (const p of newPatches.slice(0, MAX_BRANCHES)) lines.push(`    ${p.number}  ${p.subject}`);
        if (newPatches.length > MAX_BRANCHES) lines.push(`    … and ${newPatches.length - MAX_BRANCHES} more`);
      } else if (a.series.patches === beforeCount)
        lines.push("  new patches : none - the commits were already in bots by patch-id, or the export did not move");
      else
        lines.push(
          `  new patches : ${a.series.patches - beforeCount} added (patch-index.tsv did not name them; check the export)`,
        );
      for (const s of replayed)
        lines.push(
          s.state === "integrated"
            ? `  ${s.name}: 0 commit(s) left ahead of bots`
            : `  ${s.name}: WARNING - ${s.pending} commit(s) still ahead of bots: work.sh's replay did not land them (see its output above)`,
        );
      const afterWarns = warnings(a);
      lines.push(
        `  outer repo  : ${
          a.strays.length
            ? `${a.strays.length} stray write(s), ${a.strays.filter((s) => s.live).length} live-surface${
                a.strays.some((s) => s.series) ? " (the export is uncommitted - commit it)" : ""
              }`
            : "clean"
        }`,
        ...afterWarns.map((w) => `  WARNING: ${w}`),
      );

      const failed = run.code !== 0;
      if (failed)
        lines.push(
          "",
          "work.sh exited non-zero - if this was a cherry-pick conflict, its own instructions are above:",
          `  git -C trinitycore cherry-pick --continue && ./${SERIES_DIR}/work.sh integrate`,
        );

      lines.push(
        "",
        "next: commit the exported series (patches/ + patch-index.tsv) and the records in the outer repo,",
        "      then `wow-promotion check`, then `wow-promotion promote`.",
        "",
        ...commands.map((c) => `$ ${c}`),
      );

      return {
        content: [{ type: "text", text: lines.join("\n") }],
        details: {
          op,
          verdict: failed || !a.series.applies ? "blocked" : "ok",
          exitCode: run.code,
          targets: argv,
          before: { tip: beforeTip, patches: beforeCount },
          after: { tip: a.series.tip, patches: a.series.patches, applies: a.series.applies },
          newPatches,
          replayed: replayed.map((s) => `${s.name}: ${s.pending} left`),
          warnings: afterWarns,
          output: verbatim,
          commands,
        },
        isError: failed || !a.series.applies,
      };
    },
  };
};

export default factory;
