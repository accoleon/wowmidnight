# dungeon_guides

One `<dungeon>.guide` file per dungeon: the native bot dungeon guide, committed source. It replaces the Zygor
guide for its instance map and carries its own walk points, uses (`bot_nav_link` kind `use`), gates
(`bot_dungeon_gate`), kill steps and tip lines (written in our own words; Zygor's tip text is licensed and is
never copied here). A guide file also holds an `encounter` block per boss: the policy the bots fight it by. A
raid's file (`raid NAME`) holds encounter blocks only.

`tools/dungeon-guide/compile_dungeon_guide.py` compiles the files into a characters-DB migration; the grammar, the
output tables and the compile checks are in `tools/dungeon-guide/README.md`.

- `den-of-nalorakk.guide`: Den of Nalorakk (instance map 2825).
- `the-venomous-abyss.guide`: The Venomous Abyss (raid map 3004), encounter blocks only: the bot encounter policies of
  Nek'zali the Soulcoiler, The Twin Fangs, The Coiled Altar and Ula'tek (`compile_dungeon_guide.py --encounters`).
