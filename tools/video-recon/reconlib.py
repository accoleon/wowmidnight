"""video-recon library, stdlib only: fetch manifest, ConversationLine chains,
broadcast-id disambiguation, spec.json build/merge, SQL drafts. The CLI lives in `video-recon`.
"""

import hashlib
import json
import os
import re
import subprocess
from collections import defaultdict
from pathlib import Path

def _runtime_root():
    """$RUNTIME_ROOT, else `wowmidnight-runtime` beside the main checkout (a linked worktree resolves through git)."""
    if os.environ.get("RUNTIME_ROOT"):
        return Path(os.environ["RUNTIME_ROOT"])
    here = Path(__file__).resolve().parent
    out = subprocess.run(["git", "-C", str(here), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                         capture_output=True, text=True)
    main = Path(out.stdout.strip()).parent if out.returncode == 0 and out.stdout.strip() else here.parents[1]
    return main.parent / "wowmidnight-runtime"


MEDIA_DIR = _runtime_root() / "reference" / "media"


# ----------------------------------------------------------------------------- fetch

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def probe_duration(path, runner=subprocess.run):
    r = runner(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
               capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def fetch(url, name, start=0.0, end=0.0, media_dir=MEDIA_DIR, runner=subprocess.run,
          cookies_from_browser=None):
    """yt-dlp a video into media_dir/<name>-<videoid>[-s<S>-e<E>].mp4 (1080p mp4) and return the manifest dict.
    Idempotent: a file whose `.sha256` sidecar still matches is not downloaded again.
    cookies_from_browser is yt-dlp's BROWSER[:PROFILE]; both yt-dlp calls get --cookies-from-browser when set."""
    cookies = ["--cookies-from-browser", cookies_from_browser] if cookies_from_browser else []
    media_dir = Path(media_dir)
    media_dir.mkdir(parents=True, exist_ok=True)
    r = runner(["yt-dlp", "--skip-download", "--no-playlist", "--print", "%(id)s"] + cookies + [url],
               capture_output=True, text=True)
    vid = (r.stdout or "").strip().splitlines()[-1:] or [""]
    vid = vid[0]
    if r.returncode != 0 or not re.fullmatch(r"[\w-]{3,40}", vid):
        raise RuntimeError("yt-dlp could not resolve %s: %s" % (url, (r.stderr or "").strip()[-300:]))
    section = ""
    if start or end:
        section = "-s%g-e%g" % (start, end)
    path = media_dir / ("%s-%s%s.mp4" % (name, vid, section))
    side = Path(str(path) + ".sha256")
    skipped = False
    if path.exists() and side.exists() and side.read_text().split()[:1] == [sha256_file(path)]:
        skipped = True
    else:
        cmd = ["yt-dlp", "--no-playlist", "-f", "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080][ext=mp4]/b",
               "--merge-output-format", "mp4", "-o", str(path)] + cookies
        if section:
            cmd += ["--download-sections", "*%g-%s" % (start, ("%g" % end) if end else "inf"), "--force-keyframes-at-cuts"]
        r = runner(cmd + [url], capture_output=True, text=True)
        if r.returncode != 0 or not path.exists():
            raise RuntimeError("yt-dlp download failed: %s" % (r.stderr or "").strip()[-300:])
        side.write_text("%s  %s\n" % (sha256_file(path), path.name))
    return {"url": url, "file": str(path), "sha256": sha256_file(path), "duration": round(probe_duration(path, runner), 1),
            "video_id": vid, "start": start, "end": end, "skipped": skipped}


MEDIA_HEADER = "| url | file | sha256 | duration (s) | section |\n|---|---|---|---|---|"


def manifest_row(m):
    sec = "%g-%g" % (m["start"], m["end"]) if (m["start"] or m["end"]) else "whole"
    return "| %s | %s | %s | %s | %s |" % (m["url"], m["file"], m["sha256"], m["duration"], sec)


# ----------------------------------------------------------------------------- ConversationLine chains

def next_line_id(row):
    """Full id of the line after a ConversationLine row, 0 for the last line.

    The client file stores NextConversationLineID in 16 bits (the low bits of the real id); the high bits
    are the row's own. Same rule as `wowdb2.conversation_line_next_id` (dev-tools/wowdb2/README.md); this
    tool reads wowdb2's JSON output, so it carries its own copy.
    """
    stored = int(row.get("NextConversationLineID") or 0)
    return (int(row["ID"]) & ~0xFFFF) | stored if stored else 0


class ChainIndex:
    """ConversationLine rows ({ID, BroadcastTextID, NextConversationLineID, AdditionalDuration, SpeechType})."""

    def __init__(self, rows):
        self.row = {}
        self.by_bt = defaultdict(list)
        self.next = {}
        self.prevs = defaultdict(list)
        for r in rows:
            i = int(r["ID"])
            self.row[i] = r
            bt = int(r.get("BroadcastTextID") or 0)
            if bt:
                self.by_bt[bt].append(i)
            n = next_line_id(r)
            if n:
                self.next[i] = n
                self.prevs[n].append(i)
        for k in self.by_bt:
            self.by_bt[k].sort()

    def lines_for(self, bt):
        return self.by_bt.get(int(bt), [])

    def head(self, line):
        seen = {line}
        while self.prevs.get(line):
            line = min(self.prevs[line])
            if line in seen:
                break
            seen.add(line)
        return line

    def chain(self, head):
        out, seen = [], set()
        while head and head in self.row and head not in seen:
            out.append(head)
            seen.add(head)
            head = self.next.get(head, 0)
        return out

    def adjacent(self, a, b):
        return self.next.get(a) == b or self.next.get(b) == a

    def same_chain(self, a, b):
        return self.head(a) == self.head(b)

    def sound_note(self, line):
        return self.row[line].get("SpeechType", 0)


def load_conversation_lines(path=None, dbc=None, wowdb2=None, runner=subprocess.run):
    """List of ConversationLine rows: from a `wowdb2 --json find ConversationLine` file, or by calling wowdb2 (2 s)."""
    if path:
        return json.loads(Path(path).read_text())
    cmd = [str(wowdb2)] + (["--dbc", str(dbc)] if dbc else []) + ["--json", "find", "ConversationLine", "--limit", "1000000"]
    return json.loads(runner(cmd, capture_output=True, text=True, check=True).stdout)


# ----------------------------------------------------------------------------- reference data (creature_text, names)

def load_creature_text(path):
    """TSV CreatureID, GroupID, BroadcastTextId -> {bt: set(creature ids)}."""
    out = defaultdict(set)
    for line in Path(path).read_text().splitlines():
        f = line.split("\t")
        if len(f) >= 3 and f[0].isdigit() and f[2].lstrip("-").isdigit():
            out[int(f[2])].add(int(f[0]))
    return out


def load_names(path):
    """TSV CreatureID, Name."""
    out = {}
    for line in Path(path).read_text().splitlines():
        f = line.split("\t")
        if len(f) >= 2 and f[0].isdigit():
            out[int(f[0])] = f[1]
    return out


def load_quest_bt(path, quest):
    """TSV QuestID, BroadcastTextID -> set of bt ids of that quest."""
    out = set()
    for line in Path(path).read_text().splitlines():
        f = line.split("\t")
        if len(f) >= 2 and f[0].isdigit() and f[1].isdigit() and (not quest or int(f[0]) == quest):
            out.add(int(f[1]))
    return out


def same_speaker(a, b):
    """Loose: 'Alleria Windrunner' ~ 'Alleria'; OCR noise tolerated by a shared first word."""
    ta = re.findall(r"[a-z]+", (a or "").lower())
    tb = re.findall(r"[a-z]+", (b or "").lower())
    if not ta or not tb:
        return False
    return ta[0] == tb[0] or set(ta) <= set(tb) or set(tb) <= set(ta)


# ----------------------------------------------------------------------------- disambiguation

MARGIN = 1.0  # a candidate must beat the matcher's own pick by this much evidence to replace it
NEIGHBOURS = 3
NEIGHBOUR_SPAN = 60.0


def _cand_view(c):
    return {"id": c["id"], "column": c["column"], "text": c["text"], "sound1": c["sound1"], "sound2": c["sound2"]}


def disambiguate(events, chains, creature_text=None, names=None, scope_bt=None):
    """Re-pick the broadcast id of line events whose match has equal-scoring candidates (`cands`).

    Evidence per candidate: (a) ConversationLine chain adjacency with neighbouring matched lines (+3 next/previous,
    +1.5 same chain), (b) speaker consistency (chain-mates seen with the same OCR'd speaker, creature_text owners'
    names), (c) SoundKit cluster of the same speaker's other lines, (d) membership of the quest/scope id set.
    The matcher's own pick keeps a +0.3 head start and is replaced only by a margin of MARGIN, so a line with no
    evidence keeps its id. Sets match["disambiguation"] = {previous, chosen, reason, scores} when it changed
    anything or considered alternatives."""
    creature_text = creature_text or {}
    names = names or {}
    scope_bt = scope_bt or set()
    lines = [e for e in events if e["kind"] == "line"]
    amb = [e for e in lines if e.get("match") and len({c["id"] for c in e["match"].get("cands", [])}) > 1]
    if not amb:
        return 0
    changed = 0
    for _ in range(2):  # a second pass lets a resolved neighbour help the next one
        for e in amb:
            m = e["match"]
            others = [x for x in lines if x is not e and x.get("match")]
            others.sort(key=lambda x: abs(x["t"] - e["t"]))
            before = sorted([x for x in others if x["t"] <= e["t"]], key=lambda x: -x["t"])[:NEIGHBOURS]
            after = sorted([x for x in others if x["t"] > e["t"]], key=lambda x: x["t"])[:NEIGHBOURS]
            neigh = [x for x in before + after if abs(x["t"] - e["t"]) <= NEIGHBOUR_SPAN]
            speaker = e.get("speaker")
            anchors = [x for x in others if len({c["id"] for c in x["match"].get("cands", [])}) <= 1]
            spk_sounds = [s for x in anchors if (not speaker or not x.get("speaker") or same_speaker(speaker, x["speaker"]))
                          for s in (x["match"]["sound1"], x["match"]["sound2"]) if s]
            spk_bt = {x["match"]["id"]: x.get("speaker") for x in anchors if x.get("speaker")}
            best, results = None, []
            seen_ids = set()
            for c in m["cands"]:
                if c["id"] in seen_ids:
                    continue
                seen_ids.add(c["id"])
                total, why = 0.3 if c["id"] == m["pick"] else 0.0, []
                cl = chains.lines_for(c["id"]) if chains else []
                # (a) chain adjacency
                for x in neigh:
                    xl = chains.lines_for(x["match"]["id"]) if chains else []
                    hit = None
                    for a in cl:
                        for b in xl:
                            if chains.adjacent(a, b):
                                hit = (3.0, "ConversationLine %d is %s of %d (bt %d at %.0fs)" % (
                                    a, "next" if chains.next.get(b) == a else "previous", b, x["match"]["id"], x["t"]))
                            elif chains.same_chain(a, b) and (hit is None or hit[0] < 1.5):
                                hit = (1.5, "ConversationLine %d shares a chain with %d (bt %d at %.0fs)" % (
                                    a, b, x["match"]["id"], x["t"]))
                    if hit:
                        total += hit[0]
                        why.append(hit[1])
                        break
                # (b) speaker
                if speaker:
                    mates = {chains.row[l].get("BroadcastTextID") for a in cl for l in chains.chain(chains.head(a))} if chains else set()
                    agree = [b for b in mates if b in spk_bt and same_speaker(speaker, spk_bt[b])]
                    clash = [b for b in mates if b in spk_bt and not same_speaker(speaker, spk_bt[b])]
                    if agree:
                        total += 1.0
                        why.append("chain-mate bt %s also spoken by %s" % (agree[0], speaker))
                    if clash:
                        total -= 0.5
                        why.append("chain-mate bt %s was spoken by %s" % (clash[0], spk_bt[clash[0]]))
                    owners = [names.get(cid, "") for cid in creature_text.get(c["id"], ())]
                    if owners:
                        if any(same_speaker(speaker, o) for o in owners):
                            total += 1.5
                            why.append("creature_text owner %s" % [o for o in owners if same_speaker(speaker, o)][0])
                        else:
                            total -= 0.5
                            why.append("creature_text owner %s is not %s" % (owners[0] or creature_text[c["id"]], speaker))
                # (c) SoundKit cluster
                snds = [s for s in (c["sound1"], c["sound2"]) if s]
                if snds and spk_sounds:
                    d = min(abs(s - a) for s in snds for a in spk_sounds)
                    if d <= 120:
                        total += 1.0
                        why.append("SoundKit %d within %d of the speaker's other lines" % (snds[0], d))
                    elif d > 2000:
                        total -= 0.5
                        why.append("SoundKit %d is %d from the speaker's other lines" % (snds[0], d))
                # (d) scope
                if c["id"] in scope_bt:
                    total += 1.0
                    why.append("in the quest/scope set")
                results.append((total, c, why))
            pick = next(r for r in results if r[1]["id"] == m["pick"]) if any(r[1]["id"] == m["pick"] for r in results) else results[0]
            best = max(results, key=lambda r: (r[0], -r[1]["id"]))
            chosen = best if best[0] >= pick[0] + MARGIN else pick
            if chosen[1]["id"] != m["id"]:
                changed += 1
                m.update(_cand_view(chosen[1]))
            reason = "; ".join(chosen[2]) or "no distinguishing evidence; kept the matcher's pick"
            m["disambiguation"] = {"previous": m["pick"], "chosen": chosen[1]["id"], "reason": reason,
                                   "scores": {str(r[1]["id"]): round(r[0], 2) for r in results[:12]}}
            m["alts"] = sorted({c["id"] for c in m["cands"]} - {m["id"]})[:6]
    return changed


# ----------------------------------------------------------------------------- spec

def norm_key(text):
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()[:40]


def event_keys(events):
    """Stable key per event: kind + game id (or normalised text) + occurrence index, so a re-run that shifts
    a timestamp by a second still lines up with the reviewer's edits."""
    seen = defaultdict(int)
    keys = []
    for e in events:
        m = e.get("match") or {}
        if e["kind"] == "stage":
            base = "stage:%s" % (m.get("step_id") or norm_key(e["text"]))
        elif e["kind"] == "line" and m.get("id"):
            base = "line:%s" % m["id"]
        else:
            base = "%s:%s" % (e["kind"], norm_key(e.get("chat_text") or e["text"]))
        seen[base] += 1
        keys.append("%s#%d" % (base, seen[base]))
    return keys


QUEST_RE = re.compile(r"quest (accepted|complete|completed|turned)|accepted:|completed:", re.I)
KILL_RE = re.compile(r"\b(dies|slain|defeated|killed)\b", re.I)


def guess_trigger(i, evs, kind_ctx=None):
    """Trigger guess for spec event i (a chain head, a mid-chain entry or a stage) from what surrounds it. All
    candidates are kept: the best is `guess`, the rest `alternatives` (a reviewer picks, never the tool)."""
    e = evs[i]
    cands = []
    first_t = evs[0]["t"] if evs else 0.0  # what was already on screen when the window opened is not a trigger
    for j, x in enumerate(evs):
        if j == i:
            continue
        gap = e["t"] - x["t"]  # > 0: x happened before e
        if gap > 25 or gap < -3:
            continue
        txt = x.get("text", "")
        k = x["kind"]
        ev = "'%s' %s" % (txt[:60].replace("\n", " / "), ("%.0fs before" % gap) if gap >= 0 else "%.0fs after (the chat line lags the voice)" % -gap)
        if k == "system" and gap <= 12:
            if re.search(r"accept", txt, re.I):
                cands.append(("quest_accept", 0.8, "system chat " + ev, gap))
            elif re.search(r"complet|turn", txt, re.I) and "quest" in txt.lower():
                cands.append(("quest_turnin", 0.7, "system chat " + ev, gap))
            elif KILL_RE.search(txt):
                cands.append(("kill", 0.6, "system chat " + ev, gap))
        elif k == "gossip" and gap >= -0.5 and x["t"] >= first_t + 5 and not x.get("flag"):
            opts = x.get("option_matches") or []
            if opts and gap <= 45:
                cands.append(("gossip_select", round(0.8 - 0.005 * gap, 3), "gossip window (offers option '%s' = bt %s) opened %.0fs before" % (
                    opts[0]["line"], opts[0]["broadcast_text_id"], gap), gap))
            elif gap <= 15:
                cands.append(("gossip_select", round(0.5 - 0.02 * gap, 3), "gossip window '%s' opened %.0fs before" % (
                    txt[:50].replace("\n", " / "), gap), gap))
        elif k == "stage" and e["kind"] != "stage":
            if gap >= 0 and gap <= 8:
                cands.append(("stage_change", 0.6, "scenario stage change " + ev, gap))
            elif gap < 0:
                cands.append(("stage_change", 0.55, "scenario stage change " + ev, gap))
        elif k == "zone" and gap >= -0.5 and gap <= 6:
            cands.append(("arrival", 0.5, "zone change " + ev, gap))
        elif k == "line" and e["kind"] == "line" and 0 < gap <= 6 and x.get("broadcast_text_id"):
            cands.append(("timed", 0.5, "follows a line %.0fs earlier (bt %s)" % (gap, x["broadcast_text_id"]), gap))
        elif k == "line" and e["kind"] == "stage" and 0 <= gap <= 6:
            cands.append(("unknown", 0.3, "a line %.0fs before (objectives often complete on dialogue)" % gap, gap))
        elif k == "zone" and e["kind"] == "stage" and -0.5 <= gap <= 6:
            cands.append(("arrival", 0.5, "zone change " + ev, gap))
    if not cands:
        return {"guess": "unknown", "evidence": "no gossip/stage/zone/quest event in the 25 s before", "confidence": 0.2}
    cands.sort(key=lambda c: (-c[1], abs(c[3])))
    g, conf, evidence, _ = cands[0]
    out = {"guess": g, "evidence": evidence, "confidence": conf}
    alts = [{"guess": c[0], "evidence": c[2], "confidence": c[1]} for c in cands[1:6] if c[0] != g]
    if alts:
        out["alternatives"] = alts
    return out


def resolve_line(bt, chains, all_bt):
    """Which ConversationLine of the broadcast id: the one whose chain contains the most other matched ids."""
    cands = chains.lines_for(bt) if chains else []
    if not cands:
        return None, []
    def rank(l):
        return (-sum(1 for x in chains.chain(chains.head(l)) if chains.row[x].get("BroadcastTextID") in all_bt), l)
    cands = sorted(cands, key=rank)
    return cands[0], cands[1:]


def build_spec(events, chains, name, meta=None, creature_text=None, names=None):
    meta = meta or {}
    keys = event_keys(events)
    all_bt = {e["match"]["id"] for e in events if e["kind"] == "line" and e.get("match")}
    out, chain_info = [], {}
    speakers_bt = {e["match"]["id"]: e.get("speaker") for e in events if e["kind"] == "line" and e.get("match") and e.get("speaker")}
    prev_t = None
    for k, e in zip(keys, events):
        if e["kind"] not in ("line", "stage", "gossip", "zone", "system", "npcbox"):
            continue
        m = e.get("match") or {}
        ev = {"key": k, "t": e["t"], "kind": e["kind"], "text": e.get("chat_text") or e["text"], "source": e.get("source")}
        if e.get("flag"):
            ev["flag"] = e["flag"]
        if e["kind"] == "line":
            ev["speaker"] = e.get("speaker")
            ev["broadcast_text_id"] = m.get("id")
            ev["db_text"] = m.get("text")
            ev["confidence"] = e.get("confidence", 0.0)
            if m.get("alts"):
                ev["alts"] = m["alts"]
            if m.get("disambiguation"):
                ev["disambiguation"] = m["disambiguation"]
            if m.get("id") and not ev["speaker"] and creature_text and names:
                owners = [names[c] for c in creature_text.get(m["id"], ()) if c in names]
                if owners:
                    ev["speaker"] = owners[0]
                    ev["speaker_source"] = "creature_text"
            ev["sound_kit_ids"] = [s for s in (m.get("sound1", 0), m.get("sound2", 0)) if s]
            line, alt_lines = resolve_line(m["id"], chains, all_bt) if m.get("id") else (None, [])
            ev["conversation_line_id"] = line
            if alt_lines:
                ev["conversation_line_alts"] = alt_lines
            if line:
                head = chains.head(line)
                ev["chain_head"] = head
                chain = chains.chain(head)
                ev["chain_index"] = chain.index(line) if line in chain else None
                ev["chain_additional_duration_ms"] = chains.row[line].get("AdditionalDuration")
                ev["speech_type"] = chains.row[line].get("SpeechType")
                chain_info[head] = [{"line": l, "broadcast_text_id": chains.row[l].get("BroadcastTextID"),
                                     "next": chains.next.get(l, 0), "speech_type": chains.row[l].get("SpeechType"),
                                     "additional_duration_ms": chains.row[l].get("AdditionalDuration")} for l in chain]
        elif e["kind"] == "stage":
            ev["step_id"] = m.get("step_id")
            ev["stage"] = m.get("stage")
        if e["kind"] in ("gossip", "npcbox") and e.get("option_matches"):
            ev["option_matches"] = [{"line": o["line"], "broadcast_text_id": o["match"]["id"]} for o in e["option_matches"]]
        if e["kind"] in ("line", "stage"):
            ev["delay_from_prev_ms"] = None if prev_t is None else int(round((e["t"] - prev_t) * 1000))
            prev_t = e["t"]
        out.append(ev)
    # triggers: a chain's non-head lines are timed by the chain itself, everything else is guessed from context
    for i, ev in enumerate(out):
        if ev["kind"] == "stage" or (ev["kind"] == "line" and ev.get("broadcast_text_id")):
            prev_ev = None
            lead = silent_lead(chain_info.get(ev.get("chain_head"), [])) if ev["kind"] == "line" else 0
            if ev["kind"] == "line" and (ev.get("chain_index") or 0) > lead:
                prev_ev = next((x for x in reversed(out[:i]) if x["kind"] == "line" and x.get("chain_head") == ev["chain_head"]), None)
            if prev_ev:
                ev["trigger"] = {"guess": "timed", "confidence": 0.9, "evidence":
                                 "chain successor (ConversationLine %s, chain head %s)%s" % (
                                     ev["conversation_line_id"], ev["chain_head"],
                                     "; %d ms after the previous chain line in the video" % int((ev["t"] - prev_ev["t"]) * 1000))}
            else:
                ev["trigger"] = guess_trigger(i, out)
                if ev["kind"] == "line" and (ev.get("chain_index") or 0) > lead:
                    ev["trigger"]["evidence"] += " (entered mid-chain %s: the earlier chain lines were not seen)" % ev["chain_head"]
            ev["confirmed"] = None
        elif ev["kind"] == "line":
            ev["trigger"] = {"guess": "unknown", "evidence": "unmatched line", "confidence": 0.0}
            ev["confirmed"] = None
    actors = {}
    for ev in out:
        sp = ev.get("speaker")
        if sp and ev["kind"] == "line" and ev.get("flag") != "visible-at-window-start":
            key = next((a for a in actors if same_speaker(a, sp)), None)
            if key is None:
                actors[sp] = {"idx": len(actors), "creature_id": None}
    spec = {"name": name, "scenario_id": meta.get("scenario_id"), "quest_id": meta.get("quest_id"),
            "source": meta.get("source"), "item": meta.get("item"), "actors": actors, "chains": {str(h): v for h, v in chain_info.items()},
            "events": out}
    spec["units"] = build_units(out, spec["chains"])
    return spec


def silent_lead(chain):
    """How many leading lines of a spec chain carry BroadcastTextID 0 (a silent lead-in: it is still a line of the
    ConversationLine chain, but nothing is spoken or written for it)."""
    n = 0
    for c in chain:
        if c.get("broadcast_text_id"):
            break
        n += 1
    return n


def build_units(events, chains=None):
    """Group events into conversation units. A line is a `conversation` member when its chain has one line, or
    at least two of the chain's lines were seen; a lone sighting inside a longer chain (the video entered mid-chain,
    e.g. a quest-accept line) defaults to `creature_text`. `render_as` on an event (reviewer) overrides that."""
    chains = chains or {}
    seen = defaultdict(int)
    for ev in events:
        if ev["kind"] == "line" and ev.get("chain_head"):
            seen[ev["chain_head"]] += 1
    units, by_head = [], {}
    for ev in events:
        if ev["kind"] != "line" or not ev.get("broadcast_text_id"):
            continue
        if ev.get("flag") == "visible-at-window-start" and not ev.get("render_as"):
            continue  # the previous scene's text still on screen when the window opened
        h = ev.get("chain_head")
        chain = chains.get(str(h), [])
        # a BroadcastTextID-0 lead-in does not make the seen line "mid-chain": walk past it
        as_conv = bool(h) and (len(chain) - silent_lead(chain) <= 1 or seen[h] >= 2)
        if ev.get("render_as"):
            as_conv = ev["render_as"] == "conversation" and bool(h)
        if as_conv:
            if h not in by_head:
                by_head[h] = {"type": "conversation", "chain_head": h, "events": []}
                units.append(by_head[h])
            by_head[h]["events"].append(ev["key"])
        else:
            units.append({"type": "creature_text", "chain_head": None, "events": [ev["key"]]})
    for n, u in enumerate(units):
        u["n"] = n
    return units


def merge_spec(new, old):
    """Re-run safe: reviewer edits in `old` (confirmed, an edited trigger, note, actors, name/quest ids) win over
    the fresh guesses. An old event with no counterpart is kept under `orphaned` rather than dropped."""
    if not old:
        return new
    olds = {e["key"]: e for e in old.get("events", [])}
    used = set()
    for ev in new["events"]:
        o = olds.get(ev["key"])
        if not o:
            continue
        used.add(ev["key"])
        reviewed = o.get("confirmed") is not None
        edited = isinstance(o.get("trigger"), dict) and o["trigger"].get("edited")
        if reviewed or edited:
            ev["trigger"] = o["trigger"]
        if reviewed:
            ev["confirmed"] = o["confirmed"]
        for k in ("note", "render_as"):
            if k in o:
                ev[k] = o[k]
        if o.get("speaker_override"):
            ev["speaker"] = o["speaker_override"]
            ev["speaker_override"] = o["speaker_override"]
    new["units"] = build_units(new["events"], new["chains"])
    def reviewed(e):
        return e.get("confirmed") is not None or "note" in e or "render_as" in e or (
            isinstance(e.get("trigger"), dict) and e["trigger"].get("edited"))
    new["orphaned"] = [e for k, e in olds.items() if k not in used and reviewed(e)] + old.get("orphaned", [])
    for a, v in (old.get("actors") or {}).items():
        if v.get("creature_id") or v.get("edited"):  # a filled/edited actor wins; untouched ones follow the new order
            new["actors"][a] = v
    for k in ("scenario_id", "quest_id", "source", "item"):
        if new.get(k) is None and old.get(k) is not None:
            new[k] = old[k]
    return new


# ----------------------------------------------------------------------------- drafts (SQL)

def sql_str(s):
    return "'" + str(s).replace("\\", "\\\\").replace("'", "''") + "'"


def slug(s):
    return re.sub(r"[^A-Z0-9]+", "_", (s or "UNKNOWN").upper()).strip("_") or "UNKNOWN"


MIN_DRAFT_CONF = 0.8  # below this an event's match is listed as skipped unless the reviewer confirmed it

HEADER = """-- video-recon DRAFT for '{name}'{item}. NOT A MIGRATION: generated from build/video-recon/{name}/spec.json.
-- Adoption (a slice does this in its own worktree; nothing here is ever auto-applied):
--   1. read the spec's unconfirmed triggers (comments below) and settle them against the retail video / Zygor / DB2;
--   2. allocate the file name with `tools/sql-migration/wow-sql-migration next` and put this under sql/updates/world/master/;
--   3. replace every placeholder: @CONV_BASE (first free conversation_template.Id: SELECT MAX(Id) FROM conversation_template),
--      @CID_* (the speaking creature entries), @CGUID_* (spawn guids of the actors, if actors are bound by guid);
--   4. conversation_line_template rows are keyed by the client ConversationLine id: a line already present is re-written.
-- Placeholders are SET to 0 on purpose: a draft applied without step 3 writes rows that do nothing.
"""


def item_phrase(item):
    """The header's ` (roadmap item N)`; empty when the run names no item."""
    return " (roadmap item %d)" % int(item) if item else ""


def render_drafts(spec, item=None):
    """{filename: sql text}. A chain head -> conversation_template + actors + line templates; a line with no
    ConversationLine -> creature_text. Triggers are comments (the guess, or the reviewer's confirmation)."""
    by_key = {e["key"]: e for e in spec["events"]}
    actors = spec.get("actors", {})
    files = {}
    head = HEADER.format(name=spec["name"], item=item_phrase(item or spec.get("item")))
    placeholders = ["SET @CONV_BASE := 0;  -- TODO first free conversation_template.Id"]
    conv, lines_sql, act_sql, text_sql = [], [], [], []
    conv_n = 0
    line_ids = []
    conv_speakers = {}
    speakers_used = set()

    def trigger_comment(ev):
        t = ev.get("trigger") or {}
        if ev.get("confirmed") is True:
            return "-- TRIGGER (confirmed): %s - %s" % (t.get("guess"), t.get("evidence", ""))
        if ev.get("confirmed") is False:
            return "-- TRIGGER rejected by review: %s; note: %s" % (t.get("guess"), ev.get("note", ""))
        return "-- TRIGGER UNCONFIRMED guess %s (confidence %s): %s" % (t.get("guess"), t.get("confidence"), t.get("evidence", ""))

    def actor_idx(sp):
        for a, v in actors.items():
            if same_speaker(a, sp):
                speakers_used.add(a)
                return v["idx"]
        return 0

    skipped = []

    def include(ev):
        if ev.get("confirmed") is True:
            return True
        if ev.get("confirmed") is False:
            skipped.append("-- skipped (rejected in review): bt %s '%s'" % (ev.get("broadcast_text_id"), ev["text"][:50]))
            return False
        if (ev.get("confidence") or 0) < MIN_DRAFT_CONF:
            skipped.append("-- skipped (match confidence %.2f < %.2f; set confirmed true to include): bt %s '%s'" % (
                ev.get("confidence") or 0, MIN_DRAFT_CONF, ev.get("broadcast_text_id"), ev["text"][:50]))
            return False
        return True

    for u in spec["units"]:
        evs = [e for e in (by_key[k] for k in u["events"] if k in by_key) if include(e)]
        if not evs:
            continue
        if u["type"] == "conversation":
            h = str(u["chain_head"])
            chain = spec["chains"].get(h, [])
            seen_by_line = {e.get("conversation_line_id"): e for e in evs}
            n = conv_n
            conv_n += 1
            first = evs[0]
            conv.append((n, u["chain_head"], first))
            conv_speakers[n] = {a for a in actors for e in evs if e.get("speaker") and same_speaker(a, e["speaker"])}
            lines_sql.append("-- conversation @CONV_BASE+%d, chain head %s" % (n, h))
            lines_sql.append("INSERT INTO `conversation_line_template` (`Id`, `UiCameraID`, `ActorIdx`, `Flags`, `ChatType`, `VerifiedBuild`) VALUES")
            for i, c in enumerate(chain):
                e = seen_by_line.get(c["line"])
                idx = actor_idx(e["speaker"]) if e and e.get("speaker") else 0
                note = "bt %s%s" % (c["broadcast_text_id"], " '%s'" % e["text"][:40] if e else (" (silent lead-in, BroadcastTextID 0; ActorIdx 0)" if not c["broadcast_text_id"] else " (not seen in the video; speaker unknown, ActorIdx 0)"))
                lines_sql.append("(%d, 0, %d, 0, %d, 0)%s   -- %s" % (
                    c["line"], idx, c.get("speech_type") or 0, ";" if i == len(chain) - 1 else ",", note))
            line_ids.extend(c["line"] for c in chain)
            lines_sql.append(trigger_comment(first))
            lines_sql.append("")
        else:
            e = evs[0]
            text_sql.append((e,))
    # conversation_template
    body = []
    if conv:
        body.append("DELETE FROM `conversation_template` WHERE `Id` IN (%s);" % ", ".join("@CONV_BASE+%d" % c[0] for c in conv))
        body.append("INSERT INTO `conversation_template` (`Id`, `FirstLineId`, `TextureKitId`, `Flags`, `ScriptName`, `VerifiedBuild`) VALUES")
        for i, (n, h, first) in enumerate(conv):
            end = ";" if i == len(conv) - 1 else ","
            body.append("(@CONV_BASE+%d, %d, 0, 0, '', 0)%s   -- chain head %d: bt %s '%s'" % (
                n, h, end, h, first.get("broadcast_text_id"), first["text"][:50].replace("\n", " ")))
        body.append("")
        body.append("-- Actors: rows are live only when the spec's actors[..].creature_id is filled (the reference landing bound them")
        body.append("-- by guid in a ConversationAI script instead); otherwise they are comments.")
        for a, v in sorted(actors.items(), key=lambda kv: kv[1]["idx"]):
            members = [n for n, h, _ in conv if a in conv_speakers[n]]
            if not members:
                continue
            for n in members:
                cid = v.get("creature_id")
                row = "(@CONV_BASE+%d, 0, @CGUID_%s, %d, %s, 0, 0, 0, 0)" % (n, slug(a), v["idx"], cid or 0)
                body.append(("INSERT INTO `conversation_actors` (`ConversationId`, `ConversationActorId`, `ConversationActorGuid`, `Idx`, `CreatureId`, `CreatureDisplayInfoId`, `NoActorObject`, `ActivePlayerObject`, `VerifiedBuild`) VALUES %s;   -- %s"
                             % (row, a)) if cid else "-- (needs creature_id/guid) INSERT INTO `conversation_actors` VALUES %s;   -- %s" % (row, a))
            placeholders.append("SET @CGUID_%s := 0;  -- TODO spawn guid of %s (only if the actor is bound by guid)" % (slug(a), a))
        body.append("")
        body.append("DELETE FROM `conversation_line_template` WHERE `Id` IN (%s);" % ", ".join(str(x) for x in line_ids))
        body.extend(lines_sql)
        files["conversation.sql"] = head + "\n".join(placeholders) + "\n\n" + "\n".join(body) + "\n"
    if text_sql:
        tb = []
        cids = {}
        for (e,) in text_sql:
            sp = e.get("speaker") or "UNKNOWN"
            cids[sp] = "@CID_" + slug(sp)
        tb.extend("SET %s := 0;  -- TODO creature entry of %s" % (v, k) for k, v in sorted(cids.items()))
        tb.append("")
        grp = defaultdict(int)
        for (e,) in text_sql:
            sp = e.get("speaker") or "UNKNOWN"
            var = cids[sp]
            g = grp[sp]
            grp[sp] += 1
            snd = (e.get("sound_kit_ids") or [0])[0]
            tb.append(trigger_comment(e))
            tb.append("DELETE FROM `creature_text` WHERE `CreatureID` = %s AND `GroupID` = %d;" % (var, g))
            tb.append("INSERT INTO `creature_text` (`CreatureID`, `GroupID`, `ID`, `Text`, `Type`, `Language`, `Probability`, `Emote`, `Duration`, `Sound`, `SoundPlayType`, `BroadcastTextId`, `TextRange`, `comment`) VALUES")
            tb.append("(%s, %d, 0, %s, %d, 0, 100, 0, 0, %d, 0, %d, 0, %s);" % (
                var, g, sql_str(e.get("db_text") or e["text"]), 14 if e.get("speech_type") == 1 else 12, snd, e["broadcast_text_id"], sql_str("video-recon %s @%.0fs" % (spec["name"], e["t"]))))
        files["creature_text.sql"] = head + "\n".join(tb) + "\n"
    if skipped:
        files["skipped.sql"] = head + "-- Nothing below is SQL: events left out of the drafts, with the reason.\n" + "\n".join(skipped) + "\n"
    return files
