"""Read the seat allotment for India's first general election, 1951-52.

This exists to be a referee. The Delimitation of Parliamentary and Assembly
Constituencies Order, 1951 cannot be verified from itself: it has no serial
numbers, it states no state's total, and its two tables describe administrative
units rather than each other, so a parse of it has nothing to be checked
against. (See the eci-dpaco-1951 notes in sources.yaml for the measurements
behind that.) What is read here is the figure such a parse must reproduce.

THE SOURCE IS NOT THE ACT, and that substitution is the first thing to say.
The obvious referee is the First and Second Schedules to the Representation of
the People Act, 1950 as originally enacted, and that text was looked for and
is not available: every consolidated copy on India Code, the Legislative
Department site and the state election-commission sites carries the schedules
AS SUBSTITUTED by later delimitations, which is useless here, and no scan of
the 12 May 1950 Gazette issue was found. What is used instead is the Election
Commission's own Report on the First General Elections in India 1951-52,
Volume II (Statistical), whose Table 1 and Table 10 are headed "Seats and
Constituencies" and give, per state, the total seats, the seats reserved for
the Scheduled Castes and for the Scheduled Tribes, and the number of
constituencies returning one, two and three members.

For checking a parse of the 1951 Order this is arguably the better of the two,
because it counts CONSTITUENCIES as well as seats. The Order lists
constituencies, each carrying a seat count, and two-member constituencies were
lawful until 1961 - so "how many rows should this table have" and "how many
seats should they add to" are different questions and this source answers both.

It is also a different thing from the Act's schedule, and the difference is
recorded rather than glossed: these are the figures as they stood AT THE
ELECTION in the winter of 1951-52, that is, the 1951 Order as amended up to
polling, not as originally made.

HOW A COLUMN IS IDENTIFIED, which is the whole method here. These are
double-page scans about 1,425 points wide, and the figures are vertically
adrift of the rows they belong to - on the House of the People table Madhya
Pradesh's 29 is printed a hundred points above Madhya Pradesh - so the columns
cannot be read by coordinate. They are read in PyMuPDF's reading order, and
each column is then identified BY ITS OWN SUM: the tables print a subtotal
for the Part A, Part B and Part C states and a grand total for the Union, and
a run of figures is accepted as a part's column only where it has exactly one
figure per state of that part and those figures add to the subtotal printed
for it. Nothing that fails that is published.

The subtotals are transcribed from the printed page rather than searched for,
and that is deliberate. An earlier version of this reader took its subtotals
to be any figure appearing anywhere on the page, and that was wrong rather
than merely loose: it accepted [4, 1, 1, 1, 1, 5, 1] as Part B's seat column
because those stray marks add to 14 and the figure 14 is printed somewhere on
the page. Small figures sum to small figures. So each subtotal is recorded
here with the exact string the scan prints for it, and the anchors are then
checked against one another - the three parts must add to the grand total, and
the single, double and triple constituency counts must account for the seats -
so a subtotal mistranscribed into this file fails before a page is opened.

WHAT COMES OUT, AND WHAT DOES NOT. The Legislative Assemblies table reads
well: all 22 states' seat totals, verified part by part and reconciling to the
printed 3,283. The House of the People table does not. Its Part B and Part C
figures are destroyed on this scan - Hyderabad's 25 prints as 'i "5' and the
Part C rows carry no figures at all in reading order - so only its nine Part A
states are published and the rest is withheld with that reason recorded. That
is the intended behaviour and not a shortfall to be worked around: a seat
count guessed off a damaged scan would be worse than no seat count at all,
because the whole purpose of this register is to be the thing another parse is
trusted against.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, NamedTuple

import pymupdf

ROOT = Path(__file__).resolve().parents[1]

SOURCE_ID = "eci-first-general-elections-1951-52-vol-ii"
GRADE = "C"
PDF = ROOT / "data" / "raw" / "eci_reports" / "first_ge_vol2_statistical.pdf"
OUT = ROOT / "schema" / "v0" / "first_general_election_seats_1951.json"
REPORT = ROOT / "docs" / "first_ge_seats_1951_parse_report.json"

# The states of each part, in the order the tables print them. The order is
# what the figures are matched to, so it is part of the method and not
# decoration.
PART_A = ["ASSAM", "BIHAR", "BOMBAY", "MADHYA PRADESH", "MADRAS", "ORISSA",
          "PUNJAB", "UTTAR PRADESH", "WEST BENGAL"]
PART_B = ["HYDERABAD", "MADHYA BHARAT", "MYSORE", "PEPSU", "RAJASTHAN",
          "SAURASHTRA", "TRAVANCORE-COCHIN"]

TABLES: dict[str, dict[str, Any]] = {
    "pc": {
        "page": 9,
        "house": "House of the People",
        "title": "Table 1 - House of the People, Seats and Constituencies",
        "parts": {
            "A": PART_A,
            "B": PART_B,
            "C": ["AJMER", "BHOPAL", "BILASPUR", "COORG", "DELHI",
                  "HIMACHAL PRADESH", "KUTCH", "MANIPUR", "TRIPURA",
                  "VINDHYA PRADESH"],
        },
        # Only the seat column's Part A subtotal and the Union grand total are
        # legible on this scan. Part B's and Part C's subtotals are not
        # transcribed because their figures are not published anyway: see the
        # module comment.
        "anchors": {
            "seats": {"A": 374, "grand": 489,
                      "printed_as": {"A": "374", "grand": "489"}},
        },
    },
    "ac": {
        "page": 190,
        "house": "Legislative Assembly",
        "title": "Table 10 - Legislative Assemblies, Seats and Constituencies",
        "parts": {
            "A": PART_A,
            "B": PART_B,
            # Bilaspur, Kutch, Manipur and Tripura had no Legislative Assembly
            # in 1951: they returned an electoral college, which is a different
            # table of this volume and is not read here. Their absence from
            # this list is a fact about 1951 and not an omission.
            "C": ["AJMER", "BHOPAL", "COORG", "DELHI", "HIMACHAL PRADESH",
                  "VINDHYA PRADESH"],
        },
        "anchors": {
            "seats": {"A": 2294, "B": 761, "C": 228, "grand": 3283,
                      "printed_as": {"A": "2,294", "grand": "3.283"}},
            "seats_reserved_sc": {"A": 335, "B": 108, "C": 34, "grand": 477,
                                  "printed_as": {"A": "335", "grand": "477 ^"}},
            "constituencies_single": {"B": 525, "grand": 2124,
                                      "printed_as": {"B": "525",
                                                     "grand": "2.124"}},
            "constituencies_double": {"B": 118, "grand": 578,
                                      "printed_as": {"B": "118",
                                                     "grand": "578"}},
        },
    },
}

# What each column holds, and which of them count constituencies rather than
# seats. Seats and constituencies are different numbers in 1951 and this
# register never adds one kind to the other.
SEAT_COLUMNS = ("seats", "seats_reserved_sc", "seats_reserved_st")
CONSTITUENCY_COLUMNS = ("constituencies_single", "constituencies_double",
                        "constituencies_triple")
COLUMNS = SEAT_COLUMNS + CONSTITUENCY_COLUMNS

# A figure, with the thousands separator these totals carry (this scan prints
# it as either a comma or a full stop) and the letter-for-digit substitutions
# the OCR makes.
FIGURE = re.compile(r"^([0-9IilO][0-9IilO.,]{0,5})$")
# A cell that is present and empty. The table prints a row of dots or stars
# where a state has no reserved seats, and that must read as nought rather
# than as a figure that went missing.
# Two marks at least, because one is not a cell. The table prints an empty
# cell as a row of them ("...", "\u2022   \u2022   \u2022"), while a single mark is scanner
# dirt that sits between a state's name and its figure, and reading one as
# nought cost the House of the People table its Part A column until this was
# tightened.
ABSENT = re.compile("^(?:[.\u2022*\u00b7\u2014\u25a0\u266f#;'^!]\\s*){2,12}$")
# Where a part's rows stop. On this scan the word is sometimes "\u00abOTAL".
TOTAL_LINE = re.compile(r"[O0]TAL\s", re.I)
# A state's line: whatever wreckage stands in for the ordinal, then the name.
# "S-  Madras.", "q.  West  Bengal", "*0.  Hyderabad", "I.  Asdam  ." and
# "\u25a0».2.  Vindhya  Pradesh" are all real lines from these two pages.
STATE_LINE = re.compile("^[^A-Za-z]*([A-Za-z][A-Za-z.'\\-\u2018\u2019 ]{2,34})$")
# The ordinal is sometimes made of letters this OCR mistook for digits, so it
# survives the leading non-letter strip above and has to come off separately:
# "I." for 1, "S-" for 5, "q." for 9, "II." for 11. It is removed only where
# something is left after it, so a state is never reduced to nothing.
ORDINAL = re.compile(r"^(?:[IilOSqVXx]{1,3}|[0-9]{1,3})[.*\-\u2014]*\s+(?=\S)")
NAME_SLACK = 2

# Modern codes for the states that have one. Eleven of these states were
# dissolved by the States Reorganisation Act, 1956 or afterwards, and are
# carried under their own names with a null code for the same reason as in the
# 1953-55 register: a 1951 Hyderabad seat is not a Telangana seat, and giving
# it a Telangana code would be a claim nobody made.
CODES = {
    "ASSAM": "AS", "BIHAR": "BR", "BOMBAY": "MH", "MADHYA PRADESH": "MP",
    "MADRAS": "TN", "ORISSA": "OR", "PUNJAB": "PB", "UTTAR PRADESH": "UP",
    "WEST BENGAL": "WB", "MYSORE": "KA", "RAJASTHAN": "RJ", "DELHI": "DL",
    "HIMACHAL PRADESH": "HP", "MANIPUR": "MN", "TRIPURA": "TR",
}


class Figure(NamedTuple):
    """A figure, and where in the page's reading order it was found."""
    index: int
    value: int


