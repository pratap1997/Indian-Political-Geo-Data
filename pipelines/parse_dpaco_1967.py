"""Read the Delimitation Commission's 1963-1967 orders into seat registers.

WHAT THIS DOCUMENT IS

It is not one order. It is a bound compilation of the Gazette of India issues in
which the second Delimitation Commission published its work, from Order No. 1 of
20 March 1963, which allocated seats among the States, to the last amendment of
1967. The per-State delimitation orders are Order No. 3 onwards, each its own
gazette issue with its own notification page, and between them sit the amending
orders - 3A, 5B, 9A to 9E, 16A to 16E - which alter an order already made.

This is the map of the 1967 and 1971 general elections, and the only edition
between 1961 and 1976. With it the archive holds the legal text of every
delimitation India has conducted.

HOW IT IS READ

The structure is the 1976 order's, not the 1961 one's: running prose, a seat per
entry, "serial. Name.<em dash>extent". So the entry machinery in
pipelines/delimitation_common.py does the reading, and this module supplies the
boundaries, which are the part that is specific to a gazette compilation.

Three things about those boundaries cost most of the work.

The order numbers cannot be trusted. "ORDER NO. 5" and "ORDER NO. 11" do not
survive the scan at all, "ORDER NO. 11" reads as "ORDER NO. I", and Orissa's
three amendments all print as "ORDER NO. 12". A parser keyed on them loses
Bihar and Mysore outright. Nor can the publication sentence be trusted: Uttar
Pradesh's reads "in respct of ... is hereby publishd". What IS reliable is the
determining clause, which every order states twice: "The territorial
constituencies into which the State of X shall be divided". That is what names
the state here.

The gazette hyphenates across line ends relentlessly - "delimita-tion",
"Srika-kulam", "Harischand-rapuram" - and a seat whose name is split in two is
a seat lost or misnamed. The page text is de-hyphenated before anything else
looks at it, joining a line ending in a hyphen to a next line that begins in
lower case. A genuine hyphenated name is followed by a capital and survives.

An amending order has no Table A or Table B. That is what tells it apart from a
main order, and it is a better test than any wording, because the amendments are
phrased half a dozen ways. They are recorded, not parsed: WHAT THIS REGISTER
HOLDS IS EACH ORDER AS ORIGINALLY MADE. Where a state has amending orders they
are named with their pages so a reader knows the text here is not the last word.

WHAT CHECKS IT

Better than any other edition in this archive. Table A states a parliamentary
constituency's extent as a list of assembly constituency numbers, exactly as the
2008 order does, so the assembly seats cited across a state's parliamentary
seats must partition that state's assembly seats - every number from 1 to N
exactly once, no number twice, none beyond N. The two tables are separately
OCR'd passages hundreds of pages apart, so agreement between them is real
evidence and not a tautology. No outside authority is needed and none is used.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, NamedTuple

from pipelines.delimitation_common import (
    COLUMN_HEAD,
    DISTRICT_LINE,
    EM,
    PAGE_NUMBER,
    column_layout,
    fold,
    read_rows,
    ocr_suspect,
    parse_ac,
    parse_pc,
    repair_serials,
    sequence_check,
    split_entries,
)

ROOT = Path(__file__).resolve().parent.parent
PDF = ROOT / "data" / "raw" / "eci_delimitation" / "delimitation_orders_1967.pdf"
AC_OUT = ROOT / "schema" / "v0" / "ac_1967_order_register.json"
PC_OUT = ROOT / "schema" / "v0" / "pc_1967_order_register.json"
REPORT = ROOT / "docs" / "dpaco_1967_parse_report.json"

SOURCE_ID = "eci-delimitation-orders-1967"
LICENCE = "Government Order (legal reference)"
GRADE = "C"
EDITION = "1967"

# A line ending in a hyphen, continued by a lower-case letter on the next, is
# one word broken by the typesetter. Requiring lower case is what keeps
# "Neravy-" + "Grand Aldee" from being welded into one word.
HYPHEN_BREAK = re.compile(r"([A-Za-z])-[ \t]*\n[ \t]*([a-z])")

# A new gazette issue, and so the start of a new order or amendment.
NOTIFICATION = re.compile(r"DELIMITATION\s+COMMISSION", re.I)
SO_NUMBER = re.compile(r"S\.?\s*O\.?\s*\d", re.I)

# The determining clause, which is the only dependable name of the state.
DETERMINES = re.compile(
    r"constituencies\s+into\s+which\s+the\s+"
    r"(?:State|Union\s+[Tt]err\w*|[Tt]erritory)\s+of\s+"
    r"([A-Z][A-Za-z ,&.]{2,40}?)\s+shall\s+be\s+divided",
    re.I,
)
ORDER_NUMBER = re.compile(r"ORDER\s+NO\.?\s*\n?\s*([0-9]{1,2})\s*\n?\s*([A-E])?\b", re.I)
# How an amending order names the state whose order it alters.
AMENDS_STATE = re.compile(
    r"(?:State|Union\s+[Tt]err\w*|[Tt]erritory)\s+of\s+"
    r"([A-Z][A-Za-z ,&.]{2,40}?)\s*,?\s*namely", re.I)

# The section headings. "TABLE A" and "TABLE B" look like the obvious markers
# and are not: they print nine different ways across the volume ("TABLE A",
# "TABLE" then "A" on the next line, "TABLE—A", "TABLE-B", "TABLE." with the
# letter gone altogether), and the determining clause mentions "Table A" and
# "Table B" in prose several lines before either arrives. What is unambiguous is
# the heading under them, PARLIAMENTARY CONSTITUENCIES or ASSEMBLY
# CONSTITUENCIES, which also says which table it is without relying on the
# letter surviving. The character class excludes lower case, so the determining
# clause's "parliamentary and assembly constituencies" cannot match.
SECTION_HEAD = re.compile(
    r"^[^a-z]*\b(PARLIAMENTARY|ASSEMBLY)\b[^a-z]*\bCONSTITUENC\w*[^a-z]*$")
SECTION_HEAD_SPLIT = re.compile(r"^[^a-z]*\b(PARLIAMENTARY|ASSEMBLY)\b[^a-z]{0,4}$")
SECTION_HEAD_TAIL = re.compile(r"^[^a-z]*CONSTITUENC")
SECTION_KIND = {"PARLIAMENTARY": "pc", "ASSEMBLY": "ac"}

# Gazette furniture. None of it is part of an order.
RUNNING_HEAD = re.compile(
    r"GAZETTE\s+OF\s+INDIA|EXTRAORDINARY|PUBLISHED\s+BY\s+AUTHORITY|"
    r"REGISTERED\s+No|Separate\s+paging|separate\s+compilation|"
    r"PART\s*I+\s*[-–—]\s*(Section|SEC)|SEC\.\s*3\s*\(ii\)|NOTIFICATION|"
    r"DELIMITATION\s+COMMISSION|By\s+Order,|NEW\s+DELHI",
    re.I,
)
COLUMN_HEAD_1967 = re.compile(
    r"^\s*S\.?\s*No\.?\s*and\s+name|^\s*Extent\s*(of\s+constituency|in\s+terms)?\s*\.?\s*$|"
    r"^\s*Serial\s+No\.?\s*and\s+name",
    re.I,
)
TABLE_HEADING = re.compile(
    r"^\s*(PARLIAMENTARY|ASSEMBLY)\s+CONSTITUENC\w*\s*\.?\s*$", re.I)

# Nine of these orders qualify an extent by naming individual villages or
# panchayats, and print those lists in an APPENDIX after the constituencies.
# The appendix numbers its items 1..n, so reading into one turns a village list
# into hundreds of phantom seats: Gujarat's assembly part reads 1,249 seats
# instead of 168 without this boundary, and Andhra Pradesh's 822 instead of 287.
#
# Case matters and the match is deliberately NOT case-insensitive, for the same
# reason it is not in the 1976 parser: the extents refer to the appendix in
# almost every line ("the panchayats specified in item (8) of the Appendix"),
# and a case-blind test ends a part after its first seat. Every real appendix
# heading in this volume is set in capitals and stands alone on its line.
APPENDIX_LINE = re.compile(r"^[^a-z]*\b(APPENDIX|ANNEXURE)\b[^a-z]{0,20}$")

# "SRIKAKULAM" and "DISTRICT" land on separate lines often enough to matter:
# the district heading is set across two lines and the OCR keeps the break.
DISTRICT_TAIL = re.compile(r"^\s*(DISTRICTS?|REGION|DIVISION)\s*\.?\s*$")

# A state part is published only if its parse passes these.
MAX_REPAIRED_SHARE = 0.25
# Below this, the two tables disagree so badly that one of them was misread and
# the part must not be published: Madhya Pradesh reaches 43% and Goa, Daman and
# Diu 33%, and both are set as two-column tables that this parser reads as
# prose. Above it, a shortfall is the OCR eating reference numbers out of
# otherwise sound extents, which is reported per seat rather than suppressed -
# Assam accounts for 84% of its assembly seats and West Bengal 88%, and
# withholding those would hide two sound seat lists to hide a known gap in
# their extents. The figure is published per state either way.
MIN_PARTITION_AGREEMENT = 0.60

# The share of a state's assembly seats that its parliamentary extents may cite
# beyond the assembly table's highest serial before the part is withheld. Those
# citations are the one kind of mismatch that is a contradiction rather than a
# gap: a parliamentary seat comprising assembly seat 300 where the assembly
# table stops at 245 means one of the two numberings is wrong. Madhya Pradesh
# reaches 6% of its seats and Goa, Daman and Diu 53%, and both are withheld on
# other grounds as well; Maharashtra's four and Punjab's one are under two per
# cent and are reported rather than suppressed.
MAX_CONTRADICTION_SHARE = 0.05

# 1967 state names that are not today's. Each is a rename, not a boundary
# change, so the modern code is the same territory; where it is not, the name
# is carried unresolved rather than forced into a code.
STATE_ALIASES = {
    "MADRAS": "TN",
    "MYSORE": "KA",
}
# Union territories and bodies whose 1967 name has no modern state code, or
# whose order is not an assembly order at all. Each is carried under a
# documented key rather than dropped or guessed at.
COMPOSITE = {
    "GOA, DAMAN AND DIU": "GDD",
}


class ParseError(RuntimeError):
    """Raised when the document's structure cannot be recovered at all."""


