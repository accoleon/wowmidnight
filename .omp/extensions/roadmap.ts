/**
 * `/roadmap` — the project's roadmap master, invoked directly from the composer.
 *
 * `/roadmap` prints the open index by priority; `search <regex>`, `ids`, `show <num>`, `stats`,
 * `check`, `next-id` and `done <key> --evidence "…"` work the same way.
 * `/roadmap 234` reads as `show 234` and `/roadmap --status closed` as `list --status closed`.
 * A pure shell-out to the ONE implementation, `tools/roadmap/roadmap`
 * (`docs/roadmap-format.md`): this extension owns no roadmap rule, only the
 * invocation, so the CLI stays the single source of truth.
 *
 * The result is appended to the transcript (no model turn) so it stays scrollable and copyable —
 * but a `custom_message` also reaches the provider, and the roadmap is exactly what the model
 * should fetch item-by-item on demand (`wow_roadmap show <id>`) rather than carry whole. So a
 * `context` handler strips this extension's own messages from every request: the transcript keeps
 * the table, the model never sees it, and `/roadmap` costs zero model tokens.
 */
import type { ExtensionAPI } from "@oh-my-pi/pi-coding-agent";
import { join } from "node:path";

const CLI = "tools/roadmap/roadmap";

// The `customType` this extension sends and the one the `context` handler recognises.
const ROADMAP_CUSTOM_TYPE = "roadmap";

// The message fields this extension cares about; the real context type is the runtime's union.
interface ContextMessage {
  role?: string;
  customType?: string;
}

// The CLI's subcommands; anything else that is not a flag is read as `show <key>`.
const COMMANDS: Record<string, true> = {
  list: true,
  search: true,
  ids: true,
  show: true,
  add: true,
  done: true,
  record: true,
  import: true,
  dump: true,
  check: true,
  "next-id": true,
  stats: true,
  vocab: true,
  "setup-git": true,
};

export default function roadmapExtension(pi: ExtensionAPI): void {
  // `/roadmap` output is the human's view, never the model's context. `sendMessage` puts the table
  // in the transcript (wanted: scrollable, copyable, persisted) but a `custom_message` also enters
  // LLM context (not wanted), so drop this extension's own messages from every provider request.
  // The model reads the index on demand through the `wow_roadmap` device (`show <id>`) instead.
  //
  // The removal is IN PLACE and returns the SAME array: the extension runner reconciles a returned
  // `messages` array positionally against its pre-handler copy, and only an identity-preserving
  // return keeps that bookkeeping correct (a `.filter()` would shift every later index). The event's
  // `messages` is already a scratch clone of session history, so mutating it touches nothing.
  pi.on("context", (event) => {
    const messages = event.messages as ContextMessage[];
    let removed = false;
    for (let i = messages.length - 1; i >= 0; i--) {
      if (messages[i]?.role === "custom" && messages[i]?.customType === ROADMAP_CUSTOM_TYPE) {
        messages.splice(i, 1);
        removed = true;
      }
    }
    return removed ? { messages: event.messages } : undefined;
  });

  pi.registerCommand("roadmap", {
    description:
      "Query the roadmap master (a tool-only SQLite database): list | search <regex> | ids | show <num> | " +
      "stats | vocab | check | next-id | dump | add | done <num> | record <num> [--priority N --depends-on N …]",
    handler: async (args, ctx) => {
      // Bare `/roadmap` is the common case: the open index by priority.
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
        { customType: ROADMAP_CUSTOM_TYPE, content: text, display: true, attribution: "user" },
        // Display only: never start a turn. While a run is live, queue it behind that run.
        ctx.isIdle() ? { triggerTurn: false } : { deliverAs: "followUp", triggerTurn: false },
      );
    },
  });
}
