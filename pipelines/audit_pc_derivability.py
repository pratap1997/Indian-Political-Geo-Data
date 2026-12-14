"""Why the pre-2008 parliamentary map stops at sixteen states.

From 1961 onward a parliamentary constituency is not a description of
territory. It is a list of assembly constituencies, stated by the order
itself, which means a parliamentary map ought to be a dissolve of the
assembly map and nothing more.

in-pc-pre2008 holds 338 seats in sixteen states. The other seven states the
1976 order names -- 193 seats -- are absent from that source, and the obvious
repair is to cut them out of in-ac-pre2008 using the order's own composition
lists. This measures whether that works. It does not, and the reason is worth
recording precisely, because "the source didn't have them" invites someone to
go looking for a better source when the obstacle is somewhere else entirely.

The obstacle is numbering. A 1976 assembly number means the 1976 seat only
inside a state whose numbering survived. Where a state was divided in 2000,
or its assembly resized on statehood, or its house reconstituted, the same
number in the modern layer is a different seat, and a dissolve keyed on it
would produce a parliamentary constituency made of the wrong pieces -- a map
that looks finished and is wrong, which is worse than a gap.

Writes docs/pc_1976_derivability.json, which the register reads.
"""

from __future__ import annotations

import collections
import json
import re
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = ROOT / "schema" / "v0"
AC_LAYER = ROOT / "boundaries" / "in" / "in_ac_pre2008.parquet"
OUT = ROOT / "docs" / "pc_1976_derivability.json"

# The 1976 order's Goa, Daman and Diu is today's Goa for geometry purposes;
# the layer files it under GA. Recorded so the comparison is not silently
# skipped and not silently wrong either.
LAYER_CODE = {"GDD": "GA"}

# Below this share of assembly seats agreeing on both number and name, the
# numbering has not survived in any useful sense. Not a threshold the result
# turns on -- every state here is far from the line -- but stated so the
# classification is reproducible rather than editorial.
NUMBERING_SURVIVES = 0.80


def fold(value: str) -> str:
    return re.sub(r"[^a-z]", "", str(value or "").lower())


def layer_seats() -> dict[str, dict[int, str]]:
    if not AC_LAYER.exists():
        return {}
    rows = pq.read_table(
        AC_LAYER, columns=["state_code", "seat_no", "name_en"]
    ).to_pylist()
    out: dict[str, dict[int, str]] = collections.defaultdict(dict)
    for row in rows:
        out[row["state_code"]][row["seat_no"]] = row["name_en"]
    return out


# Delhi had no Legislative Assembly between 1956 and 1993, so its
# parliamentary seats cite Metropolitan Council constituencies and the
# assembly register can never carry them. Annexure III does, and what it says
# changes the obstacle: the table is no longer missing, the units it is
# written in are the problem.
DELHI_REGISTER = "mc_1976_delhi_register.json"


def delhi_obstacle() -> tuple[str, str] | None:
    path = SCHEMA / DELHI_REGISTER
    if not path.exists():
        return None
    register = json.loads(path.read_text(encoding="utf-8"))
    vocabulary = register.get("the_vocabulary_the_extents_use") or {}
    wards = vocabulary.get("municipal ward", 0)
    charges = vocabulary.get("census charge", 0)
    blocks = vocabulary.get("census block", 0)
    return (
        "extents_name_units_nothing_open_maps",
        f"the Metropolitan Council constituencies ARE held, from Annexure III "
        f"of the order, but {wards} of {register['constituencies']} of them "
        f"are written in Delhi Municipal Corporation wards and {charges} in "
        f"1971 census charges with {blocks} naming census block numbers. This "
        f"archive holds no ward or census-block geometry for any year, and the "
        f"1993 delimitation that created Delhi's seventy-seat assembly redrew "
        f"these boundaries rather than renumbering them, so nothing modern "
        f"stands in for them",
    )


def classify(state: str, assembly_agree: int, assembly_total: int,
             cited: int) -> tuple[str, str]:
    """Name the obstacle from the numbers, not from an opinion."""
    if state == "DL":
        found = delhi_obstacle()
        if found:
            return found
    if cited == 0:
        return (
            "no_assembly_seats_cited",
            "the order lists no assembly constituencies for this state's "
            "parliamentary seats, so there is nothing to dissolve",
        )
    if assembly_total == 0:
        return (
            "no_assembly_table_in_this_archive",
            "this archive holds no 1976 assembly register for the state, so "
            "the numbers the parliamentary entries cite cannot be checked "
            "against anything",
        )
    share = assembly_agree / assembly_total
    if share >= NUMBERING_SURVIVES:
        return ("numbering_survives", "the dissolve should work here")
    if assembly_agree == 0:
        return (
            "assembly_numbering_does_not_survive",
            f"none of the {assembly_total} assembly seats the 1976 order "
            f"numbers for this state carries that number and name in the "
            f"layer, so every cited number means a different seat",
        )
    return (
        "assembly_numbering_partly_survives",
        f"only {assembly_agree} of {assembly_total} assembly seats keep both "
        f"their 1976 number and name in the layer, so a dissolve would be "
        f"built partly from the wrong seats and could not be told apart from "
        f"one built from the right ones",
    )


