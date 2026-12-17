#!/usr/bin/env python3
"""Guard: every per-bot (ObjectGuid-keyed) container in the bot framework's headers is tagged, and its
teardown tag is true (item 1209).

A manager that keeps a std::map / std::unordered_map / std::set / std::unordered_set keyed by an ObjectGuid
(or a std::pair / std::tuple starting with one) holds state for a bot that a relog finds again unless the
logout erases it. BotMgr::LogoutBot walks the one list `BOT_TEARDOWN` (BotMgr.cpp); each member carries a tag
in src/server/game/Bots/*.h, a trailing comment on its declaration or a comment line directly above it:

  // bot-state: teardown <Class>::<Function>     erased by that function (reached from BOT_TEARDOWN)
  // bot-state: lock <mutexMember|world-thread>  per-bot data owned by the member's own lock / the world thread
  // bot-state: kept <mutexMember|world-thread> <reason words>   survives a logout on purpose
  // bot-state: owner <Type> [- <note>]          a member of a nested type whose owner is torn down

Findings, printed `path:line member: reason` (exit 1 on any):
  1. a guid-keyed container without a tag, or with a malformed one (or a tag that sits on no declaration)
  2. teardown: the function is not reached from the list (the BOT_TEARDOWN initializer calls it, a function it
     calls calls it directly - one level, same class - or it is the function that walks BOT_TEARDOWN), or
     neither it nor a same-class function it calls names the member
  3. lock/kept: X is not `world-thread` or a mutex member of the same header; kept without reason words
  4. owner: no struct/class T in the same header
  5. a teardown- or kept-tagged member missing from its class's CountBotState body (teardown: the tag's class;
     kept: the outermost class declaring it)
  6. BOT_TEARDOWN missing from BotMgr.cpp

Refs checked in the trinitycore clone (absent clone: the fixtures alone run, and say so):
  - the `bots` tip (the default); a slice branch is checked with `--ref slice/<name>` (the merge queue's gate
    for the head it lands), never by sweeping every `slice/*` branch
  - while `bots` has never had BOT_TEARDOWN (no commit touching it is an ancestor of the tip, decided by
    `git merge-base --is-ancestor`), the tip is skipped with one line; once it has, a tip without it is a removal
  - `bots` is read through tools/build/release-source.sh like bot-event-log-schema.py (identity line only)

--fixtures: hermetic fixtures only (the commit-hook tier). --ref REF: check one ref.
Stdlib only; the fixtures build throwaway trees and git repos under $TMPDIR.
"""

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RELEASE_SOURCE = ROOT / "tools" / "build" / "release-source.sh"
BOTS_DIR = "src/server/game/Bots"
BOTMGR_CPP = f"{BOTS_DIR}/BotMgr.cpp"
LIST = "BOT_TEARDOWN"

TAG_RE = re.compile(r"bot-state:\s*(.*)$")
IDENT = r"[A-Za-z_]\w*"
CONTAINER_RE = re.compile(r"^(?:(?:mutable|static|inline|constexpr|thread_local)\s+)*"
                          r"std::(?:unordered_)?(?:multi)?(?:map|set)\s*<")
GUID_KEY_RE = re.compile(r"^(?:std::(?:pair|tuple)\s*<\s*)?ObjectGuid\b")


# ---------------------------------------------------------------------------------------------- C++ reading

def strip_cpp(text):
    """(code, comments): `code` keeps every offset (comments, string/char literals and preprocessor lines blank);
    `comments` maps line number -> the `//` comment text on it."""
    out, comments = [], {}
    i, n, line = 0, len(text), 1
    while i < n:
        c = text[i]
        if text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
            comments[line] = text[i + 2:j]
            out.append(" " * (j - i))
            i = j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            seg = text[i:j]
            line += seg.count("\n")
            out.append(re.sub(r"[^\n]", " ", seg))
            i = j
        elif c == '"' or (c == "'" and not (i and (text[i - 1].isalnum() or text[i - 1] == "_"))):
            j = i + 1
            while j < n and text[j] != c and text[j] != "\n":
                j += 2 if text[j] == "\\" else 1
            j = min(j + 1, n)
            out.append(c + " " * (j - i - 2) + c if j - i >= 2 else c)
            i = j
        elif c == "#" and not text[text.rfind("\n", 0, i) + 1:i].strip():
            j = i
            while j < n and text[j] != "\n":
                j = text.find("\n", j) if text[j] != "\\" else j + 2
                if j < 0:
                    j = n
                elif text[j - 1] == "\\":
                    line += 1
                    j += 1
                    continue
                break
            seg = text[i:j]
            out.append(re.sub(r"[^\n]", " ", seg))
            i = j
        else:
            if c == "\n":
                line += 1
            out.append(c)
            i += 1
    return "".join(out), comments


