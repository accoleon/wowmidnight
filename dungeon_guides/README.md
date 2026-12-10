# dungeon_guides

One `<dungeon>.guide` file per dungeon: the native bot dungeon guide, committed source. It replaces the Zygor
guide for its instance map and carries its own walk points, uses (`bot_nav_link` kind `use`), gates
(`bot_dungeon_gate`), kill steps and tip lines (written in our own words; Zygor's tip text is licensed and is
never copied here). A guide file also holds an `encounter` block per boss: the policy the bots fight it by. A
raid's file (`raid NAME`) holds encounter blocks and one guide per raid finder wing (`wing LFG_DUNGEON_ID`).

`tools/dungeon-guide/compile_dungeon_guide.py` compiles the files into a characters-DB migration; the grammar, the
output tables and the compile checks are in `tools/dungeon-guide/README.md`.

- `den-of-nalorakk.guide`: Den of Nalorakk (instance map 2825).
- `the-venomous-abyss.guide`: The Venomous Abyss (raid map 3004): the raid finder guide of wing 3316 (The Soulcoilers)
  and the bot encounter policies of its bosses (`compile_dungeon_guide.py --encounters`).
