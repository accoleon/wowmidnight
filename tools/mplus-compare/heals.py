"""The amounts of single heals and shields, a reference log beside our keys.

A heal's amount is the whole heal: what it restored, what fell over the target's maximum and what a heal absorb took. A shield's amount is
what it absorbed from one application to its removal: its full size only where the damage used it up, so the upper hits are the ones to compare.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
from collections import defaultdict

import stretch

MC = None
TENTHS = (0.05, 0.25, 0.5, 0.75, 0.95)
BEFORE_S = 0.2   # an aura a heal uses up is gone when the heal lands
NEAR_S = 0.3     # the aura changes shown beside a listed heal
COPY_S = 0.06    # a heal another heal makes lands beside it
LINGER_S = 0.1   # damage of the moment a shield ends is still written against it


def ref_heals(ref, lo, hi):
    """[(t s, spec, spell, pet, amount, overheal, crit, periodic, target, on itself, target's max health or None, healer,
    the healer's (attack power, spell power, versatility rating) where the log gives them, target's health percent before)] of the players and their pets."""
    pl, owner, out = ref.players(), ref.owner(), []
    for e in ref.events("Healing", "Friendlies", lo, hi):
        src = e.get("sourceID")
        own = src if src in pl else owner.get(src)
        if e["type"] != "heal" or own is None or e.get("targetID") not in pl:
            continue
        over = e.get("overheal", 0)
        whole = e.get("amount", 0) + over + e.get("absorbed", 0)
        seen = e.get("sourceID") if e.get("resourceActor") == 1 else e.get("targetID")
        out.append((ref.fs(e["timestamp"]), pl[own]["spec"], e["abilityGameID"], src != own, whole, over, e.get("hitType") == 2, bool(e.get("tick")),
                    e["targetID"], own == e["targetID"], e.get("maxHitPoints") if seen == e["targetID"] else None, own,
                    (e.get("attackPower"), e.get("spellPower"), e.get("versatility")) if seen == own else (None, None, None),
                    100 * (e["hitPoints"] - e.get("amount", 0)) / e["maxHitPoints"] if seen == e["targetID"] and e.get("maxHitPoints") else None))
    return out


def our_heals(P, w):
    """`ref_heals` of one of our parties. A cast on somebody else's pet or creature is left out, as in a log."""
    out, marks = [], ",".join("?" * len(P.members))
    names = {m["name"]: g for g, m in P.members.items()}
    for t, g, spell, amount, eff, absorbed, flags, most, left, target, pet in P.db.q(
            "select d.t, d.guid, d.spell, d.amount, d.effective, d.absorbed, d.flags, d.target_max_hp, d.target_hp, u.name, coalesce(s.entry, 0) from heal_done d "
            f"join unit u on u.id=d.target left join unit s on s.id=d.source where d.guid in ({marks}) and d.run_id=? and d.t between ? and ? order by d.t",
            *P.members, P.run, w.lo, w.hi):
        if target in names and spell:
            amount, absorbed = amount or 0, absorbed or 0
            out.append((t / 1000, P.members[g]["spec"], spell, bool(pet), amount, max(0, amount - absorbed - (eff or 0)), bool(flags & 1), bool(flags & 2),
                        names[target], names[target] == g, most, g, (None, None, None), 100 * (left - (eff or 0)) / most if most else None))
    return out


def struck(rows):
    """{index of a row: the members one strike of its spell heals}, the rows by time: at most STRIKE_S after its first heal."""
    open_, out = {}, {}
    for i, r in enumerate(rows):
        k = r[1], r[2], r[3]
        if k not in open_ or r[0] - open_[k][0] > MC.STRIKE_S:
            open_[k] = r[0], set()
        open_[k][1].add(r[8])
        out[i] = open_[k][1]
    return {i: len(v) for i, v in out.items()}


def listed(sec, title, rows, auras, spells, spec, count, near):
    """The first `count` heals of `spells` one by one, with the auras of the healer and the target that change near it."""
    out = []
    for r in rows:
        if r[1] != spec or r[2] not in spells or len(out) >= count:
            continue

        def changed(who):
            return " ".join(f"{'+' if kind == 'on' else '-' if kind == 'off' else '~'}{spell}" for spell, marks in auras[who].items()
                            for t, kind, *_ in marks if abs(t - r[0]) <= near)
        out.append([r[2], f"{r[0]:.2f}", r[8], r[4], 100 * r[4] / r[10] if r[10] else None, r[5], "crit" if r[6] else "", r[13], *r[12], changed(r[11]),
                    changed(r[8]) if r[8] != r[11] else "itself"])
    sec.table(f"{spec}: {title}", ["spell", "s", "target", "amount", "% of health", "over", "", "health % before", "attack power", "spell power", "versatility", "healer's auras", "target's auras"], out)


