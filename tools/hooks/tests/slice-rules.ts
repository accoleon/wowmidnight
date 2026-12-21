/**
 * Selftest for the slice-guard rules (item 698). From the repository root:
 *
 *     bun run tools/hooks/tests/slice-rules.ts
 *
 * Offline: the task and the client state are injected; no docker, no roadmap, no model.
 */
import { decide, subagentPrompt } from "../claude-pretooluse.ts";
import { refusalText, sliceRule, stagingLines, type SliceCtx } from "../slice-rules.ts";

let failed = 0;
const TASK = "# Item 1\n## Goal\nx\n## Staging\n```\nobserve s1 console \".aura 12345\"\n.modify power rage 500\n```\n## Acceptance\n```\n.learn 9\n```\n";
const ctx: SliceCtx = {
  task: () => TASK,
  client: (s) => (s === "up" ? { running: true, names: ["Dkbot", "Pally"] } : s === "broken" ? { running: true, error: "no docker" } : { running: false }),
};

function check(name: string, cmd: string, want: "allow" | "deny", c: SliceCtx = ctx, contains?: string): void {
  const r = sliceRule(cmd, c);
  const got = r ? "deny" : "allow";
  let ok = got === want;
  if (ok && r && contains && !refusalText(r).includes(contains)) ok = false;
  if (!ok) failed++;
  console.log(`${ok ? "ok  " : "FAIL"} ${name} (want ${want}, got ${got}${r ? `: ${refusalText(r)}` : ""})`);
}

// 1 characters-DB write
check("db: characters INSERT refused", 'tools/observe/observe s1 db "INSERT INTO characters.character_spell VALUES (1,204019,1,0)"', "deny", ctx, "client");
check("db: default-db character_aura UPDATE refused", 'tools/observe/observe s1 db "UPDATE character_aura SET duration=1"', "deny");
check("db: --database characters refused", 'tools/observe/observe s1 db --database characters "DELETE FROM item_instance"', "deny");
check("db: stack.sh db refused", './stack.sh db s1 "REPLACE INTO characters.characters (guid) VALUES (1)"', "deny");
check("db: world UPDATE allowed", 'tools/observe/observe s1 db --database world "UPDATE creature_template SET minlevel=1"', "allow");
check("db: world-prefixed UPDATE allowed", 'tools/observe/observe s1 db "UPDATE world.spell_proc SET Cooldown=1"', "allow");
check("db: characters SELECT allowed", 'tools/observe/observe s1 db "SELECT * FROM characters.character_spell"', "allow");
check("db: heredoc body ignored", "cat <<EOF\nobserve s1 db \"UPDATE characters.x SET a=1\"\nEOF", "allow");

// 2 GM staging
check("gm: .learn refused", 'tools/observe/observe s1 console ".learn 204019"', "deny", ctx, "client-actions");
check("gm: stack.sh .unaura refused", "./stack.sh console s1 '.unaura 1'", "deny");
check("gm: client type .cast refused", "./client.sh s1 type '.cast 5'", "deny");
check("gm: .modify power refused", 'observe s1 console ".modify power rage 9"', "deny");
check("gm: .revive allowed", 'tools/observe/observe s1 console ".revive"', "allow");
check("gm: Staging-listed .aura allowed", 'tools/observe/observe s1 console ".aura 12345"', "allow");
check("gm: Staging-listed .modify power allowed", 'tools/observe/observe s1 console ".modify power rage 500"', "allow");
check("gm: .learn only in Acceptance refused", 'tools/observe/observe s1 console ".learn 9"', "deny");
check("gm: other .aura id refused", 'tools/observe/observe s1 console ".aura 999"', "deny");
check("gm: unreadable task refused", 'observe s1 console ".aura 12345"', "deny", { ...ctx, task: () => undefined }, "could not be read");
check("gm: no task reader refused", 'observe s1 console ".aura 12345"', "deny", { ...ctx, task: undefined }, "could not be read");

// 3 bot control of the client character
check("bots: login of client character refused", 'observe up console ".bots login Dkbot"', "deny", ctx, "./client.sh");
check("bots: strategy of client character refused", './stack.sh console up ".bots strategy Pally +x"', "deny");
check("bots: other character allowed", 'observe up console ".bots login Other"', "allow");
check("bots: client not running allowed", 'observe s1 console ".bots login Dkbot"', "allow");
check("bots: unreadable client state refused", 'observe broken console ".bots login Dkbot"', "deny", ctx, "could not be read");

