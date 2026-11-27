# Den of Nalorakk (map 2825): behavior spec

Written by tools/spawn-recon `spec`. Timings are from **mythic+** logs only (min/median/p90 seconds, n); other difficulties are shown for reference. Review in spec.json: `confirmed` true/false per ability, `edited: true` keeps a hand-edited `trigger`; re-running `spec` keeps both.

- logs heroic: 0 reports, 0 fights
- logs mythic: 0 reports, 0 fights
- logs mythic+: 30 reports, 30 fights, keystone levels 24-24
- logs normal: 0 reports, 0 fights

## 241808 Territorial Matriarch - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1237888 |  | wowhead |  | tank | - | - | - | - | unknown | none | - | - |
| 1238053 | Mother's Wrath | mdt,db2 |  | dispel,tank | - | - | - | - | unknown | none | - | - |
| 1241219 | Matriarch's Vigil | mdt,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |

Notes (never timings; player response in brackets):

- 1237888 : [tank] guide https://wow.gg/guides/den-of-nalorakk An elite bear that ferociously defends her territory. She uses Demoralizing Roar [spell 1237888] to affect the group and is dangerous in melee range. Keep her faced away from the group and use defensive cooldowns during the roar.
- 1238053 Mother's Wrath: [dispel,tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide If you have Enrage dispel, it will be wise to use it on Territorial Matriarch 's Mother's Wrath as they hit your tank quite hard!
- 1238053 Mother's Wrath: [tank] guide https://www.method.gg/guides/dungeons/den-of-nalorakk These mobs gain the stacking Mother's Wrath [spell 1238053] enrage when a cub dies, so tanks need to be ready with defensives or soothes when this happens

## 241809 Curious Yearling - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1238053 | Mother's Wrath | mdt,db2,wcl,wowhead |  | tank | 3.5/19.9/36.9 (n 480) | - | none 100% | 0.0-7.9% | death | high | confirmed | - |

Notes (never timings; player response in brackets):

- 1238053 Mother's Wrath: [tank] guide https://www.method.gg/guides/dungeons/den-of-nalorakk These mobs gain the stacking Mother's Wrath [spell 1238053] enrage when a cub dies, so tanks need to be ready with defensives or soothes when this happens

## 241812 The Hoardmonger (boss) - ScriptName boss_the_hoardmonger

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 288865 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1232012 | Serrated Fists | mdt,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1234021 | Earthshatter Slam | mdt,db2,wcl,wowhead |  | avoid,tank | 15.3/15.4/16.6 (n 11) | - | none 100% | 86.7-90.4% | health <= 95% | medium | - | - |
| 1234233 | Spoiled Supplies | mdt,littlewigs,dbm,db2,wcl,wowhead |  | avoid,dispel | 27.9/29.2/30.4 (n 30) | 40.0/40.1/40.9 (n 152) | none 100% | 81.9-87.2% | timer 27.5-30.0s, every 40.0-40.5s | high | - | - |
| 1234681 | Ravenous Bellow | mdt,littlewigs,db2,wcl,wowhead |  | - | 3.6/4.9/6.1 (n 30) | 38.9/40.1/40.9 (n 32) | none 100% | 93.2-96.4% | timer 3.5-6.0s, every 38.5-40.5s | high | - | - |
| 1234734 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1234846 | Toxic Spores | mdt,littlewigs,dbm,db2,wowhead |  | avoid,dispel | - | - | - | - | unknown | none | - | - |
| 1235072 | Resourceful Measures | mdt,db2,wcl,wowhead |  | tank | 67.6/81.4/83.1 (n 30) | - | none 100% | 39.3-69.6% | timer 67.5-83.0s, once | high | - | - |
| 1235075 | Resourceful Measures | db2,wcl,wowhead |  | - | 14.7/16.4/21.9 (n 30) | - | none 100% | 86.3-89.1% | health <= 90% | high | - | - |
| 1235076 | Resourceful Measures | db2,wcl,wowhead |  | - | 81.5/144.6/161.6 (n 30) | - | none 100% | 37.0-66.5% | timer 81.5-161.5s, once | high | - | - |
| 1235079 | Satiated | mdt,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1235105 | Overflowing Supplies | mdt,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1235118 | Ravenous Bellow | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1235125 | Hearty Bellow | mdt,littlewigs,db2,wcl,wowhead |  | - | 85.0/86.9/89.9 (n 30) | 35.3/40.1/41.1 (n 105) | none 100% | 32.5-68.3% | timer 85.0-89.5s, every 35.0-41.0s | high | - | - |
| 1235129 | Bonespike Slam | mdt,db2,wcl,wowhead |  | avoid | 19.1/20.7/57.4 (n 30) | 35.1/40.1/41.3 (n 144) | none 100% | 71.9-86.8% | timer 19.0-57.0s, every 35.0-41.0s | high | - | - |
| 1235405 | Bonespiked | mdt,littlewigs,dbm,db2,wcl,wowhead |  | tank | 25.5/60.1/83.1 (n 30) | 0.0/1.5/32.0 (n 602) | other 54%, tank 46% | 38.3-85.1% | timer 25.5-83.0s, every 0.0-32.0s | high | - | - |
| 1245593 | Putrid Burst | mdt,db2,wowhead |  | avoid,dispel | - | - | - | - | unknown | none | - | - |
| 1253268 | Earthshatter Slam | littlewigs,dbm,db2 |  | avoid | - | - | - | - | unknown | none | - | - |

Notes (never timings; player response in brackets):

