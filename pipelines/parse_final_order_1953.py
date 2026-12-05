"""Read the Final Order of the first Delimitation Commission, 1953-55.

This is the first delimitation India conducted through a Commission, and the
order it produced is the legal basis of the 1957 general election. The volume
is a bound run of Gazette of India Extraordinary issues: Final Order No. 1 of
17 July 1953, which determines HOW MANY seats each state gets, followed by
twenty-five state orders which say WHAT those seats are.

Three things make this edition different from every edition already read here,
and all three change what can be verified.

MULTI-MEMBER CONSTITUENCIES. The tables carry a "Total number of seats" column
holding 1, 2 or occasionally 3. Two-member constituencies were not abolished
until the Two-Member Constituencies (Abolition) Act, 1961, so counting
constituencies is NOT counting seats: Bihar's 1953 Assembly is 330 seats in
318 constituencies. Every register written here records seats per constituency
and never equates the two.

RESERVATION IS IN COLUMNS, NOT IN NAMES. The later orders mark a reserved seat
by printing "(SC)" after its name, which is why delimitation_common has
reservation_of. This order instead gives each constituency a count of seats
reserved for the Scheduled Castes and another for the Scheduled Tribes. That
is better data - it distinguishes a two-member seat with one reserved place
from a wholly reserved one - and it is read from the columns here.

THE ORDER VERIFIES ITSELF. Final Order No. 1 states, for every state, the
total number of seats in the House of the People and in the Legislative
Assembly and how many of each are reserved. So the registers are not checked
against their own serial numbers alone, as the 1961, 1967 and 1976 registers
are, but against the Commission's own determination of numbers: the seats read
off the state tables must add up to the figure the Commission set. That is a
genuinely independent referee and it is the strongest check in this archive.

What is NOT attempted. The twelve appendix pages of village lists are excluded
rather than parsed, as in every other edition here. The extents are taluks,
tahsils, firkas, thanas and sub-divisions of 1953 districts, so there is no
boundary geometry in this and none is implied.
"""

from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path
from typing import Any, NamedTuple

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipelines.delimitation_common import (  # noqa: E402
    EM,
    FOOT_MARGIN,
    PAGE_NUMBER,
    SERIAL_TOKEN,
    Cells,
    Grid,
    measure_grid,
    column_grid,
    ocr_suspect,
    read_cells,
    repair_serials,
    sequence_check,
    tidy_name,
)

SOURCE_ID = "eci-final-order-delimitation-commission-1953-1955"
GRADE = "C"
EDITION = "1953-1955"
PDF = ROOT / "data" / "raw" / "eci_delimitation" / "final_order_dc_1953_1955.pdf"
AC_OUT = ROOT / "schema" / "v0" / "ac_1953_order_register.json"
PC_OUT = ROOT / "schema" / "v0" / "pc_1953_order_register.json"
REPORT = ROOT / "docs" / "final_order_1953_parse_report.json"

# ---------------------------------------------------------------------------
# Finding the orders
#
# Every state order opens with the same sentence, and it is the only reliable
# marker in the volume. The gazette issue covers, the S.R.O. numbers and the
# "FINAL ORDER NO." headings are all present but none of them is trustworthy:
# the covers are the most heavily damaged pages in the scan ("JTERED No. D.
# 221", "She (Sasctte"), and the order numbers restart and repeat between
# issues exactly as the 1967 volume's do.
DIVIDED = re.compile(
    r"divided\s+for\s+the\s+purpose\s+o[f£]?\s*elections", re.I)
# The state this order divides. Taken from the same page as the sentence above,
# and the LAST such mention at or before it, because these pages routinely
# mention other states first - Andhra's order recites the transfer of part of
# Bellary from Madras to Mysore before it reaches its own name.
STATE_OF = re.compile(
    r"\bStates?\s+of\s+([A-Z][A-Za-z&.\- ]{2,40}?)"
    r"(?=\s+(?:is|shall|will|as|to|and|for|hereby|are)\b|[,.;])")
# The two tables, however they print. The letter A or B is not relied on: it is
# lost or transposed often enough that the word PARLIAMENTARY or ASSEMBLY is
# the only part of the heading worth matching, which is what the 1967 parser
# settled on for the same reason.
# The stem is CONSTITU and not CONSTITUENC because the scan damages the middle
# of the word: Andhra's assembly table is headed "TABLE B-ASSEMBLY
# CONSTITUEKCIES", with a K for the N. Missing it is not a small matter, since
# the assembly heading is also what ENDS the parliamentary table - with it gone
# Andhra's 22 parliamentary seats were read as a 129-entry table running fifty
# pages to the end of the order.
SECTION_HEAD = re.compile(
    r"^[^a-z]*\b(PARLIAMENTARY|ASSEMBLY)\b[^a-z]{0,6}\bC[O0]NSTITU", re.M)
