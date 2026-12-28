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
const ins = H.parseInspect("/wowmidnight-worldserver|0|2026-10-13T21:23:57Z|2026-10-13T22:00:00Z|abc123\n");
check("parseInspect", [ins[0].name, ins[0].restartedSinceCreate, ins[0].id], ["wowmidnight-worldserver", true, "abc123"]);

// level prefix (Appender.cpp: level name padded to 5 columns)
check("WARN pad", H.splitLevel("WARN  Could not load MMAP"), { level: "WARN", text: "Could not load MMAP" });
check("ERROR pad", H.splitLevel("ERROR boom").level, "ERROR");
check("ERROR unpadded (the real Appender form)", H.splitLevel("ERRORSpell 5 does not exist"), { level: "ERROR", text: "Spell 5 does not exist" });
check("FATAL unpadded", H.splitLevel("FATALWorldObject::x").level, "FATAL");
check("WARN needs its pad", H.splitLevel("WARNx").level, "");
check("INFO pad", H.splitLevel("INFO  hi").level, "INFO");
check("no prefix", H.splitLevel("Bot a: step").level, "");
check("a word starting like a level is not one", H.splitLevel("WARNING x").level, "");

// the committed allowlist
const allow = H.loadAllowlist(`${repo}/framework/promote-log-allowlist.txt`);
check("allowlist parses", allow.length > 0, true);
check("allowlist takes the updater's retired file names", H.scanLog([
  "WARN >> The file '2026_01_01_00_world_a.sql' was applied to the database, but is missing in your update directory now!",
  "ERRORCleanup is disabled! There were 854 dirty files applied to your database, but they are now missing in your source directory!",
  "ERROR>> Applying of file 'a.sql' to database 'world' failed!",
].join("\n"), allow).offenders.length, 1);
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
check("a saved respawn row of a deleted spawn is allowed", H.scanLog("ERROR Loading saved respawn time of 1765000000 for spawnid (0,12345) - spawn does not exist, ignoring\nERROR Loading saved respawn time of 1 for spawnid (2,3) - invalid spawn type, ignoring", allow).offenders, ["ERROR Loading saved respawn time of 1 for spawnid (2,3) - invalid spawn type, ignoring"]);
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

// crash attribution (item 658): a core counts only for the container whose cgroup dumped it
const LIVE_ID = "a".repeat(64), SLICE_ID = "b".repeat(64);
const core = (id, pid, tid, iso, sig = "SIGSEGV") => JSON.stringify({
  COREDUMP_CGROUP: `/system.slice/docker-${id}.scope`, COREDUMP_PID: String(pid), COREDUMP_TID: String(tid),
  COREDUMP_SIGNAL_NAME: sig, COREDUMP_SIGNAL: "11", COREDUMP_COMM: "worldserver", COREDUMP_TIMESTAMP: String(Date.parse(iso) * 1000),
});
const swayCore = JSON.stringify({ COREDUMP_CGROUP: "/user.slice/user-1000.slice/session-2.scope", COREDUMP_PID: "102372", COREDUMP_TID: "102372", COREDUMP_SIGNAL_NAME: "SIGSEGV", COREDUMP_COMM: "sway", COREDUMP_TIMESTAMP: "1792354116000000" });
// the item-656 reference: live's 2nd hit, a kernel GPF (no "segfault" in the line), core in live's cgroup
const REF_CORE = core(LIVE_ID, 1200100, 1200177, "2026-10-17T19:27:50Z");
const REF_KERNEL = "Oct 17 19:27:50 cachyos-north kernel: traps: MapUpdater[1200177] general protection fault ip:56355245b8a5 sp:7f2a1c3fd9a0 error:0 in worldserver[1f4a5b8a5,563551000000+3e00000]";
const SWAY_KERNEL = "Oct 18 20:08:36 cachyos-north kernel: sway[102372]: segfault at 1c8 ip 00005619d9960660 sp 00007ffdf91cc060 error 4 in sway[2f660,5619d9947000+57000]";
const SLICE_CORE = core(SLICE_ID, 3300, 3301, "2026-10-17T19:05:00Z");
const SLICE_KERNEL = "Oct 17 19:05:00 cachyos-north kernel: worldserver[3301]: segfault at 0 ip 0000aa11 sp 1 error 4";
const jrun = ({ cores = [], kernel = [], code = 0 } = {}) => (file, args) =>
  file !== "journalctl" ? { code: 1, out: "", err: "" }
    : code ? { code, out: "", err: "not permitted" }
      : { code: 0, out: (args.includes("-k") ? kernel : cores).join("\n"), err: "" };
