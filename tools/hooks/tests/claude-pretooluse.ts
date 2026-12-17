/**
 * Selftest for the Claude Code PreToolUse adapter. Run from the repository root:
 *
 *     bun run tools/hooks/tests/claude-pretooluse.ts
 *
 * Drives `decide()` directly (no session, no model) over the command shapes each rule exists for.
 */
import { chmodSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { PACE_GUARD_WAIT, agentRunDecision, decide, render, shellQuote, subagentPrompt, type HookInput, type Pace } from "../claude-pretooluse.ts";
import { NUDGE_AFTER, dbCallsIn, runKey } from "../observe-db-nudge.ts";

const ROOT = process.cwd();
// The pace guard runs `usage pace` on a wow_slice Agent call: a missing command fails open (no decision), so the
// cases below that are not about pace see none; the pace cases point WOW_USAGE_CMD at a fake.
process.env.WOW_USAGE_CMD = "/nonexistent/usage";
let failed = 0;

function check(name: string, input: HookInput, want: "allow" | "deny" | "context"): void {
  const d = decide({ cwd: ROOT, ...input }, ROOT);
  const got = d === undefined ? "allow" : "deny" in d ? "deny" : "context";
  const ok = got === want;
  if (!ok) failed++;
  console.log(`${ok ? "ok  " : "FAIL"} ${name} (want ${want}, got ${got})`);
}

// A subagent's calls carry agent_id as well as agent_type; a top-level session never has agent_id.
const who = (agent_type?: string): { agent_type?: string; agent_id?: string } => (agent_type ? { agent_type, agent_id: "t1" } : {});
const bash = (command: string, agent_type?: string): HookInput => ({ tool_name: "Bash", tool_input: { command }, ...who(agent_type) });
const edit = (file_path: string, agent_type?: string): HookInput => ({ tool_name: "Edit", tool_input: { file_path }, ...who(agent_type) });

// worktree guard (roadmap 380): raw removals of isolation worktrees/branches are refused
check("guard: worktree remove .claude", bash("git worktree remove .claude/worktrees/foo"), "deny");
check("guard: worktree remove --force .omp", bash("git worktree remove --force .omp/worktrees/foo"), "deny");
check("guard: worktree remove absolute", bash("git -C /repo worktree remove /repo/.claude/worktrees/foo"), "deny");
check("guard: branch -D tooling", bash("git branch -D tooling/foo"), "deny");
check("guard: branch -D work", bash("git branch -D work/foo"), "deny");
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
check("slice: dispatch run", bash("tools/dispatch/dispatch run --agent wow_slice --model opus --description 'item 1' --prompt-file p.md", "wow_slice"), "deny");
check("tooling: dispatch resume", bash("cd x && ./tools/dispatch/dispatch resume r1 --prompt hi", "wow_tooling"), "deny");
check("slice: dispatch show reads", bash("tools/dispatch/dispatch show r1", "wow_slice"), "allow");
check("slice: grep the dispatcher", bash("grep -n run tools/dispatch/dispatch", "wow_slice"), "allow");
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

// subagent identity: agent_id (or a wow_* type) marks a subagent; a top-level session with an agent definition is not
const top = (command: string, agent_type: string): HookInput => ({ tool_name: "Bash", tool_input: { command }, agent_type });
const topEdit = (file_path: string, agent_type: string): HookInput => ({ tool_name: "Edit", tool_input: { file_path }, agent_type });
check("top-level claude: docker compose ps", top("docker compose ps", "claude"), "allow");
check("top-level claude: live console", top("tools/observe/observe live console x", "claude"), "allow");
check("top-level claude: integrate", top("framework/work.sh integrate", "claude"), "allow");
check("top-level claude: edit local_sql_fixes", topEdit(`${ROOT}/local_sql_fixes/characters/x.sql`, "claude"), "allow");
check("general-purpose subagent: docker compose", bash("docker compose ps", "general-purpose"), "deny");
check("Explore subagent: live console", bash("tools/observe/observe live console x", "Explore"), "deny");
check("general-purpose subagent: edit live conf", edit(`${ROOT}/configs/worldserver.conf`, "general-purpose"), "deny");
check("wow_slice without agent_id: docker compose", top("docker compose ps", "wow_slice"), "deny");
check("wow_tooling without agent_id: live console", top("tools/observe/observe live console x", "wow_tooling"), "deny");
check("wow_tooling without agent_id: edit live sql", topEdit(`${ROOT}/local_sql_fixes/characters/x.sql`, "wow_tooling"), "deny");
check("subagent: quoted mention is not a route", bash('tools/roadmap/roadmap record 1 --what "observe live console and docker compose"', "general-purpose"), "allow");
check("subagent: heredoc mention is not a route", bash("cat > /tmp/x <<'EOF'\ndocker compose up\nEOF", "general-purpose"), "allow");
check("subagent: bash -c docker compose", bash('bash -c "docker compose up"', "general-purpose"), "deny");
check("slice: quoted slice compose file", bash('docker compose -f "stacks/active/slice-x/compose.yml" ps', "wow_slice"), "allow");
check("slice: quoted project name", bash('docker compose -p "wow-slice-x" ps', "wow_slice"), "allow");
check("slice: quoted live project name", bash('docker compose -p "wowmidnight" ps', "wow_slice"), "deny");
check("subagent: quoted live container name", bash('docker stop "wowmidnight-worldserver"', "general-purpose"), "deny");

// write scope
check("main: edit tools", edit(`${ROOT}/tools/observe/observe`), "allow");
check("slice: edit own tree", edit(`${ROOT}/stacks/active/myslice/tree/src/a.cpp`, "wow_slice"), "allow");
check("slice: edit tools", edit(`${ROOT}/tools/observe/observe`, "wow_slice"), "deny");
check("slice: edit live conf", edit(`${ROOT}/configs/worldserver.conf`, "wow_slice"), "deny");
check("slice: scratch outside repo", edit("/tmp/x/notes.md", "wow_slice"), "allow");
check("slice: edit evidence home", edit(`/home/x/wowmidnight-runtime/evidence/s/RAW-WINDOWS.md`, "wow_slice"), "allow");
check("slice: edit old evidence archive path", edit(`${ROOT}/stacks/evidence-archive-20261021/docs/evidence/s/RAW-WINDOWS.md`, "wow_slice"), "deny");
check("slice: edit other stacks dir", edit(`${ROOT}/stacks/db-template/x`, "wow_slice"), "deny");
check("tooling: edit tools", edit(`${ROOT}/tools/observe/observe`, "wow_tooling"), "allow");
check("tooling: edit trinitycore", edit(`${ROOT}/trinitycore/src/a.cpp`, "wow_tooling"), "deny");
// item 721: roadmap/items.sqlite is no longer a live surface (the master left git; the CLI gates worktree writes)
check("tooling: roadmap path is not a live surface", edit(`${ROOT}/roadmap/items.sqlite`, "wow_tooling"), "allow");

// reads
// guidance guard: an edit may not add a date, item/patch/run number or user quote to a guidance file
const gEdit = (file_path: string, old_string: string, new_string: string, agent_type?: string): HookInput =>
  ({ tool_name: "Edit", tool_input: { file_path, old_string, new_string }, ...who(agent_type) });
check("guidance: rule text", gEdit(`${ROOT}/AGENTS.md`, "a", "Review the run critically."), "allow");
check("guidance: dated quote", gEdit(`${ROOT}/CLAUDE.md`, "a", 'b (user 2026-10-19: "x")'), "deny");
check("guidance: item number in skill", gEdit(`${ROOT}/.claude/skills/wow-roadmap/SKILL.md`, "a", "as item 571 showed"), "deny");
check("guidance: kept marker", gEdit(`${ROOT}/docs/traps.md`, "item 571 x", "item 571 y"), "allow");
check("guidance: worktree copy", gEdit(`${ROOT}/.claude/worktrees/w/AGENTS.md`, "a", "patch 0078", "wow_tooling"), "deny");
check("guidance: non-guidance file", gEdit(`${ROOT}/tools/roadmap/roadmap`, "a", "item 571"), "allow");
check("guidance: tool README is covered", gEdit(`${ROOT}/tools/roadmap/README.md`, "a", "item 571"), "deny");
check("guidance: evidence set exempt", gEdit(`${ROOT}/docs/evidence/x/RAW-WINDOWS.md`, "a", "item 571"), "allow");
check("guidance: slice-tree evidence set exempt", gEdit(`${ROOT}/stacks/active/s1/tree/docs/evidence/x/RAW-WINDOWS.md`, "a", "item 571", "wow_slice"), "allow");
check(
  "guidance: slice-tree evidence Write exempt",
  { tool_name: "Write", tool_input: { file_path: `${ROOT}/stacks/active/s1/tree/docs/evidence/x/notes.md`, content: "run 3 on 2026-11-03" }, ...who("wow_slice") },
  "allow",
);
// comment guard: an edit may not add a history marker to a comment in the framework's C++
const TREE = `${ROOT}/stacks/active/s1/tree/src/server/game/Bots/BotAI.cpp`;
check("comment: item number in // comment", gEdit(TREE, "a", "// fixed for item 1143", "wow_slice"), "deny");
check("comment: date in block comment", gEdit(`${ROOT}/trinitycore/src/x.h`, "a", "/* measured 2026-10-13 */"), "deny");
check("comment: reason comment", gEdit(TREE, "a", "// Arcane Missiles (5143) procs; Rank 2 of Frostbolt", "wow_slice"), "allow");
check("comment: string literal on a code line", gEdit(TREE, "a", 'Log("item 1143");', "wow_slice"), "allow");
check("comment: kept marker", gEdit(TREE, "// item 1143 x", "// item 1143 y", "wow_slice"), "allow");
check("comment: slice tree via the runtime path", gEdit("/elsewhere/wowmidnight-runtime/stacks/active/s1/tree/src/x.cpp", "a", "// item 1143", "wow_slice"), "deny");
check("comment: non-C++ file", gEdit(`${ROOT}/tools/roadmap/roadmap`, "a", "// item 1143"), "allow");
check(
  "comment: Write adds a marker",
  { tool_name: "Write", tool_input: { file_path: `${ROOT}/trinitycore/src/new_file.cpp`, content: "int x;\n// run 12 showed\n" }, ...who() },
  "deny",
);
check("guidance: slice-tree markdown outside evidence", gEdit(`${ROOT}/stacks/active/s1/tree/README.md`, "a", "item 571", "wow_slice"), "deny");
check("guidance: write new skill", { tool_name: "Write", tool_input: { file_path: `${ROOT}/.claude/skills/zz-new/SKILL.md`, content: "run 3 failed" } }, "deny");

// slice guard (item 698; full rule matrix in tests/slice-rules.ts)
const SLICE_DB = 'tools/observe/observe s1 db "INSERT INTO characters.character_spell VALUES (1,204019,1,0)"';
check("slice-guard: wow_slice characters INSERT", bash(SLICE_DB, "wow_slice"), "deny");
check("slice-guard: main session same command", bash(SLICE_DB), "allow");
check("slice-guard: wow_slice sleep 90", bash("sleep 90", "wow_slice"), "deny");
check("slice-guard: wow_slice sleep 30", bash("sleep 30", "wow_slice"), "allow");

// observe nudge: a wow_slice run's single `observe <slice> db` calls past NUDGE_AFTER get a warning, never a refusal
{
  const counts = new Map<string, number>();
  const counter = (k: string, n: number) => { counts.set(k, (counts.get(k) ?? 0) + n); return counts.get(k)!; };
  const db = (agent_id: string, command = 'tools/observe/observe s1 db "SELECT 1"', agent_type = "wow_slice"): string => {
    const d = decide({ cwd: ROOT, tool_name: "Bash", tool_input: { command }, agent_type, agent_id }, ROOT, undefined, () => [], counter);
    return d === undefined ? "allow" : "deny" in d ? "deny" : "context";
  };
  const seq = Array.from({ length: NUDGE_AFTER + 6 }, () => db("runA"));
  const want = seq.map((_, i) => (i + 1 === NUDGE_AFTER + 1 || i + 1 === NUDGE_AFTER + 6 ? "context" : "allow"));
  const ok = JSON.stringify(seq) === JSON.stringify(want);
  if (!ok) failed++;
  console.log(`${ok ? "ok  " : "FAIL"} nudge: first on db call ${NUDGE_AFTER + 1}, then every 5th (${seq.join(",")})`);
  const iso = db("runB");
  if (iso !== "allow") failed++;
  console.log(`${iso === "allow" ? "ok  " : "FAIL"} nudge: counted per run (agent_id)`);
  const before = counts.get("runC") ?? 0;
  db("runC", "tools/observe/observe s1 check docs/evidence/x/a.check");
  db("runC", 'tools/observe/observe s1 db "SELECT 1"', "wow_tooling");
  db("runC", 'grep -n "observe s1 db" notes.md');
  const notCounted = (counts.get("runC") ?? 0) === before;
  if (!notCounted) failed++;
  console.log(`${notCounted ? "ok  " : "FAIL"} nudge: check, other agents and quoted text are not counted`);
  const deny = db("runA", SLICE_DB);
  if (deny !== "deny") failed++;
  console.log(`${deny === "deny" ? "ok  " : "FAIL"} nudge: a slice-rule refusal still wins`);
}
for (const [cmd, n] of [
  ['tools/observe/observe s1 db "SELECT 1"', 1],
  ['observe s1 db "a" && tools/observe/observe s1 db world "b"', 2],
  ['for g in 1 2; do tools/observe/observe s1 db "x"; done', 1],
  ["tools/observe/observe s1 logs --grep db", 0],
  ["tools/observe/observe s1 check f.check", 0],
] as [string, number][]) {
  const { executableText } = await import("../claude-pretooluse.ts");
  const got = dbCallsIn(executableText(cmd));
  if (got !== n) failed++;
  console.log(`${got === n ? "ok  " : "FAIL"} nudge: dbCallsIn ${JSON.stringify(cmd)} = ${got} (want ${n})`);
}
if (runKey(undefined, "sess", "wow_slice") !== "sess-wow_slice" || runKey("a/b", "s", "x") !== "a_b") {
  failed++;
  console.log("FAIL nudge: runKey");
}
const ctx = JSON.parse(render({ context: "y" }));
if (ctx.hookSpecificOutput?.additionalContext !== "y" || ctx.hookSpecificOutput?.permissionDecision) {
  failed++;
  console.log("FAIL render context shape");
}

// output shape
const out = JSON.parse(render({ deny: "x" }));
if (out.hookSpecificOutput?.permissionDecision !== "deny") {
  failed++;
  console.log("FAIL render shape");
}

// run guard: a wow_slice run on any model passes; an unattributed one is refused
{
  const ag = (ti: Record<string, unknown>) => decide({ cwd: ROOT, tool_name: "Agent", tool_input: ti }, ROOT);
  const kind = (d: ReturnType<typeof decide>) => (d === undefined ? "none" : "deny" in d ? "deny" : "ask" in d ? "ask" : "context");
  const cases: [string, Record<string, unknown>, string][] = [
    ["opus", { subagent_type: "wow_slice", model: "opus", description: "item 12 run", prompt: "x" }, "none"],
    ["sonnet", { subagent_type: "wow_slice", model: "sonnet", description: "item 12 run", prompt: "x" }, "none"],
    ["absent model", { subagent_type: "wow_slice", description: "item 12 run", prompt: "x" }, "none"],
    ["wow_tooling opus", { subagent_type: "wow_tooling", model: "opus", description: "item 12 run", prompt: "x" }, "none"],
    ["item missing still denies", { subagent_type: "wow_slice", model: "opus", description: "run", prompt: "x" }, "deny"],
  ];
  for (const [n, ti, want] of cases) {
    const got = kind(ag(ti));
    if (got !== want) failed++;
    console.log(`${got === want ? "ok  " : "FAIL"} run-guard: ${n} (want ${want}, got ${got})`);
  }
  const r = JSON.parse(render(ag(cases[cases.length - 1][1])));
  if (r.hookSpecificOutput?.permissionDecision !== "deny" || !String(r.hookSpecificOutput?.permissionDecisionReason).startsWith("run-guard:")) {
    failed++;
    console.log("FAIL render deny shape");
  }
}

// pace guard: a fake `usage` prints the pace document; a wait deny at/over the cap, context under it, fail open otherwise
{
  const dir = mkdtempSync(join(tmpdir(), "pace-guard-"));
  const fake = (name: string, body: string): string => {
    const p = join(dir, name);
    writeFileSync(p, `#!/bin/sh\n${body}\n`);
    chmodSync(p, 0o755);
    return p;
  };
  const doc = (o: Record<string, unknown>) =>
    JSON.stringify({ wk_used: 40, plan_pace: 1.21, plan_unknown: null, api_spent: 12.5, monthly_usd: 200, slice_cap: 2, live_slices: 1, slice_room: 1, ...o });
  const ag = (ti: Record<string, unknown>) => decide({ cwd: ROOT, tool_name: "Agent", tool_input: ti }, ROOT);
  const slice = { subagent_type: "wow_slice", model: "sonnet", description: "item 12 run", prompt: "x" };
  const savedConfigDir = process.env.CLAUDE_CONFIG_DIR;
  process.env.CLAUDE_CONFIG_DIR = "/home/u/.claude-personal";
  const cases: [string, string, Record<string, unknown>, string, string][] = [
    ["under the cap: context", fake("under", `echo '${doc({})}'`), slice, "context",
      "pace: weekly 40% used (1.21 of even), API $12.50 of $200 this cycle; room for 1 more slice runs."],
    ["at the cap: wait deny", fake("at", `echo '${doc({ live_slices: 2, slice_room: 0 })}'`), slice, "deny",
      "pace-wait: 2 wow_slice runs of plan sessions are live and the plan's weekly pace (1.21 of even) allows 2, so this run is not started yet."],
    ["over the cap: wait deny", fake("over", `echo '${doc({ live_slices: 5, slice_room: -3 })}'`), slice, "deny", "pace-wait: 5 wow_slice runs"],
    ["API dispatch runs do not fill the plan cap", fake("mixed", `echo '${doc({ live_slices: 3, live_slices_plan: 1, live_slices_api: 2, slice_room: 1 })}'`),
      slice, "context", "pace: weekly 40% used (1.21 of even), API $12.50 of $200 this cycle; room for 1 more slice runs."],
    ["unknown plan pace: context, no cap", fake("unknown", `echo '${doc({ plan_pace: null, slice_cap: null, slice_room: null, plan_unknown: "the reading is 2h0m old", live_slices: 9 })}'`),
      slice, "context", "pace: the plan's weekly pace is unknown (the reading is 2h0m old), so no slice cap applies; API $12.50 of $200 this cycle."],
    ["usage fails: fail open", fake("fails", "exit 3"), slice, "none", ""],
    ["usage prints junk: fail open", fake("junk", "echo not-json"), slice, "none", ""],
    ["usage hangs: fail open within the timeout", fake("hangs", "sleep 5"), slice, "none", ""],
    ["item deny wins over the cap", fake("at3", `echo '${doc({ live_slices: 2 })}'`), { ...slice, description: "run" }, "deny", "run-guard:"],
    ["wow_tooling is not paced", fake("at4", `echo '${doc({ live_slices: 9 })}'`), { ...slice, subagent_type: "wow_tooling" }, "none", ""],
  ];
  for (const [n, cmd, ti, want, text] of cases) {
    process.env.WOW_USAGE_CMD = cmd;
    const t0 = Date.now();
    const d = ag(ti);
    const ms = Date.now() - t0;
    const got = d === undefined ? "none" : "deny" in d ? "deny" : "ask" in d ? "ask" : "context";
    const msg = d === undefined ? "" : "deny" in d ? d.deny : "ask" in d ? d.ask : d.context;
    const ok = got === want && msg.startsWith(text) && ms < 3_000;
    if (!ok) failed++;
    console.log(`${ok ? "ok  " : "FAIL"} pace-guard: ${n} (want ${want}, got ${got}: ${msg}; ${ms} ms)`);
  }
  // an API-billed session (config dir ~/.claude-api) reads the API cap and the API runs, not the plan's
  process.env.CLAUDE_CONFIG_DIR = "/home/u/.claude-api";
  const apiDoc = (o: Record<string, unknown>) => doc({ api_pace: 0.4, api_slice_cap: 4, live_slices_api: 1, api_slice_room: 3, live_slices: 2, slice_room: 0, ...o });
  const apiCases: [string, string, string, string][] = [
    ["api session under its cap: context", apiDoc({}), "context", "pace: API $12.50 of $200 this cycle (0.40 of even); room for 3 more slice runs."],
    ["api session at its cap: wait deny", apiDoc({ live_slices_api: 4, api_slice_room: 0 }), "deny", "pace-wait: 4 wow_slice runs of API-billed sessions are live and the API credit's pace (0.40 of even) allows 4,"],
    ["api session ignores a full plan cap", apiDoc({ live_slices: 9, slice_cap: 2, slice_room: -7 }), "context", "pace: API"],
  ];
  for (const [n, body, want, text] of apiCases) {
    process.env.WOW_USAGE_CMD = fake("api", `echo '${body}'`);
    const d = ag(slice);
    const got = d === undefined ? "none" : "deny" in d ? "deny" : "ask" in d ? "ask" : "context";
    const msg = d === undefined ? "" : "deny" in d ? d.deny : "ask" in d ? d.ask : d.context;
    const ok = got === want && msg.startsWith(text);
    if (!ok) failed++;
    console.log(`${ok ? "ok  " : "FAIL"} pace-guard: ${n} (want ${want}, got ${got}: ${msg})`);
  }
  process.env.CLAUDE_CONFIG_DIR = "/home/u/.claude-personal";
  if (!PACE_GUARD_WAIT.startsWith("pace-wait:")) {
    failed++;
    console.log("FAIL pace-guard constant");
  }
  process.env.WOW_USAGE_CMD = fake("render", `echo '${doc({ live_slices: 2 })}'`);
  const r = JSON.parse(render(ag(slice)));
  const reason = String(r.hookSpecificOutput?.permissionDecisionReason);
  if (r.hookSpecificOutput?.permissionDecision !== "deny" || !reason.startsWith("pace-wait:") || !/until \[ .*pace --json \| jq -r '\.slice_room \/\/ 0'/.test(reason)) {
    failed++;
    console.log(`FAIL pace-guard render deny shape with the wait command: ${reason}`);
  }
  // the wait command exits once the pace shows room
  const waitRoom = fake("room", `echo '${doc({ live_slices: 1, slice_room: 1 })}'`);
  const waited = spawnSync("bash", ["-c", reason.split("\n").pop()!.replaceAll(/[^\s"(]+\/tools\/usage\/usage/g, waitRoom)], { encoding: "utf8", timeout: 5_000 });
  if (waited.status !== 0) {
    failed++;
    console.log(`FAIL pace-guard wait command with room: status ${waited.status} ${waited.stderr}`);
  } else console.log("ok   pace-guard: the wait command exits once the pace shows room");
  process.env.WOW_USAGE_CMD = "/nonexistent/usage";
  if (savedConfigDir === undefined) delete process.env.CLAUDE_CONFIG_DIR;
  else process.env.CLAUDE_CONFIG_DIR = savedConfigDir;
  rmSync(dir, { recursive: true, force: true });
}

// dispatch redirect: a plan session's wow_slice/wow_tooling Agent call goes to tools/dispatch/dispatch while the
// pace picks the API and the API slice room is above 0; the pace is injected, the prompt file lands in a temp runtime
{
  const dir = mkdtempSync(join(tmpdir(), "dispatch-redirect-"));
  const savedRuntime = process.env.RUNTIME_ROOT;
  process.env.RUNTIME_ROOT = dir;
  const base: Pace = { wk_used: 40, plan_pace: 0.9, plan_unknown: null, api_spent: 10, monthly_usd: 200, slice_cap: 4, live_slices: 1,
    slice_room: 3, api_pace: 0.4, api_slice_cap: 4, live_slices_api: 1, api_slice_room: 3, billing_choice: "api", billing_reason: "api pace 0.40 is behind the plan's 0.90" };
  const slice = { subagent_type: "wow_slice", description: "item 12: fix it's thing", prompt: "Item 12.\n## Staging\n```\n.learn 1\n```\n" };
  const kind = (d: ReturnType<typeof agentRunDecision>) => (d === undefined ? "none" : "deny" in d ? "deny" : "ask" in d ? "ask" : "context");
  const msg = (d: ReturnType<typeof agentRunDecision>) => (d === undefined ? "" : "deny" in d ? d.deny : "ask" in d ? d.ask : d.context);
  const cases: [string, Record<string, unknown>, Pace | undefined, "api" | "plan", string, string][] = [
    ["api choice, room: redirect", slice, base, "plan", "deny", "dispatch-redirect:"],
    ["wow_tooling redirects too", { ...slice, subagent_type: "wow_tooling", model: "opus" }, base, "plan", "deny", "dispatch-redirect:"],
    ["plan choice: the plan's guard", slice, { ...base, billing_choice: "plan" }, "plan", "context", "pace: weekly"],
    ["api room 0: the plan's guard", slice, { ...base, api_slice_room: 0 }, "plan", "context", "pace: weekly"],
    ["api room 0, plan at cap: wait deny", slice, { ...base, api_slice_room: 0, live_slices: 4 }, "plan", "deny", "pace-wait:"],
    ["unreadable pace: no redirect", slice, undefined, "plan", "none", ""],
    ["an API session: no redirect", slice, base, "api", "context", "pace: API"],
    ["a haiku model: no redirect", { ...slice, model: "haiku" }, base, "plan", "context", "pace: weekly"],
    ["general-purpose: never", { subagent_type: "general-purpose", description: "item 12", prompt: "x" }, base, "plan", "none", ""],
    ["item deny wins", { ...slice, description: "run", prompt: "x" }, base, "plan", "deny", "run-guard:"],
  ];
  for (const [n, ti, pace, billing, want, text] of cases) {
    const d = agentRunDecision(ti, () => pace, billing, ROOT);
    const ok = kind(d) === want && msg(d).startsWith(text);
    if (!ok) failed++;
    console.log(`${ok ? "ok  " : "FAIL"} dispatch-redirect: ${n} (want ${want}, got ${kind(d)}: ${msg(d).split("\n")[0]})`);
  }
  // the command: agent, model (default sonnet, the agent files' frontmatter), description, the prompt file
  const d = agentRunDecision(slice, () => base, "plan", ROOT);
  const cmd = msg(d).split("\n").pop()!;
  const files = readdirSync(join(dir, "dispatch", "prompts"));
  const file = join(dir, "dispatch", "prompts", files.find((f) => f.includes("wow_slice-i12"))!);
  const main = ROOT.replace(/\/\.(?:claude|omp)\/worktrees\/[^/]+\/?$/, "");   // the main checkout's dispatcher
  const want = `${main}/tools/dispatch/dispatch run --agent wow_slice --model sonnet --description ${shellQuote(slice.description)} --prompt-file ${file}`;
  const cmdOk = cmd === want && readFileSync(file, "utf8") === slice.prompt && msg(d).includes("run_in_background")
    && shellQuote("it's") === `'it'\\''s'`;
  if (!cmdOk) failed++;
  console.log(`${cmdOk ? "ok  " : "FAIL"} dispatch-redirect: the command names agent, model, description and prompt file (${cmd})`);
  const opus = msg(agentRunDecision({ ...slice, model: "opus" }, () => base, "plan", ROOT));
  const opusOk = opus.includes("--model opus");
  if (!opusOk) failed++;
  console.log(`${opusOk ? "ok  " : "FAIL"} dispatch-redirect: the Agent call's model is kept`);
  // a dispatched run is a top-level session started with --agent: its own transcript's first prompt is the task
  const tr = join(dir, "top.jsonl");
  writeFileSync(tr, [JSON.stringify({ type: "user", isMeta: true, message: { content: "hook context" } }),
    JSON.stringify({ type: "user", message: { content: slice.prompt } })].join("\n") + "\n");
  const topOk = subagentPrompt({ agent_type: "wow_slice", transcript_path: tr }) === slice.prompt
    && subagentPrompt({ transcript_path: tr }) === undefined;
  if (!topOk) failed++;
  console.log(`${topOk ? "ok  " : "FAIL"} dispatch-redirect: a top-level wow_slice session reads its task from its own transcript`);
  if (savedRuntime === undefined) delete process.env.RUNTIME_ROOT;
  else process.env.RUNTIME_ROOT = savedRuntime;
  rmSync(dir, { recursive: true, force: true });
}

console.log(failed ? `claude-pretooluse selftest: ${failed} FAILED` : "claude-pretooluse selftest: ALL OK");
process.exit(failed ? 1 : 0);
