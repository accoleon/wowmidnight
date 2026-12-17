/**
 * resume-rules - the PreToolUse check for SendMessage: a message to a wow_slice run that has finished and whose
 * transcript is large reloads that whole transcript into every step of the resumed run, so it is refused with
 * the `roadmap handoff` command that builds a fresh run's prompt instead.
 *
 * What the hook input carries: the SendMessage call's `tool_input.to` (the target run's agent id) and the
 * sending session's `transcript_path`. The target is read from `<session dir>/subagents/agent-<id>.jsonl`
 * and its `agent-<id>.meta.json` (`agentType`, `description`, `finished`). The input names neither the target's
 * type nor its state. A run is finished when its meta says `finished: true` or its transcript's last record is
 * an assistant message that ended its turn with text and no tool call (the final report or hand-back); a run
 * that is still working ends on a tool call or a tool result. An unreadable target passes (fails open).
 */
import { readFileSync, statSync } from "node:fs";
import { join } from "node:path";

export const RESUME_TOKEN_LIMIT = 100_000;
const BYTES_PER_TOKEN = 4;

export type ResumeEnv = { limitTokens?: number };

type Rec = { type?: string; message?: { role?: string; stop_reason?: string | null; content?: unknown } };

/**
 * Whether a transcript's text ends on a final report: its last assistant record calls SubagentHandback (the run's
 * hand-back, followed only by that call's result), or is an end_turn with no tool_use.
 */
export function endsFinished(jsonl: string): boolean {
  const lines = jsonl.split("\n").filter((l) => l.trim());
  for (let i = lines.length - 1; i >= 0; i--) {
    let o: Rec;
    try {
      o = JSON.parse(lines[i]) as Rec;
    } catch {
      return false;
    }
    if (o.type !== "assistant" && o.type !== "user") continue;   // bookkeeping records (attachment, summary, system) do not count
    const c = o.message?.content;
    const parts = Array.isArray(c) ? (c as { type?: string; name?: string }[]).filter((x) => x && typeof x === "object") : [];
    if (o.type === "user") {
      if (parts.length && parts.every((x) => x.type === "tool_result")) continue;   // a tool's result: look at the call
      return false;   // a new prompt or message: the run was resumed
    }
    if (parts.some((x) => x.type === "tool_use" && x.name === "SubagentHandback")) return true;
    const tools = parts.some((x) => x.type === "tool_use");
    return !tools && o.message?.stop_reason === "end_turn";
  }
  return false;
}

/** The slice a run's prompt names (`Slice name: X`, a leading `Slice iNNNNx`, `./stack.sh new X`, `stacks/active/X`, `slice-iNNNN`). */
export function sliceOf(prompt: string): string | undefined {
  const m =
    /Slice name:\s*`?([\w-]+)/i.exec(prompt) ??
    /^Slice (i\d+\w*)\b/m.exec(prompt) ??
    /stack\.sh\s+new\s+([\w-]+)/.exec(prompt) ??
    /stacks\/active\/([\w-]+)/.exec(prompt) ??
    /\bslice-(i\d+\w*)/.exec(prompt);
  return m?.[1];
}

function firstUserText(jsonl: string): string {
  for (const line of jsonl.split("\n")) {
    if (!line.trim()) continue;
    try {
      const o = JSON.parse(line) as Rec;
      if (o.type !== "user") continue;
      const c = o.message?.content;
      if (typeof c === "string") return c;
      if (Array.isArray(c)) return c.map((x) => (x && typeof x === "object" && "text" in x ? String((x as { text: unknown }).text) : "")).join("\n");
      return "";
    } catch {
      return "";
    }
  }
  return "";
}

/**
 * The refusal for a SendMessage to a finished, large wow_slice run, else undefined.
 * `item` is read from the run's description (`itemOf`), passed in to keep this file free of the adapter.
 */
export function resumeRefusal(
  to: unknown,
  parentTranscript: string | undefined,
  itemOf: (text: string) => number | undefined,
  env: ResumeEnv = {},
): string | undefined {
  if (typeof to !== "string" || !/^[\w-]+$/.test(to) || !parentTranscript) return undefined;
  const id = to.replace(/^agent-/, "");
  const base = join(parentTranscript.replace(/\.jsonl$/, ""), "subagents", `agent-${id}`);
  const limit = env.limitTokens ?? (Number(process.env.WOW_RESUME_TOKEN_LIMIT) || RESUME_TOKEN_LIMIT);
  try {
    const meta = JSON.parse(readFileSync(`${base}.meta.json`, "utf8")) as { agentType?: string; description?: string; finished?: boolean };
    if (meta.agentType !== "wow_slice") return undefined;
    const bytes = statSync(`${base}.jsonl`).size;
    const tokens = Math.round(bytes / BYTES_PER_TOKEN);
    if (tokens < limit) return undefined;
    const text = readFileSync(`${base}.jsonl`, "utf8");
    if (meta.finished !== true && !endsFinished(text)) return undefined;
    const prompt = firstUserText(text);
    const item = itemOf(meta.description ?? "") ?? itemOf(prompt);
    const slice = sliceOf(prompt);
    const cmd = `tools/roadmap/roadmap handoff ${item ?? "<N>"} --slice ${slice ?? "<slice>"}`;
    return (
      `resume-guard: the wow_slice run ${id} has finished and its transcript is about ${Math.round(tokens / 1000)}k tokens ` +
      `(limit ${Math.round(limit / 1000)}k); a message resumes it and reloads the whole transcript into every step. ` +
      `Start a fresh wow_slice Agent call instead: run \`${cmd}\`, fill its \`## Task\` with the review's findings, ` +
      `and use the output as the new run's prompt (the description names the item).`
    );
  } catch {
    return undefined;
  }
}
