/**
 * Fake `pi` child for the roadmap-379 `task` supervisor selftest.
 *
 * The real child needs a model call, so the offline suite injects this script as the child
 * executable instead (see `tests/task.ts`'s invocation factory). It speaks the same JSONL dialect
 * (`message_end` events) and lets the test pick termination behaviour from the task string:
 *
 *   bun fake-task-child.ts <scenario>[:<tag>]
 *
 * Scenarios: `success`, `nonzero`, `malformed` (garbage + a final line with no trailing newline),
 * `ignore-term` (leader and a same-group descendant ignore SIGTERM), `leader-exit` (the leader dies
 * on SIGTERM while a same-group descendant ignores it). The `:tag` names the pid file the test reads
 * to prove the descendant is gone.
 */
import { spawn } from "node:child_process";
import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";

const raw = process.argv[2] ?? "success";
const [scenario, tag = "default"] = raw.split(":");

const pidFile = path.join(os.tmpdir(), `wow-task-${tag}.pids`);

function recordPid(pid: number | undefined): void {
	if (pid) fs.appendFileSync(pidFile, `${pid}\n`);
}

function assistantLine(text: string, overrides: Record<string, unknown> = {}): string {
	return JSON.stringify({
		type: "message_end",
		message: {
			role: "assistant",
			content: [{ type: "text", text }],
			usage: {
				input: 10,
				output: 5,
				cacheRead: 0,
				cacheWrite: 0,
				totalTokens: 15,
				cost: { total: 0.001 },
			},
			model: "fake/model",
			stopReason: "end",
			...overrides,
		},
	});
}

const ignore = (): void => {};

switch (scenario) {
	case "success":
		process.stdout.write(`${assistantLine("fake success")}\n`);
		process.exit(0);
		break;
	case "nonzero":
		process.stdout.write(`${assistantLine("fake failed", { stopReason: "error", errorMessage: "fake failure" })}\n`);
		process.stderr.write("fake stderr line\n");
		process.exit(3);
		break;
	case "malformed":
		process.stdout.write("this is not json\n");
		// No trailing newline: the supervisor must flush this partial line on close.
		process.stdout.write(assistantLine("survived malformed"));
		process.exit(0);
		break;
	case "ignore-term": {
		recordPid(process.pid);
		process.on("SIGTERM", ignore);
		// Spawned WITHOUT `detached`, so the descendant stays in the leader's process group.
		const descendant = spawn(process.execPath, [__filename, `descendant-ignore:${tag}`], {
			stdio: "ignore",
		});
		recordPid(descendant.pid);
		setInterval(ignore, 1000);
		break;
	}
	case "descendant-ignore": {
		recordPid(process.pid);
		process.on("SIGTERM", ignore);
		setInterval(ignore, 1000);
		break;
	}
	case "leader-exit": {
		// No SIGTERM handler: the leader dies on SIGTERM, the descendant ignores it. Only the group
		// SIGKILL reaches the descendant.
		recordPid(process.pid);
		const descendant = spawn(process.execPath, [__filename, `descendant-ignore:${tag}`], {
			stdio: "ignore",
		});
		recordPid(descendant.pid);
		setInterval(ignore, 1000);
		break;
	}
	default:
		process.stderr.write(`unknown scenario ${scenario}\n`);
		process.exit(2);
}
