/**
 * guards.ts - the shared subprocess bridge to `framework/lib/guards.mjs`.
 *
 * The four concern adapters under `lib/framework/` all reach the ONE gate implementation through the
 * same call: `bun framework/lib/guards.mjs <args> --json`, then parse the verdict. Integration,
 * promotion and prune each carried their own copy of that helper (exec, trim stdout/stderr, shape the
 * "printed nothing" / "cannot parse" error) - this is the one copy. The per-concern payload TYPES stay
 * in their own modules, because each concern narrows only the fields it reads; `GuardsRun<P>` is
 * generic over it.
 *
 * Plain ESM with no omp imports beyond the factory type: the guards module is invoked as a subprocess
 * (bun, 2026-10-01 - it was node) rather than imported, so there is one implementation, two consumers,
 * and no module-resolution coupling to this sandbox.
 */

import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";

/// The harness handle a tool factory receives; `pi.exec` is the only field this module uses.
type Pi = Parameters<CustomToolFactory>[0];

export const GUARDS = "framework/lib/guards.mjs";
export const BUN = "bun";

export type GuardsRun<P = unknown> = {
  code: number;
  payload: P | null;
  raw: string;
  err: string;
  error: string | null;
};

/** Run `guards.mjs <args> --json` and parse the verdict. A missing/empty stdout is an error, never a
 *  silent pass (AGENTS.md: a check that cannot run must not look like one that passed). */
export async function runGuards<P = unknown>(
  pi: Pi,
  args: string[],
  signal?: AbortSignal,
): Promise<GuardsRun<P>> {
  const r = await pi.exec(BUN, [GUARDS, ...args, "--json"], { cwd: pi.cwd, signal });
  const raw = (r.stdout ?? "").trim();
  const err = (r.stderr ?? "").trim();
  if (!raw)
    return {
      code: r.code,
      payload: null,
      raw,
      err,
      error:
        err ||
        `${BUN} ${GUARDS} ${args.join(" ")} printed nothing (exit ${r.code}) - is bun installed and on PATH? (curl -fsSL https://bun.sh/install | bash)`,
    };
  try {
    return { code: r.code, payload: JSON.parse(raw) as P, raw, err, error: null };
  } catch (e) {
    return { code: r.code, payload: null, raw, err, error: `cannot parse the guards module's JSON output: ${e}` };
  }
}
