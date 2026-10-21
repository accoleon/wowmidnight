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
check("tail -f in a quoted argument", bash('tools/roadmap/roadmap record 1 --evidence "uses observe instead of tail -f/raw mysql"'), "allow");
check("docker logs -f in a quoted argument", bash("echo 'docker logs -f x'"), "allow");
check("tail -f after &&", bash("cd logs && tail -f Server.log"), "deny");
check("tail -f after then", bash("if true; then tail -f x.log; fi"), "deny");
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
check("slice: dev-loop live via bash", bash("cd x && bash dev-loop.sh", "wow_slice"), "deny");
check("slice: rg naming dev-loop.sh", bash("rg -n stack dev-loop.sh stack.sh", "wow_slice"), "allow");
check("slice: stack.sh new", bash("./stack.sh new myslice --bots 2", "wow_slice"), "allow");
check("slice: stack.sh template", bash("./stack.sh template", "wow_slice"), "deny");
check("tooling: stack.sh template", bash("./stack.sh template --with-client", "wow_tooling"), "deny");
check("tooling: stack.sh", bash("./stack.sh list", "wow_tooling"), "deny");
check("tooling: bun test", bash("bun run tools/hooks/tests/claude-pretooluse.ts", "wow_tooling"), "allow");
// item 447: command position only - the recorded false refusals stay allowed, the real verbs stay refused
check("tooling: traps show observe-id", bash("tools/traps/traps show observe-console-eof-stops-worldserver", "wow_tooling"), "allow");
check("tooling: grep a word", bash('grep -n "docker\\|stack.sh" tools/traps/registry.jsonl', "wow_tooling"), "allow");
check("tooling: heredoc mentioning docker", bash("cd /x && python3 - <<'EOF'\nimport re\ns = 'docker exec x'\nEOF", "wow_tooling"), "allow");
check("tooling: observe selftest path", bash("bash tools/observe/tests/selftest.sh", "wow_tooling"), "allow");
check("tooling: docker ps", bash("docker ps --format x", "wow_tooling"), "deny");
check("tooling: cd && docker exec", bash("cd /x; docker exec -e A=1 wowmidnight-db mysql", "wow_tooling"), "deny");
check("tooling: observe --help", bash("tools/observe/observe --help", "wow_tooling"), "allow");
check("tooling: observe verb --help", bash("tools/observe/observe live logs --help", "wow_tooling"), "allow");
check("tooling: observe -h", bash("tools/observe/observe slice db -h", "wow_tooling"), "allow");
check("tooling: help then docker", bash("observe --help; docker ps", "wow_tooling"), "deny");
check("slice: live console --help", bash("tools/observe/observe live console --help", "wow_slice"), "allow");
check("tooling: observe live", bash("tools/observe/observe live console x", "wow_tooling"), "deny");
check("tooling: timeout dev-loop", bash("timeout 60 ./dev-loop.sh --stack a", "wow_tooling"), "deny");
check("tooling: piped into docker", bash("echo x | docker exec -i c sh", "wow_tooling"), "deny");
check("tooling: subshell stack.sh", bash("r=$(./stack.sh list)", "wow_tooling"), "deny");
check("tooling: after heredoc", bash("cat > f <<'EOF'\nx\nEOF\ndocker ps", "wow_tooling"), "deny");

