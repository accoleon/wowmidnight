#!/usr/bin/env bun
// PostToolUse hook for AskUserQuestion (item 664): record the user's answer to every question that names an
// item, so `roadmap queue add N` can require that the USER approved item N in this session (the PreToolUse
// gate in claude-pretooluse.ts). A run without `acceptance: pass`, or with review findings, lands only after
// the human said so - the reviewing session asks, it never approves itself.
import { appendFileSync, mkdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";

export type Approval = { ts: string; session_id: string; item: number; question: string; answer: string };

export function approvalsFile(root: string): string {
  const rt = process.env.RUNTIME_ROOT;
  return join(rt && rt.length ? rt : join(dirname(root), "wowmidnight-runtime"), "roadmap", "approvals.jsonl");
}

/** The item a question names (`item 664`, `#664`), or undefined. */
export function itemNamed(text: string): number | undefined {
  const m = text.match(/(?:\bitem\s+|#)(\d{2,4})\b/i);
  return m ? Number(m[1]) : undefined;
}

/** question -> answer, from whichever shape the hook payload carries. */
export function answersOf(input: Record<string, unknown>): Map<string, string> {
  const out = new Map<string, string>();
  const ti = (input.tool_input ?? {}) as Record<string, unknown>;
  const tr = input.tool_response as unknown;
  for (const src of [ti.answers, (tr as Record<string, unknown> | undefined)?.answers])
    if (src && typeof src === "object") for (const [q, a] of Object.entries(src)) out.set(q, String(a));
  const text = typeof tr === "string" ? tr : JSON.stringify(tr ?? "");
  for (const m of text.matchAll(/"((?:[^"\\]|\\.)*)"="((?:[^"\\]|\\.)*)"/g)) if (!out.has(m[1])) out.set(m[1], m[2]);
  return out;
}

export function approvalsFrom(input: Record<string, unknown>, now = new Date()): Approval[] {
  const session = String(input.session_id ?? "");
  const rows: Approval[] = [];
  for (const [question, answer] of answersOf(input)) {
    const item = itemNamed(question);
    if (item !== undefined) rows.push({ ts: now.toISOString(), session_id: session, item, question, answer });
  }
  return rows;
}

if (import.meta.main) {
  try {
    const input = JSON.parse(await Bun.stdin.text()) as Record<string, unknown>;
    if (input.tool_name === "AskUserQuestion") {
      const env = process.env.CLAUDE_PROJECT_DIR;
      const root = env && env.length ? env : resolve(dirname(new URL(import.meta.url).pathname), "../..");
      const file = approvalsFile(root);
      const rows = approvalsFrom(input);
      if (rows.length) {
        mkdirSync(dirname(file), { recursive: true });
        appendFileSync(file, rows.map((r) => JSON.stringify(r)).join("\n") + "\n");
      }
    }
  } catch {
    // a recorder must never break the turn; a missing row only means `queue add` asks again
  }
}
