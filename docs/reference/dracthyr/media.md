# Dracthyr Forbidden Reach - reference media (item 519)

User-provided (2026-10-16), downloaded by the user to `~/Downloads`, hard-linked into
`/home/accoleon/wowmidnight-runtime/reference-media/` (never the repo). One retail let's-play, Horde Evoker
(Kodethi / Cindrethresh side, ends in Orgrimmar), recorded during Midnight (12.x), 1920x1080.

| part | url | file | duration | sha256 |
|---|---|---|---|---|
| 1 | <https://youtu.be/EP_xVfNuU1g> | `dracthyr-p1-EP_xVfNuU1g.mkv` | 21:41 | `f07051a9527f8b27f93f839172790eac669519aafca8c659b1280ae2225843b6` |
| 2 | <https://youtu.be/GkhxQQ4ciKs> | `dracthyr-p2-GkhxQQ4ciKs.mkv` | 25:09 | `72e4e02dcac22c45754ca1c369bd528208177981ced600212b543d3c825cc568` |
| 3 | <https://youtu.be/C6wI3P9j_-Y> | `dracthyr-p3-C6wI3P9j_-Y.mkv` | 24:38 | `5bbb4efb976e831340869a3eb1402528cb41259c450c8aef06616d6027ab7124` |

Pipeline outputs (git-ignored): `build/video-recon/dracthyr/{p1,p2,p3}/timeline.{md,json}`, the matched
in-zone lines `zone-lines.tsv`, the ConversationLine chains `chains.tsv`, DB snapshots `db-quests.tsv`,
`db-npcs.tsv`. Re-create with `tools/video-recon/video-recon run <file> --out build/video-recon/dracthyr/pN
--broadcast-dump bt.tsv` then `merge ... --creature-text-dump ct.tsv --names names.tsv --seed-ids 214000-227000
--dbc data/dbc/enUS`.

Wowhead walkthrough (user-saved PDF, 2026-10-16): `reference-media/dracthyr-wowhead-guide.pdf`, 41 pages,
sha256 `a69b2f9c06f5a0370ffc5bdcd41852e10751b6ffa3becc969ff8bba577503dad`, source
<https://www.wowhead.com/guide/classes/evoker/forbidden-reach-starting-zone>.