// 4 sleep
check("sleep: 90 refused", "sleep 90", "deny", ctx, "observe <slice> wait");
check("sleep: in loop refused", "for i in 1 2; do ./client.sh s1 shot; sleep 120; done", "deny");
check("sleep: 2m refused", "sleep 2m", "deny");
check("sleep: 30 allowed", "sleep 30", "allow");
check("sleep: 60 allowed", "until x; do sleep 60; done", "allow");

// 5 client output to /dev/null in a loop
check("null: loop >/dev/null refused", "for i in $(seq 80); do ./client.sh s1 cast >/dev/null; done", "deny", ctx, "cast-sampler");
check("null: &>/dev/null refused", "while true; do ./client.sh s1 cast &>/dev/null; done", "deny");
check("null: 2>&1 >/dev/null refused", "for i in 1 2; do ./client.sh s1 cast 2>&1 >/dev/null; done", "deny");
check("null: kept output allowed", "for i in 1 2 3; do ./client.sh s1 cast | tail -1; done", "allow");
check("null: outside a loop allowed", "./client.sh s1 cast >/dev/null", "allow");
check("null: stderr-only allowed", "for i in 1 2; do ./client.sh s1 cast 2>/dev/null; done", "allow");
// 6 stack.sh template stops the live worldserver: main session only
check("template: refused", "./stack.sh template", "deny");
check("template: refused after cd", "cd /x && /home/u/wowmidnight/stack.sh template --force", "deny");
check("template: list allowed", "./stack.sh list", "allow");

// 7 stage files: only `.bots` lines; `.bots aura` / `.bots set ... unaura` only when the Staging block lists the line
const FILES: Record<string, string> = {
  "/w/good.stage": "# a comment\n\n.bots login Alpha\n.bots set Alpha strategy +x\n",
  "/w/raw.stage": ".bots login Alpha\n.learn 204019\n",
  "/w/struct.stage": "defaults\n  level 90\ntemplate Healer\n  spec Holy\nbot Aria,Bren Human Female Paladin 80 from Healer\n  talents CYEAAAAA\n  gear\n    head=,id=1,bonus_id=2/3\n  simc\n    # bag item\n    trinket1=,id=5\n  at quest 123\n  quest 5 held 1/3\n  .bots goal x\nbots 3 DeathKnight Blood\nparty Aria,Bren\n",
  "/w/escaura.stage": "bot A\n  level 5\n  .aura 777\n",
  "/w/escbots.stage": "bot A\n    .bots aura A 9\n",
  "/w/aura.stage": ".bots aura Alpha 12345\n",
  "/w/unaura.stage": ".bots set Alpha unaura 5\n",
  "/w/listed.stage": ".modify power rage 500\n",
};
Object.assign(FILES, {
  "/r/stage-library/z/h/dk-blood.t1.stage": "bot X\n  level 80\n",
  "/r/stage-library/z/h/bad.stage": "bot X\n  .aura 555\n",
  "/r/stage-library/z/h/nest.stage": "include library/z/h/bad.stage\n",
  "/w/inc-ok.stage": "include library/z/h/dk-blood.t1.stage\ninclude sub/local.stage\nbot Y\n",
  "/w/sub/local.stage": "bot L\n  level 5\n",
  "/w/inc-bad.stage": "include library/z/h/nest.stage\n",
  "/w/inc-miss.stage": "include library/z/h/none.stage\n",
  "/w/inc-localbad.stage": "include sub/bad.stage\n",
  "/w/sub/bad.stage": "  .learn 1\n",
  "/w/cyc-a.stage": "include cyc-b.stage\nbot A\n",
  "/w/cyc-b.stage": "include cyc-a.stage\n",
  "/w/indented-inc.stage": "bot A\n  include library/z/h/bad.stage\n",
});
const sctx: SliceCtx = { ...ctx, cwd: "/w", root: "/r", file: (p) => FILES[p] };
check("stage: includes (library + local) pass", "./stack.sh stage s1 inc-ok.stage", "allow", sctx);
check("stage: escape in a nested library include refused", "./stack.sh stage s1 inc-bad.stage", "deny", sctx, "bad.stage");
check("stage: escape in a local include refused", "./stack.sh stage s1 inc-localbad.stage", "deny", sctx);
check("stage: unreadable include refused", "./stack.sh stage s1 inc-miss.stage", "deny", sctx, "could not be read");
check("stage: include cycle terminates and passes", "./stack.sh stage s1 cyc-a.stage", "allow", sctx);
check("stage: indented include is not followed", "./stack.sh stage s1 indented-inc.stage", "allow", sctx);
check("stage: structured file passes", "./stack.sh stage s1 struct.stage", "allow", sctx);
check("stage: indented escape .aura refused", "./stack.sh stage s1 escaura.stage", "deny", sctx, "escape line");
check("stage: indented escape .bots aura refused", "./stack.sh stage s1 escbots.stage", "deny", sctx);
check("stage: escape .aura listed in Staging allowed", "./stack.sh stage s1 escaura.stage", "allow", { ...sctx, task: () => "## Staging\n```\n.aura 777\n```\n" });
check("stage: clean file via stack.sh stage allowed", "./stack.sh stage s1 good.stage", "allow", sctx);
check("stage: non-.bots line refused", "./stack.sh stage s1 raw.stage", "deny", sctx, "not a `.bots` line");
check("stage: .bots aura refused", "./stack.sh stage s1 /w/aura.stage --timeout 60", "deny", sctx, "aura");
check("stage: .bots set unaura refused", "./stack.sh stage s1 unaura.stage", "deny", sctx);
check("stage: new --stage refused", "./stack.sh new s1 --bots 2 --stage raw.stage", "deny", sctx);
check("stage: new --stage clean allowed", "./stack.sh new s1 --bots 2 --stage good.stage", "allow", sctx);
check("stage: copy into the stage dir refused", "cp raw.stage stacks/active/s1/stage/", "deny", sctx);
check("stage: copy of a clean file allowed", "cp good.stage stacks/active/s1/stage/x.stage", "allow", sctx);
check("stage: copy elsewhere not checked", "cp raw.stage /tmp/x.stage", "allow", sctx);
check("stage: heredoc write into the stage dir refused", "cat > stacks/active/s1/stage/x <<EOF\n.learn 1\nEOF", "deny", sctx, "cannot be checked");
check("stage: unreadable file refused", "./stack.sh stage s1 missing.stage", "deny", sctx, "could not be read");
check("stage: Staging-listed line allowed", "./stack.sh stage s1 listed.stage", "allow", sctx);
check("stage: aura listed in Staging allowed", "./stack.sh stage s1 aura.stage", "allow", { ...sctx, task: () => "## Staging\n```\n.bots aura Alpha 12345\n```\n" });
check("stage: unreadable task refused for a bad line", "./stack.sh stage s1 raw.stage", "deny", { ...sctx, task: undefined }, "could not be read");