def match_close(code, i, open_c, close_c):
    """Offset of the bracket closing the one at code[i], or len(code)."""
    depth = 0
    for j in range(i, len(code)):
        if code[j] == open_c:
            depth += 1
        elif code[j] == close_c:
            depth -= 1
            if depth == 0:
                return j
    return len(code)


class Header:
    """One parsed header: its class/struct names, member statements and inline function bodies."""

    def __init__(self, path, text):
        self.path = path
        self.code, self.comments = strip_cpp(text)
        self.nl = [m.start() for m in re.finditer("\n", self.code)]
        self.types = set()
        self.members = []   # dicts: text, line, end, outer (outermost class or None)
        self.funcs = []     # (class or None, name, body)
        self._parse()

    def line_of(self, off):
        import bisect
        return bisect.bisect_left(self.nl, off) + 1

    def _parse(self):
        code, n = self.code, len(self.code)
        stack = []          # (kind, name, bodystart)
        pend = None
        i = 0

        def outer():
            return next((nm for k, nm, _ in stack if k == "class"), None)

        while i < n:
            c = code[i]
            top = stack[-1][0] if stack else "ns"
            if top in ("func", "skip"):
                if c == "{":
                    stack.append(("skip", None, i))
                elif c == "}":
                    kind, nm, start = stack.pop()
                    if kind == "func":
                        self.funcs.append((nm[0], nm[1], code[start + 1:i]))
                        pend = None
                i += 1
                continue
            if c.isspace():
                i += 1
                continue
            if pend is None:
                pend = i
            if c == ":" and code[i + 1:i + 2] != ":" and code[i - 1:i] != ":":
                if re.fullmatch(r"(?:public|private|protected)\s*", code[pend:i]):
                    pend = None
            elif c == "{":
                text = code[pend:i]
                if re.search(r"\benum\b", text):
                    stack.append(("skip", None, i))
                    pend = None
                elif re.search(r"\bnamespace\b", text):
                    stack.append(("ns", None, i))
                    pend = None
                elif (m := re.search(rf"\b(?:class|struct|union)\s+((?:{IDENT}\s+)*?{IDENT})\s*(?:final\b\s*)?(?::[^:]|$)", text)) \
                        and "(" not in text[:m.start()]:
                    cname = m.group(1).split()[-1]
                    self.types.add(cname)
                    stack.append(("class", cname, i))
                    pend = None
                elif "(" in text:
                    head = text[:text.index("(")]
                    names = re.findall(IDENT, head)
                    cur = next((nm for k, nm, _ in reversed(stack) if k == "class"), None)
                    stack.append(("func", (cur, names[-1] if names else ""), i))
                    pend = None
                else:   # brace initializer: part of the statement
                    i = match_close(code, i, "{", "}")
            elif c == "}":
                if stack:
                    stack.pop()
                pend = None
            elif c == ";":
                text = code[pend:i]
                self._statement(text, pend, i, outer())
                pend = None
            i += 1

    def _statement(self, text, start, end, outer):
        lead = len(text) - len(text.lstrip())
        self.members.append({"text": text.strip(), "line": self.line_of(start + lead),
                             "end": self.line_of(end), "outer": outer})

    def code_line_blank(self, line):
        lo = self.nl[line - 2] + 1 if line >= 2 else 0
        hi = self.nl[line - 1] if line - 1 < len(self.nl) else len(self.code)
        return not self.code[lo:hi].strip()


def container(text):
    """(name, keytext) when `text` declares a std map/set, else None; keytext is the first template argument."""
    m = CONTAINER_RE.match(text)
    if not m:
        return None
    lt = m.end() - 1
    gt = match_close(text, lt, "<", ">")
    inner = text[lt + 1:gt]
    depth, key = 0, inner
    for k, ch in enumerate(inner):
        depth += ch == "<"
        depth -= ch == ">"
        if ch == "," and depth == 0:
            key = inner[:k]
            break
    nm = re.match(rf"\s*(?:const\b\s*)?[*&]*\s*({IDENT})\s*(\(?)", text[gt + 1:])
    if nm and nm.group(2):
        return None   # a function returning a container
    return (nm.group(1) if nm else "?"), re.sub(r"\s+", " ", key.strip())


