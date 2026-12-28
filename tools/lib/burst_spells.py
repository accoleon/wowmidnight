"""Which casts belong to a party's burst windows (`mplus-ref burst`, `compile_dungeon_guide.py --burst`), and which are its
defensives and healing cooldowns (`mplus-ref guard`, `compile_dungeon_guide.py --guard`).

A cast counts from the client data: an on-use trinket, a damage potion, a raid haste, or a spell with a cooldown of MIN_CD_S or
more and an offensive effect. A guard cast is a health potion, a healthstone, or a spell with that cooldown whose effect lowers damage
taken, absorbs, raises maximum health, heals the party or makes immune. The lists below are the one place that overrides the data.
"""
import sys
from collections import namedtuple
from pathlib import Path

# ---------------------------------------------------------------- the overrides

# Raid haste: action `haste`, whichever class brings it.
HASTE = {2825, 32182, 80353, 264667, 272678, 390386, 466904}
# Casts the log gives under another id than the button of the player's spellbook: a guide's line names the button.
SPELL_AS = {446035: 227847,     # Bladestorm (Slayer) -> Bladestorm
            432472: 432459}     # Sacred Weapon -> Holy Armaments (Holy Bulwark): one button
# Counted whatever the data says. WINDOW spells open windows like any long cooldown; MEMBER spells are placed wherever they are
# pressed; FOLLOW spells are listed only where a window already is.
WINDOW, MEMBER, FOLLOW = "window", "member", "follow"
INCLUDE = {114050: WINDOW,      # Ascendance: a scripted effect
           265221: WINDOW,      # Fireblood: strength; the data's other effect is a dispel
           360194: WINDOW,      # Deathmark: a bleed, and more damage taken from its rogue
           228260: WINDOW,      # Voidform: scripted, spell damage
           432459: FOLLOW,      # Holy Armaments: two charges spent as a generator, listed with the windows
           443454: FOLLOW,      # Ancestral Swiftness: 30 s, an instant cast spent in the rotation
           378081: FOLLOW,      # Nature's Swiftness: as Ancestral Swiftness
           185313: FOLLOW,      # Shadow Dance: 20 s charges, goes with the rogue's windows
           280719: FOLLOW,      # Secret Technique: goes with the rogue's windows
           426591: FOLLOW}      # Goremaw's Bite: goes with the rogue's windows
EXCLUDE = {43265,               # Death and Decay
           46968, 107570,       # Shockwave, Storm Bolt: stuns
           202168,              # Impending Victory: a heal
           2484, 192058, 192077, 383013,     # Earthbind, Capacitor, Wind Rush, Poison Cleansing: utility totems
           198103,              # Earth Elemental: a defensive summon
           114018,              # Shroud of Concealment
           5394, 98008, 108280, 444995, 1267068}            # healing totems: the data only says they summon

# Guard spells whose effect the data does not show: scripted, in a spell they trigger, or done by a totem.
GUARD_INCLUDE = {61336,         # Survival Instincts: scripted, damage taken
                 115203,        # Fortifying Brew: scripted, maximum health and damage taken
                 198589,        # Blur: the triggered 212800 has the dodge and the damage taken
                 97462,         # Rallying Cry: scripted, the party's maximum health
                 31821,         # Aura Mastery: strengthens the paladin's aura for the party
                 98008,         # Spirit Link Totem: the totem lowers damage taken and shares the party's health
                 108280,        # Healing Tide Totem: the totem heals the party
                 64843,         # Divine Hymn: the triggered 64844 heals the party
                 33891,         # Incarnation: Tree of Life: a shapeshift that strengthens the druid's heals
                 51052,         # Anti-Magic Zone: the zone takes magic damage off the party in it
                 196718,        # Darkness: the zone lets the party in it avoid damage
                 198103,        # Earth Elemental: the summon's bond raises its shaman's health
                 62618,         # Power Word: Barrier: the zone takes damage off the party in it
                 28880, 59542, 59543, 59544, 59545, 59547, 59548, 121093, 370626, 416250}      # Gift of the Naaru: heals the member it is cast on
