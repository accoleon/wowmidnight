/** Selftest for delegate's agent parsing (offline: no pi, no model). `bun run tools/delegate/tests/delegate.ts` */
import { readFileSync } from "node:fs";

import { markArgs, parseAgent, runAddArgs } from "../delegate.ts";

let failed = 0;
const eq = (name: string, got: unknown, want: unknown) => {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  if (!ok) failed++;
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${ok ? "" : ` got ${JSON.stringify(got)} want ${JSON.stringify(want)}`}`);
};

const t = parseAgent("wow_tooling", readFileSync(".pi/agents/wow_tooling.md", "utf8"));
eq("tooling model", t.model, "deepseek/deepseek-flash");
eq("tooling thinking", t.thinking, "low");
eq("tooling tools", t.tools, ["read", "write", "edit", "grep", "find", "ls", "bash"]);
eq("tooling prompt has no frontmatter", t.prompt.startsWith("---"), false);

const s = parseAgent("wow_slice", readFileSync(".pi/agents/wow_slice.md", "utf8"));
eq("slice model falls back", s.model, undefined);
eq("slice tools include wow_stack", s.tools?.includes("wow_stack"), true);

eq("no frontmatter", parseAgent("x", "just a prompt"), { name: "x", prompt: "just a prompt" });

const ra = runAddArgs(423, { agent: "wow_tooling", model: "deepseek/deepseek-flash", startedMs: Date.UTC(2026, 9, 9, 13, 20, 0, 500),
  endedMs: Date.UTC(2026, 9, 9, 13, 45, 7), turns: 12, tokens: 3400, cost: 0.0123456, log: "/x/delegate/2026-wow_tooling.jsonl" });
eq("run-add argv", ra.join(" "), "run add 423 --phase run --route deepseek --model deepseek-flash --agent wow_tooling --started 2026-10-09T13:20:00Z " +
  "--ended 2026-10-09T13:45:07Z --calls 12 --tokens 3400 --usd 0.012346 --source delegate:2026-wow_tooling.jsonl");
eq("mark argv", markArgs(384, "wow_tooling", "deepseek/deepseek-flash").join(" "),
  "mark 384 start --if-absent --route deepseek --model deepseek-flash --agent wow_tooling");
eq("mark argv, other provider", markArgs(5, "wow_slice", "openai/x").slice(4, 6).join(" "), "--route other");

console.log(failed ? `delegate selftest: ${failed} FAILED` : "delegate selftest: ALL OK");
process.exit(failed ? 1 : 0);
