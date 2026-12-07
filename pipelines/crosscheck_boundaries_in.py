"""An independent reading of the same orders, set against this archive's own.

This archive reads the 1976 and 2008 delimitation orders off scanned paper with
OCR. boundaries.in reads the same two orders independently and publishes a seat
table for each state. Neither is authoritative over the other, and this pipeline
does not pretend to adjudicate: it records where the two agree, where they
differ, and - for 2008 only - what a third and verified witness says.

WHY THIS MATTERS MOST FOR 1976. The 1976 register has never had a seat-count
referee at all. Its own verification note says so: Schedules I and II of the
order carry the totals that would be the natural cross-check, but the OCR
collapsed their columns into rubble ("IC" for 10, "I I ." for 11), so they were
deliberately not parsed and nothing in that register is validated against them.
Until now the only check was the document's own arithmetic. This gives that
register an outside witness for the first time.

THE 2008 LEG CALIBRATES THE 1976 LEG. For 2008 there IS a verified referee in
this archive, schema/v0/ac_2008_expected.json, drawn from the order itself. So
the 2008 comparison is three-cornered, and how well the outside reading does
against that referee is the measure of how much weight its 1976 reading can
carry. It is reported first for that reason, not because 2008 needs the help.

WHICH STATES CAN BE COMPARED AT ALL, which is the trap in this data. The
outside record is the map IN FORCE IMMEDIATELY BEFORE 2008, not the 1976 order
as made, and three states were reorganised in between. Where the split happened
BEFORE 2008 - Bihar and Jharkhand, Madhya Pradesh and Chhattisgarh, Uttar
Pradesh and Uttarakhand - each successor was renumbered from 1, so its seat
numbers no longer mean what the 1976 order's numbers mean and a number-by-number
comparison would align unrelated seats. Where the split happened AFTER 2008 -
Andhra Pradesh and Telangana, divided in 2014 - the pre-2008 map is still the
undivided one and the original numbering survives: Telangana's seats are
numbered 188 to 294, continuing Andhra Pradesh's 1 to 187. That pair is pooled
and compared; the three earlier splits are reported as not comparable, with the
reason, rather than compared badly.
"""

from __future__ import annotations

import difflib
import json
from pathlib import Path
from typing import Any

from pipelines.delimitation_common import fold

# A name difference is not one thing, and counting them together says nothing.
# Four kinds turn up, and only the last two are disagreements about the order:
#
#   alignment_drift   our name at seat n is their name at n-1 or n+1, so the
#                     two readings are describing the same seats under
#                     different numbers - the most serious kind, because the
#                     names and reservations after that point are attached to
#                     the wrong seat number in one of the two readings
#   name_holds_extent our name field swallowed the extent text, a parse fault
#                     on this side that the cross-check exposes
#   spelling_variant  Ichapuram against Ichchapuram: the same name romanised
#                     differently, no disagreement about the record
#   disagreement      everything else
SPELLING_SIMILARITY = 0.82
# Longer than any constituency name in either reading; past this the name
# field is holding something else.
LONGEST_PLAUSIBLE_NAME = 45

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "schema" / "v0"
RAW = ROOT / "data" / "raw" / "boundaries_in" / "states"
REPORT = ROOT / "docs" / "boundaries_in_crosscheck_report.json"

SOURCE_ID = "boundaries-in-pre2008"

# Their state folders, grouped onto the state code this archive's 1976 register
# uses. A group is comparable only when the pre-2008 map it describes IS the
# 1976 order's map, under the 1976 order's numbering.
PRE_2008_COMPARABLE: dict[str, list[str]] = {
    "AP": ["andhra-pradesh", "telangana"],
    "AS": ["assam"],
    "GJ": ["gujarat"],
    "HR": ["haryana"],
    "HP": ["himachal-pradesh"],
    "KA": ["karnataka"],
    "KL": ["kerala"],
    "MH": ["maharashtra"],
    "OR": ["odisha"],
    "PB": ["punjab"],
    "RJ": ["rajasthan"],
    "TN": ["tamil-nadu"],
    "WB": ["west-bengal"],
}

