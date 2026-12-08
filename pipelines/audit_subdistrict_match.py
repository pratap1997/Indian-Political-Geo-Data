"""Do the sub-districts the orders name actually exist in the layer we hold?

in-subdistrict-soi was ingested because the delimitation orders write their
extents in this tier more than any other. That is a fact about the orders. It
says nothing about whether the particular tahsils they name can be found in
the layer, and "the tier is reachable" is worth exactly as much as the answer
to that question.

So this reads every assembly extent, pulls out each name that is followed by
a tier word -- tahsil, tehsil, taluk, taluka, mandal, subdivision -- and asks
whether the layer holds a sub-district of that name in that state. It reports
the share found, per state and per edition, and the names most often missed,
because the misses have causes worth separating:

  reorganisation  an extent of 1961 names a tahsil of undivided Uttar Pradesh
                  that now sits in Uttarakhand. Handled: the successor states
                  of the 2000 splits are searched together with the parent.
  convention      "Sadar tahsil" is the headquarters tahsil of whichever
                  district the sentence is about, and the layer records it
                  under the district's name instead. Counted separately
                  rather than silently forgiven.
  coverage        the layer holds 4,716 sub-districts against the Local
                  Government Directory's 7,112, and the shortfall is not
                  evenly spread. This is the dominant cause in some states.
  spelling        OCR damage and transliteration. Not separated here; it
                  sits inside the residue and inflates it.

A name found is not a boundary verified. This measures the key, not the
geometry.
"""

from __future__ import annotations

import collections
import json
import re
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
LAYER = ROOT / "boundaries" / "in" / "in_subdistrict_soi.parquet"
SCHEMA = ROOT / "schema" / "v0"
OUT = ROOT / "docs" / "subdistrict_name_match.json"

EDITIONS = ["1961", "1967", "1976", "2008"]

# A state's extent may name a unit that is now in its successor. The 2000
# reorganisations are the ones that matter for these editions; Telangana's
# 2014 split falls after the last of them and is handled by pooling too,
# because the 2008 order predates it.
SUCCESSORS = {
    "UP": ["UP", "UK"],                          # 2000
    "BR": ["BR", "JH"],                          # 2000
    "MP": ["MP", "CT"],                          # 2000
    "AP": ["AP", "TG"],                          # 2014, after the 2008 order
    # Assam of 1961 is Assam, Meghalaya, Mizoram, Nagaland and Arunachal
    # Pradesh. Leaving these out reported Assam as 0% found, which said
    # nothing about Assam and everything about the omission.
    "AS": ["AS", "ML", "MZ", "NL", "AR"],
    # Punjab before the 1966 reorganisation is Punjab, Haryana, Himachal
    # Pradesh and Chandigarh.
    "PB": ["PB", "HR", "HP", "CH"],
}

TIER_WORD = r"(?:tahsils?|tehsils?|taluks?|talukas?|mandals?|circles?|sub-?divisions?)"
# Both word orders. Rajasthan and Jammu and Kashmir write "Tehsil Sadulshahar"
# and most other states write "Sadulshahar tehsil"; a first version of this
# audit matched only the second and reported Rajasthan as 0% found, which was
# a fact about the regular expression and not about Rajasthan.
NAME_THEN_TIER = re.compile(r"([A-Za-z][A-Za-z.'\-\s]{2,28}?)\s+" + TIER_WORD, re.I)
TIER_THEN_NAME = re.compile(TIER_WORD + r"\s+([A-Za-z][A-Za-z.'\-]{2,28})", re.I)

# The layer names Assam's units "Agomoni Circle" where the order says
# "Agomoni", so a trailing tier word is stripped from the layer side before
# comparing. Doing it only on the layer side is deliberate: the order's words
# are evidence and are left alone.
TRAILING_TIER = re.compile(TIER_WORD + r"$", re.I)

# The headquarters tahsil. The orders call it Sadar; the layer calls it after
# its district. Neither is wrong and a name match cannot bridge them.
CONVENTIONAL = {"sadar", "sadr"}

SHORTEST_NAME = 3

# A tier word is never a unit name. Without this the two-word-order
# patterns catch each other's tier word and count it as a hit.
TIER_WORDS_FOLDED = {
    "tahsil", "tahsils", "tehsil", "tehsils", "taluk", "taluks",
    "taluka", "talukas", "mandal", "mandals", "circle", "circles",
    "subdivision", "subdivisions",
}

# Sentence words the reverse order picks up: "Tehsil Ganganagar and ..." puts
# "and" where a name should be. Measured rather than guessed - these are the
# tokens the audit itself reported as commonest misses on its second run.
# Directional words are deliberately NOT here: "Tehsil West Tripura" is a real
# name and dropping it would trade one error for another.
STOPWORDS = {
    "and", "or", "of", "in", "on", "the", "excluding", "including", "except",
    "specified", "nos", "no", "all", "part", "parts", "partly", "area",
    "areas", "comprising", "consisting", "with", "other", "within", "said",
    "above", "below", "is", "are", "as", "by", "from", "for", "to", "viz",
    "namely", "whole", "entire", "both", "any", "each", "also", "plus",
}


def accept(candidate: str) -> bool:
    """A candidate is a unit name only if it is not a tier word or filler."""
    return (
        len(candidate) >= SHORTEST_NAME
        and candidate not in TIER_WORDS_FOLDED
        and candidate not in STOPWORDS
    )


def fold(value: str) -> str:
    return re.sub(r"[^a-z]", "", str(value or "").lower())


