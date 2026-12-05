"""Read the Delimitation of Parliamentary and Assembly Constituencies Order, 1951.

WHAT THIS CONCLUDES, so that nobody has to read to the end to find out: the
1951 Order's constituency tables cannot be read off either of the scans this
project holds, and the registers publish nothing. What this pipeline does
publish is the volume's structure - where each of the twenty-five state orders
begins, and where its Table A gives way to its Table B - and the measurements
that establish the refusal, because the next person to try deserves to start
where this stopped rather than at the beginning.

THE STRUCTURE IS WORTH HAVING ON ITS OWN, because this volume is the whole
Union as it stood before the States Reorganisation Act, 1956, delimited under
four different powers, and the earlier note in sources.yaml had it as sixteen
states. The nine Part A and seven Part B states were delimited under sections
6 and 9 of the Representation of the People Act, 1950 and given one order for
both houses, with a lettered Table A and Table B. Six Part C states - Ajmer,
Bhopal, Coorg, Delhi, Himachal Pradesh and Vindhya Pradesh - were delimited
under section 4(2) of the Government of Part C States Act, 1951 and given an
assembly order alone, whose single table is headed plain "TABLE" with no
house named near it. Three more - Kutch, Manipur and Tripura - had no
Legislative Assembly, and were given Council of States orders under section
27C, for the upper house of Parliament; they have no Table A or Table B at
all. Bilaspur, the fourth state without an assembly, has no order here. The
Legislative Council orders from page 612 are made under section 11 and are a
different house again.

IT WAS WORTH TRYING, AND THE REASON IT FAILED IS NOT THE ONE RECORDED BEFORE.
This archive's earlier note on the 1951 Order said it could not be parsed
because there was nothing to check a parse against, and that acquiring the
First and Second Schedules to the Representation of the People Act, 1950 as
originally enacted was "the work that would unblock this edition". A referee
was then obtained - not those schedules, which do not appear to survive in
public, but the Election Commission's own seat figures for the first general
election, in schema/v0/first_general_election_seats_1951.json. So the
verification problem is solved, and this edition is still blocked. The blocker
is the scan.

WHAT THE REFEREE REVEALED. Every state's total seats are known independently,
so the sum of the seat counts read off the tables can be checked. It is wrong
everywhere, and wrong in both directions: Uttar Pradesh's assembly tables
yield 199 of its 430 seats, West Bengal 81 of 238, Punjab 59 of 126, Bombay
167 of 315, while Madras yields 362 against 375 and Orissa 167 against 140.
The shortfalls and the excesses have different causes and both are fatal.

The shortfalls are the OCR losing the column. Column 3 of these tables holds
the total number of seats, and for a single-member constituency that is the
single character "1" - a thin stroke in the rightmost sixty points of a
441-point gazette page. Page 260, in the middle of the Uttar Pradesh assembly
order, carries seven constituencies whose extents run out to x=318 and then
nothing: no column 3, no column 4, no column 5, on a page 434 points wide.

The loss is better measured by how much of the column survives than by how
many pages keep some of it. Just over half the table pages - 260 of 489 -
carry at least one count token, so the column is not usually absent outright;
but only about three fifths of the seats come through, 2,254 against the 3,657
the checkable tables are known to hold, and the median table reads 58 per cent
of its own seats. A column that is present but missing two rows in five is no
more usable than an absent one, because nothing says which rows lost theirs.
Counted across the whole volume the same way, 157 pages of the 613-page scan
and 173 of the 468-page one carry count tokens, so this is a property of the
printing and the filming rather than of one bad copy, and another copy of the
same compilation will not help.

The excesses are extent prose reaching into the count band. These extents
cite numbered items of an appendix and numbered thana circles - "such of the
patwari circles as are specified in item (22) of the Appendix", "Circles Nos.
14, 17, 19, 34, 35, 48 and 48A" - so the right-hand side of a page is full of
small integers that are not seat counts.

THE ONE TABLE THAT CLOSES IS THE MOST USEFUL RESULT HERE. Ajmer's assembly
table reads 30 seats against the 30 Ajmer is known to have had - exactly
right - and it is three pages on which the scan kept column 3 on all three.
Where the column survives, the arithmetic closes. That is what establishes
that the defect is in the scan rather than in the reading, and it is why this
pipeline records its measurements instead of merely reporting failure. Ajmer
is withheld all the same: 67 rows carry name-column text against 30 seats,
and three pages cannot be cut into thirty constituencies without something to
cut them by. The gate asks both that the seats add up and that the entries be
separable, because a total is not a register.

WHY THE COLUMN BEING LOST IS FATAL RATHER THAN MERELY COSTLY. In this order
the seat count is not just one field among several: it is the only thing that
marks where one constituency ends and the next begins. There are no serial
numbers - this was measured, not assumed: 41 serial-looking lines in 468
pages, against some three thousand constituencies - so the sequence check
that verifies the 1961, 1967 and 1976 editions has nothing to work on. And an
extent runs over as many lines as it needs, while a name may itself wrap, so
a row carrying name-column text is not the same thing as a new constituency.
Count the rows that carry name-column text and you get 450 for Madhya
Bharat's assembly against the 79 constituencies it must have, and 597 for
Rajasthan against 140. Without the count column there is no anchor, and
without an anchor the only honest number of constituencies on a page is
unknown.

A THIRD PROBLEM, WHICH WOULD REMAIN EVEN WITH A PERFECT SCAN. The tables as
printed in this volume are the orders "as modified by Parliament", and the
volume then carries, from page 541 on, a run of Ministry of Law corrigenda
that alter them - one of which reads, in full, "At page 22, against the
Akola-Sangamner constituency, insert '1' in column 5." Those were issued in
October 1951 and the election was held that winter, so the referee's figures
are the tables PLUS the corrigenda. A parse of the tables alone should
therefore be expected to disagree with the referee by a small margin even
when it is correct, and the corrigenda would have to be read and applied
before the check could be made exact. They are identified here and not
applied.

WHAT IS PUBLISHED. The structure, in docs/dpaco_1951_parse_report.json: the
twenty-five orders, the page each begins on, the page ranges of its Table A
and Table B, and per table the measurements above. The registers carry no
rows and say why. The structure is worth having on its own - the earlier note
in sources.yaml said this volume held sixteen states, which is wrong; it holds
twenty-five, the whole Union as it stood before the States Reorganisation Act,
1956, and it was the discovery of Travancore-Cochin's and the nine Part C
states' orders that corrected it.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, NamedTuple

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipelines"))

import delimitation_common as C  # noqa: E402

SOURCE_ID = "eci-dpaco-1951"
GRADE = "D"
EDITION = "1951"
PDF = ROOT / "data" / "raw" / "eci_delimitation" / "dpaco_assam_1951.pdf"
REFEREE = ROOT / "schema" / "v0" / "first_general_election_seats_1951.json"
AC_OUT = ROOT / "schema" / "v0" / "ac_1951_order_register.json"
PC_OUT = ROOT / "schema" / "v0" / "pc_1951_order_register.json"
REPORT = ROOT / "docs" / "dpaco_1951_parse_report.json"

# The sentence that opens every one of these orders: "The constituencies into
# which the State of Assam shall be divided for the purpose of elections to
# the House of the People and to the Legislative Assembly ...". The state's
# name is what stands between "State of" and "shall be divided", and the run
# is bounded at both ends so a stray "State of" in an extent cannot match.
# "divided" is spelt "aivided" in the Bombay order, which cost that whole
# order until the stem was loosened; the d is the first letter of the word and
# the one a scanner is most likely to take for an a.
ORDER_OPENING = re.compile(
    r"\bStates?\s+of\s+([A-Z][A-Za-z&.'\-\s]{2,40}?)\s+sh\s*all\s+be\s+"
    r"\w{0,3}ivided", re.I | re.S)
# Which houses an order covers, taken from its own title, which is also the
# legal distinction: the Part A and Part B states were delimited under
# sections 6 and 9 of the Representation of the People Act, 1950 and got one
# order for both houses, while the Part C states were delimited under section
# 4(2) of the Government of Part C States Act, 1951 and got an assembly order
# only. So "this order has no Table A" is a fact about the state's
# constitutional position, not a page this parse failed to find.
ORDER_TITLE = re.compile(
    r"DELIMITATION\s+O[FP]\s+(PARLIAMENTARY\s+AND\s+ASSEMBLY|ASSEMBLY|"
    r"PARLIAMENTARY)\s+C[O0]NSTITU", re.I | re.S)
# A third kind of order, and the one that explains the three states with no
# assembly table. Kutch, Manipur and Tripura had no Legislative Assembly in
# 1951, and what they were given is a Delimitation of COUNCIL OF STATES
# Constituencies Order, made under section 27C of the Representation of the
# People Act, 1950 - the Council of States being the upper house of
# Parliament, neither the House of the People nor any Legislative Assembly.
# So those orders have neither a Table A nor a Table B to find, and reporting
# them as missing both was this survey reading its own gap as the document's.
# The word CONSTITUENCIES is not required here because the scan breaks it
# across a line as "CONSTI-TUENCIES" and once as "CONS'TI-TUENCIES"; the
# phrase up to STATES is distinctive on its own.
COUNCIL_OF_STATES = re.compile(
    r"DELIMITATION\s+O[FP]\s+COUNCIL\s+O[FP]\s+STATES", re.I | re.S)
# The column headings, which are the one marker every table page of every
# order carries. The Part C tables are headed bare "TABLE" - sometimes "TABLE
# 1" - with no house named anywhere near them, so the heading word alone does
# not find them.
NAME_HEAD = re.compile(r"\bName\s*[.,']{0,2}\s*of\s+C[o0]nstitu", re.I | re.S)
EXTENT_HEAD = re.compile(r"\bExtent\s*[.,']{0,2}\s*of\s+C[o0]nstitu",
                         re.I | re.S)
# The table headings, in both the forms this volume uses. The stem is cut
# short of the ending because the scan prints CONSTITUEKCIES, CONSTITUONCIES
# and Const it uei4cy, and the letter O and the digit 0 are interchangeable
# throughout.
#
# The letter is optional, and that is not laxness. The Part A and Part B
# states were given one order covering both houses, so their tables are
# lettered - "TABLE A.-PARLIAMENTARY CONSTITUENCIES." and "TABLE B.-ASSEMBLY
# CONSTITUENCIES." The nine Part C states were given an assembly order alone,
# made under section 4(2) of the Government of Part C States Act, 1951 rather
# than under sections 6 and 9 of the Representation of the People Act, 1950,
# and having only one table they head it plain "TABLE" with "ASSEMBLY
# CONSTITUENCIES" beneath. Requiring the letter lost all nine of them.
TABLE_HEAD = re.compile(
    r"\bTABLE\b[^A-Za-z0-9]{0,6}(?:([AB])\b[^A-Za-z0-9]{0,6})?"
    r"(PARLIAMENTARY|ASSEMBLY)?[^A-Za-z0-9]{0,6}\bC[O0]NSTITU",
    re.I | re.S)
# Which table a heading without a letter is.
LETTER_OF_HOUSE = {"PARLIAMENTARY": "A", "ASSEMBLY": "B"}
# The word an order's title uses for each table, so that a table the order
# never had is not reported as one this parse could not find.
HOUSE_WORD = {"A": "PARLIAMENTARY", "B": "ASSEMBLY"}
# Where the orders stop and the amendments begin. The corrigenda are Ministry
# of Law notifications and name themselves as such.
AMENDMENT = re.compile(r"\bS\.?R\.?O\.?\s*\d{3,5}\b.{0,80}?Corrigendum", re.I | re.S)
# The Legislative Council orders at the end of the volume are a different
# house under a different section and are not part of this edition.
COUNCIL = re.compile(r"DELIMITATION\s+OF\s+COUNCIL\s+C[O0]NSTITU", re.I | re.S)

# A token that could be a seat count: one or two characters, digits or the
# letters this OCR substitutes for them.
COUNT_TOKEN = re.compile(r"^[\[\(]?([0-9IilO]{1,2})[.,;:\]\)]?$")
# How far across the page the count columns begin, as a share of the width.
# All three of them sit inside the rightmost sixty points of a 441-point page.
COUNT_BAND = 0.70
# The largest number of seats any one constituency of this era held. The
# triple-member constituency is the limit, so a larger figure in the count
# band is extent prose and not a seat count.
MAX_SEATS = 3

# What the two tables are.
HOUSE = {"pc": "House of the People", "ac": "Legislative Assembly"}
TABLE_OF = {"A": "pc", "B": "ac"}

# The states whose orders this volume contains, under the names it uses, with
# the modern code where the state still exists. Eleven were dissolved by the
# States Reorganisation Act, 1956 or afterwards and carry a null code, for the
# same reason as in the 1953-55 and 1951-seats registers: a 1951 Hyderabad
# constituency is not a Telangana one.
CODES = {
    "ASSAM": "AS", "BIHAR": "BR", "BOMBAY": "MH", "MADHYA PRADESH": "MP",
    "MADRAS": "TN", "ORISSA": "OR", "PUNJAB": "PB", "UTTAR PRADESH": "UP",
    "WEST BENGAL": "WB", "MYSORE": "KA", "RAJASTHAN": "RJ", "DELHI": "DL",
    "HIMACHAL PRADESH": "HP", "MANIPUR": "MN", "TRIPURA": "TR",
}
# The name this volume prints, where it differs from the referee's.
ALIASES = {
    "PATIALA AND EAST PUNJAB STATES UNION": "PEPSU",
    "TRAVANCORE COCHIN": "TRAVANCORE-COCHIN",
}
NAME_SLACK = 2


class Order(NamedTuple):
    state: str
    first_page: int
    last_page: int
    houses: str


def normalise(name: str) -> str:
    return re.sub(r"[^A-Z]+", "", name.upper().replace("&", "AND"))


def canonical(name: str) -> str:
    """The referee's name for this state, where the two can be matched."""
    cleaned = " ".join(name.upper().replace("—", " ").split())
    cleaned = re.sub(r"[^A-Z \-]", "", cleaned).strip()
    if cleaned in ALIASES:
        return ALIASES[cleaned]
    wanted = normalise(cleaned)
    best, gap = None, NAME_SLACK + 1
    for known in list(CODES) + list(ALIASES.values()) + [
            "HYDERABAD", "MADHYA BHARAT", "SAURASHTRA", "AJMER", "BHOPAL",
            "BILASPUR", "COORG", "KUTCH", "VINDHYA PRADESH"]:
        distance = _distance(wanted, normalise(known))
        if distance < gap:
            best, gap = known, distance
    # Only snap to a known state when the name is actually close to it. An
    # earlier version returned the nearest name whatever the distance, which
    # means any sentence matching the opening pattern would be filed as some
    # state - and because the first match for a state wins, a spurious one
    # would consume the name and hide the real order.
    return best if best is not None and gap <= NAME_SLACK else cleaned