- 1234021 Earthshatter Slam: [avoid] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Avoid getting hit by the Earthshatter Slam frontal.
- 1234021 Earthshatter Slam: [avoid] guide https://www.method.gg/guides/dungeons/den-of-nalorakk The bone pile enhances the random target Earthshatter Slam [spell 1234021] frontal, turning it into Bonespike Slam [spell 1235129] which adds some additional area denial. In both cases you should step out of the impacted area to avoid the h
- 1234021 Earthshatter Slam: [-] guide https://wow.gg/guides/den-of-nalorakk Earthshatter Slam [spell 1234021] A powerful ground slam that deals area damage.
- 1234021 Earthshatter Slam: [tank] guide https://wow.gg/guides/den-of-nalorakk Tanks Hold the boss and keep in mind that at health thresholds he empowers his abilities via Resourceful Measures [spell 1235072] . Save defensive cooldowns for Earthshatter Slam [spell 1234021] and Bonespiked [spell 1235405] .
- 1234233 Spoiled Supplies: [-] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide During the Spoiled Supplies channel, make sure your party spreads around and soaks all of the growing mushrooms to prevent them from detonating Putrid Burst (it deals massive group-wide damage and leads to a wipe). Keep in mind that each ti
- 1234233 Spoiled Supplies: [dispel,avoid] guide https://www.method.gg/guides/dungeons/den-of-nalorakk The mushroom pile empowers Spoiled Supplies [spell 1234233], causing more of the Rotten Mushroom soaks to spawn around the room. Soaking applies the Toxic Spores [spell 1234846] poison, so use dispels if you have them, otherwise try and spr
- 1234233 Spoiled Supplies: [-] guide https://wow.gg/guides/den-of-nalorakk Spoiled Supplies [spell 1234233] Hoardmonger scatters spoiled supplies across the battlefield, from which rotting mushrooms gradually grow.
- 1234233 Spoiled Supplies: [-] guide https://wow.gg/guides/den-of-nalorakk DPS Step on the rotting mushrooms spawned by Spoiled Supplies [spell 1234233] to destroy them and prevent Putrid Burst [spell 1245593] , but be ready to receive Toxic Spores [spell 1234846] .
- 1234681 Ravenous Bellow: [-] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Use your healing cooldowns during Ravenous Bellow cast.
- 1234681 Ravenous Bellow: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk The meat pile transforms Ravenous Bellow [spell 1234681] into Hearty Bellow [spell 1235125], adding a knockback to the AoE hit and DoT, so healers should be prepared for that damage hit regardless.
- 1234681 Ravenous Bellow: [-] guide https://wow.gg/guides/den-of-nalorakk Ravenous Bellow [spell 1234681] Hoardmonger lets out a ravenous bellow that affects the group.
- 1234846 Toxic Spores: [-] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide During the Spoiled Supplies channel, make sure your party spreads around and soaks all of the growing mushrooms to prevent them from detonating Putrid Burst (it deals massive group-wide damage and leads to a wipe). Keep in mind that each ti
- 1234846 Toxic Spores: [dispel,avoid] guide https://www.method.gg/guides/dungeons/den-of-nalorakk The mushroom pile empowers Spoiled Supplies [spell 1234233], causing more of the Rotten Mushroom soaks to spawn around the room. Soaking applies the Toxic Spores [spell 1234846] poison, so use dispels if you have them, otherwise try and spr
- 1234846 Toxic Spores: [-] guide https://wow.gg/guides/den-of-nalorakk Toxic Spores [spell 1234846] Stepping on a rotting mushroom destroys it but covers the player in toxic spores, preventing the mushroom from exploding.
- 1234846 Toxic Spores: [-] guide https://wow.gg/guides/den-of-nalorakk Healers Group damage increases as the boss empowers himself; monitor players affected by Toxic Spores [spell 1234846] and ramp up healing after each Resourceful Measures [spell 1235072] .
- 1234846 Toxic Spores: [-] guide https://wow.gg/guides/den-of-nalorakk DPS Step on the rotting mushrooms spawned by Spoiled Supplies [spell 1234233] to destroy them and prevent Putrid Burst [spell 1245593] , but be ready to receive Toxic Spores [spell 1234846] .
- 1235072 Resourceful Measures: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk At 90%, 70%, and 40% health the boss will use Resourceful Measures [spell 1235072], running to the nearest unused pile of resources and empowering an ability. I recommend empowering the meat pile first, the bone pile second, and the mushroo
- 1235072 Resourceful Measures: [-] guide https://wow.gg/guides/den-of-nalorakk Resourceful Measures [spell 1235072] At certain health thresholds Hoardmonger draws on his stockpile and empowers one of his abilities.
- 1235072 Resourceful Measures: [tank] guide https://wow.gg/guides/den-of-nalorakk Tanks Hold the boss and keep in mind that at health thresholds he empowers his abilities via Resourceful Measures [spell 1235072] . Save defensive cooldowns for Earthshatter Slam [spell 1234021] and Bonespiked [spell 1235405] .
- 1235072 Resourceful Measures: [-] guide https://wow.gg/guides/den-of-nalorakk Healers Group damage increases as the boss empowers himself; monitor players affected by Toxic Spores [spell 1234846] and ramp up healing after each Resourceful Measures [spell 1235072] .
- 1235118 Ravenous Bellow: [-] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Use your healing cooldowns during Ravenous Bellow cast.
- 1235125 Hearty Bellow: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk The meat pile transforms Ravenous Bellow [spell 1234681] into Hearty Bellow [spell 1235125], adding a knockback to the AoE hit and DoT, so healers should be prepared for that damage hit regardless.
- 1235129 Bonespike Slam: [avoid] guide https://www.method.gg/guides/dungeons/den-of-nalorakk The bone pile enhances the random target Earthshatter Slam [spell 1234021] frontal, turning it into Bonespike Slam [spell 1235129] which adds some additional area denial. In both cases you should step out of the impacted area to avoid the h
- 1235405 Bonespiked: [-] guide https://wow.gg/guides/den-of-nalorakk Bonespiked [spell 1235405] A bone-spike attack that deals damage to the targeted player.
- 1235405 Bonespiked: [tank] guide https://wow.gg/guides/den-of-nalorakk Tanks Hold the boss and keep in mind that at health thresholds he empowers his abilities via Resourceful Measures [spell 1235072] . Save defensive cooldowns for Earthshatter Slam [spell 1234021] and Bonespiked [spell 1235405] .
- 1245593 Putrid Burst: [-] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide During the Spoiled Supplies channel, make sure your party spreads around and soaks all of the growing mushrooms to prevent them from detonating Putrid Burst (it deals massive group-wide damage and leads to a wipe). Keep in mind that each ti
- 1245593 Putrid Burst: [dispel,avoid] guide https://www.method.gg/guides/dungeons/den-of-nalorakk The mushroom pile empowers Spoiled Supplies [spell 1234233], causing more of the Rotten Mushroom soaks to spawn around the room. Soaking applies the Toxic Spores [spell 1234846] poison, so use dispels if you have them, otherwise try and spr
- 1245593 Putrid Burst: [-] guide https://wow.gg/guides/den-of-nalorakk Putrid Burst [spell 1245593] If a mushroom is not destroyed in time, it explodes and deals damage to nearby players.
- 1245593 Putrid Burst: [-] guide https://wow.gg/guides/den-of-nalorakk DPS Step on the rotting mushrooms spawned by Spoiled Supplies [spell 1234233] to destroy them and prevent Putrid Burst [spell 1245593] , but be ready to receive Toxic Spores [spell 1234846] .
- 1253268 Earthshatter Slam: [avoid] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Avoid getting hit by the Earthshatter Slam frontal.

## 241813 Thornclaw Gatherer - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1238247 | Shredding Claws | littlewigs,db2,wowhead |  | tank | - | - | - | - | unknown | none | - | - |
| 1241217 | Shredding Claws | mdt,db2,wcl,wowhead |  | tank | 0.0/0.0/0.0 (n 2) | - | none 100% | 100.0-100.0% | aggro | low | rejected | - |
| 1297699 | Rotten Supplies | mdt,db2,wowhead |  | avoid,tank | - | - | - | - | unknown | none | - | - |
| 1297701 | Rotten Ground | mdt,littlewigs,dbm,db2,wcl,wowhead |  | - | 1.0/11.4/42.9 (n 478) | 0.0/0.9/18.2 (n 3295) | other 84%, tank 16% | 0.9-100.0% | timer 1.0-42.5s, every 0.0-18.0s | high | rejected | - |

Notes (never timings; player response in brackets):

- 1238247 Shredding Claws: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Thornclaw Gatherer are tank and spank mobs; they will only be dangerous to your tank due to its Shredding Claws stackable debuff that reduces armor. They also spawn Rotten Supplies ground ichor; make sure to stay away from it!
- 1241217 Shredding Claws: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Thornclaw Gatherer are tank and spank mobs; they will only be dangerous to your tank due to its Shredding Claws stackable debuff that reduces armor. They also spawn Rotten Supplies ground ichor; make sure to stay away from it!
- 1241217 Shredding Claws: [tank] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Tanks beware of the stacking Shredding Claws [spell 1241217] debuff and kite if needed
- 1297699 Rotten Supplies: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Thornclaw Gatherer are tank and spank mobs; they will only be dangerous to your tank due to its Shredding Claws stackable debuff that reduces armor. They also spawn Rotten Supplies ground ichor; make sure to stay away from it!
- 1297699 Rotten Supplies: [avoid] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Avoid the random target puddles created by Rotten Supplies [spell 1297699]

## 241814 Earthwhisper Tender - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1238147 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1241214 | Earth Bolt | mdt,db2,wcl,wowhead | yes | interrupt | 0.0/0.0/3.2 (n 203) | 2.5/3.6/9.4 (n 47) | other 67%, tank 33% | 99.3-100.0% | timer 0.0-3.0s, every 2.5-9.0s | high | confirmed edited | - |
| 1297696 | Healing Breeze | mdt,db2,wcl,wowhead | yes | dispel,interrupt | 0.0/13.1/19.1 (n 201) | 26.7/30.4/35.7 (n 15) | none 100% | 93.9-100.0% | timer 0.0-19.0s, every 26.5-35.5s | high | confirmed | - |

Notes (never timings; player response in brackets):

