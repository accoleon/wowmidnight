/**
 * cli.ts - the ONE repo-root resolver and result shape every `.pi/extensions/wow_*.ts` shim uses.
 *
 * The CLIs are the tooling surface (`CLAUDE.md`): each `wow_*` device is only a registration shim
 * over one of them, so the vocabulary, the help and the exit codes have exactly one author - the
 * CLI. This module owns the two things a shim must not re-invent:
 *
 *   * **the repo root**, resolved once from the nearest ancestor holding BOTH `client.sh` and
 *     `stack.sh`. The session's cwd may be a slice tree (`stacks/active/<n>/tree`, four levels
 *     under the root) where `./client.sh` does not exist; discovery and execution must agree on the
 *     same root or `wow_client` discovers a table and then fails to run (`ENOENT`).
 *   * **the result mapping**: the CLI's stdout+stderr, `isError` for a non-zero exit, and
 *     `timedOut` true iff the exit code is 124 (GNU `timeout`) or 137 (SIGKILL after `timeout -k`).
 *
 * This is the pi counterpart of `.omp/tools/lib/cli.ts` (item 383). It is a separate module because
 * the omp `cliTool` builds an omp `CustomToolFactory` (`pi.zod`), while a pi extension registers a
 * `ToolDefinition` with typebox through `pi.registerTool` - the registration shapes cannot be
 * shared, only the two harness-neutral helpers above. A shim never maps args or reprints a CLI's own
 * summary: the model reads the CLI's `--help` / `--ops` through the shim's description.
 */
import { existsSync } from "node:fs";
import { dirname, join } from "node:path";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

import { boundedOut } from "../../../tools/lib/bounded-out.ts";

export type ExecResult = { code?: number; stdout?: string; stderr?: string; killed?: boolean };
export type ExecApi = (
  file: string,
  argv: string[],
  options?: { cwd?: string; signal?: AbortSignal },
) => Promise<ExecResult>;

/** A directory that holds both `client.sh` and `stack.sh` is a repo root (main checkout or worktree). */
export function findRepoRoot(start: string, maxUp = 12): string | undefined {
  let dir = start;
  for (let i = 0; i <= maxUp; i++) {
    if (existsSync(join(dir, "client.sh")) && existsSync(join(dir, "stack.sh"))) return dir;
    const parent = dirname(dir);
    if (parent === dir) break;
    dir = parent;
  }
  return undefined;
}

/** GNU `timeout` exits 124; `timeout -k` SIGKILLs after the grace, which is 128 + 9. */
export function isTimeoutCode(code: number | undefined): boolean {
  return code === 124 || code === 137;
}

export type CliResult = {
  exitCode: number;
  stdout: string;
  stderr: string;
  output: string;
  timedOut: boolean;
  ok: boolean;
};

export async function runCli(
  exec: ExecApi,
  file: string,
  argv: string[],
  start: string,
  signal?: AbortSignal,
): Promise<CliResult> {
  const root = findRepoRoot(start) ?? start;
  const r = await exec(file, argv, { cwd: root, signal });
  const stdout = (r.stdout ?? "").trimEnd();
  const stderr = (r.stderr ?? "").trimEnd();
  const code = r.code ?? 0;
  const joined = stderr ? (stdout ? `${stdout}\n${stderr}` : stderr) : stdout;
  return { exitCode: code, stdout, stderr, output: joined, timedOut: isTimeoutCode(code), ok: code === 0 };
}

export type PiCliSpec = {
  name: string;
  label: string;
  /** The CLI this shim registers, e.g. `./stack.sh` or `tools/observe/observe`. */
  cli: string;
  /** One paragraph: what the CLI answers and where its own vocabulary lives. */
  description: string;
  /** For a shim whose CLI takes a target/op prefix (e.g. `observe live ...`). */
  prepend?: string[];
  /** Only the tools that declared it keep it; the rest stay at the harness default. */
  exposure?: "direct" | "deferred" | "model-only";
  /** Optional guard run before the CLI: throw to refuse the call (e.g. the live-console boundary). */
  before?: (argv: string[]) => void | Promise<void>;
};

/**
 * Register a pi tool that forwards `args` verbatim to `spec.cli`, once, at the repo root. `args` is
 * the whole argv - subcommands first, flags after - so there is no op/arg table to rot.
 */
export function registerCliTool(pi: ExtensionAPI, spec: PiCliSpec): void {
  pi.registerTool({
    name: spec.name,
    label: spec.label,
    description: spec.description,
    exposure: spec.exposure ?? "deferred",
    parameters: Type.Object({
      args: Type.Optional(
        Type.Array(Type.String(), {
          description:
            `argv for \`${spec.cli}\` - the subcommand first, then its flags, one array element per token. ` +
            `Run \`${spec.cli} --help\` for the full vocabulary and the exit codes.`,
        }),
      ),
    }),
    async execute(_toolCallId, params: { args?: string[] }, signal, _onUpdate, ctx) {
      const argv = [...(spec.prepend ?? []), ...(params.args ?? [])];
      if (spec.before) await spec.before(argv);
      const r = await runCli(
        (file, argv, options) => pi.exec(file, argv, options),
        spec.cli,
        argv,
        ctx.cwd,
        signal,
      );
      // The bounded contract (roadmap item 384): the human text keeps the verdict, the first error
      // and the tail; `details.output` stays the full, authoritative text.
      const shown = r.output ? boundedOut(spec.cli, r.exitCode, r.output) : "";
      return {
        content: [{ type: "text" as const, text: shown || `(no output; exit ${r.exitCode})` }],
        details: {
          command: `${spec.cli} ${argv.join(" ")}`.trim(),
          exitCode: r.exitCode,
          ok: r.ok,
          timedOut: r.timedOut,
          output: r.output,
        },
        isError: !r.ok,
      };
    },
  });
}