SECTION_KIND = {"PARLIAMENTARY": "pc", "ASSEMBLY": "ac"}
# Case-sensitive, and deliberately so: the word "appendix" occurs in running
# prose, while the heading over a village list is set in capitals. The 1967
# volume taught this one the expensive way - without the boundary Gujarat came
# out with 1,249 assembly seats instead of 168, because every numbered village
# in its appendix reads as a seat.
# SCHEDULE belongs in this list and its absence was a real hole. Andhra's
# village lists are headed "SCHEDULE / SRIKAKULAM DISTRICT", not "APPENDIX",
# and fourteen pages of them sat inside its assembly table's range. They were
# kept out only because those pages happen to have no seat-count columns for
# the grid to find - which is luck, not a boundary.
APPENDIX_LINE = re.compile(
    r"^[^a-z]*\b(APPENDIX|ANNEXURE|SCHEDULE)\b[^a-z]{0,20}$", re.M)

# ---------------------------------------------------------------------------
# The determination of numbers
#
# Final Order No. 1. Paragraph I is the House of the People, paragraph II the
# Legislative Assemblies, and each is a four-column table: the state, its total
# seats, its seats reserved for the Scheduled Castes, its seats reserved for
# the Scheduled Tribes.
# Paragraph II is the Legislative Assembly table, and its opening sentence is
# the one marker on these pages that the scan leaves intact. Paragraph I, the
# House of the People table, is then identified by position: a determination
# table that reads before paragraph II is paragraph I's. Matching paragraph I
# by its own prose was tried and does not work - the words "House of the
# People" are hundreds of characters upstream of its table, on the page before.
ASSEMBLY_PARA = re.compile(
    r"number\s+of\s+seats\s+to\s+be\s+assigned\s+to\s+the\s+Legis\s*-?\s*"
    r"lative\s+Assembly", re.I | re.S)
# How far into the volume Final Order No. 1 can possibly run.
DETERMINATION_PAGES = 30
PART_HEAD = re.compile(r"^\s*Part\s+[ABC]\s+States?\s*[.,]?\s*$", re.I)
# A state's line in the determination table: an optional ordinal, then a name
# which the OCR often letter-spaces ("H y d e r a b a d"), then leader dots.
DET_NAME = re.compile(r"^\s*(?:\d{1,2}\s*[.\-]?\s*)?([A-Za-z][A-Za-z&.'\- ]{2,60}?)\s*[.\s]*$")
# How many rows away from a state's name its figures may be set and still be
# taken as its own. These tables are the worst-aligned pages in the volume:
# on the House table Assam's name and Assam's numbers are two rows apart.
# The determination table's own witness: its last three columns must be counts
# and at least one of the columns before them must hold words.
DET_NUMERIC_SHARE = 0.70
DET_LETTER_SHARE = 0.30

# ---------------------------------------------------------------------------
# Reading the tables

# Six columns is the full table. Five is what some issues print, and it is
# genuinely ambiguous - which of the three count columns is missing cannot be
# told from the page - so a five-column page yields names and extents only and
# its counts are recorded as unread. See seats_from_block.
COLUMNS = (6, 5)
# "Nil", as this scan spells it. Seen: Nil, NU, Na, Nfl, NU, Ni, N0.
NIL = re.compile(r"^[\[\(]?\s*[Nn][A-Za-z0-9]{0,2}\s*[.,;:\]\)]?$")
# A dash, a star or a blot where a figure should be. Means the same as Nil here
# but is recorded separately, because it is not the word.
DASH = re.compile(r"^[-—–.*·�\s]+$")
# A count, with the letters this scan substitutes for digits. Two digits for a
# constituency - no seat in this order returns more than three members, so a
# three-digit cell in a state table is damage, not a reading. The
# determination table is the exception and asks for three: that is where a
# state's whole allotment is printed, and Uttar Pradesh's is 430.
COUNT = re.compile(r"^[\[\(]?\s*([0-9IilO]{1,2})\s*[.,;:\]\)]?$")
COUNT_WIDE = re.compile(r"^[\[\(]?\s*([0-9IilO]{1,3})\s*[.,;:\]\)]?$")

# ---------------------------------------------------------------------------
# The bars a state's part must clear to be published.

# The share of a part's serials that may have been corrected by document order.
MAX_REPAIRED_SHARE = 0.25
# The share of a part's constituencies whose seat count may be unreadable.
MAX_UNREAD_SEATS_SHARE = 0.10
# A part whose seat total differs from the Commission's determination by more
# than this share of it is withheld. It is not zero because the determination
# itself is read off a damaged page; it is small because the whole point of the
# check is that it is tight.
MAX_DETERMINATION_DRIFT = 0.02