- 1241214 Earth Bolt: [interrupt] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Interrupt Earthwhisper Tender 's Earth Bolt . Make sure to stop their Healing Breeze at all costs as it also heals nearby mobs!
- 1241214 Earth Bolt: [interrupt] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Use spare interrupts on the random target Earth Bolt [spell 1241214] cast
- 1297696 Healing Breeze: [interrupt] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Interrupt Earthwhisper Tender 's Earth Bolt . Make sure to stop their Healing Breeze at all costs as it also heals nearby mobs!
- 1297696 Healing Breeze: [interrupt,dispel] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Make sure to interrupt every cast of Healing Breeze [spell 1297696], using purges on priority mobs if its missed

## 241816 Keen-Eyed Striker - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1238392 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1238439 | Razor Dive | mdt,littlewigs,dbm,db2,wowhead |  | dispel,tank | - | - | - | - | unknown | none | - | - |
| 1238440 | Razor Dive | db2,wcl,wowhead |  | tank | 0.0/4.8/9.3 (n 176) | 20.2/21.9/23.0 (n 449) | other 100%, tank 0% | 62.1-100.0% | timer 0.0-9.0s, every 20.0-23.0s | high | confirmed | - |

Notes (never timings; player response in brackets):

- 1238439 Razor Dive: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Keep an eye on the stackable Razor Dive Bleed effect coming from Keen-Eyed Striker , if you have multiple stacks, use a defensive.
- 1238439 Razor Dive: [dispel,tank] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Razor Dive [spell 1238439] targets a random player, use a defensive or bleed cleanse if needed
- 1238440 Razor Dive: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Keep an eye on the stackable Razor Dive Bleed effect coming from Keen-Eyed Striker , if you have multiple stacks, use a defensive.

## 241869 Avatar of Determination - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1239746 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1240280 | Pulverize | mdt,db2,wcl,wowhead |  | - | 3.6/12.1/15.3 (n 57) | 28.2/29.2/33.5 (n 107) | none 100% | 61.4-97.3% | timer 3.5-15.0s, every 28.0-33.5s | high | - | - |
| 1241412 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1241463 | Glacial Tomb | mdt,db2,wcl,wowhead |  | - | 0.0/6.4/10.5 (n 57) | 16.9/19.4/24.3 (n 189) | none 100% | 56.5-99.8% | timer 0.0-10.5s, every 16.5-24.0s | high | - | - |
| 1241464 | Glacial Tomb | littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |

Notes (never timings; player response in brackets):

- 1240280 Pulverize: [-] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Run away from the Avatar of Determination 's Pulverize . The mob will occasionally cast Glacial Tomb , rooting all members; make sure to break the roots (you can damage them) before the next Pulverize .
- 1240280 Pulverize: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Be ready to run out of the Pulverize [spell 1240280] AoE hit
- 1241463 Glacial Tomb: [-] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Run away from the Avatar of Determination 's Pulverize . The mob will occasionally cast Glacial Tomb , rooting all members; make sure to break the roots (you can damage them) before the next Pulverize .
- 1241464 Glacial Tomb: [-] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Run away from the Avatar of Determination 's Pulverize . The mob will occasionally cast Glacial Tomb , rooting all members; make sure to break the roots (you can damage them) before the next Pulverize .
- 1241464 Glacial Tomb: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Glacial Tomb [spell 1241464] roots all players in ice, destroy them or use a freedom effect to remove it

## 241872 Frigid Mauler - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1239874 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1309919 | Frigid Roar | mdt,littlewigs,dbm,db2,wcl,wowhead | yes | interrupt | 0.0/6.1/8.2 (n 238) | 26.6/29.0/30.0 (n 52) | none 100% | 97.6-100.0% | timer 0.0-8.0s, every 26.5-30.0s | high | - | - |

Notes (never timings; player response in brackets):

- 1309919 Frigid Roar: [interrupt] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Interrupt Frigid Mauler 's Frigid Roar .
- 1309919 Frigid Roar: [interrupt] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Make sure to interrupt every cast of Frigid Roar [spell 1309919]

## 241874 Frostfang - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1241226 | Bloodrush | mdt,db2,wcl,wowhead |  | - | 0.0/0.0/0.0 (n 496) | 167.4/167.4/167.4 (n 2) | none 100% | 100.0-100.0% | aggro | high | - | - |
| 1265400 | Frostbite | mdt,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1265402 |  | wowhead |  | tank | - | - | - | - | unknown | none | - | - |

Notes (never timings; player response in brackets):

- 1241226 Bloodrush: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk On pull these mobs gain Bloodrush [spell 1241226], making them more dangerous for the first 10s
- 1241226 Bloodrush: [-] guide https://wow.gg/guides/den-of-nalorakk An elite frost beast. It senses Bloodrush [spell 1241226] and applies Frostbite [spell 1265400] to players. Keep it controlled and do not let it freely leap onto weakened group members.
- 1265400 Frostbite: [-] guide https://wow.gg/guides/den-of-nalorakk An elite frost beast. It senses Bloodrush [spell 1241226] and applies Frostbite [spell 1265400] to players. Keep it controlled and do not let it freely leap onto weakened group members.
- 1265402 : [tank] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Tanks beware these mobs deal bonus frost damage on their melees from Frostbite [spell 1265402]

## 241876 Glacial Revenant - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1239860 | Cryo Surge | mdt,littlewigs,db2,wcl,wowhead |  | avoid,dispel | 0.0/6.0/9.7 (n 82) | 18.2/20.2/21.5 (n 245) | other 100% | 73.8-99.9% | timer 0.0-9.5s, every 18.0-21.5s | high | - | - |
| 1239871 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1266178 | Snowdrift | mdt,db2,wcl,wowhead |  | - | 38.8/74.2/95.8 (n 82) | - | none 100% | 0.0-0.5% | death | high | - | - |
| 1266193 | Snowdrift | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |

Notes (never timings; player response in brackets):

- 1239860 Cryo Surge: [dispel,avoid] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Dispel the Cryo Surge debuff coming from Glacial Revenant . If the debuff persists on you, make sure you are not near any party members to avoid unnecessary group-wide damage.
- 1239860 Cryo Surge: [dispel,avoid] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Loosely spread to avoid cleaving allies with Cryo Surge [spell 1239860], and use a Magic dispel to remove it
- 1266178 Snowdrift: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Move away from the Snowdrift [spell 1266178] these mobs create on death

## 241911 Terra Rumbler - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1253037 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1296518 | Rumbling Ward | mdt,db2,wcl,wowhead |  | - | 0.0/6.1/9.7 (n 60) | 18.1/18.2/23.1 (n 403) | none 100% | 87.2-98.8% | timer 0.0-9.5s, every 18.0-23.0s | high | - | - |
| 1296519 | Rumbling Ward | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |

Notes (never timings; player response in brackets):

- 1296519 Rumbling Ward: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Focus these mobs when they gain the Rumbling Ward [spell 1296519] shield as they pulse for AoE damage while it holds

## 244100 Sentinel of Winter (boss) - ScriptName boss_sentinel_of_winter

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1235548 | Glacial Torment | mdt,littlewigs,dbm,db2,wcl,wowhead |  | dispel | 3.1/4.9/6.1 (n 30) | 61.5/63.1/63.2 (n 92) | none 100% | 94.8-99.5% | timer 3.0-6.0s, every 61.5-63.0s | high | - | - |
| 1235549 | Glacial Torment | littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1235623 | Raging Squall | mdt,littlewigs,dbm,db2,wcl,wowhead |  | avoid | 9.2/10.9/12.1 (n 30) | 61.9/63.1/63.2 (n 91) | none 100% | 87.2-96.6% | timer 9.0-12.0s, every 61.5-63.0s | high | - | - |
| 1235635 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1235656 | Frozen Tempest | mdt,littlewigs,dbm,db2,wcl,wowhead |  | - | 46.5/48.4/49.4 (n 30) | 62.0/63.1/63.2 (n 78) | none 100% | 67.7-81.4% | timer 46.5-49.0s, every 62.0-63.0s | high | - | - |
| 1235658 | Frozen Tempest | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1235783 | Shattering Frostspike | mdt,littlewigs,dbm,db2,wcl,wowhead |  | avoid,interrupt | 21.3/23.0/23.9 (n 30) | 61.9/63.1/63.2 (n 89) | none 100% | 79.5-90.7% | timer 21.0-23.5s, every 61.5-63.0s | high | - | - |
| 1235795 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1235841 | Snowdrift | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1236289 | Blizzard's Wrath | mdt,littlewigs,db2,wcl,wowhead |  | - | 18.1/33.5/94.1 (n 19) | 0.0/7.9/64.6 (n 65) | tank 64%, other 36% | 35.3-90.2% | timer 18.0-94.0s, every 0.0-64.5s | high | - | - |
| 1297749 | Frozen Tempest | littlewigs,db2,wcl,wowhead |  | - | 51.1/58.2/180.8 (n 22) | 0.2/2.3/67.6 (n 34) | tank 84%, other 16% | 16.0-80.9% | timer 51.0-180.5s, every 0.0-67.5s | high | - | - |

