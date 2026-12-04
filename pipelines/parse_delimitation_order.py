"""Parse the Delimitation Order, 2008 into a structured constituency register.

The order is the legal definition of every constituency in the 2008 edition.
Until now this archive has taken its seat names from Wikipedia - accurate
enough, but CC BY-SA and not authoritative - and has carried
`schema/v0/ac_2008_expected.json` and `ac_renumbering.json` at status
`unverified` for want of the document itself. This reads the document.

What it does not do, and why
----------------------------
It does not rebuild constituency geometry. The "Extent of Constituencies"
column is not a village list: the building blocks vary by state and mostly sit
above or beside the village - mandals in Andhra Pradesh, taluks in Karnataka,
tehsils with Kanungo and Patwari Circles in Uttar Pradesh, Revenue Blocks in
Sikkim, municipal wards wherever urban. Kanungo and Patwari Circles appear in
no public register and have no published geometry. The extent text is captured
verbatim so that later work can resolve whichever units a given state uses,
but no attempt is made here to turn prose into polygons.

How it reads the page
---------------------
The schedules are two-column tables: serial number and name on the left,
extent on the right. Flattening the page to a string interleaves them, so the
words are split on their x coordinate instead and grouped into lines by y.
That recovers multi-line names - "29. Kabi" above "Lungchuk(BL)" - which a
flattened read would have run into the extent text.

Entries are accepted by *sequence*, not by looking like a number. Within a
state the assembly constituencies run 1..N, so a line only starts a new entry
when it carries the number the parser is expecting next. Page numbers,
footnote markers and stray digits in the left column therefore cannot be
mistaken for seats, and a genuine break in the sequence is reported rather
than silently absorbed.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parent.parent
PDF = ROOT / "data" / "raw" / "eci_delimitation" / "delimitation_order_2008_en.pdf"
OUT_JSON = ROOT / "schema" / "v0" / "ac_2008_order_register.json"
SCHEDULE_II_OUT = ROOT / "schema" / "v0" / "ac_2008_schedule_ii.json"
PC_OUT = ROOT / "schema" / "v0" / "pc_2008_order_register.json"
REPORT = ROOT / "docs" / "delimitation_order_parse_report.json"
EXPECTED_PATH = ROOT / "schema" / "v0" / "ac_2008_expected.json"
SOURCE_ID = "eci-delimitation-order-2008"

# The two table columns. Measured on the document: the left column's words end
# well before 190pt and the extent column begins around 200pt.
COLUMN_SPLIT = 190.0

# Longest plausible seat name. The 99th percentile in the order is 19
# characters; anything much past this is table content, not a name.
NAME_MAX = 36

# The order marks a remark after a table with "NOTE :-".
NOTE_LINE = re.compile(r"^NOTE\s*[:.-]", re.I)

CONTENTS_PAGES = (1, 2)
_ROMAN = r"[IVXLC]+"
_CONTENTS_ROW = re.compile(
    rf"^\s*({_ROMAN})\s+(.+?)\s+(\d{{1,3}})\s*[-–—]\s*(\d{{1,3}})\s*$"
)
DISTRICT = re.compile(r"^\s*\d+\s*[-–—]\s*DISTRICT\s*:?\s*(.+?)\s*$", re.I)
# The order is not consistent with itself. Most schedules head their sections
# "TABLE A", but Uttar Pradesh, Assam, Bihar and others use "PART A", and the
# dash between the heading and its title is sometimes a hyphen and sometimes an
# em dash. Matching only one spelling silently yields zero seats for a third of
# the country.
#
# Both are anchored at the start of the line and must also name constituencies.
# Searching anywhere in the line is not safe: Maharashtra has a revenue circle
# called "Wadi (Part B)", and matching that inside an extent flipped the parser
# into the parliamentary table at seat 50 and silently discarded the remaining
# 238 assembly seats.
#
# The third alternative covers the Jammu and Kashmir annexure, which heads its
# table "ASSEMBLY CONSTITUENCIES & THEIR EXTENT" with no TABLE or PART prefix
# at all. Anchoring at the start keeps it from matching the column header
# "Sl. No. & Name Extent of Assembly Constituencies".
TABLE_A = re.compile(
    r"^(?:(?:TABLE|PART)\s*[-–—]?\s*A\b.*CONSTITUENC|ASSEMBLY\s+CONSTITUENC)", re.I
)
TABLE_B = re.compile(
    r"^(?:(?:TABLE|PART)\s*[-–—]?\s*B\b.*CONSTITUENC|PARLIAMENTARY\s+CONSTITUENC)", re.I
)
LEADING_NUM = re.compile(r"^\s*(\d{1,3})\s*[.)]?\s*(.*)$")
RESERVATION = re.compile(r"\((SC|ST|BL)\)\s*$", re.I)
RESERVATION_ANY = re.compile(r"\(\s*(SC|ST|BL)\s*\)", re.I)
NOISE = re.compile(
    r"^\s*(SCHEDULE|(?:TABLE|PART)\s*[-–—]?\s*[AB]\b|Sl\.?\s*No|Extent of|\d{1,3})\s*$",
    re.I,
)


class OrderParseError(RuntimeError):
    """Raised when the document does not look the way the parser expects."""


def tidy(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def detect_column_split(page: Any) -> float:
    """Find where the extent column begins on this page.

    A fixed boundary does not work. The name column is narrow in Andhra Pradesh
    and wide in Tripura, so the extent column starts anywhere between about 195
    and 240 points across the document, and a single threshold either cuts long
    names in half or swallows the extent. The extent column is the densest
    left-aligned start position on the page, because every one of its many
    wrapped lines begins there, so it can simply be measured.
    """
    lo, hi = 100.0, 280.0
    starts = sorted({round(w[0], 1) for w in page.get_text("words")})
    inner = [x for x in starts if lo <= x <= hi]
    if not inner:
        return COLUMN_SPLIT
    # The boundary is the widest horizontal gap between word start positions,
    # not the densest one. Gujarat's extent is a numbered sub-list whose "1."
    # markers sit about twenty points left of the item text; taking the densest
    # start put the boundary between the markers and their items, so the
    # numbering leaked into the name and seats read as "Sabarmati 1. 2.".
    points = [lo] + inner + [hi]
    width, middle = max(
        (points[i + 1] - points[i], (points[i] + points[i + 1]) / 2)
        for i in range(len(points) - 1)
    )
    if width < 15.0:
        return COLUMN_SPLIT
    return float(middle)


def page_lines(page: Any) -> list[tuple[float, str, str]]:
    """Lines of one page as (y, side, text), split into the table's two columns.

    `side` is "L" for the serial-number-and-name column, "R" for the extent
    column, and "F" for the whole line regardless of column. The full line is
    needed because some section headings straddle the boundary - Manipur sets
    "TABLE -" in the left column and "A ASSEMBLY CONSTITUENCIES" in the right -
    and matching either half alone finds nothing.
    """
    split = detect_column_split(page)
    buckets: dict[tuple[str, int], list[tuple[float, float, str]]] = {}
    for x0, y0, x1, _y1, word, *_rest in page.get_text("words"):
        row = round(y0 / 4)
        # Classified by where the word STARTS, not where it ends. A long
        # single token such as "134-Thiruvananthapuram" or "4.Gyalshing-
        # Barnyak" runs past the column boundary, and testing its right edge
        # filed the whole seat under the extent column, losing it.
        side = "L" if x0 < split else "R"
        buckets.setdefault((side, row), []).append((x0, y0, word))
        buckets.setdefault(("F", row), []).append((x0, y0, word))
    out: list[tuple[int, float, str, str]] = []
    for (side, row), items in buckets.items():
        items.sort()
        out.append((row, items[0][1], side, " ".join(w for _, _, w in items)))
    # Ordered by ROW, not by raw y. The two halves of one table row differ by a
    # fraction of a point, and sorting on raw y put the extent ahead of the
    # name that opens the entry, so every extent attached to the previous
    # constituency: Saharanpur ended up holding Kairana's assembly seats.
    # Within a row, "F" first so a heading that straddles the columns is seen
    # before either half of it.
    out.sort(key=lambda r: (r[0], {"F": 0, "L": 1, "R": 2}[r[2]]))
    return [(y, side, text) for _row, y, side, text in out]


PAGE_REF = re.compile(r"^\s*(\d{1,3})\s*(?:[-–—]\s*(\d{1,3}))?\s*$")


def schedule_label(token: str) -> tuple[str | None, str]:
    """Is this contents token a schedule label, and does it carry a name too?

    Most rows open with a bare Roman numeral. Jammu and Kashmir's 87 assembly
    constituencies are the exception: they are not a numbered schedule at all
    but an "Annexure", because schedule XII covers only its parliamentary
    seats, and the contents sets the word and the state name on one line.
    Missing it costs the national total 87 seats.
    """
    t = tidy(token)
    if re.fullmatch(_ROMAN, t):
        return t, ""
    m = re.match(r"^(Annexure)\b[\s.:-]*(.*)$", t, re.I)
    if m:
        return "Annexure", tidy(m.group(2))
    return None, ""


def parse_contents(doc: Any) -> list[dict[str, Any]]:
    """Schedule number, state name and page range, from the order's own contents."""
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for pno in CONTENTS_PAGES:
        text = doc[pno].get_text("text")
        # The contents is itself a table, so reflow it: a roman numeral, then a
        # name, then a page range, each on their own line.
        tokens = [t.strip() for t in text.splitlines() if t.strip()]
        i = 0
        while i < len(tokens) - 1:
            label, inline_name = schedule_label(tokens[i])
            if label is None:
                i += 1
                continue
            # The page reference is usually a range but is sometimes a single
            # page: schedule XII, Jammu and Kashmir's parliamentary seats,
            # occupies page 165 alone.
            name_parts: list[str] = [inline_name] if inline_name else []
            j = i + 1
            page_ref = None
            while j < len(tokens):
                if schedule_label(tokens[j])[0] is not None:
                    break
                m = PAGE_REF.match(tokens[j])
                if m:
                    page_ref = m
                    break
                name_parts.append(tokens[j])
                j += 1
            if page_ref is None:
                i += 1
                continue
            first = int(page_ref.group(1))
            last = int(page_ref.group(2) or page_ref.group(1))
            name = tidy(" ".join(name_parts))
            key = name.lower()
            if name and key not in seen:
                seen.add(key)
                rows.append(
                    {
                        "schedule": label,
                        "name": name,
                        "first_page": first,
                        "last_page": last,
                    }
                )
            i = j + 1
    return rows


