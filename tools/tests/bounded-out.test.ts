/**
 * bounded-out.test.ts - bun test for tools/lib/bounded-out.ts, the TS twin of the bounded
 * model-facing output contract (roadmap item 384). Same vectors as tools/tests/bounded-out.sh;
 * offline, no docker, no model.
 *
 *   bun test ./tools/tests/bounded-out.test.ts
 */
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { test, expect, beforeAll, afterAll } from "bun:test";

import { boundedOut } from "../lib/bounded-out.ts";

const TMP = mkdtempSync(join(tmpdir(), "bounded-ts-"));
beforeAll(() => {
  process.env.CLAUDE_SCRATCHPAD = join(TMP, "scratch");
});
afterAll(() => rmSync(TMP, { recursive: true, force: true }));

const longText = Array.from({ length: 100 }, (_, i) => `line ${i + 1}`).join("\n") + "\n";
const failText =
  Array.from({ length: 20 }, (_, i) => `pre ${i + 1}`).join("\n") +
  "\nERROR: boom happened here\n" +
  Array.from({ length: 60 }, (_, i) => `post ${i + 1}`).join("\n") +
  "\n";
const pathOf = (out: string): string =>
  out.split("\n").find((l) => l.startsWith("full output: "))?.split(" ")[2] ?? "";

// --- 1. short output unchanged ---------------------------------------------
test("short output is unchanged, no path", () => {
  const out = boundedOut("short-ok", 0, "alpha\nbeta\n");
  expect(out).toBe("ok short-ok exit=0\nalpha\nbeta\n");
  expect(out).not.toContain("lines elided");
  expect(out).not.toContain("full output:");
});

// --- 2. long success: elision + readable full file --------------------------
test("long success keeps the tail and writes a readable full file", () => {
  const out = boundedOut("long-success", 0, longText);
  expect(out).toContain("ok long-success exit=0");
  expect(out).toContain("… 75 lines elided …");
  expect(out).toContain("line 100");
  expect(out.split("\n")).not.toContain("line 1");
  const p = pathOf(out);
  expect(existsSync(p)).toBe(true);
  expect(readFileSync(p, "utf8")).toBe(longText);
});

// --- 3. long failure, error in the middle -----------------------------------
test("long failure keeps the first error and the tail", () => {
  const out = boundedOut("long-failure", 7, failText);
  expect(out).toContain("fail long-failure exit=7");
  expect(out).toContain("ERROR: boom happened here");
  expect(out).toContain("post 60");
  expect(out.split("\n")).not.toContain("pre 1");
  expect(out).toContain("lines elided");
  const p = pathOf(out);
  expect(existsSync(p)).toBe(true);
  expect(readFileSync(p, "utf8")).toBe(failText);
});

// --- 4. --full disables bounding -------------------------------------------
test("--full prints everything with no marker and no path", () => {
  const out = boundedOut("full-run", 0, longText, { full: true });
  expect(out).toContain("ok full-run exit=0");
  expect(out).toContain("line 1");
  expect(out).toContain("line 100");
  expect(out).not.toContain("lines elided");
  expect(out).not.toContain("full output:");
});

// --- 5. --limit overrides the line bound ------------------------------------
test("--limit caps the evidence", () => {
  const out = boundedOut("limited", 0, longText, { limit: 6 });
  const evidence = out.split("\n").filter((l) => l && !l.includes("elided") && !l.startsWith("full output:"));
  expect(evidence.length).toBeLessThanOrEqual(7); // verdict + at most 6 evidence lines
});

// --- 6. stdout+stderr merged by the caller ---------------------------------
test("merged stdout+stderr both survive in the bounded view", () => {
  const out = boundedOut("merged", 0, "to-stdout\nto-stderr\n");
  expect(out).toContain("to-stdout");
  expect(out).toContain("to-stderr");
});

// --- 7. no writable directory: bounded, but no path -------------------------
test("no writable directory prints no path", () => {
  const blocked = join(TMP, "blocked");
  writeFileSync(blocked, "");
  const prev = { scratch: process.env.CLAUDE_SCRATCHPAD, xdg: process.env.XDG_RUNTIME_DIR };
  process.env.CLAUDE_SCRATCHPAD = blocked;
  process.env.XDG_RUNTIME_DIR = blocked;
  try {
    const out = boundedOut("no-dir", 1, failText);
    expect(out).toContain("lines elided");
    expect(out).not.toContain("full output:");
  } finally {
    if (prev.scratch === undefined) delete process.env.CLAUDE_SCRATCHPAD;
    else process.env.CLAUDE_SCRATCHPAD = prev.scratch;
    if (prev.xdg === undefined) delete process.env.XDG_RUNTIME_DIR;
    else process.env.XDG_RUNTIME_DIR = prev.xdg;
  }
});
