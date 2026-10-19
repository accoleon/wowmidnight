# MBI-SHOTS — MidnightBotAI 4.8 bots fighting beside the owner (slice `mbai-shots`, branch `slice/mbai-shots`)

Owner: **Amelia** (account 1, human paladin, level 17 → level 18 after `.mb boostall`), standing at the
Fargodeep Mine kobold camp, Elwynn Forest (`-9743 96 13`, map 0).
Bots: `Mbaitank` (tank, guid 42), `Mbaheal` (healer, guid 43), `Mbadps` (dps, guid 44) — the three
`Bootstrap` bots, in world 15 s after boot, `owner: Amelia`, `follow: on`, `assist: on`.
Captured 1280x720 with `client.sh mbai-shots shot` from a client launched `--no-harness` (no
WowTestHarness overlay in any frame); the client window is undecorated and exactly 1280x720 at 0,0
(the `geometry` gate passed on every capture).

| # | File | Caption |
|---|------|---------|
| 1 | `01-pull-engage-owner-3bots-kobolds.png` | The pull: Amelia (centre, target art up) with `Mbaitank`, `Mbaheal` and `Mbadps` nameplated around her, two live `Kobold Tunneler`s and a `Kobold Miner` in frame; chat shows the module's `attack` command and the party frames list all three bots; the combat meter already counts their damage. |
| 2 | `02-midfight-bots-attacking.png` | Mid-fight, straight-on: `Mbaheal` (left) and `Mbadps` (lower centre) nameplated next to Amelia while the kobolds take hits; the combat meter reads bot damage/healing live and the chat shows `Kobold Tunneler says: Yieeee! Me run!` (the mob fleeing the bots' attack). |
| 3 | `03-fireball-impact-on-kobold.png` | Mid-fight cast: the mage `Mbadps`'s Fireball impact on a `Kobold Tunneler` (bright orange burst on the mob) with `Mbaitank` on it, Amelia in the middle, `Mbaheal`/`Mbadps` nameplated; chat: `all attack 'Kobold Tunneler' (3 bots)`. Server log for this window: `AI cast-check 'Kobold Tunneler' spell 133: hp 2522 -> 2010 (delta 512)`. |
| 4 | `04-after-kill-xp56.png` | The moment after a kill: `XP: 56` floating over the camp, the killed kobold's body on the ground, a `Kobold Tunneler` targeted, Amelia fighting and both `Mbaheal` and `Mbadps` nameplated; combat meter `Mbaitank dmg 6025 … Mbaheal … Mbadps dmg 1186 … (84 dps)` over the fight. |
| 5 | `05-party-wide-regroup.png` | The wider regroup frame (`.mb come`): Amelia centre with a `Kobold Tunneler` targeted and a kobold closing in; `Mbaitank` and `Mbadps` nameplated, `Mbaheal` at the camp lamp, and the party frames show all three bots — owner and the whole party in one frame even between pulls. |

Every frame was inspected at full detail after capture before being named here.

`SCENE.md` carries the boot/config/scenario recipe and the server-side evidence lines.
