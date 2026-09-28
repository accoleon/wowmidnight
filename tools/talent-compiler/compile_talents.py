#!/usr/bin/env python3
"""Compile local Zygor suggested leveling picks to 69933 client trait IDs.

No licensed addon content is checked in. Unresolvable builds are refused atomically
(per specialization); the generated SQL contains only complete, unambiguous builds.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "dev-tools" / "wowdb2"))
from wowdb2 import open_table  # noqa: E402

CLASS_IDS = {
    "WARRIOR": 1, "PALADIN": 2, "HUNTER": 3, "ROGUE": 4,
    "PRIEST": 5, "DEATHKNIGHT": 6, "SHAMAN": 7, "MAGE": 8,
    "WARLOCK": 9, "MONK": 10, "DRUID": 11, "DEMONHUNTER": 12,
    "EVOKER": 13,
}
SECTIONS = ("classtalents", "spectalents", "herolefttalents", "herorighttalents")


def extract(addon):
    script = Path(__file__).with_name("extract.lua")
    output = subprocess.check_output([
        "lua", str(script), str(addon / "Guides-Retail/TalentAdvisor-Builds.lua"),
        str(addon / "Code-Retail/TalentAdvisor-Data.lua")], text=True)
    return [json.loads(line) for line in output.splitlines()]


def client_index(dbc):
    def table(name):
        return open_table(name, directory=str(dbc))

    specs = defaultdict(dict)
    for row in table("ChrSpecialization").records:
        if row.get("ClassID") in CLASS_IDS.values() and row.get("OrderIndex") < 4:
            key = (row.get("ClassID"), row.get("OrderIndex") + 1)
            specs[key][row.id] = row.get("Name")

    trees = defaultdict(set)
    for row in table("TraitTreeLoadout").records:
        trees[row.get("ChrSpecializationID")].add(row.get("TraitTreeID"))
    nodes = {row.id: row for row in table("TraitNode").records}
    hero_trees = {node.get("TraitTreeID") for node in nodes.values() if node.get("TraitSubTreeID")}
    for spec_trees in trees.values():
        spec_trees.intersection_update(hero_trees)
    entries = table("TraitNodeEntry").by_id
    definitions = table("TraitDefinition").by_id
    spells = table("SpellName").by_id
    links = defaultdict(list)
    for row in table("TraitNodeXTraitNodeEntry").records:
        links[row.get("TraitNodeID")].append(row)
    members = defaultdict(set)
    for row in table("SpecSetMember").records:
        members[row.parent_id].add(row.get("ChrSpecializationID"))
    conditions = table("TraitCond").by_id
    node_conditions = defaultdict(set)
    for row in table("TraitNodeXTraitCond").records:
        cond = conditions[row.get("TraitCondID")]
        if cond.get("CondType") == 1 and cond.get("SpecSetID"):
            node_conditions[row.get("TraitNodeID")].update(members[cond.get("SpecSetID")])
    group_conditions = defaultdict(set)
    for row in table("TraitNodeGroupXTraitCond").records:
        cond = conditions[row.get("TraitCondID")]
        if cond.get("CondType") == 1 and cond.get("SpecSetID"):
            group_conditions[row.get("TraitNodeGroupID")].update(members[cond.get("SpecSetID")])
    for row in table("TraitNodeGroupXTraitNode").records:
        node_conditions[row.get("TraitNodeID")].update(group_conditions[row.get("TraitNodeGroupID")])
    selectors = defaultdict(list)
    for node in nodes.values():
        if node.get("Type") == 3:
            for link in links[node.id]:
                entry = entries[link.get("TraitNodeEntryID")]
                if entry.get("TraitSubTreeID"):
                    selectors[node.get("TraitTreeID")].append(
                        (node.id, entry.id, entry.get("TraitSubTreeID"),
                         frozenset(node_conditions[node.id])))
    loadout_specs = defaultdict(set)
    for row in table("TraitTreeLoadout").records:
        loadout_specs[row.id].add(row.get("ChrSpecializationID"))
    starter = defaultdict(set)
    for row in table("TraitTreeLoadoutEntry").records:
        for spec_id in loadout_specs[row.get("TraitTreeLoadoutID")]:
            starter[spec_id].add(row.get("SelectedTraitNodeID"))

    # Index coordinates and *entry names*, never just the position: specialization
    # nodes can overlap inside a shared class tree (e.g. all DK spec roots).
    positions = defaultdict(list)
    for node in nodes.values():
        for ordinal, link in enumerate(sorted(links[node.id], key=lambda x: x.get("Index")), 1):
            entry = entries.get(link.get("TraitNodeEntryID"))
            if not entry:
                continue
            definition = definitions.get(entry.get("TraitDefinitionID"))
            if not definition:
                continue
            spell = spells.get(definition.get("SpellID"))
            name = definition.get("OverrideName") or (spell.get("Name") if spell else None)
            if name:
                positions[(node.get("TraitTreeID"), node.get("PosX"),
                           node.get("PosY"), name)].append(
                    (node.id, entry.id, ordinal, entry.get("MaxRanks"),
                     node.get("TraitSubTreeID"), node.get("Type"),
                     frozenset(node_conditions[node.id])))
    return specs, trees, positions, selectors, starter


def resolve(name, coordinate, trees, positions, hero, spec_id, starter):
    try:
        x, y, choice = map(int, coordinate.split(","))
    except (ValueError, AttributeError):
        raise ValueError(f"invalid coordinate {coordinate!r} for {name!r}") from None
    matches = set()
    for tree in trees:
        for node, entry, ordinal, ranks, subtree, node_type, owners in positions.get((tree, x, y, name), ()):
            if bool(subtree) == hero and ordinal == choice and (not owners or spec_id in owners):
                matches.add((node, entry, ranks, node_type, subtree))
    if len(matches) > 1:
        selected = {match for match in matches if match[0] in starter[spec_id]}
        if len(selected) == 1:
            matches = selected
    if len(matches) != 1:
        raise ValueError(f"{name!r} at {coordinate}: {len(matches)} matching node/entry pairs "
                         f"{sorted((node, entry) for node, entry, _, _, _ in matches)}")
    return next(iter(matches))


def compile_build(build, specs, trees, positions, selectors, starter):
    klass = CLASS_IDS.get(build["class"])
    spec_ids = specs.get((klass, build["spec"]), {})
    if len(spec_ids) != 1:
        raise ValueError(f"class/spec {build['class']}/{build['spec']}: {len(spec_ids)} client specializations")
    spec_id = next(iter(spec_ids))
    tree_ids = trees[spec_id]
    if not tree_ids:
        raise ValueError(f"spec {spec_id}: no loadout trees")
    if len(tree_ids) > 1:
        valid = []
        errors = {}
        for tree_id in sorted(tree_ids):
            try:
                one_tree = dict(trees)
                one_tree[spec_id] = {tree_id}
                valid.append(compile_build(build, specs, one_tree, positions, selectors, starter))
            except ValueError as exc:
                errors[tree_id] = str(exc)
        if len(valid) != 1:
            raise ValueError(f"{len(valid)} viable client trees among {sorted(tree_ids)}; {errors}")
        return valid[0]
    coordinates = build["coordinates"]
    if build["hero"] not in ("left", "right"):
        raise ValueError(f"unknown hero side {build['hero']!r}")
    chosen_hero = "hero" + build["hero"] + "talents"
    other_hero = "herorighttalents" if chosen_hero == "herolefttalents" else "herolefttalents"
    if build[other_hero] or not build[chosen_hero]:
        raise ValueError("hero picks contradict selected hero side")
    resolved = {}
    for section in SECTIONS:
        names = build[section]
        if not names:
            continue
        # Class=1, spec=2; hero coordinates are keyed by subtree rather than
        # hardcoded 3/4/5/6 (the chosen side varies by specialization).
        categories = ["1"] if section == "classtalents" else ["2"] if section == "spectalents" else [
            key for key in coordinates if int(key) >= 3]
        viable = []
        errors = {}
        for key in categories:
            mapping = coordinates.get(key, {})
            missing = [name for name in names if name not in mapping]
            if missing:
                errors[key] = f"missing {missing[:5]}"
                continue
            picks = []
            cursors = Counter()
            try:
                for name in names:
                    coords = mapping[name]
                    options = [coords] if isinstance(coords, str) else coords
                    candidates = [resolve(name, value, tree_ids, positions,
                                          section == chosen_hero, spec_id, starter) for value in options]
                    if len(candidates) > 1:
                        if len({node for node, _, _, _, _ in candidates}) != 1 or any(
                                node_type != 1 for _, _, _, node_type, _ in candidates):
                            raise ValueError(f"{name!r}: ambiguous coordinate array")
                        expanded = [candidate for candidate in candidates for _ in range(candidate[2])]
                        if names.count(name) != len(expanded):
                            raise ValueError(f"{name!r}: {names.count(name)} ranks, but tiered entries require {len(expanded)}")
                    else:
                        expanded = candidates * names.count(name)
                    picks.append(expanded[cursors[name]])
                    cursors[name] += 1
            except ValueError as exc:
                errors[key] = str(exc)
                continue
            viable.append((key, picks))
        if len(viable) != 1:
            raise ValueError(f"{section}: {len(viable)} viable coordinate categories; {errors}")
        resolved[section] = viable[0][1]

    # An array is an ordered rank purchase list. Repeated node/entry IDs are
    # allowed up to MaxRanks; a choice node cannot buy different entries.
    all_picks = [p for section in SECTIONS for p in resolved.get(section, [])]
    counts = Counter((node, entry) for node, entry, _, _, _ in all_picks)
    if any(counts[(node, entry)] > ranks or ranks < 1
           for node, entry, ranks, _, _ in all_picks):
        raise ValueError("rank purchases exceed TraitNodeEntry.MaxRanks")
    choices = defaultdict(set)
    for node, entry, _, node_type, _ in all_picks:
        if node_type in (2, 3):
            choices[node].add(entry)
    if any(len(entries) != 1 for entries in choices.values()):
        raise ValueError("conflicting entries on a choice node")
    hero_subtrees = {subtree for _, _, _, _, subtree in resolved[chosen_hero]}
    if len(hero_subtrees) != 1 or not next(iter(hero_subtrees)):
        raise ValueError(f"hero picks span {len(hero_subtrees)} subtrees")
    subtree_id = next(iter(hero_subtrees))
    selection = [(node, entry, 1, 3, 0) for tree in tree_ids
                 for node, entry, subtree, owners in selectors[tree]
                 if subtree == subtree_id and (not owners or spec_id in owners)]
    if len(selection) != 1:
        raise ValueError(f"hero subtree {subtree_id}: {len(selection)} valid selection entries")

    # Zygor supplies order *within* arrays, but no cross-array level stamps.
    # Alternate class/spec purchases, then start interleaving hero picks after
    # 30 pairs (~hero unlock at 71). Core must validate every purchase at runtime.
    class_picks = resolved["classtalents"]
    spec_picks = resolved["spectalents"]
    hero_picks = resolved[chosen_hero]
    ordered = []
    for index in range(max(len(class_picks), len(spec_picks), len(hero_picks) + 30)):
        if index < len(class_picks):
            ordered.append(class_picks[index])
        if index < len(spec_picks):
            ordered.append(spec_picks[index])
        if index >= 30 and index - 30 < len(hero_picks):
            if index == 30:
                ordered.append(selection[0])
            ordered.append(hero_picks[index - 30])
    return spec_id, [(spec_id, i, node, entry) for i, (node, entry, _, _, _) in enumerate(ordered, 1)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--addon", type=Path, default=ROOT / "client/_retail_/Interface/AddOns/ZygorGuidesViewer")
    parser.add_argument("--dbc", type=Path, default=ROOT / "data/dbc/enUS")
    parser.add_argument("--out", type=Path, default=ROOT / "build/talents/talents.sql")
    args = parser.parse_args()
    builds = extract(args.addon)
    specs, trees, positions, selectors, starter = client_index(args.dbc)
    rows = []
    covered = set()
    failures = []
    for build in sorted(builds, key=lambda b: (b["class"], b["spec"])):
        try:
            spec_id, build_rows = compile_build(build, specs, trees, positions, selectors, starter)
            if spec_id in covered:
                raise ValueError(f"duplicate suggested build for spec {spec_id}")
            covered.add(spec_id)
            rows.extend(build_rows)
            print(f"mapped {build['class']}/{build['spec']} ({build['ident']}): {len(build_rows)} ranks")
        except (KeyError, ValueError) as exc:
            failures.append(f"{build['class']}/{build['spec']} ({build.get('ident')}): {exc}")
    # A failed mapping excludes the *entire* affected build, never individual
    # purchases. Other complete specializations remain usable and importable.
    print(f"Coverage: {len(covered)}/{len(builds)} suggested specs, {len(rows)} purchased ranks; "
          f"unmapped: {len(failures)}", file=sys.stderr)
    for failure in failures:
        print("UNMAPPED " + failure, file=sys.stderr)
    if not rows:
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    temp = args.out.with_suffix(".sql.tmp")
    with temp.open("w") as out:
        out.write("-- Derived from locally installed licensed Zygor data; do not commit.\n"
                  "DELETE FROM `bot_talent_build`;\n"
                  "INSERT INTO `bot_talent_build` "
                  "(`spec_id`, `step_order`, `trait_node_id`, `trait_node_entry_id`) VALUES\n")
        out.write(",\n".join("(%d,%d,%d,%d)" % row for row in rows) + ";\n")
    temp.replace(args.out)
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
