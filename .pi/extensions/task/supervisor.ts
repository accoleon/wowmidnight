/**
 * Subprocess supervisor for the `task` tool (roadmap 379).
 *
 * The inline spawn/timeout block in `index.ts` had three defects a real acceptance run paid for:
 *
 *   1. TERM->KILL escalation tested `proc.killed`, which Node sets as soon as a signal is *sent*,
 *      not when the child *exits* — so a child that ignored SIGTERM was never SIGKILLed.
 *   2. only the direct child was signalled; a descendant (a `stack.sh`/`docker` wrapper, a `tail -f`)
 *      survived the leader and kept the slot/pipe.
 *   3. timeout and abort were raised as thrown errors, so a parallel batch's `Promise.all` discarded
 *      every successful sibling.
 *
 * This module owns the termination state machine with actual-exit checks and POSIX process-group
 * signalling, and returns a result instead of throwing. The child is spawned detached on POSIX so
 * `kill(-pid, sig)` reaches the whole group; **same-group descendants are guaranteed to be killed,
 * deliberately escaped daemons (a child that calls `setsid`/`detached: true` itself) are not
 * sandboxed**. On Windows there are no process groups here: only the direct child is signalled
 * (`proc.kill`), so a detached descendant can outlive its leader — documented rather than hidden.
 *
 * The `spawnFn`/`killFn`/timing options are the narrow test seam the offline suite uses to drive
 * fake executables with no `pi` process and no model call.
 */

import { type ChildProcess, spawn as nodeSpawn } from "node:child_process";

export type SpawnFn = typeof nodeSpawn;
export type KillFn = (pid: number, signal: NodeJS.Signals | 0) => void;

export interface SuperviseOptions {
	command: string;
	args: string[];
	cwd: string;
	env: NodeJS.ProcessEnv;
	/** Hard runtime cap. Fires a group SIGTERM, then SIGKILL after `graceMs`. */
	timeoutMs: number;
	/** Grace between SIGTERM and SIGKILL. Production default 5000 ms. */
	graceMs?: number;
	/** How long to keep polling for a group to disappear after SIGKILL. Default 1000 ms. */
	killWaitMs?: number;
	/** Poll interval used while waiting for a terminated group to disappear. Default 25 ms. */
	pollMs?: number;
	signal?: AbortSignal;
	onStdout?: (chunk: string) => void;
	onStderr?: (chunk: string) => void;
	/** Narrow test seam: alternate spawn implementation (a fake executable). */
	spawnFn?: SpawnFn;
	/** Narrow test seam: alternate `process.kill` (liveness probes). */
	killFn?: KillFn;
	/** Narrow test seam: alternate platform, so the Windows fallback is testable. */
	platform?: NodeJS.Platform;
}

export interface SuperviseResult {
	exitCode: number;
	timedOut: boolean;
	aborted: boolean;
	spawnError?: string;
}

export const DEFAULT_GRACE_MS = 5000;
const DEFAULT_KILL_WAIT_MS = 1000;
const DEFAULT_POLL_MS = 25;