def copies(sec, title, rows, copy, spells, elsewhere=False):
    """Which heals a heal follows on the same target (Nature's Guardian), or with `elsewhere` on any other member (a beacon): the share of each spell's heals with `copy` within
    COPY_S after it, and the copy's amount of the heal's where no other heal of that target could have made it."""
    by_target, out = defaultdict(list), defaultdict(lambda: [0, 0, 0, [], 0, 0])
    for r in rows:
        by_target[None if elsewhere else r[8]].append(r)
    for got in by_target.values():
        made = [r for r in got if r[2] == copy]
        if not made:
            continue
        others = [r for r in got if r[2] != copy]
        for r in others:
            near = [c for c in made if 0 <= c[0] - r[0] <= COPY_S and (not elsewhere or c[8] != r[8])]
            alone = sum(abs(o[0] - r[0]) <= COPY_S for o in others) == 1
            k = out[r[2], r[3], r[7]]
            k[0] += 1
            full = bool(r[4]) and r[5] >= r[4]
            k[1] += full
            k[2] += bool(near)
            k[4] += bool(r[5]) and not full
            k[5] += bool(r[5]) and not full and bool(near)
            if near and alone and (elsewhere or len(near) == 1) and r[4]:
                k[3].append(100 * near[0][4] / r[4])
    sec.table(title, ["spell", "ability", "heals", "all overheal", "followed", "followed %", "part overheal", "of them followed", "single pairs", "% middle", "% 10", "% 90"],
              [[k[0], ("[pet] " if k[1] else "") + spells.name(k[0]) + (" (periodic)" if k[2] else ""), n, f, c, 100 * c / n, po, pf, len(p), at(p, .5), at(p, .1), at(p, .9)]
               for k, (n, f, c, p, po, pf) in sorted(out.items(), key=lambda x: -x[1][0])])


def at(got, q):
    got = sorted(got)
    return got[min(int(q * len(got)), len(got) - 1)] if got else None


def ref_shields(ref, lo, hi, auras):
    """{(spec of the holder, shield): [absorbed from application to removal]}."""
    pl = ref.players()
    pieces = defaultdict(list)
    for e in ref.events("Healing", "Friendlies", lo, hi):
        if e["type"] == "absorbed" and e.get("targetID") in pl:
            pieces[e["targetID"], e["abilityGameID"]].append((ref.fs(e["timestamp"]), e.get("amount", 0)))
    out = defaultdict(list)
    for (who, spell), got in pieces.items():
        out[pl[who]["spec"], spell] += spans(got, [(t, kind) for t, kind, *_ in auras[who][spell]])
    return out


def spans(got, marks):
    """The sums of the pieces [(t, amount)] between the ends of the aura's [(t, on|change|off)]."""
    ends = [t + LINGER_S for t, kind in marks if kind == "off"]
    sums, i = defaultdict(int), 0
    for t, amount in sorted(got):
        while i < len(ends) and ends[i] < t:
            i += 1
        sums[i] += amount
    return [v for v in sums.values() if v]


def our_shields(P, w):
    pieces = defaultdict(list)
    for t, g, d in P.db.rows(list(P.members), "damage", "taken", w.lo, w.hi, P.run):
        for part in (d.get("absorbs") or "").split(","):
            spell, _, amount = part.partition(":")
            if spell.isdigit() and amount.isdigit():
                pieces[g, int(spell)].append((t / 1000, int(amount)))
    auras, out = MC.our_auras(P, w.hi), defaultdict(list)
    for (g, spell), got in pieces.items():
        out[P.members[g]["spec"], spell] += spans(got, auras[g][spell])
    return out


