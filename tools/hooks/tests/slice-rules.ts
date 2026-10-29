/**
 * Selftest for the slice-guard rules (item 698). From the repository root:
 *
 *     bun run tools/hooks/tests/slice-rules.ts
 *
 * Offline: the brief and the client state are injected; no docker, no roadmap, no model.
 */
import { decide } from "../claude-pretooluse.ts";
import { refusalText, sliceRule, sliceToolRule, stagingLines, type SliceCtx } from "../slice-rules.ts";

let failed = 0;
const BRIEF = "# Item 1\n## Goal\nx\n## Staging\n```\nobserve s1 console \".aura 12345\"\n.modify power rage 500\n```\n## Acceptance\n```\n.learn 9\n```\n";
const ctx: SliceCtx = {
  item: "1",
  brief: (i) => (i === "1" ? BRIEF : undefined),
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
check("gm: no item refused", 'observe s1 console ".aura 12345"', "deny", { ...ctx, item: undefined }, "no brief");
check("gm: no brief refused", 'observe s1 console ".aura 12345"', "deny", { ...ctx, item: "2" }, "could not be read");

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

// pi tool shapes
const t = (tool: string, p: Record<string, unknown>) => (sliceToolRule(tool, p, ctx) ? "deny" : "allow");
const tc = (name: string, got: string, want: string) => {
  if (got !== want) failed++;
  console.log(`${got === want ? "ok  " : "FAIL"} ${name} (want ${want}, got ${got})`);
};
tc("pi: wow_stack db characters write", t("wow_stack", { args: ["db", "s1", "UPDATE characters.characters SET level=80"] }), "deny");
tc("pi: wow_stack template", t("wow_stack", { args: ["template"] }), "deny");
tc("pi: wow_stack db read", t("wow_stack", { args: ["db", "s1", "SELECT 1"] }), "allow");
tc("pi: wow_stack console .aura", t("wow_stack", { args: ["console", "s1", ".aura 7"] }), "deny");
tc("pi: wow_stack console staged", t("wow_stack", { args: ["console", "s1", ".aura 12345"] }), "allow");
tc("pi: wow_client type .learn", t("wow_client", { slice: "s1", op: "type", args: [".learn 1"] }), "deny");
tc("pi: wow_client shot", t("wow_client", { slice: "s1", op: "shot" }), "allow");
tc("pi: other tool", t("wow_traps", { args: ["list"] }), "allow");

// staging parser
tc("staging lines", JSON.stringify(stagingLines(BRIEF)), JSON.stringify(['observe s1 console ".aura 12345"', ".modify power rage 500"]));

// adapter: wow_slice only; the main session and other agents are never refused
const probe = 'tools/observe/observe s1 db "INSERT INTO characters.character_spell VALUES (1,204019,1,0)"';
const bashIn = (agent_type?: string) => ({ tool_name: "Bash", tool_input: { command: probe }, agent_type });
const d1 = decide(bashIn("wow_slice"), process.cwd());
tc("adapter: wow_slice denied with slice-guard text", d1 && "deny" in d1 && d1.deny.startsWith("slice-guard (wow_slice):") ? "deny" : "allow", "deny");
tc("adapter: main session never refused", decide(bashIn(undefined), process.cwd()) === undefined ? "allow" : "deny", "allow");
tc("adapter: other subagent not slice-guarded", decide(bashIn("other"), process.cwd()) === undefined ? "allow" : "deny", "allow");

console.log(failed ? `slice-rules selftest: ${failed} FAILED` : "slice-rules selftest: ALL OK");
process.exit(failed ? 1 : 0);