def normalise(name: str) -> str:
    """A name reduced to the letters that distinguish it from another name.

    Punctuation and spacing go entirely, rather than collapsing to single
    spaces, because this scan prints PEPSU as "P.E.P.S.U." and spaced initials
    would otherwise be five edits from the name. A test proves that no two
    state names of either table come within the allowed slack of each other
    once reduced this way, so the reduction cannot merge two states.
    """
    return re.sub(r"[^A-Z]+", "", name.upper().replace("&", "AND"))


def distance(left: str, right: str) -> int:
    """Levenshtein distance, for names an OCR has damaged by a letter or two."""
    if left == right:
        return 0
    previous = list(range(len(right) + 1))
    for i, a in enumerate(left, 1):
        current = [i]
        for j, b in enumerate(right, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1,
                               previous[j - 1] + (a != b)))
        previous = current
    return previous[-1]


def looks_like(line: str, name: str) -> bool:
    """Whether this line names this state, two letters of damage allowed.

    The slack is bounded by a test proving that no two state names of either
    table are within it of each other, so a tolerance loose enough to rescue
    "Asdam" for Assam still cannot quietly turn one state into another.
    """
    match = STATE_LINE.match(line.strip())
    if match is None:
        return False
    found = normalise(ORDINAL.sub("", match.group(1)))
    if not found:
        return False
    return distance(found, normalise(name)) <= NAME_SLACK


