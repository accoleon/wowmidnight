/** Bun tests of the reader guard (`../reader-rules.ts`). Run: `bun test ./tools/hooks/tests`. */
import { afterAll, describe, expect, test } from "bun:test";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { decide } from "../claude-pretooluse.ts";

const ROOT = "/repo/main";
const SLICE = `${ROOT}/stacks/active/i1/tree/docs/evidence/i1-x/readers`;
const RUNTIME = "/repo/main-runtime/evidence/i1-x";
const JOB = "/home/u/.claude/jobs/abc/tmp";
const DIRS = [SLICE, RUNTIME, JOB];

const LOADER = `import importlib.machinery, importlib.util
W = '/repo/main/'
l = importlib.machinery.SourceFileLoader('mc', W + 'tools/mplus-compare/mplus-compare')
`;
const BOTH = `import sqlite3
db = sqlite3.connect('/x/ev.sqlite')
db.execute('select t from event_row')
cache = '/repo/main-runtime/cache/warcraftlogs'
`;

type Call = { tool_name: string; tool_input: Record<string, unknown> };
function denied(call: Call, root = ROOT, agent: Record<string, string> = {}): boolean {
  const d = decide({ cwd: root, ...call, ...agent }, root);
  return d !== undefined && "deny" in d && d.deny.startsWith("reader-guard:");
}
const write = (file_path: string, content: string): Call => ({ tool_name: "Write", tool_input: { file_path, content } });
const bash = (command: string): Call => ({ tool_name: "Bash", tool_input: { command } });
const heredoc = (path: string, body: string): Call => bash(`cat > ${path} <<'EOF'\n${body}EOF`);

describe("refused", () => {
  for (const dir of DIRS)
    for (const [name, content] of [["a loader", LOADER], ["both sides", BOTH]] as const)
      test(`${name} by Write and by heredoc in ${dir}`, () => {
        expect(denied(write(`${dir}/r.py`, content))).toBe(true);
        expect(denied(heredoc(`${dir}/r.py`, content))).toBe(true);
      });

  test("every session: a subagent too, and a root that is a worktree", () => {
    expect(denied(write(`${JOB}/r.py`, LOADER), ROOT, { agent_type: "wow_slice", agent_id: "a1" })).toBe(true);
    const wt = `${ROOT}/.claude/worktrees/w`;
    expect(denied(write(`${wt}/docs/evidence/i1/readers/r.py`, LOADER), wt)).toBe(true);
  });

  test("the other ways a script loads it", () => {
    for (const body of [
      "import sys\nsys.path[:0] = ['/repo/main/tools/mplus-compare']\nimport align\n",
      "for p in ('lib', 'mplus-compare'): sys.path.insert(0, '/repo/main/tools/' + p)\nimport timeline\n",
      "P = '/repo/main/tools/mplus-compare/mplus-compare'\nl = SourceFileLoader(\n    'mc',\n    P)\n",
      "def lt(n, p):\n    l = importlib.machinery.SourceFileLoader(n, p)\nmpc = lt('mplus_compare', '/repo/main/tools/mplus-compare/mplus-compare')\n",
      "mpc = m.load_tool('mplus_compare', m.COMPARE)\n",
    ])
      expect(denied(write(`${JOB}/r.py`, body))).toBe(true);
    expect(denied(write(`${JOB}/r.sh`, "PYTHONPATH=/repo/main/tools/mplus-compare python3 x.py\n"))).toBe(true);
    expect(denied(write(`${JOB}/r.ts`, 'import x from "../../tools/mplus-compare/x";\n'))).toBe(true);
    expect(denied(write(`${JOB}/reader`, `#!/usr/bin/env python3\n${BOTH}`))).toBe(true);
  });

  test("the other ways Bash writes one", () => {
    for (const command of [
      `cat <<'EOF' > ${JOB}/r.py\n${LOADER}EOF`,
      `cat <<EOF | tee ${JOB}/r.py\n${LOADER}EOF`,
      `tee -a ${JOB}/r.py >/dev/null <<'EOF'\n${LOADER}EOF`,
      `cd ${JOB} && cat > r.py <<'EOF'\n${LOADER}EOF`,
      `D=${JOB}\nmkdir -p $D\ncat > "$D/r.py" <<'EOF'\n${LOADER}EOF`,
      `cat > ${JOB}/a.txt <<'A'\nit's\nA\ncat > ${JOB}/r.py <<'B'\n${BOTH}B`,
      `bash <<'OUT'\ncat > ${JOB}/r.py <<'EOF'\n${LOADER}EOF\nOUT`,
      `echo "import sys; sys.path.insert(0, 'tools/mplus-compare'); import align" > ${JOB}/r.py`,
    ])
      expect(denied(bash(command))).toBe(true);
  });

  test("the text names the commands and the way to add a term", () => {
    const d = decide({ cwd: ROOT, ...write(`${JOB}/r.py`, LOADER) }, ROOT);
    if (!d || !("deny" in d)) throw new Error("expected a deny");
    for (const part of ["align --on <creature entry>", "timeline", "abilities", "--help", "wow_tooling", "report"]) expect(d.deny).toContain(part);
  });
});

