/** Selftest for delegate's agent parsing (offline: no pi, no model). `bun run tools/delegate/tests/delegate.ts` */
import { readFileSync } from "node:fs";

import { parseAgent } from "../delegate.ts";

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

console.log(failed ? `delegate selftest: ${failed} FAILED` : "delegate selftest: ALL OK");
process.exit(failed ? 1 : 0);
