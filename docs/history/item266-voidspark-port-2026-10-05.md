# Item 266 — the Voidspark family port: engine surface, publish, live

Closed 2026-10-05. The item was the residual of the family port: after the 2026-10-04 mapper pass
1 of 39 spec tables was published, 302 rules in 38 specs refused, and each refusing spec was
blocked by *new engine surface* or by a value helper reached through a branch. The user's call
(2026-09-30, answer 4 — *"add whatever the family demands"*) put that surface in this item; the
acceptance was the load-only run against the live stack plus the per-class run inside the slice
(answer 11).

## What shipped

| half | revision | content |
|---|---|---|
| engine | `bots cf9de8234b` | the DSL's engine surface: **51 gates**, pointer-gate targets, the `party_members` set, `noop` / `cancel_cast` actions |
| engine fix | `bots a62c949621` | build: forward-declare `Expr` for `Action::TargetExpr`; cast the `lowest_hp_on_map` member |
| engine fix | `bots ad3c9b5721` | `role` / `is_casting` answered on a **`party_members` element** — a *member's* cast, not the bot's; the element-field collision the `BotRotationDsl.h` field table exists to prevent |
| mapper | root `0731fbb` | `--publish` writes the whole family: **39 spec files + the spec-0 `0_any.dsl` fallback, 1163 rules**, into `bot_rotations_dsl/voidspark/`; all-or-nothing — every file validates before any is written |
| guard | root `d1eab7a` | `dsl_vocab.ELEMENT_FIELDS` + `dslcheck`'s cross-check against the engine's own table, so a name the mapper reads off a set cannot drift from the C++ silently |
| data | `bots 9b4b77dcb8` | `2026_10_05_01_characters_voidspark_family_rows.sql` — 40 `bot_rotation_strategies` rows (39 specs + the spec-0 policy row) |

The declared value vocabulary (`aplmap.VALUE_HELPERS`, `DISPEL_WALKS`, `("derived", name)`) closed
the 157 value-helper-through-a-branch rules without a caller split; the derived-spell token covers
13 picked abilities the engine resolves per bot. Mechanism and per-class counts:
`tools/voidspark-compiler/README.md` §"Item 266".

## Verified

**Load (the acceptance's live half).** Same revision, two stacks, the same line:

```
Bot rotation manager loaded 2 strategy(ies), 91 spec ladder(s), 1672 step(s), 13 class default(s);
91 DSL ladder(s) of 1761 rule(s) and 0 refused
```

* live, promoted to `bots 9b4b77dcb8c2` — `logs/worldserver/Bots.log:306` (`default strategy 'native'`);
* slice `vs266cov`, cut from the same revision — same line, `default strategy 'voidspark'`.

The line is written to **`Bots.log`**, not `Server.log` (the first read of the live stack missed it
for that reason). Promotion: image rebuilt at `9b4b77dcb8c2`, live re-stood, **23 bots online**,
both `2026_10_05_01_characters_voidspark_family_rows.sql` and
`2026_10_04_01_characters_bot_instance_route.sql` in the live `characters.updates` table.

**Per class (the acceptance's run half).** `vs266cov` brought up one character per class — 13 of 13,
level 70 — authoring the three the roster lacked (shaman, warlock, druid) the way the earlier slice
authored its evoker and death knight. Within the first minutes, 11 classes had cast through a
`voidspark` ladder:

| class | character | casts | notes |
|---|---|---|---|
| Warrior | Kuthbert | 59 | |
| Paladin | Hadrian | 17 | |
| Hunter | Quiver | 0 | cast in the previous slice's run (`slice/vs266data`) |
| Rogue | Shank | 1 | `derived shadowstep -> 394932` |
| Priest | Morlune | 18 | |
| Death Knight | Mordan | 0 | cast in the previous slice's run |
| Shaman | Nurh | 1 | `derived bloodlust -> 32182`; the **new** `party_members` element field |
| Mage | Everard | 71 | |
| Warlock | Korvus / Vexa | 78 | `derived corruption -> 172`, `soulstone -> 231811`, `immolate -> 193541` |
| Monk | Nolen | 26 | |
| Druid | Thessa | 3 | |
| Demon Hunter | Havoctest | 0 | `derived blade_dance -> 320402` resolved; the ladder is running |
| Evoker | Kaelis | 13 | |

0 ladders refused at load, in every stack measured.

## Residue, recorded separately

The family's **pointer-selection** residue (248 calls / 99 rules where the action re-picks an id the
predicate already chose) is **item 344**, from the family-wide audit — not a refusal, a fidelity gap
in the emitted action.

## Sources

* `tools/voidspark-compiler/README.md` — the mapper, the declared vocabulary, the per-class counts.
* `bot_rotations_dsl/voidspark/**` — 40 committed files (the source of truth from the first publish on).
* `local://voidspark266-undeclared-names.txt` — the vocabulary hand-off from the mapper to the engine.
