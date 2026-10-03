#!/usr/bin/env bash
# tdb-port selftest - the part that needs no database.
#
# The tool is mostly SQL sent to a live mine, so its real proof is
#   tools/tdb-port/tdb-port verify --map 2444      (diffs against the pilot's frozen tables)
# which needs the mine.  This harness covers the pure half and runs everywhere:
#   * dump reshaping (mysqldump's one-line extended inserts -> the repo's 3-line statements + renames)
#   * NULL/quote handling in the TSV -> SQL loader
#   * the header's guid-block arithmetic (the exact-range DELETE must cover the block, no off-by-one)
#   * every normalisation/check template formatting without a KeyError
#   * `plan`/`emit`/`mine` wiring: --help exits 0 and an unknown verb fails
#
# With TDB_PORT_SELFTEST_MINE=1 it also runs the integration `verify --map 2444` (mine required).
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
tool="$here/../tdb-port"
fails=0
check() { # check <label> <expr...>
  local label="$1"; shift
  if "$@" >/dev/null 2>&1; then echo "PASS $label"; else echo "FAIL $label"; fails=$((fails + 1)); fi
}

check "--help exits 0" "$tool" --help
check "unknown verb fails" bash -c "! '$tool' frobnicate 2>/dev/null"

python3 - "$tool" <<'PY' || fails=$((fails + 1))
import importlib.machinery, importlib.util, sys

path = sys.argv[1]
loader = importlib.machinery.SourceFileLoader("tdb_port", path)
spec = importlib.util.spec_from_loader("tdb_port", loader)
tp = importlib.util.module_from_spec(spec)
loader.exec_module(tp)

failures = []


def eq(label, got, want):
    if got != want:
        failures.append(f"{label}: got {got!r}, want {want!r}")


# 1. dump reshaping: one mysqldump line -> the 3-line statement, table renamed
groups = tp.split_dump(
    "INSERT INTO `_port_c` (`guid`,`id`) VALUES (1,2),(3,4);\n"
    "-- comment\n"
    "INSERT INTO `_port_a` (`guid`) VALUES (9);\n",
    {"_port_c": "creature", "_port_a": "creature_addon"})
eq("split_dump creature", groups["creature"],
   ["INSERT INTO `creature`", "(`guid`,`id`)", "VALUES (1,2),(3,4);"])
eq("split_dump addon", groups["creature_addon"],
   ["INSERT INTO `creature_addon`", "(`guid`)", "VALUES (9);"])
eq("split_dump ignores non-inserts", tp.split_dump("DELETE FROM x;\n"), {})

# 2. TSV -> SQL field quoting
eq("tsv int", tp.quote_tsv_field("42"), "'42'")
eq("tsv NULL token", tp.quote_tsv_field("NULL"), "NULL")
eq("tsv backslash-N", tp.quote_tsv_field("\\N"), "NULL")
eq("tsv quote escape", tp.quote_tsv_field("a'b"), "'a''b'")
eq("tsv backslash escape", tp.quote_tsv_field("a\\b"), "'a\\\\b'")

# 3. the header's DELETE must cover exactly [base, base + rows - 1]
class _Fake:
    container = "x"
p = object.__new__(tp.Port)
p.mine = p.live = None
p.map = 2601
p.base = 99_037_264
p.report = {"map": 2601, "rows_ported": 11_888, "addon_rows": 66,
            "rows_base": 12_132, "drop_no_template": 96, "drop_origin": 0,
            "drop_live_overlap": 0, "drop_intra_dup": 148, "normalised": {}}
head = p.header("Khaz Algar")
eq("header creature delete",
   [l for l in head.split("\n") if l.startswith("DELETE FROM `creature`")],
   [f"DELETE FROM `creature` WHERE `guid` BETWEEN {p.base} AND {p.base + 11_888 - 1};"])
eq("header addon delete",
   [l for l in head.split("\n") if l.startswith("DELETE FROM `creature_addon`")],
   [f"DELETE FROM `creature_addon` WHERE `guid` BETWEEN {p.base} AND {p.base + 11_888 - 1};"])
eq("header states the block", [l for l in head.split("\n") if "Guid block:" in l] != [], True)

# 4. every template formats (a missing format key is a runtime failure on emit)
consts = dict(uf_allowed=tp.UNIT_FLAG_ALLOWED, uf2_allowed=tp.UNIT_FLAG2_ALLOWED,
              immunity=tp.IMMUNITY_FLAGS, feign=tp.FEIGN_DEATH, entry_max=tp.ENTRY_MAX,
              base=1, last=2)
for label, pred, upd in tp.NORMALISATIONS:
    pred.format(**consts); upd.format(**consts)
for label, pred, _ in tp.CHECKS:
    if pred:
        pred.format(**consts)
tp.PLAN_SQL.format(map=1, mine_guid_min=1, entry_max=1, base=1)

# 5. the constants that came from the engine headers stay pinned to them
eq("entry fits 23 bits", tp.ENTRY_MAX, 0x7FFFFF)
eq("custom guid space", tp.CUSTOM_GUID_MIN, 99_000_000)

if failures:
    for f in failures:
        print("FAIL " + f)
    sys.exit(1)
print(f"PASS pure helpers ({len(failures)} failures)")
PY

if [ "${TDB_PORT_SELFTEST_MINE:-}" = "1" ]; then
  check "verify --map 2444 against the pilot" "$tool" verify --map 2444
fi

echo
if [ "$fails" -eq 0 ]; then echo "selftest: OK"; else echo "selftest: $fails failure(s)"; fi
exit "$fails"