def _distance(left: str, right: str) -> int:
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


def page_texts(doc: Any) -> list[str]:
    return [page.get_text() for page in doc]


def amendments_begin(texts: list[str]) -> int:
    """The first page of the corrigenda, which is where the orders stop."""
    for index, text in enumerate(texts):
        if AMENDMENT.search(text) or COUNCIL.search(text):
            return index
    return len(texts)


def find_orders(texts: list[str], stop: int) -> list[Order]:
    """Each state order, by the sentence that opens it.

    One order per state and the first match wins, because the opening sentence
    is quoted again in the corrigenda and in the recitals of amending orders.
    """
    found: list[tuple[int, str]] = []
    seen: set[str] = set()
    for index in range(stop):
        match = ORDER_OPENING.search(texts[index])
        if match is None:
            continue
        state = canonical(match.group(1))
        if state in seen:
            continue
        seen.add(state)
        found.append((index, state))
    out: list[Order] = []
    for order, (page, state) in enumerate(found):
        last = found[order + 1][0] - 1 if order + 1 < len(found) else stop - 1
        # The title is sought on the order's opening page and the one before
        # it, because the notification heading and the title sit together at
        # the top of a gazette issue and the opening sentence can fall on the
        # next page. Where it is not legible at all - Assam's is not - the
        # order is treated as covering both houses, which its lettered Table A
        # then confirms.
        houses = "PARLIAMENTARY AND ASSEMBLY"
        for probe in (page, max(0, page - 1)):
            if COUNCIL_OF_STATES.search(texts[probe]):
                houses = "COUNCIL OF STATES"
                break
            title = ORDER_TITLE.search(texts[probe])
            if title is not None:
                houses = " ".join(title.group(1).upper().split())
                break
        out.append(Order(state, page, last, houses))
    return out