const ALL = { cores: [swayCore, SLICE_CORE, REF_CORE], kernel: [SLICE_KERNEL, REF_KERNEL, SWAY_KERNEL] };
let cr = H.containerCrashes(jrun(ALL), LIVE_ID, "2026-10-17T19:00:00Z");
check("live: only its own core, GPF located", cr.crashes.map(H.crashText), ["SIGSEGV 2026-10-17T19:27:50Z (general protection ip 56355245b8a5)"]);
cr = H.containerCrashes(jrun(ALL), SLICE_ID, "2026-10-17T19:00:00Z");
check("slice: only its own core", cr.crashes.map(H.crashText), ["SIGSEGV 2026-10-17T19:05:00Z (at 0 ip 0000aa11)"]);
check("host sway / other slices never count", H.containerCrashes(jrun({ cores: [swayCore, SLICE_CORE], kernel: [SWAY_KERNEL, SLICE_KERNEL] }), LIVE_ID, "2026-10-17T19:00:00Z").crashes, []);
check("no journal access tolerated", H.containerCrashes(jrun({ code: 1 }), LIVE_ID, "2026-10-17T19:00:00Z").error.includes("unavailable"), true);
check("no container id is an error, not a count", H.containerCrashes(jrun(ALL), "", "2026-10-17T19:00:00Z").error, "no container id");
check("faultWhere GPF", H.faultWhere(REF_KERNEL), "general protection ip 56355245b8a5");
check("classify: operator restart", H.classifyRestart({ count: "0", restartedSinceCreate: true, startedAt: "x" }, []), "operator");
check("classify: unplanned (exited, policy restarted it)", H.classifyRestart({ count: "1", restartedSinceCreate: true }, []), "unplanned");
check("classify: a core is a crash", H.classifyRestart({ count: "0", restartedSinceCreate: false }, [{}]), "crash");
check("classify: fresh", H.classifyRestart({ count: "0", restartedSinceCreate: false }, []), "none");
check("classify: --since before a recreate (promote) is not a restart", H.classifyRestart({ count: "0", restartedSinceCreate: false, startedAt: "2026-10-18T20:01:12Z" }, [], "2026-10-18T05:00:00Z"), "recreated");
check("classify: --since after the start is none", H.classifyRestart({ count: "0", restartedSinceCreate: true, startedAt: "2026-10-18T20:01:12Z" }, [], "2026-10-18T21:00:00Z"), "none");

// the pre-promote block
const w = { name: "wowmidnight-worldserver", count: "1", created: "C", startedAt: "S", restartedSinceCreate: true };
const refCrash = { pid: "1", tid: "2", comm: "worldserver", signal: "SIGSEGV", at: "2026-10-17T19:27:50Z", where: "general protection ip 56355245b8a5" };
const block = H.renderRestartBlock(w, { crashes: { crashes: [refCrash], error: "" }, tail: { source: "Server.log", lines: ["l1", "l2"], note: "" } }).join("\n");
check("restart block shows cause", [/WARNING.*CRASH/.test(block), /Created C/.test(block), /1 core\(s\).*SIGSEGV 2026-10-17T19:27:50Z/.test(block), /l2/.test(block)], [true, true, true, true]);
const opBlock = H.renderRestartBlock({ ...w, count: "0" }, { crashes: { crashes: [], error: "" }, tail: { source: "", lines: [], note: "n" } })[0];
check("operator restart block is a note", [/note - .*by an operator/.test(opBlock), /WARNING/.test(opBlock)], [true, false]);
check("clean block", /none/.test(H.renderRestartBlock({ ...w, count: "0", restartedSinceCreate: false }, null)[0]), true);

