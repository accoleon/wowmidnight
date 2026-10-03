import { existsSync, mkdirSync, mkdtempSync, rmSync, utimesSync, writeFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";
import hook from "../pre/wt-reaper.ts";

/**
 * Selftest for the wt-reaper session-start hook - same shape as `.omp/hooks/tests/noise-guard.ts`
 * (stub `pi`, captured handler, no session, no model).
 *
 * Run from anywhere:
 *
 *     bun run .omp/hooks/tests/wt-reaper.ts
 *
 * The fixture home has to exist before the runtime starts: the hook resolves `~/.omp/wt` through
 * `node:os` `homedir()`, and that reads `$HOME` once, at process start (mutating `process.env.HOME`
 * afterwards does not move it). So the test re-executes itself once with `HOME` pointing at a
 * throwaway directory and `WT_REAPER_TEST_HOME` telling the child it is the real run; the child drives
 * the real hook against that home, and the parent forwards its exit code.
 *
 * The cases are the hook's three guards: a mirror older than the 2 h threshold is removed (detached
 * `rm -rf`, so the child polls for it), a young mirror is kept, and an old directory that is not a
 * mirror of *this* repository (no `m/stack.sh`) is kept.
 */

const FIXTURE_HOME = process.env.WT_REAPER_TEST_HOME;
if (FIXTURE_HOME === undefined) {
  const home = mkdtempSync(join(tmpdir(), "wt-reaper-home."));
  const child = spawnSync(process.execPath, [import.meta.path], {
    env: { ...process.env, HOME: home, WT_REAPER_TEST_HOME: home },
    stdio: "inherit",
  });
  rmSync(home, { recursive: true, force: true });
  process.exit(child.status ?? 1);
}

if (homedir() !== FIXTURE_HOME) {
  console.error(`wt-reaper selftest: homedir() is ${homedir()}, not the fixture home ${FIXTURE_HOME}`);
  process.exit(1);
}

type StartHandler = () => unknown;
type Message = { customType?: string; content?: string; display?: boolean };

const registered: StartHandler[] = [];
const messages: Message[] = [];
(hook as unknown as (pi: unknown) => void)({
  on: (event: string, h: StartHandler) => {
    if (event === "session_start") registered.push(h);
  },
  logger: { info: () => {}, warn: () => {} },
  sendMessage: (m: Message) => messages.push(m),
});

const handler = registered[0];
if (handler === undefined) {
  console.error("wt-reaper registered no session_start handler");
  process.exit(1);
}

const REPO = process.cwd();
const REPO_FIXTURE = mkdtempSync(join(tmpdir(), "wt-reaper-repo."));
let failures = 0;
const bad = (what: string, detail: string) => {
  failures++;
  console.log(`FAIL ${what} :: ${detail}`);
};
const sleep = (ms: number) => {
  const { promise, resolve } = Promise.withResolvers<void>();
  setTimeout(resolve, ms);
  return promise;
};
/** Poll until `cond`, for the detached `rm -rf` the hook starts. */
const waitFor = async (cond: () => boolean, ms = 5000) => {
  const until = Date.now() + ms;
  while (Date.now() < until) {
    if (cond()) return true;
    await sleep(20);
  }
  return cond();
};

/** A `~/.omp/wt/<name>` mirror; `ageMs` is stamped on the mirror dir after its children exist. */
const mirror = (name: string, ageMs: number, stackSh: boolean) => {
  const dir = join(FIXTURE_HOME, ".omp", "wt", name);
  mkdirSync(join(dir, "m"), { recursive: true });
  if (stackSh) writeFileSync(join(dir, "m", "stack.sh"), "#!/usr/bin/env bash\n");
  const t = new Date(Date.now() - ageMs);
  utimesSync(dir, t, t);
  return dir;
};

const OLD = 3 * 60 * 60 * 1000; // beyond the hook's 2 h threshold
const stale = mirror("stale", OLD, true);
const young = mirror("young", 0, true);
const foreign = mirror("foreign", OLD, false); // old, but not a mirror of this repository

try {
  // The hook stays inert outside this repository, so give it a root that looks like one.
  writeFileSync(join(REPO_FIXTURE, "stack.sh"), "#!/usr/bin/env bash\n");
  process.chdir(REPO_FIXTURE);

  handler();

  const [m] = messages;
  if (messages.length === 1 && m?.customType === "wt-reaper" && /removing 1 stale isolate mirror/.test(m?.content ?? ""))
    console.log("ok   one stale mirror -> one wt-reaper message");
  else bad("one stale mirror -> one wt-reaper message", JSON.stringify(messages));

  if (await waitFor(() => !existsSync(stale))) console.log("ok   a mirror older than 2 h is removed");
  else bad("a mirror older than 2 h is removed", stale);

  await sleep(200); // let any (wrong) removal land before checking the survivors
  if (existsSync(young)) console.log("ok   a young mirror survives");
  else bad("a young mirror survives", young);
  if (existsSync(foreign)) console.log("ok   an old non-repository mirror survives");
  else bad("an old non-repository mirror survives", foreign);
} finally {
  process.chdir(REPO);
  rmSync(REPO_FIXTURE, { recursive: true, force: true });
}

console.log(failures === 0 ? "OK wt-reaper: 3 cases" : `FAIL wt-reaper: ${failures} case(s) failed`);
process.exit(failures === 0 ? 0 : 1);