class Order(NamedTuple):
    number: str | None     # as printed, "3" or "9A"; None where the OCR ate it
    state_name: str        # as the determining clause names it
    first_page: int        # 1-based, inclusive
    last_page: int         # 1-based, inclusive
    kind: str              # "delimitation", "no_table_found" or "other"


def read_pages(pdf: Path) -> list[str]:
    """Page text, de-hyphenated.

    De-hyphenation happens here, before any other code sees the text, because
    every later judgement - what is an entry, what is a name, what is a district
    heading - is made on whole words.
    """
    import pymupdf

    if not pdf.exists():
        raise ParseError(
            f"{pdf} is absent. It is a 41 MB scan of a bound gazette compilation "
            "and is not committed; see sources/in/sources.yaml for where it came "
            "from."
        )
    out = []
    with pymupdf.open(pdf) as doc:
        for i in range(doc.page_count):
            text = doc[i].get_text()
            previous = None
            while previous != text:
                previous = text
                text = HYPHEN_BREAK.sub(r"\1\2", text)
            out.append(text)
    return out


def flat(text: str) -> str:
    return " ".join(text.split())


def section_heads(lines: list[str]) -> dict[int, str]:
    """Which lines are a table heading, and which table each opens."""
    out: dict[int, str] = {}
    stripped = [ln.strip() for ln in lines]
    for i, bare in enumerate(stripped):
        m = SECTION_HEAD.match(bare)
        if m:
            out[i] = SECTION_KIND[m.group(1)]
            continue
        m = SECTION_HEAD_SPLIT.match(bare)
        if m and i + 1 < len(stripped) and SECTION_HEAD_TAIL.match(stripped[i + 1]):
            out[i] = SECTION_KIND[m.group(1)]
            out[i + 1] = ""      # the heading's second line, not an entry
    return out


