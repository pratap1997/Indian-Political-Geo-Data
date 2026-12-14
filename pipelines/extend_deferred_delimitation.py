"""The first constituency geometry in this archive from before 2008.

No new data is used. The 2008 boundaries this archive already holds ARE the
pre-2008 boundaries in the states where the 2002-Act delimitation never
happened, and this pipeline writes those states out as layers that say so,
with the evidence for each one measured rather than asserted.

WHY THERE IS ANYTHING TO DO HERE. The Delimitation Act, 2002 exercise was
deferred in Arunachal Pradesh, Assam, Manipur and Nagaland, and the
constituencies delimited by the 1976 order stayed in force. So for those
states the map published as "2008" was never redrawn: it is the 1976 map,
still standing. The archive held that geometry all along and dated it 2008,
which is the date of an order that did not touch it.

THE EVIDENCE IS THIS ARCHIVE'S OWN TWO REGISTERS, read against each other
seat by seat. If the 1976 order and the 2008 order name the same seat at the
same number, the seat did not move. Assam matches on 117 of 123 comparable
seats, Manipur on 58 of 60, Nagaland on 54 of 58, and every mismatch is
accounted for below rather than waved away. Arunachal Pradesh matches on NONE
of its 29 and is excluded for that reason: its assembly went from 30 seats to
60 on statehood in 1987, so its present map is the 1987 one, not the 1976 one.
Mizoram, 30 to 40 on the same occasion, is excluded on the same ground.

WHAT THE MISMATCHES ARE. Not one of them is a boundary moving. They divide
into three kinds, all of them failures of reading rather than of the record:
the 1976 scan damaging a name ("Xamalpur" for Kamalpur, "Naksen" for Noksen,
"Loa^liim Cure" for Longkhim Chare); a name field that swallowed text it
should not have, on either side ("Sadiya. Villages in Ratabari 1. Amdahar");
and this archive's own known two-seat drift in the Assam 1976 parse around
seats 23 and 24, which docs/boundaries_in_crosscheck_report.json already
records. Each is written into the evidence file with its seat number, so a
reader can judge the claim instead of taking it.

WHAT IS NOT CLAIMED. Nagaland's single parliamentary seat is left out: the
1976 parliamentary register has no parsed rows for Nagaland, so there is
nothing to compare, and a seat covering the whole state would make the
comparison trivial anyway. The three assembly layers and Assam's and
Manipur's parliamentary layers are what the evidence supports, and nothing
further is written.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from pipelines.delimitation_common import fold

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "schema" / "v0"
BOUNDARIES = ROOT / "boundaries"
EVIDENCE = ROOT / "docs" / "deferred_delimitation_evidence.json"

# The 1976 order took effect on 1 December 1976; the constituencies it
# delimited stood from then in the states below.
IN_FORCE_FROM = "1976-12-01"

# Houses to extend, with the registers that witness each one. Nagaland's
# parliamentary seat is absent on purpose: see the module docstring.
PLAN: list[dict[str, Any]] = [
    {"house": "ac", "states": ["AS", "MN", "NL"],
     "old": "ac_1976_order_register.json",
     "new": "ac_2008_order_register.json",
     "national": "in/in_ac_2008.parquet"},
    {"house": "pc", "states": ["AS", "MN"],
     "old": "pc_1976_order_register.json",
     "new": "pc_2008_order_register.json",
     "national": "in/in_pc_2008.parquet"},
    # Nagaland returns a single member, and the 1976 order gives it no
    # parliamentary schedule at all: a one-seat territory needs no list of
    # component constituencies because the seat is the whole territory. So
    # the seat-by-seat register comparison the other legs rely on has nothing
    # to compare, and a different check applies - see single_seat below.
    {"house": "pc", "states": ["NL"], "single_seat": True,
     "old": "pc_1976_order_register.json",
     "new": "pc_2008_order_register.json",
     "national": "in/in_pc_2008.parquet"},
    # Arunachal Pradesh's two parliamentary seats, checked against the LAYER's
    # names rather than the 2008 register's. The register's entries for this
    # state are OCR rubble - "ARUNACHAL" and "ARUNAHCAL" - so comparing
    # registers would fail on a scan fault and not on a boundary. The layer's
    # names come from DataMeet, independent of this archive's parse of the
    # order, which makes the agreement a cross-source check rather than a
    # weaker one.
    {"house": "pc", "states": ["AR"], "names_from_layer": True,
     "old": "pc_1976_order_register.json",
     "new": "pc_2008_order_register.json",
     "national": "in/in_pc_2008.parquet"},
]

# For a single-seat territory the evidence is geometric rather than textual:
# the state's own 1976 ASSEMBLY layer, already published here on the deferred
# -delimitation evidence, must cover the same ground as the 2008
# parliamentary seat. Nagaland measures 0.9906.
LEAST_OUTLINE_AGREEMENT = 0.95

# States where the delimitation was deferred but the map still is not the 1976
# one, recorded so the omission is a decision and not an oversight.
# These exclusions are about the ASSEMBLY and nothing else. Both territories
# had their houses resized on statehood in 1987, so their 2008 assembly
# geometry is the 1987 map and not the 1976 one. Their PARLIAMENTARY seats
# were not resized, and Arunachal's are carried below on their own evidence:
# a house doubling in size says nothing about the line between two
# parliamentary constituencies that were never redelimited.
DEFERRED_BUT_NOT_1976 = {
    "AR": "Arunachal Pradesh's ASSEMBLY went from 30 seats to 60 on statehood "
          "in 1987, so the assembly map in force before 2008 is the 1987 one. "
          "None of its 29 comparable seats matches the 1976 order by name and "
          "number. This is a statement about the assembly only: its two "
          "parliamentary seats were never resized and are carried back here.",
    "MZ": "Mizoram's assembly went from 30 seats to 40 on statehood in 1987, "
          "on the same ground, and matches none of its 30. Its single "
          "parliamentary seat is a separate question, and the 1976 order "
          "gives it no parliamentary schedule at all - see "
          "single_seat_territories_considered.",
}

# How confident the comparison has to be before a state is written out. Set
# against the worst state that qualifies, Nagaland at 54 of 58.
LEAST_AGREEMENT = 0.90


def register(name: str) -> dict[str, Any]:
    return json.loads((SCHEMA / name).read_text(encoding="utf-8")).get(
        "register", {})


def seat_number(row: dict[str, Any]) -> int | None:
    return row.get("seat_no") or row.get("pc_no")


def compare(old_rows: list[dict[str, Any]],
            new_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Seat by seat, does the 1976 order name what the 2008 order names?"""
    old = {seat_number(r): (r.get("name_en") or "")
           for r in old_rows if seat_number(r)}
    new = {seat_number(r): (r.get("name_en") or "")
           for r in new_rows if seat_number(r)}
    shared = sorted(set(old) & set(new))
    differ = [{"seat_no": n, "name_1976": old[n], "name_2008": new[n]}
              for n in shared if fold(old[n]) != fold(new[n])]
    return {
        "seats_in_the_1976_register": len(old),
        "seats_in_the_2008_register": len(new),
        "comparable": len(shared),
        "agree_on_name_and_number": len(shared) - len(differ),
        "share_agreeing": (round((len(shared) - len(differ)) / len(shared), 4)
                           if shared else 0.0),
        "absent_from_the_1976_parse": sorted(set(new) - set(old)),
        "names_that_differ": differ,
    }


