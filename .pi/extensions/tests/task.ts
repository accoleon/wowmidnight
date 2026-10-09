/**
 * Selftest for the pi `task` delegation (items 376 + 379).
 *
 *   - agent discovery reads this repo's `.pi/agents/wow_slice.md` (project scope) with the pi tool
 *     names, the low thinking level and the report contract the task tool relies on;
 *   - the factory registers a tool named `task`;
 *   - the item-379 subprocess supervisor: TERM->KILL escalation on *actual* exit, POSIX
 *     process-group cleanup, already/later abort, malformed JSONL/partial lines, and per-child
 *     timeout/cancel/spawn failures that keep parallel siblings and stop chains;
 *   - the report/usage surface still reflects the child's JSONL.
 *
 * The real child needs a model call, so the spawn path is driven through a narrow test seam: the
 * invocation factory is pointed at `tests/fixtures/fake-task-child.ts`, a fake `pi` executable.
 * No model, API or live stack is touched.
 *
 *     bun run .pi/extensions/tests/task.ts
 */
import { EventEmitter } from "node:events";
import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";
import { discoverAgents } from "../task/agents.ts";
import taskExtension, {
	__setTaskInvocationFactory,
	__setTaskTestTimings,
	getPiInvocation,
} from "../task/index.ts";
import { superviseProcess } from "../task/supervisor.ts";

const ROOT = new URL("../../../", import.meta.url).pathname.replace(/\/+$/, "");
const FAKE_CHILD = `${ROOT}/.pi/extensions/tests/fixtures/fake-task-child.ts`;

// Short, configurable timings for the offline suite. Production keeps the supervisor's 5000 ms grace.
const TEST_GRACE_MS = 80;
const TEST_KILL_WAIT_MS = 800;
const TEST_POLL_MS = 10;

let failures = 0;
function check(name: string, ok: boolean, detail = ""): void {
	console.log(`${ok ? "PASS" : "FAIL"}  ${name}${ok || !detail ? "" : `\n      ${detail}`}`);
	if (!ok) failures++;
}

const sleep = (ms: number): Promise<void> => new Promise((resolve) => setTimeout(resolve, ms));

let tagSeq = 0;
const createdTags: string[] = [];
function nextTag(prefix: string): string {
	const tag = `${prefix}-${process.pid}-${Date.now()}-${tagSeq++}`;
	createdTags.push(tag);
	return tag;
}

function cleanupPidFiles(): void {
	for (const tag of createdTags) {
		try {
			fs.unlinkSync(path.join(os.tmpdir(), `wow-task-${tag}.pids`));
		} catch {
			/* never created */
		}
	}
}

function readPids(tag: string): number[] {
	const file = path.join(os.tmpdir(), `wow-task-${tag}.pids`);
	try {
		return fs
			.readFileSync(file, "utf8")
			.split("\n")
			.map((l) => Number(l.trim()))
			.filter((n) => Number.isInteger(n) && n > 0);
	} catch {
		return [];
	}
}

function alive(pid: number): boolean {
	try {
		process.kill(pid, 0);
		return true;
	} catch {
		return false;
	}
}

async function allGone(pids: number[], timeoutMs = 1500): Promise<boolean> {
	const deadline = Date.now() + timeoutMs;
	while (Date.now() < deadline) {
		if (pids.every((pid) => !alive(pid))) return true;
		await sleep(10);
	}
	return pids.every((pid) => !alive(pid));
}

// ---- agent discovery --------------------------------------------------------------------------
const { agents, projectAgentsDir } = discoverAgents(ROOT, "both");
const wow = agents.find((a) => a.name === "wow_slice");

