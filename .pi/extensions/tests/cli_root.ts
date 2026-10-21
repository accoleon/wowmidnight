import { existsSync } from "node:fs";
import { join } from "node:path";

import { findRepoRoot, isTimeoutCode } from "../lib/cli.ts";

/**
 * Selftest for `lib/cli.ts`'s root resolution - the ONE helper every `.pi/extensions/wow_*.ts` shim uses.
 *
 * The failure it locks out (roadmap 383): `wow_client` discovered its op table by walking up from
 * `pi.cwd`, but executed `./client.sh` with `cwd: pi.cwd`. From a slice tree (`stacks/active/<n>/tree`)
 * discovery found the table and execution hit `ENOENT`. Discovery and execution must resolve the same
 * root, once, and that root is found from the *caller's cwd* - root, a nested directory, or a
 * worktree-like path.
 *
 * Run: `bun run .pi/extensions/tests/cli_root.ts` (from any cwd). Prints `ROOT <path>` for the shell
 * contract test, which compares the path across the cwds.
 */

let failed = 0;
function ok(name: string, cond: boolean, extra = ""): void {
  console.log(`${cond ? "PASS" : "FAIL"}  ${name}${cond || !extra ? "" : `\n      ${extra}`}`);
  if (!cond) failed = 1;
}

const cwd = process.cwd();
const root = findRepoRoot(cwd);
const expected = process.env.EXPECTED_ROOT;

ok("findRepoRoot resolves from cwd", root !== undefined, cwd);
if (root !== undefined) {
  ok("resolved root holds client.sh and stack.sh", existsSync(join(root, "client.sh")) && existsSync(join(root, "stack.sh")), root);
}
ok("isTimeoutCode(124) is true", isTimeoutCode(124) === true);
ok("isTimeoutCode(137) is true (timeout -k SIGKILL)", isTimeoutCode(137) === true);
ok("isTimeoutCode(1) is false", isTimeoutCode(1) === false);
ok("isTimeoutCode(0) is false", isTimeoutCode(0) === false);

if (expected !== undefined) {
  ok("resolved root equals EXPECTED_ROOT", root === expected, `${root} vs ${expected}`);
}
if (root !== undefined) console.log(`ROOT ${root}`);
process.exit(failed);
