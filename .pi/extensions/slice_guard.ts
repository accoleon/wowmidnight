/**
 * `slice_guard` - the pi adapter of `tools/hooks/slice-rules.ts` (item 698): the wow_slice `<engine>`
 * rules as refusals.
 *
 * Interception: pi's extension API fires a `tool_call` event before EVERY tool call - built-in and
 * custom - and a handler returning `{ block: true, reason }` stops it (`ExtensionAPI.on("tool_call")`,
 * `ToolCallEventResult` in `@earendil-works/pi-coding-agent/dist/core/extensions/types.d.ts`;
 * `BashToolCallEvent` has `toolName: "bash"`, `input.command`). So `bash` IS guardable, alongside the
 * `wow_stack` (`input.args` = stack.sh argv) and `wow_client` (`input.slice/op/args`) tool shims.
 * Identity is `subagentName()` (`WOW_SUBAGENT`, lib/subagent_guard.ts); an unset marker is the main
 * session and is never refused.
 */
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

import { refusalText, sliceRule, sliceToolRule } from "../../tools/hooks/slice-rules.ts";
import { subagentName } from "./lib/subagent_guard.ts";

export default function sliceGuardExtension(pi: ExtensionAPI): void {
  pi.on("tool_call", async (event) => {
    if (subagentName() !== "wow_slice") return undefined;
    const input = (event.input ?? {}) as Record<string, unknown>;
    const r =
      event.toolName === "bash"
        ? sliceRule(String(input.command ?? ""))
        : sliceToolRule(event.toolName, input);
    return r === undefined ? undefined : { block: true, reason: refusalText(r) };
  });
}
