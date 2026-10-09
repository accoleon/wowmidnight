/**
 * hygiene-signal - the ONE parser of `framework/work.sh hygiene` output into the lines a human must
 * act on (null = nothing to say). Shared by `.omp/hooks/pre/slice-hygiene.ts` and
 * `tools/hooks/session-sweep.sh` (Claude Code); run directly it filters stdin.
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
  // A stale branch with nothing un-landed is a ref leftover `prune` CLEARS (its verdict is
  // `missing.length ? keep : prune`, and `missing` filters `git cherry`'s `+` subjects - for a stale
  // branch those are its own commits only, since the lineage rows are `-`). The only-copy class is the
  // one `prune` refuses and the one the report's `attention:` line names, so the two need different
  // remedies - "prune keeps them" was true of one and false of the other.
  const onlyCopy = Number(/;\s*(\d+) stale branch\(es\) hold un-landed commits/.exec(text)?.[1] ?? 0);
  const lines: string[] = [];
  const attention = /^attention: .*$/m.exec(text)?.[0];
  if (attention) lines.push(attention);
  const prunable = stale - onlyCopy;
  if (prunable > 0)
    lines.push(
      `${prunable} stale branch(es) carry nothing un-landed - \`prune\` clears those (nothing is lost; they are ref leftovers, not a deadlock)`,
    );
  return lines.length ? lines.join("\n") : null;
}


if (import.meta.main) {
  const signal = hygieneSignal(await Bun.stdin.text());
  if (signal !== null) process.stdout.write(`${signal}\n`);
}
