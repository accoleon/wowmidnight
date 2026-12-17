/**
 * wow_update_third_party_cores - refresh the wowmidnight reference mines from their upstreams.
 *
 * This repository keeps eleven read-only third-party checkouts for reading, each a clone of
 * somebody else's repository with nothing of ours in it:
 *
 *   third-party-cores/RoleplayCore             github.com/KamiliaBlow/RoleplayCore           master
 *   third-party-cores/Voidspark                github.com/Nasris8583/Voidspark              main
 *   third-party-cores/stefalwow                github.com/stevebone/StefalWoW               master, depth-1
 *   third-party-cores/LrdPsychoChains-WOW-HUB  github.com/psychochaingang/LrdPsychoChains-WOW-HUB  main, depth-1
 *   third-party-cores/Trinity-Bots             github.com/trickerer/Trinity-Bots            master, depth-1 (a patch repo)
 *   third-party-cores/LoA-Pandaria-Playerbots  github.com/1LineAtaTime/LoA-Pandaria-Playerbots  playerbot, blob:none
 *   third-party-cores/CataclysmPreservationProject  github.com/The-Cataclysm-Preservation-Project/TrinityCore  master, blob:none
 *                                              (TrinityCore 4.3.4: the Cataclysm-era instance/boss scripts and their SQL)
 *   third-party-cores/wow-midnight-server      github.com/RomanKern89/wow-midnight-server   main
 *                                              (TrinityCore 12.0.7: the `pbot` socket-less fake-player bots under bots/)
 *   third-party-cores/azerothcore-wotlk        github.com/mod-playerbots/azerothcore-wotlk  Playerbot, depth-1
 *     └── modules/mod-playerbots               github.com/mod-playerbots/mod-playerbots     master, depth-1
 *   third-party-cores/RoleplayCore-12.1-ulatek (no remote)  port/urlatek-12.1 - FROZEN: a local snapshot with
 *                                              nothing to fetch; listed (branch, head, dirt), never fetched or pulled
 *
 * They are gitignored and never built; refreshing one is a `git fetch` plus an update of the
 * branch, and doing that by hand, session after session, is how a one-off script gets written
 * instead. So this is the sanctioned entry point, and it is deliberately not a generic git
 * finder - it knows these checkouts, their upstream URLs and their branches, checks each
 * one against them, and touches nothing that does not match:
 *
 *   op=pull (default)    fetch every core, then update the clean, expected ones that are behind
 *   op=status            that fetch and report only - nothing is written
 *   op=mine              per core, the range of its last pull (or `since`..HEAD): the commits whose
 *                        subject is not in trinitycore's `bots`/`origin/master` (merges dropped), one
 *                        line each with its shortstat; `stat` adds the per-file stat. Read-only.
 *
 * Every pull that moves a HEAD appends `{date, name, from, to}` (full shas) to the gitignored ledger
 * `.pull-log.jsonl` in the cores directory ($THIRD_PARTY_CORES, else `reference/cores` under the runtime root); `mine` reads each core's last entry from it (item 568, user
 * 2026-10-16: a ledger, not ORIG_HEAD, which any later merge/reset in the checkout moves).
 *
 * The update is `git merge --ff-only @{u}`, with one fallback: a depth-1 mirror cannot always
 * prove the ancestry a fast-forward needs (the fetch may bring the new tip alone), and the
 * depth-1 clones are exactly that - so there a refusal is followed by `git fetch --depth 1` +
 * `git reset --hard FETCH_HEAD`, which is what a mirror is for. (A `rev-list` count on a shallow
 * clone is meaningless - it reports the whole upstream history as "behind", 46 012 on stefalwow -
 * so the shallow ones compare tips instead.) Every update requires: the worktree clean, `origin` the
 * expected URL, the branch the expected one. A core with local commits, modifications or a
 * different remote is reported and left alone - a human put that there, and discarding it is not
 * this tool's business.
 *
 * One thing it does NOT touch, deliberately: `trinitycore/`, the framework's own source tree, which
 * has its own updater, `./update-trinitycore.sh` (it fast-forwards `master` and reports the `bots`
 * branch's distance from it).
 */

