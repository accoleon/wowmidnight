/**
 * Fake `pi` child for the roadmap-379 `task` supervisor selftest.
 *
 * The real child needs a model call, so the offline suite injects this script as the child
 * executable instead (see `tests/task.ts`'s invocation factory). It speaks the same JSONL dialect
 * (`message_end` events) and lets the test pick termination behaviour from the task string:
 *
 *   bun fake-task-child.ts <scenario>[:<tag>]
 *
 * Scenarios:
 *   `success`          one assistant line, exit 0
 *   `nonzero`          an assistant error line + stderr, exit 3
 *   `malformed`        garbage, then a final valid line with no trailing newline
 *   `malformed-only`   garbage only, exit 0 (no assistant result at all)
 *   `ignore-term`      leader and a same-group descendant ignore SIGTERM (leader up first)
 *   `leader-exit`      the leader dies on SIGTERM while a same-group descendant ignores it
 *
 * The `:tag` names the scratch files the test reads:
 *   `wow-task-<tag>.pids`  every process pids, written *after* its SIGTERM handler is installed
 *   `wow-task-<tag>.ready` a line per process once its setup is complete; the test waits for the
 *                          expected count instead of a blind sleep (the leader appends its own line
 *                          only after the descendant is ready, so no TERM races a missing handler)
 *   `wow-task-<tag>.term`  appended by a handler that received SIGTERM and (deliberately) ignored it
 */
import { spawn } from "node:child_process";
import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";

const raw = process.argv[2] ?? "success";
const [scenario, tag = "default"] = raw.split(":");

const pidFile = path.join(os.tmpdir(), `wow-task-${tag}.pids`);
const readyFile = path.join(os.tmpdir(), `wow-task-${tag}.ready`);
const termFile = path.join(os.tmpdir(), `wow-task-${tag}.term`);

function recordPid(pid: number | undefined): void {
	if (pid) fs.appendFileSync(pidFile, `${pid}\n`);
}

function recordReady(): void {
	fs.appendFileSync(readyFile, `${process.pid}\n`);
}

function recordTerm(): void {
	fs.appendFileSync(termFile, `${process.pid}\n`);
}

/** Install the SIGTERM handler *before* recording the pid/ready, so a TERM cannot race setup. */
function ignoreTerm(): void {
	process.on("SIGTERM", recordTerm);
}

function waitForReadyElsewhere(count: number, cb: () => void): void {
	const check = (): void => {
		let n = 0;
		try {
			n = fs.readFileSync(readyFile, "utf8").split("\n").filter(Boolean).length;
		} catch {
			/* not written yet */
		}
		if (n >= count) cb();
		else setTimeout(check, 5);
	};
	check();
}

const noop = (): void => {};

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
	case "malformed-only":
		process.stdout.write("this is not json\n");
		process.exit(0);
		break;
	case "ignore-term": {
		// Leader: handler installed first, then spawn a descendant that also ignores TERM, then
		// announce readiness only after the descendant is ready.
		ignoreTerm();
		recordPid(process.pid);
		const descendant = spawn(process.execPath, [__filename, `descendant-ignore:${tag}`], { stdio: "ignore" });
		recordPid(descendant.pid);
		waitForReadyElsewhere(1, () => {
			recordReady();
			setInterval(noop, 1000);
		});
		break;
	}
	case "descendant-ignore": {
		ignoreTerm();
		recordPid(process.pid);
		recordReady();
		setInterval(noop, 1000);
		break;
	}
	case "leader-exit": {
		// No SIGTERM handler: the leader dies on SIGTERM, the descendant ignores it. Only the group
		// SIGKILL reaches the descendant.
		recordPid(process.pid);
		const descendant = spawn(process.execPath, [__filename, `descendant-ignore:${tag}`], { stdio: "ignore" });
		recordPid(descendant.pid);
		waitForReadyElsewhere(1, () => {
			recordReady();
			setInterval(noop, 1000);
		});
		break;
	}
	default:
		process.stderr.write(`unknown scenario ${scenario}\n`);
		process.exit(2);
}