describe("passes", () => {
  const dir = mkdtempSync(join(tmpdir(), "reader-rules-"));
  afterAll(() => rmSync(dir, { recursive: true, force: true }));

  const CLI = `#!/bin/sh
W=/repo/main
C=$W/tools/mplus-compare/mplus-compare
$W/tools/mplus-compare/mplus-compare align --ref 1 --ours /e/bots-events.sqlite.zst --on 245855
$C timeline --ours /e/x.sqlite.zst
`;
  const CLI_PY = `import subprocess, sys
sys.path.insert(0, '/repo/main/tools/lib')
CLI = '/repo/main/tools/mplus-compare/mplus-compare'
subprocess.run([CLI, 'accept', '--ref', '1'])
# the loader of mplus-compare: sys.path '/tools/mplus-compare'
subprocess.run(['/repo/main/tools/mplus-compare/mplus-compare', 'align'])
`;

  test("running the CLI, also from a wave script", () => {
    expect(denied(write(`${JOB}/wave.sh`, CLI))).toBe(false);
    expect(denied(heredoc(`${JOB}/wave.sh`, CLI))).toBe(false);
    expect(denied(write(`${JOB}/wave.py`, CLI_PY))).toBe(false);
    expect(denied(bash("tools/mplus-compare/mplus-compare align --on 245855 > /tmp/out.sh"))).toBe(false);
  });

  test("one side only", () => {
    for (const body of [
      "db.execute('select t from event_row join member_aura')\n",
      "import wcl\nw = wcl.GuardedWcl('/r/cache/warcraftlogs')\ndamage_done = 1\n",
    ])
      expect(denied(write(`${JOB}/r.py`, body))).toBe(false);
  });

  test("Markdown and data files", () => {
    expect(denied(write(`${SLICE}/README.md`, LOADER + BOTH))).toBe(false);
    expect(denied(write(`${SLICE}/x.json`, BOTH))).toBe(false);
    expect(denied(heredoc(`${SLICE}/notes.md`, `\`\`\`\ncat > r.py\n${BOTH}`))).toBe(false);
  });

  test("an existing file: Edit, Write and a redirect into it", () => {
    const file = join(dir, "r.py");
    writeFileSync(file, "x\n");
    expect(denied({ tool_name: "Edit", tool_input: { file_path: file, old_string: "x", new_string: LOADER } })).toBe(false);
    expect(denied(write(file, LOADER))).toBe(false);
    expect(denied(heredoc(file, LOADER))).toBe(false);
  });

  test("tools/ and dev-tools/ of the root and its worktrees", () => {
    for (const path of [
      `${ROOT}/tools/mplus-compare/new.py`,
      `${ROOT}/dev-tools/x/new.py`,
      `${ROOT}/.claude/worktrees/w/tools/x/tests/test_new.py`,
    ]) {
      expect(denied(write(path, LOADER + BOTH))).toBe(false);
      expect(denied(heredoc(path, LOADER))).toBe(false);
    }
    expect(denied(heredoc("tools/x/new.py", LOADER))).toBe(false);
    expect(denied(heredoc("$ROOT/tools/x/new.py", LOADER))).toBe(false);
  });

  test("inline python without a script file", () => {
    expect(denied(bash(`python3 - <<'EOF'\n${LOADER}EOF`))).toBe(false);
    expect(denied(bash(`python3 - <<'EOF' > /tmp/out.txt\n${BOTH}EOF`))).toBe(false);
  });
});
