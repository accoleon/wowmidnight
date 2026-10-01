/**
 * wow_isolate - a cheap isolated checkout of THIS (tooling) repository, for a worker that must not
 * edit the shared working copy.
 *
 * Why it exists: omp's own `isolated: true` cannot be used in this repo. Its copy backend walks
 * git-*ignored* trees - its recorded failure is `FICLONE …/mysql/auto.cnf: Permission denied`
 * (2026-09-30) - and this checkout holds ~165 GB of them (`client/` 126 GB, `data/` 30 GB, `mysql/`,
 * `tdb/`, `logs/`, `stacks/`), so an isolation that copies either fails or costs minutes. A
 * `git worktree` of the same revision is **30 ms / 13 MB / 355 tracked files** (measured
 * 2026-10-01 with this tool): it carries the commit tree and no ignored byte.
 *
 * What a worktree is NOT: a working stack. `trinitycore/`, `client/`, `data/`, `mysql/`, `tdb/`,
 * `logs/` and `stacks/` are all ignored, so they are absent by design. A worker that needs to *run*
 * the stack (compose, a live DB, the game client) belongs in the main checkout, and a worker that
 * needs a real server run is a `wow_slice` job (`stacks/active/<name>/`, its own stack). This tool
 * is for `tools/**`, `dev-tools/**`, `docs/**` and `.omp/**` edits plus the checks that need no
 * runtime (`tools/build/tests/selftest.sh`, `bun build`, `tools/sql-migration/wow-sql-migration`).
 *
 * It is deliberately unable to touch the live surface: the runtime trees, the stacks, `configs/*.conf`,
 * `docker-compose.yml` and the databases are outside the worktree by construction, and the only
 * git writes it makes are the worktree registration and the `isolate/<slug>` branch it created.
 *
 * `trinitycore/` is a different repository (the framework clone, whose `slice/*` branches are
 * `stack.sh`'s business) - the tool refuses to run against it rather than confuse the two.
 *
 *   op=create name=<slug> [ref=<rev>]   a worktree at `.omp/worktrees/<slug>` on `isolate/<slug>`
 *   op=list                             every worktree of this repository, ours marked
 *   op=remove name=<slug> [force]       remove it and its branch; refuses an uncommitted tree
 */

import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";

const SLUG = /^[a-z0-9][a-z0-9._-]*$/;
const DIR = ".omp/worktrees";
const PREFIX = "isolate/";

type Worktree = { path: string; branch: string; head: string; ours: boolean };

