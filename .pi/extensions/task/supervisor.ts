/**
 * Subprocess supervisor for the `task` tool (roadmap 379).
 *
 * Source review of the inline spawn/timeout block in `index.ts` found three defects:
 *
 *   1. TERM->KILL escalation tested `proc.killed`, which Node sets as soon as a signal is *sent*,
 *      not when the child *exits* — so a child that ignored SIGTERM was never SIGKILLed. The same
 *      confusion read process exit from the stdio `close` event, so a descendant that inherited the
 *      leader's stdout pipe could keep the supervisor from ever seeing the exit.
 *   2. only the direct child was signalled; a descendant (a `stack.sh`/`docker` wrapper, a `tail -f`)
 *      survived the leader and kept the slot/pipe.
 *   3. timeout and abort were raised as thrown errors, so a parallel batch's `Promise.all` discarded
 *      every successful sibling.
 *
 * This module owns the termination state machine. Process exit (`exit`) and stdio closure (`close`)
 * are tracked separately: normal completion waits for `close` so the final stdout/stderr is flushed
 * (bounded, in case a descendant inherited the pipe), while termination escalates on the actual exit
 * is bounded by `graceMs + killWaitMs + drainMs` (plus polling/scheduling delay), even when a
 * descendant holds the inherited pipe.
 *
 * On cancellation/timeout the child is spawned detached on POSIX so `kill(-pid, sig)` targets the
 * whole group, including same-group descendants after the leader exits. Deliberately escaped
 * daemons (a child that calls `setsid`/`detached: true` itself) are not sandboxed. Group liveness distinguishes ESRCH (the
 * group is gone) from EPERM/other failures (the group still exists, or we cannot tell) and a failed
 * signal is reported in `terminationError` rather than silently swallowed. On Windows there are no
 * process groups here: only the direct child is signalled (`proc.kill`), so a detached descendant
 * can outlive its leader — documented rather than hidden.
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
	/** Optional hard runtime cap. Fires a group SIGTERM, then SIGKILL after `graceMs`. Default off. */
	timeoutMs?: number;
	/** Optional idle cap (item 722): no stdout chunk for this long terminates the group like the timeout. Default off. */
	idleMs?: number;
	/** Grace between SIGTERM and SIGKILL. Production default 5000 ms. */
	graceMs?: number;
	/** How long to keep polling for a group to disappear after SIGKILL. Default 1000 ms. */
	killWaitMs?: number;
	/** Poll interval used while waiting for a terminated group to disappear. Default 25 ms. */
	pollMs?: number;
	/**
	 * How long a normally-exited child's pipes may stay open before the supervisor gives up on
	 * `close` and detaches them. Only reached when a descendant inherited the pipe. Default 1000 ms.
	 */
	drainMs?: number;
	signal?: AbortSignal;
	/** The caller saw the run finish (item 730): terminate a group a lingering descendant keeps alive, as a success. */
	endSignal?: AbortSignal;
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
	/** True when `idleMs` elapsed with no stdout (the run was terminated for idling). */
	idled?: boolean;
	aborted: boolean;
	/** True when `endSignal` stopped a finished run: the exit code is 0, not the signal's. */
	ended?: boolean;
	spawnError?: string;
	/** Set when SIGTERM/SIGKILL could not be delivered (e.g. EPERM); the child may still be alive. */
	terminationError?: string;
}

export const DEFAULT_GRACE_MS = 5000;
const DEFAULT_KILL_WAIT_MS = 1000;
const DEFAULT_POLL_MS = 25;
const DEFAULT_DRAIN_MS = 1000;

function errMessage(err: unknown): string {
	if (err instanceof Error) return err.message;
	return String(err);
}

/** A missing process/group (`ESRCH`); any other failure means it may still exist. */
function isNoSuchProcess(err: unknown): boolean {
	return typeof err === "object" && err !== null && (err as { code?: unknown }).code === "ESRCH";
}