// the watch, on a fake clock and fake docker
mkdirSync(`${tmp}/logs`, { recursive: true });
const write = (srv, bots) => { writeFileSync(`${tmp}/logs/Server.log`, srv); writeFileSync(`${tmp}/logs/Bots.log`, bots); };
const mkRun = (states, journal = {}) => {
  let i = 0;
  const j = jrun(journal);
  return (file, args) => file === "docker"
    ? { code: 0, out: states[Math.min(i++, states.length - 1)], err: "" }
    : j(file, args);
};
const S = (count, started, created = "2026-10-13T21:23:57Z", id = LIVE_ID) => `/wowmidnight-worldserver|${count}|${created}|${started}|${id}`;
const base = { container: "wowmidnight-worldserver", logsDir: `${tmp}/logs`, allowlistFile: `${repo}/framework/promote-log-allowlist.txt`, watchSec: 0.02, pollSec: 0.01, readyTimeoutSec: 2, wait: () => new Promise((r) => setTimeout(r, 10)) };
write("old boot\n<Ctrl-C> to stop.\nINFO  fine\nWARN  Could not load MMAP name:x", "INFO  bots\n");
let res = await H.watchLive({ ...base, run: mkRun([S(0, "A")]), readiness: () => true });
check("watch ok", [res.ok, H.renderWatch(res)[0]], [true, "watch: ok"]);
write("<Ctrl-C> to stop.\nERROR new failure\n", "WARN  bot problem\n");
res = await H.watchLive({ ...base, run: mkRun([S(0, "A")]), readiness: () => true });
check("log lines are reported, not a failure", [res.ok, res.offenders.length], [true, 2]);
check("verdict text", [H.renderWatch(res)[0], H.renderWatch(res).some((l) => l.startsWith("log: 2 ERROR/WARN line(s)"))], ["watch: ok", true]);
check("DEFAULT_WATCH_SEC is 10", H.DEFAULT_WATCH_SEC, 10);
write("<Ctrl-C> to stop.\n", "");
res = await H.watchLive({ ...base, watchSec: undefined, run: mkRun([S(0, "A"), S(0, "A"), S(0, "B")]), readiness: () => true });
check("watchLive default watch is DEFAULT_WATCH_SEC", /during the 10s watch/.test(res.reasons.join()), true);
const guardsSrc = (await import("node:fs")).readFileSync(`${repo}/framework/lib/guards.mjs`, "utf8");
check("promotion-watch CLI default uses DEFAULT_WATCH_SEC", [/opts = \{ watchSec: DEFAULT_WATCH_SEC,/.test(guardsSrc), /import \{ DEFAULT_WATCH_SEC,/.test(guardsSrc)], [true, true]);
write("<Ctrl-C> to stop.\n", "");
res = await H.watchLive({ ...base, run: mkRun([S(0, "A"), S(0, "A"), S(0, "B")]), readiness: () => true });
check("restart during watch", [res.ok, /restarted during/.test(res.reasons.join())], [false, true]);
res = await H.watchLive({ ...base, run: mkRun([S(0, "A"), S(1, "A")]), readiness: () => false });
check("restart before readiness", [res.ok, /restarted before readiness/.test(res.reasons.join())], [false, true]);
res = await H.watchLive({ ...base, readyTimeoutSec: 0.05, run: mkRun([S(0, "A")]), readiness: () => false });
check("readiness timeout", /no 'World initialized'/.test(res.reasons.join()), true);
res = await H.watchLive({ ...base, run: mkRun([S(0, "A", "2026-10-17T19:00:00Z")], ALL), readiness: () => true });
check("a live core fails the watch", [res.ok, /1 crash\(es\) since Created; last: SIGSEGV 2026-10-17T19:27:50Z/.test(res.reasons.join())], [false, true]);
res = await H.watchLive({ ...base, run: mkRun([S(0, "A", "2026-10-17T19:00:00Z")], { cores: [swayCore, SLICE_CORE], kernel: [SLICE_KERNEL, SWAY_KERNEL] }), readiness: () => true });
check("a slice / sway crash does not fail the live watch", res.ok, true);
const many = Array.from({ length: 30 }, (_, k) => `ERROR bad ${k}`);
check("offender cap", H.renderWatch({ ok: false, reasons: ["x"], offenders: many, notes: [], stats: {} }).length, 1 + 1 + 20 + 1);

// the one-shot health verdict (item 542)
const READY_LOG = "old\n<Ctrl-C> to stop.\nINFO  fine\nINFO  World initialized\n";
const hRun = ({ ins = S(0, "2026-10-13T21:24:00Z"), journal = {}, ver = "TrinityCore rev. 1a2b3c4d5e6f (bots branch)" } = {}) => {
  const j = jrun(journal);
  return (file, args) =>
    file === "docker" ? (args[0] === "inspect" ? { code: 0, out: ins, err: "" } : { code: 0, out: ver, err: "" }) : j(file, args);
};
const hBase = { label: "live", container: "wowmidnight-worldserver", logsDir: `${tmp}/logs`, allowlistFile: `${repo}/framework/promote-log-allowlist.txt`, tip: () => "1a2b3c4d5e6f7890" };
write(READY_LOG, "");
let h = H.healthCheck({ ...hBase, run: hRun() });
check("health ok", [h.ok, h.line], [true, "health live: ok | restarts 0 | crashes 0 | ready | warn/error 0 un-allowlisted | rev 1a2b3c4 == bots tip"]);
h = H.healthCheck({ ...hBase, run: hRun({ ins: S(2, "2026-10-13T21:24:00Z") }) });
check("health unplanned restart (RestartCount, no core)", [h.ok, /FAILED \(unplanned restart \(RestartCount 2, no core/.test(h.line), /restarts 2 \(unplanned\)/.test(h.line)], [false, true, true]);
// the three acceptance cases (item 658), live + slices running, every fault in the journal at once
// (1) the item-656 reference crash: live crashed at 19:27:50Z, docker restarted it at 19:28:23Z
h = H.healthCheck({ ...hBase, run: hRun({ ins: S(1, "2026-10-17T19:28:23Z", "2026-10-17T19:22:40Z"), journal: ALL }) });
check("656 reference: health says crash, with signal + time + where", [h.ok, h.reasons[0]],
  [false, "crash 1 (SIGSEGV 2026-10-17T19:27:50Z (general protection ip 56355245b8a5))"]);
check("656 reference: crash in the line, counted once", /\| crashes 1: SIGSEGV 2026-10-17T19:27:50Z/.test(h.line), true);
// (2) the item-657 deliberate `docker restart` at 19:02:34Z: healthy, restart noted
h = H.healthCheck({ ...hBase, run: hRun({ ins: S(0, "2026-10-17T19:02:34Z", "2026-10-17T18:50:00Z"), journal: { cores: [swayCore, SLICE_CORE], kernel: [SLICE_KERNEL, SWAY_KERNEL] } }) });
check("657 operator restart reads healthy, restart noted", [h.ok, h.line.split(" | ").slice(0, 3)],
  [true, ["health live: ok", "restarted 2026-10-17T19:02:34Z (operator: RestartCount 0, no core)", "crashes 0"]]);
// (3) a staged slice crash: live's verdict unchanged, the slice's own verdict sees it
h = H.healthCheck({ ...hBase, run: hRun({ ins: S(0, "2026-10-17T18:50:05Z", "2026-10-17T18:50:00Z"), journal: { cores: [SLICE_CORE], kernel: [SLICE_KERNEL] } }) });
check("slice crash leaves live ok", [h.ok, /crashes 0/.test(h.line)], [true, true]);
h = H.healthCheck({ ...hBase, label: "s1", container: "wow-s1-worldserver", run: hRun({ ins: S(1, "2026-10-17T19:05:30Z", "2026-10-17T18:50:00Z", SLICE_ID), journal: ALL }) });
check("the slice's own health sees its crash", [h.ok, h.reasons[0]], [false, "crash 1 (SIGSEGV 2026-10-17T19:05:00Z (at 0 ip 0000aa11))"]);
write("<Ctrl-C> to stop.\nINFO  loading\n", "");
h = H.healthCheck({ ...hBase, run: hRun() });
check("health not ready", [h.ok, /FAILED \(not ready\)/.test(h.line), /NOT ready/.test(h.line)], [false, true, true]);
write(READY_LOG + "ERROR brand new failure\n", "");
h = H.healthCheck({ ...hBase, run: hRun() });
check("health un-allowlisted ERROR", [h.ok, /warn\/error 1 un-allowlisted/.test(h.line), /FAILED \(warn\/error 1/.test(h.line)], [false, true, true]);
write(READY_LOG, "");
h = H.healthCheck({ ...hBase, run: hRun(), tip: () => "ffffffffffff0000" });
check("health rev drift", [h.ok, /FAILED \(rev drift\)/.test(h.line), /rev 1a2b3c4 != bots tip ffffffffffff/.test(h.line).toString() === "false" ? /!= bots tip ffffff/.test(h.line) : true], [false, true, true]);
h = H.healthCheck({ ...hBase, run: hRun({ journal: { code: 1 } }) });
check("health journal error is a skipped note, still ok", [h.ok, /crashes \?/.test(h.line), /skipped: crash check skipped/.test(h.line)], [true, true, true]);
h = H.healthCheck({ ...hBase, run: hRun({ ins: S(0, "2026-10-13T21:40:00Z") }), since: "2026-10-13T21:30:00Z" });
check("health --since before a later StartedAt, no core: an operator restart, ok", [h.ok, /restarted 2026-10-13T21:40:00Z \(operator/.test(h.line)], [true, true]);
h = H.healthCheck({ ...hBase, run: hRun(), since: "2026-10-13T21:00:00Z" });
check("health --since before Created: recreated, one note", [h.ok, /restarts 0 \(recreated 2026-10-13T21:23:57Z\)/.test(h.line), (h.line.match(/predates/g) || []).length], [true, true, 1]);
h = H.healthCheck({ ...hBase, run: hRun(), since: "2026-10-14T00:00:00Z" });
check("health --since after StartedAt is ok", h.ok, true);

console.log(`\nlive-health: ${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