def figure(token: str) -> int | None:
    """A figure, nought for an explicitly empty cell, None for neither."""
    text = token.strip()
    if not text:
        return None
    if ABSENT.match(text):
        return 0
    match = FIGURE.match(text)
    if match is None:
        return None
    digits = re.sub(r"[.,]", "", match.group(1))
    for bad, good in (("I", "1"), ("i", "1"), ("l", "1"), ("O", "0")):
        digits = digits.replace(bad, good)
    return int(digits) if digits.isdigit() else None


def tokens_of(page: Any) -> list[str]:
    return [line.strip() for line in page.get_text().splitlines()
            if line.strip()]


def figures_in_blocks(tokens: list[str]) -> list[Figure]:
    """Every figure on the page, in reading order.

    The Legislative Assemblies table prints its columns as blocks - all the
    names, then all of column one, then all of column two - so a column is a
    stretch of this list, and find_window picks the stretch out by its sum.
    """
    return [Figure(index, value)
            for index, value in ((i, figure(t)) for i, t in enumerate(tokens))
            if value is not None]


def find_window(figures: list[Figure], count: int, anchor: int, after: int,
                ceiling: list[int] | None = None) -> tuple[list[int], int] | None:
    """The first run of `count` adjacent figures after `after` adding to `anchor`.

    "Adjacent" means adjacent in this list of figures, which is what a column
    printed as a block is. Returns the values and the reading-order index the
    run ends at, so the next part is searched for after it and two parts can
    never claim the same figures.

    A run containing the anchor itself is rejected: that figure is the subtotal
    printed at the foot of the column rather than any state's figure, so a run
    straddling it would be arithmetic coincidence rather than a reading.

    `ceiling` is the largest each figure could lawfully be - the state's own
    seat count - and it is not a refinement but a necessity. The sum alone is
    not enough to identify a column, which this scan demonstrates rather than
    merely permits: the first run of seven adjacent figures on the Legislative
    Assemblies page adding to Part B's printed 525 is [1, 27, 136, 48, 4, 243,
    66], which would credit Saurashtra with 243 single-member constituencies
    out of 60 seats, while the column actually printed there is [109, 59, 61,
    40, 120, 50, 86] and adds to 525 as well. A state cannot have more
    constituencies than seats, nor reserve more seats than it has, so the
    ceiling throws the first run out and the search goes on to the second.
    """
    for start in range(len(figures) - count + 1):
        window = figures[start:start + count]
        if window[0].index <= after:
            continue
        values = [f.value for f in window]
        if anchor in values:
            continue
        if ceiling is not None and any(value > limit for value, limit
                                       in zip(values, ceiling)):
            continue
        if sum(values) != anchor:
            continue
        return values, window[-1].index
    return None


