/**
 * bounded-out.ts - the shared bounded model-facing output contract (roadmap item 384), TypeScript
 * twin of `tools/lib/bounded-out.sh` (same contract, same test vectors).
 *
 * The first line is a VERDICT (`ok|fail <what> exit=N`), then the relevant evidence - the FIRST
 * error line(s) plus the LAST ~25 lines, with an explicit elision marker - and, when anything was
 * cut, a last line naming the full output file. Default bound: ~3000 bytes / 40 lines total.
 *
 * Authoritative `--json` output is NOT this: it stays on stdout, unbounded, separate from the human
 * text. This module bounds the human text only.
 *
 * The full output goes to
 *   ${CLAUDE_SCRATCHPAD:-/tmp/claude-$(id -u)}/wow-cli-out/<what>-<UTC>-<pid>.log
 * when that directory is creatable, else ${XDG_RUNTIME_DIR:-/tmp}/wow-cli-out/. Never inside the
 * repo. Files older than 24 h in that directory are swept on every write.
 */
import { mkdirSync, readdirSync, statSync, unlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";

export type BoundedOptions = {
  /** Max displayed lines (default 40). */
  limit?: number;
  /** Max displayed bytes (default 3000). */
  bytes?: number;
  /** Tail lines kept (default 25). */
  tail?: number;
  /** Error-block context lines (default 5). */
  errContext?: number;
  /** Disable bounding entirely. */
  full?: boolean;
};

const ERR_RE = /error|fail|fatal|exception|cannot|undefined reference|not found/i;

function slug(what: string): string {
  return what.replace(/[^A-Za-z0-9._-]/g, "-");
}

function utcStamp(): string {
  return new Date().toISOString().replace(/[-:]/g, "").replace(/\.\d+Z$/, "Z");
}

function candidateDirs(): string[] {
  const base = process.env.CLAUDE_SCRATCHPAD ?? `${tmpdir()}/claude-${process.getuid?.() ?? 0}`;
  const xdg = process.env.XDG_RUNTIME_DIR ?? tmpdir();
  return [`${base}/wow-cli-out`, `${xdg}/wow-cli-out`];
}

function writableDir(): string | undefined {
  for (const dir of candidateDirs()) {
    try {
      mkdirSync(dir, { recursive: true });
      return dir;
    } catch {
      /* try the next candidate */
    }
  }
  return undefined;
}

/** Delete *.log older than 24 h in the directory, best effort. */
function sweep(dir: string): void {
  try {
    const now = Date.now();
    for (const name of readdirSync(dir)) {
      if (!name.endsWith(".log")) continue;
      try {
        if (now - statSync(`${dir}/${name}`).mtimeMs > 24 * 60 * 60 * 1000) unlinkSync(`${dir}/${name}`);
      } catch {
        /* best effort */
      }
    }
  } catch {
    /* best effort */
  }
}

/** Persist the full text; return the absolute path, or undefined when no directory is writable. */
export function storeFullOutput(what: string, text: string): string | undefined {
  const dir = writableDir();
  if (!dir) return undefined;
  sweep(dir);
  const path = `${dir}/${slug(what)}-${utcStamp()}-${process.pid}.log`;
  try {
    writeFileSync(path, text);
    return path;
  } catch {
    return undefined;
  }
}

function splitLines(text: string): string[] {
  const lines = text.split("\n");
  if (lines.length > 0 && lines[lines.length - 1] === "") lines.pop();
  return lines;
}

/**
 * Render `text` (already merged stdout+stderr) under the bounded contract. `exitCode` is the wrapped
 * command's; it is reported in the verdict and never changed here. When anything was cut the full
 * text is written to a file and its path appended as the last line.
 */
export function boundedOut(what: string, exitCode: number, text: string, opts: BoundedOptions = {}): string {
  const limit = opts.limit ?? 40;
  const maxBytes = opts.bytes ?? 3000;
  const verdict = exitCode === 0 ? "ok" : "fail";
  const head = `${verdict} ${what} exit=${exitCode}`;

  const total = splitLines(text).length;
  const bytes = Buffer.byteLength(text, "utf8");

  if (opts.full || (total <= limit && bytes <= maxBytes)) {
    const needNewline = text.length > 0 && !text.endsWith("\n");
    return `${head}\n${text}${needNewline ? "\n" : ""}`;
  }

  const lines = splitLines(text);
  const tail0 = opts.tail ?? 25;
  const errCtx0 = opts.errContext ?? 5;

  let errIdx = -1;
  if (exitCode !== 0) errIdx = lines.findIndex((l) => ERR_RE.test(l));

  let tail = Math.min(tail0, limit);
  let haveErr = false;
  let errCount = 0;
  if (errIdx >= 0) {
    const errCtx = Math.min(errCtx0, limit);
    errCount = Math.min(errCtx, total - errIdx);
    haveErr = errCount > 0;
    if (limit - errCount < tail) tail = limit - errCount;
  }
  tail = Math.max(0, Math.min(tail, total));
  let tailStart = total - tail;
  if (haveErr && tailStart <= errIdx) {
    tail = Math.min(total - errIdx, limit);
    tailStart = total - tail;
    errCount = 0;
    haveErr = false;
  }

  const selected: number[] = [];
  if (haveErr) for (let i = errIdx; i < errIdx + errCount; i++) selected.push(i);
  for (let i = tailStart; i < total; i++) selected.push(i);

  const shownBytes = (): number => selected.reduce((n, i) => n + Buffer.byteLength(`${lines[i]}\n`, "utf8"), 0);
  while (selected.length > 1 && shownBytes() > maxBytes) selected.shift();

  const shown = selected.length;
  const elided = total - shown;
  const out: string[] = [head];

  if (elided <= 0) {
    for (const i of selected) out.push(lines[i]);
  } else if (shown === 0) {
    out.push(`… ${elided} lines elided …`);
  } else {
    let split = -1;
    for (let i = 1; i < selected.length; i++) {
      if (selected[i] !== selected[i - 1] + 1) {
        split = i;
        break;
      }
    }
    if (split < 0) {
      out.push(`… ${elided} lines elided …`);
      for (const i of selected) out.push(lines[i]);
    } else {
      for (let i = 0; i < split; i++) out.push(lines[selected[i]]);
      out.push(`… ${elided} lines elided …`);
      for (let i = split; i < selected.length; i++) out.push(lines[selected[i]]);
    }
  }

  const path = storeFullOutput(what, text);
  if (path) out.push(`full output: ${path} (${bytes} bytes, ${total} lines)`);
  return `${out.join("\n")}\n`;
}