import { appendFileSync, existsSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";

import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";

/// This concern's op vocabulary; `wow_framework.ts` derives its `<concern>.<verb>` list from it.
export const OPS = ["pull", "status", "mine"] as const;

/// The project's cores, as this repository knows them: path, upstream URL and branch.
/// `depth1` is how the mirrors were cloned (a depth-1 clone cannot fast-forward). `frozen` is a
/// checkout with no remote at all: reported, never fetched, pulled or mined.
type Core = { name: string; dir: string; url: string; branch: string; depth1: boolean; frozen?: boolean };
const CORE_LIST: readonly Core[] = [
  {
    name: "RoleplayCore",
    dir: "third-party-cores/RoleplayCore",
    url: "https://github.com/KamiliaBlow/RoleplayCore.git",
    branch: "master",
    depth1: false,
  },
  {
    name: "Voidspark",
    dir: "third-party-cores/Voidspark",
    url: "https://github.com/Nasris8583/Voidspark",
    branch: "main",
    depth1: false,
  },
  {
    name: "stefalwow",
    dir: "third-party-cores/stefalwow",
    url: "https://github.com/stevebone/StefalWoW.git",
    branch: "master",
    depth1: true,
  },
  {
    name: "LrdPsychoChains-WOW-HUB",
    dir: "third-party-cores/LrdPsychoChains-WOW-HUB",
    url: "https://github.com/psychochaingang/LrdPsychoChains-WOW-HUB.git",
    branch: "main",
    depth1: true,
  },

  {
    name: "azerothcore-wotlk",
    dir: "third-party-cores/azerothcore-wotlk",
    url: "https://github.com/mod-playerbots/azerothcore-wotlk.git",
    branch: "Playerbot",
    depth1: true,
  },
  {
    name: "mod-playerbots",
    dir: "third-party-cores/azerothcore-wotlk/modules/mod-playerbots",
    url: "https://github.com/mod-playerbots/mod-playerbots.git",
    branch: "master",
    depth1: true,
  },
  {
    name: "Trinity-Bots",
    dir: "third-party-cores/Trinity-Bots",
    url: "https://github.com/trickerer/Trinity-Bots.git",
    branch: "master",
    depth1: true,
  },
  {
    name: "LoA-Pandaria-Playerbots",
    dir: "third-party-cores/LoA-Pandaria-Playerbots",
    url: "https://github.com/1LineAtaTime/LoA-Pandaria-Playerbots",
    branch: "playerbot",
    depth1: false,
  },
  {
    name: "CataclysmPreservationProject",
    dir: "third-party-cores/CataclysmPreservationProject",
    url: "https://github.com/The-Cataclysm-Preservation-Project/TrinityCore.git",
    branch: "master",
    depth1: false,
  },
  {
    name: "wow-midnight-server",
    dir: "third-party-cores/wow-midnight-server",
    url: "https://github.com/RomanKern89/wow-midnight-server.git",
    branch: "main",
    depth1: false,
  },
  {
    name: "RoleplayCore-12.1-ulatek",
    dir: "third-party-cores/RoleplayCore-12.1-ulatek",
    url: "",
    branch: "port/urlatek-12.1",
    depth1: false,
    frozen: true,
  },
];

const MAX_SUBJECTS = 5;
const MAX_DIRTY_PATHS = 3;
/// The pull ledger `mine` reads its ranges from (gitignored with the cores).
const CORES_PREFIX = "third-party-cores/";

/// The directory the cores live in: $THIRD_PARTY_CORES, else `reference/cores` under the runtime root
/// ($RUNTIME_ROOT, else `wowmidnight-runtime` beside the main checkout).
function coresBase(cwd: string): string {
  if (process.env.THIRD_PARTY_CORES) return process.env.THIRD_PARTY_CORES;
  const main = cwd.replace(/\/\.(?:claude|omp)\/worktrees\/[^/]+\/?$/, "");
  return join(process.env.RUNTIME_ROOT || join(dirname(main), "wowmidnight-runtime"), "reference", "cores");
}
/// Where "already ours" is decided: subjects reachable from these refs of the framework clone.
const OURS_DIR = "trinitycore";
const OURS_REFS = ["bots", "origin/master"];

type LedgerEntry = { date: string; name: string; from: string; to: string };

type Report = {
  name: string;
  dir: string;
  expectBranch: string;
  present: boolean;
  branch: string;
  head: string;
  oldHead: string;
  behind: number;
  ahead: number;
  dirty: string[];
  shallow: boolean;
  remoteOk: boolean;
  fetchError: string;
  problem: string;
  updated: string;
  subjects: string[];
  frozen: boolean;
};

const factory: CustomToolFactory = (pi) => {
  const base = coresBase(pi.cwd);
  const CORES = CORE_LIST.map((c) => ({ ...c, dir: join(base, c.dir.slice(CORES_PREFIX.length)) }));
  const LEDGER_PATH = resolve(pi.cwd, join(base, ".pull-log.jsonl"));
  /// One git call, never throwing: a non-zero exit is data here (a missing upstream and an
  /// unreachable remote are both part of the report, not a failure of the tool).
  async function git(cwd: string, args: string[], signal?: AbortSignal) {
    const r = await pi.exec("git", ["-C", cwd, ...args], { cwd: pi.cwd, signal });
    return {
      code: r.code,
      out: r.stdout.trim(),
      err: (r.stderr || r.stdout).trim().split("\n")[0] ?? "",
    };
  }

  /// Each core's newest ledger entry (the pull ledger is append-only, so the last line wins).
  function lastPulls(): Map<string, LedgerEntry> {
    const last = new Map<string, LedgerEntry>();
    const path = LEDGER_PATH;
    if (!existsSync(path)) return last;
    for (const line of readFileSync(path, "utf8").split("\n")) {
      try {
        const e = JSON.parse(line) as LedgerEntry;
        if (e?.name && e.from && e.to) last.set(e.name, e);
      } catch {
        // a torn or hand-edited line is skipped, not fatal
      }
    }
    return last;
  }

  /// op=mine: per core, the commits of its range whose subject is not already ours, with a shortstat.
  async function mine(wanted: readonly Core[], since: string | undefined, stat: boolean, signal?: AbortSignal) {
    const text = (t: string) => ({ content: [{ type: "text" as const, text: t }], details: { op: "mine", cores: [] } });
    const minable = wanted.filter((c) => !c.frozen);
    if (since && minable.length !== 1) return text("framework cores mine: --since needs --core naming exactly one core");
    if (!minable.length) return text(`framework cores mine: ${wanted.map((c) => c.name).join(", ")} is frozen (no remote) - nothing to mine`);

    const oursLog = await pi.exec("git", ["-C", OURS_DIR, "log", "--format=%s", ...OURS_REFS], { cwd: pi.cwd, signal });
    if (oursLog.code !== 0) return text(`framework cores mine: cannot read ${OURS_DIR} ${OURS_REFS.join(" ")}: ${oursLog.stderr.trim()}`);
    const ours = new Set(oursLog.stdout.split("\n").filter(Boolean));

    const pulls = lastPulls();
    const lines: string[] = [];
    let total = 0;
    const unrecorded: string[] = [];
    for (const core of minable) {
      const entry = pulls.get(core.name);
      const from = since || entry?.from;
      const to = since ? "HEAD" : entry?.to;
      if (!from || !to) {
        unrecorded.push(core.name);
        continue;
      }
      const range = `${from}..${to}`;
      const short = (sha: string) => (/^[0-9a-f]{40}$/.test(sha) ? sha.slice(0, 10) : sha);
      const label = `${short(from)}..${short(to)}${since ? "" : ` (pull ${entry!.date.slice(0, 10)})`}`;
      if ((await git(core.dir, ["merge-base", "--is-ancestor", from, to], signal)).code !== 0) {
        lines.push(`${core.name}  ${label}  range not connected (a depth-1 refresh dropped the history) - read ${short(to)} by hand`);
        continue;
      }
      const SEP = "\u001e";
      const log = await git(
        core.dir,
        ["log", "--no-merges", `--format=${SEP}%h\t%s`, stat ? "--stat=100" : "--shortstat", range],
        signal,
      );
      if (log.code !== 0) {
        lines.push(`${core.name}  ${label}  git log failed: ${log.err}`);
        continue;
      }
      const commits = log.out
        .split(SEP)
        .filter((c) => c.trim())
        .map((c) => {
          const [head, ...body] = c.split("\n");
          const [sha, ...subj] = head.split("\t");
          return { sha, subject: subj.join("\t"), body: body.map((l) => l.trimEnd()).filter(Boolean) };
        });
      const fork = commits.filter((c) => !ours.has(c.subject));
      total += fork.length;
      lines.push(`${core.name}  ${label}  ${commits.length} commit(s), ${fork.length} fork-only, ${commits.length - fork.length} already in ${OURS_REFS.join("/")}`);
      for (const c of fork) {
        if (stat) {
          lines.push(`  ${c.sha} ${c.subject}`);
          for (const l of c.body) lines.push(`      ${l.trim()}`);
        } else {
          const ss = (c.body.at(-1) ?? "")
            .replace(/ files? changed/, "f")
            .replace(/ insertions?\(\+\)/, "+")
            .replace(/ deletions?\(-\)/, "-")
            .replace(/,/g, "")
            .trim();
          lines.push(`  ${c.sha} ${c.subject}${ss ? `  (${ss})` : ""}`);
        }
      }
    }
    if (unrecorded.length) {
      lines.push(`no pull recorded in ${LEDGER_PATH}: ${unrecorded.join(", ")} (--core NAME --since <sha> mines one by hand)`);
    }
    lines.push("", `${minable.length - unrecorded.length} core(s) mined: ${total} fork-only commit(s)`);
    return text(lines.join("\n"));
  }

  return {
    name: "wow_update_third_party_cores",
    label: "Update third-party cores",
    description:
      "Update wowmidnight's read-only third-party reference checkouts - " +
      "third-party-cores/{RoleplayCore,Voidspark,stefalwow,LrdPsychoChains-WOW-HUB,Trinity-Bots,wow-midnight-server,azerothcore-wotlk}, the playerbots " +
      "module checked out under that fork's modules/, and the frozen (no remote, listed only) " +
      "RoleplayCore-12.1-ulatek - instead of hand-rolling git in a session. " +
      "It fetches every checkout and reports branch, upstream, behind/ahead, worktree dirt and " +
      "whether the checkout is still the one this project expects; `pull` (the default) then " +
      "updates the clean, expected ones that are behind (fast-forward, or a depth-1 mirror " +
      "refresh on the four top-level shallow clones), `status` stops after the report and writes nothing. " +
      "Anything dirty or diverged is reported, never discarded. `core` narrows the run to one of " +
      "them. `mine` lists, per core, the commits of its last pull whose subject is not already in " +
      "trinitycore's bots/origin/master (the fork-only work worth reading). " +
      "Not for `trinitycore/` (use ./update-trinitycore.sh).",
    parameters: pi.zod.object({
      op: pi.zod
        .enum([...OPS])
        .optional()
        .describe(
          "pull (default): fetch, then update what is behind, clean and expected · status: fetch and report only · " +
            "mine: the fork-only commits of each core's last pull",
        ),
      core: pi.zod
        .string()
        .optional()
        .describe(
          "Only this checkout - a name or part of one (RoleplayCore, Voidspark, stefalwow, LrdPsychoChains-WOW-HUB, Trinity-Bots, " +
            "azerothcore-wotlk, mod-playerbots, RoleplayCore-12.1-ulatek)",
        ),
      since: pi.zod
        .string()
        .optional()
        .describe("mine only, with `core` naming one checkout: mine <since>..HEAD instead of the ledger's last pull"),
      stat: pi.zod.boolean().optional().describe("mine only: add each commit's per-file stat"),
    }),

    async execute(toolCallId, params, onUpdate, _ctx, signal) {
      const op = params.op ?? "pull";
      const only = params.core?.trim().toLowerCase();
      const exact = CORES.filter((c) => c.name.toLowerCase() === only);
      const wanted = exact.length
        ? exact
        : CORES.filter((c) => !only || c.name.toLowerCase().includes(only) || c.dir.includes(only));

      if (!wanted.length) {
        return {
          content: [
            {
              type: "text",
              text: `framework cores: '${params.core}' is not one of this project's cores (${CORES.map((c) => c.name).join(", ")})`,
            },
          ],
          details: { op, cores: [] },
        };
      }

      if (op === "mine") return mine(wanted, params.since?.trim(), !!params.stat, signal);

      onUpdate?.({ content: [{ type: "text", text: `framework cores ${op}` }], details: { phase: "fetch" } });

      const reports: Report[] = [];
      for (const core of wanted) {
        const report: Report = {
          name: core.name,
          dir: core.dir,
          expectBranch: core.branch,
          present: false,
          branch: "",
          head: "",
          oldHead: "",
          behind: 0,
          ahead: 0,
          dirty: [],
          shallow: false,
          remoteOk: false,
          fetchError: "",
          problem: "",
          updated: "",
          subjects: [],
          frozen: !!core.frozen,
        };
        reports.push(report);

        if ((await git(core.dir, ["rev-parse", "--git-dir"], signal)).code !== 0) {
          report.problem = core.frozen
            ? "not here (a frozen local snapshot - no remote to clone it from)"
            : `not cloned here - git clone ${core.depth1 ? "--depth 1 " : ""}${core.url} ${core.dir}`;
          continue;
        }

        report.present = true;
        report.branch = (await git(core.dir, ["rev-parse", "--abbrev-ref", "HEAD"], signal)).out || "?";
        report.head = (await git(core.dir, ["rev-parse", "--short", "HEAD"], signal)).out || "?";
        report.oldHead = report.head;
        report.dirty = (await git(core.dir, ["status", "--porcelain"], signal)).out.split("\n").filter(Boolean);
        // No remote: nothing to fetch or pull (user 2026-10-16) - the snapshot is listed, not checked.
        if (core.frozen) continue;
        const oldFull = (await git(core.dir, ["rev-parse", "HEAD"], signal)).out;

        const remote = (await git(core.dir, ["remote", "get-url", "origin"], signal)).out;
        report.remoteOk = remote === core.url;
        if (!report.remoteOk) report.problem = `origin is '${remote || "(none)"}', expected '${core.url}'`;
        if (report.branch !== core.branch) {
          report.problem = report.problem
            ? `${report.problem}; on branch '${report.branch}', expected '${core.branch}'`
            : `on branch '${report.branch}', expected '${core.branch}'`;
        }

        report.shallow = (await git(core.dir, ["rev-parse", "--is-shallow-repository"], signal)).out === "true";

        // Fetch even for a checkout that failed the identity check: the report is about the
        // repository as it is, and a wrong remote is exactly what an operator has to see.
        const fetch = await git(core.dir, ["fetch", "--prune", "--quiet"], signal);
        if (fetch.code !== 0) report.fetchError = fetch.err;

        const upstream = (await git(core.dir, ["rev-parse", "--abbrev-ref", "@{u}"], signal)).out;
        const hasUpstream = !!upstream && upstream !== "@{u}" && report.branch !== "HEAD";
        if (!hasUpstream) {
          report.problem = report.problem || `no upstream tracking branch for '${report.branch}'`;
        } else if (report.shallow) {
          // A depth-1 clone has no common history to count against, and `rev-list` would report
          // the whole upstream history as "behind" (46 012 on stefalwow). The tip is the question.
          const tipMoved = (await git(core.dir, ["rev-parse", "HEAD"], signal)).out !==
            (await git(core.dir, ["rev-parse", "@{u}"], signal)).out;
          report.behind = tipMoved ? 1 : 0;
        } else {
          const counts = await git(core.dir, ["rev-list", "--left-right", "--count", "@{u}...HEAD"], signal);
          const [b, a] = counts.out.split(/\s+/);
          report.behind = Number(b ?? 0);
          report.ahead = Number(a ?? 0);
        }

        const updateable = op === "pull" && report.remoteOk && !report.problem && !report.dirty.length && report.behind > 0;

        if (updateable) {
          let take = await git(core.dir, ["merge", "--ff-only", "@{u}"], signal);
          let how = "fast-forwarded";

          // A depth-1 mirror cannot always *prove* the ancestry a fast-forward needs (the fetch
          // may bring the new tip alone), and a clean checkout of the expected remote and branch
          // has no local history to protect: refresh the mirror by depth instead.
          if (take.code !== 0 && report.shallow) {
            const deep = await git(core.dir, ["fetch", "--depth", "1", "origin", report.expectBranch], signal);
            take = deep.code !== 0 ? deep : await git(core.dir, ["reset", "--hard", "FETCH_HEAD"], signal);
            how = "depth-1 mirror reset";
          }

          if (take.code === 0) {
            report.head = (await git(core.dir, ["rev-parse", "--short", "HEAD"], signal)).out;
            report.updated = `${how} -> @${report.head}`;
            report.subjects = (
              await git(
                core.dir,
                ["log", "--oneline", "--no-decorate", "-n", String(MAX_SUBJECTS), `${report.oldHead}..HEAD`],
                signal,
              )
            ).out
              .split("\n")
              .filter(Boolean);
            report.behind = 0;

            // The ledger `mine` reads its range from; a write failure must not undo the pull.
            const newFull = (await git(core.dir, ["rev-parse", "HEAD"], signal)).out;
            const entry: LedgerEntry = { date: new Date().toISOString(), name: core.name, from: oldFull, to: newFull };
            try {
              appendFileSync(LEDGER_PATH, `${JSON.stringify(entry)}\n`);
            } catch (e) {
              report.updated += ` (ledger not written: ${(e as Error).message})`;
            }
          } else {
            report.updated = `refused: ${take.err || "not a fast-forward"}`;
          }
        } else if (op === "pull" && report.behind > 0) {
          report.updated = "skipped (dirty, diverged, or not this project's checkout)";
        }
      }

      const lines: string[] = [];
      for (const r of reports) {
        if (!r.present) {
          lines.push(`${r.name}  ${r.dir}  absent: ${r.problem}`);
          continue;
        }
        if (r.frozen) {
          lines.push(
            `${r.name}  ${r.dir}  ${r.branch} @${r.head}  frozen (no remote)` +
              (r.dirty.length ? `  DIRTY ${r.dirty.length} file(s)` : "  clean"),
          );
          continue;
        }
        lines.push(
          `${r.name}  ${r.dir}  ${r.branch} @${r.head}${r.shallow ? " (shallow)" : ""}  behind ${r.behind} ahead ${r.ahead}` +
            (r.dirty.length ? `  DIRTY ${r.dirty.length} file(s)` : "  clean") +
            (r.remoteOk && r.branch === r.expectBranch && !r.fetchError ? "" : "  CHECK"),
        );
        if (r.fetchError) lines.push(`  fetch failed: ${r.fetchError}`);
        if (r.problem) lines.push(`  ${r.problem}`);
        if (r.dirty.length) {
          lines.push(`  modified, left alone: ${r.dirty.slice(0, MAX_DIRTY_PATHS).join(", ")}`);
          if (r.dirty.length > MAX_DIRTY_PATHS) lines.push(`  ... and ${r.dirty.length - MAX_DIRTY_PATHS} more`);
        }
        if (r.updated) lines.push(`  ${r.updated}`);
        for (const s of r.subjects) lines.push(`    ${s}`);
      }

      const updated = reports.filter((r) => r.head !== r.oldHead).length;
      const behind = reports.filter((r) => r.behind > 0).length;
      const problems = reports.filter(
        (r) => !r.present || (!r.frozen && (!r.remoteOk || !!r.problem || !!r.fetchError)),
      ).length;
      lines.push(
        "",
        `${reports.length} core(s): ${updated} updated, ${behind} still behind, ${problems} needing attention` +
          (op === "pull" ? "" : " - run it without op (or op=pull) to take the clean ones"),
      );

      return {
        content: [{ type: "text", text: lines.join("\n") }],
        details: { op, updated, behind, problems, cores: reports },
      };
    },
  };
};

export default factory;
