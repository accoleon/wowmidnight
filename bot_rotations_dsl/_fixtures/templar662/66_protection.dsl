strategy templar662
spec 66
comment item 662 fixture: Templar Prot builds Light's Deliverance (433674) to 60 through Hammer of Light, then tests the free Hammer
hold_tank_swing 0
out_of_melee_rotation 0

# A test fixture, not a rotation: it banks Holy Power (no Shield of the Righteous / Word of Glory) so every
# Hammer of Light (427453, 3 Holy Power) the ready aura allows is cast. Divine Toll 375576 is cast by its own
# id; the engine resolves it through Player::GetCastSpellInfo, so while the ready aura 1246643 (or the free
# buff 433732) is up the cast IS Hammer of Light - the same override the player's action button gets.
# Stacks of 433674 come from the Empyrean Hammers each Hammer of Light calls down.
# Apply/remove: bot_rotations_dsl/_fixtures/README.md.

when in_combat and victim and knows(375576) and ready(375576) -> cast 375576 victim
when in_combat and victim and knows(31935) and ready(31935) -> cast 31935 victim
when in_combat and victim and knows(275779) and ready(275779) -> cast 275779 victim
when in_combat and victim and knows(204019) and ready(204019) -> cast 204019
when in_combat and victim and knows(53595) and ready(53595) -> cast 53595 victim
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