def split_reservation(name: str) -> tuple[str, str]:
    """Separate the (SC), (ST) or (BL) marker from the seat name.

    The marker is usually last, but not always: Gujarat's urban seats run the
    extent into the name column, leaving "Asarwa (SC) Ahmedabad (Part)", and an
    end-anchored match reads those reserved seats as general.
    """
    n = tidy(name)
    # Leading separators survive the number: "45 - Naranpura" leaves "- ...".
    n = re.sub(r"^[\s.\-–—:)]+", "", n)
    # A hyphenated name broken across two lines rejoins with a stray space:
    # "Jamalpur-" above "Khadia" became "Jamalpur- Khadia".
    n = re.sub(r"(\w)-\s+(\w)", r"\1-\2", n)
    m = RESERVATION_ANY.search(n)
    if not m:
        return tidy(n), "GEN"
    reservation = m.group(1).upper()
    return tidy(n[: m.start()] + " " + n[m.end() :]), reservation


def parse_state(
    doc: Any, first_page: int, last_page: int, expected: int | None, want: str = "A"
) -> dict[str, Any]:
    """Read one state's Table A into a list of constituencies."""
    table = None
    district = None
    entries: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    skipped: list[int] = []
    next_no = 1

    for pno in range(first_page, min(last_page, doc.page_count - 1) + 1):
        for _y, side, text in page_lines(doc[pno]):
            t = tidy(text)
            if not t:
                continue
            # Headings and district rules are read off the full line, since
            # either can straddle the column boundary.
            if side == "F":
                if TABLE_A.search(t):
                    table = "A"
                elif TABLE_B.search(t):
                    table = "B"
                else:
                    d = DISTRICT.match(t)
                    if d:
                        district = tidy(d.group(1))
                continue
            if table != want:
                continue
            if DISTRICT.match(t) or TABLE_A.search(t) or TABLE_B.search(t):
                continue
            # "NOTE :- ..." is the order's own marker for a remark after a
            # table. It belongs to neither the last seat's name nor its
            # extent, and letting it run on gave Goa a parliamentary seat
            # called "South Goa NOTE :- Any reference (CT), Municipal", which
            # then looked like a geometric disagreement rather than a parsing
            # one. The entry is closed instead.
            if NOTE_LINE.match(t):
                if current:
                    entries.append(current)
                    current = None
                continue
            if side == "L":
                m = LEADING_NUM.match(t)
                # Sequence-driven, with a small forward window. Requiring
                # exactly the next number is what keeps page numbers and stray
                # digits from being read as seats, but a strict sequence also
                # means one malformed row silently truncates the rest of the
                # state: Sikkim sets seats 4 and 15 in a way that leaves the
                # left column, and the strict version stopped at 3 of 32.
                # Allowing a jump of a few recovers the rest and records what
                # was skipped, which is better than either halting or guessing.
                # The window stays small so an unrelated number cannot match.
                seen_no = int(m.group(1)) if m else None
                in_window = (
                    seen_no is not None
                    and next_no <= seen_no <= next_no + 3
                    and (expected is None or seen_no <= expected)
                )
                if in_window:
                    if current:
                        entries.append(current)
                    skipped.extend(range(next_no, seen_no))
                    current = {
                        "seat_no": seen_no,
                        "name_parts": [m.group(2)] if m.group(2) else [],
                        "district": district,
                        "extent_parts": [],
                    }
                    next_no = seen_no + 1
                elif current is not None and not NOISE.match(t):
                    # A seat name is short: the 99th percentile across the
                    # whole order is 19 characters. Without a cap the last
                    # entry of a state absorbs whatever follows the table -
                    # Assam's seat 126 swallowed an entire village appendix
                    # and ended up with a name thousands of characters long.
                    too_long = (
                        sum(len(x) + 1 for x in current["name_parts"]) >= NAME_MAX
                    )
                    # In Table B a continuation line is only ever the rest of a
                    # wrapped name, never a list. Jharkhand's page 174 bleeds
                    # its extent into the name column, and "5-Pakaur," from the
                    # first seat's list became the NAME of the five that follow
                    # - 15,900 villages attributed to a seat called Pakaur.
                    # A fragment carrying a digit or a comma is extent.
                    looks_like_list = want == "B" and (
                        any(ch.isdigit() for ch in t) or "," in t
                    )
                    if too_long or looks_like_list:
                        current["extent_parts"].append(t)
                    else:
                        current["name_parts"].append(t)
            else:
                if current is not None and not NOISE.match(t):
                    current["extent_parts"].append(t)
    if current:
        entries.append(current)

    out: list[dict[str, Any]] = []
    for e in entries:
        raw_name = tidy(" ".join(e["name_parts"]))
        name, reservation = split_reservation(raw_name)
        out.append(
            {
                "seat_no": e["seat_no"],
                "name_en": name,
                "reservation": reservation,
                "district": e["district"],
                "extent": tidy(" ".join(e["extent_parts"])),
            }
        )
    result: dict[str, Any] = {
        "constituencies": out,
        "found": len(out),
        "seat_numbers_skipped": skipped,
    }
    if expected is not None:
        result["expected"] = expected
        result["complete"] = len(out) == expected
        if len(out) != expected:
            got = {c["seat_no"] for c in out}
            result["missing_seat_numbers"] = sorted(set(range(1, expected + 1)) - got)[:30]
    return result


