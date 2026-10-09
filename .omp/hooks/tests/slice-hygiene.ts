import { chmodSync, existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import hook, { hygieneSignal } from "../pre/slice-hygiene.ts";

/**
 * Selftest for the slice-hygiene session-start hook - the same shape as `.omp/hooks/tests/wt-reaper.ts`:
 * drive the real hook through a fake HookAPI and assert what it did.
 *
 * The decision half is `hygieneSignal`, a pure function driven here with the exact text
 * `framework/work.sh hygiene` prints. The acting half is a detached `bash -lc` of that command, so the
 * fixtures are repos whose `framework/work.sh` is a stub printing a canned report and touching `ran` -
 * the touch is what makes the negative cases deterministic instead of a sleep.
 */

type StartHandler = () => unknown;
type Message = { customType?: string; content?: string; display?: boolean };

let failures = 0;
let cases = 0;
const check = (what: string, cond: boolean, detail = "") => {
  cases++;
  if (cond) console.log(`PASS  ${what}`);
  else {
    failures++;
    console.log(`FAIL  ${what} :: ${detail}`);
  }
};
const sleep = (ms: number) => {
  const { promise, resolve } = Promise.withResolvers<void>();
  setTimeout(resolve, ms);
  return promise;
};
/** Poll until `cond`, for the detached scan the hook starts. */
const waitFor = async (cond: () => boolean, ms = 8000) => {
  const until = Date.now() + ms;
  while (Date.now() < until) {
    if (cond()) return true;
    await sleep(20);
  }
  return cond();
};

// ---------------------------------------------------------------------------------------------
// 1. the pure decision: the only thing between a scan and a session-start message
// ---------------------------------------------------------------------------------------------

/** Byte-for-byte what `framework/work.sh hygiene` prints, since that is what the hook parses. */
const NOISY = `slices   : 9 (1 ready, 1 stale, 0 in flight, 7 integrated)
attention: 1 ready branch(es) not integrated; 1 stale branch(es) hold un-landed commits - the branch is the only copy (slice/x) - land them before the session ends (a stale base needs its rebase first; to decline the work, move the branch to hold/* and delete it deliberately - \`prune\` KEEPS a branch that carries un-landed work)
           held: hold/y (a hold/ branch - deliberately not in bots, so an unqualified integrate never replays it; 4 commit(s) would replay only if named explicitly)
`;
const STALE_ONLY = `slices   : 9 (0 ready, 2 stale, 0 in flight, 7 integrated)
`;
const MIXED = `slices   : 9 (1 ready, 3 stale, 0 in flight, 5 integrated)
attention: 1 ready branch(es) not integrated; 1 stale branch(es) hold un-landed commits - the branch is the only copy (slice/only) - land them before the session ends (a stale base needs its rebase first; to decline the work, move the branch to hold/* and delete it deliberately - \`prune\` KEEPS a branch that carries un-landed work)
           stale: slice/only (1 commit(s) ahead, but 2 of its 3 commits are already in bots by patch-id - ...); slice/left-a (1 commit(s) ahead, but 2 of its 3 commits are already in bots by patch-id - ...); slice/left-b (...)
`;
const HELD_ONLY = `slices   : 3 (0 ready, 0 stale, 0 in flight, 1 integrated, 2 held)
           held: hold/y (a hold/ branch - deliberately not in bots, so an unqualified integrate never replays it; 4 commit(s) would replay only if named explicitly)
`;

check("a ready branch speaks", /1 ready branch/.test(hygieneSignal(NOISY) ?? ""), String(hygieneSignal(NOISY)));
check(
  "the attention line is carried, not re-worded",
  (hygieneSignal(NOISY) ?? "").includes("the branch is the only copy"),
  String(hygieneSignal(NOISY)),
);
check(
  "a stale branch with nothing un-landed names prune, not a rebase",
  /prune` clears those/.test(hygieneSignal(STALE_ONLY) ?? "") && !/only copy/.test(hygieneSignal(STALE_ONLY) ?? ""),
  String(hygieneSignal(STALE_ONLY)),
);
check(
  "a mixed set carries both remedies and keeps the names",
  /only copy \(slice\/only\)/.test(hygieneSignal(MIXED) ?? "") && /2 stale branch\(es\) carry nothing un-landed/.test(hygieneSignal(MIXED) ?? ""),
  String(hygieneSignal(MIXED)),
);
check("a held-only set stays silent", hygieneSignal(HELD_ONLY) === null, String(hygieneSignal(HELD_ONLY)));
check(
  "a failed or moved scan stays silent",
  hygieneSignal("") === null && hygieneSignal("bash: ./framework/work.sh: No such file or directory\n") === null,
);
check(
  "a fail-closed scan surfaces the unknown line",
  hygieneSignal("slices   : unknown (guards integration failed: x)\n") ===
    "slices   : unknown (guards integration failed: x)",
  String(hygieneSignal("slices   : unknown (guards integration failed: x)\n")),
);
check("the headline count alone is not a reason to speak", hygieneSignal("slices   : 9 (0 ready, 0 stale, 0 in flight, 9 integrated)\n") === null);

// ---------------------------------------------------------------------------------------------
// 2. the acting half: the real hook, a stubbed work.sh, and what it delivers
// ---------------------------------------------------------------------------------------------

const messages: Message[] = [];
const registered: StartHandler[] = [];
(hook as unknown as (pi: unknown) => void)({
  on: (event: string, h: StartHandler) => {
    if (event === "session_start") registered.push(h);
  },
  logger: { info: () => {}, warn: () => {} },
  sendMessage: (m: Message) => messages.push(m),
});

const handler = registered[0];
check("the hook registers a session_start handler", handler !== undefined);

/** A repo that looks like this one to the hook; its `work.sh` prints `report` and stamps `ran`. */
const repo = (report: string) => {
  const dir = mkdtempSync(join(tmpdir(), "slice-hygiene-repo."));
  writeFileSync(join(dir, "stack.sh"), "#!/usr/bin/env bash\n");
  chmodSync(join(dir, "stack.sh"), 0o755);
  mkdirSync(join(dir, "framework"), { recursive: true });
  const stub = join(dir, "framework", "work.sh");
  writeFileSync(stub, `#!/usr/bin/env bash\ncat <<'REPORT'\n${report}REPORT\ntouch '${dir}/ran'\n`);
  chmodSync(stub, 0o755);
  return dir;
};

const started: string[] = [];
const cleanup: string[] = [];
const home = process.cwd();

try {
  const noisy = repo(NOISY);
  cleanup.push(noisy);
  process.chdir(noisy);
  started.push(noisy);
  handler?.();
  const spoke = await waitFor(() => messages.length > 0);
  check("the hook speaks when a branch needs a human", spoke, JSON.stringify(messages));
  check("the message carries the hook's own custom type", messages[0]?.customType === "slice-hygiene", String(messages[0]?.customType));
  check("the message carries the scan's headline", /^slices\s+: 9 \(1 ready, 1 stale/.test(messages[0]?.content ?? ""), String(messages[0]?.content));
  check("the message names the remedy", /work\.sh hygiene/.test(messages[0]?.content ?? ""), String(messages[0]?.content));
  check(
    "the message asks to be displayed",
    messages[0]?.display === true,
    String(messages[0]?.display),
  );

  // The negative cases: the stub's own `ran` stamp says the scan finished, so "no message" is a fact
  // about the hook, not a race the sleep got lucky on.
  messages.length = 0;
  const quiet = repo(HELD_ONLY);
  cleanup.push(quiet);
  process.chdir(quiet);
  started.push(quiet);
  handler?.();
  const finished = await waitFor(() => existsSync(join(quiet, "ran")));
  await sleep(200);
  check("the scan actually ran in the quiet fixture", finished, "no ran stamp");
  check("a held-only set delivers nothing", messages.length === 0, JSON.stringify(messages));

  messages.length = 0;
  const foreign = mkdtempSync(join(tmpdir(), "slice-hygiene-foreign."));
  cleanup.push(foreign);
  process.chdir(foreign);
  handler?.();
  await sleep(300);
  check("inert outside this repository (no stack.sh)", messages.length === 0, JSON.stringify(messages));
  check("no scan started outside this repository", !started.includes(foreign), foreign);
} finally {
  process.chdir(home);
  for (const dir of cleanup) rmSync(dir, { recursive: true, force: true });
}

console.log(failures === 0 ? `OK slice-hygiene: ${cases} cases` : `FAIL slice-hygiene: ${failures} case(s) failed`);
process.exit(failures === 0 ? 0 : 1);
