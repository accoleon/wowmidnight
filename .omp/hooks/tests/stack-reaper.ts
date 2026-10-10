import { existsSync, chmodSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import hook from "../pre/stack-reaper.ts";

/**
 * Selftest for the stack-reaper session-start hook - same shape as `.omp/hooks/tests/noise-guard.ts`
 * (stub `pi`, captured handler, no session, no model).
 *
 * Run from anywhere:
 *
 *     bun run .omp/hooks/tests/stack-reaper.ts
 *
 * The hook is driven against a throwaway fixture root, because every rule it has is about that root:
 * the `stack.sh` guard (it must stay inert outside this repository), the report filter (it speaks when
 * `stack.sh rm --stale` said `reaped N` with N > 0, or left a held stack, `held N` with N > 0) and the
 * detach (it must NOT await the sweep).
 *
 * The fixture `stack.sh` sleeps before printing, which is what makes the detach observable: an
 * implementation that awaited the sweep would already hold the report when the handler returns, so
 * `messages` would be non-empty at that point.
 */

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
  console.error("stack-reaper registered no session_start handler");
  process.exit(1);
}

const REPO = process.cwd();
const FIXTURES = mkdtempSync(join(tmpdir(), "stack-reaper."));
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
/** Poll until `cond`, for a detached child whose work is not awaited by the hook. */
const waitFor = async (cond: () => boolean, ms = 5000) => {
  const until = Date.now() + ms;
  while (Date.now() < until) {
    if (cond()) return true;
    await sleep(20);
  }
  return cond();
};

/** A root holding a fake `stack.sh` that sleeps, prints a sweep summary, then marks itself done. */
const fixture = (name: string, reaped: number, held = 0) => {
  const dir = join(FIXTURES, name);
  mkdirSync(dir, { recursive: true });
  const heldLine =
    held > 0
      ? `echo "keeping 'heldslice' held (awaiting review, 5h old): item N - release/rm"\n`
      : "";
  writeFileSync(
    join(dir, "stack.sh"),
    `#!/usr/bin/env bash\nsleep 0.3\n${heldLine}echo "stale sweep (2h): reaped ${reaped}, kept 0, held ${held}"\ntouch .sweep-done\n`,
  );
  chmodSync(join(dir, "stack.sh"), 0o755);
  return dir;
};

try {
  // ---- 1. outside this repository it must not sweep at all ---------------------------------------
  const plain = join(FIXTURES, "not-a-repo");
  mkdirSync(plain, { recursive: true });
  process.chdir(plain);
  messages.length = 0;
  handler();
  await sleep(200);
  if (messages.length === 0 && !existsSync(join(plain, ".sweep-done"))) console.log("ok   no stack.sh -> no sweep, no message");
  else bad("no stack.sh -> no sweep, no message", `messages=${messages.length} done=${existsSync(join(plain, ".sweep-done"))}`);

  // ---- 2. a sweep that reaped nothing stays quiet --------------------------------------------------
  const none = fixture("reaped-none", 0);
  process.chdir(none);
  messages.length = 0;
  handler();
  if (!(await waitFor(() => existsSync(join(none, ".sweep-done"))))) bad("reaped 0 -> no message", "the fixture sweep never finished");
  else {
    await sleep(300); // the child has exited by now; a report would have been delivered
    if (messages.length === 0) console.log("ok   reaped 0 -> no message");
    else bad("reaped 0 -> no message", JSON.stringify(messages));
  }

  // ---- 3. a real reap is reported, and the handler did not wait for it -----------------------------
  const two = fixture("reaped-two", 2);
  process.chdir(two);
  messages.length = 0;
  const returned = handler();
  const atReturn = messages.length; // an awaited sweep would already have reported here
  if (atReturn === 0) console.log("ok   detached: the handler returned before the sweep reported");
  else bad("detached: the handler returned before the sweep reported", `${atReturn} message(s) at return`);
  if (!(returned instanceof Promise)) console.log("ok   detached: session_start handler is synchronous");
  else bad("detached: session_start handler is synchronous", "handler returned a promise");
  if (await waitFor(() => messages.length > 0)) {
    const [m] = messages;
    if (messages.length === 1 && m?.customType === "stack-reaper" && /reaped 2/.test(m?.content ?? "") && m?.display === true)
      console.log("ok   reaped 2 -> exactly one displayed stack-reaper message");
    else bad("reaped 2 -> exactly one displayed stack-reaper message", JSON.stringify(messages));
  } else bad("reaped 2 -> exactly one displayed stack-reaper message", "no message within 5s");

  // ---- 4. a held stack is skipped by the sweep, but reported as pending review (roadmap 430) -----
  const heldRoot = fixture("held-one", 0, 1);
  process.chdir(heldRoot);
  messages.length = 0;
  handler();
  if (!(await waitFor(() => existsSync(join(heldRoot, ".sweep-done"))))) {
    bad("held 1 -> pending-review message", "the fixture sweep never finished");
  } else if (await waitFor(() => messages.length > 0)) {
    const [m] = messages;
    if (messages.length === 1 && m?.customType === "stack-reaper" && /held 1/.test(m?.content ?? "") && m?.display === true)
      console.log("ok   held 1 -> exactly one displayed pending-review message");
    else bad("held 1 -> exactly one displayed pending-review message", JSON.stringify(messages));
  } else bad("held 1 -> exactly one displayed pending-review message", "no message within 5s");
} finally {
  process.chdir(REPO);
  rmSync(FIXTURES, { recursive: true, force: true });
}

console.log(failures === 0 ? "OK stack-reaper: 4 cases" : `FAIL stack-reaper: ${failures} case(s) failed`);
process.exit(failures === 0 ? 0 : 1);
