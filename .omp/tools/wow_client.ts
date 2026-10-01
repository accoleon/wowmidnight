import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";

/**
 * wow_client - drive a slice's headless game client (docs/dev-stacks.md -> Client slice).
 *
 * A thin, structured wrapper over ./client.sh, so an agent (or a subagent) can exercise the client
 * side of a bug - the LFG ready popup's role line is the motivating one - without learning the
 * docker/ssh/xdotool incantations or pasting log noise into the conversation.
 *
 * Screenshots and recordings come back as *paths*: `read` them to actually see the screen (the read
 * tool renders images), and `read` a `.mp4` for a bare preview grid plus metadata.
 */
const factory: CustomToolFactory = (pi) => ({
  name: "wow_client",
  label: "WoW client",
  description:
    "Drive a slice stack's headless WoW client. Ops: status | up | down | restart | launch | " +
    "enter-world | shot | record | " +
    "key | type | click | geometry | logs | addon | display | vnc | exec. `launch` starts the launcher (auto-login " +
    "from login.txt) and waits until the client holds the world socket (~20 s); `enter-world` presses " +
    "Return and waits for characters.online; `geometry` reports whether the game window is undecorated " +
    "and exactly $CLIENT_RESOLUTION at 0,0 (the `shot`/`record`/`click` verbs refuse with a non-zero " +
    "exit when it is not, since a decorated or mis-sized window skews every coordinate - `--force` " +
    "proceeds and prints the skew). Each backend is asked for the proof it actually has: X11 has no " +
    "window manager, and sway reports its own frame as `border none` plus a content box that fills " +
    "the container with no decoration box (its tree has no `decorations` key at all; the geometry is the " +
    "proof, not `current_border_width`, which sway leaves at 2 while drawing nothing), with a missing " +
    "`GxWindowedResolution` - written only by a *windowed* " +
    "client - excused while the surface *is* the output at 0,0, which is what `etc/sway/config.headless` " +
    "pins. So `geometry` passes on a real full-output client area in **every** display mode, `sway` " +
    "included, with no `--force`; `shot` returns a PNG path (read it to see the screen); " +
    "`addon dump` prints the in-game test addon's JSON (drawn popup text vs queued roles); " +
    "`display visible` lets a human watch and drive the same screen over VNC. The slice must have been " +
    "created with `./stack.sh new <name> --with-client` (./stack.sh list shows the CLIENT column).",
  parameters: pi.zod.object({
    slice: pi.zod.string().describe("slice name, as in `./stack.sh list`"),
    op: pi.zod
      .enum(["status", "up", "down", "restart", "launch", "enter-world", "shot", "record", "geometry", "key", "type", "click", "logs", "addon", "display", "vnc", "exec"])
      .describe("which client.sh op to run"),
    args: pi.zod
      .array(pi.zod.string())
      .optional()
      .describe("extra arguments for that op, e.g. ['--name','lfg-open'] or ['install'] or ['--grep','LFG']"),
    wait: pi.zod
      .number()
      .optional()
      .describe("launch/enter-world: seconds to wait for readiness (client.sh defaults: 150 / 90)"),
  }),

  async execute(toolCallId, params, _onUpdate, _ctx, signal) {
    const argv = [params.slice, params.op];
    if (params.wait != null && (params.op === "launch" || params.op === "enter-world")) {
      argv.push("--wait", String(params.wait));
    }
    for (const a of params.args ?? []) argv.push(a);

    const run = await pi.exec("./client.sh", argv, { cwd: pi.cwd, signal });
    const output = `${run.stdout ?? ""}${run.stderr ?? ""}`.trim();
    const ok = run.code === 0;

    // Bound what enters the conversation: the ops that print a lot (logs/addon dump) can be asked to
    // be terse, and the full text is still in the tool result details for anything that needs it.
    const shown = output.length > 4000 ? `${output.slice(0, 4000)}\n…(truncated; see details.output)` : output;
    return {
      content: [{ type: "text", text: shown || `(no output; exit ${run.code})` }],
      details: {
        slice: params.slice,
        op: params.op,
        exitCode: run.code,
        ok,
        hint: ok
          ? params.op === "shot"
            ? "the first line is the PNG path - read it to see the screen"
            : params.op === "addon"
              ? "the dump path is printed last; read it as JSON"
              : undefined
          : "non-zero exit: read the output above (client.sh names the failing evidence)",
        output,
      },
      isError: !ok,
    };
  },
});

export default factory;
