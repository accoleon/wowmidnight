/**
 * The one place that decides whether a live-surface mutation may be driven from the session that is
 * calling. In omp this read the session JSONL for a `session_init` record; the pi runtime writes no
 * such marker, so this port uses the signal the task tool itself controls: it sets `WOW_SUBAGENT=<name>`
 * in the environment of every `pi` subprocess it spawns (`.pi/extensions/task/index.ts`).
 *
 * The boundary this encodes (AGENTS.md, *Safety contract* #4): integration and promotion write the
 * `bots` branch and rest the LIVE stack; the live worldserver console mutates live game state. All
 * three belong to the main session alone, while a slice owns `stacks/active/<slice>/` and hands its
 * branch back when it finishes.
 *
 * Why it lives in the tools and not in the agent definition: an agent's `tools:` list is a hint to
 * the spawner, not a capability boundary. **This is an affordance guard, not a sandbox.** A slice
 * also holds `bash`, so a session that ignores its prompt can still run the command by hand; the
 * prompt carries the boundary, and this removes only the advertised route. It therefore fails *open*:
 * an unset or empty marker is the main session.
 *
 * Ported from `.omp/tools/lib/subagent_guard.ts` (item 376).
 */

/** The ops only the main session may drive; every other op is a read-only `report`/`check`. */
const LIVE_OP: Record<string, true> = { integrate: true, promote: true };

/**
 * The agent type of the session a tool is running in, or `undefined` for a top-level session.
 * Set by the task tool on the child process; read directly from the environment because no pi
 * runtime object carries it.
 */
export function subagentName(): string | undefined {
  const name = process.env.WOW_SUBAGENT;
  return typeof name === "string" && name.length > 0 ? name : undefined;
}

/**
 * @returns the refusal text when `op` is a live-surface mutation called from a subagent session, else
 *          `undefined` (the call may proceed).
 */
export function subagentLiveRefusal(op: string): string | undefined {
  if (LIVE_OP[op] !== true) return undefined;
  const agent = subagentName();
  if (agent === undefined) return undefined;
  return (
    `\`${op}\` is a live-surface mutation and this tool is running in the **${agent}** subagent ` +
    `session, which owns one slice and nothing else. Integration and promotion are serial and belong ` +
    `to the main session (\`AGENTS.md\`, *Safety contract* #4); hand work back instead - commit inside ` +
    `\`stacks/active/<slice>/tree\` and let the main agent replay the branch.`
  );
}