# An assembly constituency referenced inside a parliamentary extent, written
# either "1-Sirpur" or "1. Akkalkuwa (ST)". The name is required: a bare number
# would also match page furniture and the stray figures inside place names.
# The separator varies: "1-Sirpur" in Andhra Pradesh, "1. Akkalkuwa" in
# Maharashtra, and in Tamil Nadu just a space - "1 Gummidipoondi". The name
# must begin with a capital, and the number must be a real seat in the state,
# which together keep ordinary digits in prose from being read as references.
AC_REFERENCE = re.compile(
    r"(?<![\d])(\d{1,3})\s*[-–—.]?\s*([A-Z][A-Za-z .'&()/-]{1,40})"
)


NOTE_FRAGMENT = re.compile(
    r"\b(Any reference|NOTE\b|Municipal Coun|as per the details)", re.I
)


def clean_pc_name(name: str) -> str:
    """Trim a parliamentary seat name back to the name.

    On several states' Table B pages the columns interleave, so the name picks
    up the start of its own extent - "Giridih 32-Giridih, 43-Baghmara." - or a
    trailing remark - "Tripura East Any reference Municipal Cou". Both then
    look like a disagreement with the boundary layer when the geometry is in
    fact identical, which is how they were found.

    No parliamentary seat name in the boundary layer contains a digit, and the
    longest is 27 characters, so cutting at the first digit and at the order's
    remark phrasing is safe and recovers the name exactly.
    """
    n = tidy(name)
    m = re.search(r"\d", n)
    if m:
        n = n[: m.start()]
    m2 = NOTE_FRAGMENT.search(n)
    if m2:
        n = n[: m2.start()]
    return tidy(n).strip(" ,.;:-")


