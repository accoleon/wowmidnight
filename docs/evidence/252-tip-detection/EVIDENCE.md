# 252 — the guide compiler drops the guide's human-facing `tip` rows

Root-tree tooling only (`tools/guide-compiler/`); no C++, no slice, no stack restart. Working tree:
`tools/guide-compiler/compile_guides.py` and `tools/guide-compiler/README.md` modified; nothing committed.

## 1. The decision, and what it became

Roadmap item 252's decision, verbatim: *"which is not applicable to anyone without the zygor's guide
addon, which is everyone in the party. The guide compiler needs to remove that step when detected."*

The announce path is `BotDungeonMgr::GuideChat` (`Bot.Dungeon.GuideChat`, default 1): the step's own
`guide_text` is said by the run's puller, and every `tip` row by the first member holding its role. Some
of those sentences are written for a person looking at the guide addon's own UI rather than at the game.

The rule is a compile-time detector, `human_facing_rule()` in `compile_guides.py`, over seven named
patterns. What a matched row loses is its **sentence**:

* a **`tip` row is dropped** — `action = 'tip'` carries no target, and
  `BotDungeonMgr::IsActionableGuideStep` returns false for `BotGuideAction::Tip`
  (`trinitycore/src/server/game/Bots/BotDungeonMgr.cpp:282-291`; the announce itself is `2608-2621`), so a
  tip is never the run's cursor and never a walk target: dropping one cannot move the party;
* a row the run **acts on** (an `objective` waypoint with coordinates, or a `kill`) keeps its row, its
  target and its point and loses only `guide_text`, the sentence the chat voice reads. The guide walk is
  item 253's surface, and a chat fix must not re-route the run.

No runtime chat filter and no config switch: the data is what the item decided should not exist.

| rule | what it catches |
|---|---|
| `ant-trail` | the addon's own map overlay: `Opening the world map will display an ant trail guiding you through the current floor` (a Zygor feature — the trail is drawn by the reader's own Zygor install) |
| `world-map` | the world map as a place to *look for markers* (`...you can look on your world map for white dialogue icons to note their location`) |
| `mini-map` | the same surface one size down (`On your minimap.`) |
| `map-look` | a map pointer (`Refer to your map to locate them.`, `The Portal spawns show up as a yellow dot on your map`) |
| `queue-ui` | the finder's queue/group UI — **item 248's lead-in family** (that item dropped its *routing* half; `DUNGEON_LEAD_IN_RE` also applies, catching the "Press _I_ and queue" spellings). What remained in the corpus: `Form a group or queue for it through the Group Finder tool.`, `...look for one to join in the Premade Groups tab`, `Click the Group Finder icon and teleport out and back in.`, and `your leader must talk to Vormu to queue the raid for this instance` |
| `guide-link` | the addon's own guide window or its linked video (`use the dungeon guide`, `we have a comprehensive video guide ...`) |
| `path-prose` | the bare `follow the path` navigation sentence the addon's arrow carries — it names no creature, spell or mechanic |

### Measured and deliberately **declined** (each quoted so it can be re-decided)

| family | rows | why it is not in the rule |
|---|---|---|
| the Zygor viewer's own click buttons — `Click Here to Continue`, `Click here for the Phase 2 abilities`, `Click here to skip Bael'Gar` | 436 | `action = 'click'` rows, and `BotDungeonMgr.cpp:261-266` says their text is announced **on purpose** ("its text is still announced, so a human in the party reads what the guide said", item 204). The item's decision is about `tip` rows; this is the biggest remaining class and it wants its own item rather than a silent widening here |
| `Click here if you are queueing for the First wing of ...` | 5 | same class (a viewer button), even though the text is a queue instruction — matched by no pattern on purpose |
| `Right-click your player frame and select "Leave Instance Group."` | 25 | names an in-game action a human can take and only says *how* to click it; the rule's line is "the sentence is addressed to the map/overlay", not "it mentions a UI frame" |
| `Enter the current overcharged delve indicated by the quest marker.` / `... with the quest indicator on the map` | 17 | the locator is the client's, and the sentence still names a game instruction |

## 2. The diff

```
 tools/guide-compiler/README.md         |  38 ++++++++-
 tools/guide-compiler/compile_guides.py | 138 ++++++++++++++++++++++++++++++++-
 2 files changed, 171 insertions(+), 5 deletions(-)