def find_tables(texts: list[str], order: Order) -> dict[str, tuple[int, int]]:
    """Where Table A and Table B run, within one state's order.

    Table A ends where Table B begins; Table B ends where the order does.
    A table whose heading did not survive the scan is absent rather than
    guessed at - Travancore-Cochin's Table A heading is one such.

    An assembly-only order has one table and does not letter it, so there the
    first page carrying the column headings opens Table B and the order's last
    page closes it.
    """
    pages = range(order.first_page, order.last_page + 1)
    heads: dict[str, int] = {}
    for page in pages:
        for match in TABLE_HEAD.finditer(texts[page]):
            lettered, house = match.group(1), match.group(2)
            letter = (lettered.upper() if lettered
                      else LETTER_OF_HOUSE.get((house or "").upper()))
            if letter is not None:
                heads.setdefault(letter, page)
    columns = [page for page in pages
               if NAME_HEAD.search(texts[page])
               and EXTENT_HEAD.search(texts[page])]
    out: dict[str, tuple[int, int]] = {}
    if "A" in heads:
        end = (heads["B"] - 1 if "B" in heads and heads["B"] > heads["A"]
               else order.last_page)
        out["A"] = (heads["A"], end)
    if "B" in heads:
        out["B"] = (heads["B"], order.last_page)
    elif "A" not in heads and columns and order.houses == "ASSEMBLY":
        out["B"] = (columns[0], order.last_page)
    return out