def figures_beside_names(tokens: list[str], states: list[str],
                         take: str) -> list[int] | None:
    """One figure per state, from between that state's name and the next one.

    The House of the People table does not print its columns as blocks: each
    name is followed inline by a stray mark and then its figure ("3.  Bombay",
    "*", "45"). Returns None unless every state was found and every one of
    them had a figure, because a column with a hole in it is not a column.

    `take` is "first" or "last", because which one is right is a property of
    the scan rather than of the table and cannot be decided in advance. Assam
    gives ["12"] and the first is right; Orissa gives ["1", "20"], where the
    1 is a stray mark and the first is wrong. Both readings are produced and
    the one that adds to the printed subtotal is the one published - so the
    choice is made by the table's own arithmetic and not by me.
    """
    positions: list[int] = []
    for name in states:
        start = positions[-1] + 1 if positions else 0
        for index in range(start, len(tokens)):
            if looks_like(tokens[index], name):
                positions.append(index)
                break
        else:
            return None
    values: list[int] = []
    for order, index in enumerate(positions):
        if order + 1 < len(positions):
            stop = positions[order + 1]
        else:
            # The last state of a part is bounded by the part's own total
            # line, not by the end of the page. Without that, West Bengal
            # reached past "TOTAL FOR PART" into the grand-total row and was
            # credited with the Union's 314 single-member constituencies.
            stop = next((probe for probe in range(index + 1, len(tokens))
                         if TOTAL_LINE.search(tokens[probe])), len(tokens))
        between = [value for value in
                   (figure(tokens[probe]) for probe in range(index + 1, stop))
                   if value is not None]
        if not between:
            return None
        values.append(between[0] if take == "first" else between[-1])
    return values


def check_anchors(anchors: dict[str, Any],
                  parts: dict[str, list[str]]) -> dict[str, str]:
    """The subtotals transcribed into this file, checked against each other.

    Two checks, and they are the reason the transcription can be trusted at
    all: the parts recorded for a column must add to the grand total recorded
    for it, and the constituency counts must account for the seats, since one
    seat comes from a single-member constituency, two from a double and three
    from a triple. A figure mistyped into this file fails here.
    """
    problems: dict[str, str] = {}
    for column, record in anchors.items():
        subtotals = {part: record[part] for part in parts if part in record}
        if len(subtotals) == len(parts) and "grand" in record:
            if sum(subtotals.values()) != record["grand"]:
                problems[column] = (
                    f"the part subtotals {subtotals} add to "
                    f"{sum(subtotals.values())}, not to the grand total "
                    f"{record['grand']} transcribed for this column")
    single = anchors.get("constituencies_single", {}).get("grand")
    double = anchors.get("constituencies_double", {}).get("grand")
    seats = anchors.get("seats", {}).get("grand")
    if None not in (single, double, seats):
        remainder = (seats - single - 2 * double) % 3
        if remainder or seats - single - 2 * double < 0:
            problems["constituencies_triple"] = (
                f"{single} single and {double} double constituencies account "
                f"for {single + 2 * double} of {seats} seats, leaving "
                f"{seats - single - 2 * double}, which is not a whole number "
                f"of three-member constituencies")
    return problems


