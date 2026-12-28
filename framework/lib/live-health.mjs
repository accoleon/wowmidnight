/**
 * live-health.mjs - the live worldserver's restart/crash evidence, shared by two callers of guards.mjs:
 *
 *   * the PRE-promote check (`promotion` report/check/plan): has the live worldserver restarted since the
 *     last promotion? A WARNING only - never a blocker (item 490, user decision);
 *   * the POST-promote watch (`promotion-watch`, run by wow_promotion.ts after `work.sh promote`):
 *     readiness, then 10 s of restart / crash detection. Un-allowlisted ERROR|WARN lines are reported, never a failure.
 *
 * A crash is attributed to ONE container (item 658): a systemd-coredump journal entry whose cgroup is that
 * container's `docker-<id>.scope`. The kernel's fault lines name only a process, so every slice's
 * worldserver - and the host's own sway - used to count against whichever target was asked about.
 *
 * Pure helpers take their inputs; the probes take an injected `run(file, args) -> {code,out,err}` (the
 * runner guards.mjs already has), so every decision is unit-testable on fixtures and nothing here talks to
 * a model or needs a live stack. Read-only: `docker inspect/logs`, `journalctl`, file reads.
 */

import { existsSync, readFileSync, statSync } from "node:fs";

/// `promote` does `docker compose up -d --force-recreate`, so Created == promotion time; a manual
/// `docker restart` shows only as StartedAt later than Created. The Created->Start gap is not docker's alone:
/// `--force-recreate` waits for the service's dependencies, 6.2 s on the 2026-10-14 promote (item 491), so the
/// slack is a minute. A crash still shows (RestartCount > 0); a manual restart is minutes later, not seconds.
export const RESTART_SLACK_SEC = 60;
/// The line both observe (`ready`) and the readiness gate wait for.
export const READY_MARKER = "World initialized";
/// Printed once per Banner::Show - the start of this boot in Server.log (same constant as tools/observe).
export const BOOT_MARKER = "<Ctrl-C> to stop.";
export const MAX_OFFENDERS = 20;

const lines = (s) => (s ? s.split("\n").filter((l) => l.length) : []);
const isoMs = (s) => {
  const t = Date.parse(s ?? "");
  return Number.isFinite(t) ? t : null;
};

/** True when the container restarted since it was created: RestartCount > 0, or StartedAt > Created + slack. */
export function restartedSinceCreate(count, created, startedAt, slackSec = RESTART_SLACK_SEC) {
  if (Number(count) > 0) return true;
  const c = isoMs(created);
  const s = isoMs(startedAt);
  return c !== null && s !== null && s - c > slackSec * 1000;
}