def layer_names(national: Path, code: str) -> list[dict[str, Any]]:
    """The seats a geometry layer carries, shaped like register rows.

    Used where this archive's parse of the 2008 order is too damaged to
    compare against. The layer's names come from a different publisher, so
    agreement with the 1976 order is evidence from two directions rather
    than one.
    """
    rows = pq.read_table(
        national, columns=["state_code", "seat_no", "name_en"]).to_pylist()
    return [{"pc_no": r["seat_no"], "name_en": r["name_en"]}
            for r in rows if r["state_code"] == code]


def single_seat_verdict(code: str, national: Path) -> dict[str, Any]:
    """Does this state's 1976 assembly map cover the 2008 parliamentary seat?

    A one-seat territory's parliamentary constituency is its whole territory,
    so the question is only whether the territory is the same. The state's
    own assembly layer, already dated to 1976 on the deferred-delimitation
    evidence, answers it without borrowing anything newer.
    """
    from shapely import from_wkb
    from shapely.ops import unary_union
    from shapely.validation import make_valid

    assembly = BOUNDARIES / code.lower() / f"{code.lower()}_ac_1976.parquet"
    if not assembly.exists():
        return {"passes": False,
                "why": f"no {code.lower()}-ac-1976 layer to measure against"}

    pc_rows = [r for r in pq.read_table(
        national, columns=["state_code", "seat_no", "geometry"]).to_pylist()
        if r["state_code"] == code]
    if len(pc_rows) != 1:
        return {"passes": False,
                "why": f"{code} has {len(pc_rows)} parliamentary seats in the "
                       f"2008 layer, so the single-seat argument does not apply",
                "seats_found": len(pc_rows)}

    def whole(geoms: list[Any]) -> Any:
        fixed = [g if g.is_valid else make_valid(g) for g in geoms]
        merged = unary_union(fixed)
        return merged if merged.is_valid else make_valid(merged)

    ac = whole([from_wkb(r["geometry"]) for r in
                pq.read_table(assembly, columns=["geometry"]).to_pylist()])
    pc = whole([from_wkb(pc_rows[0]["geometry"])])
    union = ac.union(pc).area
    share = round(ac.intersection(pc).area / union, 4) if union else 0.0
    return {
        "passes": share >= LEAST_OUTLINE_AGREEMENT,
        "why": ("the 1976 assembly map and the 2008 parliamentary seat do not "
                "cover the same ground" if share < LEAST_OUTLINE_AGREEMENT else ""),
        "what_was_checked": (
            f"the union of {code.lower()}-ac-1976 against the single 2008 "
            f"parliamentary seat; a one-seat territory's constituency is its "
            f"whole territory, so this asks only whether the territory moved"
        ),
        "outline_agreement": share,
        "least_required": LEAST_OUTLINE_AGREEMENT,
        "why_no_register_comparison": (
            "the 1976 order gives this state no parliamentary schedule: a "
            "one-seat territory needs no list of component constituencies, so "
            "there is no text to compare seat by seat"
        ),
        "seat_name_carried_from": "the 2008 order, there being no 1976 entry",
    }