def held_by_state() -> dict[str, set[str]]:
    if not LAYER.exists():
        raise SystemExit(
            "boundaries/in/in_subdistrict_soi.parquet is missing; run "
            "python -m pipelines.ingest_soi_subdistricts --fetch"
        )
    rows = pq.read_table(LAYER, columns=["state_code", "name_en"]).to_pylist()
    out: dict[str, set[str]] = collections.defaultdict(set)
    for row in rows:
        name = fold(row["name_en"])
        if not name or name == "unnamed":
            continue
        out[row["state_code"]].add(name)
        bare = TRAILING_TIER.sub("", name)
        if len(bare) >= SHORTEST_NAME:
            out[row["state_code"]].add(bare)
    return out


def names_in(extent: str) -> list[str]:
    """Every name an extent attaches a tier word to, folded for comparison."""
    found = []
    text = extent or ""
    for match in NAME_THEN_TIER.finditer(text):
        # The word immediately before the tier word is the name; anything
        # earlier belongs to the sentence, not to the unit.
        candidate = fold(match.group(1).split()[-1])
        if accept(candidate):
            found.append(candidate)
    for match in TIER_THEN_NAME.finditer(text):
        candidate = fold(match.group(1).split()[0])
        if accept(candidate):
            found.append(candidate)
    return found


def audit() -> dict[str, Any]:
    held = held_by_state()
    per_edition: dict[str, Any] = {}
    overall_found = overall_total = 0

    for edition in EDITIONS:
        path = SCHEMA / f"ac_{edition}_order_register.json"
        if not path.exists():
            continue
        register = (json.loads(path.read_text(encoding="utf-8")).get("register") or {})
        states: dict[str, Any] = {}
        for state, seats in sorted(register.items()):
            pool: set[str] = set()
            for code in SUCCESSORS.get(state, [state]):
                pool |= held.get(code, set())
            if not pool:
                continue
            found = missing = conventional = 0
            misses: collections.Counter = collections.Counter()
            for seat in seats:
                for name in names_in(seat.get("extent") or ""):
                    if name in CONVENTIONAL:
                        conventional += 1
                        continue
                    if name in pool:
                        found += 1
                    else:
                        missing += 1
                        misses[name] += 1
            total = found + missing
            if not total:
                continue
            overall_found += found
            overall_total += total
            states[state] = {
                "seats": len(seats),
                "mentions": total,
                "found": found,
                "missing": missing,
                "share_found": round(found / total, 3),
                "headquarters_tahsil_mentions": conventional,
                "sub_districts_held_for_this_state": sum(
                    len(held.get(code, set())) for code in SUCCESSORS.get(state, [state])
                ),
                "commonest_misses": [n for n, _ in misses.most_common(8)],
            }
        if states:
            per_edition[edition] = {
                "states": states,
                "share_found": round(
                    sum(s["found"] for s in states.values())
                    / sum(s["mentions"] for s in states.values()),
                    3,
                ),
            }

    return {
        "reference": "Do the sub-districts the delimitation orders name exist in in-subdistrict-soi?",
        "generated_by": "pipelines/audit_subdistrict_match.py",
        "what_this_measures": (
            "Every name an assembly extent attaches a tier word to, checked "
            "against the sub-district layer for that state. It measures the "
            "KEY, not the geometry: a name found is not a boundary verified."
        ),
        "why_it_was_needed": (
            "The layer was ingested because the orders write their extents in "
            "this tier. That is a fact about the orders and says nothing about "
            "whether the tahsils they name can be found."
        ),
        "the_causes_of_a_miss": {
            "reorganisation": "handled: successor states are searched with the parent",
            "convention": "Sadar is the headquarters tahsil; the layer names it "
                          "after its district. Counted apart, never forgiven silently.",
            "coverage": "4,716 sub-districts held against the Directory's 7,112",
            "spelling": "OCR damage and transliteration, not separated, inside the residue",
        },
        "mentions_checked": overall_total,
        "found": overall_found,
        "share_found": round(overall_found / overall_total, 3) if overall_total else None,
        "the_finding": (
            "Just under half of the sub-districts these orders name can be "
            "found in the layer by name. The figure is a poor summary: it runs "
            "from 0% to 100% by state and edition. Uttar Pradesh, the state "
            "the layer was most wanted for, reaches about 70%. Meghalaya "
            "reaches 0% because the Survey of India maps 11 units there and "
            "names them like districts, while the order names villages and "
            "dolloiships. Assam's 1961 extents reach 0% because the scan is "
            "too damaged to yield names at all, which is a fact about that "
            "parse and not about the layer. The tier is reachable in the sense "
            "that the orders name it and a layer of it exists; it is not "
            "reachable in the sense that would let a constituency be drawn."
        ),
        "what_would_raise_it": (
            "Coverage first: 4,716 held against the Directory's 7,112. Then a "
            "name-similarity pass instead of exact matching, which would catch "
            "transliteration and OCR damage; this audit deliberately matches "
            "exactly, so its number is a floor and not an estimate."
        ),
        "editions": per_edition,
    }


def main() -> int:
    report = audit()
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{report['mentions_checked']:,} tier mentions checked, "
          f"{report['share_found']:.1%} found")
    for edition, block in report["editions"].items():
        worst = sorted(block["states"].items(), key=lambda kv: kv[1]["share_found"])[:3]
        print(f"  {edition}: {block['share_found']:.1%} overall; weakest "
              + ", ".join(f"{s} {b['share_found']:.0%}" for s, b in worst))
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
