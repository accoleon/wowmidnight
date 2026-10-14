import { mkdirSync, writeFileSync } from "node:fs";
import * as H from "../lib/live-health.mjs";

const [repo, tmp] = process.argv.slice(2);
let pass = 0, fail = 0;
const check = (name, got, want) => {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  ok ? pass++ : fail++;
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${ok ? "" : ` (want ${JSON.stringify(want)}, got ${JSON.stringify(got)})`}`);
};

// restart detection
check("fresh: no restart", H.restartedSinceCreate("0", "2026-10-13T21:23:57.0Z", "2026-10-13T21:23:59.3Z"), false);
check("RestartCount>0 restarts", H.restartedSinceCreate("2", "2026-10-13T21:23:57Z", "2026-10-13T21:23:59Z"), true);
check("StartedAt > Created+60s restarts", H.restartedSinceCreate("0", "2026-10-13T21:23:57Z", "2026-10-13T21:30:00Z"), true);
check("a 6.2 s compose create->start gap is the promote, not a restart (item 491)", H.restartedSinceCreate("0", "2026-10-14T07:02:14.196Z", "2026-10-14T07:02:20.412Z"), false);
check("bad timestamps are not a restart", H.restartedSinceCreate("0", "", "x"), false);
const ins = H.parseInspect("/wowmidnight-worldserver|0|2026-10-13T21:23:57Z|2026-10-13T22:00:00Z\n");
check("parseInspect", [ins[0].name, ins[0].restartedSinceCreate], ["wowmidnight-worldserver", true]);

// level prefix (Appender.cpp: level name padded to 5 columns)
check("WARN pad", H.splitLevel("WARN  Could not load MMAP"), { level: "WARN", text: "Could not load MMAP" });
check("ERROR pad", H.splitLevel("ERROR boom").level, "ERROR");
check("INFO pad", H.splitLevel("INFO  hi").level, "INFO");
check("no prefix", H.splitLevel("Bot a: step").level, "");
check("a word starting like a level is not one", H.splitLevel("WARNING x").level, "");

// the committed allowlist
const allow = H.loadAllowlist(`${repo}/framework/promote-log-allowlist.txt`);
check("allowlist parses", allow.length > 0, true);
const log = [
  "INFO  Server up",
  "ERROR AreaTrigger (AreaTriggerCreatePropertiesId: (Id: 33436, IsCustom: 0)) not created. Invalid areatrigger create properties id",
  "WARN  Could not load MMAP name:Dreadscar Rift, id:1107, x:31, y:27 (mmap rep.: x:31, y:27) result: 2",
  "ERROR Something new broke",
  "WARN  another new one",
  "DEBUG ERROR in a debug line is ignored",
  "Bot a: ERROR unprefixed lines are ignored",
].join("\n");
const r = H.scanLog(log, allow);
check("scan counts", [r.scanned, r.levelled, r.allowed], [7, 6, 2]);
check("scan offenders", r.offenders, ["ERROR Something new broke", "WARN  another new one"]);
check("no prefix => nothing levelled", H.scanLog("Could not load MMAP x\nBot a", allow).levelled, 0);
check("comments/blank ignored", H.parseAllowlist("# c\n\n  \nfoo\n").length, 1);
let threw = false; try { H.parseAllowlist("(\n"); } catch { threw = true; }
check("bad regex is an error", threw, true);

// boot scoping
check("sinceLastBoot", H.sinceLastBoot("old\n<Ctrl-C> to stop.\nnew1\nnew2"), "new1\nnew2");
check("linesBeforeLastBoot", H.linesBeforeLastBoot("a\nb\nc\n<Ctrl-C> to stop.\nz", 2), ["b", "c"]);
check("no earlier boot", H.linesBeforeLastBoot("<Ctrl-C> to stop.\nz"), null);
// the boot starts at its banner, not at the marker: a fresh Server.log holds no previous run (live 2026-10-13)
check("fresh log is not a previous run", H.linesBeforeLastBoot("INFO  TrinityCore rev. abc (bots branch)\nINFO  <Ctrl-C> to stop.\nz"), null);
check("previous run ends before the banner", H.linesBeforeLastBoot("x\nlast words\nTrinityCore rev. abc\nbanner art\n<Ctrl-C> to stop.\nz", 2), ["x", "last words"]);
check("previous run read until StartedAt", (({ lines, source }) => [lines, source.includes("until StartedAt")])(H.preBootTail((cmd, args) => ({ code: args.includes("--until") ? 0 : 1, out: "a\nlast words\n", err: "" }), { logFile: "", container: "w", n: 1, startedAt: "2026-10-13T21:46:47.1Z" })), [["last words"], true]);
check("fallback reaches the container log", H.preBootTail((cmd) => ({ code: 0, out: "old\nTrinityCore rev. a\n<Ctrl-C> to stop.\ncrash here\nTrinityCore rev. a\n<Ctrl-C> to stop.\nnow", err: "" }), { logFile: "", container: "w", n: 1 }).lines, ["crash here"]);

// segfault probe, with and without journal access
const jr = { code: 0, out: "Oct 13 kernel: worldserver[1]: segfault at 0 ip x\nOct 13 kernel: other\nOct 13 kernel: worldserver[2]: segfault at 1", err: "" };
check("segfault count+last", (({ count, last }) => [count, last.endsWith("segfault at 1")])(H.kernelSegfaults(() => jr, "2026-10-13T21:23:57Z")), [2, true]);
check("no journal access tolerated", H.kernelSegfaults(() => ({ code: 1, out: "", err: "not permitted" }), "2026-10-13T21:23:57Z").error.includes("unavailable"), true);

// the pre-promote block
const w = { name: "wowmidnight-worldserver", count: "1", created: "C", startedAt: "S", restartedSinceCreate: true };
const block = H.renderRestartBlock(w, { segfaults: { count: 1, last: "segfault at 0", error: "" }, tail: { source: "Server.log", lines: ["l1", "l2"], note: "" } }).join("\n");
check("restart block shows cause", [/WARNING/.test(block), /Created C/.test(block), /1 kernel segfault/.test(block), /l2/.test(block)], [true, true, true, true]);
check("clean block", /none/.test(H.renderRestartBlock({ ...w, count: "0", restartedSinceCreate: false }, null)[0]), true);

// the watch, on a fake clock and fake docker
mkdirSync(`${tmp}/logs`, { recursive: true });
const write = (srv, bots) => { writeFileSync(`${tmp}/logs/Server.log`, srv); writeFileSync(`${tmp}/logs/Bots.log`, bots); };
const mkRun = (states, seg = "") => {
  let i = 0;
  return (file) => file === "docker"
    ? { code: 0, out: states[Math.min(i++, states.length - 1)], err: "" }
    : { code: 0, out: seg, err: "" };
};
const S = (count, started) => `/wowmidnight-worldserver|${count}|2026-10-13T21:23:57Z|${started}`;
const base = { container: "wowmidnight-worldserver", logsDir: `${tmp}/logs`, allowlistFile: `${repo}/framework/promote-log-allowlist.txt`, watchSec: 0.02, pollSec: 0.01, readyTimeoutSec: 2, wait: () => new Promise((r) => setTimeout(r, 10)) };
write("old boot\n<Ctrl-C> to stop.\nINFO  fine\nWARN  Could not load MMAP name:x", "INFO  bots\n");
let res = await H.watchLive({ ...base, run: mkRun([S(0, "A")]), readiness: () => true });
check("watch ok", [res.ok, H.renderWatch(res)[0]], [true, "watch: ok"]);
write("<Ctrl-C> to stop.\nERROR new failure\n", "WARN  bot problem\n");
res = await H.watchLive({ ...base, run: mkRun([S(0, "A")]), readiness: () => true });
check("watch fails on offenders", [res.ok, res.offenders.length], [false, 2]);
check("verdict text", H.renderWatch(res)[0].startsWith("watch: FAILED - 2 ERROR/WARN"), true);
write("<Ctrl-C> to stop.\n", "");
res = await H.watchLive({ ...base, run: mkRun([S(0, "A"), S(0, "A"), S(0, "B")]), readiness: () => true });
check("restart during watch", [res.ok, /restarted during/.test(res.reasons.join())], [false, true]);
res = await H.watchLive({ ...base, run: mkRun([S(0, "A"), S(1, "A")]), readiness: () => false });
check("restart before readiness", [res.ok, /restarted before readiness/.test(res.reasons.join())], [false, true]);
res = await H.watchLive({ ...base, readyTimeoutSec: 0.05, run: mkRun([S(0, "A")]), readiness: () => false });
check("readiness timeout", /no 'World initialized'/.test(res.reasons.join()), true);
res = await H.watchLive({ ...base, run: mkRun([S(0, "A")], "kernel: worldserver[9]: segfault at 0"), readiness: () => true });
check("segfault fails the watch", [res.ok, /segfault/.test(res.reasons.join())], [false, true]);
const many = Array.from({ length: 30 }, (_, k) => `ERROR bad ${k}`);
check("offender cap", H.renderWatch({ ok: false, reasons: ["x"], offenders: many, notes: [], stats: {} }).length, 1 + 20 + 1);

console.log(`\nlive-health: ${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
