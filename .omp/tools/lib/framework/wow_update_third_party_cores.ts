/**
 * wow_update_third_party_cores - refresh the wowmidnight reference mines from their upstreams.
 *
 * This repository keeps six read-only third-party checkouts for reading, each a clone of
 * somebody else's repository with nothing of ours in it:
 *
 *   third-party-cores/RoleplayCore             github.com/KamiliaBlow/RoleplayCore           master
 *   third-party-cores/Voidspark                github.com/Nasris8583/Voidspark              main
 *   third-party-cores/stefalwow                github.com/stevebone/StefalWoW               master, depth-1
 *   third-party-cores/FoundryCoreRepack        github.com/stevebone/FoundryCoreRepack       main, depth-1
 *   third-party-cores/azerothcore-wotlk        github.com/mod-playerbots/azerothcore-wotlk  Playerbot, depth-1
 *     └── modules/mod-playerbots               github.com/mod-playerbots/mod-playerbots     master, depth-1
 *
 * They are gitignored and never built; refreshing one is a `git fetch` plus an update of the
 * branch, and doing that by hand, session after session, is how a one-off script gets written
 * instead. So this is the sanctioned entry point, and it is deliberately not a generic git
 * finder - it knows these six checkouts, their upstream URLs and their branches, checks each
 * one against them, and touches nothing that does not match:
 *
 *   op=pull (default)    fetch every core, then update the clean, expected ones that are behind
 *   op=status            that fetch and report only - nothing is written
 *
 * The update is `git merge --ff-only @{u}`, with one fallback: a depth-1 mirror cannot always
 * prove the ancestry a fast-forward needs (the fetch may bring the new tip alone), and the four
 * shallow clones are exactly that - so there a refusal is followed by `git fetch --depth 1` +
 * `git reset --hard FETCH_HEAD`, which is what a mirror is for. (A `rev-list` count on a shallow
 * clone is meaningless - it reports the whole upstream history as "behind", 46 012 on stefalwow -
 * so those four compare tips instead.) Every update requires: the worktree clean, `origin` the
 * expected URL, the branch the expected one. A core with local commits, modifications or a
 * different remote is reported and left alone - a human put that there, and discarding it is not
 * this tool's business.
 *
 * One thing it does NOT touch, deliberately: `trinitycore/`, the framework's own source tree, which
 * has its own updater, `./update-trinitycore.sh` (it fast-forwards `master` and reports the `bots`
 * branch's distance from it).
 *
 * A pull moves a core's HEAD, and the findings under `docs/history/third-party-cores-*.md` quote the HEAD
 * they were read at - so an update reports which of those documents still name the old sha.
 */

import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";

/// This concern's op vocabulary; `wow_framework.ts` derives its `<concern>.<verb>` list from it.
export const OPS = ["pull", "status"] as const;

/// The project's cores, as this repository knows them: path, upstream URL and branch.
/// `depth1` is how the three mirrors were cloned (a depth-1 clone cannot fast-forward).
const CORES = [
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
    name: "FoundryCoreRepack",
    dir: "third-party-cores/FoundryCoreRepack",
    url: "https://github.com/stevebone/FoundryCoreRepack.git",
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
] as const;

/// Where the findings live, so an update can name the documents that pin the old HEAD.
const FINDINGS_DIR = "docs/history";
const MAX_SUBJECTS = 5;
const MAX_DIRTY_PATHS = 3;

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
  pinnedIn: string[];
};

const factory: CustomToolFactory = (pi) => {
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

  return {
    name: "wow_update_third_party_cores",
    label: "Update third-party cores",
    description:
      "Update wowmidnight's six read-only third-party reference checkouts - " +
      "third-party-cores/{RoleplayCore,Voidspark,stefalwow,FoundryCoreRepack,azerothcore-wotlk} and the playerbots " +
      "module checked out under that fork's modules/ - instead of hand-rolling git in a session. " +
      "It fetches every checkout and reports branch, upstream, behind/ahead, worktree dirt and " +
      "whether the checkout is still the one this project expects; `pull` (the default) then " +
      "updates the clean, expected ones that are behind (fast-forward, or a depth-1 mirror " +
      "refresh on the four shallow clones), `status` stops after the report and writes nothing. " +
      "Anything dirty or diverged is reported, never discarded. `core` narrows the run to one of " +
      "them. Not for `trinitycore/` (use ./update-trinitycore.sh).",
    parameters: pi.zod.object({
      op: pi.zod
        .enum([...OPS])
        .optional()
        .describe("pull (default): fetch, then update what is behind, clean and expected · status: fetch and report only"),
      core: pi.zod
        .string()
        .optional()
        .describe("Only this checkout - a name or part of one (RoleplayCore, Voidspark, stefalwow, FoundryCoreRepack, azerothcore-wotlk, mod-playerbots)"),
    }),

    async execute(toolCallId, params, onUpdate, _ctx, signal) {
      const op = params.op ?? "pull";
      const only = params.core?.trim().toLowerCase();
      const wanted = CORES.filter((c) => !only || c.name.toLowerCase().includes(only) || c.dir.includes(only));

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
          pinnedIn: [],
        };
        reports.push(report);

        if ((await git(core.dir, ["rev-parse", "--git-dir"], signal)).code !== 0) {
          report.problem = `not cloned here - git clone ${core.depth1 ? "--depth 1 " : ""}${core.url} ${core.dir}`;
          continue;
        }

        report.present = true;
        report.branch = (await git(core.dir, ["rev-parse", "--abbrev-ref", "HEAD"], signal)).out || "?";
        report.head = (await git(core.dir, ["rev-parse", "--short", "HEAD"], signal)).out || "?";
        report.oldHead = report.head;

        const remote = (await git(core.dir, ["remote", "get-url", "origin"], signal)).out;
        report.remoteOk = remote === core.url;
        if (!report.remoteOk) report.problem = `origin is '${remote || "(none)"}', expected '${core.url}'`;
        if (report.branch !== core.branch) {
          report.problem = report.problem
            ? `${report.problem}; on branch '${report.branch}', expected '${core.branch}'`
            : `on branch '${report.branch}', expected '${core.branch}'`;
        }

        report.dirty = (await git(core.dir, ["status", "--porcelain"], signal)).out.split("\n").filter(Boolean);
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

            // The findings quote the HEAD they were read at; name the documents that pin it.
            const grep = await pi.exec("grep", ["-rl", report.oldHead, FINDINGS_DIR], { cwd: pi.cwd, signal });
            report.pinnedIn = grep.stdout.split("\n").filter(Boolean);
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
        for (const doc of r.pinnedIn) lines.push(`  note: ${doc} still names @${r.oldHead}`);
      }

      const updated = reports.filter((r) => r.head !== r.oldHead).length;
      const behind = reports.filter((r) => r.behind > 0).length;
      const problems = reports.filter((r) => !r.present || !r.remoteOk || !!r.problem || !!r.fetchError).length;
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
