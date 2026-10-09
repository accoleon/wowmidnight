/**
 * Selftest for the Claude Code PreToolUse adapter. Run from the repository root:
 *
 *     bun run tools/hooks/tests/claude-pretooluse.ts
 *
 * Drives `decide()` directly (no session, no model) over the command shapes each rule exists for.
 */
import { decide, render, type HookInput } from "../claude-pretooluse.ts";

const ROOT = process.cwd();
let failed = 0;

function check(name: string, input: HookInput, want: "allow" | "deny" | "context"): void {
  const d = decide({ cwd: ROOT, ...input }, ROOT);
  const got = d === undefined ? "allow" : "deny" in d ? "deny" : "context";
  const ok = got === want;
  if (!ok) failed++;
  console.log(`${ok ? "ok  " : "FAIL"} ${name} (want ${want}, got ${got})`);
}

const bash = (command: string, agent_type?: string): HookInput => ({ tool_name: "Bash", tool_input: { command }, agent_type });
const edit = (file_path: string, agent_type?: string): HookInput => ({ tool_name: "Edit", tool_input: { file_path }, agent_type });

// noise rules (shared with the omp hook)
check("root recursive grep", bash('grep -rn "Foo" .'), "deny");
check("scoped recursive grep", bash('grep -rn "Foo" docs/'), "allow");
check("tail -f log", bash("tail -f logs/worldserver/Server.log"), "deny");
check("unbounded docker logs", bash("docker logs wowmidnight-worldserver"), "deny");
check("bounded docker logs", bash("docker logs --tail 50 wowmidnight-worldserver"), "allow");
check("cat DBErrors", bash("cat logs/worldserver/DBErrors.log"), "deny");

// worktree guard (roadmap 380): raw removals of isolation worktrees/branches are refused
check("guard: worktree remove .claude", bash("git worktree remove .claude/worktrees/foo"), "deny");
check("guard: worktree remove --force .omp", bash("git worktree remove --force .omp/worktrees/foo"), "deny");
check("guard: worktree remove absolute", bash("git -C /repo worktree remove /repo/.claude/worktrees/foo"), "deny");
check("guard: branch -D tooling", bash("git branch -D tooling/foo"), "deny");
check("guard: branch -d isolate", bash("git branch -d isolate/foo"), "deny");
check("guard: branch --delete tooling", bash("git branch --delete tooling/foo"), "deny");
check("guard: branch -D refs/heads/tooling", bash("git branch -D refs/heads/tooling/foo"), "deny");
check("guard: branch -D slice allowed", bash("git branch -D slice/foo"), "allow");
check("guard: worktree list allowed", bash("git worktree list"), "allow");
check("guard: worktree add allowed", bash("git worktree add .claude/worktrees/foo"), "allow");
check("guard: branch -m tooling allowed", bash("git branch -m tooling/foo hold/foo"), "allow");
check("guard: isolate CLI allowed", bash("tools/isolate/isolate remove foo"), "allow");

// subagent guard: main session is never refused by it
check("main: live console", bash("tools/observe/observe live console 'server info'"), "allow");
check("main: integrate", bash("framework/work.sh integrate"), "allow");
check("slice: live console", bash("tools/observe/observe live console 'server info'", "wow_slice"), "deny");
check("slice: own console", bash("tools/observe/observe myslice console 'server info'", "wow_slice"), "allow");
check("slice: promote", bash("./framework/work.sh promote", "wow_slice"), "deny");
check("slice: framework integrate", bash("tools/framework/framework integration integrate", "wow_slice"), "deny");
check("slice: framework report", bash("tools/framework/framework integration report", "wow_slice"), "allow");
check("slice: bare compose", bash("docker compose restart worldserver", "wow_slice"), "deny");
check("slice: restart live", bash("docker restart wowmidnight-worldserver", "wow_slice"), "deny");
check("slice: dev-loop --stack", bash("./dev-loop.sh --stack myslice", "wow_slice"), "allow");
check("slice: dev-loop live", bash("./dev-loop.sh", "wow_slice"), "deny");
check("slice: stack.sh new", bash("./stack.sh new myslice --bots 2", "wow_slice"), "allow");
check("tooling: stack.sh", bash("./stack.sh list", "wow_tooling"), "deny");
check("tooling: bun test", bash("bun run tools/hooks/tests/claude-pretooluse.ts", "wow_tooling"), "allow");

// write scope
check("main: edit tools", edit(`${ROOT}/tools/observe/observe`), "allow");
check("slice: edit own tree", edit(`${ROOT}/stacks/active/myslice/tree/src/a.cpp`, "wow_slice"), "allow");
check("slice: edit tools", edit(`${ROOT}/tools/observe/observe`, "wow_slice"), "deny");
check("slice: edit live conf", edit(`${ROOT}/configs/worldserver.conf`, "wow_slice"), "deny");
check("slice: scratch outside repo", edit("/tmp/x/notes.md", "wow_slice"), "allow");
check("tooling: edit tools", edit(`${ROOT}/tools/observe/observe`, "wow_tooling"), "allow");
check("tooling: edit trinitycore", edit(`${ROOT}/trinitycore/src/a.cpp`, "wow_tooling"), "deny");
check("tooling: roadmap master", edit(`${ROOT}/roadmap/items.sqlite`, "wow_tooling"), "deny");

// reads
check("read small file", { tool_name: "Read", tool_input: { file_path: `${ROOT}/check.sh` } }, "allow");
check("read big doc whole", { tool_name: "Read", tool_input: { file_path: `${ROOT}/docs/traps.md` } }, "context");
check("read big doc ranged", { tool_name: "Read", tool_input: { file_path: `${ROOT}/docs/traps.md`, offset: 1, limit: 50 } }, "allow");

// output shape
const out = JSON.parse(render({ deny: "x" }));
if (out.hookSpecificOutput?.permissionDecision !== "deny") {
  failed++;
  console.log("FAIL render shape");
}

console.log(failed ? `claude-pretooluse selftest: ${failed} FAILED` : "claude-pretooluse selftest: ALL OK");
process.exit(failed ? 1 : 0);