Notes (never timings; player response in brackets):

- 1235548 Glacial Torment: [dispel] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Healers use dispels to remove the Glacial Torment [spell 1235548] DoT quickly, focusing healing into the players you can't dispel.
- 1235548 Glacial Torment: [-] guide https://wow.gg/guides/den-of-nalorakk Glacial Torment [spell 1235548] The Sentinel assails players with cold, dealing periodic frost damage.
- 1235548 Glacial Torment: [-] guide https://wow.gg/guides/den-of-nalorakk Healers The group takes sustained frost damage; ramp up healing during Glacial Torment [spell 1235548] and Frozen Tempest [spell 1235656] .
- 1235623 Raging Squall: [avoid] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Stack up as a group to bait all the Raging Squall [spell 1235623] tornadoes into one spot, then rotate around the room to safely avoid them.
- 1235623 Raging Squall: [-] guide https://wow.gg/guides/den-of-nalorakk Raging Squall [spell 1235623] The Sentinel conjures icy squalls that move across the battlefield and deal damage to players caught in their path.
- 1235623 Raging Squall: [avoid] guide https://wow.gg/guides/den-of-nalorakk DPS Dodge the wandering Raging Squall [spell 1235623] squalls, step out of Shattering Frostspike [spell 1235783] , and account for the movement slow from Snowdrift [spell 1234314] .
- 1235656 Frozen Tempest: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Healers be prepared for the ticking damage during Frozen Tempest [spell 1235656], and if possible position the boss near one of the add snow piles as that will prevent the pushback from this ability.
- 1235656 Frozen Tempest: [-] guide https://wow.gg/guides/den-of-nalorakk Frozen Tempest [spell 1235656] A powerful frost spell that engulfs the entire arena.
- 1235656 Frozen Tempest: [-] guide https://wow.gg/guides/den-of-nalorakk Healers The group takes sustained frost damage; ramp up healing during Glacial Torment [spell 1235548] and Frozen Tempest [spell 1235656] .
- 1235783 Shattering Frostspike: [interrupt,avoid] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Avoid the Shattering Frostspike [spell 1235783] circles, then focus down the adds that spawn from them, keeping interrupts on their Winter's Shroud [spell 1235829] cast. On death these mobs turn into a snow pile and shoot out a Rimeshatter 
- 1235783 Shattering Frostspike: [-] guide https://wow.gg/guides/den-of-nalorakk Shattering Frostspike [spell 1235783] The Sentinel hurls a shattering frostspike at a target.
- 1235783 Shattering Frostspike: [avoid] guide https://wow.gg/guides/den-of-nalorakk DPS Dodge the wandering Raging Squall [spell 1235623] squalls, step out of Shattering Frostspike [spell 1235783] , and account for the movement slow from Snowdrift [spell 1234314] .

## 244696 Raging Squall - ScriptName npc_sentinel_raging_squall

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1235638 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1235641 | Raging Squall | mdt,littlewigs,dbm,db2,wowhead |  | avoid | - | - | - | - | unknown | none | - | - |

Notes (never timings; player response in brackets):

- 1235641 Raging Squall: [avoid] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Avoid being hit by the Raging Squall tornadoes.

## 244759 Fractured Shivercore - ScriptName npc_sentinel_fractured_shivercore

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1234314 | Snowdrift | mdt,db2,wcl,wowhead |  | avoid,interrupt | 5.1/14.2/32.3 (n 200) | - | none 100% | 0.0-23.8% | death | high | - | - |
| 1235548 | Glacial Torment | db2,wowhead |  | dispel | - | - | - | - | unknown | none | - | - |
| 1235623 | Raging Squall | db2,wowhead |  | avoid | - | - | - | - | unknown | none | - | - |
| 1235656 | Frozen Tempest | db2,wowhead |  | avoid,interrupt | - | - | - | - | unknown | none | - | - |
| 1235783 | Shattering Frostspike | db2,wowhead |  | avoid,interrupt | - | - | - | - | unknown | none | - | - |
| 1235829 | Winter's Shroud | mdt,littlewigs,db2,wcl,wowhead | yes | avoid,interrupt | 0.0/0.0/0.0 (n 233) | 4.0/4.4/4.9 (n 4) | none 100% | 63.7-63.7% | timer 0.0-0.0s, every 4.0-4.5s | high | - | - |
| 1263590 | Rimeshatter | mdt,db2,wowhead |  | avoid,interrupt | - | - | - | - | unknown | none | - | - |
| 1263597 | Rime Detonation | mdt,littlewigs,db2,wowhead |  | avoid,interrupt | - | - | - | - | unknown | none | - | - |

Notes (never timings; player response in brackets):