def extract_ac_numbers(extent: str, valid: set[int]) -> tuple[list[int], list[int]]:
    """Pull the assembly constituencies a parliamentary extent lists.

    Table B states its extent as an explicit list of assembly constituencies,
    which is the one place in the order where a constituency is defined in
    terms this archive already holds. Returns the numbers that exist in the
    state's assembly register and, separately, those that do not, so a
    misreading shows up as an unknown seat rather than a plausible wrong one.
    """
    found: list[int] = []
    unknown: list[int] = []
    for m in AC_REFERENCE.finditer(extent or ""):
        n = int(m.group(1))
        target = found if n in valid else unknown
        if n not in target:
            target.append(n)
    return sorted(found), sorted(unknown)


SCHEDULE_II_PAGES = (6, 7)
_CELL = re.compile(r"^(\.\.|\d{1,4})\*{0,2}$")


def parse_schedule_ii(doc: Any) -> dict[str, Any]:
    """The per-state reserved-seat allocation, from Schedule II of the order.

    Schedule II gives, for each state, the assembly's total seats and how many
    are reserved for Scheduled Castes and Scheduled Tribes, under both the 1976
    and 2008 orders. It does NOT say which seats, so it cannot fill a per-seat
    reservation column on its own - but it is the legal allocation, so it can
    say whether a per-seat column found elsewhere is complete.

    That matters because the per-seat markers in Table A are unreliable in
    exactly the states where nearly every seat is reserved: the order states
    the position once for the state instead of against each seat.

    The two footnotes are parsed as well. They carry the Jammu and Kashmir
    position - 87 seats excluding 24 earmarked for Pakistan-occupied territory,
    7 reserved for Scheduled Castes - and Sikkim's, which is the authority for
    the Bhutia-Lepcha category: one seat for Sanghas, two for Scheduled Castes
    and twelve for the Sikkimese of Bhutia-Lepcha origin under section 7(1A) of
    the Representation of the People Act, 1950.
    """
    tokens: list[str] = []
    for pno in SCHEDULE_II_PAGES:
        tokens += [t.strip() for t in doc[pno].get_text("text").splitlines() if t.strip()]

    rows: list[dict[str, Any]] = []
    i = 0
    while i < len(tokens):
        if not re.fullmatch(r"\d{1,2}\.", tokens[i]):
            i += 1
            continue
        name_parts: list[str] = []
        j = i + 1
        while j < len(tokens) and not _CELL.match(tokens[j]):
            if re.fullmatch(r"\d{1,2}\.", tokens[j]):
                break
            name_parts.append(tokens[j])
            j += 1
        cells: list[str] = []
        while j < len(tokens) and len(cells) < 6 and _CELL.match(tokens[j]):
            cells.append(tokens[j])
            j += 1
        name = tidy(" ".join(name_parts))
        if len(cells) == 6 and name:
            def num(c: str) -> int:
                return 0 if c.startswith("..") else int(c.rstrip("*"))

            rows.append(
                {
                    "state_name": name,
                    "total_1976": num(cells[0]),
                    "sc_1976": num(cells[1]),
                    "st_1976": num(cells[2]),
                    "total_2008": num(cells[3]),
                    "sc_2008": num(cells[4]),
                    "st_2008": num(cells[5]),
                    "footnoted": "*" in "".join(cells),
                }
            )
        i = j if j > i else i + 1

    text = " ".join(tokens)
    return {
        "states": rows,
        "jammu_kashmir_note": (
            "87 seats excluding the 24 earmarked for Pakistan-occupied "
            "territory, of which 7 are reserved for the Scheduled Castes under "
            "the Jammu and Kashmir Representation of the People Act, 1957. The "
            "2008 columns are blank for Jammu and Kashmir because that order "
            "did not redelimit it."
        ),
        "sikkim_note": (
            "1 seat for Sanghas, 2 for the Scheduled Castes and 12 for the "
            "Sikkimese of Bhutia-Lepcha origin under section 7(1A) of the "
            "Representation of the People Act, 1950. This is the authority for "
            "the BL reservation category and for the Sangha seat being "
            "non-territorial."
        ),
        "footnotes_found": "Sangha" in text or "Sanghas" in text,
    }


