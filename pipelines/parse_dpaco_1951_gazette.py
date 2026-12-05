"""Read the 1951 delimitation orders from the Gazette issues they were published in.

WHY THIS EXISTS. pipelines/parse_dpaco_1951.py surveyed the Election
Commission's bound compilation of these orders and refused to publish anything
from it: the scan loses column 3 - the total number of seats - on enough rows
that only about three fifths of the seats come through, and in an order with no
serial numbers that column is also the only thing marking where one
constituency ends and the next begins. The conclusion recorded there was that
what would unblock the edition is a better scan, and specifically the Gazette
of India Extraordinary issues the orders were first published in, which
archive.org holds.

That is what this reads, and it works. The same order off the Gazette scan
reads completely and checks out on three counts at once.

HOW THE ISSUES ARE FOUND, because it is not obvious and cost some trial.
archive.org holds 316 items with identifiers of the form in.gazette.e.1951.N,
and N is NOT the gazette's own issue number: in.gazette.e.1951.182 is dated 7
December and is 29 KB. The gazette's number is in the FILENAME inside the item,
as the fourth field - in.gazette.e.1951.231 contains
E-2436-1951-0182-112430.pdf, which is Extraordinary Gazette No. 182 of 18
November 1951. So an issue is located by its date, which the item metadata does
carry, and then confirmed by the number in the filename and by the S.R.O.
number printed on its first page. Every one of these orders is addressable this
way, because the compilation prints the S.R.O. number and the date of each
(Ajmer S.R.O. 1787 of 18 November 1951, Vindhya Pradesh 1755, Delhi 1790).

WHAT MAKES THE READ TRUSTWORTHY. Three checks, and they are independent of one
another:

  the seats read must equal the seats the state is known to have had, from
  schema/v0/first_general_election_seats_1951.json, which comes from the
  Election Commission's own statistical report and not from this document;

  the constituencies must account for the seats - one seat from a
  single-member constituency, two from a double, three from a triple - which
  is an identity internal to the read and catches a lost or doubled row that
  happens to leave the total intact;

  every entry must have a name, an extent and a seat count. An entry missing
  any of the three is not an entry, and a table with one is not published.

For Ajmer all three hold: 24 constituencies, 30 seats, 18 single-member and 6
double-member, and 18 + 2x6 = 30 = the 30 seats Ajmer is independently known
to have had.

A CORROBORATION THAT IS NOT A CHECK. The read gives Ajmer 6 seats reserved for
the Scheduled Castes. The Election Commission's Table 10 yields 6 for Ajmer
too - but that whole Part C column is withheld in the seats register, because
its own figures add to 29 against the 34 printed for them, so it is not
something this archive publishes and cannot be used to verify anything. The
agreement is worth recording and is not counted among the checks above.

WHAT THE GAZETTE SCAN DOES BETTER. It is a different OCR pass over the same
printing, and the count columns survive it. Ajmer-I (South West) is "B 1" in
the compilation's flattened text and 2 seats with 1 reserved in the Gazette
scan's positional read, which the pattern confirms - every two-member
constituency in this order reserves one of its seats. The structure is the
same four or five columns, and the printed column-number row is present.

TWO ARTEFACTS OF THIS PRINTING THAT HAD TO BE HANDLED. Names are sometimes
letter-spaced, so Kekri arrives as the five words "K e k r i" and has to be
rejoined; and a constituency's figures sometimes sit on the text row above its
name rather than beside it, so an entry is assembled from a block of rows
rather than from one row.

THE COLUMN COUNT IS READ OFF THE ORDER, NOT ASSUMED. Ajmer's recital speaks of
"the number of seats, if any, reserved for the Scheduled Castes" and says
nothing of the Scheduled Tribes, and its table accordingly has four columns
rather than five. An order whose recital mentions the Tribes has a fifth
column. Getting this from the recital matters because a four-column table read
as five puts the Scheduled Caste figures in the Scheduled Tribe column, and
the result would be wrong about reservation while remaining perfectly
well-formed.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipelines"))

import delimitation_common as C  # noqa: E402

SOURCE_ID = "in-gazette-extraordinary-1951-delimitation"
GRADE = "B"
EDITION = "1951"
RAW = ROOT / "data" / "raw" / "gazette_1951"
REFEREE = ROOT / "schema" / "v0" / "first_general_election_seats_1951.json"
OUT = ROOT / "schema" / "v0" / "ac_1951_gazette_register.json"
REPORT = ROOT / "docs" / "dpaco_1951_gazette_parse_report.json"

# The issues read so far. One entry per state order, keyed by the state name
# the seats register uses. `archive_item` and `archive_file` are enough to
# fetch it again; `gazette_number` and `sro` are what the document says about
# itself and are checked against its own first page.
ISSUES: dict[str, dict[str, Any]] = {
    "AJMER": {
        "local": "ajmer_1951_sro1787_gazette_182.pdf",
        "archive_item": "in.gazette.e.1951.231",
        "archive_file": "E-2436-1951-0182-112430.pdf",
        "sha256": "d9ff05706e93217ffe590cd13fffcd0e022b813249638a7c06daaaa8991f3e29",
        "gazette_number": 182,
        "gazette_date": "1951-11-18",
        "sro": "1787",
        "house": "ac",
        "state_code": None,
        "order_title": "Delimitation of Assembly Constituencies (Ajmer) "
                       "Order, 1951",
        "made_under": "section 4(2) of the Government of Part C States Act, "
                      "1951",
    },
}

# What the first page must say about itself, so a wrong issue cannot be read
# as a right one.
SRO_LINE = re.compile(r"S\.?\s?R\.?\s?O\.?\s*,?\s*(\d{3,5})")
GAZETTE_NUMBER = re.compile(r"\bN[o0]\.?\s*(\d{2,4})\s*\]")
# Whether the order reserves seats for the Scheduled Tribes as well as the
# Scheduled Castes, which is what decides the table's column count.
TRIBES = re.compile(r"Scheduled\s+Tribes", re.I | re.S)
# Where the table stops.
APPENDIX = re.compile(r"^[^a-z]*\bAPPENDIX\b", re.M)
# The column headings, which mark a table page.
NAME_HEAD = re.compile(r"\bName\s*[.,']{0,2}\s*of\s+C[o0]nstitu", re.I | re.S)

# How far across the page the count columns begin, as a share of the width.
# These are narrow gazette pages and all the count columns sit in the last
# fifth of the measure.
COUNT_BAND = 0.78
# A seat or reservation figure, with the letters this OCR puts in place of
# digits. X for ten is not a possibility here, but a capital I or X standing
# for 1 is: Kekri's reserved seat prints as "X".
FIGURE = re.compile(r"^[\[\(]?\s*([0-9IilOXx]{1,2})\s*[.,;:\]\)]?$")
# A cell that is present and empty: the table prints a pair of dots where a
# constituency reserves nothing.
EMPTY = re.compile(r"^[.•*·—\-‘’'^\s<>]{1,8}$")
# The most seats any constituency of this era held.
MAX_SEATS = 3
# A name cell that is no name: the printed column-number row falls inside the
# name column, and so does a folio.
NOT_A_NAME = re.compile(r"^[0-9IilO\s.,;:()\[\]\-]*$")


def digits(token: str) -> int | None:
    """A figure, or None. An explicitly empty cell is nought."""
    text = token.strip()
    if not text:
        return None
    if EMPTY.match(text):
        return 0
    match = FIGURE.match(text)
    if match is None:
        return None
    value = match.group(1)
    for bad, good in (("I", "1"), ("i", "1"), ("l", "1"), ("O", "0"),
                      ("X", "1"), ("x", "1")):
        value = value.replace(bad, good)
    if not value.isdigit():
        return None
    return int(value)


def join_name(cell: str) -> str:
    """A name cell's words, with letter-spacing undone.

    This printing letter-spaces some names, so Kekri arrives as the five
    words "K e k r i". A run of two or more single-character words is joined
    up; anything longer is left alone, because a genuine one-letter word in
    an Indian constituency name of this period does not occur but an initial
    might, and joining only runs of two or more leaves those untouched.
    """
    words = cell.split()
    out: list[str] = []
    run: list[str] = []
    for word in words:
        if len(word) == 1 and word.isalpha():
            run.append(word)
            continue
        if len(run) >= 2:
            out.append("".join(run))
        elif run:
            out.extend(run)
        run = []
        out.append(word)
    if len(run) >= 2:
        out.append("".join(run))
    elif run:
        out.extend(run)
    return clean_name(" ".join(out))


# A hyphen at a line break, which is a hyphen followed by a space and then a
# lower-case letter. Joining those is mechanical and is what this archive
# already does to the prose of the other editions; it is not a correction of
# the name. "Ajmer-VI (Dhai-Din-Ka- Jhopra)" is one word broken over a line.
LINE_BREAK_HYPHEN = re.compile(r"-\s+(?=[a-z])")
# Leader dots and scanner dirt at either end of a cell. Trailing rubbish is
# stripped because it is demonstrably not part of the name - the table sets
# leader dots between a short name and its extent - while anything inside the
# name is left exactly as the scan gave it and flagged instead.
EDGE_RUBBISH = re.compile(r"^[^0-9A-Za-z(]+|[^0-9A-Za-z)]+$")


def clean_name(text: str) -> str:
    """A name with its line breaks joined and its edges cleared of dirt."""
    joined = LINE_BREAK_HYPHEN.sub("-", " ".join(text.split()))
    return C.tidy_name(EDGE_RUBBISH.sub("", joined))


def stitch(left: str, right: str) -> str:
    """Two fragments of one cell that were printed on different rows.

    A fragment ending in a hyphen was broken at a line end, so the halves
    join with nothing between them; otherwise they join with a space. Whether
    the hyphen itself survives is decided the way the rest of this archive
    decides it, by the case of what follows: a lower-case continuation means
    the hyphen only marked the break and goes ("Munici-" + "pality"), while a
    capital means the word was hyphenated anyway and the printing broke it at
    its own hyphen ("Dhai-Din-Ka-" + "Jhopra)", "BEAWAR SUB-" + "DIVISION").

    Deciding this on the row break rather than on the text is the point.
    Stripping the trailing hyphen as dirt before the halves were joined is how
    this printed "Dhai-Din-Ka Jhopra" for one revision, and keeping it
    unconditionally is how it printed "Munioi-pality" for the next.
    """
    left, right = left.strip(), right.strip()
    if not left:
        return right
    if not right:
        return left
    if left.endswith("-"):
        if right[:1].islower():
            return left[:-1] + right
        return left + right
    return left + " " + right


def table_pages(doc: Any) -> list[int]:
    """The pages carrying the table, the appendix excluded."""
    out: list[int] = []
    for number, page in enumerate(doc):
        text = page.get_text()
        if APPENDIX.search(text):
            break
        if NAME_HEAD.search(text):
            out.append(number)
    return out


def column_count(doc: Any) -> int:
    """Four columns, or five where the order reserves for the Tribes too."""
    opening = "".join(doc[page].get_text() for page in range(min(2, len(doc))))
    return 5 if TRIBES.search(opening) else 4


def identify(doc: Any, issue: dict[str, Any]) -> dict[str, Any]:
    """What the document says about itself, against what it was fetched as."""
    first = doc[0].get_text()
    sro = SRO_LINE.search(first)
    number = GAZETTE_NUMBER.search(first)
    return {
        "sro_printed": sro.group(1) if sro else None,
        "sro_expected": issue["sro"],
        "sro_agrees": bool(sro) and sro.group(1) == issue["sro"],
        "gazette_number_printed": int(number.group(1)) if number else None,
        "gazette_number_expected": issue["gazette_number"],
        "gazette_number_agrees": (bool(number)
                                  and int(number.group(1))
                                  == issue["gazette_number"]),
    }


ALPHANUMERIC = re.compile(r"[0-9A-Za-z]")
# A printed column number, and the fewest of them a row must hold before that
# row is taken for the column-number row rather than for data.
COLUMN_NUMBER = re.compile(r"^[\[\(]?[0-9IilO]{1,2}[.,;:\]\)]?$")
MIN_COLUMN_NUMBERS = 2
# The narrowest white band that may be taken for a column boundary.
MIN_BAND = 3.0


def start_of_data(page: Any) -> float:
    """The y below which this page's constituencies start.

    Below the stacked column headings, and then below the printed
    column-number row as well, which matters more than it sounds. On the
    second Ajmer page the printed "3" sits at x=376 while that column's
    figures sit at x=387, so leaving the number row in the measurement moves
    the column's left edge eleven points to the left, closes the white band
    between the extent and the figures to under two points, and the boundary
    is then not found at all.

    Only a row of column numbers is skipped, not a row of stray marks: the
    marks cannot define a column anyway, since the band measurement ignores
    anything without a letter or a digit in it, and skipping them was eating
    the first line of a district heading.
    """
    start_y = C._header_bottom(page)
    rows: dict[int, list[Any]] = {}
    for word in page.get_text("words"):
        if word[1] > start_y:
            rows.setdefault(int(word[1] / C.ROW_HEIGHT), []).append(word)
    for key in sorted(rows):
        tokens = [word[4].strip() for word in rows[key]]
        numbers = [token for token in tokens if COLUMN_NUMBER.match(token)]
        plain = [token for token in tokens if not ALPHANUMERIC.search(token)]
        if (len(numbers) >= MIN_COLUMN_NUMBERS
                and len(numbers) + len(plain) == len(tokens)):
            start_y = max(start_y, max(word[3] for word in rows[key]))
            continue
        break
    return start_y


def white_bands(words: list[Any]) -> list[tuple[float, float]]:
    """The vertical white bands of a page: where no word lies at all.

    This replaces ranking the gaps between word STARTS, which does not work
    on these pages and fails in a way worth recording. The name column is
    wide and sparsely filled, so it contains large internal gaps: on the
    first Ajmer page the widest gap between word starts is the 28 points
    between "Ajmer-I" and "(South West)", which beats the 12 points between
    the names and the extents. Ranked by width, the name/extent boundary came
    out at x=83, in the middle of the first word of every name.

    A column boundary cannot cut through a word, and that is the whole fix:
    measuring the white space between word BOXES rather than between their
    starts, the "gap" at 83 does not exist, because the word beginning at 69
    runs through it. Words with no letter or digit in them are left out, since
    a stray mark or a dot leader cannot define a column and one of them -
    a single bullet at x=395 on the second page - otherwise bridged two count
    columns into one.
    """
    spans = sorted((word[0], word[2]) for word in words
                   if ALPHANUMERIC.search(word[4]))
    out: list[tuple[float, float]] = []
    current: list[float] | None = None
    for left, right in spans:
        if current is None:
            current = [left, right]
            continue
        if left <= current[1]:
            current[1] = max(current[1], right)
            continue
        out.append((current[1], left))
        current = [left, right]
    return [(a, b) for a, b in out if b - a >= MIN_BAND]


def grid(page: Any, columns: int) -> tuple[list[float], float] | None:
    """This page's column boundaries, and the y its data starts below.

    The boundaries are the middles of the widest white bands, one per
    boundary the table needs. Taking the widest rather than all of them
    matters because a page may show a further band - a short extent column on
    a page of brief entries leaves white space that is not a boundary - and
    the content witness in `witness` then has to agree that each column holds
    what that column of the table holds.
    """
    start_y = start_of_data(page)
    words = [w for w in page.get_text("words") if w[1] > start_y]
    usable = C._measurable(words,
                           foot=float(page.rect.height) * C.FOOT_MARGIN)
    if not usable:
        return None
    bands = white_bands(usable)
    if len(bands) < columns - 1:
        return None
    widest = sorted(bands, key=lambda band: band[1] - band[0],
                    reverse=True)[:columns - 1]
    boundaries = sorted((a + b) / 2 for a, b in widest)
    if any(a >= b for a, b in zip(boundaries, boundaries[1:])):
        return None
    return boundaries, start_y


# How far apart two words may be vertically and still be on one row. The text
# lines of these tables are about ten points apart, so five separates them
# cleanly while holding together a line whose words sit a point or two out.
ROW_TOLERANCE = 5.0


def read_rows(page: Any, boundaries: list[float],
              start_y: float) -> list[C.Cells]:
    """A page's rows, split into cells, grouped by how close together they are.

    This does what delimitation_common.read_cells does but groups the words
    into rows by proximity rather than by dropping each into a fixed-height
    bucket, and the difference is not cosmetic. Nayanagar's seat figure is
    printed at y=497 and its name at y=498. Those are plainly one row, but
    they fall either side of a bucket edge, so the figure was attributed to
    the row above and the name - now figureless - was taken for the wrapped
    tail of Masuda's. Two constituencies became one, Ajmer read 29 seats
    instead of 30, and the referee caught it.
    """
    words = [w for w in page.get_text("words") if w[1] > start_y]
    if not words:
        return []
    out: list[C.Cells] = []
    current: list[Any] = []
    anchor = None
    for word in sorted(words, key=lambda w: (w[1], w[0])):
        if anchor is None or word[1] - anchor <= ROW_TOLERANCE:
            if anchor is None:
                anchor = word[1]
            current.append(word)
            continue
        out.append(_as_cells(current, boundaries))
        current = [word]
        anchor = word[1]
    if current:
        out.append(_as_cells(current, boundaries))
    return [row for row in out if any(cell.strip() for cell in row.cells)]


def _as_cells(words: list[Any], boundaries: list[float]) -> C.Cells:
    cells = [""] * (len(boundaries) + 1)
    for word in sorted(words, key=lambda w: w[0]):
        index = sum(1 for boundary in boundaries if word[0] >= boundary)
        cells[index] = (cells[index] + " " + word[4]).strip()
    return C.Cells(min(word[1] for word in words), tuple(cells))


def witness(rows: list[Any], columns: int) -> dict[str, Any]:
    """Does each measured column hold what that column of the table holds?

    Column 0 names a constituency, so it is mostly letters; column 1 states
    its extent, so it is long; every column after that holds a seat count, so
    it is a digit or two or nothing. A column that is empty on a page
    abstains. This is the same test the rest of this archive applies, less the
    serial column these tables do not have, and it exists because a grid one
    column out reads the Scheduled Caste figure as the Scheduled Tribe one and
    produces an answer that is wrong about reservation and perfectly
    well-formed.
    """
    if not rows:
        return {"confirmed": False, "why": "no rows"}
    names = [row.cells[0] for row in rows if row.cells[0].strip()]
    lettered = sum(1 for cell in names
                   if sum(ch.isalpha() for ch in cell) > sum(
                       ch.isdigit() for ch in cell))
    extents = [row.cells[1] for row in rows if row.cells[1].strip()]
    mean = (sum(len(cell) for cell in extents) / len(extents)
            if extents else None)
    shares: list[float | None] = []
    for index in range(2, columns):
        cells = [row.cells[index].strip() for row in rows
                 if row.cells[index].strip()]
        shares.append(None if not cells else
                      sum(1 for cell in cells if digits(cell) is not None)
                      / len(cells))
    judged = [share for share in shares if share is not None]
    return {
        "confirmed": bool(names) and lettered / len(names) >= 0.8
        and mean is not None and mean >= 9.0
        and bool(judged) and all(share >= 0.7 for share in judged),
        "name_cells_mostly_letters": (round(lettered / len(names), 3)
                                      if names else None),
        "extent_mean_characters": None if mean is None else round(mean, 1),
        "count_column_numeric_shares": [None if s is None else round(s, 3)
                                        for s in shares],
    }


def blocks(rows: list[Any], columns: int) -> list[dict[str, Any]]:
    """The rows cut into constituencies.

    A block opens at a row whose name cell holds something that could be a
    name, and runs to the row before the next such. Its figures are gathered
    from anywhere inside it, because this printing sometimes sets a
    constituency's seat count on the text row above its name rather than
    beside it.

    Two kinds of row open nothing. A heading - "AJMER CITY", "BEAWAR
    SUB-DIVISION" - is in capitals with no extent and no figures, and names
    the division the constituencies beneath it sit in; it is carried as
    context rather than dropped. And a row whose name cell is only digits and
    punctuation is the printed column-number row or a folio.

    A block with no seat count is merged into the one before it, because that
    is what a wrapped name looks like. A block with no seat count and nothing
    before it is reported, not merged, so that it is visible rather than lost.
    """
    opened: list[dict[str, Any]] = []
    district = None
    # True when the last row was not a heading, so the next heading starts a
    # new division rather than continuing the previous one.
    heading_broken = True
    for row in rows:
        name = row.cells[0].strip()
        extent = row.cells[1].strip()
        figures = [digits(cell) for cell in row.cells[2:columns]]
        has_figure = any(value is not None and value > 0 for value in figures)
        if name and not extent and not has_figure and not name.islower():
            letters = [ch for ch in name if ch.isalpha()]
            if letters and not any(ch.islower() for ch in letters):
                # A heading may be set over two or three lines - "BEAWAR
                # SUB-" then "DIVISION", "AJMER AND KEKRI" then
                # "SUB-DIVISIONS." - so consecutive heading rows accumulate
                # into one division name instead of each replacing the last,
                # which left six constituencies filed under "DIVISION".
                piece = join_name(name)
                district = (piece if heading_broken
                            else (district + " " + piece).strip()
                            if district and not heading_broken else piece)
                heading_broken = False
                continue
        heading_broken = True
        if name and NOT_A_NAME.match(name):
            continue
        if name and not NOT_A_NAME.match(name):
            opened.append({"district": district, "name_cell": name,
                           "extent_cell": extent, "figures": [figures],
                           "y": row.y})
            continue
        if opened:
            opened[-1]["extent_cell"] = stitch(
                opened[-1]["extent_cell"], extent)
            opened[-1]["figures"].append(figures)
    out: list[dict[str, Any]] = []
    for block in opened:
        gathered: list[int | None] = []
        for index in range(columns - 2):
            found = None
            for figures in block["figures"]:
                if index < len(figures) and figures[index] is not None:
                    found = figures[index]
                    break
            gathered.append(found)
        name = join_name(block["name_cell"])
        entry = {"district": block["district"],
                 "name": name,
                 "name_ocr_suspect": C.ocr_suspect(name),
                 "extent": " ".join(block["extent_cell"].split()),
                 "seats": gathered[0] if gathered else None,
                 "seats_reserved_sc": gathered[1] if len(gathered) > 1 else None,
                 "seats_reserved_st": gathered[2] if len(gathered) > 2 else None}
        if entry["seats"] in (None, 0) and out:
            # A wrapped name. Fold it into the entry above, joining on the
            # raw cells rather than the cleaned names, so a line-break hyphen
            # is still there to be joined on.
            previous = out[-1]
            previous["name_cell"] = stitch(previous["name_cell"],
                                           block["name_cell"])
            previous["extent_cell"] = stitch(previous["extent_cell"],
                                             block["extent_cell"])
            continue
        entry["name_cell"] = block["name_cell"]
        entry["extent_cell"] = block["extent_cell"]
        out.append(entry)
    for entry in out:
        entry["name"] = join_name(entry.pop("name_cell"))
        entry["name_ocr_suspect"] = C.ocr_suspect(entry["name"])
        entry["extent"] = " ".join(
            LINE_BREAK_HYPHEN.sub("-", entry.pop("extent_cell")).split())
    return out


def referee(state: str, house: str) -> dict[str, Any] | None:
    if not REFEREE.exists():
        return None
    rows = json.loads(REFEREE.read_text(encoding="utf-8"))["rows"]
    wanted = "Legislative Assembly" if house == "ac" else "House of the People"
    for row in rows:
        if (row["house"] == wanted
                and row["state_name"].upper() == state.upper()):
            return row
    return None


def judge(entries: list[dict[str, Any]], known: dict[str, Any] | None,
          identity: dict[str, Any], pages_read: list[int],
          pages_refused: list[int]) -> dict[str, Any]:
    """Whether this table may be published, and on what evidence."""
    seats = sum(entry["seats"] or 0 for entry in entries)
    by_size = {size: sum(1 for entry in entries if entry["seats"] == size)
               for size in (1, 2, 3)}
    accounted = by_size[1] + 2 * by_size[2] + 3 * by_size[3]
    complete = [entry for entry in entries
                if entry["name"] and entry["extent"] and entry["seats"]]
    checks = {
        "the document identifies itself as the issue it was fetched as":
            identity["sro_agrees"] and identity["gazette_number_agrees"],
        "every entry has a name, an extent and a seat count":
            len(complete) == len(entries) and bool(entries),
        "the constituencies account for the seats": accounted == seats,
        "the seats are the seats this state is known to have had":
            known is not None and known.get("seats") == seats,
        "no constituency holds more than three seats":
            all(0 < (entry["seats"] or 0) <= MAX_SEATS for entry in entries),
        "no constituency reserves more seats than it holds":
            all((entry["seats_reserved_sc"] or 0)
                + (entry["seats_reserved_st"] or 0) <= (entry["seats"] or 0)
                for entry in entries),
        "every table page was read on a grid its own content confirms":
            bool(pages_read) and not pages_refused,
    }
    return {
        "published": all(checks.values()),
        "checks": checks,
        "constituencies": len(entries),
        "seats": seats,
        "seats_expected": None if known is None else known.get("seats"),
        "single_member": by_size[1], "double_member": by_size[2],
        "triple_member": by_size[3],
        "seats_reserved_sc": sum(entry["seats_reserved_sc"] or 0
                                 for entry in entries),
        "seats_reserved_st": sum(entry["seats_reserved_st"] or 0
                                 for entry in entries),
        "entries_missing_something": [
            entry["name"] for entry in entries if entry not in complete],
    }


def read_issue(state: str, issue: dict[str, Any]) -> dict[str, Any]:
    path = RAW / issue["local"]
    if not path.exists():
        return {"state_name": state.title(), "error": f"missing {path.name}"}
    checksum = hashlib.sha256(path.read_bytes()).hexdigest()
    doc = pymupdf.open(path)
    columns = column_count(doc)
    pages = table_pages(doc)
    identity = identify(doc, issue)
    rows: list[Any] = []
    measured: list[int] = []
    witnesses: dict[str, Any] = {}
    refused: list[int] = []
    for number in pages:
        found = grid(doc[number], columns)
        if found is None:
            refused.append(number)
            witnesses[str(number)] = {"confirmed": False,
                                      "why": "no grid measured"}
            continue
        here = read_rows(doc[number], found[0], found[1])
        seen = witness(here, columns)
        seen["boundaries"] = [round(x, 1) for x in found[0]]
        witnesses[str(number)] = seen
        if not seen["confirmed"]:
            refused.append(number)
            continue
        measured.append(number)
        rows.extend(here)
    entries = blocks(rows, columns)
    verdict = judge(entries, referee(state, issue["house"]), identity,
                    measured, refused)
    return {
        "state_name": state.title(),
        "state_code": issue["state_code"],
        "house": "Legislative Assembly" if issue["house"] == "ac"
                 else "House of the People",
        "order_title": issue["order_title"],
        "made_under": issue["made_under"],
        "gazette": f"Gazette of India Extraordinary No. "
                   f"{issue['gazette_number']}, Part II Section 3, "
                   f"{issue['gazette_date']}, S.R.O. {issue['sro']}",
        "archive_item": issue["archive_item"],
        "archive_file": issue["archive_file"],
        "checksum_sha256": checksum,
        "checksum_agrees": checksum == issue["sha256"],
        "columns": columns,
        "columns_decided_by": (
            "the order's own recital: it reserves seats for the Scheduled "
            + ("Castes and the Scheduled Tribes, so the table has five "
               "columns." if columns == 5 else
               "Castes only and says nothing of the Tribes, so the table has "
               "four columns and there is no Scheduled Tribe column to "
               "read.")),
        "pages": len(doc),
        "table_pages": pages,
        "table_pages_measured": measured,
        "table_pages_refused": refused,
        "page_witnesses": witnesses,
        "identity": identity,
        "verdict": verdict,
        "entries": entries,
    }


def build() -> dict[str, Any]:
    read = {state: read_issue(state, issue)
            for state, issue in ISSUES.items()}
    return {
        "source_id": SOURCE_ID,
        "edition": EDITION,
        "states_read": sorted(read),
        "states_published": sorted(
            state for state, record in read.items()
            if record.get("verdict", {}).get("published")),
        "orders": read,
    }


def write_outputs(built: dict[str, Any]) -> None:
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(built, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    rows: list[dict[str, Any]] = []
    for state, record in sorted(built["orders"].items()):
        if not record.get("verdict", {}).get("published"):
            continue
        for order, entry in enumerate(record["entries"], start=1):
            rows.append({
                "edition": EDITION,
                "house": record["house"],
                "state_name": record["state_name"],
                "state_code": record["state_code"],
                "position_in_order": order,
                "district_or_division": entry["district"],
                "constituency_name": entry["name"],
                "constituency_name_ocr_suspect": entry["name_ocr_suspect"],
                "extent": entry["extent"],
                "seats": entry["seats"],
                "seats_reserved_sc": entry["seats_reserved_sc"],
                "seats_reserved_st": entry["seats_reserved_st"],
                "legal_order": record["order_title"],
                "gazette": record["gazette"],
            })
    OUT.write_text(json.dumps({
        "register": "ac_1951_gazette",
        "edition": EDITION,
        "source_id": SOURCE_ID,
        "quality_grade": GRADE,
        "licence_category": "public_domain",
        "what_this_is": (
            "Constituencies of the 1951 delimitation, read from the Gazette "
            "of India Extraordinary issues the Presidential orders were "
            "published in rather than from the Election Commission's bound "
            "compilation. The compilation's scan loses the seat-count column "
            "on enough rows that nothing from it could be published; see "
            "docs/dpaco_1951_parse_report.json. The Gazette scans are a "
            "different OCR pass over the same printing and the column "
            "survives them."),
        "how_a_state_is_verified": (
            "Three independent checks, all of which must hold. The seats read "
            "must equal the seats the state is independently known to have "
            "had, from schema/v0/first_general_election_seats_1951.json. The "
            "constituencies must account for the seats, one from a single "
            "member, two from a double, three from a triple. And every entry "
            "must have a name, an extent and a seat count. A state failing "
            "any of them is absent from this register rather than partly in "
            "it."),
        "a_null_reservation_is_not_a_nought": (
            "A nought in a reservation column means the table printed its "
            "nil marker - these tables print a pair of dots - and a null "
            "means the cell came back blank, so nothing is claimed for it. "
            "The distinction is kept rather than flattened, which means the "
            "total of a reservation column is a lower bound. Unlike the "
            "seats, the reservation figures have no independent referee: the "
            "Election Commission's Table 10 yields 6 reserved seats for "
            "Ajmer, agreeing with what is read here, but that whole Part C "
            "column is withheld in the seats register because its own "
            "figures add to 29 against the 34 printed for them, so it "
            "corroborates and does not verify."),
        "names_are_not_corrected": (
            "Names are given as the scan yields them. Line-break hyphens are "
            "joined and leader dots and dirt are stripped from the ends of a "
            "cell, both mechanical; nothing inside a name is altered. Where "
            "a name carries the fingerprints of OCR damage it is flagged by "
            "constituency_name_ocr_suspect rather than guessed at, and that "
            "flag is a heuristic: it catches a stray glyph but not a letter "
            "swapped for another, so this edition still prints Ajmer-m for "
            "Ajmer-III and Nnyanagar for Nayanagar."),
        "position_is_not_a_serial": (
            "These orders carry no serial numbers. position_in_order is where "
            "the entry falls in the order as printed, which is useful for "
            "citation and is not a number the document assigns. Nothing in "
            "this archive should treat it as one."),
        "seats_are_not_constituencies": (
            "Two-member constituencies were lawful until the Two-Member "
            "Constituencies (Abolition) Act, 1961, so a state's seats and "
            "its constituencies are different numbers. Ajmer's 30 seats sit "
            "in 24 constituencies, 18 single-member and 6 double-member. The "
            "seats column holds the seats of that constituency and is never "
            "assumed to be one."),
        "states_published": built["states_published"],
        "states_read": built["states_read"],
        "verdicts": {state: record.get("verdict")
                     for state, record in built["orders"].items()},
        "rows": rows,
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    built = build()
    write_outputs(built)
    for state, record in sorted(built["orders"].items()):
        if "error" in record:
            print(f"{state}: {record['error']}")
            continue
        verdict = record["verdict"]
        print(f"{record['state_name']}: {verdict['constituencies']} "
              f"constituencies, {verdict['seats']} seats "
              f"(expected {verdict['seats_expected']}), "
              f"{verdict['single_member']} single + "
              f"{verdict['double_member']} double + "
              f"{verdict['triple_member']} triple, "
              f"{verdict['seats_reserved_sc']} SC, "
              f"{verdict['seats_reserved_st']} ST "
              f"-> {'PUBLISHED' if verdict['published'] else 'withheld'}")
        for check, passed in verdict["checks"].items():
            if not passed:
                print(f"    failed: {check}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
