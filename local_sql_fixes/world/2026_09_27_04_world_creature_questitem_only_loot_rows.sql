-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_27_04_world_creature_questitem_only_loot_rows.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent, so re-applying the file is safe.
--
-- ROADMAP ITEM 120: the `creature_questitem`-only item family, fixed wholesale
-- rather than quest by quest. Item 119's sibling file
-- (2026_09_27_00_world_stranglethorn_quest_item_sources.sql) fixed five quests
-- of this shape that the triage ledger had already recorded; this file fixes
-- the whole family the same way.
--
-- THE DEFECT. `world.creature_questitem` is the client's own per-creature
-- QuestItem list (Creature.db2, imported by TDB). The core ships it back to the
-- client (CharacterHandler/QueryPackets' creature query) and *never* turns it
-- into loot, so an item that only that list names cannot be looted: the bot
-- hunts it (`BotQuestMgr::GetItemSourceCreatures` reads creature_loot_template
-- through ctd.LootID), finds no source, and burns its budget into
-- `no_drop_source` / `objective_no_credit`.
--
-- THE ENUMERATION (world DB read on 2026-09-27; every table the core can hand
-- an item out of, each checked at ItemType = 0 and through *all* reachable
-- reference_loot_template levels):
--   items named in creature_questitem                                     4588
--   ... that have NO row in creature_loot_template, reference_loot_template,
--       gameobject_loot_template, item_loot_template, spell_loot_template,
--       skinning/pickpocketing/prospecting/milling/disenchant/fishing/mail
--       loot, npc_vendor or gameobject_questitem                          2183
--   ... reached by a quest_objectives (Type = 1) item objective           2183
--   => FAMILY: 2476 (item, quest) pairs over 2183 items and 2060 quests.
--
-- The family splits by *what is missing* (famflags table of the item-120 slice):
--   178 pairs A: >=1 carrier creature the client names has a loot table, so one
--                creature_loot_template row is exactly what is missing. Staged
--                here as 287 rows: 61 pairs a bot guide actually farms, plus 117
--                for guides this pool never reaches (same defect, same fix, and
--                the file is inert for anyone not on the quest).
--  2218 pairs B: EVERY carrier has ctd.LootID = 0, i.e. the creature has no
--                loot table at all - a row with Entry = creature would not even
--                be consulted (Creature::GetLootId() returns the difficulty's
--                LootID; 0 means no loot). Those need `ctd.LootID` assigned
--                first; that is a separate, much larger decision and is NOT
--                staged here.
--    67 pairs C: the client says a *spell* creates the item (SpellEffect
--                EffectItemType; e.g. 59147/59148 for quest 26630 come from
--                spells 81311/81315), so a creature loot row would be wrong.
--    13 pairs D: the quest hands the item over itself
--                (quest_template.StartItem = the objective item with
--                quest_template_addon.ProvidedItemCount > 0).
--
-- DELIBERATELY NOT TOUCHED, and why:
--  * the 2218 B pairs - the carrier has no loot table at all; a loot row alone
--    cannot work, and giving 26,808 creatures a `ctd.LootID` is a different,
--    much larger data decision than "the client names this row and it is lost".
--  * the 67 C pairs - a spell creates them, so creature loot is the wrong
--    mechanism (their fix is the spell/script side, e.g. the
--    2026_09_27_02_world_lashtail_hatchling_fetish.sql precedent).
--  * the 13 D pairs - quest_template provides the item at accept.
--  * any item the client lists on a *gameobject*: gameobject_loot_template and
--    gameobject_questitem are part of the family's exclusion set, so such items
--    are not in the family at all.
--  * item 192493 "Mote of Primal Energy" (quests 69923/69925/70048/70049):
--    its only shape-A pair, but the 322 carriers the client lists are 12
--    quest-givers/vendors (npcflag 1/2/3/640) among plain mobs, i.e. that
--    creature_questitem import is not a kill list. Adding 322 rows, some on
--    friendly NPCs, would be exactly the over-fix this family must avoid.
--
-- Row shape is this DB's own idiom for the same purpose, not an invention: over
-- the (creature, item) pairs creature_questitem names on a creature whose
-- LootID has rows, the matched loot rows are QuestRequired = 1 (6,020 vs 20)
-- and the dominant shape is Chance = 100, GroupId = 0, MinCount = 1,
-- MaxCount = 1, LootMode = 1 - the same shape the stranglethorn fix used.
-- QuestRequired = 1 is also the safety property: the row is only rolled for a
-- player who currently needs the item (Player::HasQuestForItem), so no row here
-- can leak into another player's loot.
--
-- Every row's Comment cites the two rows that justify it: the
-- creature_questitem row (creature entry + DifficultyID/Idx) and the
-- quest_objectives row (objective ID + the quest and its title). Entry below is
-- the creature's *LootID* (what the core looks up), not the creature entry.
-- ---------------------------------------------------------------------------

-- ---------------------------------------------------------------------------
-- Index of the quests this file serves (quest -> rows added):
-- ---------------------------------------------------------------------------
--   18        1 row(s)  Brotherhood of Thieves
--   51        1 row(s)  Sweet Amber
--   99        3 row(s)  Arugal's Folly
--   142       1 row(s)  The Defias Brotherhood
--   167       1 row(s)  Oh Brother. . .
--   168       3 row(s)  Collecting Memories
--   381       1 row(s)  The Scarlet Crusade
--   385       2 row(s)  Crocolisk Hunting
--   388       6 row(s)  The Color of Blood
--   443       3 row(s)  Rot Hide Ichor
--   447       4 row(s)  A Recipe For Death
--   471       1 row(s)  Apprentice's Duties
--   484       1 row(s)  Young Crocolisk Skins
--   490      13 row(s)  <UNUSED>
--   512       7 row(s)  [DEPRECATED] Noble Deaths
--   821       7 row(s)  Chen's Empty Keg
--   1599      1 row(s)  Beginnings
--   4323      2 row(s)  <NYI> <TXT> Get those Hyenas!!!
--   9377      1 row(s)  Thirsting For Power
--   9522      2 row(s)  Never Again!
--   9536      2 row(s)  Never Again!
--   10032     2 row(s)  Artifacts from Tuurem
--   11179     1 row(s)  [Temporarily Deprecated Awaiting a New Mob]Finlay Is Gutless
--   12018     1 row(s)  DEPRECATED
--   13651     1 row(s)  Needs a Little Oil
--   13920     1 row(s)  Before You Go...
--   13967     5 row(s)  Thinning the... Herd?
--   14232     5 row(s)  Ears Are Burning
--   14249     2 row(s)  Shear Will
--   14251     1 row(s)  New Beginnings
--   14252     1 row(s)  Good Gold For Bad Tail
--   14253     1 row(s)  Fletch Me Some Plumage!
--   14257     3 row(s)  Slitherblade Slaughter
--   14339     1 row(s)  Delivery Device
--   14362     5 row(s)  Ears Are Burning
--   14379     2 row(s)  Rock Lobstrock!
--   14454     1 row(s)  The Captured Sunwalker
--   24446     1 row(s)  The Captured Sunwalker
--   24691     6 row(s)  Peculiar Delicacies
--   24957     6 row(s)  Get The Centipaarty Started
--   25042     1 row(s)  Marching On Our Stomachs
--   25113     1 row(s)  [DEPRECATED]Scorpid Poaching: Dunestalkers
--   25114     1 row(s)  [DEPRECATED]Basilisk Poaching: Gazer Guts
--   25116     1 row(s)  [DEPRECATED]Hyena Poaching: Rabid Livers
--   25202     1 row(s)  The Fastest Way to His Heart
--   25341     2 row(s)  The Gordunni Orb
--   25401     2 row(s)  The Gordunni Orb
--   25837     3 row(s)  A Proper Peace Offerin'
--   26060     1 row(s)  Da Voodoo: Stormer Heart
--   26213     2 row(s)  Hot On the Trail: The Riverpaw Clan
--   26214     2 row(s)  Hot On the Trail: Murlocs
--   26330     1 row(s)  A Physical Specimen
--   26332     3 row(s)  Skullsplitter Mojo
--   26445     2 row(s)  Never Again!
--   26449     2 row(s)  Never Again!
--   26493     2 row(s)  There's Somebody Out There Who Wants It
--   26693     1 row(s)  The Dark Tower
--   26733     1 row(s)  Control Sample
--   26747     1 row(s)  A Physical Specimen
--   26862     1 row(s)  Elemental Tampering
--   26999     3 row(s)  A New Era for the Plaguelands
--   27029     8 row(s)  Cure the Scourge
--   27171     4 row(s)  Ambushed!
--   27337     1 row(s)  A Fitting Weapon
--   27343     1 row(s)  A Budding Young Surgeon
--   27351     1 row(s)  A Royal Reward
--   27353     2 row(s)  Blessings of the Elements
--   27354     1 row(s)  Mastering the Arcane
--   27359     2 row(s)  Argent Reinforcements
--   27361     1 row(s)  A Budding Young Surgeon
--   27362     1 row(s)  A Budding Young Surgeon
--   27363     1 row(s)  A Budding Young Surgeon
--   27365     1 row(s)  A Fitting Weapon
--   27368     4 row(s)  Just Encased
--   27372     2 row(s)  A Gift For Fiona
--   27396     1 row(s)  A Royal Reward
--   27397     2 row(s)  Blessings of the Elements
--   27400     1 row(s)  Mastering the Arcane
--   27403     1 row(s)  A Budding Young Surgeon
--   27434     1 row(s)  A Budding Young Surgeon
--   27435     1 row(s)  A Budding Young Surgeon
--   27436     1 row(s)  A Budding Young Surgeon
--   27437     1 row(s)  A Budding Young Surgeon
--   27439     1 row(s)  A Budding Young Surgeon
--   27441     1 row(s)  A Budding Young Surgeon
--   27452     4 row(s)  Dark Garb
--   27479     5 row(s)  Righteous Indignation
--   27481     1 row(s)  Out of the Ziggurat
--   27539     2 row(s)  Add 'em to the Pile
--   27673     2 row(s)  It's What's Inside That Counts
--   27682     2 row(s)  It's What's Inside That Counts
--   27766     1 row(s)  Second Sample: Whelps
--   27877     4 row(s)  The Morons' League
--   28032     1 row(s)  The Mysteries of the Fire-Gizzard
--   28177     1 row(s)  Stocking Up
--   28178     2 row(s)  A Future Project
--   28181     1 row(s)  Warlocks Have the Neatest Stuff
--   28311     1 row(s)  Blackened Ashes
--   28343     1 row(s)  The Breath of Cenarius
--   28364     1 row(s)  The Chieftain's Key
--   28393     1 row(s)  A Dangerous Alliance
--   28394     3 row(s)  The Golem Lord's Creations
--   28398     1 row(s)  The Pyromancer's Grimoire
--   28419     1 row(s)  Stocking Up
--   28420     2 row(s)  A Future Project
--   28423     1 row(s)  Warlocks Have the Neatest Stuff
--   28443     1 row(s)  Blackened Ashes
--   28457     1 row(s)  A Dangerous Alliance
--   28458     1 row(s)  The Pyromancer's Grimoire
--   28461     3 row(s)  The Golem Lord's Creations
--   29186     1 row(s)  The Hex Lord's Fetish
--   29256     1 row(s)  [DEPRECATED] Eat Your Heart Out
--   29535     2 row(s)  Make Them Bleed
--   29538     2 row(s)  Make Them Bleed
--   29565     3 row(s)  The Heart of the Matter
--   29569     2 row(s)  Warlord Kalithresh's Prized Possession
--   29574     4 row(s)  Intriguing Specimens
--   29607     1 row(s)  Eyes of Desire
--   29614     2 row(s)  Containment is Key
--   29655     2 row(s)  A Very Special Cloth
--   29656     2 row(s)  A Very Special Cloth
--   29667     2 row(s)  Culling the Herd
--   29686     2 row(s)  A Radical Notion
--   29811     2 row(s)  The Gatewatcher's Talisman
--   29828     2 row(s)  What the Scourge Dred
--   29848     2 row(s)  The Forlorn Watcher
--   30969     2 row(s)  A New Enemy
--   30998     2 row(s)  A New Enemy
--   36873     1 row(s)  DEPRECATED
--   39921     1 row(s)  Neltharion's Lair: Rod of Azure
--   40153     1 row(s)  Return to Karazhan: Scales of Legend
--   44927     2 row(s)  Worth Its Weight in Steel
--   44930    32 row(s)  Deadmines: Sea'in Red
--   44952     4 row(s)  Blackrock Depths: Jewel of the Depths
--   45055    12 row(s)  A Taste of Their Own Medicine
--   46765     2 row(s)  The Broken Shore: Investigating the Legion
--   47523     1 row(s)  Disturbance Detected: Black Temple
--   48808     1 row(s)  Thesis Statement
--   50123     1 row(s)  A Recipe For the Ages
--   50276     1 row(s)  A Recipe For the Ages
--   52225     1 row(s)  In Pursuit of Fashion
--   61399     2 row(s)  Ember Court: Mortal Reminders
--   83719     1 row(s)  Those Are Chitin Words
--   83720     1 row(s)  Venom? More Like Get 'Em
--   83721     1 row(s)  A Small Ocean's Worth of Blood
--   86941     1 row(s)  Elemental Infusion
--   88656     3 row(s)  Comfort Stones
--   88657     2 row(s)  More Cozy Beds
--   88659     5 row(s)  Comfort Stones
--   92319     2 row(s)  A Favor to Axe

-- The 287 (Entry, Item) rows added below, deleted first so the file is idempotent.
DELETE FROM `creature_loot_template` WHERE `ItemType` = 0 AND (`Entry`, `Item`) IN
(
(117, 57755),
(121, 142349),
(122, 142349),
(126, 57756),
(218, 142349),
(449, 142349),
(450, 142349),
(481, 142349),
(500, 57755),
(502, 142349),
(504, 142349),
(515, 57756),
(550, 1381),
(550, 142349),
(589, 142349),
(590, 142349),
(594, 142349),
(598, 142349),
(619, 142349),
(623, 1894),
(624, 1894),
(625, 1894),
(626, 1875),
(634, 142349),
(667, 58201),
(689, 60213),
(696, 58201),
(703, 59522),
(780, 58201),
(824, 142349),
(910, 142349),
(946, 6753),
(1061, 58179),
(1417, 3397),
(1550, 58880),
(1551, 58880),
(1663, 2909),
(1667, 3266),
(1693, 2925),
(1707, 2909),
(1711, 2909),
(1715, 2909),
(1716, 2909),
(1720, 2909),
(1725, 142349),
(1726, 142349),
(1727, 142349),
(1729, 142349),
(1766, 3253),
(1780, 3254),
(1781, 3254),
(1783, 60863),
(1783, 60864),
(1784, 60863),
(1784, 60864),
(1797, 3253),
(1817, 60763),
(1822, 60761),
(1824, 60760),
(1939, 3236),
(1940, 3236),
(1942, 3236),
(2006, 5220),
(2007, 5220),
(2008, 5220),
(2009, 5220),
(2010, 5220),
(2011, 5220),
(2012, 5220),
(2013, 5220),
(2014, 5220),
(2089, 3348),
(2152, 5220),
(2242, 3505),
(2243, 3505),
(2245, 3505),
(2246, 3505),
(2247, 3505),
(2319, 3505),
(2476, 2925),
(2725, 62390),
(2739, 62650),
(2740, 62650),
(2742, 62650),
(2743, 62650),
(2952, 49699),
(3240, 52198),
(3241, 4893),
(3243, 4893),
(3415, 4893),
(3416, 4893),
(3425, 4893),
(3528, 3218),
(3530, 3218),
(3532, 3218),
(3743, 46741),
(3745, 46741),
(3746, 46741),
(3749, 46741),
(3750, 46741),
(3816, 46392),
(3887, 60878),
(3887, 60885),
(3927, 60881),
(3928, 45071),
(4008, 56796),
(4015, 147430),
(4248, 11507),
(4249, 11507),
(4278, 60879),
(4278, 60880),
(4416, 142349),
(4417, 142349),
(4418, 142349),
(4663, 49008),
(4664, 49008),
(4665, 49008),
(4666, 49008),
(4667, 49008),
(4692, 49032),
(4696, 49026),
(4701, 49195),
(4711, 49056),
(4712, 49058),
(4713, 49060),
(4728, 49030),
(5236, 52832),
(5240, 52832),
(5419, 52473),
(5420, 52474),
(5427, 52476),
(5455, 52041),
(5456, 52041),
(5457, 52041),
(5458, 52041),
(5459, 52041),
(5460, 52041),
(5828, 4893),
(5865, 4893),
(5881, 742),
(6072, 45476),
(6180, 142349),
(6375, 49068),
(6377, 49068),
(6501, 142388),
(6502, 142388),
(6503, 142388),
(6504, 142388),
(6513, 142385),
(6514, 142385),
(6516, 142385),
(6551, 50371),
(6552, 50371),
(6553, 50371),
(6554, 50371),
(6555, 50371),
(6560, 142386),
(6582, 50371),
(7023, 62053),
(7025, 142345),
(7027, 142345),
(7028, 63134),
(7032, 63421),
(7206, 62055),
(7235, 5220),
(7327, 60756),
(7328, 60756),
(7329, 60756),
(7332, 60756),
(7333, 60756),
(7334, 60756),
(7335, 60756),
(7337, 60756),
(8523, 61372),
(8524, 61372),
(8548, 61280),
(8548, 61281),
(8551, 61280),
(8551, 61281),
(8555, 60983),
(8556, 60983),
(8557, 60983),
(8558, 60983),
(8560, 61313),
(8561, 61313),
(8562, 61313),
(8596, 60986),
(8598, 60986),
(8906, 64304),
(8907, 64304),
(8983, 64303),
(9016, 142352),
(9017, 142354),
(9024, 63469),
(9024, 64305),
(9025, 142353),
(9033, 64302),
(9162, 142387),
(9163, 142387),
(9164, 142387),
(9318, 62914),
(9462, 63695),
(9622, 142385),
(9690, 63136),
(9691, 63135),
(9697, 63136),
(9938, 142355),
(10463, 60975),
(10464, 60975),
(10822, 61313),
(10822, 61315),
(11321, 60499),
(11562, 49222),
(11563, 49222),
(11673, 181354),
(11915, 56042),
(11917, 56042),
(11918, 56042),
(11982, 181354),
(12261, 61313),
(14221, 3505),
(14428, 5220),
(14429, 5220),
(15689, 129915),
(16809, 72597),
(16867, 254283),
(16870, 254283),
(16975, 23352),
(17156, 237572),
(17157, 237572),
(17300, 45477),
(17381, 73200),
(17796, 72574),
(17980, 72706),
(17991, 72118),
(18062, 237572),
(18105, 72125),
(18341, 72126),
(18343, 72127),
(18456, 25850),
(18457, 25850),
(18621, 73200),
(19428, 72480),
(19894, 72119),
(19895, 72118),
(19946, 237757),
(19947, 237757),
(20168, 72125),
(20267, 72126),
(20268, 72127),
(20596, 72597),
(20630, 72574),
(21559, 72706),
(22917, 150774),
(23945, 33111),
(24239, 69264),
(24744, 73084),
(25573, 73084),
(26517, 35840),
(27483, 74755),
(27975, 74830),
(28684, 74616),
(31349, 74755),
(31384, 74830),
(31612, 74616),
(39363, 52531),
(42188, 136616),
(42937, 752),
(46963, 60881),
(47226, 235666),
(48417, 142349),
(48418, 142349),
(48419, 142349),
(48420, 142349),
(48421, 142349),
(48521, 142349),
(48522, 142349),
(53090, 69723),
(61412, 82605),
(61678, 82605),
(95226, 147430),
(125452, 161425),
(126355, 156875),
(127699, 152705),
(224149, 225950),
(224149, 226135),
(224149, 226136)
);

-- One row per (carrier LootID, item). `Entry` is the LootID; a LootID shared by
-- several carriers is named once and serves them all. Every Comment cites the
-- creature_questitem row (creature + DifficultyID/Idx) and the quest_objectives row.
INSERT INTO `creature_loot_template` (`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, `MinCount`, `MaxCount`, `Comment`) VALUES
(42937, 0, 752, 100, 1, 1, 0, 1, 1, 'q18 Brotherhood of Thieves x8 - creature_questitem 42937 [D0/idx1,D1/idx1]; quest_objectives 254809; the client names the row, the table lost it'),
(5881, 0, 742, 100, 1, 1, 0, 1, 1, 'q51 Sweet Amber x1 - creature_questitem 5881 [D0/idx0,D1/idx0]; quest_objectives 254855; the client names the row, the table lost it'),
(3528, 0, 3218, 100, 1, 1, 0, 1, 1, 'q99 Arugal''s Folly x6 - creature_questitem 3528 [D0/idx0,D1/idx0]; quest_objectives 252462; the client names the row, the table lost it'),
(3530, 0, 3218, 100, 1, 1, 0, 1, 1, 'q99 Arugal''s Folly x6 - creature_questitem 3530 [D0/idx0,D1/idx0]; quest_objectives 252462; the client names the row, the table lost it'),
(3532, 0, 3218, 100, 1, 1, 0, 1, 1, 'q99 Arugal''s Folly x6 - creature_questitem 3532 [D0/idx0,D1/idx0]; quest_objectives 252462; the client names the row, the table lost it'),
(550, 0, 1381, 100, 1, 1, 0, 1, 1, 'q142 The Defias Brotherhood x1 - creature_questitem 550 [D0/idx1,D1/idx1]; quest_objectives 252028; the client names the row, the table lost it'),
(626, 0, 1875, 100, 1, 1, 0, 1, 1, 'q167 Oh Brother. . . x1 - creature_questitem 626 [D0/idx0,D1/idx0]; quest_objectives 254849; the client names the row, the table lost it'),
(623, 0, 1894, 100, 1, 1, 0, 1, 1, 'q168 Collecting Memories x4 - creature_questitem 623 [D0/idx0,D1/idx0]; quest_objectives 252576; the client names the row, the table lost it'),
(624, 0, 1894, 100, 1, 1, 0, 1, 1, 'q168 Collecting Memories x4 - creature_questitem 624 [D0/idx0,D1/idx0]; quest_objectives 252576; the client names the row, the table lost it'),
(625, 0, 1894, 100, 1, 1, 0, 1, 1, 'q168 Collecting Memories x4 - creature_questitem 625 [D0/idx0,D1/idx0]; quest_objectives 252576; the client names the row, the table lost it'),
(1667, 0, 3266, 100, 1, 1, 0, 1, 1, 'q381 The Scarlet Crusade x12 - creature_questitem 1667 [D0/idx0,D1/idx0]; quest_objectives 253171; the client names the row, the table lost it'),
(1693, 0, 2925, 100, 1, 1, 0, 1, 1, 'q385 Crocolisk Hunting x6 - creature_questitem 1693 [D0/idx1,D1/idx1]; quest_objectives 253733; the client names the row, the table lost it'),
(2476, 0, 2925, 100, 1, 1, 0, 1, 1, 'q385 Crocolisk Hunting x6 - creature_questitem 2476 [D0/idx0,D1/idx0]; quest_objectives 253733; the client names the row, the table lost it'),
(1663, 0, 2909, 100, 1, 1, 0, 1, 1, 'q388 The Color of Blood x10 - creature_questitem 1663 [D0/idx0,D1/idx0]; quest_objectives 254910; the client names the row, the table lost it'),
(1707, 0, 2909, 100, 1, 1, 0, 1, 1, 'q388 The Color of Blood x10 - creature_questitem 1707 [D0/idx0,D1/idx0]; quest_objectives 254910; the client names the row, the table lost it'),
(1711, 0, 2909, 100, 1, 1, 0, 1, 1, 'q388 The Color of Blood x10 - creature_questitem 1711 [D0/idx0,D1/idx0]; quest_objectives 254910; the client names the row, the table lost it'),
(1715, 0, 2909, 100, 1, 1, 0, 1, 1, 'q388 The Color of Blood x10 - creature_questitem 1715 [D0/idx0,D1/idx0]; quest_objectives 254910; the client names the row, the table lost it'),
(1716, 0, 2909, 100, 1, 1, 0, 1, 1, 'q388 The Color of Blood x10 - creature_questitem 1716 [D0/idx1,D1/idx1]; quest_objectives 254910; the client names the row, the table lost it'),
(1720, 0, 2909, 100, 1, 1, 0, 1, 1, 'q388 The Color of Blood x10 - creature_questitem 1720 [D0/idx0,D1/idx0]; quest_objectives 254910; the client names the row, the table lost it'),
(1939, 0, 3236, 100, 1, 1, 0, 1, 1, 'q443 Rot Hide Ichor x8 - creature_questitem 1939 [D0/idx0,D1/idx0]; quest_objectives 253253; the client names the row, the table lost it'),
(1940, 0, 3236, 100, 1, 1, 0, 1, 1, 'q443 Rot Hide Ichor x8 - creature_questitem 1940 [D0/idx0,D1/idx0]; quest_objectives 253253; the client names the row, the table lost it'),
(1942, 0, 3236, 100, 1, 1, 0, 1, 1, 'q443 Rot Hide Ichor x8 - creature_questitem 1942 [D0/idx0,D1/idx0]; quest_objectives 253253; the client names the row, the table lost it'),
(1766, 0, 3253, 100, 1, 1, 0, 1, 1, 'q447 A Recipe For Death x6 - creature_questitem 1766 [D0/idx1,D1/idx1]; quest_objectives 253388; the client names the row, the table lost it'),
(1797, 0, 3253, 100, 1, 1, 0, 1, 1, 'q447 A Recipe For Death x6 - creature_questitem 1797 [D0/idx1,D1/idx1]; quest_objectives 253388; the client names the row, the table lost it'),
(1780, 0, 3254, 100, 1, 1, 0, 1, 1, 'q447 A Recipe For Death x6 - creature_questitem 1780 [D0/idx0,D1/idx0]; quest_objectives 253389; the client names the row, the table lost it'),
(1781, 0, 3254, 100, 1, 1, 0, 1, 1, 'q447 A Recipe For Death x6 - creature_questitem 1781 [D0/idx0,D1/idx0]; quest_objectives 253389; the client names the row, the table lost it'),
(2089, 0, 3348, 100, 1, 1, 0, 1, 1, 'q471 Apprentice''s Duties x6 - creature_questitem 2089 [D0/idx0,D1/idx0]; quest_objectives 253481; the client names the row, the table lost it'),
(1417, 0, 3397, 100, 1, 1, 0, 1, 1, 'q484 Young Crocolisk Skins x4 - creature_questitem 1417 [D0/idx0,D1/idx0]; quest_objectives 253529; the client names the row, the table lost it'),
(2006, 0, 5220, 100, 1, 1, 0, 1, 1, 'q490 <UNUSED> x20 - creature_questitem 2006 [D0/idx0,D1/idx0]; quest_objectives 253401; the client names the row, the table lost it'),
(2007, 0, 5220, 100, 1, 1, 0, 1, 1, 'q490 <UNUSED> x20 - creature_questitem 2007 [D0/idx0,D1/idx0]; quest_objectives 253401; the client names the row, the table lost it'),
(2008, 0, 5220, 100, 1, 1, 0, 1, 1, 'q490 <UNUSED> x20 - creature_questitem 2008 [D0/idx0,D1/idx0]; quest_objectives 253401; the client names the row, the table lost it'),
(2009, 0, 5220, 100, 1, 1, 0, 1, 1, 'q490 <UNUSED> x20 - creature_questitem 2009 [D0/idx0,D1/idx0]; quest_objectives 253401; the client names the row, the table lost it'),
(2010, 0, 5220, 100, 1, 1, 0, 1, 1, 'q490 <UNUSED> x20 - creature_questitem 2010 [D0/idx0,D1/idx0]; quest_objectives 253401; the client names the row, the table lost it'),
(2011, 0, 5220, 100, 1, 1, 0, 1, 1, 'q490 <UNUSED> x20 - creature_questitem 2011 [D0/idx0,D1/idx0]; quest_objectives 253401; the client names the row, the table lost it'),
(2012, 0, 5220, 100, 1, 1, 0, 1, 1, 'q490 <UNUSED> x20 - creature_questitem 2012 [D0/idx0,D1/idx0]; quest_objectives 253401; the client names the row, the table lost it'),
(2013, 0, 5220, 100, 1, 1, 0, 1, 1, 'q490 <UNUSED> x20 - creature_questitem 2013 [D0/idx0,D1/idx0]; quest_objectives 253401; the client names the row, the table lost it'),
(2014, 0, 5220, 100, 1, 1, 0, 1, 1, 'q490 <UNUSED> x20 - creature_questitem 2014 [D0/idx0,D1/idx0]; quest_objectives 253401; the client names the row, the table lost it'),
(2152, 0, 5220, 100, 1, 1, 0, 1, 1, 'q490 <UNUSED> x20 - creature_questitem 2152 [D0/idx0,D1/idx0]; quest_objectives 253401; the client names the row, the table lost it'),
(7235, 0, 5220, 100, 1, 1, 0, 1, 1, 'q490 <UNUSED> x20 - creature_questitem 7235 [D0/idx0,D1/idx0]; quest_objectives 253401; the client names the row, the table lost it'),
(14428, 0, 5220, 100, 1, 1, 0, 1, 1, 'q490 <UNUSED> x20 - creature_questitem 14428 [D0/idx0,D1/idx0]; quest_objectives 253401; the client names the row, the table lost it'),
(14429, 0, 5220, 100, 1, 1, 0, 1, 1, 'q490 <UNUSED> x20 - creature_questitem 14429 [D0/idx0,D1/idx0]; quest_objectives 253401; the client names the row, the table lost it'),
(2242, 0, 3505, 100, 1, 1, 0, 1, 1, 'q512 [DEPRECATED] Noble Deaths x7 - creature_questitem 2242 [D0/idx0,D1/idx0]; quest_objectives 253719; the client names the row, the table lost it'),
(2243, 0, 3505, 100, 1, 1, 0, 1, 1, 'q512 [DEPRECATED] Noble Deaths x7 - creature_questitem 2243 [D0/idx0,D1/idx0]; quest_objectives 253719; the client names the row, the table lost it'),
(2245, 0, 3505, 100, 1, 1, 0, 1, 1, 'q512 [DEPRECATED] Noble Deaths x7 - creature_questitem 2245 [D0/idx0,D1/idx0]; quest_objectives 253719; the client names the row, the table lost it'),
(2246, 0, 3505, 100, 1, 1, 0, 1, 1, 'q512 [DEPRECATED] Noble Deaths x7 - creature_questitem 2246 [D0/idx0,D1/idx0]; quest_objectives 253719; the client names the row, the table lost it'),
(2247, 0, 3505, 100, 1, 1, 0, 1, 1, 'q512 [DEPRECATED] Noble Deaths x7 - creature_questitem 2247 [D0/idx0,D1/idx0]; quest_objectives 253719; the client names the row, the table lost it'),
(2319, 0, 3505, 100, 1, 1, 0, 1, 1, 'q512 [DEPRECATED] Noble Deaths x7 - creature_questitem 2319 [D0/idx0,D1/idx0]; quest_objectives 253719; the client names the row, the table lost it'),
(14221, 0, 3505, 100, 1, 1, 0, 1, 1, 'q512 [DEPRECATED] Noble Deaths x7 - creature_questitem 14221 [D0/idx0,D1/idx0]; quest_objectives 253719; the client names the row, the table lost it'),
(3241, 0, 4893, 100, 1, 1, 0, 1, 1, 'q821 Chen''s Empty Keg x5 - creature_questitem 3241 [D0/idx0,D1/idx0]; quest_objectives 254863; the client names the row, the table lost it'),
(3243, 0, 4893, 100, 1, 1, 0, 1, 1, 'q821 Chen''s Empty Keg x5 - creature_questitem 3243 [D0/idx0,D1/idx0]; quest_objectives 254863; the client names the row, the table lost it'),
(3415, 0, 4893, 100, 1, 1, 0, 1, 1, 'q821 Chen''s Empty Keg x5 - creature_questitem 3415 [D0/idx1,D1/idx1]; quest_objectives 254863; the client names the row, the table lost it'),
(3416, 0, 4893, 100, 1, 1, 0, 1, 1, 'q821 Chen''s Empty Keg x5 - creature_questitem 3416 [D0/idx0,D1/idx0]; quest_objectives 254863; the client names the row, the table lost it'),
(3425, 0, 4893, 100, 1, 1, 0, 1, 1, 'q821 Chen''s Empty Keg x5 - creature_questitem 3425 [D0/idx0,D1/idx0]; quest_objectives 254863; the client names the row, the table lost it'),
(5828, 0, 4893, 100, 1, 1, 0, 1, 1, 'q821 Chen''s Empty Keg x5 - creature_questitem 5828 [D0/idx0,D1/idx0]; quest_objectives 254863; the client names the row, the table lost it'),
(5865, 0, 4893, 100, 1, 1, 0, 1, 1, 'q821 Chen''s Empty Keg x5 - creature_questitem 5865 [D0/idx0,D1/idx0]; quest_objectives 254863; the client names the row, the table lost it'),
(946, 0, 6753, 100, 1, 1, 0, 1, 1, 'q1599 Beginnings x3 - creature_questitem 946 [D0/idx0,D1/idx0]; quest_objectives 253084; the client names the row, the table lost it'),
(4248, 0, 11507, 100, 1, 1, 0, 1, 1, 'q4323 <NYI> <TXT> Get those Hyenas!!! x7 - creature_questitem 4248 [D0/idx0,D1/idx0]; quest_objectives 258293; the client names the row, the table lost it'),
(4249, 0, 11507, 100, 1, 1, 0, 1, 1, 'q4323 <NYI> <TXT> Get those Hyenas!!! x7 - creature_questitem 4249 [D0/idx0,D1/idx0]; quest_objectives 258293; the client names the row, the table lost it'),
(16975, 0, 23352, 100, 1, 1, 0, 1, 1, 'q9377 Thirsting For Power x1 - creature_questitem 16975 [D0/idx0,D1/idx0]; quest_objectives 255299; the client names the row, the table lost it'),
(6072, 0, 45476, 100, 1, 1, 0, 1, 1, 'q9522,9536,26445,26449 Never Again! x1 - creature_questitem 6072 [D0/idx0,D1/idx0]; quest_objectives 263672,262517,251917,267524; the client names the row, the table lost it'),
(17300, 0, 45477, 100, 1, 1, 0, 1, 1, 'q9522,9536,26445,26449 Never Again! x1 - creature_questitem 17300 [D0/idx0,D1/idx0]; quest_objectives 263671,262516,251916,267523; the client names the row, the table lost it'),
(18456, 0, 25850, 100, 1, 1, 0, 1, 1, 'q10032 Artifacts from Tuurem x6 - creature_questitem 18456 [D0/idx0,D1/idx0]; quest_objectives 262106; the client names the row, the table lost it'),
(18457, 0, 25850, 100, 1, 1, 0, 1, 1, 'q10032 Artifacts from Tuurem x6 - creature_questitem 18457 [D0/idx0,D1/idx0]; quest_objectives 262106; the client names the row, the table lost it'),
(23945, 0, 33111, 100, 1, 1, 0, 1, 1, 'q11179 [Temporarily Deprecated Awaiting a New Mob]Finlay Is Gutless x7 - creature_questitem 23945 [D0/idx0,D1/idx0]; quest_objectives 255336; the client names the row, the table lost it'),
(26517, 0, 35840, 100, 1, 1, 0, 1, 1, 'q12018,36873 DEPRECATED x2 - creature_questitem 26517 [D0/idx0,D1/idx0]; quest_objectives 262726,275343; the client names the row, the table lost it'),
(3928, 0, 45071, 100, 1, 1, 0, 1, 1, 'q13651 Needs a Little Oil x5 - creature_questitem 3928 [D0/idx0,D1/idx0]; quest_objectives 262825; the client names the row, the table lost it'),
(3816, 0, 46392, 100, 1, 1, 0, 1, 1, 'q13920 Before You Go... x5 - creature_questitem 3816 [D0/idx0,D1/idx0]; quest_objectives 265969; the client names the row, the table lost it'),
(3743, 0, 46741, 100, 1, 1, 0, 1, 1, 'q13967 Thinning the... Herd? x15 - creature_questitem 3743 [D0/idx1,D1/idx1]; quest_objectives 266697; the client names the row, the table lost it'),
(3745, 0, 46741, 100, 1, 1, 0, 1, 1, 'q13967 Thinning the... Herd? x15 - creature_questitem 3745 [D0/idx1,D1/idx1]; quest_objectives 266697; the client names the row, the table lost it'),
(3746, 0, 46741, 100, 1, 1, 0, 1, 1, 'q13967 Thinning the... Herd? x15 - creature_questitem 3746 [D0/idx1,D1/idx1]; quest_objectives 266697; the client names the row, the table lost it'),
(3749, 0, 46741, 100, 1, 1, 0, 1, 1, 'q13967 Thinning the... Herd? x15 - creature_questitem 3749 [D0/idx1,D1/idx1]; quest_objectives 266697; the client names the row, the table lost it'),
(3750, 0, 46741, 100, 1, 1, 0, 1, 1, 'q13967 Thinning the... Herd? x15 - creature_questitem 3750 [D0/idx1,D1/idx1]; quest_objectives 266697; the client names the row, the table lost it'),
(4663, 0, 49008, 100, 1, 1, 0, 1, 1, 'q14232,14362 Ears Are Burning x25 - creature_questitem 4663 [D0/idx0,D1/idx0]; quest_objectives 258708,263084; the client names the row, the table lost it'),
(4664, 0, 49008, 100, 1, 1, 0, 1, 1, 'q14232,14362 Ears Are Burning x25 - creature_questitem 4664 [D0/idx0,D1/idx0]; quest_objectives 258708,263084; the client names the row, the table lost it'),
(4665, 0, 49008, 100, 1, 1, 0, 1, 1, 'q14232,14362 Ears Are Burning x25 - creature_questitem 4665 [D0/idx0,D1/idx0]; quest_objectives 258708,263084; the client names the row, the table lost it'),
(4666, 0, 49008, 100, 1, 1, 0, 1, 1, 'q14232,14362 Ears Are Burning x25 - creature_questitem 4666 [D0/idx0,D1/idx0]; quest_objectives 258708,263084; the client names the row, the table lost it'),
(4667, 0, 49008, 100, 1, 1, 0, 1, 1, 'q14232,14362 Ears Are Burning x25 - creature_questitem 4667 [D0/idx0,D1/idx0]; quest_objectives 258708,263084; the client names the row, the table lost it'),
(6375, 0, 49068, 100, 1, 1, 0, 1, 1, 'q14249 Shear Will x80 - creature_questitem 6375 [D0/idx1,D1/idx1]; quest_objectives 266635; the client names the row, the table lost it'),
(6377, 0, 49068, 100, 1, 1, 0, 1, 1, 'q14249 Shear Will x80 - creature_questitem 6377 [D0/idx1,D1/idx1]; quest_objectives 266635; the client names the row, the table lost it'),
(4696, 0, 49026, 100, 1, 1, 0, 1, 1, 'q14251 New Beginnings x15 - creature_questitem 4696 [D0/idx1,D1/idx1]; quest_objectives 265658; the client names the row, the table lost it'),
(4728, 0, 49030, 100, 1, 1, 0, 1, 1, 'q14252 Good Gold For Bad Tail x15 - creature_questitem 4728 [D0/idx0,D1/idx0]; quest_objectives 265999; the client names the row, the table lost it'),
(4692, 0, 49032, 100, 1, 1, 0, 1, 1, 'q14253 Fletch Me Some Plumage! x25 - creature_questitem 4692 [D0/idx0,D1/idx0]; quest_objectives 263812; the client names the row, the table lost it'),
(4711, 0, 49056, 100, 1, 1, 0, 1, 1, 'q14257 Slitherblade Slaughter x10 - creature_questitem 4711 [D0/idx1,D1/idx1]; quest_objectives 265880; the client names the row, the table lost it'),
(4712, 0, 49058, 100, 1, 1, 0, 1, 1, 'q14257 Slitherblade Slaughter x30 - creature_questitem 4712 [D0/idx1,D1/idx1]; quest_objectives 265881; the client names the row, the table lost it'),
(4713, 0, 49060, 100, 1, 1, 0, 1, 1, 'q14257 Slitherblade Slaughter x4 - creature_questitem 4713 [D0/idx1,D1/idx1]; quest_objectives 265882; the client names the row, the table lost it'),
(4701, 0, 49195, 100, 1, 1, 0, 1, 1, 'q14339 Delivery Device x3 - creature_questitem 4701 [D0/idx1,D1/idx1]; quest_objectives 254786; the client names the row, the table lost it'),
(11562, 0, 49222, 100, 1, 1, 0, 1, 1, 'q14379 Rock Lobstrock! x7 - creature_questitem 11562 [D0/idx0,D1/idx0]; quest_objectives 256067; the client names the row, the table lost it'),
(11563, 0, 49222, 100, 1, 1, 0, 1, 1, 'q14379 Rock Lobstrock! x7 - creature_questitem 11563 [D0/idx0,D1/idx0]; quest_objectives 256067; the client names the row, the table lost it'),
(2952, 0, 49699, 100, 1, 1, 0, 1, 1, 'q14454,24446 The Captured Sunwalker x1 - creature_questitem 2952 [D0/idx0,D1/idx0]; quest_objectives 259296,262761; the client names the row, the table lost it'),
(6551, 0, 50371, 100, 1, 1, 0, 1, 1, 'q24691 Peculiar Delicacies x96 - creature_questitem 6551 [D0/idx3,D1/idx3]; quest_objectives 267227; the client names the row, the table lost it'),
(6552, 0, 50371, 100, 1, 1, 0, 1, 1, 'q24691 Peculiar Delicacies x96 - creature_questitem 6552 [D0/idx3,D1/idx3]; quest_objectives 267227; the client names the row, the table lost it'),
(6553, 0, 50371, 100, 1, 1, 0, 1, 1, 'q24691 Peculiar Delicacies x96 - creature_questitem 6553 [D0/idx3,D1/idx3]; quest_objectives 267227; the client names the row, the table lost it'),
(6554, 0, 50371, 100, 1, 1, 0, 1, 1, 'q24691 Peculiar Delicacies x96 - creature_questitem 6554 [D0/idx3,D1/idx3]; quest_objectives 267227; the client names the row, the table lost it'),
(6555, 0, 50371, 100, 1, 1, 0, 1, 1, 'q24691 Peculiar Delicacies x96 - creature_questitem 6555 [D0/idx3,D1/idx3]; quest_objectives 267227; the client names the row, the table lost it'),
(6582, 0, 50371, 100, 1, 1, 0, 1, 1, 'q24691 Peculiar Delicacies x96 - creature_questitem 6582 [D0/idx3,D1/idx3]; quest_objectives 267227; the client names the row, the table lost it'),
(5455, 0, 52041, 100, 1, 1, 0, 1, 1, 'q24957 Get The Centipaarty Started x20 - creature_questitem 5455 [D0/idx0,D1/idx0]; quest_objectives 266126; the client names the row, the table lost it'),
(5456, 0, 52041, 100, 1, 1, 0, 1, 1, 'q24957 Get The Centipaarty Started x20 - creature_questitem 5456 [D0/idx0,D1/idx0]; quest_objectives 266126; the client names the row, the table lost it'),
(5457, 0, 52041, 100, 1, 1, 0, 1, 1, 'q24957 Get The Centipaarty Started x20 - creature_questitem 5457 [D0/idx0,D1/idx0]; quest_objectives 266126; the client names the row, the table lost it'),
(5458, 0, 52041, 100, 1, 1, 0, 1, 1, 'q24957 Get The Centipaarty Started x20 - creature_questitem 5458 [D0/idx0,D1/idx0]; quest_objectives 266126; the client names the row, the table lost it'),
(5459, 0, 52041, 100, 1, 1, 0, 1, 1, 'q24957 Get The Centipaarty Started x20 - creature_questitem 5459 [D0/idx0,D1/idx0]; quest_objectives 266126; the client names the row, the table lost it'),
(5460, 0, 52041, 100, 1, 1, 0, 1, 1, 'q24957 Get The Centipaarty Started x20 - creature_questitem 5460 [D0/idx0,D1/idx0]; quest_objectives 266126; the client names the row, the table lost it'),
(3240, 0, 52198, 100, 1, 1, 0, 1, 1, 'q25042 Marching On Our Stomachs x4 - creature_questitem 3240 [D0/idx0,D1/idx0]; quest_objectives 266631; the client names the row, the table lost it'),
(5419, 0, 52473, 100, 1, 1, 0, 1, 1, 'q25113 [DEPRECATED]Scorpid Poaching: Dunestalkers x12 - creature_questitem 5419 [D0/idx1,D1/idx1]; quest_objectives 265793; the client names the row, the table lost it'),
(5420, 0, 52474, 100, 1, 1, 0, 1, 1, 'q25114 [DEPRECATED]Basilisk Poaching: Gazer Guts x12 - creature_questitem 5420 [D0/idx2,D1/idx2]; quest_objectives 265978; the client names the row, the table lost it'),
(5427, 0, 52476, 100, 1, 1, 0, 1, 1, 'q25116 [DEPRECATED]Hyena Poaching: Rabid Livers x12 - creature_questitem 5427 [D0/idx1,D1/idx1]; quest_objectives 265803; the client names the row, the table lost it'),
(39363, 0, 52531, 100, 1, 1, 0, 1, 1, 'q25202 The Fastest Way to His Heart x1 - creature_questitem 39363 [D0/idx0,D1/idx0]; quest_objectives 255277; the client names the row, the table lost it'),
(5236, 0, 52832, 100, 1, 1, 0, 1, 1, 'q25341,25401 The Gordunni Orb x1 - creature_questitem 5236 [D0/idx0,D1/idx0]; quest_objectives 252637,253051; the client names the row, the table lost it'),
(5240, 0, 52832, 100, 1, 1, 0, 1, 1, 'q25341,25401 The Gordunni Orb x1 - creature_questitem 5240 [D0/idx0,D1/idx0]; quest_objectives 252637,253051; the client names the row, the table lost it'),
(11915, 0, 56042, 100, 1, 1, 0, 1, 1, 'q25837 A Proper Peace Offerin'' x10 - creature_questitem 11915 [D0/idx0,D1/idx0]; quest_objectives 266565; the client names the row, the table lost it'),
(11917, 0, 56042, 100, 1, 1, 0, 1, 1, 'q25837 A Proper Peace Offerin'' x10 - creature_questitem 11917 [D0/idx0,D1/idx0]; quest_objectives 266565; the client names the row, the table lost it'),
(11918, 0, 56042, 100, 1, 1, 0, 1, 1, 'q25837 A Proper Peace Offerin'' x10 - creature_questitem 11918 [D0/idx0,D1/idx0]; quest_objectives 266565; the client names the row, the table lost it'),
(4008, 0, 56796, 100, 1, 1, 0, 1, 1, 'q26060 Da Voodoo: Stormer Heart x1 - creature_questitem 4008 [D0/idx0,D1/idx0]; quest_objectives 258407; the client names the row, the table lost it'),
(117, 0, 57755, 100, 1, 1, 0, 1, 1, 'q26213 Hot On the Trail: The Riverpaw Clan x1 - creature_questitem 117 [D0/idx0,D1/idx0]; quest_objectives 265839; the client names the row, the table lost it'),
(500, 0, 57755, 100, 1, 1, 0, 1, 1, 'q26213 Hot On the Trail: The Riverpaw Clan x1 - creature_questitem 500 [D0/idx0,D1/idx0]; quest_objectives 265839; the client names the row, the table lost it'),
(126, 0, 57756, 100, 1, 1, 0, 1, 1, 'q26214 Hot On the Trail: Murlocs x1 - creature_questitem 126 [D0/idx0,D1/idx0]; quest_objectives 265948; the client names the row, the table lost it'),
(515, 0, 57756, 100, 1, 1, 0, 1, 1, 'q26214 Hot On the Trail: Murlocs x1 - creature_questitem 515 [D0/idx0,D1/idx0]; quest_objectives 265948; the client names the row, the table lost it'),
(1061, 0, 58179, 100, 1, 1, 0, 1, 1, 'q26330,26747 A Physical Specimen x1 - creature_questitem 1061 [D0/idx0,D1/idx0]; quest_objectives 256608,254740; the client names the row, the table lost it'),
(667, 0, 58201, 100, 1, 1, 0, 1, 1, 'q26332 Skullsplitter Mojo x6 - creature_questitem 667 [D0/idx2,D1/idx2]; quest_objectives 265461; the client names the row, the table lost it'),
(696, 0, 58201, 100, 1, 1, 0, 1, 1, 'q26332 Skullsplitter Mojo x6 - creature_questitem 696 [D0/idx2,D1/idx2]; quest_objectives 265461; the client names the row, the table lost it'),
(780, 0, 58201, 100, 1, 1, 0, 1, 1, 'q26332 Skullsplitter Mojo x6 - creature_questitem 780 [D0/idx3,D1/idx3]; quest_objectives 265461; the client names the row, the table lost it'),
(1550, 0, 58880, 100, 1, 1, 0, 1, 1, 'q26493 There''s Somebody Out There Who Wants It x7 - creature_questitem 1550 [D0/idx1,D1/idx1]; quest_objectives 266698; the client names the row, the table lost it'),
(1551, 0, 58880, 100, 1, 1, 0, 1, 1, 'q26493 There''s Somebody Out There Who Wants It x7 - creature_questitem 1551 [D0/idx2,D1/idx2]; quest_objectives 266698; the client names the row, the table lost it'),
(703, 0, 59522, 100, 1, 1, 0, 1, 1, 'q26693 The Dark Tower x1 - creature_questitem 703 [D0/idx0,D1/idx0]; quest_objectives 267017; the client names the row, the table lost it'),
(689, 0, 60213, 100, 1, 1, 0, 1, 1, 'q26733 Control Sample x7 - creature_questitem 689 [D0/idx1,D1/idx1]; quest_objectives 266388; the client names the row, the table lost it'),
(11321, 0, 60499, 100, 1, 1, 0, 1, 1, 'q26862 Elemental Tampering x6 - creature_questitem 11321 [D0/idx0,D1/idx0]; quest_objectives 254714; the client names the row, the table lost it'),
(1824, 0, 60760, 100, 1, 1, 0, 1, 1, 'q26999 A New Era for the Plaguelands x4 - creature_questitem 1824 [D0/idx0,D1/idx0]; quest_objectives 264900; the client names the row, the table lost it'),
(1822, 0, 60761, 100, 1, 1, 0, 1, 1, 'q26999 A New Era for the Plaguelands x4 - creature_questitem 1822 [D0/idx0,D1/idx0]; quest_objectives 264901; the client names the row, the table lost it'),
(1817, 0, 60763, 100, 1, 1, 0, 1, 1, 'q26999 A New Era for the Plaguelands x4 - creature_questitem 1817 [D0/idx0,D1/idx0]; quest_objectives 264903; the client names the row, the table lost it'),
(7327, 0, 60756, 100, 1, 1, 0, 1, 1, 'q27029 Cure the Scourge x20 - creature_questitem 7327 [D0/idx0,D1/idx0]; quest_objectives 266448; the client names the row, the table lost it'),
(7328, 0, 60756, 100, 1, 1, 0, 1, 1, 'q27029 Cure the Scourge x20 - creature_questitem 7328 [D0/idx0,D1/idx0]; quest_objectives 266448; the client names the row, the table lost it'),
(7329, 0, 60756, 100, 1, 1, 0, 1, 1, 'q27029 Cure the Scourge x20 - creature_questitem 7329 [D0/idx0,D1/idx0]; quest_objectives 266448; the client names the row, the table lost it'),
(7332, 0, 60756, 100, 1, 1, 0, 1, 1, 'q27029 Cure the Scourge x20 - creature_questitem 7332 [D0/idx0,D1/idx0]; quest_objectives 266448; the client names the row, the table lost it'),
(7333, 0, 60756, 100, 1, 1, 0, 1, 1, 'q27029 Cure the Scourge x20 - creature_questitem 7333 [D0/idx0,D1/idx0]; quest_objectives 266448; the client names the row, the table lost it'),
(7334, 0, 60756, 100, 1, 1, 0, 1, 1, 'q27029 Cure the Scourge x20 - creature_questitem 7334 [D0/idx0,D1/idx0]; quest_objectives 266448; the client names the row, the table lost it'),
(7335, 0, 60756, 100, 1, 1, 0, 1, 1, 'q27029 Cure the Scourge x20 - creature_questitem 7335 [D0/idx0,D1/idx0]; quest_objectives 266448; the client names the row, the table lost it'),
(7337, 0, 60756, 100, 1, 1, 0, 1, 1, 'q27029 Cure the Scourge x20 - creature_questitem 7337 [D0/idx0,D1/idx0]; quest_objectives 266448; the client names the row, the table lost it'),
(1783, 0, 60863, 100, 1, 1, 0, 1, 1, 'q27171 Ambushed! x4 - creature_questitem 1783 [D0/idx1,D1/idx1]; quest_objectives 265813; the client names the row, the table lost it'),
(1784, 0, 60863, 100, 1, 1, 0, 1, 1, 'q27171 Ambushed! x4 - creature_questitem 1784 [D0/idx0,D1/idx0]; quest_objectives 265813; the client names the row, the table lost it'),
(1783, 0, 60864, 100, 1, 1, 0, 1, 1, 'q27171 Ambushed! x4 - creature_questitem 1783 [D0/idx0,D1/idx0]; quest_objectives 265814; the client names the row, the table lost it'),
(1784, 0, 60864, 100, 1, 1, 0, 1, 1, 'q27171 Ambushed! x4 - creature_questitem 1784 [D0/idx1,D1/idx1]; quest_objectives 265814; the client names the row, the table lost it'),
(3887, 0, 60885, 100, 1, 1, 0, 1, 1, 'q27337,27365 A Fitting Weapon x1 - creature_questitem 3887 [D0/idx1,D1/idx1]; quest_objectives 266004,255568; the client names the row, the table lost it'),
(4278, 0, 60879, 100, 1, 1, 0, 1, 1, 'q27343,27361,27362,27363,27403,27434,27435,27436,27437,27439,27441 (11 quests) x1 - creature_questitem 4278 [D0/idx1,D1/idx1]; quest_objectives 266164,254276,254529,254769,266708,254547,254575,266808,266666,254171,264820; client-named loot row lost'),
(4278, 0, 60880, 100, 1, 1, 0, 1, 1, 'q27351,27396 A Royal Reward x1 - creature_questitem 4278 [D0/idx0,D1/idx0]; quest_objectives 266358,263438; the client names the row, the table lost it'),
(3927, 0, 60881, 100, 1, 1, 0, 1, 1, 'q27353,27397 Blessings of the Elements x1 - creature_questitem 3927 [D0/idx1,D1/idx1]; quest_objectives 266254,266790; the client names the row, the table lost it'),
(46963, 0, 60881, 100, 1, 1, 0, 1, 1, 'q27353,27397 Blessings of the Elements x1 - creature_questitem 46963 [D0/idx1,D1/idx1]; quest_objectives 266254,266790; the client names the row, the table lost it'),
(3887, 0, 60878, 100, 1, 1, 0, 1, 1, 'q27354,27400 Mastering the Arcane x1 - creature_questitem 3887 [D0/idx0,D1/idx0]; quest_objectives 266393,266932; the client names the row, the table lost it'),
(10463, 0, 60975, 100, 1, 1, 0, 1, 1, 'q27359 Argent Reinforcements x4 - creature_questitem 10463 [D0/idx1,D1/idx1]; quest_objectives 251890; the client names the row, the table lost it'),
(10464, 0, 60975, 100, 1, 1, 0, 1, 1, 'q27359 Argent Reinforcements x4 - creature_questitem 10464 [D0/idx0,D1/idx0]; quest_objectives 251890; the client names the row, the table lost it'),
(8555, 0, 60983, 100, 1, 1, 0, 1, 1, 'q27368 Just Encased x8 - creature_questitem 8555 [D0/idx0,D1/idx0]; quest_objectives 257637; the client names the row, the table lost it'),
(8556, 0, 60983, 100, 1, 1, 0, 1, 1, 'q27368 Just Encased x8 - creature_questitem 8556 [D0/idx0,D1/idx0]; quest_objectives 257637; the client names the row, the table lost it'),
(8557, 0, 60983, 100, 1, 1, 0, 1, 1, 'q27368 Just Encased x8 - creature_questitem 8557 [D0/idx0,D1/idx0]; quest_objectives 257637; the client names the row, the table lost it'),
(8558, 0, 60983, 100, 1, 1, 0, 1, 1, 'q27368 Just Encased x8 - creature_questitem 8558 [D0/idx0,D1/idx0]; quest_objectives 257637; the client names the row, the table lost it'),
(8596, 0, 60986, 100, 1, 1, 0, 1, 1, 'q27372 A Gift For Fiona x10 - creature_questitem 8596 [D0/idx0,D1/idx0]; quest_objectives 251766; the client names the row, the table lost it'),
(8598, 0, 60986, 100, 1, 1, 0, 1, 1, 'q27372 A Gift For Fiona x10 - creature_questitem 8598 [D0/idx0,D1/idx0]; quest_objectives 251766; the client names the row, the table lost it'),
(8548, 0, 61280, 100, 1, 1, 0, 1, 1, 'q27452 Dark Garb x1 - creature_questitem 8548 [D0/idx0,D1/idx0]; quest_objectives 266529; the client names the row, the table lost it'),
(8551, 0, 61280, 100, 1, 1, 0, 1, 1, 'q27452 Dark Garb x1 - creature_questitem 8551 [D0/idx0,D1/idx0]; quest_objectives 266529; the client names the row, the table lost it'),
(8548, 0, 61281, 100, 1, 1, 0, 1, 1, 'q27452 Dark Garb x1 - creature_questitem 8548 [D0/idx1,D1/idx1]; quest_objectives 266530; the client names the row, the table lost it'),
(8551, 0, 61281, 100, 1, 1, 0, 1, 1, 'q27452 Dark Garb x1 - creature_questitem 8551 [D0/idx1,D1/idx1]; quest_objectives 266530; the client names the row, the table lost it'),
(8560, 0, 61313, 100, 1, 1, 0, 1, 1, 'q27479 Righteous Indignation x30 - creature_questitem 8560 [D0/idx0,D1/idx0]; quest_objectives 257143; the client names the row, the table lost it'),
(8561, 0, 61313, 100, 1, 1, 0, 1, 1, 'q27479 Righteous Indignation x30 - creature_questitem 8561 [D0/idx0,D1/idx0]; quest_objectives 257143; the client names the row, the table lost it'),
(8562, 0, 61313, 100, 1, 1, 0, 1, 1, 'q27479 Righteous Indignation x30 - creature_questitem 8562 [D0/idx0,D1/idx0]; quest_objectives 257143; the client names the row, the table lost it'),
(10822, 0, 61313, 100, 1, 1, 0, 1, 1, 'q27479 Righteous Indignation x30 - creature_questitem 10822 [D0/idx1,D1/idx1]; quest_objectives 257143; the client names the row, the table lost it'),
(12261, 0, 61313, 100, 1, 1, 0, 1, 1, 'q27479 Righteous Indignation x30 - creature_questitem 12261 [D0/idx0,D1/idx0]; quest_objectives 257143; the client names the row, the table lost it'),
(10822, 0, 61315, 100, 1, 1, 0, 1, 1, 'q27481 Out of the Ziggurat x1 - creature_questitem 10822 [D0/idx0,D1/idx0]; quest_objectives 257313; the client names the row, the table lost it'),
(8523, 0, 61372, 100, 1, 1, 0, 1, 1, 'q27539 Add ''em to the Pile x16 - creature_questitem 8523 [D0/idx0,D1/idx0]; quest_objectives 265456; the client names the row, the table lost it'),
(8524, 0, 61372, 100, 1, 1, 0, 1, 1, 'q27539 Add ''em to the Pile x16 - creature_questitem 8524 [D0/idx0,D1/idx0]; quest_objectives 265456; the client names the row, the table lost it'),
(7023, 0, 62053, 100, 1, 1, 0, 1, 1, 'q27673,27682 It''s What''s Inside That Counts x1 - creature_questitem 7023 [D0/idx0,D1/idx0]; quest_objectives 266704,266755; the client names the row, the table lost it'),
(7206, 0, 62055, 100, 1, 1, 0, 1, 1, 'q27673,27682 It''s What''s Inside That Counts x1 - creature_questitem 7206 [D0/idx0,D1/idx0]; quest_objectives 266705,266756; the client names the row, the table lost it'),
(2725, 0, 62390, 100, 1, 1, 0, 1, 1, 'q27766 Second Sample: Whelps x10 - creature_questitem 2725 [D0/idx0,D1/idx0]; quest_objectives 265298; the client names the row, the table lost it'),
(2739, 0, 62650, 100, 1, 1, 0, 1, 1, 'q27877 The Morons'' League x15 - creature_questitem 2739 [D0/idx1,D1/idx1]; quest_objectives 254567; the client names the row, the table lost it'),
(2740, 0, 62650, 100, 1, 1, 0, 1, 1, 'q27877 The Morons'' League x15 - creature_questitem 2740 [D0/idx1,D1/idx1]; quest_objectives 254567; the client names the row, the table lost it'),
(2742, 0, 62650, 100, 1, 1, 0, 1, 1, 'q27877 The Morons'' League x15 - creature_questitem 2742 [D0/idx0,D1/idx0]; quest_objectives 254567; the client names the row, the table lost it'),
(2743, 0, 62650, 100, 1, 1, 0, 1, 1, 'q27877 The Morons'' League x15 - creature_questitem 2743 [D0/idx0,D1/idx0]; quest_objectives 254567; the client names the row, the table lost it'),
(9318, 0, 62914, 100, 1, 1, 0, 1, 1, 'q28032 The Mysteries of the Fire-Gizzard x6 - creature_questitem 9318 [D0/idx0,D1/idx0]; quest_objectives 267357; the client names the row, the table lost it'),
(9691, 0, 63135, 100, 1, 1, 0, 1, 1, 'q28177,28419 Stocking Up x5 - creature_questitem 9691 [D0/idx0,D1/idx0]; quest_objectives 252890,257755; the client names the row, the table lost it'),
(9690, 0, 63136, 100, 1, 1, 0, 1, 1, 'q28178,28420 A Future Project x11 - creature_questitem 9690 [D0/idx0,D1/idx0]; quest_objectives 252857,257732; the client names the row, the table lost it'),
(9697, 0, 63136, 100, 1, 1, 0, 1, 1, 'q28178,28420 A Future Project x11 - creature_questitem 9697 [D0/idx0,D1/idx0]; quest_objectives 252857,257732; the client names the row, the table lost it'),
(7028, 0, 63134, 100, 1, 1, 0, 1, 1, 'q28181,28423 Warlocks Have the Neatest Stuff x1 - creature_questitem 7028 [D0/idx0,D1/idx0]; quest_objectives 252835,257743; the client names the row, the table lost it'),
(7032, 0, 63421, 100, 1, 1, 0, 1, 1, 'q28311,28443 Blackened Ashes x9 - creature_questitem 7032 [D0/idx0,D1/idx0]; quest_objectives 253128,258880; the client names the row, the table lost it'),
(9024, 0, 63469, 100, 1, 1, 0, 1, 1, 'q28343 The Breath of Cenarius x1 - creature_questitem 9024 [D0/idx0,D1/idx0]; quest_objectives 251824; the client names the row, the table lost it'),
(9462, 0, 63695, 100, 1, 1, 0, 1, 1, 'q28364 The Chieftain''s Key x1 - creature_questitem 9462 [D0/idx0,D1/idx0]; quest_objectives 254956; the client names the row, the table lost it'),
(9033, 0, 64302, 100, 1, 1, 0, 1, 1, 'q28393,28457 A Dangerous Alliance x1 - creature_questitem 9033 [D0/idx0,D1/idx0]; quest_objectives 252268,260702; the client names the row, the table lost it'),
(8983, 0, 64303, 100, 1, 1, 0, 1, 1, 'q28394,28461 The Golem Lord''s Creations x1 - creature_questitem 8983 [D0/idx0,D1/idx0]; quest_objectives 252361,260861; the client names the row, the table lost it'),
(8906, 0, 64304, 100, 1, 1, 0, 1, 1, 'q28394,28461 The Golem Lord''s Creations x5 - creature_questitem 8906 [D0/idx0,D1/idx0]; quest_objectives 252362,260862; the client names the row, the table lost it'),
(8907, 0, 64304, 100, 1, 1, 0, 1, 1, 'q28394,28461 The Golem Lord''s Creations x5 - creature_questitem 8907 [D0/idx0,D1/idx0]; quest_objectives 252362,260862; the client names the row, the table lost it'),
(9024, 0, 64305, 100, 1, 1, 0, 1, 1, 'q28398,28458 The Pyromancer''s Grimoire x1 - creature_questitem 9024 [D0/idx1,D1/idx1]; quest_objectives 252341,260783; the client names the row, the table lost it'),
(24239, 0, 69264, 100, 1, 1, 0, 1, 1, 'q29186 The Hex Lord''s Fetish x1 - creature_questitem 24239 [D0/idx0,D1/idx0]; quest_objectives 256378; the client names the row, the table lost it'),
(53090, 0, 69723, 100, 1, 1, 0, 1, 1, 'q29256 [DEPRECATED] Eat Your Heart Out x3 - creature_questitem 53090 [D0/idx0,D1/idx0]; quest_objectives 256727; the client names the row, the table lost it'),
(17381, 0, 73200, 100, 1, 1, 0, 1, 1, 'q29535,29538 Make Them Bleed x1 - creature_questitem 17381 [D0/idx1,D1/idx1]; quest_objectives 252493,253744; the client names the row, the table lost it'),
(18621, 0, 73200, 100, 1, 1, 0, 1, 1, 'q29535,29538 Make Them Bleed x1 - creature_questitem 18621 [D0/idx1]; quest_objectives 252493,253744; the client names the row, the table lost it'),
(17991, 0, 72118, 100, 1, 1, 0, 1, 1, 'q29565 The Heart of the Matter x1 - creature_questitem 17991 [D0/idx0,D1/idx0]; quest_objectives 257465; the client names the row, the table lost it'),
(19895, 0, 72118, 100, 1, 1, 0, 1, 1, 'q29565 The Heart of the Matter x1 - creature_questitem 19895 [D0/idx0]; quest_objectives 257465; the client names the row, the table lost it'),
(19894, 0, 72119, 100, 1, 1, 0, 1, 1, 'q29565 The Heart of the Matter x1 - creature_questitem 17942,19894 [D0/idx0,D1/idx0,D2/idx0,D0/idx1]; quest_objectives 257466; the client names the row, the table lost it'),
(18105, 0, 72125, 100, 1, 1, 0, 1, 1, 'q29569 Warlord Kalithresh''s Prized Possession x1 - creature_questitem 18105 [D0/idx0,D1/idx0]; quest_objectives 259014; the client names the row, the table lost it'),
(20168, 0, 72125, 100, 1, 1, 0, 1, 1, 'q29569 Warlord Kalithresh''s Prized Possession x1 - creature_questitem 20168 [D0/idx0]; quest_objectives 259014; the client names the row, the table lost it'),
(18341, 0, 72126, 100, 1, 1, 0, 1, 1, 'q29574 Intriguing Specimens x1 - creature_questitem 18341 [D0/idx0,D1/idx0]; quest_objectives 262197; the client names the row, the table lost it'),
(20267, 0, 72126, 100, 1, 1, 0, 1, 1, 'q29574 Intriguing Specimens x1 - creature_questitem 20267 [D0/idx0]; quest_objectives 262197; the client names the row, the table lost it'),
(18343, 0, 72127, 100, 1, 1, 0, 1, 1, 'q29574 Intriguing Specimens x1 - creature_questitem 18343 [D0/idx0,D1/idx0]; quest_objectives 262198; the client names the row, the table lost it'),
(20268, 0, 72127, 100, 1, 1, 0, 1, 1, 'q29574 Intriguing Specimens x1 - creature_questitem 20268 [D0/idx0]; quest_objectives 262198; the client names the row, the table lost it'),
(19428, 0, 72480, 100, 1, 1, 0, 1, 1, 'q29607 Eyes of Desire x3 - creature_questitem 19428,20688 [D0/idx0,D1/idx0,D0/idx0]; quest_objectives 252203; the client names the row, the table lost it'),
(17796, 0, 72574, 100, 1, 1, 0, 1, 1, 'q29614 Containment is Key x1 - creature_questitem 17796 [D0/idx0,D1/idx0]; quest_objectives 258800; the client names the row, the table lost it'),
(20630, 0, 72574, 100, 1, 1, 0, 1, 1, 'q29614 Containment is Key x1 - creature_questitem 20630 [D0/idx0]; quest_objectives 258800; the client names the row, the table lost it'),
(16809, 0, 72597, 100, 1, 1, 0, 1, 1, 'q29655,29656 A Very Special Cloth x1 - creature_questitem 16809 [D0/idx0,D1/idx0]; quest_objectives 265627,265638; the client names the row, the table lost it'),
(20596, 0, 72597, 100, 1, 1, 0, 1, 1, 'q29655,29656 A Very Special Cloth x1 - creature_questitem 20596 [D0/idx1]; quest_objectives 265627,265638; the client names the row, the table lost it'),
(17980, 0, 72706, 100, 1, 1, 0, 1, 1, 'q29667 Culling the Herd x1 - creature_questitem 17980 [D0/idx0,D1/idx0]; quest_objectives 252142; the client names the row, the table lost it'),
(21559, 0, 72706, 100, 1, 1, 0, 1, 1, 'q29667 Culling the Herd x1 - creature_questitem 21559 [D0/idx0]; quest_objectives 252142; the client names the row, the table lost it'),
(24744, 0, 73084, 100, 1, 1, 0, 1, 1, 'q29686 A Radical Notion x1 - creature_questitem 24744 [D0/idx0,D1/idx0]; quest_objectives 264705; the client names the row, the table lost it'),
(25573, 0, 73084, 100, 1, 1, 0, 1, 1, 'q29686 A Radical Notion x1 - creature_questitem 25573 [D0/idx0]; quest_objectives 264705; the client names the row, the table lost it'),
(28684, 0, 74616, 100, 1, 1, 0, 1, 1, 'q29811 The Gatewatcher''s Talisman x1 - creature_questitem 28684 [D0/idx0,D1/idx0]; quest_objectives 262472; the client names the row, the table lost it'),
(31612, 0, 74616, 100, 1, 1, 0, 1, 1, 'q29811 The Gatewatcher''s Talisman x1 - creature_questitem 31612 [D0/idx0]; quest_objectives 262472; the client names the row, the table lost it'),
(27483, 0, 74755, 100, 1, 1, 0, 1, 1, 'q29828 What the Scourge Dred x1 - creature_questitem 27483 [D0/idx0,D1/idx0]; quest_objectives 263768; the client names the row, the table lost it'),
(31349, 0, 74755, 100, 1, 1, 0, 1, 1, 'q29828 What the Scourge Dred x1 - creature_questitem 31349 [D0/idx0]; quest_objectives 263768; the client names the row, the table lost it'),
(27975, 0, 74830, 100, 1, 1, 0, 1, 1, 'q29848 The Forlorn Watcher x1 - creature_questitem 27975 [D0/idx0,D1/idx0]; quest_objectives 252882; the client names the row, the table lost it'),
(31384, 0, 74830, 100, 1, 1, 0, 1, 1, 'q29848 The Forlorn Watcher x1 - creature_questitem 31384 [D0/idx0]; quest_objectives 252882; the client names the row, the table lost it'),
(61412, 0, 82605, 100, 1, 1, 0, 1, 1, 'q30969,30998 A New Enemy x5 - creature_questitem 61412 [D0/idx0,D1/idx0]; quest_objectives 267881,267904; the client names the row, the table lost it'),
(61678, 0, 82605, 100, 1, 1, 0, 1, 1, 'q30969,30998 A New Enemy x5 - creature_questitem 61666,61672,61678,61705 [D0/idx0,D1/idx0]; quest_objectives 267881,267904; the client names the row, the table lost it'),
(42188, 0, 136616, 100, 1, 1, 0, 1, 1, 'q39921 Neltharion''s Lair: Rod of Azure x1 - creature_questitem 42188 [D0/idx0,D1/idx0]; quest_objectives 283153; the client names the row, the table lost it'),
(15689, 0, 129915, 100, 1, 1, 0, 1, 1, 'q40153 Return to Karazhan: Scales of Legend x1 - creature_questitem 15689 [D0/idx1,D1/idx1]; quest_objectives 280391; the client names the row, the table lost it'),
(7025, 0, 142345, 100, 1, 1, 0, 1, 1, 'q44927 Worth Its Weight in Steel x30 - creature_questitem 7025 [D0/idx0,D1/idx0]; quest_objectives 287296; the client names the row, the table lost it'),
(7027, 0, 142345, 100, 1, 1, 0, 1, 1, 'q44927 Worth Its Weight in Steel x30 - creature_questitem 7027 [D0/idx0,D1/idx0]; quest_objectives 287296; the client names the row, the table lost it'),
(121, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 121 [D0/idx1]; quest_objectives 287301; the client names the row, the table lost it'),
(122, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 122 [D0/idx1]; quest_objectives 287301; the client names the row, the table lost it'),
(218, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 218 [D0/idx0]; quest_objectives 287301; the client names the row, the table lost it'),
(449, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 449 [D0/idx1]; quest_objectives 287301; the client names the row, the table lost it'),
(450, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 450 [D0/idx1]; quest_objectives 287301; the client names the row, the table lost it'),
(481, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 481 [D0/idx1]; quest_objectives 287301; the client names the row, the table lost it'),
(502, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 502 [D0/idx0,D1/idx0]; quest_objectives 287301; the client names the row, the table lost it'),
(504, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 504 [D0/idx1]; quest_objectives 287301; the client names the row, the table lost it'),
(550, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 550 [D0/idx0,D1/idx0]; quest_objectives 287301; the client names the row, the table lost it'),
(589, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 589 [D0/idx1]; quest_objectives 287301; the client names the row, the table lost it'),
(590, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 590 [D0/idx1]; quest_objectives 287301; the client names the row, the table lost it'),
(594, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 594 [D0/idx1]; quest_objectives 287301; the client names the row, the table lost it'),
(598, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 598 [D0/idx0,D0/idx1,D1/idx0]; quest_objectives 287301; the client names the row, the table lost it'),
(619, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 619 [D0/idx0,D1/idx0]; quest_objectives 287301; the client names the row, the table lost it'),
(634, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 634 [D0/idx1]; quest_objectives 287301; the client names the row, the table lost it'),
(824, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 824 [D0/idx0,D1/idx0]; quest_objectives 287301; the client names the row, the table lost it'),
(910, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 910 [D0/idx0]; quest_objectives 287301; the client names the row, the table lost it'),
(1725, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 1725 [D0/idx0,D1/idx0]; quest_objectives 287301; the client names the row, the table lost it'),
(1726, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 1726 [D0/idx1]; quest_objectives 287301; the client names the row, the table lost it'),
(1727, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 1727 [D0/idx0,D1/idx0]; quest_objectives 287301; the client names the row, the table lost it'),
(1729, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 1729 [D0/idx1]; quest_objectives 287301; the client names the row, the table lost it'),
(4416, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 4416 [D0/idx0,D0/idx1,D1/idx0]; quest_objectives 287301; the client names the row, the table lost it'),
(4417, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 4417 [D0/idx0,D0/idx1,D1/idx0]; quest_objectives 287301; the client names the row, the table lost it'),
(4418, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 4418 [D0/idx0,D0/idx1,D1/idx0]; quest_objectives 287301; the client names the row, the table lost it'),
(6180, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 6180 [D0/idx1]; quest_objectives 287301; the client names the row, the table lost it'),
(48417, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 48417 [D0/idx0,D0/idx1,D1/idx0]; quest_objectives 287301; the client names the row, the table lost it'),
(48418, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 48418 [D0/idx0,D0/idx1,D1/idx0]; quest_objectives 287301; the client names the row, the table lost it'),
(48419, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 48419 [D0/idx0,D0/idx1,D1/idx0]; quest_objectives 287301; the client names the row, the table lost it'),
(48420, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 48420 [D0/idx0,D0/idx1,D1/idx0]; quest_objectives 287301; the client names the row, the table lost it'),
(48421, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 48421 [D0/idx0,D0/idx1,D1/idx0]; quest_objectives 287301; the client names the row, the table lost it'),
(48521, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 48521 [D0/idx0,D1/idx0]; quest_objectives 287301; the client names the row, the table lost it'),
(48522, 0, 142349, 100, 1, 1, 0, 1, 1, 'q44930 Deadmines: Sea''in Red x100 - creature_questitem 48522 [D0/idx0,D1/idx0]; quest_objectives 287301; the client names the row, the table lost it'),
(9016, 0, 142352, 100, 1, 1, 0, 1, 1, 'q44952 Blackrock Depths: Jewel of the Depths x1 - creature_questitem 9016 [D0/idx0,D1/idx0]; quest_objectives 287322; the client names the row, the table lost it'),
(9025, 0, 142353, 100, 1, 1, 0, 1, 1, 'q44952 Blackrock Depths: Jewel of the Depths x1 - creature_questitem 9025 [D0/idx0,D1/idx0]; quest_objectives 287323; the client names the row, the table lost it'),
(9017, 0, 142354, 100, 1, 1, 0, 1, 1, 'q44952 Blackrock Depths: Jewel of the Depths x1 - creature_questitem 9017 [D0/idx0,D1/idx0]; quest_objectives 287324; the client names the row, the table lost it'),
(9938, 0, 142355, 100, 1, 1, 0, 1, 1, 'q44952 Blackrock Depths: Jewel of the Depths x1 - creature_questitem 9938 [D0/idx0,D1/idx0]; quest_objectives 287325; the client names the row, the table lost it'),
(6513, 0, 142385, 100, 1, 1, 0, 1, 1, 'q45055 A Taste of Their Own Medicine x5 - creature_questitem 6513 [D0/idx1,D1/idx1]; quest_objectives 287436; the client names the row, the table lost it'),
(6514, 0, 142385, 100, 1, 1, 0, 1, 1, 'q45055 A Taste of Their Own Medicine x5 - creature_questitem 6514 [D0/idx1,D1/idx1]; quest_objectives 287436; the client names the row, the table lost it'),
(6516, 0, 142385, 100, 1, 1, 0, 1, 1, 'q45055 A Taste of Their Own Medicine x5 - creature_questitem 6516 [D0/idx1,D1/idx1]; quest_objectives 287436; the client names the row, the table lost it'),
(9622, 0, 142385, 100, 1, 1, 0, 1, 1, 'q45055 A Taste of Their Own Medicine x5 - creature_questitem 9622 [D0/idx1,D1/idx1]; quest_objectives 287436; the client names the row, the table lost it'),
(6560, 0, 142386, 100, 1, 1, 0, 1, 1, 'q45055 A Taste of Their Own Medicine x5 - creature_questitem 6560 [D0/idx0,D1/idx0]; quest_objectives 287437; the client names the row, the table lost it'),
(9162, 0, 142387, 100, 1, 1, 0, 1, 1, 'q45055 A Taste of Their Own Medicine x2 - creature_questitem 9162 [D0/idx3,D1/idx3]; quest_objectives 287438; the client names the row, the table lost it'),
(9163, 0, 142387, 100, 1, 1, 0, 1, 1, 'q45055 A Taste of Their Own Medicine x2 - creature_questitem 9163 [D0/idx3,D1/idx3]; quest_objectives 287438; the client names the row, the table lost it'),
(9164, 0, 142387, 100, 1, 1, 0, 1, 1, 'q45055 A Taste of Their Own Medicine x2 - creature_questitem 9164 [D0/idx3,D1/idx3]; quest_objectives 287438; the client names the row, the table lost it'),
(6501, 0, 142388, 100, 1, 1, 0, 1, 1, 'q45055 A Taste of Their Own Medicine x2 - creature_questitem 6501 [D0/idx2,D1/idx2]; quest_objectives 287439; the client names the row, the table lost it'),
(6502, 0, 142388, 100, 1, 1, 0, 1, 1, 'q45055 A Taste of Their Own Medicine x2 - creature_questitem 6502 [D0/idx2,D1/idx2]; quest_objectives 287439; the client names the row, the table lost it'),
(6503, 0, 142388, 100, 1, 1, 0, 1, 1, 'q45055 A Taste of Their Own Medicine x2 - creature_questitem 6503 [D0/idx2,D1/idx2]; quest_objectives 287439; the client names the row, the table lost it'),
(6504, 0, 142388, 100, 1, 1, 0, 1, 1, 'q45055 A Taste of Their Own Medicine x2 - creature_questitem 6504 [D0/idx2,D1/idx2]; quest_objectives 287439; the client names the row, the table lost it'),
(4015, 0, 147430, 100, 1, 1, 0, 1, 1, 'q46765 The Broken Shore: Investigating the Legion x1 - creature_questitem 4015 [D0/idx1]; quest_objectives 289571; the client names the row, the table lost it'),
(95226, 0, 147430, 100, 1, 1, 0, 1, 1, 'q46765 The Broken Shore: Investigating the Legion x1 - creature_questitem 95226 [D0/idx1]; quest_objectives 289571; the client names the row, the table lost it'),
(22917, 0, 150774, 100, 1, 1, 0, 1, 1, 'q47523 Disturbance Detected: Black Temple x1 - creature_questitem 22917 [D0/idx0,D1/idx0]; quest_objectives 291625; the client names the row, the table lost it'),
(127699, 0, 152705, 100, 1, 1, 0, 1, 1, 'q48808 Thesis Statement x3 - creature_questitem 127699 [D0/idx0,D1/idx0]; quest_objectives 292977; the client names the row, the table lost it'),
(126355, 0, 156875, 100, 1, 1, 0, 1, 1, 'q50123,50276 A Recipe For the Ages x30 - creature_questitem 126355 [D0/idx0,D1/idx0]; quest_objectives 306976,312133; the client names the row, the table lost it'),
(125452, 0, 161425, 100, 1, 1, 0, 1, 1, 'q52225 In Pursuit of Fashion x3 - creature_questitem 125452 [D0/idx1,D1/idx1]; quest_objectives 338470; the client names the row, the table lost it'),
(11673, 0, 181354, 100, 1, 1, 0, 1, 1, 'q61399 Ember Court: Mortal Reminders x20 - creature_questitem 11673 [D0/idx0,D1/idx0]; quest_objectives 405842; the client names the row, the table lost it'),
(11982, 0, 181354, 100, 1, 1, 0, 1, 1, 'q61399 Ember Court: Mortal Reminders x20 - creature_questitem 11982 [D0/idx0,D1/idx0]; quest_objectives 405842; the client names the row, the table lost it'),
(224149, 0, 225950, 100, 1, 1, 0, 1, 1, 'q83719 Those Are Chitin Words x1500 - creature_questitem 224149,224150 [D0/idx6,D0/idx7,D1/idx6,D1/idx7]; quest_objectives 451435; the client names the row, the table lost it'),
(224149, 0, 226135, 100, 1, 1, 0, 1, 1, 'q83720 Venom? More Like Get ''Em x1000 - creature_questitem 224149,224150 [D0/idx8,D0/idx9,D1/idx8,D1/idx9]; quest_objectives 451437; the client names the row, the table lost it'),
(224149, 0, 226136, 100, 1, 1, 0, 1, 1, 'q83721 A Small Ocean''s Worth of Blood x500 - creature_questitem 224149,224150 [D0/idx10,D1/idx10]; quest_objectives 451439; the client names the row, the table lost it'),
(47226, 0, 235666, 100, 1, 1, 0, 1, 1, 'q86941 Elemental Infusion x6 - creature_questitem 47226 [D0/idx3]; quest_objectives 457602; the client names the row, the table lost it'),
(17156, 0, 237572, 100, 1, 1, 0, 1, 1, 'q88656,88659 Comfort Stones x10,20 - creature_questitem 17156 [D0/idx0]; quest_objectives 458779,459355; the client names the row, the table lost it'),
(17157, 0, 237572, 100, 1, 1, 0, 1, 1, 'q88656,88659 Comfort Stones x10,20 - creature_questitem 17157 [D0/idx0]; quest_objectives 458779,459355; the client names the row, the table lost it'),
(18062, 0, 237572, 100, 1, 1, 0, 1, 1, 'q88656,88659 Comfort Stones x10,20 - creature_questitem 18062 [D0/idx1]; quest_objectives 458779,459355; the client names the row, the table lost it'),
(19946, 0, 237757, 100, 1, 1, 0, 1, 1, 'q88657,88659 More Cozy Beds x10,15 - creature_questitem 19946 [D0/idx1]; quest_objectives 458794,459354; the client names the row, the table lost it'),
(19947, 0, 237757, 100, 1, 1, 0, 1, 1, 'q88657,88659 More Cozy Beds x10,15 - creature_questitem 19947 [D0/idx1]; quest_objectives 458794,459354; the client names the row, the table lost it'),
(16867, 0, 254283, 100, 1, 1, 0, 1, 1, 'q92319 A Favor to Axe x10 - creature_questitem 16867 [D0/idx0]; quest_objectives 464523; the client names the row, the table lost it'),
(16870, 0, 254283, 100, 1, 1, 0, 1, 1, 'q92319 A Favor to Axe x10 - creature_questitem 16870 [D0/idx0]; quest_objectives 464523; the client names the row, the table lost it');