GUARD_EXCLUDE = {106898, 77761, 77764, 192077,     # Stampeding Roar, Wind Rush Totem: the party's movement
                 212552,                           # Wraith Walk: movement
                 23920}                            # Spell Reflection: goes by the casts it turns back (the guide's `reflect` lines)
HEALTHSTONES = {6262, 452930}   # Healthstone, Demonic Healthstone

MIN_CD_S = 25           # a shorter cooldown is part of the rotation
WINDOW_CD_S = 60        # a counted spell this long (or a potion, trinket or haste) makes a window

# SpellEffect.Effect / EffectAura values: what makes a spell offensive, and what makes it defensive, control or utility.
OFFENSE_EFFECTS = {2, 28}                                               # damage, summon
OFFENSE_AURAS = {23, 29, 79, 99, 108, 137, 138, 189, 193, 319, 342}      # periodic trigger, stats, damage done, haste, modifiers
OTHER_EFFECTS = {10, 38, 68, 98, 130, 136}                              # heal, dispel, interrupt, knock back, threat, percent heal
OTHER_AURAS = {5, 7, 12, 26, 27, 39, 47, 49, 69, 118}                   # control, immunity, avoidance, absorb, healing taken
# What makes a spell a guard: damage taken, reflection, parry, dodge, block, absorb, shared damage, spell and area avoidance;
# maximum health; immunity to a school or to damage.
GUARD_AURAS = {14, 28, 47, 49, 51, 69, 81, 87, 186, 229, 310} | {34, 133, 230, 250} | {39, 40}
HEAL_EFFECTS, HEAL_AURAS = {10, 67, 136}, {8, 20}                       # heal, heal to full, percent heal; the same over time
SELF_TARGET = 1                                                         # SpellEffect.ImplicitTarget: the caster

# `Class-Spec` of a Warcraft Logs player -> ChrSpecialization id.
SPECS = {"Warrior-Arms": 71, "Warrior-Fury": 72, "Warrior-Protection": 73, "Paladin-Holy": 65, "Paladin-Protection": 66,
         "Paladin-Retribution": 70, "Hunter-BeastMastery": 253, "Hunter-Marksmanship": 254, "Hunter-Survival": 255,
         "Rogue-Assassination": 259, "Rogue-Outlaw": 260, "Rogue-Subtlety": 261, "Priest-Discipline": 256, "Priest-Holy": 257,
         "Priest-Shadow": 258, "DeathKnight-Blood": 250, "DeathKnight-Frost": 251, "DeathKnight-Unholy": 252,
         "Shaman-Elemental": 262, "Shaman-Enhancement": 263, "Shaman-Restoration": 264, "Mage-Arcane": 62, "Mage-Fire": 63,
         "Mage-Frost": 64, "Warlock-Affliction": 265, "Warlock-Demonology": 266, "Warlock-Destruction": 267,
         "Monk-Brewmaster": 268, "Monk-Windwalker": 269, "Monk-Mistweaver": 270, "Druid-Balance": 102, "Druid-Feral": 103,
         "Druid-Guardian": 104, "Druid-Restoration": 105, "DemonHunter-Havoc": 577, "DemonHunter-Vengeance": 581,
         "DemonHunter-Devourer": 1480, "Evoker-Devastation": 1467, "Evoker-Preservation": 1468, "Evoker-Augmentation": 1473}

# name, cooldown in seconds (recovery, category or charge), charges, SpellEffect effects and auras, the item that casts it, whether
# it is a health potion, whether it heals others than its caster.
Spell = namedtuple("Spell", "name cooldown charges effects auras potion trinket healthpot heals", defaults=(False, False))


