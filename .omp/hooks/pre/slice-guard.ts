import type { HookAPI } from "@oh-my-pi/pi-coding-agent/extensibility/hooks";
import { refusalText, sliceRule } from "../../../tools/hooks/slice-rules.ts";

/**
 * slice-guard - the omp adapter of `tools/hooks/slice-rules.ts` (item 698): the wow_slice `<engine>`
 * rules as refusals. omp marks a subagent session with `WOW_SUBAGENT=<agent>` (the same marker the pi
 * task tool and `tools/delegate/delegate` set), so only a wow_slice run is guarded; the main session
 * (marker unset) is never refused. The run's brief comes from env `WOW_ITEM`.
 */
export default function hook(pi: HookAPI): void {
  pi.on("tool_call", async (event) => {
    if (process.env.WOW_SUBAGENT !== "wow_slice" || event.toolName !== "bash") return;
    const cmd = String(event.input.command ?? "");
    if (!cmd) return;
    const r = sliceRule(cmd);
    if (r === undefined) return;
    return { block: true, reason: refusalText(r) };
  });
}
