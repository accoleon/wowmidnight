# Default ready_for_combat condition (roadmap item 669): the compiler reads this file directly and
# writes it to the `ready` column of every row whose spec file has no `ready` line of its own. It is
# not an include (`include` refuses it) and holds one `ready <condition>` line plus comments.
#
# The bot is fit to pull again at 80 % health and 95 % mana. `self_mana_pct` reads 100 for a bot
# without a mana pool, so the mana half is true for it and needs no separate no-mana gate.
# A target block's `rest ready` holds the bot until this is true.
ready self_hp_pct >= 80 and self_mana_pct >= 95