# Reorganised before 2008, so renumbered from 1 in each successor.
PRE_2008_NOT_COMPARABLE: dict[str, str] = {
    "bihar": "Bihar was divided in 2000, before the 2008 order, and the "
             "successor was renumbered 1 to 243; the 1976 order numbers "
             "undivided Bihar's 324 seats.",
    "jharkhand": "Constituted in 2000 and numbered 1 to 81 afresh; those "
                 "numbers do not appear in the 1976 order.",
    "madhya-pradesh": "Divided in 2000 and renumbered 1 to 230; the 1976 "
                      "order numbers undivided Madhya Pradesh's 320 seats.",
    "chhattisgarh": "Constituted in 2000 and numbered 1 to 90 afresh.",
    "uttar-pradesh": "Divided in 2000 and renumbered 1 to 403; the 1976 order "
                     "numbers undivided Uttar Pradesh's 425 seats.",
    "uttarakhand": "Constituted in 2000 with 70 seats newly delimited rather "
                   "than carved from the old list, which is why 403 plus 70 "
                   "is 473 and not 425.",
    "delhi": "Delhi has no table in this archive's 1976 register.",
    "jammu-kashmir": "Jammu and Kashmir delimits separately and is not in the "
                     "1976 order.",
}

# For 2008 the states are the modern ones and the numbering is the order's, so
# every group maps straight across. Andhra Pradesh and Telangana are pooled
# because the 2008 order predates their division.
POST_2008_GROUPS: dict[str, list[str]] = {
    "AP": ["andhra-pradesh", "telangana"],
    "AS": ["assam"], "BR": ["bihar"], "CT": ["chhattisgarh"],
    "DL": ["delhi"], "GJ": ["gujarat"], "HR": ["haryana"],
    "HP": ["himachal-pradesh"], "JH": ["jharkhand"], "JK": ["jammu-kashmir"],
    "KA": ["karnataka"], "KL": ["kerala"], "MH": ["maharashtra"],
    "MP": ["madhya-pradesh"], "OR": ["odisha"], "PB": ["punjab"],
    "RJ": ["rajasthan"], "TN": ["tamil-nadu"], "UK": ["uttarakhand"],
    "UP": ["uttar-pradesh"], "WB": ["west-bengal"],
}

# Jammu and Kashmir's 90 seats come from the 2022 order made under the Jammu
# and Kashmir Reorganisation Act, not the 2008 order the referee counts, so a
# disagreement there is expected and is not a fault in either reading.
REFEREE_DOES_NOT_APPLY = {"JK"}


def their_seats(slug: str, house: str) -> list[dict[str, Any]]:
    key = "constituencies" if house == "pre2008" else "post2008_constituencies"
    path = RAW / slug / "data.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    return [row for row in document.get(key, [])
            if row.get("ac_no") is not None]


def our_seats(register: str, code: str) -> list[dict[str, Any]]:
    document = json.loads((SCHEMA / register).read_text(encoding="utf-8"))
    rows = document.get("register", {}).get(code) or []
    return [row for row in rows if row.get("seat_no") is not None]


def reservation_of(value: str | None) -> str:
    text = (value or "").strip().upper()
    return text if text in {"SC", "ST"} else "GEN"


def classify_name_difference(number: int, ours_name: str,
                             yours: dict[int, dict[str, Any]]) -> str:
    """Say what KIND of difference this is, so the counts mean something."""
    folded = fold(ours_name)
    if len(ours_name) > LONGEST_PLAUSIBLE_NAME:
        return "name_holds_extent"
    for offset in (-1, 1):
        neighbour = yours.get(number + offset)
        if neighbour and fold(neighbour.get("name") or "") == folded:
            # Direction says which fault produced the drift, and is worth
            # naming precisely. Our seat n holding THEIR seat n-1's name means
            # we have given that seat too high a number, which is what an
            # extra row inserted earlier does - Gujarat's "Cantonment and the
            # villages". Our seat n holding their n+1's name means we number
            # it too low, which is what a dropped row does.
            return ("alignment_drift_our_number_too_high" if offset == -1
                    else "alignment_drift_our_number_too_low")
    theirs_name = fold(yours[number].get("name") or "")
    if difflib.SequenceMatcher(None, folded, theirs_name).ratio() \
            >= SPELLING_SIMILARITY:
        return "spelling_variant"
    return "disagreement"