def read_table(doc: Any, kind: str) -> dict[str, Any]:
    """One table: every column, each part of it verified by its own subtotal."""
    table = TABLES[kind]
    tokens = tokens_of(doc[table["page"]])
    blocks = figures_in_blocks(tokens)
    reconcile = check_anchors(table["anchors"], table["parts"])
    out: dict[str, Any] = {
        "kind": kind, "page": table["page"], "title": table["title"],
        "anchors_printed_as": {column: record.get("printed_as", {})
                               for column, record
                               in table["anchors"].items()},
        "anchors_that_do_not_reconcile": reconcile,
        "columns": {}, "columns_withheld": {},
    }
    for column in COLUMNS:
        anchors = table["anchors"].get(column)
        if anchors is None:
            out["columns_withheld"][column] = (
                "no subtotal for this column is legible on the scan, so there "
                "is nothing to check a read against and nothing is claimed.")
            continue
        if reconcile.get(column):
            out["columns_withheld"][column] = reconcile[column]
            continue
        got: dict[str, Any] = {}
        after = -1
        # Every column but the first is bounded by the seat counts read for
        # that part, which is why "seats" is first in COLUMNS. Where the seats
        # themselves were withheld there is no bound, and the sum has to stand
        # on its own.
        seats = out["columns"].get("seats", {})
        for part, states in table["parts"].items():
            anchor = anchors.get(part)
            if anchor is None:
                got[part] = {"withheld": (
                    "the subtotal for this part is not legible on the scan, "
                    "so a read of it could not be checked.")}
                continue
            # The blocked shape first, the interleaved one if that finds
            # nothing. Both are tried for both tables rather than one shape
            # being hard-wired per page, because the shape is a property of
            # the scan and not of the table.
            ceiling = (None if column == "seats"
                       else seats.get(part, {}).get("figures"))
            found = find_window(blocks, len(states), anchor, after, ceiling)
            if found is not None:
                values, after = found
                how = ("a run of adjacent figures in reading order adding to "
                       "the subtotal printed for this part")
            else:
                for take in ("first", "last"):
                    beside = figures_beside_names(tokens, states, take)
                    if beside is not None and sum(beside) == anchor:
                        break
                else:
                    beside = None
                if beside is not None:
                    values = beside
                    how = (f"the {take} figure between each state's own name "
                           "and the next state's, the whole adding to the "
                           "subtotal printed for this part")
                else:
                    got[part] = {"withheld": (
                        f"no reading of this part adds to the subtotal "
                        f"{anchor} printed for it, so its figures are not "
                        f"published.")}
                    continue
            # The ceiling again, because the reading taken from beside the
            # names has not been through find_window and must clear the same
            # bar: no state reserves more seats than it holds, and none has
            # more constituencies than seats.
            if ceiling is not None and any(value > limit for value, limit
                                           in zip(values, ceiling)):
                got[part] = {"withheld": (
                    f"the reading {values} adds to the printed subtotal "
                    f"{anchor} but gives some state more than its own seats "
                    f"{ceiling}, which cannot be what the column says.")}
                continue
            got[part] = {"figures": values, "subtotal": anchor,
                         "sum": sum(values), "verified_by": how}
        out["columns"][column] = got
    return out