check("the project agents dir is this repo's .pi/agents", projectAgentsDir === `${ROOT}/.pi/agents`, String(projectAgentsDir));
check("wow_slice is discovered", wow !== undefined);
if (wow) {
	check("wow_slice is a project agent", wow.source === "project", wow.source);
	check("wow_slice runs at thinkingLevel low", wow.thinkingLevel === "low", String(wow.thinkingLevel));
	const tools = wow.tools ?? [];
	check(
		"wow_slice can reach the slice tools",
		["wow_stack", "wow_client", "wow_db2", "wow_sql_migration"].every((t) => tools.includes(t)),
		JSON.stringify(tools),
	);
	check(
		"wow_slice uses pi's tool names (find, not glob) and not omp's yield",
		tools.includes("find") && !tools.includes("glob") && !tools.includes("yield"),
		JSON.stringify(tools),
	);
	check(
		"wow_slice's prompt carries the report contract",
		wow.systemPrompt.includes("## Evidence") && wow.systemPrompt.includes("## Blockers"),
	);
	check(
		"wow_slice's prompt bars the live routes",
		wow.systemPrompt.includes("framework/work.sh integrate") && wow.systemPrompt.includes("wow_live") === false,
	);
}

// ---- registration -----------------------------------------------------------------------------
interface ToolResult {
	content: { type: string; text: string }[];
	details: any;
	isError?: boolean;
}
interface TaskTool {
	name: string;
	description: string;
	execute: (
		id: string,
		params: Record<string, unknown>,
		signal?: AbortSignal,
		onUpdate?: unknown,
		ctx?: unknown,
	) => Promise<ToolResult>;
}

let registered: TaskTool | undefined;
let calls = 0;
(taskExtension as unknown as (pi: unknown) => void)({
	registerTool: (t: TaskTool) => {
		if (t.name === "task") registered = t;
	},
	exec: async () => {
		calls++;
		return { code: 0, stdout: "", stderr: "" };
	},
});
check("the factory registers the `task` tool", registered?.name === "task", registered?.name);
check(
	"the description names wow_slice and the runtime cap",
	Boolean(registered?.description.includes("wow_slice") && registered?.description.includes("50 min")),
	registered?.description,
);
check("registration alone does not shell out", calls === 0, String(calls));

// ---- the supervisor: direct, fake-executable tests --------------------------------------------
async function runFakeSupervisor(
	scenarioTag: string,
	timeoutMs: number,
	opts: Record<string, unknown> = {},
): Promise<{ result: Awaited<ReturnType<typeof superviseProcess>>; stdout: string; stderr: string; elapsed: number }> {
	let stdout = "";
	let stderr = "";
	const started = Date.now();
	const result = await superviseProcess({
		command: process.execPath,
		args: [FAKE_CHILD, scenarioTag],
		cwd: ROOT,
		env: { ...process.env },
		timeoutMs,
		graceMs: TEST_GRACE_MS,
		killWaitMs: TEST_KILL_WAIT_MS,
		pollMs: TEST_POLL_MS,
		onStdout: (chunk) => {
			stdout += chunk;
		},
		onStderr: (chunk) => {
			stderr += chunk;
		},
		...opts,
	});
	return { result, stdout, stderr, elapsed: Date.now() - started };
}

class FakeSignal {
	aborted = false;
	listeners = new Set<() => void>();
	addEventListener(_type: string, fn: () => void): void {
		this.listeners.add(fn);
	}
	removeEventListener(_type: string, fn: () => void): void {
		this.listeners.delete(fn);
	}
	abort(): void {
		this.aborted = true;
		for (const fn of [...this.listeners]) fn();
	}
}

{
	// success: the timeout timer must not fire, and the abort listener must be removed.
	const signal = new FakeSignal();
	const { result, stdout } = await runFakeSupervisor(`success:${nextTag("sup-ok")}`, 2000, {
		signal: signal as unknown as AbortSignal,
	});
	check("supervisor success exits 0", result.exitCode === 0 && !result.timedOut && !result.aborted, JSON.stringify(result));
	check("supervisor streams stdout", stdout.includes("fake success"), stdout);
	check("supervisor removes its abort listener on success", signal.listeners.size === 0, String(signal.listeners.size));
}