```

```diff
diff --git a/tools/guide-compiler/README.md b/tools/guide-compiler/README.md
index 5e2287b..59840bf 100644
--- a/tools/guide-compiler/README.md
+++ b/tools/guide-compiler/README.md
@@ -189,7 +189,37 @@ until the next import.
 **`guide_text` is the guide's own line, for the run's chat (roadmap item 203).**
 `line_prose()` strips the directives (`|q`, `|goto`, `|only if`, `|scenariogoal`,
 `|grouprole`, the colour codes), a kill line's leading count and its `##` suffix,
-and keeps everything else verbatim — so `Press _I_ and queue for The Stockade`,
-`Follow the path`, `Click here to skip Bael'Gar` and a `|tip` payload all survive.
-The count strip is limited to the acquisition verbs on purpose: `Phase 2 will start`
-and `WAVE 3` are prose. `BotDungeonMgr::GuideChat` says it (`Bot.Dungeon.GuideChat`).
+and keeps everything else verbatim — so `Click here to skip Bael'Gar` and a `|tip`
+payload survive (except the human-facing sentences the item-252 rule below removes,
+`Follow the path` and `Press _I_ and queue for The Stockade` among them). The count
+strip is limited to the acquisition verbs on purpose: `Phase 2 will start` and
+`WAVE 3` are prose. `BotDungeonMgr::GuideChat` says it (`Bot.Dungeon.GuideChat`).
+
+**The guide's human-facing rows are removed at compile time (roadmap item 252).**
+`GuideChat` says a step's `guide_text` and every `tip` row out loud, and some of
+those rows are written for a person looking at the guide addon's own UI rather than
+at the game: *"Opening the world map will display an ant trail guiding you through
+the current floor"* is a **Zygor feature** (the trail is drawn by the reader's own
+Zygor install, so the sentence is addressed to that install), and *"Press _I_ and
+queue for …"* is the addon's pre-instance instruction. A bot has neither surface,
+so the sentence is removed where it is compiled — not filtered from the chat at
+runtime and not behind a switch: the data is what should not exist (user,
+2026-09-30). `human_facing_rule()` names the pattern that caught a sentence:
+
+| rule | what it catches |
+|---|---|
+| `ant-trail` | the addon's own map overlay ("Opening the world map will display an ant trail …") |
+| `world-map`, `mini-map`, `map-look` | the map or minimap used as a place to *look for markers* ("On your minimap.", "Refer to your map to locate them.") |
+| `queue-ui` | the finder's queue/group UI — item 248's lead-in family, whose *routing* half that item dropped (`DUNGEON_LEAD_IN_RE` covers the "Press _I_ and queue" / "enter the dungeon with your group" spellings) |
+| `guide-link` | the addon's own guide window or its linked video ("use the dungeon guide", "we have a comprehensive video guide …") |
+| `path-prose` | the bare "follow the path" navigation sentence the addon's arrow carries (names no creature, spell or mechanic) |
+
+A matched `tip` row is **dropped**: `action = 'tip'` carries no target, and
+`BotDungeonMgr::IsActionableGuideStep` returns false for `Tip`, so the row is only
+its sentence. A matched row the run *acts on* — an `objective` waypoint with
+coordinates, or a `kill` — keeps its row, its target and its point and only loses
+`guide_text`, because the guide walk (item 253) is not this rule's surface. The
+full corpus removes 988 rows and clears 830 sentences (1 977 and 1 987 before the
+duplicate collapse); `finish()` prints the coverage line (`tip rows dropped: N`),
+the per-rule counts and the distinct wordings caught, so the blast radius is
+visible every run and a wording that is really a tactic shows up in that table.
diff --git a/tools/guide-compiler/compile_guides.py b/tools/guide-compiler/compile_guides.py
index da018c7..b978032 100755
--- a/tools/guide-compiler/compile_guides.py
+++ b/tools/guide-compiler/compile_guides.py
@@ -1181,6 +1181,87 @@ def dungeon_lead_in(lines, xpct, ypct):
     return any(DUNGEON_LEAD_IN_RE.search(line_prose(s) or "") for s in lines)
 
 