def build(doc: Any) -> dict[str, Any]:
    tables = {kind: read_table(doc, kind) for kind in TABLES}
    rows: list[dict[str, Any]] = []
    checks: dict[str, Any] = {}
    for kind, table in tables.items():
        anchors = TABLES[kind]["anchors"]
        read: dict[str, int] = {}
        for column, parts in table["columns"].items():
            total = 0
            whole = True
            for part in TABLES[kind]["parts"]:
                record = parts.get(part, {})
                if "figures" not in record:
                    whole = False
                    continue
                total += sum(record["figures"])
            if whole:
                read[column] = total
        checks[kind] = {
            column: {
                "total_read": read.get(column),
                "grand_total_printed": anchors[column]["grand"],
                "agrees": read.get(column) == anchors[column]["grand"],
                "all_parts_read": column in read,
                "note": (
                    "Every part of this column was separately checked against "
                    "the subtotal printed for it. This is the further check "
                    "that those subtotals then add to the figure the table "
                    "prints for the Union as a whole."),
            }
            for column in table["columns"]
        }
        for part, states in TABLES[kind]["parts"].items():
            for order, state in enumerate(states):
                entry: dict[str, Any] = {
                    "election": "1951-52",
                    "house": TABLES[kind]["house"],
                    "part_of_the_union": f"Part {part} State",
                    "state_name": state.title(),
                    "state_code": CODES.get(state),
                }
                published = False
                for column in COLUMNS:
                    record = table["columns"].get(column, {}).get(part, {})
                    figures = record.get("figures")
                    entry[column] = figures[order] if figures else None
                    published = published or figures is not None
                if published:
                    rows.append(entry)
    return {"tables": tables, "rows": rows, "checks": checks}


def write_outputs(built: dict[str, Any]) -> None:
    for path in (REPORT, OUT):
        path.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(
        {"source_id": SOURCE_ID, "document": PDF.name,
         "tables": built["tables"], "checks": built["checks"]},
        indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    OUT.write_text(json.dumps({
        "register": "first_general_election_seats",
        "election": "1951-52",
        "source_id": SOURCE_ID,
        "quality_grade": GRADE,
        "licence_category": "public_domain",
        "what_this_is": (
            "The seats and constituencies of India's first general election, "
            "per state, read from the Election Commission's own statistical "
            "report. It exists to check a parse of the Delimitation of "
            "Parliamentary and Assembly Constituencies Order, 1951, which "
            "carries no serial numbers, states no totals and offers no "
            "cross-check between its two tables, and so cannot be verified "
            "from itself."),
        "what_this_is_not": (
            "Not the First and Second Schedules to the Representation of the "
            "People Act, 1950 as originally enacted. Those were sought first "
            "and are not available: every consolidated copy carries the "
            "schedules as substituted by later delimitations, and no scan of "
            "the 12 May 1950 Gazette was found. These are the figures as they "
            "stood AT THE ELECTION, that is, the 1951 Order as amended up to "
            "polling rather than as originally made. A parse of the Order as "
            "made may legitimately differ from them, and a difference is a "
            "question to look into rather than proof of a bad parse."),
        "seats_are_not_constituencies": (
            "Two-member constituencies were lawful until the Two-Member "
            "Constituencies (Abolition) Act, 1961, so a state's seats and its "
            "constituencies are different numbers. The House of the People's "
            "489 seats sat in 401 constituencies - 314 single, 86 double and "
            "one triple - and the assemblies' 3,283 seats likewise. Both "
            "kinds of figure are recorded here and are never added together."),
        "a_null_is_not_a_nought": (
            "A null figure means this scan yielded no reading that adds to "
            "the subtotal printed for its part, so nothing is claimed. A "
            "nought means the table prints no reserved seats for that state, "
            "which it does with a row of dots."),
        "checks": built["checks"],
        "rows": built["rows"],
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    if not PDF.exists():
        print(f"missing {PDF}", file=sys.stderr)
        return 1
    doc = pymupdf.open(PDF)
    built = build(doc)
    write_outputs(built)
    for kind, table in built["tables"].items():
        for column, check in built["checks"][kind].items():
            print(f"{kind} {column}: "
                  + ("agrees with" if check["agrees"]
                     else f"read {check['total_read']} against")
                  + f" {check['grand_total_printed']} printed")
            for part in TABLES[kind]["parts"]:
                record = table["columns"][column].get(part, {})
                print(f"    Part {part}: "
                      + (f"{record['sum']} = printed {record['subtotal']}"
                         if "figures" in record else "withheld"))
    print(f"rows: {len(built['rows'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