{
	// already-aborted: must not spawn at all.
	let spawned = 0;
	const signal = new FakeSignal();
	signal.aborted = true;
	const result = await superviseProcess({
		command: "never-run",
		args: [],
		cwd: ROOT,
		env: {},
		timeoutMs: 50,
		signal: signal as unknown as AbortSignal,
		spawnFn: (() => {
			spawned++;
			throw new Error("must not spawn");
		}) as never,
	});
	check("already-aborted returns aborted without spawning", result.aborted && !result.timedOut && spawned === 0, JSON.stringify(result));
}

{
	// later abort: TERM is ignored, so only group SIGKILL ends it, and the listener is cleaned up.
	const tag = nextTag("sup-late");
	const signal = new FakeSignal();
	const promise = runFakeSupervisor(`ignore-term:${tag}`, 5000, { signal: signal as unknown as AbortSignal });
	await sleep(60);
	signal.abort();
	const { result, elapsed } = await promise;
	const pids = readPids(tag);
	check("later abort returns aborted", result.aborted && !result.timedOut && result.exitCode === 1, JSON.stringify(result));
	check("later abort waited for the grace before escalating", elapsed >= TEST_GRACE_MS, String(elapsed));
	check("later abort kills the TERM-ignoring leader and descendant", pids.length >= 2 && (await allGone(pids)), JSON.stringify(pids));
	check("later abort removes its abort listener", signal.listeners.size === 0, String(signal.listeners.size));
}

{
	// Windows fallback: no process group, only the direct child is signalled.
	const ee = new EventEmitter();
	const kills: string[] = [];
	const spawnOptions: any[] = [];
	const groupProbes: number[] = [];
	const fakeProc: any = Object.assign(ee, {
		pid: 4242,
		stdout: null,
		stderr: null,
		kill(sig: string) {
			kills.push(sig);
			if (sig === "SIGTERM") setTimeout(() => ee.emit("close", null, "SIGTERM"), 0);
		},
	});
	const result = await superviseProcess({
		command: "x",
		args: [],
		cwd: ROOT,
		env: {},
		timeoutMs: 40,
		graceMs: 40,
		killWaitMs: 100,
		pollMs: 10,
		platform: "win32",
		spawnFn: ((...a: any[]) => {
			spawnOptions.push(a[2]);
			return fakeProc;
		}) as never,
		killFn: ((pid: number) => {
			groupProbes.push(pid);
		}) as never,
	});
	check("Windows fallback reports the timeout", result.timedOut && result.exitCode === 1, JSON.stringify(result));
	check("Windows fallback spawns without a new process group", spawnOptions[0]?.detached === false, JSON.stringify(spawnOptions[0]));
	check("Windows fallback never probes a negative process group", !groupProbes.some((pid) => pid < 0), JSON.stringify(groupProbes));
	check("Windows fallback signals the direct child", kills.includes("SIGTERM"), JSON.stringify(kills));
}

// ---- the tool: registered dispatch through the fake executable ---------------------------------
function installFakeInvocation(): void {
	__setTaskInvocationFactory((args: string[]) => {
		const taskArg = args.find((a) => a.startsWith("Task: ")) ?? "Task: success:default";
		const raw = taskArg.slice("Task: ".length).trim();
		const scenario = raw.split(":")[0];
		if (scenario === "spawn-failure") {
			return { command: path.join(os.tmpdir(), "wow-task-no-such-binary-379"), args: [] };
		}
		return { command: process.execPath, args: [FAKE_CHILD, raw] };
	});
	__setTaskTestTimings({ graceMs: TEST_GRACE_MS, killWaitMs: TEST_KILL_WAIT_MS, pollMs: TEST_POLL_MS });
}

const TOOL_CTX = {
	cwd: ROOT,
	model: undefined,
	thinkingLevel: undefined,
	hasUI: false,
	isProjectTrusted: () => true,
};

async function callTask(params: Record<string, unknown>, signal?: AbortSignal): Promise<ToolResult> {
	if (!registered) throw new Error("task tool was not registered");
	return registered.execute("test-call", params, signal, undefined, TOOL_CTX);
}

installFakeInvocation();

