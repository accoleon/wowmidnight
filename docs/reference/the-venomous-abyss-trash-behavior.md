# The Venomous Abyss (map 3004): behavior spec (raid: boss abilities are C++ scripts; SmartAI drafts cover the trash only)

Written by tools/spawn-recon `spec`. Timings are from **normal** logs only (min/median/p90 seconds, n); other difficulties are shown for reference. Review in spec.json: `confirmed` true/false per ability, `edited: true` keeps a hand-edited `trigger`; re-running `spec` keeps both.

- logs normal: 6 reports, 130 fights

## 257347 Sszorak (boss) - ScriptName boss_sszorak

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 288865 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1277002 | Ravage | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1277025 | Apex Predator | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1277027 | Mutilate | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1277031 | Mutilate | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1277051 | Mutilated Gash | journal,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1277101 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1277105 | Ravage | littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1282869 | Corroding Venom | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1282873 | Corroding Venom | littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1285419 | Raging Crosswinds | journal,littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1285425 | Raging Crosswinds | exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1285447 | Turbulent Gusts | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1285453 | Raging Crosswinds | dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1285616 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1285732 | Howling Maelstrom | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1285733 | Brambles | dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1285961 | Ula'tek's Presence | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1285998 | Mutilated Gash | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1285999 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1286033 | Dig In | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1287008 | Viscous Cyst | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1287072 | Tempest | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1287083 | Tempest | littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1287205 | Viscous Cyst | littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1296215 | Ravage | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1296221 | Mutilate | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1296310 | Caustic Claws | exboss,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1296602 | Caustic Residue | journal,db2,wowhead [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1296667 | Caustic Residue | littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1296898 | Unbound Ferocity | journal,exboss,littlewigs,db2,wowhead [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1297096 | Raging Crosswinds | dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1297111 | Raging Crosswinds | dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1297367 | Serpent's Fury | journal,db2,wowhead [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1297414 | To the Slaughter | journal,db2,wowhead [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1297707 | Virulence | journal,littlewigs,dbm,db2,wowhead [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1299899 | Virulence | littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1300089 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1305621 | Serpent's Fury | littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1305959 | Venomous Surge | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1305963 | Venomous Surge | littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1305998 | Caustic Claws | journal,db2,wowhead [Heroic/Mythic] |  | - | - | - | - | - | unknown | none | - | - |
| 1306120 | Venomous Surge | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1312156 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1312189 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1312219 | Raging Crosswinds | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |

## 257361 Vexhul (boss) - ScriptName boss_twin_fangs

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 288865 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1289192 | Caustic Deluge | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1289237 | Caustic Deluge | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1289993 | Caustic Globule | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1289994 | Caustic Deluge | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1290336 | Eternal Venom | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1290338 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1290480 | Eternal Venom | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1290956 | Stir the Depths | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1291404 | Venomous Emergence | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1291478 | Corrosive Spit | journal,exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1292348 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1292806 | Stir the Depths | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1292807 | Stir the Depths | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1294293 | Vile Flood | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1294605 | Vile Flood | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1295107 | Concentrated Spittle | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1303196 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1308122 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1308711 | Uncoiled Wrath | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1308801 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1308835 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1308841 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1309471 | Noxious Slick | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1310287 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1310360 | Envenomed | journal,littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |

## 257368 Ithraz (boss) - ScriptName boss_twin_fangs

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 288865 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1288484 | Stone Breaker | exboss,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1288538 | Stone Breaker | journal,littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1289092 | Stone Breaker | littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1289153 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1290336 | Eternal Venom | journal,littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1290516 | Ravenous Feast | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1290662 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1290809 | Coiling Ichor | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1290814 | Coiling Ichor | littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1290878 | Coiling Ichor | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1292505 | Congealed Gore | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1292552 | Congealed Gore | littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1292807 | Stir the Depths | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1293979 | Corrosive Spit | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1294605 | Vile Flood | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1294921 | Flood | exboss,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1295049 | Toxic Fumes | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1295115 | Clotted Bolt | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1303230 | Blood Torrent | journal,exboss,littlewigs,dbm,db2,wowhead [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1303235 | Blood Torrent | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1303378 | Barbed Bulwark | journal,db2,wowhead [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1306872 | Sanguine Storm | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1306876 | Sanguine Storm | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1306922 | Congealed Gore | journal,db2,wowhead [Heroic/Mythic] |  | - | - | - | - | - | unknown | none | - | - |
| 1306925 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1308356 | Rouse the Brood | journal,exboss,littlewigs,dbm,db2,wowhead [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1308385 | Visceral Burst | journal,db2 [Mythic only] | yes | - | - | - | - | - | unknown | none | - | - |
| 1308386 | Visceral Burst | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1308482 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1308556 | Submerge | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1308583 | Uncoiled Wrath | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1308711 | Uncoiled Wrath | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1309471 | Noxious Slick | journal,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1310096 | Feasted | journal,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1310099 | Tainted Blood | journal,db2,wowhead [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1310102 | Tainted Blood | littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1310105 | Tainted Burst | journal,db2,wowhead [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1310371 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1313532 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1313533 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |

## 257758 Ula'tek (boss) - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1286834 | Necrotic Vapors | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1286860 | Rage of the Shackled | journal,exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1286885 | Falling Debris | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1286905 | Fury Unleashed | journal,exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1286945 | Unchecked Rage | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1287036 | Poisonous Bite | journal,littlewigs,db2 [Heroic/Mythic] |  | - | - | - | - | - | unknown | none | - | - |
| 1287265 | Spectral Coils | journal,exboss,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1288879 | Serpent's Bite | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1289962 | Blightscale Clutch | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1290779 | Malice | journal,littlewigs,db2 | yes | - | - | - | - | - | unknown | none | - | - |
| 1290990 | Writhing Gestation | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1292188 | Caustic Waves | exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1292403 | Caustic Waves | journal,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1292999 | Submerge | exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1293046 | Serpent's Bite | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1295360 | Malignant Shell | journal,littlewigs,dbm,db2 [Normal/Heroic/LFR] |  | - | - | - | - | - | unknown | none | - | - |
| 1295905 | Serpent's Bite | journal,exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1296301 | Mephitic Thrash | journal,exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1298367 | Mother's Wrath | journal,exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1298417 | Stone Venom | journal,littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1298559 | Gore Rattle | exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1299206 | Rattler Slam | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1299526 | Venomous Heart | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1299650 | Hardened | journal,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1299757 | Toxic Incubation | journal,exboss,littlewigs,dbm,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1299764 | Mother's Boon | journal,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1300312 | Doomscale Shell | journal,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1300530 | Spectral Coils | exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1300635 | Submerge | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1300685 | Soul Constrictor | journal,dbm,db2 [Heroic/Mythic] |  | - | - | - | - | - | unknown | none | - | - |
| 1300751 | Call of the Serpent | journal,exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1300938 | Hobbled | journal,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1301117 | Grasping Fangs | journal,littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1301118 | Grasping Fangs | dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1301213 | Shadow Molt | journal,littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1301268 | Putrid Membrane | journal,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1301510 | Circling Prey | journal,exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1301800 | Acidic Burst | journal,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1302505 | Ula'tek's Bond | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1302842 | Toxic Burn | journal,littlewigs,dbm,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1302982 | Virulent Spit | journal,exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1303410 | Defect: Weakened | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1303414 | Petrifying Sting | journal,littlewigs,dbm,db2 [Heroic/Mythic] |  | - | - | - | - | - | unknown | none | - | - |
| 1304012 | Call of the Serpent | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1304527 | Gore Rattle | exboss,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1305163 | Petrifying Sting | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1305650 | Anguished Cry | journal,littlewigs,dbm,db2 | yes | - | - | - | - | - | unknown | none | - | - |
| 1305709 | Desperate Thrash | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1305775 | Dread Roar | journal,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1306086 | Volatile Purge | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1306119 | Calcified Corpse | journal,littlewigs,dbm,db2 [Normal/LFR] |  | - | - | - | - | - | unknown | none | - | - |
| 1306388 | Greasy Hatchling | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1306393 | Butter Fingers | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1306858 | Warden's Protection | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1306862 | Hatching Doom | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1307612 | Noxious Shell | journal,littlewigs,dbm,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1307635 | Noxious Splash | journal,littlewigs,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1307941 | Revenge | journal,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1308038 | Mass Gestation | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1310738 | Toxic Womb | journal,littlewigs,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1310763 | Fester Burst | journal,littlewigs,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1310764 | Vicious Echoes | journal,db2 | yes | - | - | - | - | - | unknown | none | - | - |
| 1311037 | Mother's Wrath | exboss,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1311600 | Blight Vein | journal,db2 [Normal/LFR] |  | - | - | - | - | - | unknown | none | - | - |
| 1311602 | Blight Vein | dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1311609 | Blight Vein | journal,littlewigs,db2 [Heroic/Mythic] |  | - | - | - | - | - | unknown | none | - | - |
| 1311611 | Grasping Fangs | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1312150 | Rancid Yolk | journal,littlewigs,dbm,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1312967 | Volatile Purge | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1313355 | Doomscale Cauldron | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1313529 | Ingested Venom | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1313531 | Acidic Expulsion | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1313757 | Boiling Venom | journal,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1315342 | Boiling Venom | journal,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1316356 | Volatile Purge | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1318329 | Calcified Corpse | journal,db2 [Heroic/Mythic] |  | - | - | - | - | - | unknown | none | - | - |

## 257911 Zul'jan (boss) - ScriptName boss_coiled_altar

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1282403 | Coalesced Venom | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1282419 | Volatile Venom | journal,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1298381 | Defilement of the Coiled Altar | journal,exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1298591 | Defiled Ground | journal,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1298795 | Corrupted Toxin | journal,littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1299267 | Grim Guillotine | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1299301 | Grim Execution | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1299396 | Death's Embrace | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1299401 | Death's Whisper | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1299838 | Venom Rupture | journal,littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1299960 | Toxic Deluge | journal,exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1307279 | Blighted Sever | journal,exboss,littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1309940 | Guillotined | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1310013 | Tainted Blood | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1310498 | Mutagenic Venom | journal,littlewigs,dbm,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1310544 | Virulent Mutation | journal,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |

## 258556 Household Attendant (boss) - no SmartAI casts

No ability from any source (no hostile cast in the logs, nothing from Wowhead or the boss mods).

## 258557 Breath of Ula'tek (boss) - ScriptName boss_entombed_sentinel

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 26662 | Berserk | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 288865 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284207 | Living Venom | journal,db2,wowhead [Heroic/Mythic] |  | - | - | - | - | - | unknown | none | - | - |
| 1284209 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284251 | Venom Coagulation | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284257 | Contaminate | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1284434 | Toxic Droplets | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284451 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284452 | Noxious Blast | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284458 | Empowering Slam | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284494 | Mark of Acid | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284500 | Mark of Acid | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284606 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284813 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284941 | Cultivated Burst | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284947 | Cultivated Burst | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284948 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1290189 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |

## 258558 Blood of Ula'tek (boss) - ScriptName boss_entombed_sentinel

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 26662 | Berserk | exboss,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 288865 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284208 | Blood Venom | journal,db2,wowhead [Heroic/Mythic] |  | - | - | - | - | - | unknown | none | - | - |
| 1284210 | Blood Venom | littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284471 | Blighted Blood | journal,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284483 | Blighted Blood | exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284485 | Debilitating Miasma | exboss,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1284487 | Bloodvenom Injection | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284491 | Bloodvenom Injection | littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284494 | Mark of Acid | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284500 | Mark of Acid | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1284503 | Mark of Blood | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284506 | Mark of Blood | littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284588 | Vitriolic Stasis | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284590 | Helical Toxins | journal,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284813 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284941 | Cultivated Burst | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284947 | Cultivated Burst | littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284948 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1288232 | Unstable Miasma | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1288260 | Unstable Miasma | littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1288282 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1288297 | Clinging Murk | journal,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1290193 | Ula'tek's Dominance | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1296878 | Shifting Protovenom | journal,exboss,littlewigs,dbm,db2,wowhead [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1296880 | Shifting Protovenom | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1296962 | Protovenom Eruption | journal,db2,wowhead [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1303097 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1310126 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |

## 259181 Vashnik (boss) - ScriptName boss_vashnik_the_malignant

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 288865 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1280189 | Malignant Burst | journal,littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1280881 | Toxic Outpouring | dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1280934 | Dripping Fangs | littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1280935 | Dripping Fangs | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1281907 | Plague Froth | journal,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1281908 | Plague Froth | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1281910 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1281913 | Plague Froth | dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1281925 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1282114 | Adaptive Infection | dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1282117 | Adaptive Infection | journal,littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1282509 | Malignant Catalyst | dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1282516 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1282525 | Malignant Catalyst | journal,littlewigs,db2,wowhead [Heroic/Mythic] |  | - | - | - | - | - | unknown | none | - | - |
| 1282601 | Catalytic Bile | journal,db2 [Heroic/Mythic] |  | - | - | - | - | - | unknown | none | - | - |
| 1282602 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1282616 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1283164 | Imbibe | journal,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1284561 | Toxic Vapor | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284563 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284663 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284669 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284670 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284671 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1285979 | Caustic Surge | journal,littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1286631 | Splitting Clot | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1286737 | Umbral Ejection | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1291461 | Virulent Fumes | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1291467 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1291530 | Sanguineous Fortitude | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1293968 | Shadow Infusion | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1293969 | Blood Infusion | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1293971 | Flame Infusion | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1294994 | Stygian Infection | journal,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1295173 | Exploding Infection | journal,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1295209 | Caustic Explosion | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1295224 | Siphoning Infection | littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1295229 | Siphon Blood | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1295380 | Siphoning Infection | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1295798 | Plague Wave | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1296335 | Desquamating Venom | dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1297226 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1297291 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1297338 | Deadly Venom | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1298484 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1298489 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1298490 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1298582 | Hemo Expulsion | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1298583 | Gloom Expulsion | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1298587 | Conflagrating Expulsion | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1299941 | Siphoning Infection | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1302489 | Stygian Burst | journal,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1304459 | Malignance | journal,littlewigs,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1305833 | Congealing Bolt | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1305902 | Burning Presence | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1312366 | Miasmic Coating | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1314273 | Thinned Blood | journal,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1314345 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1314837 | Hardened Venom | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |

## 259319 Zul'jarra - no SmartAI casts

No ability from any source (no hostile cast in the logs, nothing from Wowhead or the boss mods).

## 259417 Lady Liadrin - no SmartAI casts

No ability from any source (no hostile cast in the logs, nothing from Wowhead or the boss mods).

## 259447 Zul'jan - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1282403 | Coalesced Venom | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1282419 | Volatile Venom | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1286837 | Gravebound | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1298381 | Defilement of the Coiled Altar | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1298591 | Defiled Ground | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1298795 | Corrupted Toxin | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1299267 | Grim Guillotine | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1299301 | Grim Execution | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1299396 | Death's Embrace | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1299401 | Death's Whisper | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1299838 | Venom Rupture | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1299960 | Toxic Deluge | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1307279 | Blighted Sever | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1309940 | Guillotined | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1310013 | Tainted Blood | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1310498 | Mutagenic Venom | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1310544 | Virulent Mutation | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |

## 259854 Hex Lord Malacrass (boss) - ScriptName boss_coiled_altar

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 288865 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 434481 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1282281 | Venomfang | exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1282287 | Venomfang | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1282487 | Fangs of the Coiled Altar | journal,exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1283290 | Noxious Ground | journal,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1283345 | Twinfang Toxin | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1283485 | Guillotine | exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1283489 | Guillotine | journal,littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1283606 | Execution | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1283623 | Widow's Kiss | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1283631 | Widow's Touch | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1283832 | Axegrinder | journal,exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1285017 | Axegrinder | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1285643 | Dreadmarch | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1285911 | Unnerving Fixation | journal,exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1286308 | Shadowfang | exboss,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1286399 | Wail of Terror | journal,littlewigs,dbm,db2 | yes | - | - | - | - | - | unknown | none | - | - |
| 1286441 | Spiritcackle | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1286573 | Soul Sever | exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1286620 | Soul Sever | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1286837 | Gravebound | journal,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1286895 | Gloombomb | journal,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1286901 | Gloombomb | dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1286912 | Veil of Twilight | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1286918 | Eternal Nightfall | journal,exboss,littlewigs,dbm,db2,wowhead | yes | - | - | - | - | - | unknown | none | - | - |
| 1286947 | Suffocating Darkness | journal,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1287200 | Blighted Toxin | exboss,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1287227 | Blighted Toxin | exboss,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1287718 | Reclaim Essence | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1287722 | Spirit Erasure | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1288624 | Dreadful Presence | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1288635 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1289798 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1289900 | Dreadmarch | exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1297435 | Dreadmarch | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1297445 | Dreadmarch | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1297906 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1298594 | Defilement of the Coiled Altar | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1299266 | Grim Guillotine | exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1299680 | Sever | journal,exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1300322 | Twinfang Toxin | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1300665 | Spirit Erasure | littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1301690 | Sever | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1304028 | Deathguard | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1304032 | Soulbinding | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1304033 | Ghastly Regeneration | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1306906 | Venomfang | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1307009 | Despair | journal,db2 [Normal/LFR] |  | - | - | - | - | - | unknown | none | - | - |
| 1307130 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1307184 | Dread Bolt | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1307403 | Blighted Sever | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1307425 | Guillotine | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1307652 | Grim Guillotine | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1307959 | Soul Sever | littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1307967 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1308323 | Retaliatory Malice | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1308330 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1309105 | Spirit Shield | journal,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1309174 | Caustic Secretion | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1309944 | Guillotined | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1309987 | Soulbound | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1309995 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1310732 | Malevolent Resonance | journal,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1310744 | Malevolent Resonance | littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1310752 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1310881 | Gloombomb | littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1310882 | Gloombomb | journal,exboss,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1310883 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1312132 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1312424 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1312630 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1313196 | Soulbound | journal,db2,wowhead [LFR only] |  | - | - | - | - | - | unknown | none | - | - |
| 1315202 | Consumed by Resentment | journal,db2 [Heroic/Mythic] |  | - | - | - | - | - | unknown | none | - | - |
| 1316728 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |

## 259927 Nek'zali the Soulcoiler (boss) - ScriptName boss_nekzali_the_soulcoiler

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1490 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 288865 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284032 | Soulcoil Well | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1284033 | Soulcoil Rite | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1284034 | Uncoiled Rage | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284103 | Possession Barrage | journal,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284109 | Hollowing Strikes | littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1284110 | Hollowing Strikes | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1285623 | Soulcoil Well | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1285681 | Soulcoil Ignition | journal,exboss,littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1287198 | Latent Cultist | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1287426 | Essence Rend | journal,exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1287427 | Essence Rend | dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1287434 | Essence Rend | littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1287533 | Gravebound Advance | journal,littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1287663 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1288554 | Latent Cultist | littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1288772 | Soulcoil Rite | littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1289683 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1289696 | Tether of Awakening | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1289902 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1289923 | Call of Devotion | exboss,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1290001 | Uncoiling | exboss,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1290003 | Uncoiling | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1290361 | Soulcoiled | journal,littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1290390 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1290679 | Vengeful Hiss | exboss,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1292034 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1292036 | Possession Barrage | exboss,littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1292315 | Uncoiling | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1292899 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1293212 | Grasping Depths | journal,exboss,littlewigs,dbm,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1293214 | Grasping Depths | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1293497 | Entwined Step | journal,exboss,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1293660 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1293664 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1294729 | Corpse Blight | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1294846 | Anguished Echoes | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1295124 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1295263 | Vessel of Awakening | journal,db2 [Heroic/Mythic] |  | - | - | - | - | - | unknown | none | - | - |
| 1295397 | Restless Amani | exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1296134 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1297624 | Ritual Burn | journal,littlewigs,dbm,db2,wowhead [Heroic/Mythic] |  | - | - | - | - | - | unknown | none | - | - |
| 1298698 | Residual Toll | dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1299673 | Invoke | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1299722 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1299988 | Immortal Coil | journal,littlewigs,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1300235 | Soul Exhaustion | journal,littlewigs,dbm,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1300238 | Soulcoiler's Curse | journal,db2 [Mythic only] | yes | - | - | - | - | - | unknown | none | - | - |
| 1300239 | Swirling Spirit | journal,littlewigs,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1300524 | Immortal Coil | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1301505 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1305361 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1305421 | Hungering Pyre | exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1305993 | Residual Toll | exboss,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1306666 | Hungering Pyre | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1307939 | Corpse Blight | littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |

## 261477 Venomfang Juggernaut - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 121308 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 288865 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1290138 | Rending Slash | db2,wcl,wowhead |  | - | 0.0/6.4/11.6 (n 95) | 15.8/18.8/22.1 (n 12) | none 100% | 4.7-98.4% | timer 0.0-11.5s, every 15.5-22.0s | high | confirmed | - |
| 1290140 | Enrage | db2,wcl,wowhead |  | - | 4.0/12.9/21.7 (n 95) | - | none 100% | 11.4-49.4% | timer 4.0-21.5s, once | high | confirmed | - |
| 1303951 | Savage Bellow | db2,wcl,wowhead |  | - | 0.0/4.9/9.7 (n 95) | 19.9/22.3/27.6 (n 16) | none 100% | 6.3-99.9% | timer 0.0-9.5s, every 19.5-27.5s | high | confirmed | - |

## 261479 Venomfang Infuser - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 121308 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 288865 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1290183 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1290198 | Toxin Infusion | db2,wcl,wowhead | yes | - | 0.0/6.8/24.2 (n 62) | 33.2/34.4/42.9 (n 4) | ally 59%, self 41% | 6.0-79.2% | timer 0.0-24.0s, every 33.0-42.5s | high | confirmed | - |

## 261480 Lurking Venomspitter - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1290774 | Venom Burst | db2,wcl,wowhead | yes | - | 0.0/0.0/0.0 (n 2) | 3.5/6.7/7.3 (n 6) | other 100% | 99.4-99.7% | timer 0.0-0.0s, every 3.5-7.0s | medium | confirmed | - |

## 261484 Ravenous Hatchling - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1290565 | Piercing Bite | db2,wcl,wowhead |  | - | 0.0/0.7/5.1 (n 102) | 0.0/4.9/20.6 (n 172) | other 85%, tank 15% | 2.1-100.0% | timer 0.0-5.0s, every 0.0-20.5s | high | confirmed | - |

## 261486 Venomfang Tracker - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 121308 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1290573 | Barrage | db2,wcl,wowhead |  | - | 0.0/9.3/30.2 (n 25) | 16.2/20.2/23.5 (n 12) | none 100% | 3.1-100.0% | timer 0.0-30.0s, every 16.0-23.5s | high | confirmed | - |
| 1290574 | Shoot | db2,wcl,wowhead |  | - | 0.0/0.0/0.0 (n 34) | 2.0/2.4/5.1 (n 270) | other 71%, tank 29% | 93.2-100.0% | timer 0.0-0.0s, every 2.0-5.0s | high | confirmed | - |

## 261487 Thunderous Amazard - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1290552 | Reverberating Roar | db2,wcl,wowhead |  | - | 3.6/5.4/18.0 (n 5) | 18.2/20.7/48.7 (n 5) | none 100% | 42.4-98.6% | timer 3.5-18.0s, every 18.0-48.5s | medium | confirmed | - |
| 1290558 | Reverberating Roar | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1299675 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |

## 261488 Writhing Behemoth - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 288865 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1290036 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1290154 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1299461 | Tail Whip | db2,wcl,wowhead |  | - | 4.4/6.2/7.7 (n 37) | 18.2/20.7/27.8 (n 12) | none 100% | 11.4-98.3% | timer 4.0-7.5s, every 18.0-27.5s | high | confirmed | - |
| 1299462 | Corrosive Effluvium | db2,wcl,wowhead |  | - | 0.0/0.1/0.2 (n 37) | 0.0/0.2/2.4 (n 610) | other 93%, tank 7% | 96.1-100.0% | timer 0.0-0.0s, every 0.0-2.0s | high | rejected | - |
| 1299463 | Corrosive Effluvium | db2,wcl,wowhead |  | - | 0.0/0.0/0.0 (n 36) | - | none 100% | 97.7-100.0% | aggro | high | confirmed | - |
| 1303373 | Corrosive Effluvium | db2,wcl,wowhead |  | - | 0.0/0.0/0.0 (n 1) | - | none 100% | 100.0-100.0% | aggro | low | rejected | - |

## 261489 Venomous Skyfiend - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1290570 | Double Bite | db2,wcl,wowhead |  | - | 2.4/4.1/6.6 (n 5) | 15.0/17.2/24.9 (n 6) | tank 70%, other 30% | 22.1-98.4% | timer 2.0-6.5s, every 15.0-24.5s | medium | confirmed | - |
| 1290571 | Double Bite | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1306074 | Savage Wingburst | db2,wcl,wowhead |  | - | 7.3/8.7/10.1 (n 5) | 27.1/27.1/27.8 (n 3) | none 100% | 62.1-94.9% | timer 7.0-10.0s, every 27.0-27.5s | medium | confirmed | - |
| 1306116 | Gale Force Winds | db2,wcl,wowhead |  | - | 9.4/11.0/12.2 (n 4) | 0.0/0.0/0.5 (n 288) | other 91%, tank 9% | 60.5-94.7% | timer 9.0-12.0s, every 0.0-0.5s | medium | rejected | - |

## 261490 Venomfang Seer - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 121308 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1290147 | Poison Bolt | db2,wcl,wowhead | yes | - | 0.0/0.0/0.2 (n 83) | 0.4/3.6/6.1 (n 211) | other 92%, tank 8% | 52.6-100.0% | timer 0.0-0.0s, every 0.0-6.0s | high | confirmed | - |
| 1297029 | Serpent Ward | db2,wcl,wowhead |  | - | 0.0/12.9/14.6 (n 60) | 19.1/25.5/27.8 (n 13) | none 100% | 0.5-100.0% | timer 0.0-14.5s, every 19.0-27.5s | high | confirmed | - |

## 261491 Noxiss Venomcrest - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 121308 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1290147 | Poison Bolt | db2,wcl,wowhead | yes | - | 0.0/0.0/0.0 (n 5) | 2.8/3.4/6.6 (n 7) | other 57%, tank 43% | 99.6-100.0% | timer 0.0-0.0s, every 2.5-6.5s | high | confirmed | - |
| 1301686 | Harvest Blood | db2,wcl,wowhead |  | - | 5.0/5.8/6.7 (n 5) | - | none 100% | 75.3-99.2% | timer 5.0-6.5s, once | medium | confirmed | - |
| 1301689 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1301774 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1301776 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1301777 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1301779 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |

## 261492 Gorefang the Reaver - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 121308 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1303333 | Gore | db2,wcl,wowhead |  | - | 4.3/5.2/6.1 (n 6) | - | tank 67%, other 33% | 57.6-86.5% | timer 4.0-6.0s, once | medium | confirmed | - |
| 1303342 | Skullsplit | db2,wcl,wowhead |  | - | 14.6/14.8/15.6 (n 5) | - | none 100% | 7.3-27.6% | timer 14.5-15.5s, once | medium | confirmed | - |
| 1303354 | Impale | db2,wcl,wowhead |  | - | 9.7/9.7/10.6 (n 6) | - | none 100% | 30.6-77.3% | timer 9.5-10.5s, once | medium | rejected | - |
| 1303357 | Impale | db2,wcl,wowhead |  | - | 9.7/9.7/10.6 (n 6) | - | none 100% | 20.3-66.7% | timer 9.5-10.5s, once | medium | confirmed | - |
| 1303451 | Grievous Wound | db2,wcl,wowhead |  | - | 7.3/8.2/9.1 (n 6) | 0.0/0.0/4.2 (n 19) | other 84%, tank 16% | 57.6-86.5% | timer 7.0-9.0s, every 0.0-4.0s | high | rejected | - |

## 261502 Corrosive Venom - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1290224 | Toxic Expulsion | db2,wcl,wowhead |  | - | 0.0/0.0/4.0 (n 117) | - | none 100% | 0.0-26.6% | death | high | confirmed | - |

## 261503 Frightmaw - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1290578 | Massive Stomp | db2,wcl,wowhead |  | - | 12.9/14.1/14.8 (n 5) | 34.4/34.4/34.4 (n 1) | none 100% | 6.6-89.1% | timer 12.5-14.5s, every 34.0-34.0s | medium | confirmed | - |
| 1290735 | Terrifying Roar | db2,wcl,wowhead |  | - | 3.6/4.8/5.9 (n 5) | 33.2/33.2/33.2 (n 1) | none 100% | 48.5-96.2% | timer 3.5-5.5s, every 33.0-33.0s | medium | confirmed | - |

## 261835 First Mate Nama (boss) - ScriptName boss_lost_explorer

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 288865 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1286921 | Icebound Flames | journal,exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1286922 | Icebound Flames | littlewigs,dbm,db2 | yes | - | - | - | - | - | unknown | none | - | - |
| 1290711 | Blink Nova | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1290740 | Blink Nova | exboss,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1290742 | Blink Nova | exboss,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1290743 | Blink Nova | exboss,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1291390 | Cataclysmic Invocation | journal,exboss,littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1291759 | Shell Spin | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1291918 | Shell Spin | littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1291929 | Steady Strikes | littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1291930 | Steady Strikes | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1292388 | Evil Eyes | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1292779 | Final Ascension | exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1292780 | Final Ascension | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1292785 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1295449 | Malevolent Presence | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1295451 | Dark Whispers | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1295817 | Fling Fish | exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1295854 | Shredding Shards | journal,exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1295858 | Shredding Shards | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1295886 | Frostfire Volley | exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1295893 | Frostfire Volley | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1295928 | Burning Flames | journal,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1295935 | Frostfire Volley | exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1295952 | Elemental Explosion | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1295954 | Piercing Frost | journal,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1296025 | Blink Nova | journal,exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1296061 | Shell Spin | journal,exboss,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1296062 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1296092 | Mighty Thud | journal,exboss,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1296094 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1296095 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1296133 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1296135 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1296227 | Relentless Escalation | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1296228 | Relentless Escalation | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1296249 | Explosive Surprise | littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1296535 | Disgusting Fish | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1297022 | Mor'zahi's Command | journal,littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1297646 | United Defense | journal,db2,wowhead [Heroic/Mythic] |  | - | - | - | - | - | unknown | none | - | - |
| 1297648 | Frost Patch | journal,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1297649 | Fire Patch | journal,littlewigs,dbm,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1299854 | Bounce | littlewigs,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1300237 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1301667 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1310500 | Aftershock | journal,littlewigs,db2,wowhead [Normal/Heroic/LFR] |  | - | - | - | - | - | unknown | none | - | - |
| 1313126 | Dark Unity | journal,db2 [LFR only] |  | - | - | - | - | - | unknown | none | - | - |
| 1313303 | Fishy Feedback | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1313690 | Aftershock | journal,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |

## 261843 Scrollsage Iku (boss) - ScriptName boss_lost_explorer

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 288865 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1286922 | Icebound Flames | db2,wowhead | yes | - | - | - | - | - | unknown | none | - | - |
| 1291390 | Cataclysmic Invocation | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1292784 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1294334 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1295854 | Shredding Shards | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1295858 | Shredding Shards | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1295891 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1295893 | Frostfire Volley | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1295928 | Burning Flames | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1295952 | Elemental Explosion | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1295954 | Piercing Frost | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1295985 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1296021 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1296025 | Blink Nova | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1297648 | Frost Patch | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1297649 | Fire Patch | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1301667 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1310616 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1310662 | Piercing Frost | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1310667 | Burning Flames | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |

## 261848 Trader Gebbo (boss) - ScriptName boss_lost_explorer

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 288865 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1291933 | Throw Junk | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1291934 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1291935 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1292104 | Mushroom Toss | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1292105 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1292786 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1296245 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1296247 | Concussive Blast | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1296249 | Explosive Surprise | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1296251 | Smashing Shovel | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1296252 | Smashing Shovel | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1297625 | Explosive Surprise | journal,exboss,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1297650 | Spreading Flames | journal,littlewigs,dbm,db2 [Heroic/Mythic] |  | - | - | - | - | - | unknown | none | - | - |
| 1299855 | Bounce | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1301667 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1305618 | Fungal Burst | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1305844 | Blast Wave | journal,littlewigs,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1306127 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1306137 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1306145 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1308853 | Splinters | journal,littlewigs,dbm,db2,wowhead [Normal/Heroic/LFR] |  | - | - | - | - | - | unknown | none | - | - |
| 1310027 | Relic Rupture | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1312853 | Splinters | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1312868 | Splinters | journal,db2 [Mythic only] |  | - | - | - | - | - | unknown | none | - | - |
| 1314061 | Spreading Flames | db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |

## 261889 Vigilant Protector - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1298401 | Bulwark of the Protector | db2,wcl,wowhead |  | - | 6.1/8.4/10.1 (n 20) | - | none 100% | 1.7-97.0% | timer 6.0-10.0s, once | high | confirmed | - |
| 1298402 | Bulwark of the Protector | db2,wcl,wowhead |  | - | 9.6/11.8/13.7 (n 18) | 0.0/0.0/0.5 (n 242) | self 91%, ally 5%, other 5% | 1.7-97.0% | timer 9.5-13.5s, every 0.0-0.5s | high | rejected | - |
| 1298403 | Bulwark of the Protector | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1299468 | Shield Bash | db2,wcl,wowhead |  | - | 0.7/5.9/16.1 (n 19) | 20.6/20.7/23.6 (n 3) | other 50%, tank 50% | 6.3-97.3% | timer 0.5-16.0s, every 20.5-23.5s | high | confirmed | - |

## 261890 Soulcoiler Revenant - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1299465 | Spirit Bolt | db2,wcl,wowhead | yes | - | 0.0/0.0/0.0 (n 30) | 2.6/3.6/10.2 (n 32) | other 94%, tank 6% | 94.9-100.0% | timer 0.0-0.0s, every 2.5-10.0s | high | confirmed | - |
| 1299466 | Necrotic Anguish | db2,wcl,wowhead |  | - | 6.5/10.5/13.7 (n 28) | 40.0/40.0/40.0 (n 1) | none 100% | 0.3-99.6% | timer 6.5-13.5s, every 40.0-40.0s | high | confirmed | - |
| 1299467 | Necrotic Anguish | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |

## 261892 Soulcoiler Oracle - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1299465 | Spirit Bolt | db2,wcl,wowhead | yes | - | 0.0/0.0/0.0 (n 16) | - | none 100% | - | timer 0.0-0.0s, every 2.5-10.0s | medium | confirmed edited | - |
| 1299745 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |

## 261893 Soulcoiler Defender - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1299744 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |

## 261894 Soulcoiler Axethrower - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1299742 | Throw Axe | db2,wcl,wowhead |  | - | 0.0/0.0/0.0 (n 16) | - | none 100% | - | aggro | medium | confirmed | - |

## 262172 First Mate Nama - no SmartAI casts

No ability from any source (no hostile cast in the logs, nothing from Wowhead or the boss mods).

## 262174 Trader Gebbo - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1291933 | Throw Junk | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1292104 | Mushroom Toss | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1296247 | Concussive Blast | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1296252 | Smashing Shovel | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1297625 | Explosive Surprise | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1297650 | Spreading Flames | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1299855 | Bounce | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1305618 | Fungal Burst | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1305844 | Blast Wave | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1308853 | Splinters | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1310027 | Relic Rupture | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1312868 | Splinters | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |

## 263039 Venomfang Assassin - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 121308 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 288865 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1288906 | Stealth | db2,wcl,wowhead |  | - | 0.0/0.0/0.0 (n 2) | - | none 100% | 100.0-100.0% | aggro | low | confirmed | - |
| 1289080 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1302106 | Fan of Knives | db2,wcl,wowhead |  | - | 0.0/4.5/8.2 (n 76) | 15.8/18.0/19.2 (n 13) | none 100% | 1.4-100.0% | timer 0.0-8.0s, every 15.5-19.0s | high | confirmed | - |

## 263050 Echo of Jawae (boss) - ScriptName npc_venomous_abyss_echo_of_jawae

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1289696 | Tether of Awakening | journal,db2 |  | - | - | - | - | - | unknown | none | - | - |
| 1289855 | Hungering Pyre | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1289875 | Cremation | journal,littlewigs,db2,wowhead [Heroic/Mythic] |  | - | - | - | - | - | unknown | none | - | - |
| 1292248 | Soul Transfer | journal,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1294742 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1294933 | Slithering Flame | journal,littlewigs,dbm,db2,wowhead |  | - | - | - | - | - | unknown | none | - | - |
| 1295085 |  | wowhead |  | - | - | - | - | - | unknown | none | - | - |

## 263594 Venomweaver Vexhiss - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1290147 | Poison Bolt | db2,wcl,wowhead | yes | - | 0.0/0.0/2.2 (n 6) | 2.8/3.4/6.2 (n 4) | other 100% | - | timer 0.0-2.0s, every 2.5-6.0s | high | confirmed | - |
| 1305384 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1305386 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1305396 | Venom Volley | db2,wcl,wowhead |  | - | 14.0/15.6/18.6 (n 3) | - | none 100% | 11.8-67.8% | timer 14.0-18.5s, once | low | confirmed | - |

## 265781 Strongblood Jak'mo - no SmartAI casts

No ability from any source (no hostile cast in the logs, nothing from Wowhead or the boss mods).

## 266403 Vashnik - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1296878 | Shifting Protovenom | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1296880 | Shifting Protovenom | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1296882 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1296962 | Protovenom Eruption | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1297724 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |

## 266441 Serpent Ward - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1297026 | Flame Spit | db2,wcl,wowhead |  | - | 0.0/0.0/0.0 (n 58) | 1.1/2.4/3.0 (n 156) | other 87%, tank 13% | 3.8-100.0% | timer 0.0-0.0s, every 1.0-3.0s | high | confirmed | - |

## 266447 Insatiable Wind Serpent - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1290576 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |

## 266538 Shriekcoil - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1303992 | Toxic Regurgitation | db2,wcl,wowhead |  | - | 0.0/0.0/3.1 (n 5) | 15.8/15.8/15.8 (n 1) | none 100% | 72.6-91.3% | timer 0.0-3.0s, every 15.5-15.5s | medium | confirmed | - |
| 1304016 | Toxic Regurgitation | db2,wcl,wowhead |  | - | 6.0/6.1/10.5 (n 5) | 0.0/0.6/2.7 (n 11) | other 100% | 33.4-69.1% | timer 6.0-10.5s, every 0.0-2.5s | medium | rejected | - |
| 1304373 | Noxious Shriek | db2,wcl,wowhead |  | - | 4.8/4.9/8.3 (n 5) | - | none 100% | 35.3-68.6% | timer 4.5-8.0s, once | medium | confirmed | - |
| 1304374 | Noxious Shriek | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |

## 267077 Mor'zahi - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1292388 | Evil Eyes | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1292780 | Final Ascension | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1295449 | Malevolent Presence | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1295451 | Dark Whispers | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1297022 | Mor'zahi's Command | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1313126 | Dark Unity | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1313303 | Fishy Feedback | db2,wowhead |  | - | - | - | - | - | unknown | none | rejected | - |

## 267418 Gore Rattle - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1298570 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |

## 268376 Venomfang Acolyte - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 121308 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 288865 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1301397 | Exsanguinate | db2,wcl,wowhead |  | - | 0.0/0.0/0.0 (n 18) | 6.1/9.5/10.2 (n 48) | other 94%, tank 6% | 97.4-100.0% | timer 0.0-0.0s, every 6.0-10.0s | high | confirmed | - |
| 1301672 | Blood Transfusion | db2,wcl,wowhead |  | - | 4.9/8.5/9.0 (n 18) | 0.0/0.0/18.2 (n 61) | other 99%, tank 1% | 33.9-100.0% | timer 4.5-9.0s, every 0.0-18.0s | high | rejected | - |

## 268485 Venomfang Venomcaller - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 121308 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1290147 | Poison Bolt | db2,wcl,wowhead | yes | - | 4.9/4.9/5.1 (n 5) | 3.6/6.1/7.1 (n 3) | other 100% | 18.3-18.3% | timer 4.5-5.0s, every 3.5-7.0s | medium | confirmed | - |
| 1298372 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1300453 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1301497 | Toxigenesis | db2,wcl,wowhead |  | - | 0.0/0.0/0.4 (n 5) | - | none 100% | 83.4-97.6% | aggro | medium | confirmed | - |
| 1301499 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |

## 268486 Venomfang Venomcaller - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 121308 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1290147 | Poison Bolt | db2,wcl,wowhead | yes | - | 4.8/4.9/4.9 (n 5) | 3.7/6.7/8.1 (n 4) | tank 100% | 29.0-29.0% | timer 4.5-4.5s, every 3.5-8.0s | medium | confirmed | - |
| 1298372 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1298376 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1301497 | Toxigenesis | db2,wcl,wowhead |  | - | 0.0/0.0/0.0 (n 5) | - | none 100% | 94.3-99.5% | aggro | medium | confirmed | - |
| 1301499 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |

## 268495 Corrosive Venom - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1290224 | Toxic Expulsion | db2,wcl,wowhead |  | - | 0.0/0.0/3.4 (n 66) | - | none 100% | 0.1-21.6% | death | high | confirmed | - |

## 269071 Hatchling of Vexhul - no SmartAI casts

| spell | name | sources | int | player response | first s | repeat s | target | hp at 1st cast | trigger | conf | review | other difficulties (reference only) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 132951 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 317898 |  | wowhead |  | - | - | - | - | - | unknown | none | rejected | - |
| 1303375 | Spew Venom | db2,wcl,wowhead | yes | - | 0.0/0.0/0.0 (n 58) | 0.9/3.5/3.7 (n 109) | other 94%, tank 6% | 0.8-100.0% | timer 0.0-0.0s, every 0.5-3.5s | high | confirmed | - |