def audit() -> dict[str, Any]:
    pc76 = json.loads(
        (SCHEMA / "pc_1976_order_register.json").read_text(encoding="utf-8"))["register"]
    ac76 = json.loads(
        (SCHEMA / "ac_1976_order_register.json").read_text(encoding="utf-8"))["register"]
    layer = layer_seats()

    held: set[str] = set()
    pc_layer = ROOT / "boundaries" / "in" / "in_pc_pre2008.parquet"
    if pc_layer.exists():
        held = {
            r["state_code"]
            for r in pq.read_table(pc_layer, columns=["state_code"]).to_pylist()
        }
    else:
        report = ROOT / "docs" / "pre2008_pc_ingest_report.json"
        if report.exists():
            held = set(json.loads(report.read_text(encoding="utf-8"))["seats_per_state"])

    states: dict[str, Any] = {}
    missing_seats = 0
    derivable_seats = 0

    for state, seats in sorted(pc76.items()):
        target = LAYER_CODE.get(state, state)
        in_layer = layer.get(target, {})
        assembly = ac76.get(state) or []
        agree = {
            s["seat_no"] for s in assembly
            if s["seat_no"] in in_layer
            and fold(s["name_en"]) == fold(in_layer[s["seat_no"]])
        }
        cited = [n for p in seats for n in (p.get("assembly_constituencies") or [])]
        fully = sum(
            1 for p in seats
            if (p.get("assembly_constituencies") or [])
            and all(n in agree for n in p["assembly_constituencies"])
        )
        obstacle, why = classify(state, len(agree), len(assembly), len(cited))
        entry = {
            "parliamentary_seats_in_the_order": len(seats),
            "in_the_geometry_layer": state in held,
            "assembly_numbers_cited": len(cited),
            "assembly_seats_in_the_1976_order": len(assembly),
            "assembly_seats_keeping_number_and_name": len(agree),
            "parliamentary_seats_fully_derivable": fully,
            "obstacle": obstacle,
            "why": why,
        }
        if state in LAYER_CODE:
            entry["compared_against"] = LAYER_CODE[state]
        states[state] = entry
        if state not in held:
            missing_seats += len(seats)
            derivable_seats += fully

    absent = {s: b for s, b in states.items() if not b["in_the_geometry_layer"]}
    return {
        "reference": "Why in-pc-pre2008 stops at sixteen states",
        "generated_by": "pipelines/audit_pc_derivability.py",
        "what_this_measures": (
            "For every state the 1976 parliamentary order names, whether its "
            "seats could be cut out of in-ac-pre2008 using the order's own "
            "composition lists. The test is whether each cited assembly "
            "number still denotes the seat the 1976 order gave it."
        ),
        "why_a_dissolve_should_work": (
            "From 1961 onward a parliamentary extent in these orders is a list "
            "of assembly constituencies, not a description of territory, so a "
            "parliamentary map is a dissolve of the assembly map by law rather "
            "than by approximation."
        ),
        "why_it_does_not": (
            "A 1976 assembly number means the 1976 seat only in a state whose "
            "numbering survived. Where a state was divided in 2000, resized on "
            "statehood, or had its house reconstituted, the same number in the "
            "layer is a different seat, and a dissolve keyed on it yields a "
            "parliamentary constituency built of the wrong pieces: a map that "
            "looks finished and is wrong, which is worse than a gap."
        ),
        "states_in_the_order": len(states),
        "states_in_the_layer": sum(1 for b in states.values() if b["in_the_geometry_layer"]),
        "states_absent": len(absent),
        "parliamentary_seats_absent": missing_seats,
        "of_those_fully_derivable": derivable_seats,
        "the_finding": (
            f"The sixteen states in the layer are not an arbitrary subset: "
            f"they are the states whose 1976 assembly numbering survived into "
            f"the modern map. Of the {missing_seats} parliamentary seats "
            f"absent from it, {derivable_seats} could be dissolved with every "
            f"component seat verified on number and name. Anything built from "
            f"in-ac-pre2008 would also inherit its research-use licence and "
            f"could not be published."
        ),
        "where_another_route_worked": {
            "JK": (
                "Built after this audit was written, and not by a dissolve: "
                "the 1976 order states Jammu and Kashmir's seats as lists of "
                "DISTRICTS, because it delimits under its own Act. See "
                "jk-pc-1976 and docs/jk_pc_1976_report.json. The obstacle "
                "recorded here is still the right description of why the "
                "assembly route fails."
            ),
        },
        "states": states,
    }


def main() -> int:
    report = audit()
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{report['states_in_the_order']} states in the 1976 parliamentary order, "
          f"{report['states_in_the_layer']} in the layer")
    for state, block in report["states"].items():
        if block["in_the_geometry_layer"]:
            continue
        print(f"  {state:4} {block['parliamentary_seats_in_the_order']:>3} seats  "
              f"{block['obstacle']}  ({block['parliamentary_seats_fully_derivable']} derivable)")
    print(f"{report['parliamentary_seats_absent']} seats absent, "
          f"{report['of_those_fully_derivable']} fully derivable")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
