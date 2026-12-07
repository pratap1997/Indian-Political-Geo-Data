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
]

# States where the delimitation was deferred but the map still is not the 1976
# one, recorded so the omission is a decision and not an oversight.
DEFERRED_BUT_NOT_1976 = {
    "AR": "Arunachal Pradesh's assembly went from 30 seats to 60 on statehood "
          "in 1987, so the map in force before 2008 is the 1987 one. None of "
          "its 29 comparable seats matches the 1976 order by name and number.",
    "MZ": "Mizoram's assembly went from 30 seats to 40 on statehood in 1987, "
          "on the same ground, and matches none of its 30.",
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
        "least_agreement_required": LEAST_AGREEMENT,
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
        print(f"  {record['layer_id']:16s} {record['features']:4d} features  "
              f"agreement {evidence['agree_on_name_and_number']}/"
              f"{evidence['comparable']}")
    for record in report["refused"]:
        print(f"  refused {record['state_code']} {record['house']}: "
              f"{record['why']}")


if __name__ == "__main__":
    main()
