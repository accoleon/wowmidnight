/**
 * Selftest for `.omp/extensions/roadmap.ts`:
 *   - the `/roadmap` command: token routing -> the ONE CLI (`tools/roadmap/roadmap`);
 *   - the `context` handler that keeps `/roadmap` output out of the model's context.
 *
 *     bun run .omp/extensions/tests/roadmap.ts
 *
 * The omp runtime is not installed here (the module's only runtime import is `node:path`), so the
 * factory is driven against the stub shapes below — the same approach as `.omp/hooks/tests/*`.
 *
 * The contract worth pinning is the `context` handler's *shape*: it must delete its own messages
 * IN PLACE and return the **same** array. The extension runner reconciles a returned `messages`
 * array positionally against its pre-handler copy; a `.filter()` shifts every later index and
 * misattributes the runner's per-message bookkeeping, so a "cleaner" rewrite would silently corrupt
 * it. This is why the removal is a splice, not a filter.
 *
 * `extensions/tests/` is not loaded as an extension: the loader reads direct `*.ts` files of
 * `extensions/` plus one-level subdirectories that carry an `index.ts`/`index.js`/manifest, and this
 * directory has none.
 */
import roadmapModule from "../roadmap.ts";

interface ExecResult {
  readonly code: number;
  readonly stdout: string;
  readonly stderr: string;
  readonly killed: boolean;
}

type ContextMessage = { role?: string; customType?: string; [k: string]: unknown };

interface ExtCtx {
  readonly cwd: string;
  isIdle(): boolean;
}

interface ExtPi {
  readonly cwd: string;
  readonly exec: (cmd: string, args: string[], opts?: unknown) => Promise<ExecResult>;
  on(event: string, handler: (event: { messages: ContextMessage[] }) => unknown): void;
  registerCommand(
    name: string,
    spec: { handler(args: string, ctx: ExtCtx): Promise<void> },
  ): void;
  sendMessage(message: { customType?: string; content: string }, opts?: unknown): void;
}

// The module is typed against the omp runtime; these are the shapes the stub actually provides.
const extension = roadmapModule as unknown as (pi: ExtPi) => void;

let failures = 0;
function check(name: string, ok: boolean, detail = ""): void {
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${ok || !detail ? "" : `\n      ${detail}`}`);
  if (!ok) failures++;
}

// ---- capture the registrations ---------------------------------------------------------------
let contextHandler: ((event: { messages: ContextMessage[] }) => unknown) | undefined;
let commandHandler: ((args: string, ctx: ExtCtx) => Promise<void>) | undefined;
const spawned: string[][] = [];
let sent: { customType?: string; content: string } | undefined;

extension({
  cwd: "/home/accoleon/wowmidnight",
  exec: async (cmd, args) => {
    spawned.push([cmd, ...args]);
    return { code: 0, stdout: "TABLE", stderr: "", killed: false };
  },
  on: (event, handler) => {
    if (event === "context") contextHandler = handler;
  },
  registerCommand: (name, spec) => {
    if (name === "roadmap") commandHandler = spec.handler;
  },
  sendMessage: (message) => {
    sent = message;
  },
});

check("registers a context handler", typeof contextHandler === "function");
check("registers the /roadmap command", typeof commandHandler === "function");

// ---- the context handler: remove only our own messages, in place, same array -------------------
const roadmap = (content: string): ContextMessage => ({
  role: "custom",
  customType: "roadmap",
  content,
});
const user = (text: string): ContextMessage => ({ role: "user", content: text });
const other = (): ContextMessage => ({ role: "custom", customType: "stack-reaper", content: "x" });

if (contextHandler) {
  // A mixed context: the roadmap messages are dropped, every other message survives untouched.
  const hello = user("hi");
  const stack = other();
  const messages: ContextMessage[] = [hello, roadmap("$ ...\n| table |"), stack, roadmap("more")];
  const before = messages.length;
  const result = contextHandler({ messages }) as { messages: ContextMessage[] } | undefined;
  check("context returns the SAME array (identity preserved)", result?.messages === messages);
  check("context removed every roadmap message", messages.length === before - 2);
  check(
    "context left the other messages, same objects, in order",
    messages.length === 2 &&
      messages[0] === hello &&
      messages[1] === stack &&
      messages.every((m) => m.customType !== "roadmap"),
    JSON.stringify(messages),
  );

  // Nothing of ours: no need to return a replacement at all.
  const clean: ContextMessage[] = [user("a"), other()];
  check(
    "context returns undefined when there is nothing to strip",
    contextHandler({ messages: clean }) === undefined,
  );
  check("context left a clean array unchanged", clean.length === 2);

  // An empty context must not throw.
  check("context handles an empty context", contextHandler({ messages: [] }) === undefined);
}

// ---- the command: routing to the CLI, and the message the hook recognises ----------------------
const routes: Array<[string, string, string]> = [
  ["bare /roadmap is list", "", "list"],
  ["/roadmap list", "list", "list"],
  ["/roadmap 234 is show 234", "234", "show 234"],
  ["/roadmap --status closed is list", "--status closed", "list --status closed"],
  ["/roadmap search lfg", "search lfg", "search lfg"],
  ["/roadmap done 234 --evidence x", "done 234 --evidence x", "done 234 --evidence x"],
  ["/roadmap record 234 --priority 1 passes through (not show)", "record 234 --priority 1", "record 234 --priority 1"],
  ["/roadmap vocab passes through (not show)", "vocab", "vocab"],
  ["/roadmap stats passes through (not show)", "stats", "stats"],
  ["/roadmap add passes through (not show)", "add --what x", "add --what x"],
  ["/roadmap dump passes through (not show)", "dump", "dump"],
  ["/roadmap nosuchverb 7 falls back to show", "nosuchverb 7", "show nosuchverb 7"],
];
for (const [name, args, expected] of routes) {
  if (!commandHandler) break;
  spawned.length = 0;
  sent = undefined;
  await commandHandler(args, { cwd: "/home/accoleon/wowmidnight", isIdle: () => true });
  const argv = spawned[0]?.slice(1).join(" ");
  check(
    name,
    argv === expected && sent?.customType === "roadmap",
    `argv \`${argv}\`, customType \`${sent?.customType}\``,
  );
}
if (commandHandler) {
  spawned.length = 0;
  sent = undefined;
  await commandHandler("list", { cwd: "/home/accoleon/wowmidnight", isIdle: () => false });
  check("a busy session queues the message (no turn)", sent?.customType === "roadmap");
}

console.log(failures === 0 ? "roadmap extension selftest OK" : `FAILED (${failures})`);
process.exitCode = failures === 0 ? 0 : 1;
