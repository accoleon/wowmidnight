// Offline test for guards.mjs cherryRows/patchIdsFor (item 536 F1): same verdicts as `git cherry`,
// a big-deletion commit is not content-hashed, the persistent cache is written and reused.
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { cherryRows, BIG_COMMIT_FILES } from "../lib/guards.mjs";
const [, , repo, tmp] = process.argv;
void repo;
const tree = `${tmp}/trinitycore`;
mkdirSync(tree, { recursive: true });
const git = (...a) => { const r = spawnSync("git", ["-C", tree, ...a], { encoding: "utf8" }); if (r.status !== 0) throw new Error(a.join(" ") + r.stderr); return r.stdout.trim(); };
const commit = (msg) => { git("add", "-A"); git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", msg); };
git("init", "-q", "-b", "bots");
mkdirSync(`${tree}/old`);
for (let i = 0; i < BIG_COMMIT_FILES + 10; i++) writeFileSync(`${tree}/old/f${i}`, `${i}\n`);
writeFileSync(`${tree}/a.txt`, "a\n");
commit("base");
git("branch", "slice/x");
git("rm", "-rq", "old"); commit("Delete old");           // big deletion, bots only
writeFileSync(`${tree}/b.txt`, "b\n"); commit("add b");
git("checkout", "-q", "slice/x");
writeFileSync(`${tree}/b.txt`, "b\n"); commit("add b (copy)");   // same patch as bots' "add b"
writeFileSync(`${tree}/c.txt`, "c\n"); commit("own work");
git("checkout", "-q", "bots");
const rr = (file, args, o = {}) => { const r = spawnSync(file, args, { encoding: "utf8", input: o.input }); return { code: r.status ?? 127, out: (r.stdout ?? "").replace(/\n+$/, ""), err: r.stderr ?? "" }; };
const runner = { root: tmp, cfg: { tree: "trinitycore" }, gitc: (a, o) => rr("git", ["-C", tree, ...a], o), run: (f, a, o) => rr(f, a, o) };
let fail = 0;
const check = (name, got, want) => { if (got === want) console.log("ok   " + name); else { fail++; console.log(`FAIL ${name}: got ${JSON.stringify(got)} want ${JSON.stringify(want)}`); } };
const cherry = git("cherry", "-v", "bots", "slice/x").split("\n").map((l) => l.slice(0, 1) + l.slice(42));
const ours = () => cherryRows(runner, "bots", ["slice/x"])[0].split("\n").map((l) => l.slice(0, 1) + l.slice(42));
check("verdicts equal git cherry", JSON.stringify(ours()), JSON.stringify(cherry));
check("one + and one -", cherry.join("|"), "- add b (copy)|+ own work");
const cache = `${tree}/.git/wow-patch-id-cache`;
check("cache written", existsSync(cache), true);
const body = readFileSync(cache, "utf8");
check("big commit hashed by raw diff", /\traw:[0-9a-f]{40}/.test(body), true);
check("warm run equal and cache not grown", JSON.stringify(ours()) === JSON.stringify(cherry) && readFileSync(cache, "utf8") === body, true);
process.exit(fail ? 1 : 0);
