/**
 * Selftest for the pi `task` delegation (item 376):
 *   - agent discovery reads this repo's `.pi/agents/wow_slice.md` (project scope) with the pi tool
 *     names, the low thinking level and the report contract the task tool relies on;
 *   - the factory registers a tool named `task`.
 *
 *     bun run .pi/extensions/tests/task.ts
 *
 * The child-spawn path needs a real `pi` process and a real model, so it is exercised by the item's
 * live acceptance run, not here; this pins the discovery and registration the spawn depends on.
 */
import { discoverAgents } from "../task/agents.ts";
import taskExtension from "../task/index.ts";

const ROOT = new URL("../../../", import.meta.url).pathname.replace(/\/+$/, "");

let failures = 0;
function check(name: string, ok: boolean, detail = ""): void {
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${ok || !detail ? "" : `\n      ${detail}`}`);
  if (!ok) failures++;
}

// ---- agent discovery --------------------------------------------------------------------------
const { agents, projectAgentsDir } = discoverAgents(ROOT, "both");
const wow = agents.find((a) => a.name === "wow_slice");

check("the project agents dir is this repo's .pi/agents", projectAgentsDir === `${ROOT}/.pi/agents`, String(projectAgentsDir));
check("wow_slice is discovered", wow !== undefined);
if (wow) {
  check("wow_slice is a project agent", wow.source === "project", wow.source);
  check("wow_slice runs at thinkingLevel low", wow.thinkingLevel === "low", String(wow.thinkingLevel));
  const tools = wow.tools ?? [];
  check(
    "wow_slice can reach the slice tools",
    ["wow_stack", "wow_client", "wow_db2", "wow_sql_migration"].every((t) => tools.includes(t)),
    JSON.stringify(tools),
  );
  check(
    "wow_slice uses pi's tool names (find, not glob) and not omp's yield",
    tools.includes("find") && !tools.includes("glob") && !tools.includes("yield"),
    JSON.stringify(tools),
  );
  check(
    "wow_slice's prompt carries the report contract",
    wow.systemPrompt.includes("## Evidence") && wow.systemPrompt.includes("## Blockers"),
  );
  check(
    "wow_slice's prompt bars the live routes",
    wow.systemPrompt.includes("framework/work.sh integrate") && wow.systemPrompt.includes("wow_live") === false,
  );
}

// ---- registration -----------------------------------------------------------------------------
let registered: { name: string; description: string } | undefined;
let calls = 0;
(taskExtension as unknown as (pi: unknown) => void)({
  registerTool: (t: { name: string; description: string }) => {
    registered = t;
  },
  exec: async () => {
    calls++;
    return { code: 0, stdout: "", stderr: "" };
  },
});
check("the factory registers the `task` tool", registered?.name === "task", registered?.name);
check(
  "the description names wow_slice and the runtime cap",
  Boolean(registered?.description.includes("wow_slice") && registered?.description.includes("50 min")),
  registered?.description,
);
check("registration alone does not shell out", calls === 0, String(calls));

console.log(failures ? `\n${failures} check(s) failed` : "\nall checks passed");
process.exit(failures ? 1 : 0);