- 1234314 Snowdrift: [interrupt,avoid] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide During the Shattering Frostspike , the boss will spawn 2 Fractured Shivercore mobs; make sure to interrupt as many Winter's Shroud casts as you can. Upon defeating Fractured Shivercore , it will spawn Rimeshatter , make sure 1 member of you
- 1234314 Snowdrift: [-] guide https://wow.gg/guides/den-of-nalorakk Snowdrift [spell 1234314] Patches of deep snow appear on the ground, slowing movement.
- 1234314 Snowdrift: [avoid] guide https://wow.gg/guides/den-of-nalorakk DPS Dodge the wandering Raging Squall [spell 1235623] squalls, step out of Shattering Frostspike [spell 1235783] , and account for the movement slow from Snowdrift [spell 1234314] .
- 1235548 Glacial Torment: [dispel] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Dispel as many Glacial Torment debuffs as you can.
- 1235548 Glacial Torment: [dispel] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Healers use dispels to remove the Glacial Torment [spell 1235548] DoT quickly, focusing healing into the players you can't dispel.
- 1235548 Glacial Torment: [-] guide https://wow.gg/guides/den-of-nalorakk Glacial Torment [spell 1235548] The Sentinel assails players with cold, dealing periodic frost damage.
- 1235548 Glacial Torment: [-] guide https://wow.gg/guides/den-of-nalorakk Healers The group takes sustained frost damage; ramp up healing during Glacial Torment [spell 1235548] and Frozen Tempest [spell 1235656] .
- 1235623 Raging Squall: [avoid] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Stack up as a group to bait all the Raging Squall [spell 1235623] tornadoes into one spot, then rotate around the room to safely avoid them.
- 1235623 Raging Squall: [-] guide https://wow.gg/guides/den-of-nalorakk Raging Squall [spell 1235623] The Sentinel conjures icy squalls that move across the battlefield and deal damage to players caught in their path.
- 1235623 Raging Squall: [avoid] guide https://wow.gg/guides/den-of-nalorakk DPS Dodge the wandering Raging Squall [spell 1235623] squalls, step out of Shattering Frostspike [spell 1235783] , and account for the movement slow from Snowdrift [spell 1234314] .
- 1235656 Frozen Tempest: [interrupt,avoid] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide During the Shattering Frostspike , the boss will spawn 2 Fractured Shivercore mobs; make sure to interrupt as many Winter's Shroud casts as you can. Upon defeating Fractured Shivercore , it will spawn Rimeshatter , make sure 1 member of you
- 1235656 Frozen Tempest: [-] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide The goal of the fight here is to defeat 1 Fractured Shivercore really quick, soak the Rimeshatter and get onto the next Fractured Shivercore . Make sure not to kill it too quickly but rather sync it with the Frozen Tempest channel, so you w
- 1235656 Frozen Tempest: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Healers be prepared for the ticking damage during Frozen Tempest [spell 1235656], and if possible position the boss near one of the add snow piles as that will prevent the pushback from this ability.
- 1235656 Frozen Tempest: [-] guide https://wow.gg/guides/den-of-nalorakk Frozen Tempest [spell 1235656] A powerful frost spell that engulfs the entire arena.
- 1235656 Frozen Tempest: [-] guide https://wow.gg/guides/den-of-nalorakk Healers The group takes sustained frost damage; ramp up healing during Glacial Torment [spell 1235548] and Frozen Tempest [spell 1235656] .
- 1235783 Shattering Frostspike: [interrupt,avoid] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide During the Shattering Frostspike , the boss will spawn 2 Fractured Shivercore mobs; make sure to interrupt as many Winter's Shroud casts as you can. Upon defeating Fractured Shivercore , it will spawn Rimeshatter , make sure 1 member of you
- 1235783 Shattering Frostspike: [interrupt,avoid] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Avoid the Shattering Frostspike [spell 1235783] circles, then focus down the adds that spawn from them, keeping interrupts on their Winter's Shroud [spell 1235829] cast. On death these mobs turn into a snow pile and shoot out a Rimeshatter 
- 1235783 Shattering Frostspike: [-] guide https://wow.gg/guides/den-of-nalorakk Shattering Frostspike [spell 1235783] The Sentinel hurls a shattering frostspike at a target.
- 1235783 Shattering Frostspike: [avoid] guide https://wow.gg/guides/den-of-nalorakk DPS Dodge the wandering Raging Squall [spell 1235623] squalls, step out of Shattering Frostspike [spell 1235783] , and account for the movement slow from Snowdrift [spell 1234314] .
- 1235829 Winter's Shroud: [interrupt,avoid] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide During the Shattering Frostspike , the boss will spawn 2 Fractured Shivercore mobs; make sure to interrupt as many Winter's Shroud casts as you can. Upon defeating Fractured Shivercore , it will spawn Rimeshatter , make sure 1 member of you
- 1235829 Winter's Shroud: [interrupt,avoid] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Avoid the Shattering Frostspike [spell 1235783] circles, then focus down the adds that spawn from them, keeping interrupts on their Winter's Shroud [spell 1235829] cast. On death these mobs turn into a snow pile and shoot out a Rimeshatter 
- 1235829 Winter's Shroud: [-] guide https://wow.gg/guides/den-of-nalorakk Winter's Shroud [spell 1235829] The Sentinel wraps herself in Winter's Shroud.
- 1263590 Rimeshatter: [interrupt,avoid] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide During the Shattering Frostspike , the boss will spawn 2 Fractured Shivercore mobs; make sure to interrupt as many Winter's Shroud casts as you can. Upon defeating Fractured Shivercore , it will spawn Rimeshatter , make sure 1 member of you
- 1263590 Rimeshatter: [-] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide The goal of the fight here is to defeat 1 Fractured Shivercore really quick, soak the Rimeshatter and get onto the next Fractured Shivercore . Make sure not to kill it too quickly but rather sync it with the Frozen Tempest channel, so you w
- 1263590 Rimeshatter: [interrupt,avoid] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Avoid the Shattering Frostspike [spell 1235783] circles, then focus down the adds that spawn from them, keeping interrupts on their Winter's Shroud [spell 1235829] cast. On death these mobs turn into a snow pile and shoot out a Rimeshatter 
- 1263597 Rime Detonation: [interrupt,avoid] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide During the Shattering Frostspike , the boss will spawn 2 Fractured Shivercore mobs; make sure to interrupt as many Winter's Shroud casts as you can. Upon defeating Fractured Shivercore , it will spawn Rimeshatter , make sure 1 member of you

## 244889 Loa Speaker Nanea - ScriptName npc_den_of_nalorakk_loa_speaker_nanea

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1247367 | Earthquake | littlewigs,dbm,db2 |  | interrupt | - | - | - | - | unknown | none | - | - |
| 1251027 | Gravely Wounded | mdt,db2,wcl |  | - | 78.6/100.0/113.2 (n 30) | - | none 100% | 0.0-0.3% | death | high | - | - |
| 1264753 | Heal | mdt,db2,wcl |  | - | 79.0/100.4/113.8 (n 30) | - | none 100% | 100.0-100.0% | timer 79.0-113.5s, once | high | - | - |
| 1290205 | Lightning Bolt | mdt,db2,wcl | yes | interrupt | 0.0/0.0/0.0 (n 30) | 2.5/3.7/8.5 (n 43) | other 89%, tank 11% | 98.3-100.0% | timer 0.0-0.0s, every 2.5-8.5s | high | - | - |
| 1296722 | Earthquake | mdt,db2,wcl |  | interrupt | 6.1/6.9/7.2 (n 30) | 15.3/15.8/16.2 (n 156) | none 100% | 77.5-92.9% | timer 6.0-7.0s, every 15.0-16.0s | high | - | - |
| 1309925 | Volatile Totem | mdt,db2,wcl |  | - | 12.1/13.3/14.7 (n 30) | 28.7/31.6/32.9 (n 68) | none 100% | 67.2-87.4% | timer 12.0-14.5s, every 28.5-32.5s | high | - | - |

Notes (never timings; player response in brackets):

- 1247367 Earthquake: [interrupt] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Interrupt Loa Speaker Nanea 's Lightning Bolt , place away the Earthquake debuff and kill as quickly as you can the 56t spawns.
- 1290205 Lightning Bolt: [interrupt] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Interrupt Loa Speaker Nanea 's Lightning Bolt , place away the Earthquake debuff and kill as quickly as you can the 56t spawns.
- 1290205 Lightning Bolt: [interrupt] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Keep an interrupt rotation on the random target Lightning Bolt [spell 1290205] cast
- 1296722 Earthquake: [interrupt] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Interrupt Loa Speaker Nanea 's Lightning Bolt , place away the Earthquake debuff and kill as quickly as you can the 56t spawns.
- 1296722 Earthquake: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Earthquake [spell 1296722] targets 2 random players, move these away from your group and overlap with existing puddles if possible to conserve space
- 1309925 Volatile Totem: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Destroy the Volatile Totem [spell 1309925] when they spawn as quickly as possible so your healer isn't overwhelmed by the AoE damage they deal

## 245076 The Pale Eye - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1250805 | Summoning Ritual | mdt,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |

## 245139 Stormbound Mystic - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1246664 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1246687 | Lightning Bolt | mdt,db2,wcl,wowhead | yes | interrupt | 0.0/0.0/6.2 (n 89) | 3.1/3.6/14.0 (n 20) | other 57%, tank 43% | 99.6-100.0% | timer 0.0-6.0s, every 3.0-14.0s | high | confirmed | - |
| 1297778 | Arc Lightning | mdt,db2,wcl,wowhead | yes | interrupt | 0.0/9.2/23.8 (n 89) | 1.2/26.4/29.2 (n 175) | tank 100% | 100.0-100.0% | timer 0.0-23.5s, every 24.0-29.0s | high | confirmed edited | - |

Notes (never timings; player response in brackets):

- 1246687 Lightning Bolt: [interrupt] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Interrupt Stormbound Mystic 's Arc Lightning . Any spare interrupts can be used for Lightning Bolt .
- 1246687 Lightning Bolt: [interrupt] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Use spare interrupts on the random target Lightning Bolt [spell 1246687]
- 1297778 Arc Lightning: [interrupt] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Interrupt Stormbound Mystic 's Arc Lightning . Any spare interrupts can be used for Lightning Bolt .
- 1297778 Arc Lightning: [interrupt] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Make sure to interrupt every cast of Arc Lightning [spell 1297778]