const factory: CustomToolFactory = (pi) => {
  async function git(args: string[], cwd: string, signal?: AbortSignal) {
    const r = await pi.exec("git", args, { cwd, signal });
    return { code: r.code, out: r.stdout.trimEnd(), err: (r.stderr || "").trim() };
  }

  function parse(listing: string, root: string): Worktree[] {
    const out: Worktree[] = [];
    for (const block of listing.split("\n\n")) {
      const lines = block.split("\n").filter(Boolean);
      const path = lines.find((l) => l.startsWith("worktree "))?.slice("worktree ".length);
      if (path === undefined) continue;
      const head = lines.find((l) => l.startsWith("HEAD "))?.slice("HEAD ".length) ?? "?";
      const branch =
        lines.find((l) => l.startsWith("branch refs/heads/"))?.slice("branch refs/heads/".length) ??
        "(detached)";
      out.push({ path, branch, head, ours: path === `${root}/${DIR}` || path.startsWith(`${root}/${DIR}/`) });
    }
    return out;
  }

  return {
    name: "wow_isolate",
    label: "Isolated worktree",
    description:
      "A cheap isolated checkout of the tooling repository for a worker that must not edit the shared " +
      "working copy: `op=create name=<slug>` makes a `git worktree` at `.omp/worktrees/<slug>` on " +
      "branch `isolate/<slug>` (30 ms / 13 MB / 355 files - measured; the ignored runtime trees " +
      "are absent by design, so the tool edits `tools/**`, `dev-tools/**`, `docs/**`, `.omp/**` and " +
      "the checks that need no runtime). `op=list` shows every worktree of this repository; " +
      "`op=remove name=<slug> [force]` removes one and its branch, refusing an uncommitted tree. " +
      "Use it instead of omp's `isolated: true`, whose copy backend walks the ~165 GB of ignored " +
      "runtime trees. It never touches the live surface (stacks, configs, DB, docker), and it refuses " +
      "to run against the `trinitycore/` clone - a slice tree is `./stack.sh new`'s job.",
    parameters: pi.zod.object({
      op: pi.zod
        .enum(["create", "list", "remove"])
        .describe("create: make a worktree · list: show them · remove: delete one and its branch"),
      name: pi.zod
        .string()
        .optional()
        .describe("create/remove: the slug (lowercase letters, digits, `-._`; no slashes)"),
      ref: pi.zod
        .string()
        .optional()
        .describe("create only: the revision to branch from; default the repository's HEAD"),
      force: pi.zod
        .boolean()
        .optional()
        .describe("remove only: remove even when the worktree has uncommitted changes"),
    }),

    async execute(toolCallId, params, onUpdate, _ctx, signal) {
      const op = params.op;
      const t0 = performance.now();

      const top = await git(["rev-parse", "--show-toplevel"], pi.cwd, signal);
      if (top.code !== 0) {
        return {
          content: [{ type: "text", text: `wow_isolate: not inside a git repository (${top.err || pi.cwd})` }],
          details: { op, error: "no repository" },
        };
      }
      const root = top.out;
      if (root.endsWith("/trinitycore")) {
        return {
          content: [
            {
              type: "text",
              text:
                "wow_isolate: this is the framework clone (`trinitycore/`), not the tooling repository.\n" +
                "Its `slice/*` trees belong to `./stack.sh new <name>`; this tool isolates the tooling repo.",
            },
          ],
          details: { op, error: "wrong repository" },
        };
      }

      if (op === "list") {
        const wt = parse((await git(["worktree", "list", "--porcelain"], root, signal)).out, root);
        const lines = [`${wt.length} worktree(s) of ${root}`];
        for (const w of wt) {
          lines.push(
            `  ${w.ours ? "ours  " : "      "}${w.path.replace(`${root}/`, "")}  ${w.branch}  ${w.head.slice(0, 12)}`,
          );
        }
        if (!wt.some((w) => w.ours)) lines.push("", `no ${DIR}/* worktree - \`op=create name=<slug>\` makes one`);
        return { content: [{ type: "text", text: lines.join("\n") }], details: { op, worktrees: wt } };
      }

      const name = typeof params.name === "string" ? params.name : "";
      if (!SLUG.test(name)) {
        return {
          content: [{ type: "text", text: `wow_isolate ${op}: \`name\` must match ${String(SLUG)} (got '${name}')` }],
          details: { op, error: "bad name" },
        };
      }
      const path = `${root}/${DIR}/${name}`;
      const branch = `${PREFIX}${name}`;

      if (op === "create") {
        const ref = typeof params.ref === "string" && params.ref ? params.ref : "HEAD";
        const rev = await git(["rev-parse", "--verify", `${ref}^{commit}`], root, signal);
        if (rev.code !== 0) {
          return {
            content: [{ type: "text", text: `wow_isolate create: '${ref}' is not a commit (${rev.err || rev.code})` }],
            details: { op, error: "bad ref" },
          };
        }
        // A hand-deleted worktree leaves its registration behind and would fail the add.
        await git(["worktree", "prune"], root, signal);

        onUpdate?.({ content: [{ type: "text", text: `worktree add ${DIR}/${name}` }], details: { phase: "add" } });
        const added = await git(["worktree", "add", "-b", branch, path, ref], root, signal);
        if (added.code !== 0) {
          return {
            content: [
              {
                type: "text",
                text:
                  `wow_isolate create: \`git worktree add -b ${branch} ${path} ${ref}\` failed:\n` +
                  `${added.err || added.code}`,
              },
            ],
            details: { op, error: "add failed", path, branch },
          };
        }

        const files = (await git(["ls-files"], path, signal)).out.split("\n").filter(Boolean).length;
        const size = await pi.exec("du", ["-sh", path], { cwd: root, signal });
        const ms = Math.round(performance.now() - t0);
        return {
          content: [
            {
              type: "text",
              text: [
                `isolated worktree ready in ${ms} ms`,
                `  path   ${path}`,
                `  branch ${branch} @ ${rev.out.slice(0, 12)}`,
                `  files  ${files} tracked${size.code === 0 ? `, ${size.stdout.trim().split("\t")[0]} on disk` : ""}`,
                "",
                "Work there with that path as cwd. `trinitycore/`, `client/`, `data/`, `mysql/`, `tdb/`,",
                "`logs/` and `stacks/` are absent by design - the checks that need no runtime",
                "(`tools/build/tests/selftest.sh`, `bun build`, the migration checker) all run.",
                `Reap it when the work is in: \`op=remove name=${name}\`.`,
              ].join("\n"),
            },
          ],
          details: { op, path, branch, ref: rev.out, files, ms },
        };
      }

      // op === "remove"
      const wt = parse((await git(["worktree", "list", "--porcelain"], root, signal)).out, root);
      const target = wt.find((w) => w.path === path);
      if (target === undefined) {
        return {
          content: [{ type: "text", text: `wow_isolate remove: no worktree at ${path} (\`op=list\` shows them)` }],
          details: { op, error: "no such worktree", path },
        };
      }
      const dirty = (await git(["status", "--porcelain"], path, signal)).out.split("\n").filter(Boolean);
      if (dirty.length && params.force !== true) {
        return {
          content: [
            {
              type: "text",
              text:
                `wow_isolate remove: ${DIR}/${name} has ${dirty.length} uncommitted change(s) - commit them ` +
                `(they are the only copy) or pass \`force: true\`:\n` +
                dirty.slice(0, 20).join("\n"),
            },
          ],
          details: { op, error: "dirty", path, dirty: dirty.length },
        };
      }

      const args = ["worktree", "remove", path];
      if (params.force === true) args.push("--force");
      const removed = await git(args, root, signal);
      if (removed.code !== 0) {
        return {
          content: [{ type: "text", text: `wow_isolate remove: ${removed.err || removed.code}` }],
          details: { op, error: "remove failed", path },
        };
      }
      const branchGone = await git(["branch", "-D", branch], root, signal);
      return {
        content: [
          {
            type: "text",
            text:
              `removed ${DIR}/${name}${dirty.length ? ` (${dirty.length} uncommitted change(s) discarded)` : ""}` +
              `\nbranch ${branch}: ${branchGone.code === 0 ? "deleted" : `not deleted (${branchGone.err || branchGone.code})`}`,
          },
        ],
        details: { op, path, branch, discarded: dirty.length },
      };
    },
  };
};

export default factory;
