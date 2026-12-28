/**
 * hygiene-signal - the ONE parser of `framework/work.sh hygiene` output into the lines a human must
 * act on (null = nothing to say). Used by `tools/hooks/session-sweep.sh` (Claude Code); run
 * directly it filters stdin.
 */

/**
 * The scan's own two signals, from the text `work.sh hygiene` prints - nothing else is a reason to speak.
 * `null` means "nothing to say", which is the answer for a clean set, a held-only set, and any output the
 * scan did not actually produce (a failed spawn, a moved format - fail quiet, never guess).
 */
export function hygieneSignal(text: string): string | null {
  // The scan failed closed (item 398): `work.sh hygiene` says so on a single `slices : unknown (...)`
  // line and exits nonzero. That is a signal a human must see, not a moved format - fail loud here.
  const unknown = /^slices\s*:\s*unknown\b.*$/m.exec(text)?.[0];
  if (unknown) return unknown;
  const slices = /^slices\s*:\s*\d+\s*\((\d+) ready, (\d+) stale, /.exec(text);
  if (!slices) return null;
  const ready = Number(slices[1]);
  const stale = Number(slices[2]);
  if (ready === 0 && stale === 0) return null;
  // The `attention:` line names what a person has to decide; every other stale branch (nothing un-landed, a
  // finished item's, or one the merge queue holds) is left to the tools.
  const onlyCopy = Number(/;\s*(\d+) stale branch\(es\) hold un-landed commits/.exec(text)?.[1] ?? 0);
  const lines: string[] = [];
  const attention = /^attention: .*$/m.exec(text)?.[0];
  if (attention) lines.push(attention);
  const prunable = stale - onlyCopy;
  if (prunable > 0)
    lines.push(
      `${prunable} stale branch(es) need no decision - the tools clear them (\`prune\`, or the merge queue for a queued one)`,
    );
  return lines.length ? lines.join("\n") : null;
}


if (import.meta.main) {
  const signal = hygieneSignal(await Bun.stdin.text());
  if (signal !== null) process.stdout.write(`${signal}\n`);
}