def measure_table(doc: Any, first: int, last: int) -> dict[str, Any]:
    """What a table's pages yield, and what that is not enough for.

    Three measurements, each answering one of the questions a parse would have
    to answer, and each recorded whether or not it is flattering:

      the seat count tokens found in the count band, and their sum, which the
      referee checks;
      the pages carrying any such token at all, which is where the scan
      either kept the column or lost it;
      the rows carrying name-column text, which is the largest number of
      constituencies the page could hold and, compared with the number it must
      hold, shows that rows cannot stand in for entries.
    """
    tokens = 0
    total = 0
    pages_with_counts = 0
    name_rows = 0
    pages_measured = 0
    for number in range(first, last + 1):
        page = doc[number]
        width = float(page.rect.width)
        # Measured once per page, not once per word. In the comprehension's
        # condition it was re-evaluated for every word, and _header_bottom
        # extracts the page's words itself, which made this quadratic and the
        # survey minutes long.
        start_y = C._header_bottom(page)
        words = [w for w in page.get_text("words") if w[1] > start_y]
        usable = C._measurable(
            words, foot=float(page.rect.height) * C.FOOT_MARGIN)
        if not usable:
            continue
        pages_measured += 1
        here = 0
        for word in usable:
            if word[0] <= width * COUNT_BAND:
                continue
            match = COUNT_TOKEN.match(word[4].strip())
            if match is None:
                continue
            digits = match.group(1)
            for bad, good in (("I", "1"), ("i", "1"), ("l", "1"), ("O", "0")):
                digits = digits.replace(bad, good)
            if not digits.isdigit() or not 0 < int(digits) <= MAX_SEATS:
                continue
            here += 1
            total += int(digits)
        tokens += here
        if here:
            pages_with_counts += 1
        gap = C.widest_gaps(sorted(word[0] for word in usable), 1)
        if gap:
            rows: dict[int, list[Any]] = {}
            for word in usable:
                rows.setdefault(int(word[1] / C.ROW_HEIGHT), []).append(word)
            name_rows += sum(1 for items in rows.values()
                             if any(word[0] < gap[0] for word in items))
    return {"first_page": first, "last_page": last,
            "pages": last - first + 1, "pages_measured": pages_measured,
            "pages_carrying_any_count_token": pages_with_counts,
            "count_tokens_found": tokens, "seats_read": total,
            "rows_carrying_name_column_text": name_rows}