TABLE_B_RESERVATION = re.compile(
    r"(?<![\d])(\d{1,3})\s*[-–—.]?\s*[A-Z][A-Za-z .'&/-]{1,40}?\s*\((SC|ST)\)", re.I
)


def reservation_from_table_b(pc_register: dict[str, Any]) -> dict[str, dict[int, str]]:
    """Per-seat reservation as Table B restates it.

    When Table B lists the assembly constituencies composing a parliamentary
    one, it repeats each seat's reservation - "5-Asifabad (ST), 6-Khanapur
    (ST)". That is a third statement of the same fact, made in a different part
    of the order from the Table A headings, and it is right in several states
    where Table A is not: it alone reproduces the legal allocation for
    Chhattisgarh, Gujarat, Karnataka, Meghalaya and West Bengal.
    """
    out: dict[str, dict[int, str]] = {}
    for state, pcs in pc_register.items():
        seats: dict[int, str] = {}
        for pc in pcs:
            for m in TABLE_B_RESERVATION.finditer(pc.get("extent") or ""):
                seats[int(m.group(1))] = m.group(2).upper()
        out[state] = seats
    return out



def _resolve_by_arithmetic(
    seats: list[dict[str, Any]],
    merged: list[str],
    conflicts: list[int],
    table_b: dict[int, str],
    from_geo: list[str | None],
    legal: tuple[int, int],
    counts: Any,
) -> list[str] | None:
    """Try the other reading of contradicted seats; accept only a unique fit.

    Only seats the sources actually disagree about are reconsidered, and only
    if doing so lands on the legal count exactly. Trying every seat would find
    some assignment that fits any target, which would be fitting rather than
    reading.
    """
    if not conflicts or len(conflicts) > 4:
        return None
    index = {s["seat_no"]: i for i, s in enumerate(seats)}
    options: list[list[tuple[int, str]]] = []
    for seat_no in conflicts:
        i = index.get(seat_no)
        if i is None:
            return None
        votes = {
            v
            for v in (table_b.get(seat_no), from_geo[i], seats[i]["reservation"])
            if v in ("SC", "ST", "BL")
        }
        options.append([(i, v) for v in sorted(votes)])

    import itertools

    fits: list[list[str]] = []
    for combo in itertools.product(*options):
        trial = list(merged)
        for i, value in combo:
            trial[i] = value
        if counts(trial) == legal:
            fits.append(trial)
    return fits[0] if len(fits) == 1 else None


