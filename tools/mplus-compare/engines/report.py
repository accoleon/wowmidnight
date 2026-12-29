"""The sections of audit, targets and census from the finished rows an engine returns: text and layout, no calculation over events."""


def compared(sec, w):
    sec.sources += w["cut_sources"]
    sec.notes += w["cut_notes"]


def audit(M, w, out):
    """`out`: spec, party, abilities and creatures rows, in the order they are printed."""
    sec, both, rw = M.Section("audit", "Damage per in-combat second per spec and ability"), w["specs"], w["log_window"]
    compared(sec, w)
    sec.sources += [f"reference {w['ref']} DamageDone/Friendlies and Casts/Friendlies events, {rw['label']}",
                    f"ours {w['ours']}: Combat.damage.done (target_entry > 0), Combat.rotation.cast_verified / cast_unverified "
                    f"(not-cast reasons out), Combat.heal.cast of unverified spells; {len(w['cut'])} parties, window {w['described']}",
                    f"in-combat seconds: a player's damage and cast times merged where <= {M.GAP_S:g} s apart, +1 s per interval (both sides)",
                    "damage = amount plus absorbed on both sides", M.PRESSED_NOTE]
    rows = [list(r) for r in out["spec"]]
    for r in rows:
        sec.gap(f"{r[0]} damage per in-combat second", r[3], r[6], "spec /cs", f"audit: {rw['label']}")
    log, ours = sum(r[3] or 0 for r in rows), sum(r[6] or 0 for r in rows)
    packs = [(r[10], r[11]) for r in rows if r[10] and r[11]]
    sec.headline = {"party ratio": M.ratio(ours, log), "party ratio 7+ tgt": M.ratio(sum(o for _, o in packs), sum(r for r, _ in packs)) if packs else None,
                    **{f"{r[0]} ratio": r[7] for r in rows}}
    sec.table("Per spec, reference against ours pooled over the parties",
              ["spec", "ref dmg", "ref cs", "ref /cs", "ours dmg/party", "ours cs/party", "ours /cs", "ratio /cs", "tgt/s ref",
               "tgt/s ours", "ref /s 7+ tgt", "ours /s 7+ tgt", "ratio 7+ tgt"], [*rows, ["party (sum of /cs)", None, None, log, None, None, ours or None, M.ratio(ours, log)] + [None] * 5],
              "tgt/s = distinct hostile targets damaged per 1-s bin with damage; 7+ tgt = only the 1-s bins with 7 or more targets")
    if w["ref_only"] or w["ours_only"]:
        sec.notes.append(f"unmatched specs (left out of the party sum): reference only {w['ref_only'] or '-'}, ours only {w['ours_only'] or '-'}")
    sec.table("Per party: damage per in-combat second, sum of the matched specs",
              ["party", "window s", "ends", *(["log s"] if w["ends"] else []), "sum /cs", "of ref"] + [s.split("-")[1][:6] for s in both],
              [[(c := w["cut"][r[0]])["label"], c["seconds"], c["end"], *([c["log_s"]] if w["ends"] else []), *r[1:]] for r in out["party"]],
              "of ref = against the log over the party's own log seconds" if w["ends"] else None)
    for i, spec in enumerate(both):
        abilities = [list(r[1:]) for r in out["abilities"] if r[0] == i]
        sec.table(f"{spec}: abilities, reference against ours (pooled)",
                  ["spell", "ability", "ref cpm", "ref hit/c", "ref %", "ref dmg/hit", "ref crit%", "ref /cs", "ours cpm", "ours hit/c",
                   "ours %", "ours dmg/hit", "ours /cs", "ratio", "lost /cs", "flag", "ours crit%", "ref plain hit", "ours plain hit", "plain ratio"], abilities,
                  "cpm = casts per in-combat minute; hit/c = damage events per cast; plain hit = the mean of the hits that are not critical")
        sec.table(f"{spec}: damage a second by the number of creatures struck, all and the {M.CREATURE_ABILITIES} largest abilities",
                  ["ability", "creatures", "ref s", "ref /s", "ref hits/s", "ref per hit", "ours s", "ours /s", "ours hits/s", "ours per hit",
                   "short /s", "fewer hits", "smaller hits"], [[r[1], M.CREATURE_CLASSES[r[2]][2], *r[3:]] for r in out["creatures"] if r[0] == i],
                  "creatures = those the whole party of the side strikes in a 1-s bin; s = the player's in-combat seconds of the class (mean a player), "
                  "a second with no creature struck is in none; short = reference - ours /s, fewer hits = the missing hits/s at the reference's "
                  "damage a hit, smaller hits = the rest")
        for r in abilities:
            if r[7]:
                sec.gap(f"{spec} {r[1]} /cs", r[7], r[12] or 0.0, f"{spec} ability /cs", "audit ability table")
    return sec