## 245143 Ruthless Totemcaller - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1246820 | Magma Totem | mdt,db2,wcl,wowhead |  | interrupt | 0.0/6.4/9.1 (n 94) | 15.0/15.8/16.2 (n 278) | none 100% | 80.0-100.0% | timer 0.0-9.0s, every 15.0-16.0s | high | confirmed | - |

Notes (never timings; player response in brackets):

- 1246820 Magma Totem: [-] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Focus the Magma Totem coming from Ruthless Totemcaller .
- 1246820 Magma Totem: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Swap to Magma Totem [spell 1246820] when they spawn and quickly destroy them
- 1246820 Magma Totem: [interrupt] guide https://wow.gg/guides/den-of-nalorakk An elite caster who places a Magma Totem [spell 1246820] and supports other enemies. Destroy its totems as quickly as possible, interrupt its spells, and keep it crowd-controlled.

## 245145 Bonded Beasttamer - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1246847 | Shoot | mdt,db2,wcl,wowhead | yes | tank | 0.0/0.0/0.0 (n 100) | 2.0/2.4/3.6 (n 3141) | tank 100%, other 0% | 97.9-100.0% | timer 0.0-0.0s, every 2.0-3.5s | high | confirmed | - |
| 1246860 | Bestial Wrath | db2,wcl,wowhead |  | - | 0.0/7.7/30.0 (n 100) | 24.2/26.4/27.9 (n 286) | none 100% | 61.2-100.0% | timer 0.0-30.0s, every 24.0-27.5s | high | confirmed | - |
| 1246865 | Bestial Wrath | mdt,db2,wowhead |  | tank | - | - | - | - | unknown | none | - | - |
| 1246877 | Overwhelm Prey | mdt,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1266207 | Reposition | mdt,db2,wcl,wowhead |  | - | 0.0/26.6/41.3 (n 72) | 20.3/26.7/70.4 (n 83) | none 100% | 0.1-100.0% | timer 0.0-41.0s, every 20.0-70.0s | high | rejected | - |

Notes (never timings; player response in brackets):

- 1246847 Shoot: [tank] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Shoot [spell 1246847] targets the tank, though on its own this is not very dangerous
- 1246860 Bestial Wrath: [-] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Be mindful when Bonded Beasttamer casts Bestial Wrath Enrage and lets its Loyal Saberfang Fixate on you.
- 1246865 Bestial Wrath: [-] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Be mindful when Bonded Beasttamer casts Bestial Wrath Enrage and lets its Loyal Saberfang Fixate on you.
- 1246865 Bestial Wrath: [tank] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Bestial Wrath [spell 1246865] enrages the mob and their Loyal Saberfang, tanks beware of this damage intake and use soothes if you have them
- 1266207 Reposition: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Note that these mobs will occasionally use Reposition [spell 1266207] to move closer to their target

## 245146 Grizzled Warbringer - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1246957 | Primal Echo | mdt,littlewigs,db2,wcl |  | avoid,tank | 0.0/3.6/9.2 (n 90) | 23.0/23.1/23.9 (n 198) | none 100% | 57.9-100.0% | timer 0.0-9.0s, every 23.0-23.5s | high | confirmed | - |
| 1246986 | Poison Spear Volley | mdt,db2,wcl |  | avoid,tank | 6.0/10.4/14.6 (n 77) | 18.2/23.1/23.5 (n 184) | none 100% | 47.8-99.9% | timer 6.0-14.5s, every 18.0-23.5s | high | confirmed | - |

Notes (never timings; player response in brackets):

