// Offline test for guards.mjs `memoized`, `confKeys` and `bossEventDriftCheck`: a passed check runs once per content, a
// changed input or a refusal runs it again.
import { spawnSync } from "node:child_process";
import { chmodSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { bossEventDriftCheck, confKeys, makeRunner, memoized } from "../lib/guards.mjs";
const [, , , tmp] = process.argv;
const tree = `${tmp}/trinitycore`;
const put = (path, text) => { mkdirSync(path.slice(0, path.lastIndexOf("/")), { recursive: true }); writeFileSync(path, text); };
const git = (...a) => { const r = spawnSync("git", ["-C", tree, ...a], { encoding: "utf8" }); if (r.status !== 0) throw new Error(a.join(" ") + r.stderr); return r.stdout.trim(); };
const commit = (msg) => { git("add", "-A"); git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", msg); };
let fail = 0;
const check = (name, got, want) => { if (JSON.stringify(got) === JSON.stringify(want)) console.log("ok   " + name); else { fail++; console.log(`FAIL ${name}: got ${JSON.stringify(got)} want ${JSON.stringify(want)}`); } };

mkdirSync(tree, { recursive: true });
git("init", "-q", "-b", "bots");
put(`${tree}/src/server/worldserver/worldserver.conf.dist`, "Bot.A = 1\n");
put(`${tree}/src/server/scripts/boss.cpp`, "// boss\n");
put(`${tree}/src/server/game/x.cpp`, 'int a = GetInt("Bot.A", 1);\n');
put(`${tree}/sql/updates/characters/a.sql`, "-- a\n");
commit("base");
git("update-ref", "refs/remotes/origin/master", "HEAD");
put(`${tmp}/configs/bots.d/bots.conf`, "Bot.A = 1\n");

const runner = makeRunner(tmp);
let runs = 0;
const once = (key, value) => memoized(runner, "t", key, (v) => v.ok, () => { runs++; return value; });
once(["k"], { ok: true }); once(["k"], { ok: true });
check("a pass is computed once", runs, 1);
once(["k2"], { ok: true });
check("another key computes", runs, 2);
once(["bad"], { ok: false }); once(["bad"], { ok: false });
check("a refusal is computed each time", runs, 4);
once(["k", ""], { ok: true }); once(["k", ""], { ok: true });
check("an unreadable input is never remembered", runs, 6);
writeFileSync(`${tree}/.git/wow-guard-memo/t.json`, "{broken");
check("a broken memo file is computed again", once(["k"], { ok: true }), { ok: true });

const keys = () => [...confKeys(runner).read.keys()].sort();
const cold = confKeys(runner);
const warm = confKeys(runner);
check("conf scan: warm equals cold", [[...warm.read], warm.series, warm.undocumented, warm.error], [[...cold.read], cold.series, cold.undocumented, cold.error]);
check("conf scan: reads the key", keys(), ["Bot.A"]);
writeFileSync(`${tree}/src/server/game/x.cpp`, 'int a = GetInt("Bot.A", 1) + GetInt("Bot.B", 2);\n');
check("conf scan: an uncommitted edit is read", keys(), ["Bot.A", "Bot.B"]);
commit("Bot.B");
check("conf scan: the commit is read", keys(), ["Bot.A", "Bot.B"]);
put(`${tree}/src/server/game/y.cpp`, 'int c = GetInt("Bot.C", 3);\n');
check("conf scan: an untracked file is read", keys(), ["Bot.A", "Bot.B", "Bot.C"]);

if (spawnSync("uv", ["--version"]).status === 0) {
  const dir = `${tmp}/tools/boss-event-compiler`;
  put(`${dir}/compile_boss_events.py`, "1\n");
  put(`${dir}/check_ref.py`, `#!/bin/bash\necho run >> "${tmp}/calls"\n[ -e "${tmp}/stale" ] && { echo "x is stale" >&2; exit 1; }\necho current\n`);
  chmodSync(`${dir}/check_ref.py`, 0o755);
  const calls = () => readFileSync(`${tmp}/calls`, "utf8").split("\n").length - 1;
  bossEventDriftCheck(runner); bossEventDriftCheck(runner);
  check("boss events: checked once", calls(), 1);
  writeFileSync(`${dir}/compile_boss_events.py`, "2\n");
  bossEventDriftCheck(runner);
  check("boss events: a changed compiler checks again", calls(), 2);
  put(`${tree}/src/server/scripts/boss.cpp`, "// boss 2\n");
  commit("boss 2");
  writeFileSync(`${tmp}/stale`, "");
  check("boss events: changed scripts are checked", [bossEventDriftCheck(runner).status, bossEventDriftCheck(runner).status, calls()], ["drift", "drift", 4]);
}
process.exit(fail ? 1 : 0);
