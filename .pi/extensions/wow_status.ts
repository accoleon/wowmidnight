/**
 * `wow_status` - the repo's live status/drift snapshot in one call, for the pi coding agent.
 *
 * Runs the probe set `AGENTS.md` used to enumerate (compose ps, `work.sh status`/`check`, the live
 * binary's `--version`, `stack.sh list`/`live`, `dev-loop.sh --status`) and returns one labelled block.
 * Every probe is read-only and a failing one is reported, not thrown - a snapshot is an answer. ONE
 * implementation: `tools/status/status.sh` (`--quick` drops the slow bundle replay).
 *
 * This does not tail a log (use the `logs/` path the `live-drift` probe prints) and does not cover
 * build/deploy/DB/GM (`docs/operations.md`). Ported from `.omp/tools/wow_status.ts` (item 376).
 */
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { type Static, Type } from "typebox";

const CLI = "tools/status/status.sh";

const PARAMS = Type.Object({
  quick: Type.Optional(
    Type.Boolean({
      description: "drop the slow probe (`work.sh check`, which replays the ~5 MB bundle)",
    }),
  ),
  root: Type.Optional(Type.String({ description: "repo root (default: cwd)" })),
});

type Params = Static<typeof PARAMS>;

export default function wowStatusExtension(pi: ExtensionAPI): void {
  pi.registerTool({
    name: "wow_status",
    label: "WoW status",
    description:
      "The repo's live status/drift snapshot in one call (read-only). ONE implementation: " +
      "`tools/status/status.sh`. The labelled probes: `docker compose ps`; `framework/work.sh status` " +
      "(branch tip / bundle drift / upstream) and `check` (the bundle replays onto origin/master, dropped " +
      "by `quick:true`); the live `worldserver --version` (the commit that IS live); `./stack.sh list` " +
      "(slices + templates) and `./stack.sh live` (live drift + bots online); `./dev-loop.sh --status` " +
      "(builder + artifact state). Use it instead of re-typing the command list; the log tail it cannot " +
      "do and the full build/deploy/DB/GM set are `docs/operations.md`.",
    parameters: PARAMS,
    exposure: "deferred",

    async execute(_toolCallId, params: Params, signal, onUpdate, ctx) {
      const args: string[] = [];
      if (params.quick) args.push("--quick");
      const command = `status.sh${args.length ? " " + args.join(" ") : ""}`;
      onUpdate?.({
        content: [{ type: "text", text: command }],
        details: { phase: "probe", command },
      });

      const result = await pi.exec(CLI, args, { signal, cwd: params.root ? undefined : ctx.cwd });
      if (result.killed) throw new Error("wow_status was cancelled");
      const stdout = (result.stdout ?? "").trimEnd();
      const stderr = (result.stderr ?? "").trimEnd();
      if (result.code === 0) {
        return {
          content: [{ type: "text", text: stdout || "(no output)" }],
          details: { command, exitCode: result.code, stdout, stderr },
        };
      }
      throw new Error(stderr || stdout || `${command} failed (exit ${result.code})`);
    },
  });
}