def member_name(text):
    """The declared name of any member statement (the identifier before an initializer or the end)."""
    head = re.split(r"[=\[{]", text, maxsplit=1)[0]
    names = re.findall(IDENT, head)
    return names[-1] if names else "?"


# ---------------------------------------------------------------------------------------------- the checks

def tags_of(h, mem):
    """The `bot-state:` comment texts attached to a member statement: its own lines, or the comment-only line above."""
    found = []
    for ln in range(mem["line"], mem["end"] + 1):
        if m := TAG_RE.search(h.comments.get(ln, "")):
            found.append((ln, m.group(1).strip()))
    above = mem["line"] - 1
    if above >= 1 and above in h.comments and h.code_line_blank(above) and (m := TAG_RE.search(h.comments[above])):
        found.append((above, m.group(1).strip()))
    return found


def parse_tag(body):
    """(kind, arg, reason) or (None, error) for a tag body."""
    words = body.split()
    if not words:
        return None, "empty tag"
    kind, rest = words[0], words[1:]
    if kind == "teardown":
        if len(rest) != 1 or not re.fullmatch(rf"{IDENT}::{IDENT}", rest[0]):
            return None, "teardown wants `<Class>::<Function>`"
        return kind, rest[0], ""
    if kind == "lock":
        if len(rest) != 1 or not re.fullmatch(IDENT + r"|world-thread", rest[0]):
            return None, "lock wants `<mutexMember|world-thread>`"
        return kind, rest[0], ""
    if kind == "kept":
        if not rest or not re.fullmatch(IDENT + r"|world-thread", rest[0]):
            return None, "kept wants `<mutexMember|world-thread> <reason words>`"
        if len(rest) < 2:
            return None, "kept has no reason words"
        return kind, rest[0], " ".join(rest[1:])
    if kind == "owner":
        if not rest or not re.fullmatch(IDENT, rest[0]) or (len(rest) > 1 and (rest[1] != "-" or len(rest) < 3)):
            return None, "owner wants `<Type>` or `<Type> - <note>`"
        return kind, rest[0], " ".join(rest[2:])
    return None, f"unknown tag kind '{kind}'"


class Tree:
    """The Bots sources of one ref: path -> text, parsed headers, function bodies by (class, name)."""

    def __init__(self, files):
        self.files = files
        self.headers = {p: Header(p, t) for p, t in files.items() if p.endswith(".h")}
        self.bodies = {}
        for h in self.headers.values():
            for cls, name, body in h.funcs:
                self.bodies.setdefault((cls, name), []).append(body)
        for p, t in files.items():
            if p.endswith(".cpp"):
                self._cpp_defs(strip_cpp(t)[0])

    def _cpp_defs(self, code):
        for m in re.finditer(rf"\b({IDENT})::({IDENT})\s*\(", code):
            close = match_close(code, m.end() - 1, "(", ")")
            tail = re.match(r"(?:\s|const|noexcept|override|final|volatile|&)*\{", code[close + 1:])
            if not tail:
                continue
            ob = close + 1 + tail.end() - 1
            body = code[ob + 1:match_close(code, ob, "{", "}")]
            self.bodies.setdefault((m.group(1), m.group(2)), []).append(body)

    def body(self, cls, fn):
        return "\n".join(self.bodies.get((cls, fn), []))

    def defined(self, cls, fn):
        return (cls, fn) in self.bodies

    def calls(self, cls, fn):
        """Same-class functions `cls::fn` calls directly (a bare or this-> call)."""
        out = set()
        for m in re.finditer(rf"(?<![\w>:.])(?:this->)?({IDENT})\s*\(", self.body(cls, fn)):
            if m.group(1) != fn and self.defined(cls, m.group(1)):
                out.add(m.group(1))
        return out

    def reached(self):
        """{(class, function)} the BOT_TEARDOWN list reaches, or None when BotMgr.cpp has no list."""
        raw = self.files.get(BOTMGR_CPP)
        if raw is None:
            return None
        code = strip_cpp(raw)[0]
        m = re.search(rf"\b{LIST}\s*\[\s*\]\s*=\s*\{{", code)
        if not m:
            return None
        init = code[m.end() - 1:match_close(code, m.end() - 1, "{", "}") + 1]
        classes = {c for c, _ in self.bodies} | {c for h in self.headers.values() for c in h.types}
        roots = set()
        for c in re.finditer(rf"\b({IDENT})\s*(?:->|::|\.)\s*({IDENT})\s*\(", init):
            recv, fn = c.groups()
            cls = recv if recv in classes else recv[1:] if recv[:1] == "s" and recv[1:] in classes else None
            if cls:
                roots.add((cls, fn))
        out = set(roots)
        for cls, fn in roots:
            out |= {(cls, f) for f in self.calls(cls, fn)}
        # the function that walks the list (BotMgr::LogoutBot) is itself part of the teardown
        out |= {key for key, bodies in self.bodies.items() if any(re.search(rf"\b{LIST}\b", b) for b in bodies)}
        return out


