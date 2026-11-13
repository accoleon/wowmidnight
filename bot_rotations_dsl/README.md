# `bot_rotations_dsl/` — the bot rotation strategies, as source

**This directory is the source of truth for what a bot casts.** One file per (strategy, spec) is one
`characters.bot_rotation_strategies` row: a small header of directives (the row's own columns: the
combat policy) and then the rotation as DSL rules. `sql` is the delivery mechanism, not the source —
the worldserver loads the compiled rows, and the compiler in `tools/rotation-dsl/` turns these files
into the SQL that adds or updates them.

The native rotations and Voidspark's APLs share the DSL; the committed `.dsl` is the source (the APL
importer reruns only when the Voidspark third-party core updates), and a tuning or refinement is a
`.dsl` edit compiled into SQL rows, not a C++ change unless a gate is missing.

## Layout

```
bot_rotations_dsl/
  <strategy>/                  # the `bot_rotation_strategies.name` - `native`, `voidspark`, ...
    <spec_id>_<slug>.dsl       # one row; `spec_id` 0 is that strategy's "any" row
  _shared/                     # shared blocks (rules only), never a strategy
    recovery.dsl               # out-of-combat recovery: Recuperate below 80 %
    ready.dsl                  # the default `ready` condition (one `ready` line); not an include
  _targeting/                  # target blocks: what the target layer engages (engage/rest/noop)
  _templates/                  # reference shapes a spec file is written from, never compiled
    tank.dsl                   # the tank rotation: section order, slots and condition rules
```

A line `include _shared/<name>.dsl` in a spec file splices that block's rules into the row at that
line (compile time - the SQL row carries them, preceded by a `# include ...` comment). Every native
and voidspark spec row includes `_shared/recovery.dsl` as its first rule; the `0_any` rows and the
rule-less demon hunter baseline do not, so a spec a strategy does not cover still plays nothing.
`_shared/ready.dsl` is the other kind of shared file: one `ready <condition>` line (the default
`ready_for_combat` condition) that the compiler reads directly into the `ready` column of every row
without its own `ready` line. `include` refuses it.
A shared-block edit changes every including row: recompile and ship them all.

The directory name and the file's `strategy` directive must agree, and the filename's leading number
must equal the `spec` directive — the compiler refuses a file that disagrees with its own name,
because the name is what a reviewer reads.

A strategy's `target <situation> <block>` header lines (in `native/0_any.dsl` for the defaults) map
the target layer's situations - `travelling`, `objective_area`, `grinding` - to the blocks in
`_targeting/`; a spec file may map its own. The rotation decides what a bot casts, the target block
whom it fights and when it rests.

## Everything else

The grammar, the header directives (one per row column), the derived spell ids, the pipeline from a
`.dsl` edit to an applied row, and adding a strategy or a spec are in
[`tools/rotation-dsl/README.md`](../tools/rotation-dsl/README.md); the agent rules are the
`wow-rotation-dsl` skill.