def compare(ours: list[dict[str, Any]], theirs: list[dict[str, Any]]
            ) -> dict[str, Any]:
    """Match seat by seat number, and say where the two readings differ."""
    mine = {row["seat_no"]: row for row in ours}
    yours = {row["ac_no"]: row for row in theirs}

    only_theirs = sorted(set(yours) - set(mine))
    only_ours = sorted(set(mine) - set(yours))
    shared = sorted(set(mine) & set(yours))

    name_differs = []
    reservation_differs = []
    kinds: dict[str, int] = {}
    drift_at: list[int] = []
    for number in shared:
        ours_name = mine[number].get("name_en") or ""
        theirs_name = yours[number].get("name") or ""
        if fold(ours_name) != fold(theirs_name):
            kind = classify_name_difference(number, ours_name, yours)
            kinds[kind] = kinds.get(kind, 0) + 1
            if kind.startswith("alignment_drift"):
                drift_at.append(number)
            name_differs.append({"seat_no": number, "kind": kind,
                                 "ours": ours_name[:120],
                                 "theirs": theirs_name})
        if (reservation_of(mine[number].get("reservation"))
                != reservation_of(yours[number].get("type"))):
            reservation_differs.append({
                "seat_no": number,
                "name": theirs_name,
                "ours": reservation_of(mine[number].get("reservation")),
                "theirs": reservation_of(yours[number].get("type"))})

    return {
        "ours": len(ours),
        "theirs": len(theirs),
        "matched_on_seat_number": len(shared),
        "names_agree": len(shared) - len(name_differs),
        "seats_only_in_their_reading": only_theirs,
        "seats_only_in_our_reading": only_ours,
        "names_that_differ": name_differs,
        "name_difference_kinds": kinds,
        "first_seat_where_the_numbering_drifts": min(drift_at) if drift_at
                                                 else None,
        "seats_showing_alignment_drift": len(drift_at),
        # The row immediately before the drift starts is the fault itself:
        # in Gujarat it is "Cantonment and the villages" and in Haryana
        # "P.Cs. no" - extent text that this archive's 1976 parser mistook
        # for a constituency name, displacing every seat after it.
        "the_row_where_the_drift_begins": (
            {"seat_no": min(drift_at) - 1,
             "our_name": (mine.get(min(drift_at) - 1) or {}).get("name_en"),
             "their_name": (yours.get(min(drift_at) - 1) or {}).get("name")}
            if drift_at else None),
        "reservations_that_differ": reservation_differs,
    }


def post_2008_leg() -> dict[str, Any]:
    referee = json.loads((SCHEMA / "ac_2008_expected.json")
                         .read_text(encoding="utf-8"))["states"]
    states: dict[str, Any] = {}
    agree_with_referee = our_agree = 0
    for code, slugs in sorted(POST_2008_GROUPS.items()):
        theirs = [row for slug in slugs for row in their_seats(slug, "post2008")]
        ours = our_seats("ac_2008_order_register.json", code)
        record = compare(ours, theirs)
        expected = referee.get(code)
        record["referee"] = expected
        if code in REFEREE_DOES_NOT_APPLY:
            record["referee_applies"] = False
            record["why"] = ("these 90 seats are the 2022 Jammu and Kashmir "
                             "order, not the 2008 order the referee counts")
        else:
            record["referee_applies"] = True
            record["their_count_matches_referee"] = record["theirs"] == expected
            record["our_count_matches_referee"] = record["ours"] == expected
            agree_with_referee += int(record["theirs"] == expected)
            our_agree += int(record["ours"] == expected)
        states[code] = record

    judged = [c for c in POST_2008_GROUPS if c not in REFEREE_DOES_NOT_APPLY]
    return {
        "what_this_is": "Three witnesses: this archive's parse of the 2008 "
                        "order, boundaries.in's reading of it, and the "
                        "verified per-state counts in ac_2008_expected.json.",
        "states_judged_against_the_referee": len(judged),
        "their_counts_matching_the_referee": agree_with_referee,
        "our_counts_matching_the_referee": our_agree,
        "states": states,
    }


