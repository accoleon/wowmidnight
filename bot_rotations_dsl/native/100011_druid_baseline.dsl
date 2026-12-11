strategy native
spec 100011
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0
posture ranged

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.
#
# The pre-spec druid fights at range in caster form (`posture ranged`): Moonfire, then Wrath. The
# Cat Form abilities (Shred, Ferocious Bite, Mangle) are left to the feral spec's rotation.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_druid.dsl

# The tank's own taunt, discovered from the class's ability data (the DSL token `taunt`).
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
# 1126 Mark of the Wild
when knows(1126) and self_level >= 9 and ready(1126) and any(party_members, hp_pct > 0 and distance <= 40 and not has_aura(1126)) -> cast 1126 self
# 8936 Regrowth: the self-heal at low health, standing still (it has a cast time).
when knows(8936) and ready(8936) and in_combat and self_hp_pct <= 50 and not is_moving -> cast 8936 self
# 8921 Moonfire: the cast is a dummy; the DoT on the target is aura 164812. Also the instant cast
# while the bot is moving (stepping out of a hazard), when Wrath cannot be cast.
when knows(8921) and ready(8921) and in_combat and not target_aura(164812) -> cast 8921 victim
when knows(8921) and ready(8921) and in_combat and is_moving -> cast 8921 victim
# 5176 Wrath: the filler.
when knows(5176) and ready(5176) and in_combat and not is_moving -> cast 5176
