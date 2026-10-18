"""Zygor pin, overlay, content_key and gap classes for the travel compiler (item 685).

Contract: docs/librover-port.md section 7 (overlay), section 8 (content key).  No addon text is stored here:
the pin holds sha256 hashes only, and an overlay row's `expect` is a hash of the original row text.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIN_FILE = HERE / "zygor-pin.json"
OVERLAY_FILE = HERE / "overlay.jsonl"
ADDON_SUB = Path("Interface/AddOns/ZygorGuidesViewer")
# every input the compiler reads, relative to the addon dir
PIN_FILES = ("Libs-Retail/LibRover-1.0/data_transit.lua", "Libs-Retail/LibRover-1.0/data_dungeons.lua",
             "Libs-Retail/LibRover-1.0/data_items.lua", "Libs-Retail/LibTaxi-1.0/data.lua",
             # item 701: the walk graph
             "Libs-Retail/LibRover-1.0/data_borders.lua", "Libs-Retail/LibRover-1.0/data_floorcrossings.lua",
             "Libs-Retail/LibRover-1.0/data_indoors.lua", "Libs-Retail/LibRover-1.0/data_inns.lua",
             "Libs-Retail/LibRover-1.0/data_advanced.lua")
TOC_FILE = "ZygorGuidesViewer.toc"
NODES_FILE = "Libs-Retail/LibRover-1.0/data.lua"
LEDGER_RE = re.compile(r"^([^@\s]+)@(lua~cpp|client~cpp|lua~client)$")
TITLE_TAG_RE = re.compile(r"\{title:[^{}]*\}")


class MetaError(Exception):
    pass


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def normalize(text):
    """trim, drop the `{title:..}` tag, collapse whitespace runs to one space (docs/librover-port.md section 8)."""
    return re.sub(r"\s+", " ", TITLE_TAG_RE.sub("", text or "")).strip()


def content_key(source_text, ref_type, ref_id):
    raw = f"{normalize(source_text)}|{ref_type}:{ref_id}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def text_hash(text):
    return hashlib.sha256(normalize(text).encode("utf-8")).hexdigest()


# --- Zygor pin ----------------------------------------------------------------------------------------------

def pin_paths(addon_dir, libdir=None):
    """{pin name: path} for every pinned file (the LibRover data files come from `libdir` when overridden)."""
    paths = {}
    for rel in PIN_FILES:
        p = Path(addon_dir) / rel
        if libdir is not None and rel.startswith("Libs-Retail/LibRover-1.0/"):
            p = Path(libdir) / rel.rsplit("/", 1)[1]
        paths[rel] = p
    return paths


def current_pin(addon_dir, libdir=None):
    addon_dir = Path(addon_dir)
    toc = (addon_dir / TOC_FILE).read_text(encoding="utf-8", errors="replace")
    m = re.search(r"^## Version:\s*(\S+)", toc, re.M)
    nodes_path = Path(libdir) / "data.lua" if libdir and (Path(libdir) / "data.lua").exists() else addon_dir / NODES_FILE
    nodes = nodes_path.read_text(encoding="utf-8",
                                                                                         errors="replace")
    n = re.search(r"nodes_version\s*=\s*(\d+)", nodes)
    if not m or not n:
        raise MetaError("cannot read the Zygor ## Version / nodes_version")
    files = {rel: sha256_file(p) for rel, p in pin_paths(addon_dir, libdir).items()}
    files[TOC_FILE] = sha256_file(addon_dir / TOC_FILE)
    files[NODES_FILE] = sha256_file(nodes_path)
    return {"toc_version": m.group(1), "nodes_version": int(n.group(1)), "files": dict(sorted(files.items()))}


def check_pin(pin_path, addon_dir, libdir=None):
    """List of mismatch strings (empty = pinned data is what the compiler was pinned against)."""
    try:
        pin = json.loads(Path(pin_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"{pin_path}: unreadable pin ({exc}); run with --repin to create it"]
    cur = current_pin(addon_dir, libdir)
    bad = []
    if pin.get("toc_version") != cur["toc_version"]:
        bad.append(f"{TOC_FILE}: ## Version {cur['toc_version']} != pinned {pin.get('toc_version')}")
    if pin.get("nodes_version") != cur["nodes_version"]:
        bad.append(f"{NODES_FILE}: nodes_version {cur['nodes_version']} != pinned {pin.get('nodes_version')}")
    pinned = pin.get("files", {})
    for rel, h in cur["files"].items():
        if pinned.get(rel) != h:
            bad.append(f"{rel}: sha256 {h[:12]} != pinned {(pinned.get(rel) or 'none')[:12]}")
    for rel in pinned:
        if rel not in cur["files"]:
            bad.append(f"{rel}: pinned but no longer an input")
    return bad


def write_pin(pin_path, addon_dir, libdir=None):
    pin = current_pin(addon_dir, libdir)
    Path(pin_path).write_text(json.dumps(pin, indent=2) + "\n", encoding="utf-8")
    return pin


# --- overlay ------------------------------------------------------------------------------------------------

def load_overlay(path, ledger_path=None):
    """Overlay rows from a JSONL file, validated: returns (rows, errors)."""
    rows, errors, ids = [], [], set()
    p = Path(path)
    if not p.exists():
        return rows, errors
    ledger = None
    if ledger_path and Path(ledger_path).exists():
        ledger = set()
        for ln in Path(ledger_path).read_text(encoding="utf-8").splitlines():
            if ln.strip():
                try:
                    d = json.loads(ln)
                    ledger.add((d.get("case_id"), d.get("oracle_pair")))
                except ValueError:
                    pass
    for n, ln in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        if not ln.strip():
            continue
        where = f"{p.name}:{n}"
        try:
            r = json.loads(ln)
        except ValueError as exc:
            errors.append(f"{where}: not JSON ({exc})")
            continue
        if not isinstance(r, dict):
            errors.append(f"{where}: not an object")
            continue
        rid = r.get("id")
        if not isinstance(rid, str) or not rid:
            errors.append(f"{where}: missing id")
        elif rid in ids:
            errors.append(f"{where}: duplicate id {rid!r}")
        else:
            ids.add(rid)
        if r.get("op") not in ("drop", "replace", "add"):
            errors.append(f"{where}: op must be drop|replace|add")
        if not re.fullmatch(r"[\w.-]+\.lua:\d+", str(r.get("target") or "")):
            errors.append(f"{where}: target must be <D-file>:<line>")
        if r.get("op") in ("replace", "add") and not isinstance(r.get("row"), str):
            errors.append(f"{where}: {r.get('op')} needs a row string")
        if r.get("op") in ("drop", "replace") and not isinstance(r.get("expect"), str):
            errors.append(f"{where}: {r.get('op')} needs `expect` (sha256 of the normalized original row text)")
        if not isinstance(r.get("reason"), str) or not r.get("reason"):
            errors.append(f"{where}: missing reason")
        m = LEDGER_RE.match(str(r.get("ledger") or ""))
        if not m:
            errors.append(f"{where}: ledger must be <case_id>@<oracle_pair>")
        elif ledger is not None and (m.group(1), m.group(2)) not in ledger:
            errors.append(f"{where}: ledger {r['ledger']} names no row in ledger.jsonl")
        r["_where"] = where
        rows.append(r)
    return rows, errors


# --- gap classes ----------------------------------------------------------------------------------------------

# (class, predicate over (title, zones text, row text, spell)) - the first match wins.  A class is a world-DB gap the
# orchestrator files one item for; everything else is `unclassified`.
GAP_CLASSES = (
    ("mole-machine", lambda t, z, x, sp: sp == 265225 or "mole machine" in t or "mole machine" in x),
    ("mechagon", lambda t, z, x, sp: "mechagon" in t or "mechagon" in z or "mechagon" in x),
    # item 703: the Vale shrines' capital portals have no spawn in the world DB (template 259031 unspawned); item 704
    ("missing-spawn", lambda t, z, x, sp: any(s in z for s in ("shrine of seven stars", "shrine of two moons",
                                                               "vale of eternal blossoms new"))
                                         and ("@sw_tp_dst" in x or "@org_tp_dst" in x)),
)


def gap_class(title, zones, text, spell):
    t, z, x = (title or "").lower(), (zones or "").lower(), (text or "").lower()
    for name, pred in GAP_CLASSES:
        if pred(t, z, x, spell):
            return name
    return "unclassified"