def targets(M, w, out):
    """`out`: per spec, ability and group the casts and damage of both sides with the casts of the group; per creature the aims."""
    sec, rw = M.Section("targets", "What each spec casts by the number of creatures in the fight, and what a cast deals there"), w["log_window"]
    sec.sources += [f"reference {w['ref']}: Casts and DamageDone/Friendlies, {rw['label']}", f"ours {w['ours']}: every cast and "
                    f"Combat.damage.done; {len(w['run'])} parties, {w['described']}",
                    f"creatures = those the other four strike within {M.TARGETS_S:g} s of the cast; share = of the spec's listed casts at that number; "
                    f"listed = damages, and cast {M.TARGETS_CPM:g} times a minute or more by either side; another id of an ability's name within "
                    "1.5 s of its cast is that cast", M.PRESSED_NOTE]
    names = [n for _, n in M.TARGET_GROUPS]
    share = lambda n, total: f"{n / total:.2f}" if total else "-"  # noqa: E731
    deal = lambda damage, n: f"{damage / n / 1000:.0f}k" if n >= 5 else "-"  # noqa: E731
    for i, spec in enumerate(w["specs"]):
        shares, deals = {}, {}
        for _, name, _, c0, d0, all0, c1, d1, all1 in (r for r in out["groups"] if r[0] == i):
            shares.setdefault(name, [name]).append(f"{share(c0, all0)} / {share(c1, all1)}")
            deals.setdefault(name, [name]).append(f"{deal(d0, c0)} / {deal(d1, c1)}")
        sec.table(f"{spec}: share of the casts by creatures in the fight, reference / ours", ["ability"] + names, list(shares.values()))
        sec.table(f"{spec}: damage a cast by creatures in the fight, reference / ours", ["ability"] + names, list(deals.values()))
    pct = lambda v: "-" if v is None else f"{100 * v:.0f}"  # noqa: E731
    sec.table("the dealers' targeted casts on a creature's entry while it lives beside another, % per log and ours",
              ["creature", w["selector"], "even split", "ours", "even split, ours"], [[f"{name or '?'} {entry}", *map(pct, rest)] for entry, name, *rest in out["aims"]],
              source="an even split: its share of the living creatures")
    sec.table(f"pairs the logs agree on: of the casts on either while both live, % on the first (casts); {M.AIM_LOGS} logs or more, each "
              f"{100 * M.AIM_MARGIN:.0f} points off an even split", ["aimed at", "beside", w["selector"], "ours"], [])
    return sec


def census(M, w, out):
    """`out`: the ability rows with their gap values, in the order they are printed; the minutes of ours per spec."""
    sec, rw = M.Section("census", "Every ability's casts per minute per spec, reference against ours"), w["log_window"]
    sec.sources += [f"reference {w['ref']}: Casts/Friendlies (type cast, the same ability within 250 ms once), {rw['label']}",
                    f"ours {w['ours']}: rotation, heal, cooldown, kick, item, lust, chain and walk casts (the same spell within 0.35 s "
                    f"once); {len(w['run'])} parties, {w['described']}",
                    "cpm = casts per minute of the window; never cast = the reference casts it and ours never does; abilities of "
                    "the same name merge; hits = its damage events a minute; triggered = the log's casts hold those a talent triggers, the hits compare", M.PRESSED_NOTE]
    never, minutes = 0, dict(out["minutes"])
    for i, spec in enumerate(w["specs"]):
        rows = [r for r in out["abilities"] if r[0] == i]
        for _, spell, name, *_, flag, log, ours in rows:
            sec.gap(f"{spec} {name} {'hits a minute' if flag == 'triggered' else 'cpm'}", log, ours, f"{spec} cpm", "census")
            never += flag == "never cast"
        sec.table(f"{spec}: casts per minute (reference {(rw['hi'] - rw['lo']) / 60:.1f} min; ours {minutes.get(i, 0):.1f} party-min)",
                  ["spell", "ability", "ref cpm", "ours cpm", "ratio", "ref hits", "ours hits", "flag"], [[r[1], r[2][:36], *r[3:9]] for r in rows])
    if w["ref_only"] or w["ours_only"]:
        sec.notes.append(f"unmatched specs: reference only {w['ref_only'] or '-'}, ours only {w['ours_only'] or '-'}")
    sec.headline = {"abilities the reference casts and ours never does": never}
    return sec