- 1246957 Primal Echo: [avoid,tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Dodge the Grizzled Warbringer 's Poison Spear Volley ground puddles and use defensive as appropriate during the Primal Echo cast.
- 1246957 Primal Echo: [tank] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Healers be ready for the AoE damage from Primal Echo [spell 1246957] and be ready to use defensives if needed
- 1246986 Poison Spear Volley: [avoid,tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Dodge the Grizzled Warbringer 's Poison Spear Volley ground puddles and use defensive as appropriate during the Primal Echo cast.
- 1246986 Poison Spear Volley: [avoid] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Avoid the circles created by Poison Spear Volley [spell 1246986]

## 245148 Grizzled Warbringer - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1247030 | Poison Spear Volley | mdt,db2,wowhead |  | avoid,tank | - | - | - | - | unknown | none | - | - |
| 1311572 | Melee | mdt,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |

Notes (never timings; player response in brackets):

- 1247030 Poison Spear Volley: [avoid,tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Dodge the Grizzled Warbringer 's Poison Spear Volley ground puddles and use defensive as appropriate during the Primal Echo cast.

## 245190 Loyal Saberfang - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1246865 | Bestial Wrath | mdt,db2 |  | tank | - | - | - | - | unknown | none | - | - |
| 1246882 | Fixate | mdt,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1311695 |  | wowhead |  | tank | - | - | - | - | unknown | none | - | - |

Notes (never timings; player response in brackets):

- 1246865 Bestial Wrath: [-] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Be mindful when Bonded Beasttamer casts Bestial Wrath Enrage and lets its Loyal Saberfang Fixate on you.
- 1246865 Bestial Wrath: [tank] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Bestial Wrath [spell 1246865] enrages the mob and their Loyal Saberfang, tanks beware of this damage intake and use soothes if you have them
- 1311695 : [tank] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Tanks watch your stacks of Shred Armor [spell 1311695] and use defensives or kite if needed

## 245567 Starvation Effigy - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1238799 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1238801 | Insatiable Hunger | mdt,littlewigs,dbm,db2,wcl,wowhead |  | - | 0.0/0.0/0.0 (n 117) | 6.0/6.1/6.6 (n 87) | none 100% | 3.3-99.8% | timer 0.0-0.0s, every 6.0-6.5s | high | confirmed | - |
| 1265629 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |

## 245752 Keen-Eyed Striker - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 110960 | Greater Invisibility | mdt,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1238392 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1238439 | Razor Dive | mdt,littlewigs,dbm,db2,wowhead |  | dispel,tank | - | - | - | - | unknown | none | - | - |
| 1238440 | Razor Dive | db2,wcl,wowhead |  | tank | 4.9/14.6/22.4 (n 2) | 20.9/24.7/28.6 (n 4) | other 100% | 99.7-99.7% | timer 0.0-9.0s, every 20.0-23.0s | medium | confirmed edited | - |
| 1239394 | Scavenge | mdt,db2,wcl,wowhead | yes | interrupt | 0.0/0.0/0.0 (n 29) | - | none 100% | 99.7-100.0% | aggro | high | confirmed | - |

Notes (never timings; player response in brackets):

- 1238439 Razor Dive: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Keep an eye on the stackable Razor Dive Bleed effect coming from Keen-Eyed Striker , if you have multiple stacks, use a defensive.
- 1238439 Razor Dive: [dispel,tank] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Razor Dive [spell 1238439] targets a random player, use a defensive or bleed cleanse if needed
- 1238440 Razor Dive: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Keep an eye on the stackable Razor Dive Bleed effect coming from Keen-Eyed Striker , if you have multiple stacks, use a defensive.
- 1239394 Scavenge: [interrupt] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Interrupt Scavenge [spell 1239352] if near a berry bush to prevent the mob from stealing the offering

## 245855 Spirit of Hunger - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1238687 | Feast of Misery | mdt,littlewigs,dbm,db2,wcl,wowhead |  | tank | 4.4/6.8/7.3 (n 48) | 25.5/26.7/27.9 (n 60) | none 100% | 73.4-98.6% | timer 4.0-7.0s, every 25.5-27.5s | high | confirmed | - |
| 1238725 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1238760 | Starvation Effigy | mdt,db2,wcl,wowhead |  | dispel,tank | 0.7/3.0/3.6 (n 48) | 23.8/25.5/26.7 (n 79) | none 100% | 84.2-99.4% | timer 0.5-3.5s, every 23.5-26.5s | high | confirmed | - |
| 1249737 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |

Notes (never timings; player response in brackets):

- 1238687 Feast of Misery: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide When fighting Spirit of Hunger , use a defensive cooldown when it channels Feast of Misery as it does group-wide damage. In addition, focus down the totem they spawn, as it further weakens your party thanks to its Starvation Effigy aura.
- 1238687 Feast of Misery: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Healers be prepared for the channeled damage from Feast Of Misery [spell 1238687]
- 1238760 Starvation Effigy: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide When fighting Spirit of Hunger , use a defensive cooldown when it channels Feast of Misery as it does group-wide damage. In addition, focus down the totem they spawn, as it further weakens your party thanks to its Starvation Effigy aura.
- 1238760 Starvation Effigy: [dispel] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Focus down the Starvation Effigy [spell 1238760] when it spawns to minimize the number of Insatiable Hunger casts that go off, use curse dispels to remove debuffs as needed

## 246404 Nalorakk (boss) - ScriptName boss_nalorakk_loa_of_war

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1242860 | Echoing Maul | mdt,littlewigs,dbm,db2,wcl,wowhead |  | tank | 0.0/2.6/3.5 (n 30) | 22.7/25.0/41.5 (n 213) | none 100% | 94.6-98.6% | timer 0.0-3.5s, every 22.5-41.5s | high | - | - |
| 1242869 | Echoing Maul | db2,wowhead |  | tank | - | - | - | - | unknown | none | - | - |
| 1242887 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1243002 | Fury of the War God | mdt,db2,wcl,wowhead |  | tank | 50.0/52.6/53.5 (n 30) | 64.6/65.0/65.1 (n 70) | none 100% | 63.0-82.1% | timer 50.0-53.5s, every 64.5-65.0s | high | - | - |
| 1243011 | Fury of the War God | db2,wcl,wowhead |  | tank | 49.0/51.6/52.5 (n 30) | 65.0/65.0/65.0 (n 71) | none 100% | 63.3-82.2% | timer 49.0-52.5s, every 65.0-65.0s | high | - | - |
| 1243273 | Fury of the War God | db2,wcl,wowhead |  | tank | 49.0/51.6/52.5 (n 30) | 64.7/65.0/65.1 (n 71) | none 100% | 63.3-82.2% | timer 49.0-52.5s, every 64.5-65.0s | high | - | - |
| 1243408 | Echoing Fury | mdt,db2,wowhead |  | avoid,tank | - | - | - | - | unknown | none | - | - |
| 1243569 | Overwhelming Onslaught | db2,wcl,wowhead |  | avoid,tank | 8.0/10.6/11.5 (n 30) | 19.1/25.0/40.0 (n 205) | none 100% | 89.7-97.4% | timer 8.0-11.5s, every 19.0-40.0s | high | - | - |
| 1243585 |  | wowhead |  | avoid,tank | - | - | - | - | unknown | none | - | - |
| 1243590 | Overwhelming Onslaught | db2,wowhead |  | avoid,tank | - | - | - | - | unknown | none | - | - |
| 1254622 | Watchful Gaze | mdt,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1255385 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1261976 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1297792 | Overwhelming Onslaught | mdt,db2,wcl,wowhead |  | avoid,tank | 8.0/10.6/11.5 (n 30) | 19.1/25.0/40.0 (n 205) | ally 100% | 81.8-94.9% | timer 8.0-11.5s, every 19.0-40.0s | high | - | - |
| 1297793 | Overwhelming Onslaught | db2,wowhead |  | avoid,tank | - | - | - | - | unknown | none | - | - |
| 1297796 | Stunned | mdt,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1297797 | Forceful Slam | mdt,db2,wcl,wowhead |  | tank | 18.0/20.6/21.5 (n 30) | 19.1/25.0/40.0 (n 194) | none 100% | 76.4-91.6% | timer 18.0-21.5s, every 19.0-40.0s | high | - | - |

Notes (never timings; player response in brackets):

- 1242860 Echoing Maul: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide When you get Echoing Maul , try to position them into the nearby corner; this way, during the Fury of the War God phase, you will handle all of the shades much more easily. The goal of the encounter is to prevent the bear-shades reaching up
- 1242860 Echoing Maul: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Echoing Maul [spell 1242860] debuffs 3 players and forms an Echo on them after a delay, try and drop these in the same general area, near existing echoes if possible, but don't cleave other allies.
- 1242860 Echoing Maul: [-] guide https://wow.gg/guides/den-of-nalorakk Echoing Maul [spell 1242860] Nalorakk unleashes a series of crushing blows on the main target and increases the damage that target takes from his subsequent onslaught.
- 1242860 Echoing Maul: [tank] guide https://wow.gg/guides/den-of-nalorakk Tanks Save defensive cooldowns for Echoing Maul [spell 1242860] and keep in mind that it increases the damage you take from Overwhelming Onslaught [spell 1243585] .
- 1242860 Echoing Maul: [-] guide https://wow.gg/guides/den-of-nalorakk Healers Peak damage occurs during Echoing Maul [spell 1242860] and Echoing Fury [spell 1243408] — ramp up healing during those moments.
- 1242869 Echoing Maul: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide When you get Echoing Maul , try to position them into the nearby corner; this way, during the Fury of the War God phase, you will handle all of the shades much more easily. The goal of the encounter is to prevent the bear-shades reaching up
- 1243002 Fury of the War God: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide When you get Echoing Maul , try to position them into the nearby corner; this way, during the Fury of the War God phase, you will handle all of the shades much more easily. The goal of the encounter is to prevent the bear-shades reaching up
- 1243002 Fury of the War God: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk During Fury Of The War God [spell 1243002] have your whole group make a wall around Zul'jarra in the middle of the room, blocking echoes that attempt to charge at her by standing in their path and taking a small hit of nature damage.
- 1243002 Fury of the War God: [-] guide https://wow.gg/guides/den-of-nalorakk Fury of the War God [spell 1243002] Nalorakk enters a war-god fury, empowering his attacks.
- 1243011 Fury of the War God: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide When you get Echoing Maul , try to position them into the nearby corner; this way, during the Fury of the War God phase, you will handle all of the shades much more easily. The goal of the encounter is to prevent the bear-shades reaching up
- 1243273 Fury of the War God: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide When you get Echoing Maul , try to position them into the nearby corner; this way, during the Fury of the War God phase, you will handle all of the shades much more easily. The goal of the encounter is to prevent the bear-shades reaching up
- 1243408 Echoing Fury: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide When you get Echoing Maul , try to position them into the nearby corner; this way, during the Fury of the War God phase, you will handle all of the shades much more easily. The goal of the encounter is to prevent the bear-shades reaching up
- 1243408 Echoing Fury: [-] guide https://wow.gg/guides/den-of-nalorakk Echoing Fury [spell 1243408] Nalorakk marks players and sends his echoes toward them, dealing damage to anyone near the marked target.
- 1243408 Echoing Fury: [-] guide https://wow.gg/guides/den-of-nalorakk Healers Peak damage occurs during Echoing Maul [spell 1242860] and Echoing Fury [spell 1243408] — ramp up healing during those moments.
- 1243408 Echoing Fury: [avoid] guide https://wow.gg/guides/den-of-nalorakk DPS During Echoing Fury [spell 1243408] spread out so the echoes do not hit allies, and avoid being caught by Overwhelming Onslaught [spell 1243585] .
- 1243569 Overwhelming Onslaught: [avoid] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide During Overwhelming Onslaught , make sure you position behind the shield of Nalorakk to avoid taking lethal damage.
- 1243569 Overwhelming Onslaught: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide After the Overwhelming Onslaught cast, you have to soak the Forceful Slam tank buster.
- 1243569 Overwhelming Onslaught: [-] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Keep everyone healthy during Overwhelming Onslaught as there will be a ton of group-wide damage.
- 1243585 : [-] guide https://wow.gg/guides/den-of-nalorakk Overwhelming Onslaught [spell 1243585] A swift charge that deals heavy damage.
- 1243585 : [tank] guide https://wow.gg/guides/den-of-nalorakk Tanks Save defensive cooldowns for Echoing Maul [spell 1242860] and keep in mind that it increases the damage you take from Overwhelming Onslaught [spell 1243585] .
- 1243585 : [avoid] guide https://wow.gg/guides/den-of-nalorakk DPS During Echoing Fury [spell 1243408] spread out so the echoes do not hit allies, and avoid being caught by Overwhelming Onslaught [spell 1243585] .
- 1243590 Overwhelming Onslaught: [avoid] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide During Overwhelming Onslaught , make sure you position behind the shield of Nalorakk to avoid taking lethal damage.
- 1243590 Overwhelming Onslaught: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide After the Overwhelming Onslaught cast, you have to soak the Forceful Slam tank buster.
- 1243590 Overwhelming Onslaught: [-] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Keep everyone healthy during Overwhelming Onslaught as there will be a ton of group-wide damage.
- 1255385 : [-] guide https://wow.gg/guides/den-of-nalorakk Forceful Roar [spell 1255385] A deafening roar that affects the group.
- 1297792 Overwhelming Onslaught: [avoid] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide During Overwhelming Onslaught , make sure you position behind the shield of Nalorakk to avoid taking lethal damage.
- 1297792 Overwhelming Onslaught: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide After the Overwhelming Onslaught cast, you have to soak the Forceful Slam tank buster.
- 1297792 Overwhelming Onslaught: [-] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Keep everyone healthy during Overwhelming Onslaught as there will be a ton of group-wide damage.
- 1297792 Overwhelming Onslaught: [tank] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Tanks make sure your back is never to an echo, as during Overwhelming Onslaught [spell 1297792] Zul'jarra will jump behind you and put up a shield that the entire group needs to stand behind. Healers be prepared for the 3 large hits, and ta
- 1297793 Overwhelming Onslaught: [avoid] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide During Overwhelming Onslaught , make sure you position behind the shield of Nalorakk to avoid taking lethal damage.
- 1297793 Overwhelming Onslaught: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide After the Overwhelming Onslaught cast, you have to soak the Forceful Slam tank buster.
- 1297793 Overwhelming Onslaught: [-] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide Keep everyone healthy during Overwhelming Onslaught as there will be a ton of group-wide damage.
- 1297797 Forceful Slam: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide After the Overwhelming Onslaught cast, you have to soak the Forceful Slam tank buster.
- 1297797 Forceful Slam: [tank] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Tanks make sure your back is never to an echo, as during Overwhelming Onslaught [spell 1297792] Zul'jarra will jump behind you and put up a shield that the entire group needs to stand behind. Healers be prepared for the 3 large hits, and ta
- 1297797 Forceful Slam: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk If Zul'jarra is hit by Forceful Slam [spell 1297797] or any of the charging echoes she will let out a Demoralizing Scream [spell 1262253], so do your best to prevent this from happening.

## 246409 Zul'jarra - ScriptName npc_nalorakk_zuljarra

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1243018 | Concussive Shock | mdt,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1243078 | Burden of War | mdt,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1243856 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1249186 | Charge | mdt,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1261776 | Defensive Stance | mdt,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1262253 | Demoralizing Scream | mdt,littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |

Notes (never timings; player response in brackets):

- 1243018 Concussive Shock: [-] guide https://wow.gg/guides/den-of-nalorakk Concussive Shock [spell 1243063] A strike that stuns the target.
- 1262253 Demoralizing Scream: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk If Zul'jarra is hit by Forceful Slam [spell 1297797] or any of the charging echoes she will let out a Demoralizing Scream [spell 1262253], so do your best to prevent this from happening.

## 247301 Echo of Nalorakk (boss) - ScriptName npc_nalorakk_echo

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1242869 | Echoing Maul | littlewigs,dbm,db2 |  | tank | - | - | - | - | unknown | none | - | - |
| 1242887 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1242976 | Echoing Maul | mdt,db2,wowhead |  | tank | - | - | - | - | unknown | none | - | - |
| 1243011 | Fury of the War God | littlewigs,dbm,db2 |  | tank | - | - | - | - | unknown | none | - | - |
| 1243569 | Overwhelming Onslaught | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1243590 | Overwhelming Onslaught | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1255570 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1255577 | Spectral Slash | mdt,littlewigs,db2,wowhead |  | avoid | - | - | - | - | unknown | none | - | - |
| 1261781 | Defensive Stance | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |

Notes (never timings; player response in brackets):

- 1242869 Echoing Maul: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide When you get Echoing Maul , try to position them into the nearby corner; this way, during the Fury of the War God phase, you will handle all of the shades much more easily. The goal of the encounter is to prevent the bear-shades reaching up
- 1242976 Echoing Maul: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide When you get Echoing Maul , try to position them into the nearby corner; this way, during the Fury of the War God phase, you will handle all of the shades much more easily. The goal of the encounter is to prevent the bear-shades reaching up
- 1243011 Fury of the War God: [tank] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide When you get Echoing Maul , try to position them into the nearby corner; this way, during the Fury of the War God phase, you will handle all of the shades much more easily. The goal of the encounter is to prevent the bear-shades reaching up
- 1255577 Spectral Slash: [avoid] guide https://www.method.gg/guides/dungeons/den-of-nalorakk In general you'll want to avoid going near echoes, as they'll hit you with Spectral Slash [spell 1255577] if you get too close.

## 248666 Magma Totem - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1246821 | Searing Magma | db2,wcl,wowhead |  | - | 0.0/0.0/0.0 (n 341) | 1.1/31.5/108.5 (n 31) | none 100% | 100.0-100.0% | aggro | high | confirmed | - |
| 1246825 | Searing Magma | mdt,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |

## 250478 The Winter Squall - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1251356 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1251369 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1251370 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1251391 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1251696 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1251783 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1264790 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1309947 | Harsh Winter | mdt,db2,wcl,wowhead |  | - | 0.0/0.0/0.0 (n 30) | - | none 100% | 100.0-100.0% | aggro | high | - | - |
| 1309964 | Harsh Winter | littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |

Notes (never timings; player response in brackets):

- 1309947 Harsh Winter: [-] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide If you choose to engage the The Winter Squall NPC located just before the Sentinel of Winter boss, you need to pay attention to its Harsh Winter aura, especially dangerous if you fight other mobs altogether.
- 1309964 Harsh Winter: [-] guide https://www.icy-veins.com/wow/den-of-nalorakk-dungeon-guide If you choose to engage the The Winter Squall NPC located just before the Sentinel of Winter boss, you need to pay attention to its Harsh Winter aura, especially dangerous if you fight other mobs altogether.
- 1309964 Harsh Winter: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Healers beware of the constant pulsing damage from Harsh Winter [spell 1309964] until this mob is defeated

## 251189 Snow Orb Stalker - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1253083 | Create Bonfire | mdt,db2,wcl,wowhead |  | - | 0.0/0.0/0.0 (n 30) | - | none 100% | 100.0-100.0% | aggro | high | - | - |

## 272074 Volatile Totem - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1309931 | Volatile Flames | mdt,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |

## 0 (environment / unattributed) - not in creature_template

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1233904 | Sheltered | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1239428 | Carrying Supplies | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1247233 | Earthquake | dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1252825 | Harsh Winds | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1271545 | Warding Incense | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |

Notes (never timings; player response in brackets):

- 1252825 Harsh Winds: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk On top of that, later in the dungeon there is another buff that players can grab in the Snowworn Provisions, located about halfway through the Harsh Winds [spell 1252825] gauntlet on the right side. In this case, Night Elves, Trolls, or dru
- 1252825 Harsh Winds: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Moving past the first boss, the terrain eventually becomes snowy and players will need to watch out for the Harsh Winds, finding cover behind terrain which is indicated by a lack of snow in that area. This area also has several new trash mo
- 1252825 Harsh Winds: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Killing this mob stops the Harsh Winds [spell 1252825] from happening
- 1271545 Warding Incense: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Offerings, Warding Incense and Snowworn Provisions
- 1271545 Warding Incense: [-] guide https://www.method.gg/guides/dungeons/den-of-nalorakk Also in this first part of the dungeon are 2 Warding Incense, which druids in bear form or players with 25 skill in Midnight Alchemy can interact with to grant their group a 5% versatility buff for 10mins.
