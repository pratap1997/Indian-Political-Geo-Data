"""Why there is no constituency map before 2008, measured rather than asserted.

Every delimitation register in this archive carries the same line under
geometry: "the extents have not been resolved to units". That sentence reads
like undone work. This pipeline tests whether it is undone or BLOCKED, by
reading all 12,727 extent descriptions in the 1951, 1961, 1967, 1976 and 2008
orders and asking, of each constituency, one question: what is the finest kind
of area its extent names, and does this archive hold any boundary for that kind
of area, at any date?

THE ANSWER IS THAT IT IS BLOCKED. Between 71 and 91 per cent of assembly
constituencies in every edition are defined, in whole or in part, by REVENUE
MICRO-UNITS - the lekhpal circle, the patwari circle, the revenue inspector
circle, the kanungo circle, the pargana, the firka, the gram panchayat, the
police station, the town area - and no boundary geometry exists for any of them
in this archive, nor in any open dataset this project has found, at any vintage.
Between 5 and 16 per cent are defined purely as whole sub-districts, which is
the only description a village dissolve could even approximate, and even that
would be an anachronism: 2011 village footprints standing in for a historical
tahsil. Of all 14,603 constituencies read, 484 could be drawn with nothing
approximated, and every one of them is parliamentary - 482 from the 2008
assembly map this archive already holds, and 2 from West Bengal's 1951
districts. No assembly map of any edition is exactly reachable at all.

WORSE, MANY OF THE MICRO-UNITS ARE NUMBERS. Uttar Pradesh does not name the
lekhpal circles it includes; it numbers them, and the numbers mean nothing
without the revenue department's own register for that decade: "Mah pargana
(excluding L. Cs. 21-Rethuwa, 22-Ranipur, 23-Masarhi ...) in Handia tahsil".
Madhya Pradesh, Maharashtra and Himachal Pradesh do the same with patwari
circles inside revenue inspector circles. A name can be matched against a
gazetteer one day. A bare circle number inside a 1976 pargana cannot be matched
against anything that is not that department's paper.

SO THE GAP IS NOT CLOSABLE FROM THE LEGAL TEXT, and this pipeline exists to
record that as a measurement instead of an opinion, so that the next person to
reach for it - including a later version of this project - can see the number
before spending a week on the attempt. What would close it is boundary data for
revenue circles, decade by decade, which is a different kind of source
altogether. The one such source this archive indexes, boundaries.in's pre-2008
assembly maps for Uttar Pradesh, is recorded with licence "Unconfirmed" and
redistributable false: that route is blocked on permission, not on technique.

WHAT THE HOUSES DO DIFFERENTLY. Parliamentary constituencies are not described
by area at all from 1961 onward. They are described as LISTS OF ASSEMBLY
CONSTITUENCIES - "1-Sirpur, 5-Asifabad (ST), 6-Khanapur (ST) ..." - so a
parliamentary map is an exact dissolve of the assembly map of the same edition,
with nothing approximated and nothing to match by name. That is recorded here as
composed_of_acs, and it means the parliamentary gap of 1961, 1967 and 1976 is
exactly one input away: the assembly geometry of those editions, which is the
thing that is blocked. 1951 is the exception that proves how little help the
coarse cases are: its parliamentary extents are the only ones in the archive
written in whole districts, a kind of area this archive does hold at the right
vintage - and only 2 of West Bengal's 26 use nothing finer.

REACHABLE IS AN UPPER BOUND, NOT AN ESTIMATE. These extents are OCR off damaged
scans, and the damage falls on exactly the words this audit keys on: "Polioe
Stations", "sud-division", "RiC", "municipnlity", "Hub-diviuion". A micro-unit
word mangled past recognition makes its constituency look reachable when it is
not. The vocabulary below is therefore written loosely, to catch the damaged
spellings as well as the clean ones, and every count of reachable constituencies
in the report is labelled as a ceiling. An extent with no recognised unit word at
all is counted as unclassified rather than reachable, for the same reason: not
understanding a description is not evidence that it is simple.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "schema" / "v0"
REPORT = ROOT / "docs" / "extent_resolvability_report.json"

# The editions, in order, with the register each house was parsed into. 1951 is
# the gazette register rather than the compilation one: the compilation's copy
# was refused, and the gazette register is what this archive publishes.
EDITIONS: list[dict[str, Any]] = [
    {"edition": "1951", "ac": "ac_1951_gazette_register.json",
     "pc": "pc_1951_gazette_register.json"},
    {"edition": "1961", "ac": "ac_1961_order_register.json",
     "pc": "pc_1961_order_register.json"},
    {"edition": "1967", "ac": "ac_1967_order_register.json",
     "pc": "pc_1967_order_register.json"},
    {"edition": "1976", "ac": "ac_1976_order_register.json",
     "pc": "pc_1976_order_register.json"},
    {"edition": "2008", "ac": "ac_2008_order_register.json",
     "pc": "pc_2008_order_register.json"},
]

# Which editions of constituency geometry this archive actually holds, so that
# "reachable" is answered against the holdings and not against a hope. Checked
# against the manifests by the test suite rather than trusted here.
GEOMETRY_HELD = {("ac", "2008"), ("pc", "2008"), ("pc", "2024"), ("ac", "2022")}

# District geometry IS held, decade by decade - the only tier in this table
# that is. See boundaries/in/manifest.yaml. But a decadal series does not line
# up with the delimitation years, and districts split between censuses, so an
# order's whole-district extent is only EXACTLY drawable when a district layer
# carries that order's own year. Otherwise the nearest preceding layer draws it
# approximately, and which layer is chosen changes the answer: this records the
# choice rather than burying it.
DISTRICT_EDITIONS = {"1941", "1951", "1961", "1971", "1981", "1991",
                     "2001", "2011"}


def nearest_district_layer(edition: str) -> str:
    """The district layer that would draw a whole-district extent of this order."""
    held = sorted(DISTRICT_EDITIONS)
    at_or_before = [year for year in held if year <= edition]
    return at_or_before[-1] if at_or_before else held[0]

# The tiers of area an extent can name, finest last. A constituency can only be
# drawn if geometry exists for the FINEST tier its extent names, because the
# finer tiers are what the coarse ones are cut by.
TIER_ORDER = ["district", "subdistrict", "block", "village", "micro"]

# What each tier would be drawn from, if it could be.
TIER_SOURCE = {
    "district": "in-district-{edition} district geometry, at the right vintage",
    "subdistrict": "a dissolve of 2011 Survey of India villages grouped by "
                   "lgd_subdistrict_code, which is an anachronism: 2011 "
                   "footprints standing in for a historical tahsil",
    "block": "a dissolve of 2011 Survey of India villages grouped by "
             "block_name, the same anachronism one tier finer",
    "village": "2011 Survey of India village polygons matched by name",
    "micro": "nothing in this archive, and nothing open this project has found",
}

TIERS = {
    "district": r"districts?",
    "subdistrict": (r"taluks?|taluqs?|tahsils?|tehsils?|mandals?"
                    r"|sub-?districts?"),
    "block": r"blocks?|development\s+blocks?",
    "village": r"villages?",
}

# The revenue micro-units, written loosely because the scans are damaged. Each
# entry is an abbreviation or word that appears in the orders, with what it
# stands for, because none of these is guessable from the letters alone:
#
#   L.C.  lekhpal circle        (Uttar Pradesh, numbered)
#   P.C.  patwari circle        (Madhya Pradesh, Maharashtra, Himachal, numbered)
#   R.I.C revenue inspector circle
#   K.C.  kanungo circle        (Himachal Pradesh)
#   G.P.  gram panchayat        (Bihar, Orissa, named)
#   T.A.  town area             (Uttar Pradesh)
#   pargana, firka, gram, grama, anchal, mouza - revenue divisions below tahsil
#
# "circle" is here and not in TIERS because every circle in these orders is a
# revenue circle of one of the above kinds, never a mapped unit.
#
# Several of these are written to tolerate the OCR rather than the printing,
# because the loose spelling is what the scans actually hold and a word this
# audit fails to recognise inflates the reachable count - the one direction of
# error that matters here. Three cases earned their looseness by being missed:
#
#   stations?       for "Polioe Stations", where police is unrecoverable but
#                   station is not, and no station in these orders is a mapped
#                   unit of any kind
#   div[a-z]{1,4}on for "sub-division", "Hub-diviuion", "sub-diviaion"
#   municip         for "municipnlity", which "municipal" does not match
MICRO_WORDS = [
    r"L\.?\s?C\.?s?\b", r"P\.?\s?C\.?s?\b", r"G\.?\s?P\.?s?\b",
    r"R\.?\s?I\.?\s?C\b", r"K\.?\s?C\b", r"T\.?\s?A\.?\b",
    r"pargana", r"firka", r"grams?\b", r"grama", r"anchal", r"mouza",
    r"panchayat", r"stations?\b", r"thanas?\b", r"wards?\b",
    r"municip", r"cantonment", r"notified\s+area", r"circles?\b",
    r"corporations?\b", r"revenue\s+\w+", r"patwar", r"kanungo",
    r"towns?\b", r"div[a-z]{1,4}ons?\b",
]
MICRO = re.compile(r"(?:" + "|".join(MICRO_WORDS) + r")", re.I)

# An extent that subtracts something needs geometry for the thing subtracted,
# so an exclusion can only ever make a constituency harder to draw.
EXCLUSION = re.compile(r"exclud|except\b|other\s+than\b|\bpart\b|save\b", re.I)

# A cross-reference to an appendix item defers the real description elsewhere,
# and in several orders that appendix is a running list of village names the
# table never repeats.
DEFERRED = re.compile(r"\bitems?\b|\bappendix\b|\bschedule\b|\bspecified\b",
                      re.I)

# A parliamentary extent that is a list of assembly constituencies: "1-Sirpur",
# "(63) Narasapur", "5~Narasannapeta", and - the 2008 order's own style, which
# this pattern first missed and which cost 180 constituencies - "4. Premnagar,
# 5. Bhatgaon". Two or more such references, because one alone is more likely a
# stray number in prose than a list.
# The name may open with initials - "161 C.V. Raman Nagar", "172 B.T.M. Layout"
# - so the letter after the number may be followed by a stop rather than a
# lower-case letter.
AC_REFERENCE = re.compile(r"(?:\(\s*\d{1,3}\s*\)"
                          r"|\b\d{1,3}\s*[-~.–—])"
                          r"\s*[A-Z][a-z.]")

# Karnataka and Madhya Pradesh print the same list with no separator at all:
# "160 Sarvagnanagar, 161 C.V. Raman Nagar (SC), 162 Shivajinagar". A bare
# number before a name is a weaker signal than a punctuated one - "Wards 6 and
# 8" would match it - so this form is required three times over, not twice.
AC_REFERENCE_BARE = re.compile(r"\b\d{1,3}\s+[A-Z][a-z.]")

# A handful of parliamentary constituencies are the whole state, which this
# archive does hold, at every vintage, in states.json and the state layers.
WHOLE_STATE = re.compile(r"entire\s+(?:area|state)|whole\s+of\s+the\s+state"
                         r"|the\s+entire\s+union\s+territory", re.I)

TIER_PATTERNS = {name: re.compile(r"\b(?:" + pattern + r")\b", re.I)
                 for name, pattern in TIERS.items()}


def unit_tiers(extent: str) -> list[str]:
    """Every tier of area this extent names, coarsest first."""
    found = [name for name, pattern in TIER_PATTERNS.items()
             if pattern.search(extent)]
    if MICRO.search(extent):
        found.append("micro")
    return [tier for tier in TIER_ORDER if tier in found]


def finest_tier(tiers: list[str]) -> str | None:
    """The tier that decides whether the constituency can be drawn."""
    for tier in reversed(TIER_ORDER):
        if tier in tiers:
            return tier
    return None


def composed_of_acs(extent: str) -> bool:
    """True when the extent is a list of assembly constituencies, not an area.

    Two references at least. A parliamentary extent written this way needs no
    name matching and no approximation of any kind - it is an exact dissolve of
    that edition's assembly map, and so is reachable exactly when that map is.
    """
    if len(AC_REFERENCE.findall(extent)) >= 2:
        return True
    return len(AC_REFERENCE_BARE.findall(extent)) >= 3


def classify(extent: str, house: str, edition: str) -> dict[str, Any]:
    """What would be needed to draw this one constituency."""
    text = (extent or "").strip()
    if not text:
        return {"verdict": "no_extent_text", "tiers": [], "finest": None,
                "reachable": False}

    if WHOLE_STATE.search(text):
        return {"verdict": "the_whole_state", "tiers": [], "finest": None,
                "reachable": True, "exact": True,
                "needs": "the state boundary, which this archive holds"}

    if house == "pc" and composed_of_acs(text):
        reachable = ("ac", edition) in GEOMETRY_HELD
        return {"verdict": "composed_of_acs", "tiers": [], "finest": None,
                "reachable": reachable,
                "needs": f"the {edition} assembly geometry, dissolved",
                "exact": True}

    tiers = unit_tiers(text)
    finest = finest_tier(tiers)
    record: dict[str, Any] = {
        "tiers": tiers,
        "finest": finest,
        "has_exclusion": bool(EXCLUSION.search(text)),
        "defers_to_an_appendix": bool(DEFERRED.search(text)),
    }

    if finest is None:
        # Not understanding a description is not evidence that it is simple.
        record.update(verdict="unclassified", reachable=False)
        return record

    if finest == "micro":
        record.update(verdict="needs_revenue_micro_units", reachable=False)
        return record

    if finest == "district":
        layer = nearest_district_layer(edition)
        same_year = layer == edition
        record.update(verdict="whole_districts_only", reachable=True,
                      exact=same_year, drawn_from=f"in-district-{layer}")
        if not same_year:
            record["caveat"] = (
                f"the {layer} district layer standing in for {edition}; "
                "districts split between censuses")
        return record

    # Sub-district, block or village: reachable only as an anachronism, by
    # standing 2011 footprints in for a historical unit, and only ever
    # approximately. Counted separately from exact.
    record.update(verdict=f"whole_{finest}s_only", reachable=True,
                  exact=False,
                  caveat="2011 footprints standing in for a historical unit")
    return record


def rows_by_state(path: Path) -> dict[str, list[dict[str, Any]]]:
    """The constituency rows of a register, grouped by state where it groups."""
    document = json.loads(path.read_text(encoding="utf-8"))
    register = document.get("register")
    if isinstance(register, dict):
        grouped = {key: value for key, value in register.items()
                   if isinstance(value, list)}
        if grouped:
            return grouped

    collected: dict[str, list[dict[str, Any]]] = {}

    def walk(node: Any) -> None:
        if isinstance(node, list):
            if node and isinstance(node[0], dict) and "extent" in node[0]:
                for row in node:
                    state = (row.get("state_code")
                             or row.get("state_name") or "ALL")
                    collected.setdefault(state, []).append(row)
                return
            for item in node:
                walk(item)
        elif isinstance(node, dict):
            for value in node.values():
                walk(value)

    walk(document)
    return collected


def audit_register(path: Path, house: str, edition: str) -> dict[str, Any]:
    grouped = rows_by_state(path)
    states: dict[str, Any] = {}
    verdicts: Counter[str] = Counter()
    micro_vocabulary: Counter[str] = Counter()
    exclusions = deferred = reachable = exact = 0
    # The strictest count, and the honest one: reachable AND the extent neither
    # subtracts anything nor defers to an appendix, so the geometry this archive
    # holds would draw it as the order describes it, with nothing left over.
    drawable = 0
    total = 0

    for state, rows in sorted(grouped.items()):
        per_state: Counter[str] = Counter()
        state_reachable = 0
        for row in rows:
            total += 1
            verdict = classify(row.get("extent") or "", house, edition)
            verdicts[verdict["verdict"]] += 1
            per_state[verdict["verdict"]] += 1
            if verdict.get("reachable"):
                reachable += 1
                state_reachable += 1
                if verdict.get("exact"):
                    exact += 1
                if not (verdict.get("has_exclusion")
                        or verdict.get("defers_to_an_appendix")):
                    drawable += 1
            if verdict.get("has_exclusion"):
                exclusions += 1
            if verdict.get("defers_to_an_appendix"):
                deferred += 1
            for word in MICRO.findall(row.get("extent") or ""):
                micro_vocabulary[word.strip().lower()] += 1
        states[state] = {
            "constituencies": len(rows),
            "reachable_at_best": state_reachable,
            "verdicts": dict(per_state.most_common()),
        }

    return {
        "register": path.name,
        "house": house,
        "constituencies": total,
        "reachable_at_best": reachable,
        "reachable_exactly": exact,
        "drawable_as_described": drawable,
        "share_reachable_at_best": (round(reachable / total, 4)
                                    if total else None),
        "carry_an_exclusion": exclusions,
        "defer_to_an_appendix": deferred,
        "verdicts": dict(verdicts.most_common()),
        "the_micro_unit_vocabulary_actually_found": dict(
            micro_vocabulary.most_common(25)),
        "states": states,
    }


def build() -> dict[str, Any]:
    editions: dict[str, Any] = {}
    for entry in EDITIONS:
        edition = entry["edition"]
        houses: dict[str, Any] = {}
        for house in ("ac", "pc"):
            path = SCHEMA / entry[house]
            if not path.exists():
                continue
            audited = audit_register(path, house, edition)
            if audited["constituencies"]:
                houses[house] = audited
        if houses:
            editions[edition] = houses

    total = sum(house["constituencies"]
                for houses in editions.values() for house in houses.values())
    best = sum(house["reachable_at_best"]
               for houses in editions.values() for house in houses.values())
    exact = sum(house["reachable_exactly"]
                for houses in editions.values() for house in houses.values())
    drawable = sum(house["drawable_as_described"]
                   for houses in editions.values()
                   for house in houses.values())

    return {
        "reference": "What it would take to draw the constituencies of 1951 to "
                     "2008, measured from the orders' own extent descriptions",
        "generated_by": "pipelines/audit_extent_resolvability.py",
        "what_this_measures":
            "Of each constituency, the finest kind of area its extent names, "
            "and whether this archive holds any boundary for that kind of "
            "area. It does not attempt to draw anything.",
        "reachable_at_best_is_a_ceiling":
            "These extents are OCR off damaged scans and the damage falls on "
            "the very words this audit keys on - 'Polioe Stations', "
            "'sud-division', 'RiC', 'municipnlity'. A micro-unit word mangled "
            "past recognition makes its constituency look reachable when it is "
            "not, so every reachable count here is an upper bound. An extent "
            "with no recognised unit word is counted unclassified, never "
            "reachable.",
        "what_reachable_would_cost": TIER_SOURCE,
        "constituencies_read": total,
        "reachable_at_best": best,
        "reachable_exactly": exact,
        "drawable_as_described": drawable,
        "share_reachable_at_best": round(best / total, 4) if total else None,
        "the_three_counts_mean_different_things":
            "reachable_at_best counts constituencies whose finest named tier "
            "has geometry of some kind, however anachronistic, and is a "
            "ceiling. reachable_exactly counts only those needing no "
            "approximation at all: whole districts at the right vintage, whole "
            "states, and parliamentary seats dissolved from an assembly map "
            "this archive holds. drawable_as_described adds the further test "
            "that the extent subtracts nothing and defers to no appendix, so "
            "what is held would draw it as written, with nothing left over.",
        "the_finding":
            "The pre-2008 constituency geometry gap is blocked, not undone. "
            "Between 71 and 91 per cent of assembly constituencies in every "
            "edition are defined by revenue micro-units - lekhpal, patwari, "
            "revenue inspector and kanungo circles, gram panchayats, parganas, "
            "firkas, police stations - for which no boundary exists in this "
            "archive or in any open dataset this project has found, at any "
            "vintage. Many are not even named: Uttar Pradesh numbers its "
            "lekhpal circles, and a bare circle number inside a 1976 pargana "
            "cannot be matched against anything but that department's own "
            "paper of that decade.",
        "what_would_close_it":
            "Boundary data for revenue circles, decade by decade. That is a "
            "different kind of source from anything here. The nearest thing "
            "this archive indexes, boundaries.in's pre-2008 assembly maps for "
            "Uttar Pradesh (source boundaries-in-up-1976), is licence "
            "Unconfirmed and redistributable false, so it is blocked on "
            "permission rather than on technique.",
        "the_parliamentary_houses_are_one_input_away":
            "From 1961 onward a parliamentary extent is a list of assembly "
            "constituencies, not a description of area, so a parliamentary map "
            "is an exact dissolve of the assembly map of the same edition - no "
            "name matching, nothing approximated. Those editions become "
            "reachable the moment their assembly geometry is, and not before.",
        "editions": editions,
    }


def main() -> None:
    report = build()
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    print(f"Wrote {REPORT.relative_to(ROOT)}")
    print(f"{report['constituencies_read']} constituencies read; "
          f"{report['reachable_at_best']} reachable at best "
          f"({100 * (report['share_reachable_at_best'] or 0):.1f}%), "
          f"{report['reachable_exactly']} of them exactly")
    for edition, houses in report["editions"].items():
        for house, audited in houses.items():
            print(f"  {edition} {house}: {audited['constituencies']:5d} "
                  f"constituencies, {audited['reachable_at_best']:4d} "
                  f"reachable at best, "
                  f"{audited['carry_an_exclusion']:4d} carry an exclusion")


if __name__ == "__main__":
    main()
