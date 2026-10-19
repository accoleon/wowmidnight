/**
 * Selftest for the pi `task` delegation (items 376 + 379).
 *
 *   - agent discovery reads this repo's `.pi/agents/` (project scope): `wow_slice` and the
 *     model-pinned, source-only `wow_tooling`;
 *   - the factory registers a tool named `task`;
 *   - the item-379 subprocess supervisor: TERM->KILL escalation on *actual* exit, process exit
 *     separated from stdio closure (a leader that exits while a descendant holds the inherited pipe),
 *     POSIX process-group cleanup with ESRCH/EPERM distinguished, already/later abort, malformed
 *     JSONL/partial lines, and per-child timeout/cancel/spawn failures that keep parallel siblings and
 *     stop chains;
 *   - the report/usage surface still reflects the child's JSONL.
 *
 * The real child needs a model call, so the spawn path is driven through a narrow test seam: the
 * invocation factory is pointed at `tests/fixtures/fake-task-child.ts`, a fake `pi` executable.
 * A fake EventEmitter drives the supervisor edge cases that a real process cannot produce on demand
 * (a descendant inheriting the leader's pipe, denied signals, a TERM handler that exits 0). No model,
 * API or live stack is touched.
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
// Timeout budgets must exceed child startup; the tests wait for the fake child's READY file rather
// than sleeping, so a slow startup fails the readiness assertion instead of a flaky timing one.
const TOOL_TIMEOUT_MS = 800;

let failures = 0;
function check(name: string, ok: boolean, detail = ""): void {
	console.log(`${ok ? "PASS" : "FAIL"}  ${name}${ok || !detail ? "" : `\n      ${detail}`}`);
	if (!ok) failures++;
}

const sleep = (ms: number): Promise<void> => new Promise((resolve) => setTimeout(resolve, ms));

function esrch(): NodeJS.ErrnoException {
	const err = new Error("ESRCH: no such process") as NodeJS.ErrnoException;
	err.code = "ESRCH";
	return err;
}
function eperm(): NodeJS.ErrnoException {
	const err = new Error("EPERM: operation not permitted") as NodeJS.ErrnoException;
	err.code = "EPERM";
	return err;
}

// ---- scratch files (cleaned in the finally, even if a test throws) -----------------------------
let tagSeq = 0;
const createdTags: string[] = [];
function nextTag(prefix: string): string {
	const tag = `${prefix}-${process.pid}-${Date.now()}-${tagSeq++}`;
	createdTags.push(tag);
	return tag;
}
const scratch = (tag: string, ext: string): string => path.join(os.tmpdir(), `wow-task-${tag}.${ext}`);

function readLines(tag: string, ext: string): string[] {
	try {
		return fs.readFileSync(scratch(tag, ext), "utf8").split("\n").filter(Boolean);
	} catch {
		return [];
	}
}
function readPids(tag: string): number[] {
	return readLines(tag, "pids")
		.map((l) => Number(l.trim()))
		.filter((n) => Number.isInteger(n) && n > 0);
}
function readReadyCount(tag: string): number {
	return readLines(tag, "ready").length;
}
function readTerm(tag: string): number[] {
	return readLines(tag, "term")
		.map((l) => Number(l.trim()))
		.filter((n) => Number.isInteger(n) && n > 0);
}

async function waitForReady(tag: string, count: number, timeoutMs = 3000): Promise<boolean> {
	const deadline = Date.now() + timeoutMs;
	while (Date.now() < deadline) {
		if (readReadyCount(tag) >= count) return true;
		await sleep(10);
	}
	return readReadyCount(tag) >= count;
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

function cleanupTag(tag: string): void {
	for (const pid of readPids(tag)) {
		try {
			if (alive(pid)) process.kill(pid, "SIGKILL");
		} catch {
			/* already gone */
		}
	}
	for (const ext of ["pids", "ready", "term"]) {
		try {
			fs.unlinkSync(scratch(tag, ext));
		} catch {
			/* never created */
		}
	}
}