def referee() -> dict[tuple[str, str], dict[str, Any]]:
    """The seats each state is known to have had, by house."""
    if not REFEREE.exists():
        return {}
    rows = json.loads(REFEREE.read_text(encoding="utf-8"))["rows"]
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        kind = "pc" if row["house"] == HOUSE["pc"] else "ac"
        out[(normalise(row["state_name"]), kind)] = row
    return out


def judge(table: dict[str, Any], known: dict[str, Any] | None) -> dict[str, Any]:
    """Whether this table's figures may be published. They may not.

    The bar is the one the rest of this archive uses, restated for a table
    with no serials: the seats read must equal the seats the state is known to
    have had, and the entries must be separable. Both have to hold. A table
    whose seats happen to add up but whose rows cannot be cut into
    constituencies is not a register, it is a total.
    """
    verdict: dict[str, Any] = {"published": False, "reasons": []}
    if known is None or known.get("seats") is None:
        verdict["reasons"].append(
            "no independently known seat total for this state and house, so "
            "a read of it could not be checked at all.")
        return verdict
    expected = known["seats"]
    verdict["seats_expected"] = expected
    verdict["seats_read"] = table["seats_read"]
    if table["seats_read"] != expected:
        verdict["reasons"].append(
            f"the count band yields {table['seats_read']} seats against the "
            f"{expected} this state is known to have had. The scan lost "
            f"column 3 on "
            f"{table['pages_measured'] - table['pages_carrying_any_count_token']}"
            f" of {table['pages_measured']} measured pages, and the extents "
            f"cite numbered appendix items and thana circles in the same "
            f"band, so the figure is neither complete nor clean.")
    if table["rows_carrying_name_column_text"] > expected:
        verdict["reasons"].append(
            f"{table['rows_carrying_name_column_text']} rows carry "
            f"name-column text, more than the {expected} seats this state "
            f"held, so rows cannot stand in for constituencies and there is "
            f"no serial column and no usable count column to bound an entry "
            f"by.")
    return verdict