// write scope
check("main: edit tools", edit(`${ROOT}/tools/observe/observe`), "allow");
check("slice: edit own tree", edit(`${ROOT}/stacks/active/myslice/tree/src/a.cpp`, "wow_slice"), "allow");
check("slice: edit tools", edit(`${ROOT}/tools/observe/observe`, "wow_slice"), "deny");
check("slice: edit live conf", edit(`${ROOT}/configs/worldserver.conf`, "wow_slice"), "deny");
check("slice: scratch outside repo", edit("/tmp/x/notes.md", "wow_slice"), "allow");
check("slice: edit evidence archive", edit(`${ROOT}/stacks/evidence-archive-20261021/docs/evidence/s/RAW-WINDOWS.md`, "wow_slice"), "allow");
check("slice: edit other stacks dir", edit(`${ROOT}/stacks/db-template/x`, "wow_slice"), "deny");
check("tooling: edit tools", edit(`${ROOT}/tools/observe/observe`, "wow_tooling"), "allow");
check("tooling: edit trinitycore", edit(`${ROOT}/trinitycore/src/a.cpp`, "wow_tooling"), "deny");
// item 721: roadmap/items.sqlite is no longer a live surface (the master left git; the CLI gates worktree writes)
check("tooling: roadmap path is not a live surface", edit(`${ROOT}/roadmap/items.sqlite`, "wow_tooling"), "allow");

// reads
// guidance guard: an edit may not add a date, item/patch/run number or user quote to a guidance file
const gEdit = (file_path: string, old_string: string, new_string: string, agent_type?: string): HookInput =>
  ({ tool_name: "Edit", tool_input: { file_path, old_string, new_string }, agent_type });
check("guidance: rule text", gEdit(`${ROOT}/AGENTS.md`, "a", "Review the run critically."), "allow");
check("guidance: dated quote", gEdit(`${ROOT}/CLAUDE.md`, "a", 'b (user 2026-10-19: "x")'), "deny");
check("guidance: item number in skill", gEdit(`${ROOT}/.claude/skills/wow-roadmap/SKILL.md`, "a", "as item 571 showed"), "deny");
check("guidance: kept marker", gEdit(`${ROOT}/docs/traps.md`, "item 571 x", "item 571 y"), "allow");
check("guidance: worktree copy", gEdit(`${ROOT}/.claude/worktrees/w/AGENTS.md`, "a", "patch 0078", "wow_tooling"), "deny");
check("guidance: non-guidance file", gEdit(`${ROOT}/tools/roadmap/roadmap`, "a", "item 571"), "allow");
check("guidance: tool README is covered", gEdit(`${ROOT}/tools/roadmap/README.md`, "a", "item 571"), "deny");
check("guidance: evidence set exempt", gEdit(`${ROOT}/docs/evidence/x/RAW-WINDOWS.md`, "a", "item 571"), "allow");
check("guidance: write new skill", { tool_name: "Write", tool_input: { file_path: `${ROOT}/.claude/skills/zz-new/SKILL.md`, content: "run 3 failed" } }, "deny");
check("read small file", { tool_name: "Read", tool_input: { file_path: `${ROOT}/check.sh` } }, "allow");
check("read big doc whole", { tool_name: "Read", tool_input: { file_path: `${ROOT}/docs/traps.md` } }, "context");
check("read big doc ranged", { tool_name: "Read", tool_input: { file_path: `${ROOT}/docs/traps.md`, offset: 1, limit: 50 } }, "allow");

// slice guard (item 698; full rule matrix in tests/slice-rules.ts)
const SLICE_DB = 'tools/observe/observe s1 db "INSERT INTO characters.character_spell VALUES (1,204019,1,0)"';
check("slice-guard: wow_slice characters INSERT", bash(SLICE_DB, "wow_slice"), "deny");
check("slice-guard: main session same command", bash(SLICE_DB), "allow");
check("slice-guard: wow_slice sleep 90", bash("sleep 90", "wow_slice"), "deny");
check("slice-guard: wow_slice sleep 30", bash("sleep 30", "wow_slice"), "allow");

// output shape
const out = JSON.parse(render({ deny: "x" }));
if (out.hookSpecificOutput?.permissionDecision !== "deny") {
  failed++;
  console.log("FAIL render shape");
}

console.log(failed ? `claude-pretooluse selftest: ${failed} FAILED` : "claude-pretooluse selftest: ALL OK");
process.exit(failed ? 1 : 0);
