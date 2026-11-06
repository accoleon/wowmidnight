strategy templar662
spec 70
comment item 662 fixture: Templar Ret builds Light's Deliverance (433674) to 60 through Hammer of Light, then tests the free Hammer
hold_tank_swing 0
out_of_melee_rotation 0

# A test fixture, not a rotation: it banks Holy Power (no Final Verdict / Templar's Verdict / Divine Storm) so
# every Hammer of Light (427453, 3 Holy Power) the ready aura allows is cast. Wake of Ashes 255937 is cast by
# its own id; the engine resolves it through Player::GetCastSpellInfo, so while the ready aura 427441 (or the
# free buff 433732) is up the cast IS Hammer of Light. Stacks of 433674 come from the Empyrean Hammers.
# Apply/remove: bot_rotations_dsl/_fixtures/README.md.

when in_combat and victim and knows(255937) and ready(255937) -> cast 255937 victim
when in_combat and victim and knows(375576) and ready(375576) -> cast 375576 victim
when in_combat and victim and knows(20271) and ready(20271) -> cast 20271 victim
when in_combat and victim and knows(184575) and ready(184575) -> cast 184575 victim
when in_combat and victim and knows(35395) and ready(35395) -> cast 35395 victim
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