def counted(spell_id, spell):
    """(action, how) of a cast under its spellbook id, None for a cast that is no part of a window: action `potion`, `trinket`,
    `haste` or the spell id; how WINDOW, MEMBER or FOLLOW."""
    if spell_id in HASTE:
        return "haste", WINDOW
    if spell_id in EXCLUDE:
        return None
    if spell_id in INCLUDE:
        return spell_id, INCLUDE[spell_id]
    if spell is None:
        return None
    if spell.trinket:
        return "trinket", WINDOW
    if spell.potion:
        return "potion", WINDOW
    if spell.cooldown < MIN_CD_S or spell.effects & OTHER_EFFECTS or spell.auras & OTHER_AURAS:
        return None
    if not (spell.effects & OFFENSE_EFFECTS or spell.auras & OFFENSE_AURAS):
        return None
    return spell_id, WINDOW if spell.cooldown >= WINDOW_CD_S else MEMBER


def guarded(spell_id, spell):
    """The guard action of a cast under its spellbook id: `healthpot`, `healthstone` or the spell id; None for any other cast, one
    of a burst window included."""
    if spell_id in HEALTHSTONES:
        return "healthstone"
    if spell_id in GUARD_EXCLUDE or counted(spell_id, spell):
        return None
    if spell_id in GUARD_INCLUDE:
        return spell_id
    if spell is None:
        return None
    if spell.healthpot:
        return "healthpot"
    if spell.cooldown < MIN_CD_S:
        return None
    return spell_id if spell.auras & GUARD_AURAS or spell.heals else None


def load(dbc, ids):
    """{spell id: Spell} of the ids the client data (`dbc`: a DB2 directory) knows."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "dev-tools" / "wowdb2"))
    import wowdb2

    def table(name):
        return wowdb2.open_table(name, directory=str(dbc))

    def rows(name):
        return table(name).records
    ids, spell_names = set(ids), table("SpellName")
    # by id: a row the file's copy table adds is in no `records`
    names = {i: r.get("Name") for i in ids if (r := spell_names.id(i))}
    cooldown, charges = dict.fromkeys(ids, 0), dict.fromkeys(ids, 1)
    for r in rows("SpellCooldowns"):
        if (i := r.get("SpellID")) in ids:
            cooldown[i] = max(cooldown[i], r.get("CategoryRecoveryTime"), r.get("RecoveryTime"))
    categories = {r.id: r for r in rows("SpellCategory")}
    for r in rows("SpellCategories"):
        if (i := r.get("SpellID")) in ids and (c := categories.get(r.get("ChargeCategory"))):
            cooldown[i] = max(cooldown[i], c.get("ChargeRecoveryTime"))
            charges[i] = max(charges[i], c.get("MaxCharges"))
    effects, auras, heals = {i: set() for i in ids}, {i: set() for i in ids}, set()
    for r in rows("SpellEffect"):
        if (i := r.get("SpellID")) in ids:
            effects[i].add(r.get("Effect"))
            auras[i].add(r.get("EffectAura"))
            if (r.get("Effect") in HEAL_EFFECTS or r.get("EffectAura") in HEAL_AURAS) and r.get("ImplicitTarget1") != SELF_TARGET:
                heals.add(i)
    of_effect = {r.id: r.get("SpellID") for r in rows("ItemEffect") if r.get("SpellID") in ids}
    items = {r.id: r for r in rows("Item")}
    potion, trinket, healthpot = set(), set(), set()
    for r in rows("ItemXItemEffect"):
        spell, item = of_effect.get(r.get("ItemEffectID")), items.get(r.get("ItemID"))
        if spell is None or item is None:
            continue
        if item.get("InventoryType") == 12:
            trinket.add(spell)
        elif (item.get("ClassID"), item.get("SubclassID")) == (0, 1):
            # A damage potion: a potion that gives an aura and restores neither health nor mana.
            if 6 in effects[spell] and not effects[spell] & {10, 30} and not auras[spell] & {18, 24, 85}:
                potion.add(spell)
            elif effects[spell] & HEAL_EFFECTS:
                healthpot.add(spell)
    return {i: Spell(n, cooldown[i] / 1000, charges[i], effects[i], auras[i], i in potion, i in trinket, i in healthpot, i in heals)
            for i, n in names.items()}