const tc = (name: string, got: string, want: string) => {
  if (got !== want) failed++;
  console.log(`${got === want ? "ok  " : "FAIL"} ${name} (want ${want}, got ${got})`);
};

// the subagent's task from its transcript
{
  const { mkdtempSync, mkdirSync, rmSync, writeFileSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const dir = mkdtempSync(join(tmpdir(), "subprompt-"));
  mkdirSync(join(dir, "sess", "subagents"), { recursive: true });
  writeFileSync(join(dir, "sess", "subagents", "agent-abc.jsonl"),
    JSON.stringify({ type: "user", message: { content: TASK } }) + "\n" + JSON.stringify({ type: "assistant", message: { content: [] } }) + "\n");
  const inp = { transcript_path: join(dir, "sess.jsonl"), agent_id: "abc" };
  tc("task: first user message", subagentPrompt(inp) === TASK ? "yes" : "no", "yes");
  tc("task: own transcript path", subagentPrompt({ transcript_path: join(dir, "sess", "subagents", "agent-abc.jsonl"), agent_id: "abc" }) === TASK ? "yes" : "no", "yes");
  tc("task: missing file", subagentPrompt({ ...inp, agent_id: "zzz" }) === undefined ? "undef" : "x", "undef");
  tc("task: bad agent id", subagentPrompt({ ...inp, agent_id: "../x" }) === undefined ? "undef" : "x", "undef");
  rmSync(dir, { recursive: true, force: true });
}

// staging parser
tc("staging lines", JSON.stringify(stagingLines(TASK)), JSON.stringify(['observe s1 console ".aura 12345"', ".modify power rage 500"]));

// adapter: wow_slice only; the main session and other agents are never refused
const probe = 'tools/observe/observe s1 db "INSERT INTO characters.character_spell VALUES (1,204019,1,0)"';
const bashIn = (agent_type?: string) => ({ tool_name: "Bash", tool_input: { command: probe }, agent_type });
const d1 = decide(bashIn("wow_slice"), process.cwd());
tc("adapter: wow_slice denied with slice-guard text", d1 && "deny" in d1 && d1.deny.startsWith("slice-guard (wow_slice):") ? "deny" : "allow", "deny");
tc("adapter: main session never refused", decide(bashIn(undefined), process.cwd()) === undefined ? "allow" : "deny", "allow");
tc("adapter: other subagent not slice-guarded", decide(bashIn("other"), process.cwd()) === undefined ? "allow" : "deny", "allow");

console.log(failed ? `slice-rules selftest: ${failed} FAILED` : "slice-rules selftest: ALL OK");
process.exit(failed ? 1 : 0);