# States this order names which have a modern code, and states which do not.
# The second list is the larger one and that is the point: eleven of the
# twenty-five states this order divides were dissolved by the States
# Reorganisation Act, 1956 or afterwards, and no modern code stands for them.
# They are carried under their printed names with state_code null rather than
# forced into a successor state, because a 1955 Hyderabad seat is not an
# Andhra Pradesh seat, a Karnataka seat or a Maharashtra seat.
STATE_ALIASES = {
    "MADRAS": "TN",
    "MYSORE": "KA",
    "BOMBAY": "MH",
    "UTTAR PRADESH": "UP",
    "MADHYA PRADESH": "MP",
    "WEST BENGAL": "WB",
    "ANDHRA": "AP",
    "ASSAM": "AS",
    "BIHAR": "BR",
    "ORISSA": "OR",
    "PUNJAB": "PB",
    "RAJASTHAN": "RJ",
    "DELHI": "DL",
    "HIMACHAL PRADESH": "HP",
    "MANIPUR": "MN",
    "TRIPURA": "TR",
    "JAMMU AND KASHMIR": "JK",
}
DISSOLVED = {
    "HYDERABAD", "MADHYA BHARAT", "SAURASHTRA",
    "PATIALA AND EAST PUNJAB STATES UNION", "TRAVANCORE-COCHIN",
    "AJMER", "BHOPAL", "BILASPUR", "COORG",
    "KUTCH", "VINDHYA PRADESH",
}


class Order(NamedTuple):
    state_name: str
    first_page: int
    last_page: int


def read_pages(doc: Any) -> list[str]:
    """Each page's text, with line-end hyphens closed up.

    Joined only where the next line starts lower-case, which keeps real
    hyphenated names whole - "Travancore-Cochin", "Nowgong-Raha" - while
    closing "Santhabom- moli" and "Narasarao- pet".
    """
    out = []
    for page in doc:
        text = page.get_text()
        while True:
            joined = re.sub(r"([A-Za-z])-[ \t]*\n[ \t]*([a-z])", r"\1\2", text)
            if joined == text:
                break
            text = joined
        out.append(text)
    return out