def check_tree(files):
    """[(path, line, member, reason)] for one ref's Bots sources."""
    tree = Tree(files)
    found = []
    reached = tree.reached()
    if reached is None:
        found.append((BOTMGR_CPP, 1, LIST, f"{LIST} is missing from BotMgr.cpp"))
        reached = set()

    def add(h, line, member, why):
        found.append((h.path, line, member, why))

    for path in sorted(tree.headers):
        h = tree.headers[path]
        used = set()
        for mem in h.members:
            cont = container(mem["text"])
            guid = cont is not None and GUID_KEY_RE.match(cont[1])
            tags = tags_of(h, mem)
            used.update(ln for ln, _ in tags)
            name = cont[0] if cont else member_name(mem["text"])
            if not tags:
                if guid:
                    add(h, mem["line"], name, "guid-keyed container without a `// bot-state:` tag")
                continue
            if len(tags) > 1:
                add(h, mem["line"], name, "more than one bot-state tag")
                continue
            parsed = parse_tag(tags[0][1])
            if parsed[0] is None:
                add(h, tags[0][0], name, f"malformed tag: {parsed[1]}")
                continue
            kind, arg, _ = parsed
            if kind == "teardown":
                check_teardown(tree, reached, h, mem, name, tags[0][0], arg, add)
            elif kind in ("lock", "kept"):
                if arg != "world-thread" and not has_mutex(h, arg):
                    add(h, tags[0][0], name, f"{kind} {arg}: no mutex member '{arg}' declared in {Path(path).name}")
            elif kind == "owner":
                if arg not in h.types:
                    add(h, tags[0][0], name, f"owner {arg}: no struct/class {arg} declared in {Path(path).name}")
            if kind in ("teardown", "kept"):
                cls = arg.split("::")[0] if kind == "teardown" else mem["outer"]
                if not cls:
                    add(h, tags[0][0], name, f"{kind}: no enclosing class to find CountBotState in")
                elif not re.search(rf"\b{re.escape(name)}\b", tree.body(cls, "CountBotState")):
                    add(h, tags[0][0], name, f"not named in {cls}::CountBotState")
        for ln, text in sorted(h.comments.items()):
            if TAG_RE.search(text) and ln not in used:
                add(h, ln, "-", "bot-state tag attached to no member declaration")
    return sorted(set(found))


def check_teardown(tree, reached, h, mem, name, line, arg, add):
    cls, fn = arg.split("::")
    if (cls, fn) not in reached:
        add(h, line, name, f"teardown {arg}: not reached from {LIST} (the list's calls, one level of same-class calls)")
        return
    if not tree.defined(cls, fn):
        add(h, line, name, f"teardown {arg}: no definition of {arg} found")
        return
    pat = re.compile(rf"\b{re.escape(name)}\b")
    if pat.search(tree.body(cls, fn)) or any(pat.search(tree.body(cls, f)) for f in tree.calls(cls, fn)):
        return
    add(h, line, name, f"teardown {arg}: neither it nor a same-class function it calls names the member")


def has_mutex(h, member):
    return bool(re.search(rf"[\w:]*[mM]utex[\w:<>, ]*\s+{re.escape(member)}\s*(?:[;{{=]|$)", h.code, re.M))


# ---------------------------------------------------------------------------------------------- git access