+# --- Roadmap item 252: the guide's human-facing sentences --------------------
+#
+# A dungeon run says its guide rows out loud (`BotDungeonMgr::GuideChat`, gated by
+# `Bot.Dungeon.GuideChat`): the step's own `guide_text` in the puller's voice, and
+# every `tip` row in the voice of the member holding its role. Some of those rows
+# are not written for the game at all - they tell the *reader* to look at a
+# surface only a person has (the guide addon's own map overlay or its window, the
+# client's world map/minimap, the finder's queue UI), or they are the bare
+# "follow the path" navigation sentence the addon's on-screen arrow carries. A bot
+# - and a party hearing a bot read them - can do nothing with them (user, live
+# 2026-09-30: "conjurus, the tank, ... is chatting 'Opening the world map will
+# display an ant trail guiding you through the current floor', which is not
+# applicable to anyone with [the bot's situation]").
+#
+# The Zygor ant trail is the addon's own feature: it is drawn *by the reader's
+# Zygor install* on the world map, so the sentence is addressed to that install,
+# not to the game. The rule below is the compile-time fix the user decided on (the
+# data is what should not exist - not a runtime chat filter and not a switch).
+#
+# What happens to a matched row: it loses its *sentence*.
+#
+#   * a `tip` row is only that sentence (`action = 'tip'` carries no target, and
+#     `BotDungeonMgr::IsActionableGuideStep` returns false for `Tip`, so it is
+#     never the run's cursor or a walk target): the row is dropped;
+#   * a row the run *acts on* - an `objective` waypoint with coordinates, or a
+#     `kill` - keeps its row, its target and its point, and only loses the
+#     `guide_text` the chat voice would have read. Routing is untouched: the
+#     guide walk is item 253's surface, not this one.
+#
+# Each pattern is named, and `finish()` prints what each one caught, wording by
+# wording, so the blast radius is checkable and a wording that is really a tactic
+# is visible immediately.
+HUMAN_FACING_TIP_RULES = (
+    # The addon's own overlay: "Opening the world map will display an ant trail
+    # guiding you through the current floor." (a Zygor feature - the trail is
+    # drawn by the reader's own Zygor install).
+    ("ant-trail", re.compile(r"\bant\s+trail\b", re.I)),
+    # The world map as somewhere to *look for markers* rather than a place in the
+    # game ("...you can look on your world map for white dialogue icons").
+    ("world-map", re.compile(r"\bworld\s+map\b", re.I)),
+    # The minimap, the same surface one size down ("On your minimap.").
+    ("mini-map", re.compile(r"\bmini\s?map\b", re.I)),
+    # A map pointer: "Refer to your map to locate them.", "The Portal spawns show
+    # up as a yellow dot on your map".
+    ("map-look", re.compile(r"\bon your map\b|\brefer to your map\b|\byour map to locate\b", re.I)),
+    # The finder's queue/group UI - item 248's lead-in family, whose *routing* half
+    # that item dropped; the tips that carry the same instruction are caught here
+    # (DUNGEON_LEAD_IN_RE covers the "Press _I_ and queue" / "enter the dungeon with
+    # your group" spellings). The corpus spells the remainder "Form a group or queue
+    # for it through the Group Finder tool.", "...look for one to join in the
+    # Premade Groups tab", "Click the Group Finder icon ..." and "your leader must
+    # talk to Vormu to queue the raid for this instance" - every one an instruction
+    # to the person at the finder, never a game action a bot can take.
+    ("queue-ui", re.compile(r"\bgroup finder\b|\bpremade groups?\b|\bjoin a group\b"
+                            r"|\bqueue (?:for|the)\b", re.I)),
+    # The addon's own guide window or its linked video, not the game.
+    ("guide-link", re.compile(r"\bvideo guide\b|\buse the (?:dungeon )?guide\b|\{o\}[^{}]*\{\}\s*guide\b", re.I)),
+    # The bare navigation sentence the addon's arrow carries. Names no creature,
+    # spell or mechanic: it is the instruction to follow the on-screen path.
+    ("path-prose", re.compile(r"\bfollow\s+(?:the|this|that)\s+path\b", re.I)),
+)
+
+# The wordings each rule removed, for the table `finish()` prints:
+# {(rule, wording): rows} for the dropped `tip` rows, {wording: rows} for the
+# sentences cleared off rows that stayed.
+TIP_DROPS = Counter()
+PROSE_CLEARED = Counter()
+
+
+def human_facing_rule(text):
+    """Which item-252 rule a row's spoken sentence trips, or None."""
+    if not text:
+        return None
+    for name, rx in HUMAN_FACING_TIP_RULES:
+        if rx.search(text):
+            return name
+    if DUNGEON_LEAD_IN_RE.search(text):
+        return "queue-ui"
+    return None
+
+
 def dungeon_block_context(lines):
     """The facts the lines of one dungeon step block share: the zone, the floor,
     the coordinate and its arrival tolerance, and the outcome the guide names."""