{
	// single success: output, usage and model all survive the supervisor refactor.
	const r = await callTask({ agent: "wow_slice", task: `success:${nextTag("ok")}`, timeoutMs: 2000 });
	const sr = r.details?.results?.[0];
	check("single success is not an error", r.isError !== true, String(r.isError));
	check("single success carries the child output", Boolean(r.content[0]?.text.includes("fake success")), r.content[0]?.text);
	check("single success reports exitCode 0", sr?.exitCode === 0, JSON.stringify(sr?.exitCode));
	check(
		"single success preserves usage and model",
		sr?.usage?.input === 10 && sr?.usage?.output === 5 && sr?.usage?.turns === 1 && sr?.model === "fake/model",
		JSON.stringify({ usage: sr?.usage, model: sr?.model }),
	);
}

{
	// malformed JSONL + partial final line (no trailing newline) must not crash, and the valid line
	// still lands.
	const r = await callTask({ agent: "wow_slice", task: `malformed:${nextTag("mal")}`, timeoutMs: 2000 });
	check(
		"malformed JSONL is ignored and the partial final line is flushed",
		r.isError !== true && Boolean(r.content[0]?.text.includes("survived malformed")),
		r.content[0]?.text,
	);
}

{
	// nonzero exit: this child fails, with its own diagnostic.
	const r = await callTask({ agent: "wow_slice", task: `nonzero:${nextTag("bad")}`, timeoutMs: 2000 });
	check("nonzero child is an error", r.isError === true, String(r.isError));
	check("nonzero child reports its errorMessage", Boolean(r.content[0]?.text.includes("fake failure")), r.content[0]?.text);
}

{
	// spawn failure: ENOENT is this child's failure, not a thrown tool error.
	const r = await callTask({ agent: "wow_slice", task: `spawn-failure:${nextTag("enoent")}`, timeoutMs: 2000 });
	check(
		"spawn failure is a clear per-child error",
		r.isError === true && Boolean(r.content[0]?.text.includes("Failed to start subagent")),
		r.content[0]?.text,
	);
}

{
	// unknown agent / invalid request are errors too.
	const unknown = await callTask({ agent: "no_such_agent_379", task: "success:x" });
	check(
		"unknown agent is a clear error",
		unknown.isError === true && Boolean(unknown.content[0]?.text.includes("Unknown agent")),
		unknown.content[0]?.text,
	);
	const none = await callTask({});
	check(
		"no mode is an error",
		none.isError === true && Boolean(none.content[0]?.text.includes("Invalid parameters")),
		none.content[0]?.text,
	);
	const two = await callTask({ agent: "wow_slice", task: "success:x", tasks: [{ agent: "wow_slice", task: "success:y" }] });
	check("two modes is an error", two.isError === true, String(two.isError));
}

{
	// timeout: a TERM-ignoring leader + descendant are killed by group SIGKILL, and the partial
	// result is preserved rather than the whole tool throwing.
	const tag = nextTag("tool-term");
	const r = await callTask({ agent: "wow_slice", task: `ignore-term:${tag}`, timeoutMs: 250 });
	check("timeout is an error, not a throw", r.isError === true, String(r.isError));
	check("timeout message names the runtime cap", /exceeded its/.test(r.content[0]?.text ?? ""), r.content[0]?.text);
	const pids = readPids(tag);
	check("timeout records leader + descendant pids", pids.length >= 2, JSON.stringify(pids));
	check("timeout group-kills the TERM-ignoring leader and descendant", await allGone(pids), JSON.stringify(pids));
}

{
	// leader exits on TERM while the descendant ignores it: escalation must wait (>= grace) and
	// still kill the descendant.
	const tag = nextTag("tool-leaderexit");
	const started = Date.now();
	const r = await callTask({ agent: "wow_slice", task: `leader-exit:${tag}`, timeoutMs: 250 });
	const elapsed = Date.now() - started;
	const pids = readPids(tag);
	check("leader-exit is an error", r.isError === true, String(r.isError));
	check("leader-exit records leader + descendant pids", pids.length >= 2, JSON.stringify(pids));
	check("leader-exit waited past the grace before the group SIGKILL", elapsed >= TEST_GRACE_MS, String(elapsed));
	check("descendant dies though the leader exited on TERM", await allGone(pids), JSON.stringify(pids));
}

