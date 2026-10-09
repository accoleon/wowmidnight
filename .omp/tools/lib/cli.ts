import { existsSync } from "node:fs";
import { dirname, join } from "node:path";
import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";

import { boundedOut } from "../../../tools/lib/bounded-out.ts";

/**
 * cli.ts - the ONE root resolution and result shape every `.omp/tools/wow_*.ts` shim uses.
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
 * A shim never maps args or reprints a CLI's own summary: the model reads the CLI's `--help` /
 * `--ops` through the shim's description.
 */

export type ExecResult = { code?: number; stdout?: string; stderr?: string; killed?: boolean };
export type ExecApi = (
  file: string,
  argv: string[],
  options?: { cwd?: string; signal?: AbortSignal },
) => Promise<ExecResult>;

export type PiLike = {
  cwd: string;
  exec: ExecApi;
  // The harness zod, typed loosely: `cliTool` only builds one `args` array schema.
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  zod: any;
};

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

export async function runCli(pi: PiLike, file: string, argv: string[], signal?: AbortSignal): Promise<CliResult> {
  const root = findRepoRoot(pi.cwd) ?? pi.cwd;
  const r = await pi.exec(file, argv, { cwd: root, signal });
  const stdout = (r.stdout ?? "").trimEnd();
  const stderr = (r.stderr ?? "").trimEnd();
  const code = r.code ?? 0;
  const joined = stderr ? (stdout ? `${stdout}\n${stderr}` : stderr) : stdout;
  return { exitCode: code, stdout, stderr, output: joined, timedOut: isTimeoutCode(code), ok: code === 0 };
}

export type CliToolSpec = {
  name: string;
  label: string;
  /** The CLI this shim registers, e.g. `tools/roadmap/roadmap`. */
  cli: string;
  /** One paragraph: what the CLI answers and where its own vocabulary lives. */
  description: string;
  /** For an observer tool whose CLI takes a target prefix (e.g. `observe live ...`). */
  prepend?: string[];
  /** Only the tools that declared it keep it; the rest stay at the harness default. */
  loadMode?: "discoverable";
};

/**
 * Build a `CustomToolFactory` that forwards `args` verbatim to `spec.cli`, once, at the repo root.
 * `args` is the whole argv - subcommands first, flags after - so there is no op/arg table to rot.
 */
export function cliTool(spec: CliToolSpec): CustomToolFactory {
  const factory = (pi: PiLike) => {
    const root = findRepoRoot(pi.cwd) ?? pi.cwd;
    const argsSchema = pi.zod
      .array(pi.zod.string())
      .optional()
      .describe(
        `argv for \`${spec.cli}\` - the subcommand first, then its flags, one array element per token. ` +
          `Run \`${spec.cli} --help\` for the full vocabulary and the exit codes.`,
      );
    return {
      name: spec.name,
      label: spec.label,
      description: spec.description,
      ...(spec.loadMode ? { loadMode: spec.loadMode } : {}),
      parameters: pi.zod.object({ args: argsSchema }),
      async execute(_id: string, params: { args?: string[] }, _onUpdate: unknown, _ctx: unknown, signal?: AbortSignal) {
        const argv = [...(spec.prepend ?? []), ...(params.args ?? [])];
        const r = await runCli({ cwd: root, exec: pi.exec, zod: pi.zod }, spec.cli, argv, signal);
        // The bounded contract (roadmap item 384): the human text keeps the verdict, the first
        // error and the tail; `details.output` stays the full, authoritative text.
        const shown = r.output ? boundedOut(spec.cli, r.exitCode, r.output) : "";
        return {
          content: [{ type: "text", text: shown || `(no output; exit ${r.exitCode})` }],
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
    };
  };
  return factory as unknown as CustomToolFactory;
}