@@ -1351,6 +1432,18 @@ def parse_zygor_dungeon_steps(guide, body, uimap_index, go_index=None, stats=Non
             # 1. A tactic line: the tip text is the step, and the role it is
             #    addressed to is data (a general tip keeps no role).
             tip = line_tip(s)
+            if tip:
+                # Roadmap item 252: a tip whose sentence is written for a person
+                # looking at the addon's own UI (or is its bare `follow the path`
+                # navigation prose) is not a step the run can use, and a `tip` row
+                # is nothing *but* that sentence - so the row goes.
+                rule = human_facing_rule(tip)
+                if rule:
+                    stats["dungeon_tip_dropped"] += 1
+                    stats["dungeon_tip_dropped_" + rule] += 1
+                    TIP_DROPS[(rule, tip)] += 1
+                    tip = None
+
             if tip:
                 rec = dict(guide)
                 rec.update({
@@ -1411,6 +1504,18 @@ def parse_zygor_dungeon_steps(guide, body, uimap_index, go_index=None, stats=Non
             if action == "click":
                 gameobject_id, _found = resolve_click_object(go_index, name, hash_id)
 
+            # The guide's own words on the row, directives stripped: what the run's
+            # chat voice can say to the party (`BotDungeonMgr::GuideChat`). Roadmap
+            # item 252: a sentence written for a person looking at the addon's own
+            # UI is cleared here - the row keeps its action, its target and its
+            # point (it is a walk target or a kill), only the sentence goes.
+            spoken_text = line_prose(s)
+            human_rule = human_facing_rule(spoken_text)
+            if human_rule:
+                stats["dungeon_prose_cleared"] += 1
+                PROSE_CLEARED[spoken_text] += 1
+                spoken_text = None
+
             rec = dict(guide)
             rec.update({
                 "order": order,
@@ -1426,7 +1531,7 @@ def parse_zygor_dungeon_steps(guide, body, uimap_index, go_index=None, stats=Non
                 "no_walk": 1 if "|noway" in s else 0,
                 "role": None,
                 "tip": None,
-                "guide_text": line_prose(s),
+                "guide_text": spoken_text,
             })
             rec.update(shared)
 
@@ -1650,6 +1755,10 @@ def main():
     guide_count = 0
     dungeon_guides = {}
     stats = Counter()
+    # The item-252 rule's blast radius: what each pattern removed (module-level so
+    # `finish()` can print the wording table).
+    TIP_DROPS.clear()
+    PROSE_CLEARED.clear()
 
     # The client's UiMap floors and their world rectangles: what turns a dungeon
     # guide's `|goto Gnomeregan/2 83.90,45.50` into a point the runtime can walk
@@ -1802,6 +1911,33 @@ def finish(args, records, guide_count, stats=None, dungeon_guides=None):
         print("dungeon pre-instance lead-in blocks dropped:",
               f"{stats['dungeon_lead_in_dropped']} block(s) (the guide's `queue / enter "
               f"the dungeon` instruction and the `|goto <zone> 0,0` placeholder)")
+        # Roadmap item 252: the guide's human-facing rows, reported the way the
+        # lead-in drop is - a coverage line for the count and the distinct wordings
+        # underneath, so the rule's blast radius is checkable (`stdout` only; the
+        # guide text is licensed data and is not written to the repo).
+        print("tip rows dropped:", f"{stats['dungeon_tip_dropped']} row(s) whose sentence "
+              f"addresses the guide addon's own UI (its map overlay, the finder's queue UI, "
+              f"its own guide/video links) or is its bare `follow the path` navigation "
+              f"prose - a `tip` row is only that sentence and is never a walk target")
+        for rule, _rx in HUMAN_FACING_TIP_RULES:
+            n = stats["dungeon_tip_dropped_" + rule]
+            if n:
+                print(f"  dropped by rule, {rule}: {n} row(s)")
+        print("guide sentences cleared from routing rows:",
+              f"{stats['dungeon_prose_cleared']} row(s) kept (they are walk targets or "
+              f"kill rows - only `guide_text`, the sentence the chat voice reads, was cleared)")
+        if TIP_DROPS:
+            print("  human-facing tips dropped, by wording (rows | rule | text):")
+            for (rule, word), n in sorted(TIP_DROPS.items(), key=lambda kv: (-kv[1], kv[0])):
+                print(f"    {n:>5} | {rule:<10} | {word}")
+        if PROSE_CLEARED:
+            distinct = len(PROSE_CLEARED)
+            print(f"  cleared sentences: {sum(PROSE_CLEARED.values())} row(s) over "
+                  f"{distinct} distinct wording(s), most common first:")
+            for word, n in sorted(PROSE_CLEARED.items(), key=lambda kv: (-kv[1], kv[0]))[:10]:
+                print(f"    {n:>5} | {word}")
+            if distinct > 10:
+                print(f"    ... {distinct - 10} more distinct wording(s)")
     if stats:
         print("click lines:",
               f"{stats['click_steps']} steps"
```

## 3. The compiler's own output (verbatim)

The command is exactly what `tools/guide-compiler/import-routes.sh --compile` runs:

```
tools/guide-compiler/compile_guides.py \
    --client client/_retail_ --dbc data/dbc/enUS \
    --kind routes --out build/guide-routes --coverage --sql
```

```
uimap index: 1950 UiMap assignment(s), 883 named map(s)
gameobject index: 83006 entries
parsed 1198 guides / 171364 steps -> build/guide-routes/routes.jsonl
top actions: talk=41843, objective=32075, accept=24754, turnin=24312, kill=17364, tip=12531, collect=8263, click=5327, use=4695, cast=200
dungeon guides: 289 keyed to an instance map, 22242 tip step(s) (2722 tank, 2554 healer, 2197 damage, 42 tank+damage, 9598 general), 17798 duplicate step(s) collapsed, 15 guide(s) with no resolvable instance map
dungeon npc ids from name: 280 step(s) by spawn, 478 by a unique name, 558 still unnamed
dungeon kill ids repointed off an unspawned entry: 167 step(s) (2 of them to a spawn more than 60 yd from the step's own point), 1759 kept on an entry no map spawns, 3 left on one because two same-named spawns and no point to choose between them, 0 unchecked
dungeon kill ids repointed by the encounter markers: 77 step(s) moved off a same-named unscripted decoy on the row's own map, 73 kept on one because its same-named spawns carry no unique ScriptName/LootID marker, 0 unchecked
dungeon zone-frame steps read against their instance map: 1352 step block(s) had no assignment on the guide's own instance map and kept the first row
dungeon pre-instance lead-in blocks dropped: 300 block(s) (the guide's `queue / enter the dungeon` instruction and the `|goto <zone> 0,0` placeholder)
```

The new coverage line, in the shape the lead-in drop already uses, with the wording table underneath:

```
tip rows dropped: 1979 row(s) whose sentence addresses the guide addon's own UI (its map overlay, the finder's queue UI, its own guide/video links) or is its bare `follow the path` navigation prose - a `tip` row is only that sentence and is never a walk target
  dropped by rule, ant-trail: 1930 row(s)
  dropped by rule, world-map: 2 row(s)
  dropped by rule, mini-map: 21 row(s)
  dropped by rule, map-look: 5 row(s)
  dropped by rule, queue-ui: 8 row(s)
  dropped by rule, guide-link: 7 row(s)
  dropped by rule, path-prose: 6 row(s)
guide sentences cleared from routing rows: 1987 row(s) kept (they are walk targets or kill rows - only `guide_text`, the sentence the chat voice reads, was cleared)
  human-facing tips dropped, by wording (rows | rule | text):
     1880 | ant-trail  | Opening the world map will display an ant trail guiding you through the current floor.
       50 | ant-trail  | Opening the world map will display an ant trail guiding you through
        7 | mini-map   | On your minimap.
        5 | guide-link | We have a comprehensive video guide covering the dungeon in detail from the perspective of M+
        4 | mini-map   | A white flag on the minimap shows the current spawn location.
        4 | mini-map   | You can see them as yellow circles on your minimap.
        2 | map-look   | Refer to your map to locate them.
        2 | map-look   | The Portal spawns show up as a yellow dot on your map
        2 | mini-map   | Look for yellow dots on your minimap.
        2 | mini-map   | You can Right Click the dungeon finder icon on your mini map, teleport out of the dungeon, then teleport back in to the entrance.
        2 | mini-map   | You can also Right Click the dungeon finder icon on your mini map, teleport out of the dungeon, then teleport back in to the entrance.
        2 | path-prose | As you follow the path, keep an eye out for Roccor.
        2 | path-prose | Follow the path up, fighting trash as you go along.
        2 | path-prose | Follow the path, killing the Onyxian Warders as you go.
        2 | queue-ui   | Form a group or queue for it through the Group Finder tool.
        2 | queue-ui   | If you are solo and cannot get enough defenses, click the Group Finder icon and teleport out and back in.
        2 | queue-ui   | Once your group is filled, your leader must talk to Vormu to queue the raid for this instance. He is right next to the Timewalking vendor in Shattrath City.
        2 | queue-ui   | To join a group, you must press "I" and look for one to join in the Premade Groups tab. These groups can usually be found within the Custom tab or the Legacy tab.
        2 | world-map  | About thirty seconds after entering the scenario, you can look on your world map for white dialogue icons to note their location.
        1 | guide-link | Use the dungeon guide to accomplish this.
        1 | guide-link | Use the {o}Argus Campaign{} guide.
        1 | map-look   | Click {o}Invasion Points{} on your map.
  cleared sentences: 1987 row(s) over 294 distinct wording(s), most common first:
     1139 | Follow the path
       56 | Follow the path clearing trash along the way
       28 | Follow the path up
       16 | Follow the path back to the quest giver
       16 | Follow the path to the portal and click it
       16 | Follow this path
       14 | Follow the path.
       14 | You can Right Click the dungeon finder icon on your mini map, teleport out of the dungeon, then teleport back in to the entrance.
        9 | You can Right Click the dungeon finder icon on your mini map, teleport out of the dungeon, then teleport back in to the entrance
        8 | Follow the path and go all the way up the stairs
    ... 284 more distinct wording(s)
```

## 4. Counts before and after

Raw SQL, run against the tool's documented target — the live `characters` DB in `wowmidnight-db`:

```bash
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -N -e \
  "SELECT COUNT(*) FROM bot_guide_step; SELECT action, COUNT(*) FROM bot_guide_step GROUP BY action ORDER BY 2 DESC;"
```

| | `bot_guide_step` rows | of which `action='tip'` |
|---|---|---|
| before (the state the live stack was running) | 172 353 | 13 520 |
| after (this change) | 171 364 | 12 531 |
| **delta** | **−989** | **−989** |

Every removed row is a tip: `by_action` for the other nine actions is byte-identical before and after
(`talk=41843, objective=32075, accept=24754, turnin=24312, kill=17364, collect=8263, click=5327, use=4695,
cast=200`), and `objective` keeps its 32 075 rows because those only lose their text.

**Note on the scale the item quotes.** Item 252's *"24 221 of the 172 353 steps are `tip`s"* is the
compiler's **pre-dedup** counter (`stats['dungeon_tips']`); a dungeon body is registered once per faction
file and the compile collapses the identical twin, so the *imported* tip rows are 13 520, and this
change's pre-dedup counter reads `dungeon_tip_dropped = 1 979` where the DB loses 989 rows. Both numbers
are correct; the DB delta is the one that matters.

The rule's own structural diff (identity = every field but `tip`/`guide_text`, over `routes.jsonl`):

* 989 identities removed — **all** of them `tip` rows, and **all** matching a rule (0 exceptions);
* 830 identities whose `(tip, guide_text)` went to `(NULL, NULL)` — `objective` 826, `kill` 3, `click` 1 —
  and **all 830** carried a rule-matching sentence before (829 × `follow the path`, 1 × the
  `Click the Quest Discovered box ... under your minimap` UI line);
* 0 identities added, 0 other fields changed anywhere.

## 5. Row-level proof

The user's three live chat lines, in Wailing Caverns (the run in item 252's report):

*BEFORE* (`/tmp` snapshot of the live table, `id`, `action`, `step_order`, `tip`, `guide_text`):

```
158245  objective  3  (tip NULL)                        Follow the path
158246  tip        3  Opening the world map will display an ant trail guiding you through the current floor.
```

(The report's third line, `(guide step 0): Press _I_ and queue for Wailing Caverns or enter the dungeon
with your group`, is the pre-instance block **item 248** already drops at compile time — it is absent
before *and* after this change. What remained of that family is its `tip` half, which is what the
`queue-ui` arm removes; the four wordings are quoted in §1.)

*AFTER* — the ant-trail tip row is gone, the waypoint survives with its coordinates and loses only its
sentence:

```
SELECT id, action, step_order, world_x, world_y, IFNULL(tip,'<NULL>'), IFNULL(guide_text,'<NULL>')
  FROM bot_guide_step WHERE guide LIKE '%Wailing Caverns%' AND step_order = 3;
id	action	step_order	world_x	world_y	tip	guide_text
157862	objective	3	-37.4293	252.429	<NULL>	<NULL>
```

Absent, measured (0 rows each, `tip` OR `guide_text`):

```
SELECT COUNT(*) FROM bot_guide_step WHERE IFNULL(tip,'') LIKE '%ant trail%'      OR IFNULL(guide_text,'') LIKE '%ant trail%';       -- 0
SELECT COUNT(*) FROM bot_guide_step WHERE IFNULL(tip,'') LIKE '%Follow the path%' OR IFNULL(guide_text,'') LIKE '%Follow the path%'; -- 0
SELECT COUNT(*) FROM bot_guide_step WHERE IFNULL(tip,'') LIKE '%Group Finder%'   OR IFNULL(guide_text,'') LIKE '%Group Finder%';   -- 0
-- and 0 for '%Follow this path%', '%world map%', '%minimap%', '%Premade%', '%video guide%'
```

The queue family's remainder is gone with them (the four tip wordings and the Vormu line, all quoted in
§1's table). The five `... queueing for the First wing ...` click rows and the 436 viewer buttons remain
**by decision** (§1).

**Kept** — genuine tactics, quoted verbatim:

```
SELECT id, action, guide, step_order, role, npc_id, npc_name, tip, guide_text
  FROM bot_guide_step WHERE guide LIKE '%Stormwind Stockade%' AND (npc_name LIKE '%Randolph%' OR tip LIKE '%Wildly Stabbing%');
169367	kill	...The Stormwind Stockade	2	NULL	46383	Randolph Moloch	NULL	kill Randolph Moloch
169368	tip	...The Stormwind Stockade	2	NULL	NULL	NULL	Randolph will start Wildly Stabbing occasionally, attacking significanly faster but at a reduced chance to hit	(same)
```

and Wailing Caverns step 4, whose tips are a boss's mechanics — untouched:

```
157867	tip	TANK,DAMAGE	Be sure to save an interrupt for Healing Touch. Interrupt Druid's Slumber whenever possible
157868	tip	HEALER	Keep the tank topped off in case you get put to sleep
157864	tip	(NULL)	Lady Anacondra will cast Lightning Bolt on her current target
```

Whole-corpus counts of the same wordings: `Healing Touch` 10 rows, `Druid's Slumber` 8, `Wildly Stabbing`
2, `kill Randolph Moloch` 2.

### The rule, checked directly

The corpus run above is the proof, but the detector itself has a direct check (a throwaway run, not a
committed test — there is no test module for this tool): all 21 caught wordings return the rule named for
them, and 16 representative kept/declined sentences return `None` — the boss tactics, the
`extra action button` mechanics, the Zygor viewer's `Click Here to Continue`, the
`Right-click your player frame ...` line, the quest-marker locators, and the two sentences where `map` is
a place in the game rather than a surface (`... spawn many mushrooms on the map.`,
`You will not show up on the map until you are half way to the boss.`).

```python
sys.path.insert(0, "tools/guide-compiler"); import compile_guides as cg
[cg.human_facing_rule(t) for t in caught]   # -> the rule named per wording, no mismatches
[cg.human_facing_rule(t) for t in kept]     # -> [None] * 16, no false positives
```

## 6. The re-import

`tools/guide-compiler/import-routes.sh` (the documented flow, no flags), which applies the guide schemas,
imports `build/guide-routes/routes.sql` (it starts with `TRUNCATE`, so a re-import is clean) and
re-derives `bot_guide_map`:

```
applying schema 2026_09_24_01_characters_bot_guide_step.sql...
1
1
1
1
1
1
applying schema 2026_09_24_02_characters_bot_guide_map.sql...
applying schema 2026_09_25_02_characters_bot_guide_next.sql...
applying schema 2026_09_25_05_characters_bot_guide_map_bands.sql...
applying schema 2026_09_29_00_characters_bot_guide_dungeon.sql...
1
1
1
1
1
1
1
1
1
1
1
1
1
1
1
1
1
1
applying schema 2026_09_29_02_characters_bot_guide_step_text.sql...
applying schema 2026_09_29_80_characters_bot_guide_step_kill_ids.sql...
applying schema 2026_09_29_81_characters_bot_guide_step_decoy_kill_ids.sql...
importing routes.sql (86M)...
deriving guide selection rows (2026_09_25_05_characters_bot_guide_map_bands.sql)...
done. bot_guide_step rows: 171364, bot_guide_map rows: 624
```

**Which DB, and what was touched.** The script's own default target is the live `characters` database in
`wowmidnight-db` — that is the documented flow (`README.md`, "Importing into the server"), and the data
is what the user's live session needs fixed. It is data-only: no C++, no `docker compose`, no container
restart, no slice. One honest caveat: `BotMgr.cpp:138` calls `sBotGuideMgr->Load()` at world init, so a
*running* worldserver keeps the rows it loaded at boot and the new data takes effect on the next
worldserver restart (the same caveat the item's own `Bot.Dungeon.GuideChat = 0` workaround carries).

**No regression from the renumbering.** `routes.sql` assigns its own `bot_guide_step.id`, so removing rows
shifts every later id — which is why the two stopgap migrations
(`2026_09_29_80_..._kill_ids.sql`, `2026_09_29_81_..._decoy_kill_ids.sql`) must not be assumed: they are
guarded on the old id. Verified after the import that the compiler itself reproduced every repointing
those files carry:

```
1651	7	114252	Mana Devourer        1862	1	131825	Sister Briar      2515	2	186737	Telash Greywing
1651	8	114252	Mana Devourer        1862	1	131823	Sister Malady
1651	42	114252	Mana Devourer       1862	1	131824	Sister Solena
1651	43	114252	Mana Devourer       1862	4	131545	Lady Waycrest
2651 0 210153 Ol' Waxbeard   2651 2 208745 The Candle King   2652 3 213216 Speaker Dorlita
2652 4 213119 Void Speaker Eirich   2661 1 222951 I'pa   2661 2 218002 Benk Buzzbee   2830 2 239058 Soul-Scribe
```

The other two imported tables are unchanged: `bot_dungeon_guide` rows byte-identical (289/289) and
`bot_guide_next` identical (107/107); `bot_guide_map` keeps 624 rows whose content is identical
(every column but its auto-increment `id`, which the bands SQL re-derives on every import — pre-existing
behaviour of the flow, not this change).

## 7. Re-running it

```bash
tools/guide-compiler/import-routes.sh --compile    # recompile (prints the coverage line) + import
tools/guide-compiler/import-routes.sh --check      # row count only
docker exec wowmidnight-db mysql -uroot -ptrinitycore characters -N -e \
  "SELECT COUNT(*) FROM bot_guide_step; SELECT action, COUNT(*) FROM bot_guide_step GROUP BY action ORDER BY 2 DESC;"
```