def _distance(a: str, b: str) -> int:
    """Levenshtein distance, for matching a damaged name to a known one."""
    if a == b:
        return 0
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        current = [i]
        for j, cb in enumerate(b, start=1):
            current.append(min(previous[j] + 1, current[j - 1] + 1,
                               previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


# How many characters of a state's name the scan may have destroyed and still
# have it recognised. Two, because the names this order uses are long and
# mutually distant - the scan gives "Madbya Pradesh" for Madhya Pradesh and
# "Travaneore-Cochin" for Travancore-Cochin - and because no two names in the
# list below are within four edits of each other, so a tolerance of two cannot
# turn one state into another.
NAME_SLACK = 2


def _normalise(name: str) -> str:
    """A state name with the compositor's variations taken out.

    Ampersands, hyphens and stops are the printer's choice, not the state's,
    and they must not be spent out of the edit budget: "TRAVANCORE COCHIN" and
    "TRAVANCORE-COCHIN" are one name, and holding both as known names put two
    entries one edit apart and destroyed the guarantee that a tolerance of two
    characters cannot turn one state into another.
    """
    text = re.sub(r"\s+", " ", name).strip(" ,.").upper()
    text = text.replace("&", " AND ")
    text = re.sub(r"[-–—.]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def canonical_state(state_name: str) -> str:
    """The known state name this one is, damage allowed for."""
    cleaned = _normalise(state_name)
    known = {_normalise(name): name
             for name in list(STATE_ALIASES) + sorted(DISSOLVED)}
    if cleaned in known:
        return known[cleaned]
    scored = sorted((_distance(cleaned, key), key) for key in known)
    if scored and scored[0][0] <= NAME_SLACK:
        return known[scored[0][1]]
    return cleaned


def resolve_code(state_name: str) -> tuple[str | None, str | None]:
    """Map a 1953 state name to a registry code, without guessing."""
    cleaned = re.sub(r"\s+", " ", state_name).strip(" ,.")
    key = canonical_state(cleaned)
    if key in STATE_ALIASES:
        return STATE_ALIASES[key], (
            None if _normalise(key) == _normalise(cleaned) else
            f"the scan prints this state's name as {cleaned!r}; it is "
            f"{key.title()}, matched within {NAME_SLACK} characters.")
    if key in DISSOLVED:
        return None, (
            f"{cleaned} was dissolved by the States Reorganisation Act, 1956 "
            "or afterwards and has no modern state code; its seats are carried "
            "under the name the order gives them."
        )
    return None, f"no registry code resolves the name {cleaned!r}."


def find_orders(pages: list[str]) -> list[Order]:
    """The state orders in this volume, by the sentence each one opens with."""
    starts: list[tuple[int, str]] = []
    for index, text in enumerate(pages):
        divided = DIVIDED.search(text)
        if divided is None:
            continue
        names = [m for m in STATE_OF.finditer(text) if m.start() < divided.end()]
        name = tidy_name(names[-1].group(1)) if names else ""
        starts.append((index, name))
    orders: list[Order] = []
    for position, (page, name) in enumerate(starts):
        last = (starts[position + 1][0] - 1 if position + 1 < len(starts)
                else len(pages) - 1)
        orders.append(Order(name, page, last))
    return orders


def sections(pages: list[str], order: Order) -> dict[str, list[int]]:
    """Which of an order's pages belong to its parliamentary and assembly table.

    A table runs from its own heading to the next heading, to the first
    appendix heading, or to the end of the order, whichever comes first.
    """
    marks: list[tuple[int, str]] = []
    for index in range(order.first_page, order.last_page + 1):
        text = pages[index]
        for match in SECTION_HEAD.finditer(text):
            marks.append((index, SECTION_KIND[match.group(1).upper()]))
        if APPENDIX_LINE.search(text):
            marks.append((index, "appendix"))
    out: dict[str, list[int]] = {"pc": [], "ac": []}
    seen: list[tuple[int, str]] = []
    for page, kind in marks:
        if seen and seen[-1][1] == kind:
            continue
        seen.append((page, kind))
    for position, (page, kind) in enumerate(seen):
        if kind == "appendix":
            continue
        stop = (seen[position + 1][0] if position + 1 < len(seen)
                else order.last_page + 1)
        # Accumulated, not assigned. A table's heading reprints on continuation
        # pages in some issues, so one order yields marks that alternate
        # pc, ac, pc, ac down its length; assigning took the LAST run of each
        # kind and threw the rest away, which left Andhra's assembly table as
        # its final nine pages and its parliamentary table as one.
        out[kind].extend(range(page, min(stop, order.last_page + 1)))
    for kind in out:
        out[kind] = sorted(set(out[kind]))
    return out


# A serial cell, as printed. The cell is not always just the number:
#
#   "2 2"       the scan letter-spaces it, as it letter-spaces names
#   "I I"       the same, with its usual I for 1
#   "21 North"  the name's first word has crossed into the serial column
#
# All three are serials and all three were being lost. A fifth of every part's
# entries went missing this way, which is why no part could clear the 1..N
# contiguity bar: Assam's assembly table read 75 entries against a highest
# serial of 92, and seventeen of the gaps were cells like these.
SERIAL_RUN = re.compile(r"^\s*([0-9IilO](?:\s*[0-9IilO])*)\s*[.,;:\)\]]?\s*(.*)$")


def serial_in_cell(cell: str) -> tuple[int | None, str]:
    """The serial this cell holds, and whatever else was in it."""
    text = cell.strip()
    if not text:
        return None, ""
    match = SERIAL_RUN.match(text)
    if match is None:
        return None, text
    digits = re.sub(r"\s+", "", match.group(1))
    rest = match.group(2).strip()
    # A run of more than three is not a serial; this order's longest is 430.
    if not 1 <= len(digits) <= 3:
        return None, text
    for bad, good in (("I", "1"), ("i", "1"), ("l", "1"), ("O", "0")):
        digits = digits.replace(bad, good)
    if not digits.isdigit() or digits == "0":
        return None, text
    return int(digits), rest


def blocks(rows: list[Cells]) -> list[list[Cells]]:
    """Group a page's rows into one block per constituency.

    A block opens at the row carrying a serial. The difficulty is that the
    serial and the name of the same constituency are usually NOT on one row:
    the two columns are not set on a shared baseline, so a name sits a line
    above or below its own number about as often as beside it. So each block
    may reach back one row for its name, but only where that row has a name and
    the serial's own row does not, and only where the row before has not
    already been claimed. Without the reach-back every second seat loses its
    name; without the two conditions, blocks steal each other's.
    """
    opens = [index for index, row in enumerate(rows)
             if serial_in_cell(row.cells[0])[0] is not None]
    out: list[list[Cells]] = []
    claimed = -1
    for position, index in enumerate(opens):
        following = opens[position + 1] if position + 1 < len(opens) else len(rows)
        reaches_back = (following - 1 > index
                        and rows[following - 1].cells[1].strip()
                        and not rows[following].cells[1].strip()
                        if following < len(rows) else False)
        stop = following - (2 if reaches_back else 1)
        mine = (index - 1 > claimed
                and rows[index - 1].cells[1].strip()
                and not rows[index].cells[1].strip())
        start = index - 1 if mine else index
        if stop < start:
            stop = start
        out.append(rows[start:stop + 1])
        claimed = stop
    return out


def _count(cell: str, wide: bool = False) -> tuple[int | None, bool]:
    """A seat count as printed: (value, was it legible at all)."""
    text = cell.strip()
    pattern = COUNT_WIDE if wide else COUNT
    if not text:
        return None, False
    if NIL.match(text) and not pattern.match(text):
        return 0, True
    if DASH.match(text):
        return 0, True
    match = pattern.match(text)
    if match is None:
        return None, False
    digits = match.group(1)
    for bad, good in (("I", "1"), ("i", "1"), ("l", "1"), ("O", "0")):
        digits = digits.replace(bad, good)
    try:
        return int(digits), True
    except ValueError:
        return None, False


def seats_from_block(block: list[Cells], columns: int) -> dict[str, Any]:
    """The seat counts of one constituency, and whether they were read.

    On a five-column page they are not read at all. Five columns means one of
    the three count columns did not print, and which one cannot be told from
    the page: a column of "1"s is as consistent with a total of one seat as
    with one seat reserved. Guessing would put a reservation on a seat that had
    none, so nothing is recorded and the part is marked accordingly.
    """
    if columns < 6:
        return {"seats": None, "seats_reserved_sc": None,
                "seats_reserved_st": None, "counts_read": False,
                "counts_unread_because":
                    "the page measured five columns, so which of the three "
                    "count columns is absent cannot be told from it"}
    picked: list[tuple[int | None, bool]] = []
    for column in (3, 4, 5):
        value: tuple[int | None, bool] = (None, False)
        for row in block:
            candidate = _count(row.cells[column])
            if candidate[1]:
                value = candidate
                break
        picked.append(value)
    seats, sc, st = (value for value, _legible in picked)
    legible = [legible for _value, legible in picked]
    return {"seats": seats, "seats_reserved_sc": sc, "seats_reserved_st": st,
            "counts_read": all(legible),
            "counts_unread_because": None if all(legible) else
            "one or more count columns was blank or illegible for this entry"}


def read_table(doc: Any, pages: list[str], page_numbers: list[int],
               kind: str) -> dict[str, Any]:
    """Read one state's table into entries, page by page."""
    entries: list[dict[str, Any]] = []
    carried: Grid | None = None
    read_pages_: list[int] = []
    unread_pages: list[int] = []
    witnesses: list[str] = []
    widths: list[int] = []
    # Once an appendix heading is seen, every page after it in this part is
    # appendix too. Skipping only the heading page is not enough: Andhra's
    # village lists run twenty pages past their heading, and the assembly
    # table's heading reprints inside them, so those pages come back round as
    # table pages. Their numbered villages - "5. Mulapeta", "28. Antlavaram" -
    # read as seats exactly as Gujarat's did in the 1967 volume.
    in_appendix = False
    for number in page_numbers:
        page = doc[number]
        if APPENDIX_LINE.search(pages[number]):
            in_appendix = True
        if in_appendix:
            unread_pages.append(number)
            continue
        grid = None
        columns = 0
        for columns in COLUMNS:
            grid = column_grid(
                page, columns,
                carried=carried if (carried is not None
                                    and len(carried.boundaries) == columns - 1)
                else None)
            if grid is not None:
                break
        if grid is None:
            unread_pages.append(number)
            continue
        carried = grid
        read_pages_.append(number)
        witnesses.extend(grid.witnesses)
        widths.append(columns)
        rows = read_cells(page, list(grid.boundaries), grid.start_y)
        # The folio, and only the folio. A row whose whole content is a number
        # is dropped in the bottom margin alone, because everywhere else it is
        # a serial whose name is set on the line above - and most of these
        # entries are typeset that way. Dropping them wherever they occurred
        # cost Assam's assembly table four entries on page 92 by itself.
        foot = float(page.rect.height) * FOOT_MARGIN
        rows = [row for row in rows
                if not (row.y >= foot
                        and PAGE_NUMBER.match(" ".join(row.cells).strip()))]
        for block in blocks(rows):
            serial = None
            strays: list[str] = []
            for row in block:
                value, rest = serial_in_cell(row.cells[0])
                if value is not None and serial is None:
                    serial = value
                if rest:
                    strays.append(rest)
            # Anything left in the serial column belongs to the name: it is
            # there because the name's first word crossed the boundary.
            name = tidy_name(" ".join(strays
                                      + [row.cells[1] for row in block]))
            extent = tidy_name(" ".join(row.cells[2] for row in block))
            entry = {
                "serial": serial,
                "name": name,
                "extent": extent,
                "page": number,
                "columns_measured": columns,
            }
            entry.update(seats_from_block(block, columns))
            entries.append(entry)
    return {
        "entries": entries,
        "pages_read": read_pages_,
        "pages_not_read": unread_pages,
        "appendix_from": (min(n for n in unread_pages
                              if APPENDIX_LINE.search(pages[n]))
                          if any(APPENDIX_LINE.search(pages[n])
                                 for n in unread_pages) else None),
        "grid_witnesses": sorted(set(witnesses)),
        "columns_measured": sorted(set(widths)),
        "kind": kind,
    }


def determination(doc: Any, pages: list[str]) -> dict[str, dict[str, Any]]:
    """The Commission's own determination of numbers, from Final Order No. 1.

    Returns, per state name as printed, the total seats and the seats reserved
    in the House of the People and in the Legislative Assembly. This is the
    referee the registers are checked against, so where a figure cannot be read
    it is left absent rather than filled in.
    """
    found: dict[str, dict[str, Any]] = {}
    assembly_from = next(
        (index for index, text in enumerate(pages[:DETERMINATION_PAGES])
         if ASSEMBLY_PARA.search(text)), None)
    if assembly_from is None:
        return found
    for index in range(DETERMINATION_PAGES):
        if index >= len(pages) or DIVIDED.search(pages[index]):
            break
        rows = _determination_rows(doc[index])
        if not rows:
            continue
        which = "ac" if index >= assembly_from else "pc"
        for name, figures in rows.items():
            name = canonical_state(name)
            if name not in STATE_ALIASES and name not in DISSOLVED:
                continue
            slot = found.setdefault(name, {})
            for key, value in figures.items():
                slot.setdefault(f"{which}_{key}", value)
    return found


def _determination_rows(page: Any) -> dict[str, dict[str, int]]:
    """One page of the determination table: state name to its three figures.

    Read through the same grid and the same block assembly as the state tables,
    because it has the same two faults and worse: the figures are columns that
    have to be measured, and a state's name is set a row away from its own
    numbers as often as beside it. A bespoke row-pairing reader was written for
    these pages first and abandoned: it paired names with whichever figures
    were nearest and had no way to know when it was wrong, which on the House
    of the People table silently gave Andhra 26 seats instead of 196.

    A state is recorded only where its block yields a name and all three
    figures. These are the most damaged pages in the volume and many states do
    not pair cleanly; those simply have no determination here, and their parts
    are then checked on their serials alone.
    """
    # Measured geometry with a witness of its own. column_grid's content
    # witness cannot be used here: it is shaped for the state tables, where
    # column 2 holds an extent of running prose, and on this table column 2
    # holds a number. It therefore refuses every page of the determination.
    # What confirms this table instead is that its last three columns are
    # counts and its first ones are not.
    measured = None
    columns = 0
    for columns in (5, 4):
        measured = measure_grid(page, columns)
        if measured is None:
            continue
        trial = read_cells(page, measured[0], measured[1])
        filled = [[row.cells[index] for row in trial if row.cells[index].strip()]
                  for index in range(columns)]
        counts = filled[columns - 3:]
        names = filled[: columns - 3]
        numeric = all(
            column and sum(1 for cell in column
                           if _count(cell, wide=True)[1]) / len(column)
            >= DET_NUMERIC_SHARE for column in counts)
        # Letter-spacing is closed up before the test, because the scan sets
        # many of these names one character to a word - "H y d e r a b a d" -
        # and no three-letter run survives in them otherwise.
        lettered = any(
            column and sum(1 for cell in column
                           if re.search(r"[A-Za-z]{3}", "".join(cell.split())))
            / len(column) >= DET_LETTER_SHARE for column in names)
        if numeric and lettered:
            break
        measured = None
    if measured is None:
        return {}
    rows = read_cells(page, measured[0], measured[1])
    rows = [row for row in rows if not PART_HEAD.match(" ".join(row.cells).strip())]
    out: dict[str, dict[str, int]] = {}
    for block in blocks(rows):
        words = " ".join(" ".join(row.cells[:columns - 3]) for row in block)
        # Every ordinal, wherever it fell. The list number may be joined
        # before OR after the name, because the grid puts a block's cells
        # together in row order and the name is as often on the row above its
        # own number as on it.
        words = " ".join(w for w in words.split()
                         if not re.match(r"^\d{1,2}[.\-*,]*$", w))
        if words and all(len(w) == 1 for w in words.split()) and len(words.split()) > 3:
            words = "".join(words.split())
        match = DET_NAME.match(words.strip())
        if match is None:
            continue
        name = tidy_name(match.group(1))
        if len(name) < 3:
            continue
        figures: list[int] = []
        for column in range(columns - 3, columns):
            value: int | None = None
            for row in block:
                candidate, legible = _count(row.cells[column], wide=True)
                if legible:
                    value = candidate
                    break
            if value is None:
                break
            figures.append(value)
        if len(figures) < 3:
            continue
        out[name.upper()] = {"seats": figures[0], "reserved_sc": figures[1],
                             "reserved_st": figures[2]}
    return out


def gate(table: dict[str, Any], numbered: list[dict[str, Any]],
         check: dict[str, Any], determined: dict[str, Any] | None,
         kind: str) -> dict[str, Any]:
    """Whether a state's part may be published, with the measured reasons."""
    # Two verdicts, not one. Whether a part's STRUCTURE may be published - its
    # serials, names and extents - is a different question from whether its
    # COUNTS may be, and the archive has always answered them separately: what
    # the scan destroys is characters, not order. A part whose serials run
    # clean but whose seat figures are half illegible is worth publishing
    # without the figures; withholding it entirely would throw away the names
    # and extents of a hundred constituencies to avoid guessing at one digit.
    reasons: list[str] = []
    count_reasons: list[str] = []
    total = len(numbered)
    repaired = sum(1 for e in numbered if e["serial_ocr_repaired"])
    repaired_share = repaired / total if total else 1.0
    unread = sum(1 for e in numbered if not e["counts_read"])
    unread_share = unread / total if total else 1.0
    if not total:
        reasons.append("no entries were read from this part at all.")
    if total and not check["contiguous"]:
        reasons.append(
            f"the serials do not run 1..{check['highest']} without a gap or a "
            f"repeat: {len(check['missing'])} missing, "
            f"{len(check['repeated'])} repeated.")
    if repaired_share > MAX_REPAIRED_SHARE:
        reasons.append(
            f"{repaired_share:.0%} of the serials had to be corrected by "
            f"document order, above the {MAX_REPAIRED_SHARE:.0%} bar.")
    # Appendix pages are excluded on purpose and are not a failure to read.
    # Counting them here penalised the parser for doing the right thing:
    # Andhra's assembly table has twenty pages of village lists after it, and
    # with those in the tally it could never have cleared any bar.
    refused = [n for n in table["pages_not_read"]
               if table["appendix_from"] is None or n < table["appendix_from"]]
    if refused:
        reasons.append(
            f"{len(refused)} of this part's "
            f"{len(table['pages_read']) + len(refused)} table pages yielded "
            "no column grid, so entries on them are absent.")
    seat_sum: int | None = None
    if unread_share > MAX_UNREAD_SEATS_SHARE:
        count_reasons.append(
            f"the seat count is unreadable for {unread_share:.0%} of this "
            f"part's constituencies, above the "
            f"{MAX_UNREAD_SEATS_SHARE:.0%} bar.")
    else:
        seat_sum = sum(e["seats"] or 0 for e in numbered if e["counts_read"])
    agreement: dict[str, Any] = {"determination_available": determined is not None}
    if determined is not None:
        expected = determined.get(f"{kind}_seats")
        agreement["seats_determined"] = expected
        agreement["seats_read"] = seat_sum
        if expected and seat_sum is not None:
            drift = abs(seat_sum - expected) / expected
            agreement["drift"] = round(drift, 4)
            if drift > MAX_DETERMINATION_DRIFT:
                count_reasons.append(
                    f"the seats read add to {seat_sum} against the "
                    f"{expected} the Commission determined for this part, a "
                    f"difference of {drift:.1%}, above the "
                    f"{MAX_DETERMINATION_DRIFT:.0%} bar.")
        for marker, key in (("sc", "reserved_sc"), ("st", "reserved_st")):
            wanted = determined.get(f"{kind}_{key}")
            if wanted is None:
                continue
            got = sum(e[f"seats_reserved_{marker}"] or 0 for e in numbered
                      if e["counts_read"])
            agreement[f"{key}_determined"] = wanted
            agreement[f"{key}_read"] = got
    return {"published": not reasons, "why_withheld": reasons,
            "counts_published": not reasons and not count_reasons,
            "why_counts_withheld": count_reasons,
            "table_pages_refused": refused,
            "appendix_from": table["appendix_from"],
            "serials_repaired": repaired,
            "serials_repaired_share": round(repaired_share, 4),
            "counts_unread": unread,
            "counts_unread_share": round(unread_share, 4),
            "seats_read": seat_sum,
            "determination": agreement}


def build(doc: Any, pages: list[str]) -> dict[str, Any]:
    determined = determination(doc, pages)
    orders = find_orders(pages)
    registers: dict[str, list[dict[str, Any]]] = {"pc": [], "ac": []}
    parts: list[dict[str, Any]] = []
    for order in orders:
        code, note = resolve_code(order.state_name)
        found = sections(pages, order)
        for kind in ("pc", "ac"):
            page_numbers = found[kind]
            if not page_numbers:
                parts.append({
                    "state_name": order.state_name,
                    "state_code": code,
                    "kind": kind,
                    "published": False,
                    "why_withheld": [
                        "no table heading for this part was recognised in this "
                        "order. That the order has no such table and that the "
                        "heading was destroyed by the scan cannot be told "
                        "apart from this text."],
                    "table_heading_recognised": False,
                    "order_pages": [order.first_page, order.last_page],
                })
                continue
            table = read_table(doc, pages, page_numbers, kind)
            numbered = repair_serials(table["entries"])
            check = sequence_check([e["serial"] for e in numbered])
            key = canonical_state(order.state_name)
            verdict = gate(table, numbered, check,
                           determined.get(key), kind)
            record = {
                "state_name": order.state_name,
                "state_code": code,
                "state_code_note": note,
                "kind": kind,
                "table_heading_recognised": True,
                "order_pages": [order.first_page, order.last_page],
                "table_pages": [page_numbers[0], page_numbers[-1]],
                "pages_read": len(table["pages_read"]),
                "pages_not_read": table["pages_not_read"],
                "grid_witnesses": table["grid_witnesses"],
                "columns_measured": table["columns_measured"],
                "constituencies": check["seats"],
                "highest_serial": check["highest"],
                "sequence": check,
                **verdict,
            }
            parts.append(record)
            if not verdict["published"]:
                continue
            counts_ok = verdict["counts_published"]
            for entry in numbered:
                # No reservation is asserted where the counts were withheld.
                # In this order reservation IS the count columns, so a part
                # whose figures were not published has no reservation to state,
                # and saying "GEN" would be an assertion the scan does not
                # support - every seat would appear unreserved.
                reserved = (
                    ("ST" if (entry["seats_reserved_st"] or 0) > 0
                     else "SC" if (entry["seats_reserved_sc"] or 0) > 0
                     else "GEN") if counts_ok and entry["counts_read"] else None)
                registers[kind].append({
                    "edition": EDITION,
                    "state_name": order.state_name,
                    "state_code": code,
                    "serial": entry["serial"],
                    "serial_as_printed": entry["serial_as_printed"],
                    "serial_ocr_repaired": entry["serial_ocr_repaired"],
                    "name": entry["name"],
                    "name_ocr_suspect": ocr_suspect(entry["name"]),
                    "extent": entry["extent"],
                    "seats": entry["seats"] if counts_ok else None,
                    "seats_reserved_sc":
                        entry["seats_reserved_sc"] if counts_ok else None,
                    "seats_reserved_st":
                        entry["seats_reserved_st"] if counts_ok else None,
                    "reservation": reserved,
                    "counts_read": counts_ok and entry["counts_read"],
                    "source_page": entry["page"],
                })
    return {"registers": registers, "parts": parts,
            "determination": determined, "orders": len(orders)}


def coverage(parts: list[dict[str, Any]], kind: str) -> dict[str, Any]:
    mine = [p for p in parts if p["kind"] == kind]
    published = [p for p in mine if p["published"]]
    return {
        "parts_found": len(mine),
        "parts_published": len(published),
        "parts_withheld": len(mine) - len(published),
        "seats": sum(p.get("seats_read") or 0 for p in published),
        "constituencies": sum(p.get("constituencies") or 0 for p in published),
        "note": (
            "Seats and constituencies are different numbers in this edition "
            "and both are given. Two-member constituencies were lawful until "
            "1961, so a state's seat total exceeds its constituency count "
            "wherever it had any. Nor is a state PRESENT here necessarily one "
            "whose every seat was read: the gate tests the serials, the share "
            "of them repaired, the share of seat counts unread and, where the "
            "Commission's determination of numbers could be read, the seat "
            "total against it."),
    }


def write_outputs(built: dict[str, Any]) -> dict[str, Any]:
    report = {
        "source_id": SOURCE_ID,
        "edition": EDITION,
        "document": PDF.name,
        "orders_found": built["orders"],
        "states_determined": len(built["determination"]),
        "parts": built["parts"],
        "determination": built["determination"],
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    for kind, path in (("ac", AC_OUT), ("pc", PC_OUT)):
        rows = sorted(built["registers"][kind],
                      key=lambda r: (r["state_code"] or "zz",
                                     r["state_name"], r["serial"]))
        path.write_text(json.dumps({
            "register": f"{kind}_1953_order",
            "edition": EDITION,
            "source_id": SOURCE_ID,
            "quality_grade": GRADE,
            "licence_category": "public_domain",
            "coverage": coverage(built["parts"], kind),
            "rows": rows,
        }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main() -> int:
    if not PDF.exists():
        print(f"missing {PDF}", file=sys.stderr)
        return 1
    doc = pymupdf.open(PDF)
    pages = read_pages(doc)
    built = build(doc, pages)
    write_outputs(built)
    for kind in ("ac", "pc"):
        summary = coverage(built["parts"], kind)
        print(f"{kind}: {summary['seats']} seats in "
              f"{summary['constituencies']} constituencies across "
              f"{summary['parts_published']} parts "
              f"({summary['parts_withheld']} withheld)")
    print(f"orders {built['orders']} / "
          f"states determined {len(built['determination'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
