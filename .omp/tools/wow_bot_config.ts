/**
 * wow_bot_config - answer a `Bot.*` worldserver option from its home.
 *
 * The framework's keys live in ONE file, `configs/bots.d/bots.conf`, and each key's own comment block
 * in that file is the reference (description, default, behavior). This device reads that block back
 * (`show`), finds the C++ read sites (`where`), and searches - so a question about one option does not
 * start by reading the 98 KB conf or a hand-maintained duplicate of it. ONE implementation:
 * `tools/bot-config/wow-bot-config`.
 *
 * `where` greps the literal key under `trinitycore/src` because `ConfigMgr` is a string lookup; a key
 * the code reads but the conf omits floods `Missing name` once per read, which is the trap this answers.
 */

import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";

const CLI = "tools/bot-config/wow-bot-config";

const factory: CustomToolFactory = (pi) => ({
  name: "wow_bot_config",
  label: "WoW bot config",
  description:
    "A `Bot.*` worldserver option, from its home `configs/bots.d/bots.conf` (the keys moved out of " +
    "`worldserver.conf.dist` on 2026-09-30, item 303). ONE implementation: `tools/bot-config/wow-bot-config`. " +
    "Ops: `show <Key>` (the key's own comment block - description and default - plus its value line; a " +
    "key that shares a block, e.g. Bot.Test.Class under `Bot.Test.Race / .Class / .Gender`, still " +
    "returns it) · `where <Key>` (the C++ read sites under trinitycore/src, `grep -F` the literal key) · " +
    "`list` (every Key = value; `grep` a regex over the keys) · `search <pattern>` (the key name or its " +
    "comment block) · `files` (which of conf/.dist/src exist). Use this instead of reading the whole " +
    "conf: the comment block IS the reference, and a key the code reads but the conf omits floods " +
    "`Missing name …` once per read.",
  loadMode: "discoverable",
  parameters: pi.zod.object({
    command: pi.zod
      .enum(["show", "where", "list", "search", "files"])
      .describe(
        "show: one key's comment block + value · where: the C++ read sites · list: every Key = value · " +
          "search: keys whose name or block matches · files: the paths this CLI reads",
      ),
    key: pi.zod.string().optional().describe("show/where: the exact key (e.g. `Bot.AutoLogin.Max`)"),
    pattern: pi.zod.string().optional().describe("search: case-insensitive regex over key + comment block"),
    grep: pi.zod.string().optional().describe("list: only keys matching this regex"),
    json: pi.zod.boolean().optional().describe("machine-readable output"),
    root: pi.zod.string().optional().describe("repo root (default: cwd)"),
    conf: pi.zod.string().optional().describe("the conf to read (default: configs/bots.d/bots.conf)"),
  }),

  async execute(toolCallId, params, onUpdate, _ctx, signal) {
    const args: string[] = [params.command];
    if (params.json) args.push("--json");
    if (params.root) args.push("--root", params.root);
    if (params.conf) args.push("--conf", params.conf);
    if (params.command === "show" || params.command === "where") {
      if (!params.key) throw new Error(`wow_bot_config ${params.command}: \`key\` is required`);
      args.push(params.key);
    }
    if (params.command === "search") {
      if (!params.pattern) throw new Error("wow_bot_config search: `pattern` is required");
      args.push(params.pattern);
    }
    if (params.command === "list" && params.grep) args.push("--grep", params.grep);

    const command = `wow-bot-config ${args.join(" ")}`;
    onUpdate?.({
      content: [{ type: "text", text: command }],
      details: { phase: "query", command: params.command },
    });

    const result = await pi.exec(CLI, args, { signal, cwd: pi.cwd });
    if (result.killed) throw new Error("wow-bot-config was cancelled");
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

export default factory;