export function superviseProcess(options: SuperviseOptions): Promise<SuperviseResult> {
	const { command, args, cwd, env, timeoutMs, idleMs, signal, endSignal, onStdout, onStderr } = options;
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
	const drainMs = options.drainMs ?? DEFAULT_DRAIN_MS;

	// Already-aborted is handled before spawning: there is no child to clean up, and the caller gets
	// the same per-child failure shape a mid-flight cancel produces.
	if (signal?.aborted) {
		return Promise.resolve({ exitCode: 1, timedOut: false, aborted: true });
	}

	return new Promise<SuperviseResult>((resolve) => {
		let proc: ChildProcess | undefined;
		let settled = false;
		/** The process itself actually exited (`exit`), independent of its stdio streams closing. */
		let processExited = false;
		/** `close`: the process exited *and* every stdio stream ended. */
		let streamsClosed = false;
		let terminating = false;
		let timedOut = false;
		let idled = false;
		let idleTimer: NodeJS.Timeout | undefined;
		let aborted = false;
		let ended = false;
		let exitCode = 0;
		let spawnError: string | undefined;
		let terminationError: string | undefined;
		let draining = false;
		const timers = new Set<NodeJS.Timeout>();

		const addTimer = (fn: () => void, ms: number): void => {
			const timer = setTimeout(() => {
				timers.delete(timer);
				fn();
			}, ms);
			timers.add(timer);
		};

		const clearTimers = (): void => {
			if (idleTimer) clearTimeout(idleTimer);
			for (const timer of timers) clearTimeout(timer);
			timers.clear();
		};

		const recordTerminationError = (message: string): void => {
			if (!terminationError) terminationError = message;
		};

		const detachStream = (stream: any, handler: (data: Buffer | string) => void): void => {
			if (!stream) return;
			try {
				stream.removeListener?.("data", handler);
				stream.pause?.();
				// Swallow a late stream error after the owner is gone, then release the pipe handle.
				stream.on?.("error", () => {});
				stream.destroy?.();
			} catch {
				/* already destroyed or never opened */
			}
		};

		const finish = (): void => {
			if (settled) return;
			settled = true;
			clearTimers();
			if (signal) signal.removeEventListener("abort", onAbort);
			if (endSignal) endSignal.removeEventListener("abort", onEnd);
			if (proc) {
				proc.removeListener("exit", onExit);
				proc.removeListener("close", onClose);
				proc.removeListener("error", onError);
				detachStream(proc.stdout, onStdoutData);
				detachStream(proc.stderr, onStderrData);
			}
			// A timeout/cancel is a supervised failure even when the leader exited 0 (a child that
			// traps SIGTERM and exits cleanly must not read as success).
			if ((timedOut || aborted || idled) && exitCode === 0) exitCode = 1;
			else if (ended) exitCode = 0;
			resolve({ exitCode, timedOut, idled: idled || undefined, aborted, ended: ended || undefined, spawnError, terminationError });
		};

		// Process-group scope: on POSIX the leader is detached into its own group, so
		// `-pid` reaches every same-group descendant, even after the leader itself has exited.
		const groupAlive = (): boolean => {
			if (!proc || !proc.pid) return !processExited;
			if (isWindows) return !processExited;
			try {
				killFn(-proc.pid, 0);
				return true;
			} catch (err) {
				// ESRCH: no process left in the group. EPERM/anything else: the group may still be
				// alive and we merely cannot signal it — treat as alive so escalation stays bounded
				// and a denied signal is not misreported as a killed group.
				return !isNoSuchProcess(err);
			}
		};

		const signalGroup = (sig: NodeJS.Signals): void => {
			if (!proc) return;
			const pid = proc.pid;
			if (!isWindows && pid) {
				try {
					killFn(-pid, sig);
					// The group signal reached the leader too; never also signal it directly.
					return;
				} catch (err) {
					if (!isNoSuchProcess(err)) {
						recordTerminationError(`Failed to signal process group ${pid} with ${sig}: ${errMessage(err)}`);
					}
					// Group gone (or denied): fall through to a direct signal for the leader only if it
					// is known to still be alive.
				}
			}
			if (processExited) return;
			try {
				proc.kill(sig);
			} catch (err) {
				if (!isNoSuchProcess(err)) {
					recordTerminationError(`Failed to signal child ${pid ?? "?"} with ${sig}: ${errMessage(err)}`);
				}
			}
		};

		// `exit` and a vanished group do not imply buffered stdout/stderr has drained. Keep the
		// data listeners until `close`, with a single bounded drain timer for inherited pipes.
		const drainThenFinish = (): void => {
			if (settled) return;
			if (streamsClosed) {
				finish();
				return;
			}
			if (!draining) {
				draining = true;
				addTimer(finish, drainMs);
			}
		};

		const escalate = (): void => {
			if (settled) return;
			if (!groupAlive()) {
				drainThenFinish();
				return;
			}
			signalGroup("SIGKILL");
			const giveUpAt = Date.now() + killWaitMs;
			const poll = (): void => {
				if (settled) return;
				// SIGKILL cannot be ignored, but the group may take a moment to be reaped, and a denied
				// kill may never land: give it a bounded window and then resolve rather than hanging.
				if (!groupAlive()) {
					drainThenFinish();
					return;
				}
				if (Date.now() >= giveUpAt) {
					recordTerminationError("Process/group still present after SIGKILL wait; cleanup could not be confirmed (may include zombies).");
					finish();
					return;
				}
				addTimer(poll, pollMs);
			};
			addTimer(poll, pollMs);
		};

		const terminate = (kind: "abort" | "timeout" | "idle" | "end"): void => {
			if (settled || terminating) return;
			terminating = true;
			if (kind === "timeout") timedOut = true;
			if (kind === "abort") aborted = true;
			if (kind === "idle") idled = true;
			if (kind === "end") ended = true;
			signalGroup("SIGTERM");
			if (!groupAlive()) {
				drainThenFinish();
				return;
			}
			addTimer(escalate, graceMs);
		};

		const onAbort = (): void => terminate("abort");
		const onEnd = (): void => terminate("end");

		const onExit = (code: number | null, signalName: NodeJS.Signals | null): void => {
			if (settled) return;
			processExited = true;
			exitCode = code ?? (signalName ? 1 : 0);
			if (terminating) {
				// Escalation (if the same-group descendant survived) is already scheduled; otherwise
				// the group is gone and this can settle now.
				if (!groupAlive()) drainThenFinish();
				return;
			}
			// Normal exit: preserve buffered output, but don't hang on inherited pipes.
			drainThenFinish();
		};

		const onClose = (code: number | null, signalName: NodeJS.Signals | null): void => {
			if (settled) return;
			streamsClosed = true;
			if (!processExited) {
				processExited = true;
				exitCode = code ?? (terminating || signalName ? 1 : 0);
			}
			if (terminating) {
				if (!groupAlive()) finish();
				return;
			}
			finish();
		};

		const onError = (err: Error): void => {
			if (settled) return;
			// ChildProcess.kill can emit `error` for a denied signal. This is not a spawn
			// failure and must not bypass the group's escalation/cleanup deadline.
			if (proc?.pid) {
				recordTerminationError(`Child process error: ${errMessage(err)}`);
				return;
			}
			spawnError = err?.message || String(err);
			if (!processExited) {
				processExited = true;
				exitCode = 1;
			}
			finish();
		};

		const armIdle = (): void => {
			if (!idleMs || idleMs <= 0 || settled || terminating) return;
			if (idleTimer) clearTimeout(idleTimer);
			idleTimer = setTimeout(() => terminate("idle"), idleMs);
		};
		const onStdoutData = (data: Buffer | string): void => {
			armIdle();
			onStdout?.(data.toString());
		};
		const onStderrData = (data: Buffer | string): void => onStderr?.(data.toString());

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

		armIdle();
		proc.stdout?.on("data", onStdoutData);
		proc.stderr?.on("data", onStderrData);
		proc.on("error", onError);
		proc.on("exit", onExit);
		proc.on("close", onClose);

		if (endSignal) {
			endSignal.addEventListener("abort", onEnd, { once: true });
			if (endSignal.aborted) onEnd();
		}
		if (signal) {
			signal.addEventListener("abort", onAbort, { once: true });
			// Re-check: the signal may have aborted between the top-of-function check and attach.
			if (signal.aborted) onAbort();
			else if (timeoutMs !== undefined) addTimer(() => terminate("timeout"), timeoutMs);
		} else if (timeoutMs !== undefined) {
			addTimer(() => terminate("timeout"), timeoutMs);
		}
	});
}