def write_layer(national: Path, code: str, house: str,
                verdict: dict[str, Any]) -> dict[str, Any]:
    table = pq.read_table(national)
    mask = [value == code for value in table.column("state_code").to_pylist()]
    rows = table.filter(pa.array(mask))

    def replace(column: str, value: Any) -> None:
        nonlocal rows
        if column in rows.column_names:
            index = rows.column_names.index(column)
            rows = rows.set_column(
                index, column,
                pa.array([value] * rows.num_rows, type=rows.column(column).type))

    # The geometry is the 2008 file's, unchanged. What changes is the claim
    # made about WHEN it applied, and the method field says how that is known.
    replace("valid_from", __import__("datetime").date.fromisoformat(
        IN_FORCE_FROM))
    replace("method", "same_map_delimitation_deferred")
    replace("source_id", "derived-deferred-delimitation")

    out = BOUNDARIES / code.lower() / f"{code.lower()}_{house}_1976.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(rows, out)
    return {
        "layer_id": f"{code.lower()}-{house}-1976",
        "file": str(out.relative_to(ROOT)).replace("\\", "/"),
        "features": rows.num_rows,
        "valid_from": IN_FORCE_FROM,
        "evidence": verdict,
    }


def build() -> dict[str, Any]:
    written: list[dict[str, Any]] = []
    refused: list[dict[str, Any]] = []

    for leg in PLAN:
        old = register(leg["old"])
        new = register(leg["new"])
        national = BOUNDARIES / leg["national"]
        for code in leg["states"]:
            if leg.get("single_seat"):
                verdict = single_seat_verdict(code, national)
                if not verdict["passes"]:
                    refused.append({"state_code": code, "house": leg["house"],
                                    "why": verdict["why"], "evidence": verdict})
                    continue
                record = write_layer(national, code, leg["house"], verdict)
                record["state_code"] = code
                record["house"] = leg["house"]
                written.append(record)
                continue

            if leg.get("names_from_layer"):
                new_rows = layer_names(national, code)
                verdict = compare(old.get(code) or [], new_rows)
                verdict["compared_against"] = (
                    "the names in in-pc-2008, not the 2008 register, whose "
                    "entries for this state are OCR rubble")
                verdict["the_2008_register_says"] = [
                    (r.get("pc_no"), r.get("name_en")) for r in (new.get(code) or [])]
            else:
                verdict = compare(old.get(code) or [], new.get(code) or [])
            if verdict["comparable"] == 0:
                refused.append({"state_code": code, "house": leg["house"],
                                "why": "no comparable seats in the 1976 "
                                       "register", "evidence": verdict})
                continue
            if verdict["share_agreeing"] < LEAST_AGREEMENT:
                refused.append({"state_code": code, "house": leg["house"],
                                "why": "the two registers do not agree well "
                                       "enough to call it the same map",
                                "evidence": verdict})
                continue
            record = write_layer(national, code, leg["house"], verdict)
            record["state_code"] = code
            record["house"] = leg["house"]
            written.append(record)

    return {
        "reference": "Constituency geometry carried back to 1976 in the "
                     "states where the 2002-Act delimitation was deferred",
        "generated_by": "pipelines/extend_deferred_delimitation.py",
        "the_claim":
            "In Assam, Manipur and Nagaland the Delimitation Act, 2002 "
            "exercise was deferred and the constituencies delimited by the "
            "1976 order stayed in force. The geometry this archive publishes "
            "as the 2008 edition was therefore never redrawn in these "
            "states: it is the 1976 map. These layers are that same geometry, "
            "dated from when it actually applied.",
        "no_new_data_is_used":
            "Every polygon here is a copy of one already in "
            "boundaries/in/in_ac_2008.parquet or in_pc_2008.parquet. What is "
            "new is the date, and the evidence for it.",
        "how_it_is_checked":
            "By reading this archive's own 1976 and 2008 registers against "
            "each other, seat by seat. A seat that both orders name the same "
            "at the same number did not move. Every disagreement is listed "
            "in full below so the claim can be judged rather than trusted.",
        "the_disagreements_are_reading_faults_not_boundary_changes":
            "They are of three kinds: the 1976 scan damaging a name "
            "(\"Xamalpur\" for Kamalpur, \"Naksen\" for Noksen); a name field "
            "that swallowed extent text on one side or the other; and this "
            "archive's own two-seat drift in the Assam 1976 parse at seats 23 "
            "and 24, already recorded in "
            "docs/boundaries_in_crosscheck_report.json.",
        "why_goa_daman_and_diu_cannot_follow": (
            "Its two 1976 seats do not survive as units, which is a different "
            "thing from their geometry being unavailable. Panaji was the "
            "assembly constituencies 1 to 13 of Goa TOGETHER WITH 29-Daman "
            "and 30-Diu, and Mormugao was 14 to 28. Daman and Diu became a "
            "union territory of their own in 1987 with a parliamentary seat "
            "of their own, and Goa's two seats are now North Goa and South "
            "Goa. So no seat in any later order corresponds to Panaji, and "
            "there is nothing to carry back. Dissolving it from the assembly "
            "map fails too: this archive's layer holds Goa's 40 post-1989 "
            "seats, of which 2 of the 1976 order's 30 match by name, and the "
            "Daman and Diu constituencies are not in it at all."
        ),
        "single_seat_territories_considered": {
            "why_they_come_up": (
                "The 1976 order carries assembly schedules for Mizoram, "
                "Nagaland and Puducherry but no parliamentary schedule for any "
                "of them, because each returned a single member and a one-seat "
                "territory needs no list of component constituencies. Their "
                "parliamentary seat is the whole territory, so it is drawable "
                "if and only if the territory's 1976 extent is held."
            ),
            "NL": "done: nl-ac-1976 is published here on the deferred-"
                  "delimitation evidence and dated 1976, so the territory is "
                  "held at the right date and the seat is its union",
            "MZ": "not done: Mizoram is not a deferred state - its assembly "
                  "went from 30 seats to 40 on statehood in 1987 - so this "
                  "archive holds no 1976-dated extent for it, only modern ones",
            "PY": "not done: no 1976-dated extent is held for Puducherry "
                  "either, and its modern outlines disagree with each other "
                  "more than any other territory's, the pre-2008 assembly "
                  "layer and the 2008 parliamentary seat sharing 0.56 of their "
                  "union across four scattered enclaves",
            "why_the_historical_district_layers_cannot_settle_it": (
                "They are digitised from a census atlas and sit a median "
                "3.7 km from an official vector, which is a few per cent of a "
                "large district and most of a small territory. Measured "
                "against the 2008 parliamentary outline they give Mizoram "
                "0.62 and Puducherry 0.10 for 1981, which is a statement "
                "about the layer and not about any boundary."
            ),
        },
        "least_agreement_required": LEAST_AGREEMENT,
        "least_outline_agreement_required": LEAST_OUTLINE_AGREEMENT,
        "deferred_but_not_the_1976_map": DEFERRED_BUT_NOT_1976,
        "layers_written": written,
        "refused": refused,
    }


def main() -> None:
    report = build()
    EVIDENCE.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                        encoding="utf-8")
    print(f"Wrote {EVIDENCE.relative_to(ROOT)}")
    for record in report["layers_written"]:
        evidence = record["evidence"]
        # Two kinds of evidence now: seat-by-seat register agreement, and for
        # a one-seat territory an outline comparison, which has no seats to
        # count.
        if "agree_on_name_and_number" in evidence:
            measure = (f"agreement {evidence['agree_on_name_and_number']}/"
                       f"{evidence['comparable']}")
        else:
            measure = f"outline agreement {evidence['outline_agreement']}"
        print(f"  {record['layer_id']:16s} {record['features']:4d} features  {measure}")
    for record in report["refused"]:
        print(f"  refused {record['state_code']} {record['house']}: "
              f"{record['why']}")


if __name__ == "__main__":
    main()
