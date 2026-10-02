/**
 * `/roadmap` — the project's roadmap master, invoked directly from the composer.
 *
 * `/roadmap` prints the ranked open index; `search <regex>`, `ids`, `show <key>`, `stats`,
 * `check`, `render`, `next-id` and `done <key> --evidence "…"` work the same way.
 * `/roadmap 234` reads as `show 234` and `/roadmap --status closed` as `list --status closed`.
 * A pure shell-out to the ONE implementation, `tools/roadmap/roadmap`
 * (`docs/roadmap-format.md`): this extension owns no roadmap rule, only the
 * invocation, so the CLI stays the single source of truth.
 *
 * The result is appended to the transcript (no model turn, no agent tokens);
 * it does become part of session history, so the agent sees the same table.
 */
import type { ExtensionAPI } from "@oh-my-pi/pi-coding-agent";
import { join } from "node:path";

const CLI = "tools/roadmap/roadmap";

// The CLI's subcommands; anything else that is not a flag is read as `show <key>`.
const COMMANDS: Record<string, true> = {
  list: true,
  search: true,
  ids: true,
  show: true,
  done: true,
  check: true,
  render: true,
  "next-id": true,
  stats: true,
};

export default function roadmapExtension(pi: ExtensionAPI): void {
  pi.registerCommand("roadmap", {
    description:
      "Query the roadmap master: list | search <regex> | ids | show <key> | stats | check | render | next-id | done <key>",
    handler: async (args, ctx) => {
      // Bare `/roadmap` is the common case: the ranked open index.
      const argv = args.trim() ? args.trim().split(/\s+/) : ["list"];
      // `/roadmap --status closed` means the list; `/roadmap 234` means `show 234`.
      if (argv[0].startsWith("-")) argv.unshift("list");
      else if (COMMANDS[argv[0]] !== true) argv.unshift("show");
      const cli = join(ctx.cwd, CLI);

      let text: string;
      try {
        const res = await pi.exec(cli, argv, { cwd: ctx.cwd });
        const body = [res.stdout, res.stderr]
          .map((s) => (s ?? "").trim())
          .filter(Boolean)
          .join("\n");
        const notice =
          res.killed || res.code !== 0 ? `\n[exit ${res.killed ? "killed" : res.code}]` : "";
        text = `$ ${CLI} ${argv.join(" ")}\n\n${body || "(no output)"}${notice}`;
      } catch (err) {
        text = `$ ${CLI} ${argv.join(" ")}\n\nroadmap command failed: ${
          err instanceof Error ? err.message : String(err)
        }`;
      }

      pi.sendMessage(
        { customType: "roadmap", content: text, display: true, attribution: "user" },
        // Rendering only: never start a turn. While a run is live, queue it behind that run.
        ctx.isIdle() ? { triggerTurn: false } : { deliverAs: "followUp", triggerTurn: false },
      );
    },
  });
}