export function superviseProcess(options: SuperviseOptions): Promise<SuperviseResult> {
	const { command, args, cwd, env, timeoutMs, signal, onStdout, onStderr } = options;
	const platform = options.platform ?? process.platform;
	const isWindows = platform === "win32";
	const spawnFn = options.spawnFn ?? nodeSpawn;
	const killFn: KillFn =
		options.killFn ??
		((pid, sig) => {
			process.kill(pid, sig);
		});
	const graceMs = options.graceMs ?? DEFAULT_GRACE_MS;
	const killWaitMs = options.killWaitMs ?? DEFAULT_KILL_WAIT_MS;
	const pollMs = options.pollMs ?? DEFAULT_POLL_MS;

	// Already-aborted is handled before spawning: there is no child to clean up, and the caller gets
	// the same per-child failure shape a mid-flight cancel produces.
	if (signal?.aborted) {
		return Promise.resolve({ exitCode: 1, timedOut: false, aborted: true });
	}

	return new Promise<SuperviseResult>((resolve) => {
		let proc: ChildProcess | undefined;
		let settled = false;
		let exited = false;
		let terminating = false;
		let timedOut = false;
		let aborted = false;
		let exitCode = 0;
		let spawnError: string | undefined;
		const timers = new Set<NodeJS.Timeout>();

		const addTimer = (fn: () => void, ms: number): void => {
			const timer = setTimeout(() => {
				timers.delete(timer);
				fn();
			}, ms);
			timers.add(timer);
		};

		const clearTimers = (): void => {
			for (const timer of timers) clearTimeout(timer);
			timers.clear();
		};

		const finish = (): void => {
			if (settled) return;
			settled = true;
			clearTimers();
			if (signal) signal.removeEventListener("abort", onAbort);
			if (proc) {
				proc.removeListener("close", onClose);
				proc.removeListener("error", onError);
			}
			resolve({ exitCode, timedOut, aborted, spawnError });
		};

		// The guarantee is per process group: on POSIX the leader is detached into its own group, so
		// `-pid` reaches every same-group descendant, even after the leader itself has exited.
		const groupAlive = (): boolean => {
			if (!proc || !proc.pid) return !exited;
			if (isWindows) return !exited;
			try {
				killFn(-proc.pid, 0);
				return true;
			} catch {
				return false;
			}
		};

		const signalGroup = (sig: NodeJS.Signals): void => {
			if (!proc) return;
			const pid = proc.pid;
			if (!isWindows && pid) {
				try {
					killFn(-pid, sig);
				} catch {
					/* group already gone */
				}
			}
			try {
				proc.kill(sig);
			} catch {
				/* already gone */
			}
		};

		const escalate = (): void => {
			if (settled) return;
			if (!groupAlive()) {
				finish();
				return;
			}
			signalGroup("SIGKILL");
			const giveUpAt = Date.now() + killWaitMs;
			const poll = (): void => {
				if (settled) return;
				// SIGKILL cannot be ignored, but the group may take a moment to be reaped; give it a
				// bounded window and then resolve rather than hanging on a zombie group.
				if (!groupAlive() || Date.now() >= giveUpAt) {
					finish();
					return;
				}
				addTimer(poll, pollMs);
			};
			addTimer(poll, pollMs);
		};

		const terminate = (kind: "abort" | "timeout"): void => {
			if (settled || terminating) return;
			terminating = true;
			if (kind === "timeout") timedOut = true;
			if (kind === "abort") aborted = true;
			signalGroup("SIGTERM");
			if (!groupAlive()) {
				finish();
				return;
			}
			addTimer(escalate, graceMs);
		};

		const onAbort = (): void => terminate("abort");

		const onClose = (code: number | null, signalName: NodeJS.Signals | null): void => {
			exited = true;
			exitCode = code ?? (terminating || signalName ? 1 : 0);
			if (!terminating || !groupAlive()) finish();
			// Otherwise a same-group descendant is still alive; `escalate` will SIGKILL the group.
		};

		const onError = (err: Error): void => {
			spawnError = err?.message || String(err);
			exited = true;
			exitCode = 1;
			finish();
		};

		try {
			proc = spawnFn(command, args, {
				cwd,
				env,
				shell: false,
				stdio: ["ignore", "pipe", "pipe"],
				detached: !isWindows,
			});
		} catch (err) {
			spawnError = err instanceof Error ? err.message : String(err);
			exitCode = 1;
			finish();
			return;
		}

		proc.stdout?.on("data", (data: Buffer | string) => onStdout?.(data.toString()));
		proc.stderr?.on("data", (data: Buffer | string) => onStderr?.(data.toString()));
		proc.on("error", onError);
		proc.on("close", onClose);

		if (signal) {
			signal.addEventListener("abort", onAbort, { once: true });
			// Re-check: the signal may have aborted between the top-of-function check and attach.
			if (signal.aborted) onAbort();
			else addTimer(() => terminate("timeout"), timeoutMs);
		} else {
			addTimer(() => terminate("timeout"), timeoutMs);
		}
	});
}
