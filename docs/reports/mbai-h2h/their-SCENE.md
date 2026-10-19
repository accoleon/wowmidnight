# SCENE — how these shots were produced

Slice `mbai-shots`, branch `slice/mbai-shots` @ `fbc7ac1ef3` (base `slice/mbai-probe`, which is
MidnightBotAI 4.8 + the three `WorldSession` hooks + the MariaDB-only `ADD COLUMN IF NOT EXISTS`
removed). Binary banner:

```
TrinityCore rev. fbc7ac1ef3c9 2026-10-01 19:17:57 -0700 (slice/mbai-shots branch) (Linux, x86_64, Release, Static)
```

## The two slice-local config fixes (re-applied, not in the branch)

* `configs/bots.d/MidnightBotAI.conf` — upstream defaults under a **`[worldserver]` header** (without
  it `ConfigMgr::LoadAdditionalFile` files every key out of reach and `Spawning=0/AutoSpawn=0` win);
  `Enable=1, Spawning=1, AutoSpawn=1, CombatLog=1, CombatChat=0, DebugAuto=1,
  Bootstrap="Mbaitank:1:1:tank;Mbaheal:1:5:healer;Mbadps:1:8:dps"`.
* `configs/worldserver.conf` — `Logger.scripts.MidnightBotAI=3,Console Server` (otherwise the module's
  `scripts.MidnightBotAI` logger inherits `Logger.root=5` and every AI/combat line is dropped).

Boot evidence (`logs/worldserver/Server.log`):

```
MidnightBotAI loaded (v4.8)
MidnightBotAI config: enabled=true, spawning=true, autospawn=true, summonOnSpawn=false, autoParty=false, MaxBots=8, AccountPrefix=mbot, bootstrap='Mbaitank:1:1:tank;Mbaheal:1:5:healer;Mbadps:1:8:dps'
MidnightBotAI will auto-spawn 3 roster bot(s) 15 seconds after startup
```

## Scenario

Client launched with `--no-harness`; client chat, in order:
`.go xyz -9743 96 13 0` (→ Fargodeep Mine, Elwynn), `.mb su`, `.mb pa`, `.mb a`, `.mb f`,
`.mb boostall`; then `Tab` + `.mb atk` per pull, `.mb c` (come) to regroup for the wide frame.

`.mb st` (worldserver console, mid-fight):

```
MidnightBotAI v4.8 - enabled: yes, spawning: on, autospawn: on, ..., roster: 3/8, active bots: 3
  Mbaitank (guid 42): inWorld yes, map 0, zone Elwynn Forest, pos -9746.2 104.8 13.4, owner: Amelia, follow: on, assist: on, role: tank,  canSeeOwner(phase): yes
  Mbaheal  (guid 43): inWorld yes, map 0, zone Elwynn Forest, pos -9740.9  98.1 12.6, owner: Amelia, follow: on, assist: on, role: healer, canSeeOwner(phase): yes
  Mbadps   (guid 44): inWorld yes, map 0, zone Elwynn Forest, pos -9749.5 114.7 15.2, owner: Amelia, follow: on, assist: on, role: dps,   canSeeOwner(phase): yes
```

## Server-side combat lines behind the frames

```
AI DMG BOT 'Mbaitank' -> 'Kobold Tunneler' 336 (melee)
AI Mbaitank(tank): swing 'Kobold Tunneler': hp 2346 -> 2010 (delta 336)
AI cast-check 'Kobold Tunneler' spell 133: hp 2522 -> 2010 (delta 512)
AI DMG BOT 'Mbaheal' -> 'Kobold Tunneler' 198 (spell 585)
AI heal 'Mbaitank' done: hp 3768 -> 4262 (+494)
AI Mbaheal(healer): heal 'Mbaitank' (66%) spell 2061 => SPELL_CAST_OK
```

Mobs involved: `Kobold Miner` (entry 40) and `Kobold Tunneler` (entry 475), TDB spawns in Elwynn at
`-9743 96 13` / `-9759 88 13`.

## Byte-for-byte provenance

| shot in this folder | capture file (client-evidence/) |
|---|---|
| `01-pull-engage-owner-3bots-kobolds.png` | `20261001-192737-after-mb.png` |
| `02-midfight-bots-attacking.png` | `20261001-192814-burst-3.png` |
| `03-fireball-impact-on-kobold.png` | `20261001-193024-rg-3.png` |
| `04-after-kill-xp56.png` | `20261001-192956-fx-2.png` |
| `05-party-wide-regroup.png` | `20261001-193022-regroup.png` |