def find_orders(pages: list[str]) -> tuple[list[Order], list[dict[str, Any]]]:
    """Split the volume into orders at its gazette notification pages.

    A notification page starts a new issue and therefore a new order, whether
    that order delimits constituencies or amends one that did. The state comes
    from the determining clause anywhere in the run, and the order number from
    the ORDER NO. heading where the scan left one legible.
    """
    starts = [
        i for i, t in enumerate(pages)
        if NOTIFICATION.search(t[:1200])
        and ("NOTIFICATION" in t[:1400].upper() or SO_NUMBER.search(t[:1600]))
    ]
    if not starts:
        raise ParseError(
            "no gazette notification page found; the text layer may be absent")

    orders: list[Order] = []
    problems: list[dict[str, Any]] = []
    for n, start in enumerate(starts):
        end = (starts[n + 1] - 1) if n + 1 < len(starts) else len(pages) - 1
        run = "\n".join(pages[start:end + 1])
        flattened = flat(run)
        names = [m.group(1).strip(" ,.") for m in DETERMINES.finditer(flattened)]
        # An order that divides a state into constituencies states so, and at
        # least one of its tables carries a heading this parser knows. Having
        # only one of the two tables is normal and not a defect: Delhi and Jammu
        # and Kashmir were given parliamentary constituencies alone, and
        # Pondicherry and the Delhi Metropolitan Council assembly ones.
        kinds = set(section_heads(run.split("\n")).values()) - {""}
        m = ORDER_NUMBER.search(run[:1600])
        number = (m.group(1) + (m.group(2) or "")).strip() if m else None

        if not names:
            # No determining clause, so this order does not divide a state into
            # constituencies. Orders 1, 1A and 1B allocate seats among the
            # States, 2, 2A and 2B deal with Nagaland, and the rest amend an
            # order already made. An amendment still names its state, but in the
            # phrasing "amendments in the said Order ... in respect of the State
            # of Bihar, namely", so that is what is looked for here.
            amended = AMENDS_STATE.search(flattened)
            orders.append(Order(number,
                                amended.group(1).strip(" ,.") if amended else "",
                                start + 1, end + 1, "other"))
            continue

        # Where the clause appears more than once it is normally the same state
        # restated for the second table. At pages 524 to 552 it is not: a Jammu
        # and Kashmir order and the Delhi Metropolitan Council order share one
        # run, because the Delhi one is printed in the Delhi Administration's
        # own gazette and carries no line this parser reads as a notification.
        # The run is read as the state it opens with, and the problem is
        # recorded so that the second order is known to be unread rather than
        # absent.
        if len(set(names)) > 1:
            problems.append({
                "page": start + 1,
                "problem": f"pages {start + 1} to {end + 1} name more than one "
                           f"state {sorted(set(names))}; the run is read as "
                           f"{names[0]!r}, the first named, and the other "
                           "order in it is NOT read",
            })
        orders.append(Order(number, names[0], start + 1, end + 1,
                            "delimitation" if kinds else "no_table_found"))
    return orders, problems


def resolve_code(state_name: str) -> tuple[str | None, str | None]:
    """Map a 1967 state name to a registry code, without guessing."""
    from pipelines.states import UnknownStateError, resolve_state

    cleaned = re.sub(r"\s+", " ", state_name).strip(" ,.")
    key = cleaned.upper()
    if key in COMPOSITE:
        return COMPOSITE[key], (
            f"{cleaned} was one Union Territory under this order and has no "
            "single modern state code; it is carried as a documented composite."
        )
    if key in STATE_ALIASES:
        return STATE_ALIASES[key], (
            f"the order names this state {cleaned}, renamed since."
        )
    try:
        return resolve_state(cleaned).state_code, None
    except (UnknownStateError, KeyError, ValueError):
        return None, f"no registry code resolves the name {cleaned!r}."


def sections(pages: list[str], order: Order) -> dict[str, Any]:
    """The order's Table A and Table B lines, with the gazette furniture gone.

    Table A runs from its heading to Table B's, and Table B from its heading to
    the end of the order. Anything before Table A is the notification and the
    determining clauses, which are prose about the order rather than the order's
    constituencies.
    """
    out: dict[str, Any] = {"pc": [], "ac": []}
    on_pages: dict[str, list[int]] = {"pc": [], "ac": []}
    seen: set[str] = set()
    appendix_page: int | None = None
    current: str | None = None
    for p in range(order.first_page - 1, order.last_page):
        if appendix_page is not None:
            break
        raw_lines = pages[p].split("\n")
        # Rejoin a district heading the typesetter broke in two.
        lines: list[str] = []
        for raw in raw_lines:
            if DISTRICT_TAIL.match(raw) and lines and lines[-1].strip() \
                    and lines[-1].strip().upper() == lines[-1].strip():
                lines[-1] = lines[-1].rstrip() + " " + raw.strip()
                continue
            lines.append(raw)
        heads = section_heads(lines)
        for i, raw in enumerate(lines):
            bare = raw.strip()
            if APPENDIX_LINE.match(bare):
                appendix_page = p + 1
                break
            if i in heads:
                if heads[i]:
                    current = heads[i]
                    seen.add(current)
                continue
            if current is None or not bare:
                continue
            if RUNNING_HEAD.search(bare):
                continue
            if COLUMN_HEAD.match(bare) or COLUMN_HEAD_1967.match(bare):
                continue
            if TABLE_HEADING.match(bare):
                continue
            if fold(bare) == fold(order.state_name):
                continue
            if PAGE_NUMBER.match(bare):
                continue
            out[current].append(raw.rstrip())
            if not on_pages[current] or on_pages[current][-1] != p:
                on_pages[current].append(p)
    out["appendix_page"] = appendix_page
    out["pages"] = on_pages
    out["tables_present"] = sorted(seen)
    return out