def pre_2008_leg() -> dict[str, Any]:
    states: dict[str, Any] = {}
    ours_total = theirs_total = 0
    for code, slugs in sorted(PRE_2008_COMPARABLE.items()):
        theirs = [row for slug in slugs for row in their_seats(slug, "pre2008")]
        ours = our_seats("ac_1976_order_register.json", code)
        record = compare(ours, theirs)
        record["slugs"] = slugs
        record["we_are_short_by"] = max(0, record["theirs"] - record["ours"])
        record["we_hold_seats_they_do_not"] = len(
            record["seats_only_in_our_reading"])
        ours_total += record["ours"]
        theirs_total += record["theirs"]
        states[code] = record

    return {
        "what_this_is": "Two witnesses only. The 1976 register has never had "
                        "a seat-count referee: the order's own Schedules I "
                        "and II were left unparsed because the OCR destroyed "
                        "them. This is its first outside check.",
        "comparable_states": len(states),
        "our_seats": ours_total,
        "their_seats": theirs_total,
        "we_are_short_by": theirs_total - ours_total,
        "not_comparable": PRE_2008_NOT_COMPARABLE,
        "states": states,
    }


def build() -> dict[str, Any]:
    post = post_2008_leg()
    pre = pre_2008_leg()

    short_states = {code: record["we_are_short_by"]
                    for code, record in pre["states"].items()
                    if record["we_are_short_by"]}
    over = {code: record["we_hold_seats_they_do_not"]
            for code, record in pre["states"].items()
            if record["we_hold_seats_they_do_not"]}

    return {
        "reference": "This archive's reading of the 1976 and 2008 "
                     "delimitation orders, set against an independent one",
        "generated_by": "pipelines/crosscheck_boundaries_in.py",
        "outside_source": SOURCE_ID,
        "neither_reading_is_authoritative":
            "Both are readings of the same scanned orders. boundaries.in "
            "documents its own weaknesses and states that its record is a "
            "reconstruction; this archive's registers are OCR off damaged "
            "paper. A disagreement locates a question, it does not settle "
            "one. Only the 2008 leg has a third and verified witness.",
        "the_2008_leg_calibrates_the_1976_leg":
            "How well the outside reading does against the verified 2008 "
            "referee is the measure of how much weight its 1976 reading can "
            "carry, which matters because the 1976 leg has no referee at all.",
        "post_2008": post,
        "pre_2008": pre,
        "where_our_1976_parse_is_short": short_states,
        "where_our_1976_parse_holds_seats_theirs_does_not": over,
        "the_finding":
            "Both readings of the 2008 order match the verified referee in "
            "all 20 states that referee covers, which is what gives the 1976 "
            "comparison its weight. There, across 13 comparable states, this "
            "archive reads 2,320 seats against 2,404, and the shortfall is "
            "not the worst of it: 48 seats still carry a name that belongs "
            "to the seat before or after them, because the 1976 parser can "
            "mistake a fragment of extent text for a constituency name and "
            "everything after such a row is displaced. That was 104 seats "
            "before this cross-check found the fault. Four spurious rows - "
            "Gujarat's 'Cantonment and the villages', Haryana's 'P.Cs. no', "
            "Punjab's 'Muradpur and no' and a stray 'Note.-' - were each the "
            "tail of a wrapped extent read as a new entry, and removing them "
            "took Gujarat's drift from 27 seats to none and Haryana's from "
            "eight to none, while the seat shortfall ROSE from 104 to 107, "
            "which is the honest direction: those rows were being counted as "
            "seats and were never seats. A second pass then taught the "
            "opener to ignore the stray marks the scanner sets before a "
            "serial - the bullet in '*67. Kattumannarkoil', the caret in "
            "'>66. Bhanjanagar' - which recovered 17 seats here and 26 in "
            "the 1967 order, and brought the shortfall to 90.",
        "what_has_been_tried_against_the_90_missing_seats_and_rejected":
            "Three changes, each measured here and each reverted, so the next "
            "attempt starts from what is known rather than from the same "
            "ideas. ONE, widening the opener to admit serials the scan turned "
            "into letters ('iO.' for 10, 'So.' for 80) and serials separated "
            "from the name by a space alone (':2 Harbour.-'): it recovered 49 "
            "seats and drove rows correct on number and name from 2,027 down "
            "to 1,927, doubled the reservation disagreements and made one "
            "state read more seats than exist. TWO, the obvious diagnosis of "
            "that failure - that the recovered entries were landing on wrong "
            "serials because a lost serial was filled from document order "
            "alone, never from the serials that follow - was implemented and "
            "did not rescue it: 1,923, no better. The recovered entries are "
            "not merely misnumbered. THREE, that same serial anchoring on its "
            "own was neutral on 1976 (2,027 unchanged, three fewer "
            "reservation disagreements) and cost the 1967 order 58 entries "
            "outright, because an inferred serial can collide with its "
            "neighbour's and the colliding row is then lost. FOUR, dropping "
            "the 14 rows that hold a seat number with no name at all left the "
            "correct count exactly unchanged at 2,027 while discarding 17 "
            "rows of real extent text. FIVE, the one that worked, after the "
            "four above had each been measured and undone: the fragments are "
            "identified by the shape of their last item rather than by "
            "anything about their numbering. An extent is a list of "
            "\"NN-Placename\" pairs, so its tail ends mid-list - \"Hulka, "
            "44\", \"Sadanpur, 7\", \"Navalar Nedunchezhian Nagar, 115\" - "
            "and nine such rows were dropped before the serials were "
            "repaired. Testing merely for a digit in the name was tried "
            "first and must not be: it also catches real seats the scanner "
            "damaged, \"Sang3ria\" for Sangaria and \"1W alappuram\" for "
            "Malappuram, and real seats whose name never separated from "
            "their extent because the dash came through as a hyphen. That "
            "looser rule dropped eleven real constituencies while showing a "
            "better total, which is exactly the trade this report exists to "
            "expose.",
        "how_this_pipeline_is_used_to_judge_a_parser_change":
            "By seats correct on BOTH number and name, never by the seat "
            "count, which can be improved while the register gets worse. A "
            "third pass widened the opener further, to admit serials the "
            "scanner had turned into letters and separated by a space. It "
            "lifted the count from 2,314 to 2,363 and was REVERTED, because "
            "the same change drove rows correct on number and name DOWN from "
            "2,027 to 1,927, doubled the reservation disagreements and made "
            "one state read more seats than exist. Recovering an entry is "
            "worth nothing if it lands on the wrong serial.",
        "what_this_does_not_settle":
            "Which reading is wrong at any given seat. The outside reading's "
            "perfect agreement with the 2008 referee is strong evidence for "
            "it, and the displaced rows here hold text no constituency is "
            "named after, so the fault is almost certainly on this side - but "
            "this pipeline locates questions and does not close them. The "
            "9 rows whose name field swallowed the extent are the exception: "
            "those are plainly faults here, and need no outside witness.",
    }