/** `docker inspect -f INSPECT_FORMAT` lines -> entries (`id` is the full container id; "" from an old format). */
export function parseInspect(text) {
  return lines(text).map((line) => {
    const [name = "", count = "?", created = "", startedAt = "", id = ""] = line.trim().split("|");
    return {
      name: name.replace(/^\//, ""),
      count,
      created,
      startedAt,
      id,
      restartedSinceCreate: restartedSinceCreate(count, created, startedAt),
    };
  });
}

export const INSPECT_FORMAT = "{{.Name}}|{{.RestartCount}}|{{.Created}}|{{.State.StartedAt}}|{{.Id}}";

/** Seconds the post-promotion watch lasts after readiness (watchLive default and the promotion-watch CLI default). */
export const DEFAULT_WATCH_SEC = 10;

/// systemd-coredump's journal MESSAGE_ID (SD_MESSAGE_COREDUMP); core_pattern pipes every core to it.
export const COREDUMP_MESSAGE_ID = "fc2e22bc6ee647b6b90729ab34a250b1";
const CORE_FIELDS = "COREDUMP_CGROUP,COREDUMP_UNIT,COREDUMP_PID,COREDUMP_TID,COREDUMP_SIGNAL_NAME,COREDUMP_SIGNAL,COREDUMP_TIMESTAMP,COREDUMP_COMM";

const journalStamp = (ms) => `${new Date(ms).toISOString().replace("T", " ").replace(/\..*/, "")} UTC`;
const unavailable = (what, r) => `${what} unavailable (exit ${r.code}${r.err ? `: ${r.err.split("\n")[0]}` : ""})`;

/** A kernel fault line -> where it hit: `segfault at <addr> ip <ip>` or `general protection ip <ip>` (the
 *  item-656 crash was a GPF, which a /segfault/ match never saw); the trimmed line for another shape. */
export function faultWhere(line) {
  const sf = /segfault at (\S+) ip (\S+)/.exec(line ?? "");
  if (sf) return `at ${sf[1]} ip ${sf[2]}`;
  const gp = /general protection(?: fault)? ip:?\s*(\S+)/.exec(line ?? "");
  if (gp) return `general protection ip ${gp[1]}`;
  return (line ?? "").replace(/^.*?kernel:\s*/, "").slice(0, 120);
}

/**
 * The cores dumped by processes of ONE container since `since` (ISO): systemd-coredump entries whose
 * COREDUMP_CGROUP/UNIT is `docker-<id>.scope`. The id survives `docker restart` and changes on a recreate
 * (promote), so a window from Created covers exactly this container's life. Each crash carries its signal,
 * time and - from the kernel line of the same TID/PID, when there is one - where it faulted.
 * Returns `{crashes: [{pid, tid, comm, signal, at, where}], error}`; no journal access sets `error`.
 */
export function containerCrashes(run, id, since) {
  if (!id) return { crashes: [], error: "no container id" };
  const ms = isoMs(since);
  if (ms === null) return { crashes: [], error: "no window start" };
  const r = run("journalctl", ["--no-pager", "-q", "--utc", "-o", "json", `--output-fields=${CORE_FIELDS}`, "--since", journalStamp(ms), `MESSAGE_ID=${COREDUMP_MESSAGE_ID}`]);
  if (r.code !== 0 && !r.out) return { crashes: [], error: unavailable("coredump journal", r) };
  const scope = `docker-${id}.scope`;
  const crashes = [];
  for (const l of lines(r.out)) {
    let e;
    try { e = JSON.parse(l); } catch { continue; }
    const field = (k) => (e[k] === undefined || e[k] === null ? "" : String(e[k]));
    if (!field("COREDUMP_CGROUP").includes(scope) && !field("COREDUMP_UNIT").includes(scope)) continue;
    const us = Number(field("COREDUMP_TIMESTAMP") || field("__REALTIME_TIMESTAMP"));
    crashes.push({
      pid: field("COREDUMP_PID"),
      tid: field("COREDUMP_TID"),
      comm: field("COREDUMP_COMM"),
      signal: field("COREDUMP_SIGNAL_NAME") || `signal ${field("COREDUMP_SIGNAL") || "?"}`,
      at: Number.isFinite(us) && us > 0 ? new Date(us / 1000).toISOString().replace(/\.\d+Z$/, "Z") : "",
      where: "",
    });
  }
  if (crashes.length) {
    // The kernel prints the faulting thread's host TID; match it (or the PID) to the core.
    const k = run("journalctl", ["-k", "--no-pager", "-q", "--utc", "--since", journalStamp(ms)]);
    const faults = k.code === 0 || k.out ? lines(k.out).filter((x) => /segfault|general protection|traps:/i.test(x)) : [];
    for (const c of crashes) {
      const hit = faults.find((x) => (c.tid && x.includes(`[${c.tid}]`)) || (c.pid && x.includes(`[${c.pid}]`)));
      if (hit) c.where = faultWhere(hit);
    }
  }
  return { crashes, error: "" };
}

/** One crash as text: `SIGSEGV 2026-10-17T19:27:50Z (general protection ip 5635...)`. */
export const crashText = (c) => `${c.signal} ${c.at || "?"}${c.where ? ` (${c.where})` : ""}`;

/**
 * Why the container's current run started, judged against `since` (or Created + RESTART_SLACK_SEC):
 *   "crash"     - a core of this container in the window (whatever restarted it);
 *   "unplanned" - RestartCount > 0 and no core: it exited by itself and docker's restart policy restarted it;
 *   "operator"  - StartedAt moved, RestartCount 0, no core: `docker restart`, a deliberate re-stand;
 *   "recreated" - `since` predates Created and the run began with the container (a promote / re-stand);
 *   "none"      - the run began with the container (or before `since`).
 * Only the first two are failures; an operator restart is information (item 658).
 */
export function classifyRestart(entry, crashes, since = "") {
  if (crashes.length) return "crash";
  if (!entry) return "none";
  if (Number(entry.count) > 0) return "unplanned";
  const sinceMs = isoMs(since);
  const st = isoMs(entry.startedAt);
  if (sinceMs === null || st === null || st <= sinceMs) return sinceMs === null && entry.restartedSinceCreate ? "operator" : "none";
  return entry.restartedSinceCreate ? "operator" : "recreated";
}

/** The first line of a boot: the revision banner, printed a few lines *above* BOOT_MARKER. */
export const BOOT_BANNER = "TrinityCore rev. ";

/** The last `n` lines before the LAST boot of `text`, or null when there are none. The boot starts at the
 *  banner that precedes the last BOOT_MARKER, not at the marker: cutting at the marker would return the
 *  current boot's own banner as the "previous run" (seen live 2026-10-13, item 490). */
export function linesBeforeLastBoot(text, n = 10, marker = BOOT_MARKER) {
  const all = text.split("\n");
  let idx = -1;
  for (let i = all.length - 1; i >= 0; i--) if (all[i].includes(marker)) { idx = i; break; }
  if (idx < 0) return null;
  for (let i = idx; i >= 0; i--) if (all[i].includes(BOOT_BANNER)) { idx = i; break; }
  if (idx <= 0) return null;
  const before = all.slice(0, idx).filter((l) => l.length);
  return before.length ? before.slice(-n) : null;
}

/** Last ~10 lines before the latest boot: Server.log first, then the container's own (restart-retained)
 *  stdout. Appender.Server opens with mode `w`, so Server.log normally has nothing before this boot. */
export function preBootTail(run, { logFile, container, n = 10, startedAt = "" }) {
  // The container log survives `docker restart`: the previous run ends just before StartedAt. Bounded by
  // --since, because bot console output fills thousands of lines a minute (and `--tail` with `--until`
  // returns nothing).
  const until = isoMs(startedAt);
  if (until) {
    const since = new Date(until - 300_000).toISOString();
    const d = run("docker", ["logs", "--since", since, "--until", new Date(until).toISOString(), container]);
    const t = d.code === 0 ? lines(`${d.out}\n${d.err}`).filter((l) => l.length).slice(-n) : [];
    if (t.length) return { source: `docker logs ${container} (until StartedAt)`, lines: t, note: "" };
  }
  if (logFile && existsSync(logFile)) {
    const t = linesBeforeLastBoot(readFileSync(logFile, "utf8"), n);
    if (t) return { source: logFile, lines: t, note: "" };
  }
  const d = run("docker", ["logs", "--tail", "5000", container]);
  const t = d.code === 0 ? linesBeforeLastBoot(`${d.out}\n${d.err}`, n) : null;
  if (t) return { source: `docker logs ${container}`, lines: t, note: "" };
  return {
    source: "",
    lines: [],
    note: "no earlier boot in Server.log (Appender.Server is mode w: overwritten at boot) or in the container's stdout - the previous run's log is gone",
  };
}

/** Everything the pre-promote warning shows for the live worldserver. */
export function restartCause(run, entry, { logFile, container }) {
  return {
    restartCount: entry.count,
    created: entry.created,
    startedAt: entry.startedAt,
    crashes: containerCrashes(run, entry.id, entry.created),
    tail: preBootTail(run, { logFile, container, startedAt: entry.startedAt }),
  };
}

/** Printable lines for the pre-promote block (report/check/plan). Empty when there is nothing to say. */
export function renderRestartBlock(world, cause) {
  if (!world) return [];
  if (!world.restartedSinceCreate)
    return [`  restarts     : none - ${world.name} has not restarted since promotion (Created ${world.created || "?"}, RestartCount ${world.count})`];
  const kind = cause && !cause.crashes.error ? classifyRestart(world, cause.crashes.crashes) : "";
  const out = [
    kind === "operator"
      ? `  restarts     : note - ${world.name} was restarted since the last promotion by an operator (RestartCount 0, no core)`
      : `  restarts     : WARNING - ${world.name} HAS RESTARTED since the last promotion${kind === "crash" ? " (CRASH)" : ""} (a warning, not a blocker)`,
    `    RestartCount ${world.count}; Created ${world.created}; StartedAt ${world.startedAt}`,
  ];
  if (cause) {
    const cr = cause.crashes;
    out.push(
      cr.error
        ? `    crashes    : unknown - ${cr.error}`
        : `    crashes    : ${cr.crashes.length} core(s) of this container since Created${cr.crashes.length ? `; last: ${crashText(cr.crashes[cr.crashes.length - 1])}` : ""}`,
    );
    if (cause.tail.lines.length) {
      out.push(`    last ${cause.tail.lines.length} line(s) before the latest boot (${cause.tail.source}):`);
      for (const l of cause.tail.lines) out.push(`      ${l.slice(0, 200)}`);
    } else out.push(`    pre-boot log: ${cause.tail.note}`);
  }
  return out;
}

// ---------------------------------------------------------------------------------------------
// The log scan: ERROR/WARN lines that match no allowlist pattern
// ---------------------------------------------------------------------------------------------

/// TrinityCore Appender::write with APPENDER_FLAGS_PREFIX_LOGLEVEL (flag 0x02) prefixes the level name
/// padded to 5 columns with no separator: `INFO `, `WARN `, but `ERRORtext`, `FATALtext`, `DEBUGtext`
/// (item 623 find: requiring a space hid every ERROR/FATAL line from the watch). The level comes first on
/// the line (a PREFIX_TIMESTAMP flag, 0x01, would put a time before it - not set on any live appender).
export const LEVEL_PREFIX_RE = /^(?:(FATAL|ERROR|DEBUG|TRACE) *|(WARN|INFO) +)/;

/** `{level, text}` for a line: `level` is "" when the line carries no level prefix. */
export function splitLevel(line) {
  const m = LEVEL_PREFIX_RE.exec(line);
  return m ? { level: m[1] || m[2], text: line.slice(m[0].length) } : { level: "", text: line };
}

/** Parse the allowlist: one ERE per line, `#` comments and blank lines ignored. Throws on a bad regex. */
export function parseAllowlist(text) {
  const out = [];
  for (const [i, raw] of text.split("\n").entries()) {
    const l = raw.trim();
    if (!l || l.startsWith("#")) continue;
    try {
      out.push(new RegExp(l));
    } catch (e) {
      throw new Error(`allowlist line ${i + 1} is not a valid regex: ${l} (${e.message})`);
    }
  }
  return out;
}

export function loadAllowlist(file) {
  return parseAllowlist(readFileSync(file, "utf8"));
}

/** Scan log text: ERROR/WARN/FATAL lines not matched by an allowlist pattern (matched on the text after
 *  the level prefix). `levelled` counts every prefixed line, so "found nothing" is distinguishable from
 *  "the log has no level prefix, so nothing could be found". */
export function scanLog(text, allow) {
  const offenders = [];
  let scanned = 0;
  let levelled = 0;
  let allowed = 0;
  for (const line of text.split("\n")) {
    if (!line) continue;
    scanned++;
    const { level, text: body } = splitLevel(line);
    if (!level) continue;
    levelled++;
    if (level !== "ERROR" && level !== "WARN" && level !== "FATAL") continue;
    if (allow.some((re) => re.test(body))) allowed++;
    else offenders.push(line);
  }
  return { scanned, levelled, allowed, offenders };
}

/** Server.log from the latest boot marker on (the whole text when the marker is absent). */
export function sinceLastBoot(text, marker = BOOT_MARKER) {
  const at = text.lastIndexOf(marker);
  if (at < 0) return text;
  const nl = text.indexOf("\n", at);
  return nl < 0 ? "" : text.slice(nl + 1);
}

function readIfFile(file) {
  try {
    return statSync(file).isFile() ? readFileSync(file, "utf8") : null;
  } catch {
    return null;
  }
}

// ---------------------------------------------------------------------------------------------
// The post-promote watch
// ---------------------------------------------------------------------------------------------

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/**
 * Wait for readiness, then watch `watchSec` more. Returns `{ok, reasons, offenders, notes, ...}`.
 * `deps` is injectable for tests: `run`, `sleep`, `now`, `readiness(containerLabel, timeoutSec)`.
 */
export async function watchLive(opts) {
  const {
    run,
    container,
    logsDir,
    allowlistFile,
    watchSec = DEFAULT_WATCH_SEC,
    readyTimeoutSec = 240,
    pollSec = 5,
    readiness,
    wait = sleep,
  } = opts;
  const reasons = [];
  const notes = [];
  const inspectOne = () => parseInspect(run("docker", ["inspect", "-f", INSPECT_FORMAT, container]).out)[0];
  const base = inspectOne();
  if (!base) return { ok: false, reasons: [`cannot inspect ${container} (is the live stack up?)`], offenders: [], notes, stats: {} };
  const changed = (cur) =>
    !cur ? "container vanished" : Number(cur.count) > 0 ? `RestartCount ${cur.count}` : cur.startedAt !== base.startedAt ? `StartedAt ${base.startedAt} -> ${cur.startedAt}` : "";

  // 1. readiness, in short slices so a restart is noticed instead of waited out.
  const t0 = Date.now();
  let ready = false;
  while (!ready && (Date.now() - t0) / 1000 < readyTimeoutSec) {
    ready = readiness(Math.min(8, readyTimeoutSec));
    const c = changed(inspectOne());
    if (c) { reasons.push(`restarted before readiness (${c})`); break; }
  }
  if (!ready && !reasons.length) reasons.push(`no '${READY_MARKER}' within ${readyTimeoutSec}s`);
  const readyAfter = Math.round((Date.now() - t0) / 1000);
  if (ready) notes.push(`ready after ${readyAfter}s`);

  // 2. the watch window (skipped once readiness has already failed: the verdict is decided).
  if (!reasons.length) {
    const end = Date.now() + watchSec * 1000;
    while (Date.now() < end) {
      await wait(Math.min(pollSec * 1000, Math.max(0, end - Date.now())));
      const c = changed(inspectOne());
      if (c) { reasons.push(`restarted during the ${watchSec}s watch (${c})`); break; }
    }
    notes.push(`watched ${watchSec}s after ready`);
  }

  // 3. this container's crashes since Created, and the log scan.
  const cr = containerCrashes(run, base.id, base.created);
  if (cr.error) notes.push(`crash check skipped: ${cr.error}`);
  else if (cr.crashes.length) reasons.push(`${cr.crashes.length} crash(es) since Created; last: ${crashText(cr.crashes[cr.crashes.length - 1])}`);

  let allow = [];
  try {
    allow = loadAllowlist(allowlistFile);
  } catch (e) {
    notes.push(`allowlist unusable: ${e.message}`);
  }
  const offenders = [];
  const stats = { scanned: 0, levelled: 0, allowed: 0, allowPatterns: allow.length };
  for (const [name, bootScoped] of [["Server.log", true], ["Bots.log", false]]) {
    const text = readIfFile(`${logsDir}/${name}`);
    if (text === null) { notes.push(`${name} not readable under ${logsDir}`); continue; }
    const r = scanLog(bootScoped ? sinceLastBoot(text) : text, allow);
    stats.scanned += r.scanned; stats.levelled += r.levelled; stats.allowed += r.allowed;
    for (const l of r.offenders) offenders.push(`${name}: ${l}`);
  }
  if (stats.scanned && !stats.levelled)
    notes.push("no level-prefixed lines in Server.log/Bots.log (Appender flags without 2 - the live conf takes effect at the next boot): ERROR/WARN detection found nothing to see");

  return { ok: reasons.length === 0, reasons, offenders, notes, stats, container: base };
}

/** The one verdict block. */
export function renderWatch(r, max = MAX_OFFENDERS) {
  const out = [r.ok ? "watch: ok" : `watch: FAILED - ${r.reasons.join("; ")}`];
  const st = r.stats ?? {};
  if (st.scanned !== undefined)
    out.push(`  scanned ${st.scanned} line(s), ${st.levelled} level-prefixed, ${st.allowed} allowlisted (${st.allowPatterns} pattern(s)), ${r.offenders.length} offending`);
  if (r.offenders.length) out.push(`log: ${r.offenders.length} ERROR/WARN line(s) match no allowlist pattern (not a failure)`);
  for (const l of r.offenders.slice(0, max)) out.push(`  ${l.slice(0, 240)}`);
  if (r.offenders.length > max) out.push(`  … ${r.offenders.length - max} more (cap ${max})`);
  for (const n of r.notes ?? []) out.push(`  note: ${n}`);
  return out;
}

// ---------------------------------------------------------------------------------------------
// The one-shot health verdict (item 542): `observe <live|slice> health`
// ---------------------------------------------------------------------------------------------

/** `rev. <hex>` from a `worldserver --version` banner. */
const bannerHex = (banner) => /rev\.\s*([0-9a-f]{7,40})/.exec(banner ?? "")?.[1] ?? null;

/**
 * One-shot health of a worldserver container. No waiting. Inputs (all injectable):
 *   run, label ("live"|slice), container, logsDir, allowlistFile, since (ISO or ""), tipName,
 *   tip() -> full hash or "" (the branch tip the running revision must equal).
 * Window: crashes since `since`, else since Created (the container's life - the same id across restarts);
 * restarts classified by classifyRestart (an operator restart is a note, a crash/unplanned exit a failure).
 * The log scan is always since the last boot.
 * Returns `{ok, reasons, notes, offenders, line, fields}`; a probe that cannot run is a note, never a fail.
 */
export function healthCheck(opts) {
  const { run, label, container, logsDir, allowlistFile, since = "", tipName = "bots tip", tip } = opts;
  const reasons = [];
  const notes = [];
  const f = { restartCount: "?", restart: "none", startedAt: "", crashes: [], ready: false, offenders: 0, rev: "", tip: "", revMatch: null };

  // this container's crashes (cores in its cgroup), then how its current run began
  const ins = parseInspect(run("docker", ["inspect", "-f", INSPECT_FORMAT, container]).out)[0];
  let crashProbed = false;
  if (!ins) {
    reasons.push(`cannot inspect ${container}`);
  } else {
    f.restartCount = ins.count;
    f.startedAt = ins.startedAt;
    const cr = containerCrashes(run, ins.id, since || ins.created);
    if (cr.error) notes.push(`crash check skipped: ${cr.error}`);
    else crashProbed = true;
    f.crashes = cr.crashes;
    if (since && isoMs(ins.created) !== null && isoMs(ins.created) > isoMs(since))
      notes.push(`--since ${since} predates this container (Created ${ins.created}): an earlier container's crashes and logs are not covered`);
    f.restart = classifyRestart(ins, f.crashes, since);
    if (f.restart === "crash") reasons.push(`crash ${f.crashes.length} (${crashText(f.crashes[f.crashes.length - 1])})`);
    else if (f.restart === "unplanned") reasons.push(`unplanned restart (RestartCount ${ins.count}, ${crashProbed ? "no core" : "core unchecked"}, StartedAt ${ins.startedAt})`);
  }

  // readiness + log scan (since the last boot)
  const serverLog = readIfFile(`${logsDir}/Server.log`);
  if (serverLog === null) {
    notes.push(`Server.log not readable under ${logsDir}`);
    reasons.push("not ready (no Server.log)");
  } else {
    const boot = sinceLastBoot(serverLog);
    f.ready = boot.includes(READY_MARKER);
    if (!f.ready) reasons.push("not ready");
    if (since && ins && isoMs(ins.startedAt) !== null && isoMs(ins.startedAt) > isoMs(since) && !(isoMs(ins.created) > isoMs(since))) notes.push(`--since ${since} predates the current boot (${ins.startedAt}); log scan covers the current boot only`);
  }
  let allow = [];
  try { allow = loadAllowlist(allowlistFile); } catch (e) { reasons.push(`allowlist unusable: ${e.message}`); }
  const offenders = [];
  for (const [name, bootScoped] of [["Server.log", true], ["Bots.log", false]]) {
    const text = name === "Server.log" ? serverLog : readIfFile(`${logsDir}/${name}`);
    if (text === null) { if (name !== "Server.log") notes.push(`${name} not readable under ${logsDir}`); continue; }
    for (const l of scanLog(bootScoped ? sinceLastBoot(text) : text, allow).offenders) offenders.push(`${name}: ${l}`);
  }
  f.offenders = offenders.length;
  if (offenders.length) reasons.push(`warn/error ${offenders.length} un-allowlisted`);

  // revision vs tip
  const v = run("docker", ["exec", container, "/usr/local/bin/worldserver", "--version"]);
  const rev = bannerHex(`${v.out}\n${v.err}`);
  const tipFull = (tip?.() ?? "").trim();
  f.rev = rev ?? "";
  f.tip = tipFull;
  if (!rev) reasons.push("rev unknown (no worldserver --version banner)");
  else if (!tipFull) notes.push(`rev check skipped: cannot read ${tipName}`);
  else {
    f.revMatch = tipFull.startsWith(rev) || rev.startsWith(tipFull);
    if (!f.revMatch) reasons.push("rev drift");
  }

  const ok = reasons.length === 0;
  const restartPart =
    f.restart === "operator" ? `restarted ${f.startedAt} (operator: RestartCount 0, no core)`
      : f.restart === "recreated" ? `restarts 0 (recreated ${ins.created})`
      : f.restart === "unplanned" ? `restarts ${f.restartCount} (unplanned)`
        : `restarts ${f.restartCount}`;
  const parts = [
    restartPart,
    f.crashes.length ? `crashes ${f.crashes.length}: ${f.crashes.slice(-3).map(crashText).join(", ")}` : crashProbed ? "crashes 0" : "crashes ?",
    f.ready ? "ready" : "NOT ready",
    `warn/error ${f.offenders} un-allowlisted`,
    f.revMatch === null ? `rev ${rev ? rev.slice(0, 7) : "?"} (tip unchecked)` : `rev ${rev.slice(0, 7)} ${f.revMatch ? "==" : "!="} ${tipName}${f.revMatch ? "" : ` ${tipFull.slice(0, 7)}`}`,
  ];
  for (const n of notes) parts.push(`skipped: ${n}`);
  const head = ok ? "ok" : `FAILED (${reasons.join(", ")})`;
  return { ok, reasons, notes, offenders, fields: f, line: `health ${label}: ${head} | ${parts.join(" | ")}` };
}