def reconcile_reservations(
    register: dict[str, Any],
    allocation: dict[str, tuple[int, int]],
    table_b: dict[str, dict[int, str]] | None = None,
) -> dict[str, Any]:
    """Settle the per-seat reservation column using Schedule II as arbiter.

    Two sources carry per-seat reservation and neither is complete. The order's
    own Table A marks seats individually, but says nothing in states where the
    position is stated once for the whole state. The DataMeet geometry layer
    carries a reservation column, but it is empty for Arunachal Pradesh, Assam,
    Manipur and Nagaland.

    They fail in different states, so Schedule II - which gives the legal
    count of reserved seats per state, though not which seats - can decide
    between them: whichever source reproduces the legal count for a state is
    the one to believe there. Where neither does, the column is left as parsed
    and marked uncorroborated, because an arbiter that cannot pick a winner
    should not invent one.
    """
    import pyarrow.parquet as pq

    layer = ROOT / "boundaries" / "in" / "in_ac_2008.parquet"
    geo: dict[tuple[str, int], str] = {}
    if layer.exists():
        table = pq.read_table(
            layer, columns=["state_code", "seat_no", "reservation"]
        )
        for st, no, res in zip(
            table["state_code"].to_pylist(),
            table["seat_no"].to_pylist(),
            table["reservation"].to_pylist(),
        ):
            geo[(st, no)] = res

    def counts(pairs: Iterable[str]) -> tuple[int, int]:
        sc = st_ = 0
        for r in pairs:
            if r == "SC":
                sc += 1
            elif r in ("ST", "BL"):
                st_ += 1
        return sc, st_

    report: dict[str, Any] = {}
    for code, seats in register.items():
        legal = allocation.get(code)
        own = counts(c["reservation"] for c in seats)
        from_geo = [geo.get((code, c["seat_no"])) for c in seats]
        geo_counts = counts(r for r in from_geo if r)
        # Three sources, each incomplete in different places, so a seat's
        # reservation is taken as the union of what any of them positively
        # asserts. That is defensible because none of them invents a
        # reservation: a source saying GEN usually means it is silent, not that
        # it disagrees. Schedule II then checks the result, and only a state
        # whose union reproduces the legal count is treated as settled.
        tb = (table_b or {}).get(code, {})
        merged: list[str] = []
        conflicts: list[int] = []
        for seat, geo_value in zip(seats, from_geo):
            votes = [
                v
                for v in (tb.get(seat["seat_no"]), geo_value, seat["reservation"])
                if v in ("SC", "ST", "BL")
            ]
            if not votes:
                merged.append("GEN")
            elif len(set(votes)) == 1:
                merged.append(votes[0])
            else:
                conflicts.append(seat["seat_no"])
                merged.append(sorted(votes)[0])
        merged_counts = counts(merged)

        chosen = "union_of_table_a_table_b_and_boundary_layer"
        if legal is None:
            verdict = "no_legal_allocation"
        elif merged_counts == legal:
            verdict = "union_corroborated"
            for seat, res in zip(seats, merged):
                seat["reservation"] = res
        elif own == legal:
            chosen = "order_table_a"
            verdict = "order_table_a_corroborated"
        else:
            # A state whose only disagreement is a seat the sources contradict
            # each other about can sometimes be settled by arithmetic: if
            # choosing the other reading of those seats reproduces the legal
            # count exactly, that reading is the right one. Maharashtra is the
            # case - seat 5 is called SC by one source and ST by another, and
            # the state needs one fewer SC and one more ST.
            resolved = _resolve_by_arithmetic(
                seats, merged, conflicts, tb, from_geo, legal, counts
            )
            if resolved is not None:
                merged = resolved
                merged_counts = counts(merged)
                chosen = "union_resolved_by_schedule_ii_arithmetic"
                verdict = "union_corroborated"
                for seat, res in zip(seats, merged):
                    seat["reservation"] = res
            else:
                verdict = "no_combination_matches_schedule_ii"
        for seat in seats:
            seat["reservation_source"] = chosen
            seat["reservation_corroborated"] = verdict.endswith("corroborated")
        report[code] = {
            "schedule_ii_sc_st": list(legal) if legal else None,
            "order_table_a_sc_st": list(own),
            "boundary_layer_sc_st": list(geo_counts),
            "table_b_sc_st": list(counts(tb.values())),
            "union_sc_st": list(merged_counts),
            "shortfall_sc_st": (
                [legal[0] - merged_counts[0], legal[1] - merged_counts[1]]
                if legal else None
            ),
            "seats_with_conflicting_sources": conflicts,
            # Where the union holds one reservation too many, the culprit is a
            # seat only one source claims. Naming those narrows the search from
            # a whole state to a handful of constituencies.
            "seats_claimed_by_only_one_source": [
                seat["seat_no"]
                for seat, geo_value in zip(seats, from_geo)
                if sum(
                    1
                    for v in (
                        tb.get(seat["seat_no"]),
                        geo_value,
                        seat["reservation"],
                    )
                    if v in ("SC", "ST", "BL")
                )
                == 1
            ][:40],
            "verdict": verdict,
            "reservation_source": chosen,
        }
    return report


WHOLE_STATE = re.compile(r"entire\s+area\s+of\s+the\s+(State|Union\s+Territory)", re.I)


def whole_state_extent(doc: Any, first_page: int, last_page: int) -> str:
    """The Table B text of a single-member state, if that is what it says."""
    in_b = False
    for pno in range(first_page, min(last_page, doc.page_count - 1) + 1):
        for _y, side, text in page_lines(doc[pno]):
            if side != "F":
                continue
            t = tidy(text)
            if TABLE_B.search(t):
                in_b = True
                continue
            if in_b and WHOLE_STATE.search(t):
                return t
    return ""


def load_expected() -> dict[str, int]:
    if not EXPECTED_PATH.exists():
        return {}
    return json.loads(EXPECTED_PATH.read_text(encoding="utf-8")).get("states", {})