{
	// already-aborted: no child should be spawned.
	const tag = nextTag("tool-pre");
	const ac = new AbortController();
	ac.abort();
	const r = await callTask({ agent: "wow_slice", task: `ignore-term:${tag}`, timeoutMs: 5000 }, ac.signal);
	check("already-aborted signal is an error", r.isError === true && Boolean(r.content[0]?.text.includes("aborted")), r.content[0]?.text);
	check("already-aborted never spawns the child", readPids(tag).length === 0, JSON.stringify(readPids(tag)));
}

{
	// later cancellation mid-flight.
	const tag = nextTag("tool-late");
	const ac = new AbortController();
	const promise = callTask({ agent: "wow_slice", task: `ignore-term:${tag}`, timeoutMs: 5000 }, ac.signal);
	await sleep(80);
	ac.abort();
	const r = await promise;
	check("later abort is an error", r.isError === true && Boolean(r.content[0]?.text.includes("aborted")), r.content[0]?.text);
	const pids = readPids(tag);
	check("aborted child + descendant are dead", pids.length >= 2 && (await allGone(pids)), JSON.stringify(pids));
}

{
	// parallel mixed: the successful sibling is reported; the batch is an error because one child is.
	const okTag = nextTag("par-ok");
	const hangTag = nextTag("par-hang");
	const r = await callTask({
		agent: "wow_slice",
		timeoutMs: 250,
		tasks: [
			{ agent: "wow_slice", task: `success:${okTag}` },
			{ agent: "wow_slice", task: `ignore-term:${hangTag}` },
		],
	});
	const results = r.details?.results ?? [];
	check("parallel mixed batch is an error", r.isError === true, String(r.isError));
	check(
		"parallel mixed batch reports the successful sibling",
		Boolean(r.content[0]?.text.includes("1/2 succeeded") && r.content[0]?.text.includes("fake success")),
		r.content[0]?.text,
	);
	check("parallel keeps both children in order", results.length === 2, String(results.length));
	check(
		"parallel success child succeeded, timeout child failed",
		results[0]?.exitCode === 0 && results[1]?.exitCode !== 0,
		JSON.stringify(results.map((x: any) => x.exitCode)),
	);
	check("parallel timed-out descendant is dead", await allGone(readPids(hangTag)), JSON.stringify(readPids(hangTag)));
}

{
	// chain: stop at the failed child, keeping the failed child's result and the prior success.
	const r = await callTask({
		agent: "wow_slice",
		timeoutMs: 2000,
		chain: [
			{ agent: "wow_slice", task: `success:${nextTag("chain1")}` },
			{ agent: "wow_slice", task: `nonzero:${nextTag("chain2")}` },
			{ agent: "wow_slice", task: `success:${nextTag("chain3")}` },
		],
	});
	check(
		"chain stops at the failed child",
		r.isError === true && Boolean(r.content[0]?.text.includes("Chain stopped at step 2")) && r.details?.results?.length === 2,
		`${r.content[0]?.text} / len=${r.details?.results?.length}`,
	);
}

{
	// getPiInvocation must stay functional (the supervisor refactor must not break the default path).
	const invocation = getPiInvocation(["--mode", "json", "-p"]);
	check(
		"getPiInvocation stays functional",
		typeof invocation.command === "string" && invocation.args.includes("--mode") && invocation.args.includes("json"),
		JSON.stringify(invocation),
	);
}

// Restore the real production seams for anything that imports this module afterwards, and drop the
// scratch pid files the fake children wrote.
__setTaskInvocationFactory(undefined);
__setTaskTestTimings(undefined);
cleanupPidFiles();

console.log(failures ? `\n${failures} check(s) failed` : "\nall checks passed");
process.exit(failures ? 1 : 0);