# A seat's serial at the head of the name column of a table. The 1967 orders
# that use a table print it "26." and sometimes "34-", so both are taken.
COLUMN_ENTRY = re.compile(r"^[.,;:'\s]*(\d{1,3})\s*[.\-)]?\s*(?=[^\d])")

# The median per-page gap, in points, at which an order is read as a two-column
# table rather than as prose. Measured over each order's own pages, the three
# table-set orders come out at 20.4 (Tripura), 30.1 (Kerala) and 30.8 (Madhya
# Pradesh), and the widest prose order at 17.0 (Goa, Daman and Diu). So the
# threshold separates them, but by 3.4 points and not by a mile: Goa is the
# order to watch if this is ever changed, and it is withheld on other grounds
# in any case.
#
# What matters is that this is a measurement of how the order is TYPESET, not a
# score for a reading. Which reader to use is not decided by which one returns
# more seats - that test picks the column reader for Manipur's parliamentary
# table, where it finds eleven seats in a territory that had two.
COLUMN_LAYOUT_GAP = 20.0


def read_columns(doc: Any, order: Order) -> dict[str, Any]:
    """Read a table-set order by where its words sit, not line by line.

    Madhya Pradesh, Kerala and Goa, Daman and Diu set their 1967 tables in two
    columns while every other order in the volume runs its entries on as prose.
    Read as prose their pages give a column of names followed by a column of
    extents with nothing joining them.

    This does its own heading detection rather than taking the line reader's,
    and that is the whole reason Kerala's assembly table is here at all. On
    page 166 the two columns interleave in the text stream - "ASSEMBLY", then
    "OF INDIA EXTRAORDINARY", then "TABLE B", then "CONSTITUENCIES" - so no
    line and no pair of adjacent lines is the heading, and the line reader
    found none. Rebuilt into rows, "ASSEMBLY | CONSTITUENCIES" is one row and
    the heading is plain. Kerala's assembly part went from nothing at all to
    its full count on that one change.
    """
    page_indices = list(range(order.first_page - 1, order.last_page))
    pages = [doc[i] for i in page_indices]
    is_table, split, median_gap = column_layout(
        pages, COLUMN_LAYOUT_GAP, drop_leaders=True)
    out: dict[str, Any] = {"pc": [], "ac": [], "tables_present": [],
                           "median_gap": round(median_gap, 1),
                           "column_boundary": None if split is None else round(split, 1),
                           "is_table": is_table, "appendix_page": None}
    if not is_table or split is None:
        return out

    entries: dict[str, list[dict[str, Any]]] = {"pc": [], "ac": []}
    current: str | None = None
    district: str | None = None
    for i in page_indices:
        if out["appendix_page"] is not None:
            break
        rows, _ = read_rows(doc[i], drop_leaders=True, fixed_split=split)
        for row in rows:
            joined = f"{row.left} {row.right}".strip()
            if not joined:
                continue
            if APPENDIX_LINE.match(joined):
                out["appendix_page"] = i + 1
                break
            head = section_heads([joined])
            if head:
                current = head[0]
                if current and current not in out["tables_present"]:
                    out["tables_present"].append(current)
                district = None
                continue
            if current is None:
                continue
            if RUNNING_HEAD.search(joined) or TABLE_HEADING.match(joined)                     or COLUMN_HEAD_1967.match(joined) or COLUMN_HEAD.match(joined):
                continue
            if fold(joined) == fold(order.state_name):
                continue
            if DISTRICT_LINE.match(joined):
                # "CANNANORE" in one column and "DISTRICT" in the other, which
                # is why the test is on the two joined and not on each. Per
                # column it reads as a seat named Cannanore and shifts every
                # serial in the state by one.
                district = re.sub(r"\s+", " ", joined).strip(" .")
                continue
            if row.left:
                m = COLUMN_ENTRY.match(row.left)
                if m:
                    entries[current].append({
                        "serial": int(m.group(1)),
                        "district": district,
                        "name": row.left[m.end():].strip(),
                        "extent_lines": [row.right] if row.right else [],
                    })
                    continue
                if PAGE_NUMBER.match(row.left) and not row.right:
                    continue
            if row.right and entries[current]:
                entries[current][-1]["extent_lines"].append(row.right)

    # The prose machinery reads "Name<em dash>extent", so the two cells are
    # rejoined into that shape. Doing it this way means reservation, name
    # tidying, the OCR-suspect test and the assembly references are read by
    # exactly the same code for a table order as for a prose one.
    for kind, found in entries.items():
        for entry in found:
            if not re.search(r"[A-Za-z]{3}", entry["name"]):
                continue
            extent = " ".join(entry["extent_lines"]).strip()
            out[kind].append({
                "serial": entry["serial"],
                "district": entry["district"],
                "text": f"{entry['name']}{EM}{extent}",
            })
    return out