def heal_hits(ctx, spells=(), by_struck=False, least=5, aura=None, show=0, copy=None, elsewhere=False):
    sec = MC.Section("heal-hits", "The single heals that are not critical and the shields by application, reference against ours")
    rw = ctx.win.ref(ctx.ref, ctx.parties)
    st = stretch.compared(ctx, sec, rw)
    sec.sources += [f"reference {ctx.ref.label} Healing/Friendlies, {rw.label}", f"ours {ctx.ours_label()}: heal_done, damage_taken.absorbs, {len(st.parties)} parties",
                    "a heal = restored + overheal + absorbed by a heal absorb; a minute = of the window; % of health = the median heal of the target's maximum health"]
    ref, ours, rs, os_ = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)

    def add(into, rows, times, held):
        n = struck(rows) if by_struck else {}
        for i, r in enumerate(rows):
            if not spells or r[2] in spells:
                up = MC.aura_up(held[r[11]][aura], r[0] - BEFORE_S) if aura else None
                into[r[1], r[2], r[3], r[7], n.get(i, 0), up] += [r] * times(r[0])
    if aura:
        sec.sources.append(f"up / down: {ctx.spells.name(aura)} {aura} stands on the healer {BEFORE_S * 1000:g} ms before the heal")
    add(ref, ref_heals(ctx.ref, rw.lo, rw.hi), st.times, MC.ref_auras(ctx.ref, 0, rw.hi) if aura else None)
    try:
        for spec_spell, got in ref_shields(ctx.ref, rw.lo, rw.hi, MC.ref_auras(ctx.ref, rw.lo, rw.hi)).items():
            rs[spec_spell] += got
    except MC.Fail as e:
        sec.notes.append(f"no shields of the log: {e}")
    if copy:
        copies(sec, f"heals followed by {ctx.spells.name(copy)} {copy}: the log", ref_heals(ctx.ref, rw.lo, rw.hi), copy, ctx.spells, elsewhere)
        copies(sec, f"heals followed by {ctx.spells.name(copy)} {copy}: ours", [r for P, w in st.parties for r in our_heals(P, w)], copy, ctx.spells, elsewhere)
    if show:
        for spec in ctx.specs()[0]:
            listed(sec, "single heals of the log", ref_heals(ctx.ref, rw.lo, rw.hi), MC.ref_auras(ctx.ref, 0, rw.hi), spells, spec, show, NEAR_S)
            for P, w in st.parties:
                listed(sec, f"single heals of {P.suffix}", our_heals(P, w), MC.our_auras(P, w.hi), spells, spec, show, NEAR_S)
    osec = 0
    for P, w in st.parties:
        osec += (w.hi - w.lo) / 1000
        add(ours, our_heals(P, w), lambda t: 1, MC.our_auras(P, w.hi) if aura else None)
        for spec_spell, got in our_shields(P, w).items():
            os_[spec_spell] += got
    minutes = {"r": st.seconds(rw) / 60, "o": osec / 60 or 1}
    name = ctx.spells.name

    def said(key):
        return (f", {key[4]} healed" if by_struck else "") + ("" if key[5] is None else ", up" if key[5] else ", down")
    for spec in ctx.specs()[0]:
        rows = []
        for key in {k for k in (*ref, *ours) if k[0] == spec}:
            r, o = ref[key], ours[key]
            if max(len(r), len(o)) < least:
                continue
            plain = [[x[4] for x in side if not x[6]] for side in (r, o)]
            share = [at([100 * x[4] / x[10] for x in side if not x[6] and x[10]], 0.5) for side in (r, o)]
            label = ("[pet] " if key[2] else "") + name(key[1]) + (" (periodic)" if key[3] else "") + said(key)
            mids = [at(p, 0.5) for p in plain]
            over = [100 * sum(x[5] for x in side) / max(1, sum(x[4] for x in side)) if side else None for side in (r, o)]
            crit = [100 * sum(x[6] for x in side) / len(side) if side else None for side in (r, o)]
            rows.append([key[1], label[:44], len(r) / minutes["r"], len(o) / minutes["o"], *mids, MC.ratio(mids[1], mids[0]) if all(mids) else None,
                         *share, *crit, *over, sum(x[4] for x in r) / minutes["r"] / 60 + sum(x[4] for x in o) / minutes["o"] / 60])
        rows.sort(key=lambda x: -x[-1])
        if rows:
            sec.table(f"{spec}: heals", ["spell", "ability", "log /min", "ours /min", "log plain", "ours plain", "ratio", "log % of health", "ours % of health", "log crit %",
                                     "ours crit %", "log over %", "ours over %"], [x[:-1] for x in rows])
        if spells and rows:
            sec.table(f"{spec}: spread of the plain heals", ["spell", "ability", "side", "heals"] + [f"{q:.0%} below" for q in TENTHS],
                      [[k[1], name(k[1]) + said(k), side, len(got), *(at(got, q) for q in TENTHS)]
                       for k in sorted({k for k in (*ref, *ours) if k[0] == spec}, key=str)
                       for side, got in (("log", [x[4] for x in ref[k] if not x[6]]), ("ours", [x[4] for x in ours[k] if not x[6]]))])
        rows = []
        for k in {k for k in (*rs, *os_) if k[0] == spec and (not spells or k[1] in spells)}:
            r, o = rs[k], os_[k]
            if max(len(r), len(o)) >= least:
                rows.append([k[1], name(k[1])[:40], len(r) / (rw.hi - rw.lo) * 60, len(o) / minutes["o"], at(r, 0.5), at(o, 0.5), at(r, 0.95), at(o, 0.95),
                             MC.ratio(at(o, 0.95), at(r, 0.95)) if r and o else None])
        rows.sort(key=lambda x: -max(x[6] or 0, x[7] or 0))
        if rows:
            sec.table(f"{spec}: shields on it, absorbed by one application", ["spell", "shield", "log /min", "ours /min", "log middle", "ours middle", "log 95 % below",
                                                                         "ours 95 % below", "ratio"], rows)
    return sec