function cleanupAll(): void {
	for (const tag of createdTags) cleanupTag(tag);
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

async function main(): Promise<void> {
	// ---- agent discovery --------------------------------------------------------------------------
	const { agents, projectAgentsDir } = discoverAgents(ROOT, "both");
	const wow = agents.find((a) => a.name === "wow_slice");

	check(
		"the project agents dir is this repo's .pi/agents",
		projectAgentsDir === `${ROOT}/.pi/agents`,
		String(projectAgentsDir),
	);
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

	// ---- item 379: the model-pinned, source-only tooling agent ------------------------------------
	const tooling = agents.find((a) => a.name === "wow_tooling");
	check("wow_tooling is discovered", tooling !== undefined);
	if (tooling) {
		check("wow_tooling is a project agent", tooling.source === "project", tooling.source);
		check(
			"wow_tooling is pinned to deepseek/deepseek-flash",
			tooling.model === "deepseek/deepseek-flash",
			String(tooling.model),
		);
		check("wow_tooling runs at thinkingLevel low", tooling.thinkingLevel === "low", String(tooling.thinkingLevel));
		const tools = (tooling.tools ?? []).slice().sort();
		const expected = ["bash", "edit", "find", "grep", "ls", "read", "write"];
		check(
			"wow_tooling's allowlist is exactly the source tools",
			tools.length === expected.length && tools.every((t, i) => t === expected[i]),
			JSON.stringify(tooling.tools),
		);
		check(
			"wow_tooling's allowlist reaches no stack/live/delegation tool",
			!(tooling.tools ?? []).some((t) => t.startsWith("wow_") || t === "task"),
			JSON.stringify(tooling.tools),
		);
		check(
			"wow_tooling's prompt requires the assigned isolated worktree",
			tooling.systemPrompt.includes("isolated root-repository git worktree"),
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
		"the description names wow_slice and no default runtime cap",
		Boolean(registered?.description.includes("wow_slice") && registered?.description.includes("no runtime")),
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

	{
		// success: the timeout timer must not fire, and the abort listener must be removed.
		const signal = new FakeSignal();
		const { result, stdout } = await runFakeSupervisor(`success:${nextTag("sup-ok")}`, 2000, {
			signal: signal as unknown as AbortSignal,
		});
		check(
			"supervisor success exits 0",
			result.exitCode === 0 && !result.timedOut && !result.aborted,
			JSON.stringify(result),
		);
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
		check(
			"already-aborted returns aborted without spawning",
			result.aborted && !result.timedOut && spawned === 0,
			JSON.stringify(result),
		);
	}

	{
		// later abort: readiness is awaited (no blind sleep), then TERM is ignored so only the group
		// SIGKILL ends it, and the listener is cleaned up.
		const tag = nextTag("sup-late");
		const signal = new FakeSignal();
		const promise = runFakeSupervisor(`ignore-term:${tag}`, 5000, { signal: signal as unknown as AbortSignal });
		const ready = await waitForReady(tag, 2);
		const abortedAt = Date.now();
		signal.abort();
		const { result, elapsed } = await promise;
		const pids = readPids(tag);
		check("later abort: leader + descendant were ready before the abort", ready, String(readReadyCount(tag)));
		check("later abort returns aborted", result.aborted && !result.timedOut && result.exitCode === 1, JSON.stringify(result));
		check("later abort waited for the grace before escalating", elapsed >= TEST_GRACE_MS, String(elapsed));
		check(
			"later abort kills the TERM-ignoring leader and descendant",
			pids.length >= 2 && (await allGone(pids)),
			JSON.stringify(pids),
		);
		check("later abort removes its abort listener", signal.listeners.size === 0, String(signal.listeners.size));
		check("later abort recorded the ignored SIGTERM", readTerm(tag).length >= 1, JSON.stringify(readTerm(tag)));
		check("later abort ran past the abort before resolving", Date.now() - abortedAt >= TEST_GRACE_MS, String(Date.now() - abortedAt));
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
		check(
			"Windows fallback spawns without a new process group",
			spawnOptions[0]?.detached === false,
			JSON.stringify(spawnOptions[0]),
		);
		check("Windows fallback never probes a negative process group", !groupProbes.some((pid) => pid < 0), JSON.stringify(groupProbes));
		check("Windows fallback signals the direct child", kills.includes("SIGTERM"), JSON.stringify(kills));
	}

	{
		// item 1: the leader exits while a descendant inherits its stdout pipe, so `close` never
		// arrives. The final stdout/stderr must still be preserved, the group escalation must settle
		// without hanging, and every listener/timer must be detached.
		const ee = new EventEmitter();
		const out = new EventEmitter();
		const err = new EventEmitter();
		const signal = new FakeSignal();
		let groupAlive = true;
		let stdout = "";
		let stderr = "";
		const directKills: string[] = [];
		let destroyed = 0;
		out.destroy = () => {
			destroyed++;
		};
		err.destroy = () => {
			destroyed++;
		};
		const fakeProc: any = Object.assign(ee, {
			pid: 7777,
			stdout: out,
			stderr: err,
			kill(sig: string) {
				directKills.push(sig);
			},
		});
		const promise = superviseProcess({
			command: "x",
			args: [],
			cwd: ROOT,
			env: {},
			timeoutMs: 5000,
			graceMs: 30,
			killWaitMs: 200,
			pollMs: 5,
			// `close` never arrives in this fixture, so the drain always runs out; 5000 cost 4.8 s of
			// every pre-commit run (item 447, 2026-10-11).
			drainMs: 200,
			signal: signal as unknown as AbortSignal,
			platform: "linux",
			spawnFn: (() => fakeProc) as never,
			killFn: ((_pid: number, sig: NodeJS.Signals | 0) => {
				if (sig === 0) {
					if (!groupAlive) throw esrch();
					return;
				}
				if (sig === "SIGKILL") groupAlive = false;
			}) as never,
			onStdout: (chunk) => {
				stdout += chunk;
			},
			onStderr: (chunk) => {
				stderr += chunk;
			},
		});
		out.emit("data", "final line\n");
		err.emit("data", "final err\n");
		ee.emit("exit", 0, null); // leader exits; the descendant keeps the pipe open (no `close`)
		signal.abort();
		const result = await promise;
		check("leader-exit/inherited-pipe preserves the final stdout line", stdout === "final line\n", stdout);
		check("leader-exit/inherited-pipe preserves the final stderr", stderr === "final err\n", stderr);
		check("leader-exit/inherited-pipe is reported aborted", result.aborted === true, JSON.stringify(result));
		check(
			"leader-exit/inherited-pipe detaches the stream listeners",
			out.listenerCount("data") === 0 && err.listenerCount("data") === 0,
			`${out.listenerCount("data")}/${err.listenerCount("data")}`,
		);
		check("leader-exit/inherited-pipe destroys the pipe handles", destroyed === 2, String(destroyed));
		check(
			"leader-exit/inherited-pipe detaches the process listeners",
			ee.listenerCount("exit") === 0 && ee.listenerCount("close") === 0 && ee.listenerCount("error") === 0,
			`${ee.listenerCount("exit")}/${ee.listenerCount("close")}/${ee.listenerCount("error")}`,
		);
		check("leader-exit/inherited-pipe removes the abort listener", signal.listeners.size === 0, String(signal.listeners.size));
		check("leader-exit/inherited-pipe never direct-signals the exited leader", directKills.length === 0, JSON.stringify(directKills));
	}

	{
		// A TERM handler can exit before the last pipe data reaches the parent. The vanished
		// group must not make the supervisor destroy those streams before `close`.
		const ee = new EventEmitter();
		const out: any = new EventEmitter();
		const err: any = new EventEmitter();
		const signal = new FakeSignal();
		let exists = true;
		let stdout = "";
		let stderr = "";
		const fakeProc: any = Object.assign(ee, {
			pid: 9292, stdout: out, stderr: err, kill() { throw new Error("double signal"); },
		});
		const promise = superviseProcess({
			command: "x", args: [], cwd: ROOT, env: {}, timeoutMs: 1000,
			graceMs: 20, drainMs: 100, signal: signal as unknown as AbortSignal,
			platform: "linux", spawnFn: (() => fakeProc) as never,
			killFn: ((_pid: number, sig: NodeJS.Signals | 0) => {
				if (sig === 0) { if (!exists) throw esrch(); return; }
				if (sig === "SIGTERM") {
					exists = false;
					ee.emit("exit", 0, null);
					setTimeout(() => {
						out.emit("data", "last stdout\n");
						err.emit("data", "last stderr\n");
						ee.emit("close", 0, null);
					}, 10);
				}
			}) as never,
			onStdout: (s) => { stdout += s; }, onStderr: (s) => { stderr += s; },
		});
		signal.abort();
		const result = await promise;
		check("vanished TERM group drains trailing stdout/stderr through close",
			stdout === "last stdout\n" && stderr === "last stderr\n", `${stdout}/${stderr}`);
		check("clean TERM exit is still an aborted failure", result.aborted && result.exitCode !== 0, JSON.stringify(result));
	}

	{
		// Node may emit an error from proc.kill rather than throwing it. Keep escalating and
		// do not reclassify that as an immediate spawn failure.
		const ee = new EventEmitter();
		const signals: string[] = [];
		const fakeProc: any = Object.assign(ee, {
			pid: 9393, stdout: null, stderr: null,
			kill(sig: string) { signals.push(sig); ee.emit("error", eperm()); return false; },
		});
		const result = await superviseProcess({
			command: "x", args: [], cwd: ROOT, env: {}, timeoutMs: 10,
			graceMs: 10, killWaitMs: 20, pollMs: 5,
			platform: "linux", spawnFn: (() => fakeProc) as never,
			killFn: (() => { throw eperm(); }) as never,
		});
		check("signal error events do not short-circuit group KILL escalation", signals.includes("SIGKILL"), JSON.stringify(signals));
		check("signal error events report cleanup failure, not spawn failure",
			!!result.terminationError && !result.spawnError && result.timedOut && result.exitCode !== 0, JSON.stringify(result));
	}

	{
		// item 2: a denied (EPERM) group signal must not be misread as "the group vanished" — the
		// group is treated as alive, the failure is reported, and the wait stays bounded.
		const ee = new EventEmitter();
		const directKills: string[] = [];
		const signal = new FakeSignal();
		const fakeProc: any = Object.assign(ee, {
			pid: 8888,
			stdout: null,
			stderr: null,
			kill(sig: string) {
				directKills.push(sig);
				throw eperm();
			},
		});
		const started = Date.now();
		const result = await superviseProcess({
			command: "x",
			args: [],
			cwd: ROOT,
			env: {},
			timeoutMs: 40,
			graceMs: 20,
			killWaitMs: 60,
			pollMs: 5,
			signal: signal as unknown as AbortSignal,
			platform: "linux",
			spawnFn: (() => fakeProc) as never,
			killFn: (() => {
				throw eperm();
			}) as never,
		});
		const elapsed = Date.now() - started;
		check("denied-signal: EPERM still counts the group as alive", result.timedOut === true, JSON.stringify(result));
		check(
			"denied-signal: the failure is reported, not misreported as killed",
			Boolean(result.terminationError && /EPERM/.test(result.terminationError)),
			String(result.terminationError),
		);
		check("denied-signal: the direct fallback was attempted when the group was denied", directKills.includes("SIGTERM"), JSON.stringify(directKills));
		check("denied-signal: the wait stays bounded", elapsed < TEST_KILL_WAIT_MS + 500, String(elapsed));
	}

	{
		// item 2: a child that traps SIGTERM and exits 0 must still be a supervised failure.
		const ee = new EventEmitter();
		const signal = new FakeSignal();
		let groupAlive = true;
		const fakeProc: any = Object.assign(ee, {
			pid: 9090,
			stdout: null,
			stderr: null,
			kill(sig: string) {
				if (sig === "SIGTERM") setTimeout(() => ee.emit("exit", 0, null), 0);
			},
		});
		const result = await superviseProcess({
			command: "x",
			args: [],
			cwd: ROOT,
			env: {},
			timeoutMs: 30,
			graceMs: 30,
			killWaitMs: 100,
			pollMs: 5,
			signal: signal as unknown as AbortSignal,
			platform: "linux",
			spawnFn: (() => fakeProc) as never,
			killFn: ((_pid: number, sig: NodeJS.Signals | 0) => {
				if (sig === 0) {
					if (!groupAlive) throw esrch();
					return;
				}
				if (sig === "SIGTERM") setTimeout(() => ee.emit("exit", 0, null), 0);
				if (sig === "SIGKILL") groupAlive = false;
			}) as never,
		});
		check(
			"TERM-handler-exits-0: timeout still yields a nonzero supervised failure",
			result.timedOut === true && result.exitCode !== 0,
			JSON.stringify(result),
		);
	}

	{
		// item 2: an asynchronous spawn failure (ENOENT/EACCES) resolves as a failure and cleans up.
		const signal = new FakeSignal();
		const ee = new EventEmitter();
		const fakeProc: any = Object.assign(ee, { pid: undefined, stdout: null, stderr: null, kill() {} });
		const promise = superviseProcess({
			command: "x",
			args: [],
			cwd: ROOT,
			env: {},
			timeoutMs: 1000,
			signal: signal as unknown as AbortSignal,
			spawnFn: (() => fakeProc) as never,
		});
		setTimeout(() => ee.emit("error", new Error("spawn EACCES")), 0);
		const result = await promise;
		check(
			"async spawn failure resolves as a per-child error",
			result.exitCode === 1 && Boolean(result.spawnError?.includes("EACCES")),
			JSON.stringify(result),
		);
		check("async spawn failure removes its abort listener", signal.listeners.size === 0, String(signal.listeners.size));
		// The abort must already be inert: nothing should throw or change the settled result.
		signal.abort();
		await sleep(10);
		check("async spawn failure cleared its timers (late abort is inert)", signal.listeners.size === 0, String(signal.listeners.size));
	}

	{
		// item 2: a synchronous spawn failure cleans up too.
		const signal = new FakeSignal();
		const result = await superviseProcess({
			command: "x",
			args: [],
			cwd: ROOT,
			env: {},
			timeoutMs: 1000,
			signal: signal as unknown as AbortSignal,
			spawnFn: (() => {
				throw new Error("spawn sync boom");
			}) as never,
		});
		check(
			"synchronous spawn failure resolves as a per-child error",
			result.exitCode === 1 && Boolean(result.spawnError?.includes("spawn sync boom")),
			JSON.stringify(result),
		);
		check("synchronous spawn failure leaves no abort listener", signal.listeners.size === 0, String(signal.listeners.size));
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
		// item 4: no valid assistant result at all. Current compatibility behavior is explicit: the
		// child exits 0, no message lands and the report is "(no output)" — the test must not pretend a
		// real delivery happened.
		const r = await callTask({ agent: "wow_slice", task: `malformed-only:${nextTag("mal0")}`, timeoutMs: 2000 });
		const sr = r.details?.results?.[0];
		check(
			"malformed-only is not treated as a tool error (compatibility: exit 0)",
			r.isError !== true && sr?.exitCode === 0,
			`${r.isError} / ${JSON.stringify(sr?.exitCode)}`,
		);
		check(
			"malformed-only delivers no assistant result and reports (no output)",
			(sr?.messages?.length ?? -1) === 0 && Boolean(r.content[0]?.text.includes("(no output)")),
			`${sr?.messages?.length} / ${r.content[0]?.text}`,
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
		const two = await callTask({
			agent: "wow_slice",
			task: "success:x",
			tasks: [{ agent: "wow_slice", task: "success:y" }],
		});
		check("two modes is an error", two.isError === true, String(two.isError));
	}

	{
		// timeout: a TERM-ignoring leader + descendant are killed by group SIGKILL, and the partial
		// result is preserved rather than the whole tool throwing. Readiness is awaited so the budget
		// proves it was adequate for startup and the ignored-TERM marker proves grace behavior.
		const tag = nextTag("tool-term");
		const promise = callTask({ agent: "wow_slice", task: `ignore-term:${tag}`, timeoutMs: TOOL_TIMEOUT_MS });
		const ready = await waitForReady(tag, 2);
		const r = await promise;
		check("timeout: leader + descendant were ready before the cap", ready, String(readReadyCount(tag)));
		check("timeout is an error, not a throw", r.isError === true, String(r.isError));
		check("timeout message names the runtime cap", /exceeded its/.test(r.content[0]?.text ?? ""), r.content[0]?.text);
		const pids = readPids(tag);
		check("timeout records leader + descendant pids", pids.length >= 2, JSON.stringify(pids));
		check("timeout ran and ignored SIGTERM before escalation", readTerm(tag).length >= 1, JSON.stringify(readTerm(tag)));
		check("timeout group-kills the TERM-ignoring leader and descendant", await allGone(pids), JSON.stringify(pids));
	}

	{
		// leader exits on TERM while the descendant ignores it: escalation must wait (>= grace) and
		// still kill the descendant; only the descendant records the ignored TERM.
		const tag = nextTag("tool-leaderexit");
		const started = Date.now();
		const promise = callTask({ agent: "wow_slice", task: `leader-exit:${tag}`, timeoutMs: TOOL_TIMEOUT_MS });
		const ready = await waitForReady(tag, 2);
		const r = await promise;
		const elapsed = Date.now() - started;
		const pids = readPids(tag);
		check("leader-exit: leader + descendant were ready before the cap", ready, String(readReadyCount(tag)));
		check("leader-exit is an error", r.isError === true, String(r.isError));
		check("leader-exit records leader + descendant pids", pids.length >= 2, JSON.stringify(pids));
		check("leader-exit waited past the grace before the group SIGKILL", elapsed >= TEST_GRACE_MS, String(elapsed));
		check("leader-exit descendant recorded the ignored TERM", readTerm(tag).length >= 1, JSON.stringify(readTerm(tag)));
		check("descendant dies though the leader exited on TERM", await allGone(pids), JSON.stringify(pids));
	}

	{
		// already-aborted: no child should be spawned.
		const tag = nextTag("tool-pre");
		const ac = new AbortController();
		ac.abort();
		const r = await callTask({ agent: "wow_slice", task: `ignore-term:${tag}`, timeoutMs: 5000 }, ac.signal);
		check(
			"already-aborted signal is an error",
			r.isError === true && Boolean(r.content[0]?.text.includes("aborted")),
			r.content[0]?.text,
		);
		check("already-aborted never spawns the child", readPids(tag).length === 0, JSON.stringify(readPids(tag)));
	}

	{
		// later cancellation mid-flight: wait for both handlers, then abort and require the grace.
		const tag = nextTag("tool-late");
		const ac = new AbortController();
		const promise = callTask({ agent: "wow_slice", task: `ignore-term:${tag}`, timeoutMs: 5000 }, ac.signal);
		const ready = await waitForReady(tag, 2);
		const abortedAt = Date.now();
		ac.abort();
		const r = await promise;
		check("later cancel: leader + descendant were ready before the abort", ready, String(readReadyCount(tag)));
		check("later abort is an error", r.isError === true && Boolean(r.content[0]?.text.includes("aborted")), r.content[0]?.text);
		check(
			"later abort waited for the grace after the ignored SIGTERM",
			Date.now() - abortedAt >= TEST_GRACE_MS,
			String(Date.now() - abortedAt),
		);
		const pids = readPids(tag);
		check("aborted child + descendant are dead", pids.length >= 2 && (await allGone(pids)), JSON.stringify(pids));
	}

	{
		// parallel mixed: the successful sibling is reported; the batch is an error because one child is.
		const okTag = nextTag("par-ok");
		const hangTag = nextTag("par-hang");
		const promise = callTask({
			agent: "wow_slice",
			timeoutMs: TOOL_TIMEOUT_MS,
			tasks: [
				{ agent: "wow_slice", task: `success:${okTag}` },
				{ agent: "wow_slice", task: `ignore-term:${hangTag}` },
			],
		});
		const ready = await waitForReady(hangTag, 2);
		const r = await promise;
		const results = r.details?.results ?? [];
		check("parallel mixed: the timing-out child was ready before its cap", ready, String(readReadyCount(hangTag)));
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
			r.isError === true &&
				Boolean(r.content[0]?.text.includes("Chain stopped at step 2")) &&
				r.details?.results?.length === 2,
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
}

main()
	.catch((err) => {
		failures++;
		console.error(`FAIL  uncaught test error\n      ${err?.stack || err}`);
	})
	.finally(() => {
		// Restore the real production seams for anything that imports this module afterwards, and drop
		// the scratch/leaked fixtures even if a test above threw.
		__setTaskInvocationFactory(undefined);
		__setTaskTestTimings(undefined);
		cleanupAll();
		console.log(failures ? `\n${failures} check(s) failed` : "\nall checks passed");
		process.exit(failures ? 1 : 0);
	});