def git(repo, *args, data=None):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, input=data)


def read_tree(repo, ref):
    """{path: text} of the Bots *.h/*.cpp at ref (empty when the ref has none)."""
    ls = git(repo, "ls-tree", "-r", "--name-only", ref, "--", BOTS_DIR + "/")
    paths = [p for p in ls.stdout.splitlines() if p.endswith((".h", ".cpp"))]
    out = {}
    for p in paths:
        r = git(repo, "show", f"{ref}:{p}")
        if r.returncode == 0:
            out[p] = r.stdout
    return out


def has_list(repo, ref):
    r = git(repo, "show", f"{ref}:{BOTMGR_CPP}")
    return r.returncode == 0 and LIST in r.stdout


def bots_had_list(repo):
    """True when a commit that touched BOT_TEARDOWN in BotMgr.cpp is an ancestor of `bots` (the list was there once)."""
    refs = ["bots"] + [r for r in git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads/slice/").stdout.split()]
    hits = set()
    for flt in (["--diff-filter=A"], []):
        for r in refs:
            hits |= set(git(repo, "log", "--format=%H", "-S", LIST, *flt, r, "--", BOTMGR_CPP).stdout.split())
        if hits:
            break
    return any(git(repo, "merge-base", "--is-ancestor", h, "bots").returncode == 0 for h in hits)


def bundle_note(root, tc):
    r = subprocess.run([str(RELEASE_SOURCE), "--repo", str(tc), "--bundle", str(root / "framework" / "bots.bundle")],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return f"release-source exit {r.returncode}: {r.stderr.strip()}"
    kv = dict(line.split("=", 1) for line in r.stdout.splitlines() if "=" in line)
    return f"bots tip {kv.get('BOTS_TIP', '?')[:10]}, bundle {kv.get('BUNDLE_SYNC', '?')}"


def plan(repo):
    """([ref], [note], [failure]) for the clone: the bots tip when it has the list."""
    refs, notes, fails = [], [], []
    if git(repo, "rev-parse", "--verify", "-q", "bots").returncode == 0:
        if has_list(repo, "bots"):
            refs.append("bots")
        elif bots_had_list(repo):
            fails.append("bots: the tip has no BOT_TEARDOWN in BotMgr.cpp but the list was there once - a removal")
        else:
            notes.append("bots tip predates the teardown list (BOT_TEARDOWN): nothing to check")
    else:
        notes.append("no `bots` branch in the clone")
    return refs, notes, fails


# ---------------------------------------------------------------------------------------------- fixtures

FIX_H = '''#pragma once
#include <map>
class BotFooMgr
{
public:
    void StopBot(ObjectGuid guid);
    std::size_t CountBotState(ObjectGuid guid, std::size_t& kept) const;
    void ClearNav(ObjectGuid guid) { _nav.erase(guid); }
    struct Walk { std::map<ObjectGuid, uint32> Seen;   // bot-state: owner Walk
    };
private:
    std::map<ObjectGuid, uint32> _nextMs;   // bot-state: teardown BotFooMgr::StopBot
    // bot-state: teardown BotFooMgr::StopBot
    std::unordered_map<std::pair<ObjectGuid, uint32>, uint8> _pairs;
    mutable std::map<ObjectGuid, uint8> _viaHelper;   // bot-state: teardown BotFooMgr::StopBot
    std::set<ObjectGuid> _nav;   // bot-state: teardown BotFooMgr::ClearNav
    std::map<ObjectGuid, uint32> _locked;   // bot-state: lock _mutex
    std::map<ObjectGuid, uint32> _world;   // bot-state: lock world-thread
    std::map<ObjectGuid, uint32> _roster;   // bot-state: kept _mutex the persisted roster, adopted at the next login
    std::set<ObjectGuid> _held;   // bot-state: kept world-thread a hold released by the finder
    std::map<uint32, uint32> _byId;
    mutable std::mutex _mutex;
};
'''
FIX_CPP = '''#include "BotFooMgr.h"
void BotFooMgr::StopBot(ObjectGuid guid)
{
    _nextMs.erase(guid);
    _pairs.clear();
    ClearVia(guid);
}
void BotFooMgr::ClearVia(ObjectGuid guid) { _viaHelper.erase(guid); }
std::size_t BotFooMgr::CountBotState(ObjectGuid guid, std::size_t& kept) const
{
    kept = _roster.count(guid) + _held.count(guid);
    return _nextMs.count(guid) + _pairs.count(guid) + _viaHelper.count(guid) + _nav.count(guid);
}
'''
FIX_MGR = '''namespace
{
    BotTeardownEntry const BOT_TEARDOWN[] =
    {
        { "Foo",
            [](BotTeardownContext const& ctx) { sBotFooMgr->StopBot(ctx.Guid); },
            [](ObjectGuid guid, std::size_t& kept) { return sBotFooMgr->CountBotState(guid, kept); } },
    };
}
void BotMgr::LogoutBot(ObjectGuid guid)
{
    for (BotTeardownEntry const& entry : BOT_TEARDOWN)
        entry.Stop(ctx);
}
'''
FIX_H = FIX_H.replace("ClearNav(ObjectGuid guid) { _nav.erase(guid); }", "ClearNav(ObjectGuid guid);")
FIX_CPP += "void BotFooMgr::ClearNav(ObjectGuid guid) { _nav.erase(guid); }\n"
FIX_CPP = FIX_CPP.replace("    ClearVia(guid);\n", "    ClearVia(guid);\n    ClearNav(guid);\n")
FIX_H = FIX_H.replace("void StopBot(ObjectGuid guid);", "void StopBot(ObjectGuid guid);\n    void ClearVia(ObjectGuid guid);")
HP, CP, MP = f"{BOTS_DIR}/BotFooMgr.h", f"{BOTS_DIR}/BotFooMgr.cpp", BOTMGR_CPP
FIX_FILES = {HP: FIX_H, CP: FIX_CPP, MP: FIX_MGR}


def mutate(path, old, new):
    files = dict(FIX_FILES)
    assert old in files[path], old
    files[path] = files[path].replace(old, new)
    return files


def fixtures():
    """(name, files, substring every expected finding set must contain; None = clean)."""
    return [
        ("a clean tree passes", FIX_FILES, None),
        ("an untagged guid-keyed set fails", mutate(HP, "   // bot-state: kept world-thread a hold released by the finder", ""),
         "_held: guid-keyed container without"),
        ("an untagged pair-keyed map fails", mutate(HP, "    // bot-state: teardown BotFooMgr::StopBot\n", ""),
         "_pairs: guid-keyed container without"),
        ("a malformed tag fails", mutate(HP, "teardown BotFooMgr::StopBot\n    std::unordered", "teardown StopBot\n    std::unordered"),
         "_pairs: malformed tag"),
        ("an unknown tag kind fails", mutate(HP, "lock world-thread", "guarded world-thread"), "_world: malformed tag"),
        ("a teardown function not reached from the list fails", mutate(MP, "sBotFooMgr->StopBot(ctx.Guid);", "(void)ctx;"),
         "not reached from BOT_TEARDOWN"),
        ("a teardown function that does not name the member fails", mutate(CP, "    _nextMs.erase(guid);\n", ""),
         "_nextMs: teardown BotFooMgr::StopBot: neither it nor"),
        ("a lock on a non-mutex member fails", mutate(HP, "lock _mutex", "lock _nextMs"), "_locked: lock _nextMs: no mutex member"),
        ("a kept on a missing mutex fails", mutate(HP, "kept _mutex", "kept _gone"), "_roster: kept _gone: no mutex member"),
        ("a kept without reason words fails", mutate(HP, "kept world-thread a hold released by the finder", "kept world-thread"),
         "_held: malformed tag: kept has no reason words"),
        ("an owner without its type fails", mutate(HP, "owner Walk", "owner Stroll"), "Seen: owner Stroll: no struct/class Stroll"),
        ("an owner with a note passes", mutate(HP, "owner Walk", "owner Walk - boss -> last seen"), None),
        ("an owner with words but no dash fails", mutate(HP, "owner Walk", "owner Walk boss"),
         "Seen: malformed tag: owner wants"),
        ("a teardown member missing from CountBotState fails", mutate(CP, "_nextMs.count(guid) + ", ""),
         "_nextMs: not named in BotFooMgr::CountBotState"),
        ("a kept member missing from CountBotState fails", mutate(CP, "kept = _roster.count(guid) + _held.count(guid);", "kept = _held.count(guid);"),
         "_roster: not named in BotFooMgr::CountBotState"),
        ("a tag on no declaration fails", mutate(HP, "    mutable std::mutex _mutex;", "    // bot-state: owner Walk\n\n    mutable std::mutex _mutex;"),
         "bot-state tag attached to no member"),
        ("a missing BOT_TEARDOWN fails", mutate(MP, "BOT_TEARDOWN[] =", "TEARDOWN_LIST[] ="), "BOT_TEARDOWN is missing from BotMgr.cpp"),
    ]


def fixture_repo(tmp):
    """The ref policy through plan(): bots without the list (predates), then with it, then a removal."""
    tc = Path(tmp, "tc")
    tc.mkdir()
    env = ["-c", "user.email=t@t", "-c", "user.name=t"]

    def g(*a):
        subprocess.run(["git", "-C", str(tc), *env, *a], check=True, capture_output=True)

    def write(files):
        for p, t in files.items():
            Path(tc, p).parent.mkdir(parents=True, exist_ok=True)
            Path(tc, p).write_text(t)

    plain = {p: t for p, t in FIX_FILES.items()}
    plain[MP] = FIX_MGR.replace("BOT_TEARDOWN", "OLD_LIST")
    g("init", "-q", "-b", "bots")
    write(plain)
    g("add", "-A")
    g("commit", "-qm", "base")
    g("checkout", "-qb", "slice/new")
    write(FIX_FILES)
    g("commit", "-qam", "list")
    g("checkout", "-qb", "slice/old", "bots")
    g("checkout", "-q", "bots")
    before = plan(tc)
    g("merge", "-q", "--ff-only", "slice/new")
    landed = plan(tc)
    write(plain)
    g("commit", "-qam", "remove the list")
    removed = plan(tc)
    return before, landed, removed


def run_fixtures(report):
    for name, files, want in fixtures():
        found = check_tree(files)
        lines = [f"{p}:{ln} {m}: {why}" for p, ln, m, why in found]
        ok = (not found) if want is None else any(want in line for line in lines)
        report(ok, f"fixture: {name}" + (f" ({lines[0] if lines else 'no finding'})" if not ok else ""))
    with tempfile.TemporaryDirectory(prefix="bot-state-teardown.") as tmp:
        before, landed, removed = fixture_repo(tmp)
    report(before[0] == [] and "predates" in " ".join(before[1]) and not before[2],
           f"fixture repo: bots without the list checks nothing (slices are not swept), with one note {before}")
    report(landed[0][:1] == ["bots"] and not landed[2], f"fixture repo: bots with the list is checked {landed}")
    report(bool(removed[2]) and "bots" not in removed[0], f"fixture repo: a tip that lost the list fails {removed}")


# ---------------------------------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fixtures", action="store_true", help="fixtures only (hermetic)")
    ap.add_argument("--ref", help="check one ref of the trinitycore clone")
    args = ap.parse_args()
    fails = 0

    def report(ok, line):
        nonlocal fails
        fails += not ok
        print(("PASS  " if ok else "FAIL  ") + line)

    tc = ROOT / "trinitycore"
    if args.ref:
        if git(tc, "rev-parse", "--verify", "-q", args.ref).returncode != 0:
            print(f"bot-state-teardown: no ref '{args.ref}' in {tc}", file=sys.stderr)
            return 2
        refs, notes, plan_fails = [args.ref], [], []
    else:
        run_fixtures(report)
        if args.fixtures or git(tc, "rev-parse", "--git-dir").returncode != 0:
            why = "--fixtures" if args.fixtures else f"no trinitycore clone under {ROOT}"
            print(f"NOTE  {why}: only the fixtures ran")
            refs, notes, plan_fails = [], [], []
        else:
            refs, notes, plan_fails = plan(tc)
            print(f"NOTE  {bundle_note(ROOT, tc)}")
    for note in notes:
        print(f"NOTE  {note}")
    for why in plan_fails:
        report(False, why)
    for ref in refs:
        findings = check_tree(read_tree(tc, ref))
        for path, line, member, why in findings:
            print(f"{path}:{line} {member}: {why}")
        report(not findings, f"trinitycore {ref}: {len(findings)} finding(s)")
    print(f"bot-state-teardown: {'FAIL' if fails else 'ok'} ({fails} failing)")
    return 1 if fails else 0


if __name__ == "__main__":
    os.environ.pop("GIT_DIR", None)
    sys.exit(main())
