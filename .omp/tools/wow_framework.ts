import type { CustomToolFactory } from "@oh-my-pi/pi-coding-agent";

import coresConcern, { OPS as CORES_OPS } from "./lib/framework/wow_update_third_party_cores.ts";
import integrationConcern, { OPS as INTEGRATION_OPS } from "./lib/framework/wow_integration.ts";
import promotionConcern, { OPS as PROMOTION_OPS } from "./lib/framework/wow_promotion.ts";
import pruneConcern, { OPS as PRUNE_OPS } from "./lib/framework/wow_prune_slices.ts";

/**
 * wow_framework - the ONE tool surface for the framework hand-off workflow.
 *
 * It replaces four tools that were one concern each (merged 2026-10-01): `wow_integration`,
 * `wow_promotion`, `wow_prune_slices` and `wow_update_third_party_cores`. Four descriptions became
 * one, and the affordance boundary the four shared - integration and promotion mutate the `bots`
 * branch / rebuild and re-stand the LIVE stack, and belong to the main session alone (`AGENTS.md`,
 * *Safety contract* #4) - now has one place to be stated instead of four.
 *
 * The implementations did NOT merge: each concern stays in its own module under `lib/framework/`
 * (one implementation per subsystem, the repo's own idiom), and this file is the adapter that gives
 * them a single name, one `op` vocabulary and one parameter object. Keeping the modules in
 * `lib/` - not in `tools/` - is what makes the merge real: a module in `tools/` is auto-discovered
 * as a tool and would keep its own entry in the catalogue (`omp://custom-tools.md`, *Discovery
 * locations*).
 *
 * `op` is `<concern>.<verb>` and is REQUIRED: the four tools each used to default to their own
 * read-only `report`, which a single tool cannot do without guessing a concern.
 */

/** The `execute` shape every concern module returns; `params` stay loose because the concerns have
 *  different parameter objects and each narrows what it reads. */
type ConcernTool = {
  execute: (
    toolCallId: string,
    params: Record<string, unknown>,
    onUpdate: unknown,
    ctx: unknown,
    signal: unknown,
  ) => unknown;
};

type Concern = { key: string; ops: readonly string[]; tool: CustomToolFactory };

/// The `<concern>.<verb>` vocabulary comes FROM each module (its exported `OPS`) - one source, so a
/// verb added to a module is reachable through this wrapper without a second edit (before this, the
/// list was declared here AND in each module's zod enum, and a module-only verb was unreachable).
const CONCERNS: Concern[] = [
  { key: "integration", ops: INTEGRATION_OPS, tool: integrationConcern },
  { key: "promotion", ops: PROMOTION_OPS, tool: promotionConcern },
  { key: "prune", ops: PRUNE_OPS, tool: pruneConcern },
  { key: "cores", ops: CORES_OPS, tool: coresConcern },
];

const factory: CustomToolFactory = (pi) => {
  const built = CONCERNS.map((c) => ({
    key: c.key,
    ops: c.ops,
    tool: (c.tool as CustomToolFactory)(pi) as ConcernTool,
  }));
  const ops = built.flatMap((b) => b.ops.map((o) => `${b.key}.${o}`));

  return {
    name: "wow_framework",
    label: "Framework workflow",
    description:
      "The framework hand-off workflow: one tool, `op=<concern>.<verb>`, four concerns. " +
      "`integration.report|check|integrate` - replay the finished `slice/*` branches onto `bots` and " +
      "re-export the framework bundle; `integration.integrate [branches…]` replays the ready branches " +
      "(or the named ones) through `./framework/work.sh integrate`. " +
      "`promotion.report|check|promote` - the pre-flight for rebuilding the image and re-standing the " +
      "LIVE stack; `promote` refuses on any failed check, then rebuilds and restarts it. " +
      "`prune.report|prune` - classify the `slice/*` branches whose work is already in `bots` (and " +
      "report the stacks nobody owns): a branch is prunable when every commit `git cherry -v bots " +
      "slice/<name>` marks `+` has its subject in `bots`' log; worktree/running-stack branches are " +
      "`cores.pull|status` - update the read-only third-party reference checkouts " +
      "(RoleplayCore, Voidspark, stefalwow, FoundryCoreRepack, azerothcore-wotlk, mod-playerbots); `core=` limits it to " +
      "one. " +
      "Integration and promotion mutate the live surface and belong to the MAIN session - a subagent " +
      "session gets a refusal and must hand work back with `yield` instead. Every gate is implemented " +
      "once, in `framework/lib/guards.mjs` (which `framework/work.sh` runs too), so the tool and the " +
      "CLI refuse exactly the same things; `diagnostics: true` prints the full scan behind a report. " +
      "See `framework/README.md` and `skill://wow-packaging`.",
    parameters: pi.zod.object({
      op: pi.zod
        .enum(ops as unknown as [string, ...string[]])
        .describe(
          "concern.verb - required. Integration: report | check | integrate. Promotion: report | " +
            "check | promote. Prune: report | prune. Cores: pull | status.",
        ),
      branches: pi.zod
        .array(pi.zod.string())
        .optional()
        .describe(
          "integration.integrate only: branch names to replay (`slice/<slice>` or `<slice>`), in order. Default: the ready ones - never every slice/*",
        ),
      diagnostics: pi.zod
        .boolean()
        .optional()
        .describe(
          "print the full scan (every stray line, every missing conf key with its read site, every migration finding, the commands run) instead of the concise report",
        ),
      core: pi.zod
        .string()
        .optional()
        .describe(
          "cores only: limit the update to one checkout - a name or part of one (RoleplayCore, Voidspark, stefalwow, FoundryCoreRepack, azerothcore-wotlk, mod-playerbots)",
        ),
    }),
    async execute(toolCallId, params, onUpdate, ctx, signal) {
      const [concern, verb] = String(params.op ?? "").split(".");
      const part = built.find((b) => b.key === concern);
      if (part === undefined || verb === undefined || !part.ops.includes(verb)) {
        return {
          error:
            `unknown op '${params.op}': expected <concern>.<verb>, one of ` +
            built.flatMap((b) => b.ops.map((o) => `${b.key}.${o}`)).join(", "),
        };
      }
      return part.tool.execute(toolCallId, { ...params, op: verb }, onUpdate, ctx, signal);
    },
  };
};

export default factory;