def main() -> None:
    report = build()
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    print(f"Wrote {REPORT.relative_to(ROOT)}")

    post = report["post_2008"]
    print(f"\n2008, against the verified referee "
          f"({post['states_judged_against_the_referee']} states):")
    print(f"  their counts match: {post['their_counts_matching_the_referee']}")
    print(f"  our counts match:   {post['our_counts_matching_the_referee']}")

    pre = report["pre_2008"]
    print(f"\n1976, {pre['comparable_states']} comparable states: "
          f"we read {pre['our_seats']} seats, they read {pre['their_seats']}, "
          f"we are short {pre['we_are_short_by']}")
    for code, record in sorted(pre["states"].items(),
                               key=lambda kv: -kv[1]["we_are_short_by"]):
        kinds = record["name_difference_kinds"]
        print(f"  {code}: ours {record['ours']:4d} theirs "
              f"{record['theirs']:4d} short {record['we_are_short_by']:3d} | "
              f"drift {record['seats_showing_alignment_drift']:3d}"
              f"(from {record['first_seat_where_the_numbering_drifts']}) "
              f"spelling {kinds.get('spelling_variant', 0):3d} "
              f"extent-in-name {kinds.get('name_holds_extent', 0):2d} "
              f"disagree {kinds.get('disagreement', 0):3d} | "
              f"reservations {len(record['reservations_that_differ']):3d}")


if __name__ == "__main__":
    main()
