#!/usr/bin/env bun
/**
 * cherry - `git cherry <upstream> <branch>` from the persistent patch-id cache (`cherryRows` in
 * framework/lib/guards.mjs): one `+ <sha>` or `- <sha>` row per commit of the branch the upstream cannot reach.
 * `git cherry` hashes every commit on both sides on each call, about 40 s for a branch cut before a rebase of `bots`.
 *
 *   bun tools/stack/cherry.mjs <repo dir> <upstream> <branch>
 *
 * Exit 0 = the rows are complete (none = no such commit); 1 = a revision or a git read failed; 2 = usage.
 */
import { resolve } from "node:path";
import { cherryRows, makeRunner } from "../../framework/lib/guards.mjs";

const [dir, upstream, branch] = process.argv.slice(2);
if (!branch) {
  process.stderr.write("usage: cherry.mjs <repo dir> <upstream> <branch>\n");
  process.exit(2);
}
const tree = resolve(dir);
const runner = makeRunner(tree, { tree });
// `cherryRows` reads a failed git call as "no commits", which a caller would take for "landed": count first.
const own = runner.gitc(["rev-list", "--count", "--no-merges", branch, `^${upstream}`]);
if (own.code !== 0) {
  process.stderr.write(`cherry: ${own.err}\n`);
  process.exit(1);
}
const rows = cherryRows(runner, upstream, [branch])[0].split("\n").filter(Boolean).map((l) => l.split(" ").slice(0, 2).join(" "));
if (rows.length !== Number(own.out)) {
  process.stderr.write(`cherry: read ${rows.length} of ${own.out} commits\n`);
  process.exit(1);
}
if (rows.length) process.stdout.write(`${rows.join("\n")}\n`);