def finish_entries(entries: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    """Number and read entries the column reader has already split out."""
    numbered = repair_serials(entries)
    return (parse_pc(numbered, paren_refs=True) if kind == "pc"
            else parse_ac(numbered))


def finish(lines: list[str], kind: str) -> list[dict[str, Any]]:
    """Read a table's lines into rows, trying the dotless serial form as well.

    Madras, Manipur and Tripura print "28 ARKONAM.<em dash>..." with no full
    stop after the serial, and the rest print "28. Arkonam.<em dash>...". Which
    an order uses is not stated anywhere, so both are tried and the reading
    that finds more entries is kept. That is a choice between two readings of
    the same pages, not a loosening: the dotless form still requires the em
    dash, and on an order that does not use it the two readings agree.
    """
    best: list[dict[str, Any]] = []
    for dotless in (False, True):
        entries, _orphans = split_entries(lines, kind, dotless_serials=dotless)
        if len(entries) > len(best):
            best = entries
    entries = repair_serials(best)
    return parse_pc(entries, paren_refs=True) if kind == "pc" else parse_ac(entries)


def partition_check(pc_rows: list[dict[str, Any]],
                    ac_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Do the parliamentary extents account for the assembly seats exactly once?

    This is the one verification in the archive that needs no outside
    authority. The two tables are separately OCR'd passages, often tens of
    pages apart, and every assembly seat belongs to exactly one parliamentary
    constituency, so each table is a test of the other.

    What the mismatches mean matters more than how many there are, and they do
    not all mean the same thing, so they are reported apart:

    claimed_by_none is a seat read in Table B that no parliamentary extent
    cites. Table A lost the reference, not Table B the seat.

    confirms_a_seat_table_b_lost is the useful one. It is a number Table A
    cites, below the assembly part's highest serial, for which Table B yielded
    no entry. Andhra Pradesh's Table B loses the entries numbered 8, 97, 98,
    109, 118, 136, 216, 229, 230 and 252, and Table A cites every one of them:
    forty pages away, the other table says those seats exist. That is evidence
    of what the parse is missing, not of a contradiction.

    beyond_the_highest_serial IS a contradiction, and the only one here that
    should alarm anybody: a parliamentary extent citing an assembly seat
    numbered higher than any the assembly table reaches means one of the two
    numberings is wrong.
    """
    seats = {r["seat_no"] for r in ac_rows if r["seat_no"]}
    highest = max(seats) if seats else 0
    claims: Counter[int] = Counter()
    for row in pc_rows:
        claims.update(row["assembly_constituencies"])
    claimed = set(claims)
    doubled = sorted(n for n, c in claims.items() if c > 1)
    unclaimed = sorted(seats - claimed)
    missing_but_cited = sorted(n for n in claimed - seats if 1 <= n <= highest)
    beyond = sorted(n for n in claimed - seats if n > highest)
    agreed = len(seats & claimed)
    return {
        "assembly_seats_read": len(seats),
        "highest_assembly_serial": highest,
        "cited_exactly_once": agreed - len([n for n in doubled if n in seats]),
        "claimed_by_two_or_more": doubled,
        "claimed_by_none": unclaimed,
        "confirms_a_seat_table_b_lost": missing_but_cited,
        "beyond_the_highest_serial": beyond,
        "agreement": round(agreed / len(seats), 4) if seats else None,
    }


def gate(rows: list[dict[str, Any]], check: dict[str, Any], kind: str,
         partition: dict[str, Any] | None) -> list[str]:
    """Reasons this state part must not be published.

    The bars are the 1961 parser's, plus the one this edition makes possible.
    A part that fails is named and measured in the report rather than pooled
    with the parts that worked.
    """
    reasons: list[str] = []
    if not rows:
        reasons.append("no constituencies were recognised in its table")
        return reasons
    if check["seats"] > check["highest"]:
        reasons.append(
            f"{check['seats']} entries were read but the highest serial is "
            f"{check['highest']}, so some are phantom rows"
        )
    repaired = sum(1 for r in rows if r["serial_ocr_repaired"]) / len(rows)
    if repaired > MAX_REPAIRED_SHARE:
        reasons.append(
            f"{repaired:.0%} of serials had to be inferred from document order, "
            f"above the {MAX_REPAIRED_SHARE:.0%} bar"
        )
    if partition is not None and partition["agreement"] is not None:
        if partition["agreement"] < MIN_PARTITION_AGREEMENT:
            reasons.append(
                f"the parliamentary extents account for only "
                f"{partition['agreement']:.0%} of the assembly seats, below "
                f"the {MIN_PARTITION_AGREEMENT:.0%} bar, so one of the two "
                "tables was misread"
            )
        seats = partition["assembly_seats_read"]
        contradictions = len(partition["beyond_the_highest_serial"])
        if seats and contradictions / seats > MAX_CONTRADICTION_SHARE:
            reasons.append(
                f"{contradictions} parliamentary extents cite an assembly seat "
                f"numbered above the assembly table's highest, which is "
                f"{contradictions / seats:.0%} of its seats and above the "
                f"{MAX_CONTRADICTION_SHARE:.0%} bar; the two numberings "
                "contradict each other"
            )
    return reasons


def build(pdf: Path, only: set[str] | None = None) -> dict[str, Any]:
    import pymupdf

    pages = read_pages(pdf)
    orders, problems = find_orders(pages)
    doc = pymupdf.open(pdf)

    ac: dict[str, list[dict[str, Any]]] = {}
    pc: dict[str, list[dict[str, Any]]] = {}
    meta: dict[str, dict[str, Any]] = {}
    checks: dict[str, dict[str, Any]] = {}
    withheld: list[dict[str, Any]] = []
    not_parsed: list[dict[str, Any]] = []

    for order in orders:
        code, note = resolve_code(order.state_name)
        key = code or (f"UNRESOLVED:{order.state_name}" if order.state_name
                       else "UNNAMED")
        if order.kind != "delimitation":
            # An order that does not divide a state into constituencies, or one
            # that does but whose tables this parser could not find. The second
            # is the more important to record: Pondicherry, Jammu and Kashmir
            # and the Delhi Metropolitan Council each got an order that is in
            # this volume and is NOT in these registers, and a reader who is
            # not told that will take their absence for an absence of seats.
            not_parsed.append({
                "state": key,
                "state_name_in_order": order.state_name or None,
                "order_number_as_printed": order.number,
                "pages": [order.first_page, order.last_page],
                "why": ("it delimits constituencies but no table heading in it "
                        "was recognised, so nothing was read from it"
                        if order.kind == "no_table_found" else
                        "it allocates seats, concerns Nagaland, or amends an "
                        "order already made; it does not itself divide a state "
                        "into constituencies"),
                "delimits_constituencies": order.kind == "no_table_found",
            })
            continue
        if only and key not in only:
            continue

        # Two readers, and the typesetting decides which: see COLUMN_LAYOUT_GAP.
        columns = read_columns(doc, order)
        if columns["is_table"]:
            found = columns
            pc_rows = finish_entries(columns["pc"], "pc")
            ac_rows = finish_entries(columns["ac"], "ac")
        else:
            found = sections(pages, order)
            pc_rows = finish(found["pc"], "pc")
            ac_rows = finish(found["ac"], "ac")
        # The cross-check compares two tables, so it says nothing at all unless
        # both of them were read. Reporting 0% agreement where one side is
        # simply absent would look like a contradiction between the tables
        # instead of a gap in what was read.
        both = {"pc", "ac"} <= set(found["tables_present"])
        partition = partition_check(pc_rows, ac_rows) if both else None

        entry = meta.setdefault(key, {
            "state_name_in_order": order.state_name,
            "state_code": code,
            "order_number_as_printed": order.number,
            "pages": [order.first_page, order.last_page],
            "appendix_page": found["appendix_page"],
            "read_as": "two_column_table" if columns["is_table"] else "prose",
            "median_column_gap_points": columns["median_gap"],
            "column_boundary": columns["column_boundary"],
        })
        if note:
            entry["state_code_note"] = note
        if key in checks:
            problems.append({
                "page": order.first_page,
                "problem": f"a second order for {key} at pages "
                           f"{order.first_page}-{order.last_page}; the first "
                           "is kept and this one is not parsed",
            })
            continue

        checks[key] = {"partition": partition,
                       "tables_in_the_order": found["tables_present"]}
        for kind, rows in (("pc", pc_rows), ("ac", ac_rows)):
            if kind not in found["tables_present"]:
                # No heading for this table was recognised in the order, and
                # that is ALL this says. Sometimes the order has no such table:
                # Delhi was given parliamentary constituencies and no assembly
                # ones. Sometimes it has one whose heading did not survive the
                # scan: Kerala's assembly table is there on the page and its
                # heading is not. Nothing in the text distinguishes the two, so
                # neither is claimed. The pages are named in the report for a
                # reader to look at.
                checks[key][kind] = {
                    "table_heading_recognised": False,
                    "pages_to_check": [order.first_page, order.last_page],
                    "note": ("no heading for this table was recognised, so "
                             "nothing was read from it. Whether the order "
                             "contains no such table or contains one whose "
                             "heading the scan destroyed cannot be told from "
                             "this text."),
                }
                continue
            check = sequence_check([r.get("pc_no") or r.get("seat_no")
                                    for r in rows
                                    if r.get("pc_no") or r.get("seat_no")])
            check["table_heading_recognised"] = True
            reasons = gate(rows, check, kind,
                           partition if kind == "pc" else None)
            check["published"] = not reasons
            check["withheld_because"] = reasons
            checks[key][kind] = check
            if reasons:
                withheld.append({
                    "state": key, "part": kind,
                    "seats_found": check["seats"],
                    "highest_serial": check["highest"],
                    "pages": [order.first_page, order.last_page],
                    "reasons": reasons,
                })
                continue
            (pc if kind == "pc" else ac)[key] = rows

    return {"pages": len(pages), "ac": ac, "pc": pc, "meta": meta,
            "checks": checks, "problems": problems, "withheld": withheld,
            "not_parsed": not_parsed, "orders": len(orders)}


def completeness(built: dict[str, Any], kind: str) -> dict[str, dict[str, Any]]:
    """Per state, how much of its part this register actually holds.

    Passing the bars means the rows that were read are coherent, not that none
    are missing, and not one of these fifteen assembly parts is whole. Andhra
    Pradesh's numbering reaches 287, which is the number of assembly seats the
    1967 order gave it, and 274 of those 287 numbers were recovered. The report
    lists the missing numbers; so does this, because a reader of the register
    has no reason to open the report.
    """
    out: dict[str, dict[str, Any]] = {}
    for code, rows in built[kind].items():
        check = built["checks"].get(code, {}).get(kind, {})
        missing = check.get("missing", [])
        out[code] = {
            "seats_published": len(rows),
            "highest_serial_in_order": check.get("highest"),
            "serials_not_recovered": missing,
            "complete": not missing and not check.get("repeated"),
        }
    return out


def partitions(built: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The cross-check between the two tables, per state, published not buried.

    This is the measure that makes the 1967 edition better evidenced than any
    other in the archive, so it belongs in the register rather than only in the
    report. Where it is below 1.0 the parliamentary extents do not account for
    every assembly seat, and the seats they miss are named.
    """
    out: dict[str, dict[str, Any]] = {}
    for code, parts in built["checks"].items():
        check = parts.get("partition")
        if not check:
            continue
        out[code] = check
    return out


def summarise(built: dict[str, Any]) -> dict[str, Any]:
    ac_rows = [r for rows in built["ac"].values() for r in rows]
    pc_rows = [r for rows in built["pc"].values() for r in rows]
    agreements = [p["agreement"] for p in partitions(built).values()
                  if p.get("agreement") is not None]
    return {
        "orders_in_the_volume": built["orders"],
        "orders_not_read": len(built["not_parsed"]),
        "orders_that_delimit_and_were_not_read": [
            o for o in built["not_parsed"] if o["delimits_constituencies"]],
        "ac_seats": len(ac_rows),
        "pc_seats": len(pc_rows),
        "ac_states": len(built["ac"]),
        "pc_states": len(built["pc"]),
        "ac_names_ocr_suspect": sum(1 for r in ac_rows if r["name_ocr_suspect"]),
        "pc_names_ocr_suspect": sum(1 for r in pc_rows if r["name_ocr_suspect"]),
        "serials_repaired": sum(1 for r in ac_rows + pc_rows
                                if r["serial_ocr_repaired"]),
        "ac_states_contiguous": sum(1 for v in built["checks"].values()
                                    if v.get("ac", {}).get("contiguous")),
        "pc_states_contiguous": sum(1 for v in built["checks"].values()
                                    if v.get("pc", {}).get("contiguous")),
        "partition_agreement_lowest": min(agreements) if agreements else None,
        "partition_agreement_states": len(agreements),
        "states_with_a_perfect_partition": sorted(
            code for code, p in partitions(built).items()
            if p.get("agreement") == 1.0),
        "states_with_no_contradiction": sum(
            1 for p in partitions(built).values()
            if not p.get("beyond_the_highest_serial")),
        "seats_table_a_confirms_table_b_lost": {
            code: p["confirms_a_seat_table_b_lost"]
            for code, p in partitions(built).items()
            if p.get("confirms_a_seat_table_b_lost")},
        "parts_withheld": len(built["withheld"]),
        "withheld": built["withheld"],
        "reservation_counts": {
            "ac": dict(Counter(r["reservation"] for r in ac_rows)),
            "pc": dict(Counter(r["reservation"] for r in pc_rows)),
        },
    }


def write_outputs(built: dict[str, Any], summary: dict[str, Any], pdf: Path) -> None:
    common = {"source_id": SOURCE_ID, "licence": LICENCE, "grade": GRADE,
              "edition": EDITION}
    unread = summary["orders_that_delimit_and_were_not_read"]
    scan_note = (
        "Parsed from a SCAN of a bound gazette compilation with an OCR text "
        "layer. The type is better than the 1961 order's and the structure is "
        "the 1976 order's - running prose, one entry a seat - but the scan "
        "hyphenates across line ends constantly, so the text is de-hyphenated "
        "before it is read: a line ending in a hyphen is joined to a next line "
        "beginning in lower case. Without that step 'Srika-kulam' and "
        "'Harischand-rapuram' are two words each and the seats carrying them "
        "are lost. Characters are still not reliable. "
        f"{summary['ac_names_ocr_suspect']} assembly and "
        f"{summary['pc_names_ocr_suspect']} parliamentary names are flagged "
        "name_ocr_suspect, and THAT IS A FLOOR, NOT THE DAMAGE RATE: the flag "
        "catches only mechanical tells - a digit inside a name, a glyph no "
        "name is set in, a name beginning in lower case because its first "
        "letter is gone, a capital standing inside a word where a letter was "
        "misread - so a misreading that is still a plausible word passes it. "
        "An unflagged "
        "name is not a verified one. Nothing is auto-corrected; name_raw keeps "
        "the original for a reader to judge."
    )
    coverage = (
        f"PARTIAL, AND DELIBERATELY SO. {summary['ac_seats']} assembly seats in "
        f"{summary['ac_states']} states and {summary['pc_seats']} parliamentary "
        f"seats in {summary['pc_states']} states are published here. "
        f"{summary['parts_withheld']} state parts were parsed and then WITHHELD "
        "because the parse did not pass its own integrity bars, and each is "
        "named with its measurements in docs/dpaco_1967_parse_report.json. "
        "Madhya Pradesh and Kerala set their tables in two columns where the "
        "rest of the volume sets them as prose, which this parser reads as "
        "prose and therefore reads wrongly; they are withheld rather than "
        "published mangled. "
        f"{len(unread)} orders in the volume DO delimit constituencies and were "
        "not read at all, because no table heading in them was recognised: "
        + ", ".join(f"{o['state']} at pages {o['pages'][0]}-{o['pages'][1]}"
                    for o in unread) + ". "
        "A STATE ABSENT FROM THIS REGISTER IS NOT A STATE WITH NO SEATS. Nor is "
        "a state PRESENT a complete one: each state's 'completeness' entry "
        "gives the seats published, the highest serial the order prints and the "
        "serial numbers not recovered, and marks a state complete only when "
        "none are missing."
    )
    amendments_note = (
        "WHAT THIS HOLDS IS EACH ORDER AS ORIGINALLY MADE. The volume also "
        "contains the amending orders - 3A, 5B, 5C, 6A, 6B, 8A, 9A to 9E, 10A, "
        "11A, 12A, 13A, 14A, 15A, 16A to 16E, 17A, 19A, 22A - which alter an "
        "order already published, and NONE OF THEM IS APPLIED HERE. They are "
        "listed with their pages in docs/dpaco_1967_parse_report.json under "
        "orders_not_read. For any state that has one, the text in this register "
        "is the order as first made and not the law as it stood at the 1967 "
        "election."
    )
    verification = (
        "Stronger than for any other edition in this archive, and it needs no "
        "outside authority. Table A states a parliamentary constituency's "
        "extent as a list of assembly constituency numbers, so the assembly "
        "seats cited across a state's parliamentary seats must account for that "
        "state's assembly seats exactly once. The two tables are separately "
        "OCR'd passages, often tens of pages apart, so their agreement is "
        f"evidence. It is measured for {summary['partition_agreement_states']} "
        "states and published per state under 'partition'. What the mismatches "
        "mean is not one thing, so they are kept apart there. A seat the "
        "extents never cite is a reference Table A lost. A number Table A "
        "cites for which Table B yielded no entry is the opposite, and is the "
        "useful case: Andhra Pradesh's Table B loses the entries numbered 8, "
        "97, 98, 109, 118, 136, 216, 229, 230 and 252, and Table A cites every "
        "one of them, so forty pages away the other table confirms that those "
        "seats exist and that this parse, not the order, is what is missing "
        "them. Only a citation ABOVE the assembly table's highest serial is a "
        "real contradiction, and there is not one in "
        f"{summary['states_with_no_contradiction']} of the "
        f"{summary['partition_agreement_states']} measured states. The second "
        "test is the document's own arithmetic: serials "
        f"must run 1..N within a state and part. "
        f"{summary['ac_states_contiguous']} states' assembly serials and "
        f"{summary['pc_states_contiguous']} states' parliamentary serials do so "
        "with no gap or repeat, and every seat not accounted for is listed by "
        "number."
    )
    geometry = (
        "None. This is the legal text of the Delimitation Commission's orders "
        "of 1963 to 1967. No boundary geometry exists in this archive for this "
        "edition. The extents cannot be resolved to units from the text "
        "alone: of its 2,806 assembly constituencies, 82 per cent are defined "
        "wholly or partly by revenue micro-units - patwari, revenue inspector "
        "and kanungo circles, parganas, firkas, gram panchayats, police "
        "stations - for which this archive holds no boundary at any vintage, "
        "and 1,332 subtract one of them from a larger area. All but six of "
        "its 435 parliamentary seats are lists of assembly constituencies, so "
        "a 1967 parliamentary map is an exact dissolve of a 1967 assembly "
        "map, and waits only on that. Measured by "
        "pipelines/audit_extent_resolvability.py; see "
        "docs/extent_resolvability_report.json."
    )

    AC_OUT.write_text(json.dumps({
        "reference": ("Assembly constituencies as determined by the "
                      "Delimitation Commission, 1963-1967"),
        **common,
        "note": (
            "Table B of each State's order under the Delimitation Commission "
            "Act, 1962, and so the map of the 1967 and 1971 general elections. "
            "The extent text is captured verbatim and is NOT a village list: "
            "the units are taluks, tahsils, unions, panchayats, circles and "
            "municipal wards, and the village lists that qualify them are in a "
            "per-State Appendix which is not parsed. " + scan_note
        ),
        "as_originally_made": amendments_note,
        "coverage": coverage,
        "verification": verification,
        "reservation_caveat": (
            "Reservation is what the order marks against an individual seat, "
            "as '(SC)' or '(ST)' after its name, exactly as clause (3) of each "
            "order provides."
        ),
        "geometry": geometry,
        "states": summary["ac_states"],
        "constituencies": summary["ac_seats"],
        "completeness": completeness(built, "ac"),
        "partition": partitions(built),
        "orders": built["meta"],
        "register": built["ac"],
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    PC_OUT.write_text(json.dumps({
        "reference": ("Parliamentary constituencies as determined by the "
                      "Delimitation Commission, 1963-1967"),
        **common,
        "note": (
            "Table A of each State's order. Unlike the 1961 order and like the "
            "2008 one, this edition states a parliamentary constituency's "
            "extent as a list of the assembly constituencies it comprises, so "
            "assembly_constituencies is populated for most seats and is the "
            "basis of the cross-check described under verification. Two "
            "reference forms appear, '(1) Ichapuram' and '1-Dhanaha', "
            "sometimes both in one order, and both are read. " + scan_note
        ),
        "as_originally_made": amendments_note,
        "coverage": coverage,
        "verification": verification,
        "geometry": geometry,
        "states": summary["pc_states"],
        "parliamentary_constituencies": summary["pc_seats"],
        "completeness": completeness(built, "pc"),
        "partition": partitions(built),
        "orders": built["meta"],
        "register": built["pc"],
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    REPORT.write_text(json.dumps({
        "source_id": SOURCE_ID,
        "pdf": str(pdf.relative_to(ROOT)).replace("\\", "/"),
        "pages": built["pages"],
        "summary": summary,
        "per_state_checks": built["checks"],
        "orders_not_read": built["not_parsed"],
        "structure_problems": built["problems"],
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pdf", type=Path, default=PDF)
    ap.add_argument("--only", nargs="*", default=None,
                    help="limit to these state codes, for debugging")
    args = ap.parse_args(argv)

    built = build(args.pdf, set(args.only) if args.only else None)
    summary = summarise(built)
    if not args.only:
        write_outputs(built, summary, args.pdf)
    ac_rows = [r for rows in built["ac"].values() for r in rows]
    pc_rows = [r for rows in built["pc"].values() for r in rows]
    print(f"pages                  {built['pages']}")
    print(f"orders                 {built['orders']}")
    unread = [o for o in built["not_parsed"] if o["delimits_constituencies"]]
    print(f"orders not read        {len(built['not_parsed'])}"
          f" (of which {len(unread)} do delimit constituencies)")
    for item in unread:
        print(f"  NOT READ {item['state']} pages {item['pages']}")
    print(f"assembly seats         {len(ac_rows)} in {len(built['ac'])} states")
    print(f"parliamentary seats    {len(pc_rows)} in {len(built['pc'])} states")
    print(f"parts withheld         {len(built['withheld'])}")
    for item in built["withheld"]:
        print(f"  WITHHELD {item['state']} {item['part']}: {item['reasons'][0]}")
    for item in built["problems"]:
        print(f"  PROBLEM p{item['page']}: {item['problem']}")
    for code, parts in sorted(built["checks"].items()):
        p = parts["partition"] or {"agreement": None,
                                   "claimed_by_two_or_more": [],
                                   "claimed_by_none": [],
                                   "confirms_a_seat_table_b_lost": [],
                                   "beyond_the_highest_serial": []}
        def shape(part: dict[str, Any]) -> str:
            if not part.get("table_heading_recognised"):
                return " unread "
            return f"{part['seats']:>3}/{part['highest']:<3}"
        print(f"  {code:<14} ac {shape(parts['ac'])} pc {shape(parts['pc'])} "
              f"partition {p['agreement']} "
              f"uncited {len(p['claimed_by_none']):>3} "
              f"confirms-lost {len(p['confirms_a_seat_table_b_lost']):>3} "
              f"contradicts {len(p['beyond_the_highest_serial'])}")
    if not args.only:
        for path in (AC_OUT, PC_OUT, REPORT):
            print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