def build(doc: Any) -> dict[str, Any]:
    texts = page_texts(doc)
    stop = amendments_begin(texts)
    orders = find_orders(texts, stop)
    known = referee()
    out: dict[str, Any] = {
        "source_id": SOURCE_ID,
        "document": PDF.name,
        "pages": len(texts),
        "orders_run_to_page": stop - 1,
        "amendments_and_council_orders_from_page": stop,
        "orders": [],
        "published": {"pc": 0, "ac": 0},
    }
    for order in orders:
        tables = find_tables(texts, order)
        record: dict[str, Any] = {
            "state_name": order.state.title(),
            "state_code": CODES.get(order.state),
            "first_page": order.first_page,
            "last_page": order.last_page,
            "tables": {},
            "houses_the_order_covers": order.houses,
            # Only a table the order ought to have can be missing. An
            # assembly-only Part C order has no Table A to find.
            "tables_not_found": [
                letter for letter in ("A", "B")
                if letter not in tables
                and HOUSE_WORD[letter] in order.houses],
        }
        for letter, (first, last) in sorted(tables.items()):
            kind = TABLE_OF[letter]
            measured = measure_table(doc, first, last)
            measured["house"] = HOUSE[kind]
            measured["verdict"] = judge(
                measured, known.get((normalise(order.state), kind)))
            record["tables"][f"TABLE {letter}"] = measured
            if measured["verdict"]["published"]:
                out["published"][kind] += 1
        out["orders"].append(record)
    # Counted, not asserted. It happens to be nought everywhere, and it would
    # be worthless as evidence of that if the pipeline simply declared it.
    out["tables_surveyed"] = sum(len(order["tables"])
                                 for order in out["orders"])
    out["tables_whose_seats_match_but_whose_entries_cannot_be_bounded"] = [
        f"{order['state_name']} {name}"
        for order in out["orders"] for name, table in order["tables"].items()
        if table["verdict"].get("seats_expected") is not None
        and table["seats_read"] == table["verdict"]["seats_expected"]]
    return out


