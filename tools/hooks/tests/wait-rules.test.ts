/**
 * Bun tests of `wait-rules.ts`: loops that wait on a process pattern matching their own shell.
 * Run: `bun test ./tools/hooks/tests`.
 */
import { describe, expect, test } from "bun:test";

import { decide } from "../claude-pretooluse.ts";
import { selfMatchingWaitRefusal } from "../wait-rules.ts";

const REFUSED: string[] = [
  `until [ -z "$(pgrep -f 'git commit -q -m stack: one Claude' | head -1)" ] && grep -q done /tmp/c.log ; do sleep 10; done`,
  "while pgrep -f 'build-trinitycore' >/dev/null; do sleep 30; done",
  "while pgrep -af worldserver; do sleep 5; done; echo ok",
  "until ! pgrep --full check.sh 2>/dev/null\ndo\n  sleep 5\ndone",
  "while pkill -0 -f dev-loop.sh; do sleep 5; done",
  "while ps aux | grep 'check.sh' | grep -v grep; do sleep 5; done",
  "until ! ps -ef | grep -q cmake; do sleep 5; done",
  "until [ `ps aux | grep -c ninja` -le 1 ]; do sleep 5; done",
  "while true; do pgrep -f ninja >/dev/null || break; sleep 5; done",
  "while :; do if ! pgrep -f ninja; then break; fi; sleep 5; done",
  `while true; do [ -z "$(pgrep -f ninja)" ] && exit 0; sleep 5; done`,
  "cd /tmp && while pgrep -u me -f ninja; do sleep 5; done",
  `bash -c "while pgrep -f ninja; do sleep 5; done"`,
  "bash <<'EOF'\nwhile pgrep -f ninja; do sleep 5; done\nEOF",
  // the bracket form does not help when the plain text is elsewhere on the same command line
  "while pgrep -f '[g]it commit'; do sleep 5; done; echo 'git commit finished'",
  `P=ninja; while pgrep -f "$P"; do sleep 5; done`,
];

const ALLOWED: string[] = [
  "pgrep -f ninja",
  "pgrep -af 'git commit' | head -3; ps aux | grep worldserver",
  "for p in $(pgrep -f ninja); do echo $p; done",
  "pgrep -f ninja | while read p; do echo $p; done",
  "while pgrep -x ninja >/dev/null; do sleep 5; done",
  "tail --pid=1234 -f /dev/null",
  "while kill -0 1234 2>/dev/null; do sleep 5; done",
  "while ps -p 1234 | grep -q ninja; do sleep 5; done",
  "until ! pgrep -f '[g]it commit'; do sleep 5; done",
  "while ps aux | grep -q '[c]heck.sh'; do sleep 5; done",
  "timeout 600 bash -c 'while pgrep -f ninja; do sleep 5; done'",
  "timeout 600 bash <<'EOF'\nwhile pgrep -f ninja; do sleep 5; done\nEOF",
  "for i in $(seq 60); do pgrep -f ninja >/dev/null || break; sleep 5; done",
  "while sleep 5; do pgrep -af ninja; done",
  "until grep -q done /tmp/log; do sleep 5; done; pgrep -f ninja",
  "echo 'while pgrep -f ninja; do sleep 5; done'",
  `git commit -m "until pgrep -f ninja; do sleep 1; done never ends"`,
  `git commit -m "$(cat <<'EOF'\nwhile pgrep -f ninja; do sleep 5; done\nEOF\n)"`,
  "cat > /tmp/w.sh <<'EOF'\nwhile pgrep -f ninja; do sleep 5; done\nEOF",
  "# while pgrep -f ninja; do sleep 5; done\ntrue",
];

describe("wait guard", () => {
  test.each(REFUSED)("refuses %s", (command) => {
    expect(selfMatchingWaitRefusal(command)).toContain("tail --pid=PID -f /dev/null");
  });

  test.each(ALLOWED)("allows %s", (command) => {
    expect(selfMatchingWaitRefusal(command)).toBeUndefined();
  });

  test("the hook refuses it for a main session and a subagent", () => {
    for (const who of [{}, { agent_id: "a1", agent_type: "wow_tooling" }]) {
      const d = decide({ ...who, cwd: process.cwd(), tool_name: "Bash", tool_input: { command: REFUSED[0] } }, process.cwd());
      expect(d && "deny" in d ? d.deny : "").toStartWith("wait-guard:");
    }
  });
});