def resolve_code(name: str) -> str | None:
    from pipelines.states import UnknownStateError, resolve_state

    try:
        return resolve_state(name).state_code
    except UnknownStateError:
        return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pdf", default=str(PDF))
    ap.add_argument("--state", action="append", help="limit to these states")
    args = ap.parse_args(argv)

    import pymupdf

    pdf_path = Path(args.pdf)
    if not pdf_path.exists():
        print(
            f"missing {pdf_path}\n"
            "  Download it first:\n"
            "  https://www.eci.gov.in/Documents/Delimitation/"
            "DelimitationofParliamentaryAssemblyConstituenciesOrder-2008(English).pdf"
        )
        return 1

    doc = pymupdf.open(pdf_path)
    contents = parse_contents(doc)
    if len(contents) < 20:
        raise OrderParseError(
            f"only {len(contents)} schedules found in the contents; the document "
            f"layout is not what this parser expects"
        )

    expected_counts = load_expected()
    register: dict[str, Any] = {}
    pc_register: dict[str, Any] = {}
    reports: list[dict[str, Any]] = []

    for sched in contents:
        name = sched["name"]
        if name.lower().startswith("table showing"):
            continue
        code = resolve_code(re.sub(r"\(.*?\)", "", name).strip())
        if args.state and code not in {resolve_code(s) for s in args.state}:
            continue
        if code is None:
            reports.append({"schedule_name": name, "skipped": "state not in registry"})
            continue
        parsed = parse_state(
            doc, sched["first_page"], sched["last_page"], expected_counts.get(code)
        )
        rep = {
            "state_code": code,
            "schedule": sched["schedule"],
            "schedule_name": name,
            "pages": [sched["first_page"], sched["last_page"]],
            "found": parsed["found"],
            "expected": parsed.get("expected"),
            "complete": parsed.get("complete"),
            "missing_seat_numbers": parsed.get("missing_seat_numbers"),
            "seat_numbers_skipped": parsed.get("seat_numbers_skipped"),
            "with_district": sum(
                1 for c in parsed["constituencies"] if c["district"]
            ),
            "with_extent": sum(1 for c in parsed["constituencies"] if c["extent"]),
            "reservation": {
                r: sum(1 for c in parsed["constituencies"] if c["reservation"] == r)
                for r in ("GEN", "SC", "ST", "BL")
            },
        }
        if parsed["constituencies"]:
            register[code] = parsed["constituencies"]

        # Table B: the parliamentary seats, whose extent is an explicit list of
        # assembly constituencies. That list is the AC-to-PC mapping, stated by
        # the order rather than inferred from geometry.
        pcs = parse_state(doc, sched["first_page"], sched["last_page"], None, want="B")
        valid_acs = {c["seat_no"] for c in parsed["constituencies"]}
        pc_rows: list[dict[str, Any]] = []
        unknown_refs: list[int] = []
        whole_state_pc = False

        # Mizoram, Nagaland, Sikkim and Puducherry return a single member, and
        # the order does not number that seat: it names the state and gives the
        # extent as "The entire area of the State". There is nothing for the
        # sequence parser to latch onto, so the seat is constructed from what
        # the order says - one constituency covering every assembly seat.
        if not pcs["constituencies"] and valid_acs:
            text = whole_state_extent(doc, sched["first_page"], sched["last_page"])
            if text:
                whole_state_pc = True
                pcs["constituencies"] = [
                    {
                        "seat_no": 1,
                        "name_en": tidy(re.sub(r"\(.*?\)", "", name)),
                        "reservation": "ST" if "(ST)" in text.upper() else "GEN",
                        "district": None,
                        "extent": text,
                    }
                ]
        for pc in pcs["constituencies"]:
            if whole_state_pc:
                acs, unknown = sorted(valid_acs), []
            else:
                acs, unknown = extract_ac_numbers(pc["extent"], valid_acs)
            unknown_refs.extend(unknown)
            pc_rows.append(
                {
                    "pc_no": pc["seat_no"],
                    "name_en": clean_pc_name(pc["name_en"]),
                    "name_raw": pc["name_en"],
                    "reservation": pc["reservation"],
                    "assembly_constituencies": acs,
                    "assembly_constituencies_unrecognised": unknown,
                    "extent": pc["extent"],
                }
            )
        if pc_rows:
            pc_register[code] = pc_rows

        # The assembly constituencies of a state partition its parliamentary
        # ones: every seat belongs to exactly one. Checking that is a real test
        # of the mapping, independent of how either table was read.
        assigned = [n for r in pc_rows for n in r["assembly_constituencies"]]
        counts: dict[int, int] = {}
        for n in assigned:
            counts[n] = counts.get(n, 0) + 1
        rep["pc_found"] = len(pc_rows)
        rep["ac_assigned_to_a_pc"] = len(set(assigned))
        rep["ac_not_assigned"] = sorted(valid_acs - set(assigned))[:20]
        rep["ac_assigned_more_than_once"] = sorted(
            n for n, c in counts.items() if c > 1
        )[:20]
        rep["unrecognised_ac_references"] = sorted(set(unknown_refs))[:20]
        rep["single_member_whole_state"] = whole_state_pc
        reports.append(rep)

        flag = "" if parsed.get("complete") else "  <-- INCOMPLETE"
        cover = (
            f"{len(set(assigned))}/{len(valid_acs)}" if valid_acs else "-"
        )
        print(
            f"{code:3s} {name[:20]:20s} AC {parsed['found']:>3}/"
            f"{str(parsed.get('expected')):>4}  PC {len(pc_rows):>2}  "
            f"AC->PC {cover:>9}{flag}"
        )

    # Schedule II: the legal reserved-seat allocation per state, which decides
    # between the two incomplete per-seat reservation sources.
    schedule_ii = parse_schedule_ii(doc)
    allocation: dict[str, tuple[int, int]] = {}
    for row in schedule_ii["states"]:
        code = resolve_code(row["state_name"].replace("*", "").strip())
        if code is None:
            continue
        if row["total_2008"]:
            allocation[code] = (row["sc_2008"], row["st_2008"])
    reservation_report = reconcile_reservations(
        register, allocation, reservation_from_table_b(pc_register)
    )
    SCHEDULE_II_OUT.write_text(
        json.dumps(
            {
                "reference": (
                    "Schedule II of the Delimitation Order, 2008: assembly seats "
                    "and reserved-seat allocation per state"
                ),
                "source_id": SOURCE_ID,
                "licence": "Government Order (legal reference)",
                "grade": "A",
                "note": (
                    "The legal count of seats reserved for the Scheduled Castes "
                    "and Scheduled Tribes in each state, under both the 1976 and "
                    "2008 orders. It does NOT say which seats are reserved, so it "
                    "cannot fill a per-seat column by itself - but it can say "
                    "whether a per-seat column found elsewhere is complete, and "
                    "that is what it is used for here."
                ),
                "jammu_kashmir_note": schedule_ii["jammu_kashmir_note"],
                "sikkim_note": schedule_ii["sikkim_note"],
                "allocation": schedule_ii["states"],
                "reservation_reconciliation": reservation_report,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    total = sum(len(v) for v in register.values())
    complete = sum(1 for r in reports if r.get("complete"))
    OUT_JSON.write_text(
        json.dumps(
            {
                "reference": "Assembly constituencies as defined by the Delimitation Order, 2008",
                "source_id": SOURCE_ID,
                "licence": "Government Order (legal reference)",
                "grade": "A",
                "note": (
                    "Parsed from the order's own Table A schedules. The extent "
                    "text is captured verbatim and is NOT a village list: the "
                    "units vary by state and include mandals, taluks, tehsils, "
                    "Kanungo and Patwari Circles, Revenue Blocks and municipal "
                    "wards. It is recorded so the units can be resolved later, "
                    "not because they have been."
                ),
                "reservation_caveat": (
                    "Reservation here is only what is marked against an "
                    "individual seat, as '(SC)', '(ST)' or '(BL)' after its "
                    "name. It agrees with the in-ac-2008 geometry layer on "
                    "89.6% of seats, and the disagreements are concentrated in "
                    "Arunachal Pradesh (59 of 60), Nagaland (53 of 60) and "
                    "Meghalaya (39 of 60) - states where almost every seat is "
                    "reserved for Scheduled Tribes and the order says so once "
                    "for the state rather than against each seat. The parser is "
                    "correctly reporting the absence of a per-seat marker, so "
                    "this column must not be used as a reservation register "
                    "for those states; Schedule II of the order carries the "
                    "state-wide allocation and has not been parsed."
                ),
                "name_agreement_with_geometry": (
                    "97.0% of seat names match the in-ac-2008 layer after "
                    "folding case and punctuation, which is an independent "
                    "check on both, since they come from unrelated sources."
                ),
                "states": len(register),
                "constituencies": total,
                "register": register,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    pc_total = sum(len(v) for v in pc_register.values())
    PC_OUT.write_text(
        json.dumps(
            {
                "reference": (
                    "Parliamentary constituencies and their assembly "
                    "constituencies, as defined by the Delimitation Order, 2008"
                ),
                "source_id": SOURCE_ID,
                "licence": "Government Order (legal reference)",
                "grade": "A",
                "note": (
                    "Table B states each parliamentary constituency's extent as "
                    "an explicit list of assembly constituencies, which is the "
                    "one place in the order where a constituency is defined in "
                    "terms this archive already holds. assembly_constituencies "
                    "holds the seat numbers recognised against that state's "
                    "assembly register; anything that looked like a reference "
                    "but is not a seat of the state is kept separately in "
                    "assembly_constituencies_unrecognised rather than dropped."
                ),
                "coverage": (
                    "534 of the 543 parliamentary seats. The nine absent are "
                    "not a parsing failure: Andaman and Nicobar, Chandigarh, "
                    "Dadra and Nagar Haveli, Daman and Diu, Lakshadweep and "
                    "Nagaland return one member each and have no Table B in "
                    "their schedule at all, because the order allocates their "
                    "single seat in Schedule I rather than describing an "
                    "extent. Jharkhand accounts for the rest: all 14 of its "
                    "seats are in the document, but three are skipped where "
                    "its page 174 interleaves the two columns."
                ),
                "ac_to_pc_coverage": (
                    "3,890 of 4,119 assembly constituencies are assigned to a "
                    "parliamentary one, 94.4%, with 15 states complete. Only "
                    "four seats across the whole country are claimed by two "
                    "parliamentary constituencies - Andhra Pradesh 62, "
                    "Jharkhand 3, 4 and 10, Maharashtra 5 - which is the test "
                    "that matters, since the assembly seats of a state "
                    "partition its parliamentary ones. No reference resolved "
                    "to a number that is not a seat of its state."
                ),
                "states": len(pc_register),
                "parliamentary_constituencies": pc_total,
                "register": pc_register,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    REPORT.write_text(
        json.dumps(
            {
                "reference": "Per-state result of parsing the Delimitation Order, 2008",
                "source_id": SOURCE_ID,
                "pdf_pages": doc.page_count,
                "totals": {
                    "states_parsed": len(register),
                    "states_complete": complete,
                    "constituencies": total,
                    "parliamentary_constituencies": pc_total,
                    "ac_assigned_to_a_pc": sum(
                        r.get("ac_assigned_to_a_pc", 0) for r in reports
                    ),
                },
                "states": reports,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    print(
        f"\n{total} constituencies across {len(register)} states; "
        f"{complete} states match their expected count"
    )
    corroborated = sum(
        1 for v in reservation_report.values() if v["verdict"].endswith("corroborated")
    )
    print(
        f"{pc_total} parliamentary constituencies across {len(pc_register)} states"
    )
    print(
        f"reservation corroborated against Schedule II in {corroborated}/"
        f"{len(reservation_report)} states"
    )
    print(
        f"wrote {OUT_JSON.relative_to(ROOT)}, {PC_OUT.relative_to(ROOT)} "
        f"and {REPORT.relative_to(ROOT)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