def write_outputs(built: dict[str, Any]) -> None:
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(built, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    for path, kind in ((PC_OUT, "pc"), (AC_OUT, "ac")):
        withheld = sum(1 for order in built["orders"]
                       for name, table in order["tables"].items()
                       if TABLE_OF[name[-1]] == kind
                       and not table["verdict"]["published"])
        path.write_text(json.dumps({
            "register": f"{kind}_1951_order",
            "edition": EDITION,
            "source_id": SOURCE_ID,
            "quality_grade": GRADE,
            "licence_category": "public_domain",
            "house": HOUSE[kind],
            "rows": [],
            "parts_withheld": withheld,
            "coverage": (
                f"This register publishes nothing. All {withheld} of the "
                f"{HOUSE[kind]} tables in the 1951 Order are withheld, each "
                f"with its measurements in docs/dpaco_1951_parse_report.json. "
                f"The seat figures are checkable - the Election Commission's "
                f"own totals for the first general election are in "
                f"schema/v0/first_general_election_seats_1951.json - and they "
                f"do not check out, because the scan lost column 3 of the "
                f"tables on most pages. That column is also the only thing "
                f"marking where one constituency ends and the next begins, "
                f"since this Order has no serial numbers, so its loss leaves "
                f"no way to cut the pages into entries. What this pipeline "
                f"does publish is the volume's structure: the twenty-five "
                f"state orders and the page ranges of their tables."),
            "what_would_unblock_this": (
                "The Gazette of India Extraordinary issues these orders were "
                "first published in, which this survey locates: it reads the "
                "S.R.O. number of each order, and an issue is addressed by "
                "its date and confirmed by that number. Not a referee: this "
                "archive now holds one and it is what established that the "
                "scan is the problem. Both copies in the ECI archive are "
                "equally affected, so another copy of the same compilation "
                "will not help."),
            "the_gazette_route_is_proven": (
                "Ajmer, the one state whose table here yields its own seat "
                "total, has been read from its Gazette issue (No. 182 of "
                "18 November 1951, S.R.O. 1787) and is published in "
                "schema/v0/ac_1951_gazette_register.json: 24 constituencies "
                "holding 30 seats. This register still withholds it, because "
                "this volume's copy of that order gives 67 rows carrying "
                "name-column text and no way to cut them into 24 "
                "constituencies. The two registers disagree about nothing: "
                "one has the order and the other does not. The Gazette route "
                "now publishes a second table that is not in this volume's "
                "reach at all, West Bengal's parliamentary order, 26 "
                "constituencies holding 34 seats."),
        }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    if not PDF.exists():
        print(f"missing {PDF}", file=sys.stderr)
        return 1
    doc = pymupdf.open(PDF)
    built = build(doc)
    write_outputs(built)
    print(f"orders found: {len(built['orders'])} "
          f"(pages 0-{built['orders_run_to_page']}; amendments and council "
          f"orders from {built['amendments_and_council_orders_from_page']})")
    for order in built["orders"]:
        bits = []
        for name, table in sorted(order["tables"].items()):
            verdict = table["verdict"]
            bits.append(
                f"{name} pp.{table['first_page']}-{table['last_page']} "
                f"{table['seats_read']}/{verdict.get('seats_expected', '?')}")
        missing = (" missing " + ",".join(order["tables_not_found"])
                   if order["tables_not_found"] else "")
        print(f"  {order['state_name'][:20]:21} " + "; ".join(bits) + missing)
    published = sum(built["published"].values())
    print(f"published: {published} tables")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
