/**
 * The one place that decides whether a live-surface mutation may be driven from the session that is
 * calling: `wow_framework op=integration.integrate` writes the `bots` branch, and
 * `op=promotion.promote` rebuilds the image and re-stands the LIVE stack. Both belong to the main session alone -
 * `AGENTS.md`, *Safety contract* #4: "no `work.sh integrate|promote` as a side effect of another task" -
 * while a slice owns `stacks/active/<slice>/` and hands its branch back through `yield`.
 *
 * Why this lives in the tools and not in the agent definition: an agent's `tools:` list cannot express
 * the boundary. Project custom tools (`.omp/tools/*.ts`) are auto-enabled into every unrestricted
 * session, so a task subagent is handed all of them whatever its own list says - verified 2026-10-01
 * against the 88 recorded `wow_slice` spawns, whose `session_init.tools` carried `wow_integration`,
 * `wow_promotion`, `wow_prune_slices` and `wow_update_third_party_cores` even though the agent declares
 * none of them (`omp://custom-tools.md`, "How tools are exposed").
 *
 * The only caller signal a custom tool is given is its own `ctx.sessionManager`, so that is what this
 * reads:
 *
 *   * a task subagent's session JSONL carries a `session_init` record naming its agent type
 *     (`"agent":"wow_slice"`); a top-level session has no `session_init` record at all (measured on
 *     both kinds of session file, 2026-10-01);
 *   * the head of the file is enough - the record is written at spawn, before the child's first turn.
 *
 * **This is an affordance guard, not a sandbox.** A slice also holds `bash`, so a session that ignores
 * its prompt can still run `./framework/work.sh promote` by hand; the prompt carries the boundary, and
 * this only removes the advertised route the model reaches for first. It therefore fails *open*: a
 * session manager that exposes no file, or a head we cannot parse, is allowed through rather than
 * blocking the main session on an unreadable signal.
 */

/** How much of the session JSONL to look at - the `session_init` record's system prompt is ~21 KB. */
const SESSION_HEAD_BYTES = 262_144;

/** The ops only the main session may drive; every other op is a read-only `report`/`check`. */
const LIVE_OP: Record<string, true> = { integrate: true, promote: true };

type SessionFileCarrier = { getSessionFile?: () => unknown };

type ExecApi = {
  cwd: string;
  exec: (
    command: string,
    args: string[],
    options?: { cwd?: string; signal?: AbortSignal },
  ) => Promise<{ code?: number; stdout?: string; stderr?: string; killed?: boolean }>;
};

/**
 * The agent type of the session a tool is running in, or `undefined` for a top-level session.
 *
 * Split out of `subagentLiveRefusal` on 2026-10-01, when `wow_live` needed the same question answered
 * for a different reason (the live stack is the main session's to drive). The signal is the same one
 * the live-op guard has always used; there is no second way to ask it.
 */
export async function subagentName(pi: ExecApi, sessionManager: unknown): Promise<string | undefined> {
  const getFile = (sessionManager as SessionFileCarrier | undefined)?.getSessionFile;
  if (typeof getFile !== "function") return undefined;
  let file: unknown;
  try {
    file = getFile.call(sessionManager);
  } catch {
    return undefined;
  }
  if (typeof file !== "string" || file.length === 0) return undefined;

  const head = await pi.exec("head", ["-c", String(SESSION_HEAD_BYTES), file], { cwd: pi.cwd });
  if (typeof head.stdout !== "string") return undefined;
  for (const line of head.stdout.split("\n")) {
    if (!line.includes('"session_init"')) continue;
    let record: { type?: unknown; agent?: unknown };
    try {
      record = JSON.parse(line);
    } catch {
      continue; // the byte cap can cut the last line mid-record
    }
    if (record.type !== "session_init") continue;
    if (typeof record.agent !== "string" || record.agent.length === 0) return undefined;
    return record.agent;
  }
  return undefined;
}

/**
 * @returns the refusal text when `op` is a live-surface mutation called from a subagent session, else
 *          `undefined` (the call may proceed).
 */
export async function subagentLiveRefusal(
  pi: ExecApi,
  sessionManager: unknown,
  op: string,
): Promise<string | undefined> {
  if (LIVE_OP[op] !== true) return undefined;
  const agent = await subagentName(pi, sessionManager);
  if (agent === undefined) return undefined;
  return (
    `\`${op}\` is a live-surface mutation and this tool is running in the **${agent}** subagent ` +
    `session, which owns one slice and nothing else. Integration and promotion are serial and belong ` +
    `to the main session (\`AGENTS.md\`, *Safety contract* #4); hand work back with \`yield\` instead - ` +
    `commit inside \`stacks/active/<slice>/tree\` and let the main agent replay the branch. ` +
    `\`op=report\` and \`op=check\` stay available here.`
  );
}
