"""Parse the Delimitation of Parliamentary and Assembly Constituencies Order, 1961.

This is the map of the 1962 and 1967 general elections: the 1956 order as
amended and revised by the Election Commission under section 7 of the
Two-Member Constituencies (Abolition) Act, 1961. With the 1976 order already
read, it takes the archive's legal coverage back another fifteen years.

It is printed quite differently from the 1976 order, and that difference decides
the whole approach. The 1976 order runs its entries on as prose - "Name.<em
dash>extent" - so it can be read line by line. This order sets its
constituencies in a TWO-COLUMN TABLE:

    Serial No. and name of        Extent of constituency
    constituency
    10. Pachipenta (ST)           Salur taluk (excluding Salur and Arikithota
                                  firkas).
    11. Salur                     Salur and Arikithota firkas in Salur taluk;
                                  Pedamanapuram firka and the villages in
                                  Donkinivalasa firka specified in item (12)
                                  of the Appendix, in Bobbili taluk.

Read line by line, a table like that comes out as a column of names followed by
a column of extents, with nothing left to say which belongs to which. So the
rows are rebuilt from WORD COORDINATES: the widest gap in the x positions where
words begin gives the column boundary, words are bucketed into lines by y, and
each extent line is attached to the last seat name at or above it.

The one subtlety is that an extent's first line often sits a point or two ABOVE
its name's baseline, so attaching strictly downwards loses it. TOLERANCE allows
a line slightly above a name to belong to it, which is why Parvathipuram keeps
the first of its five extent lines.

The OCR is of much the same quality as the 1976 order's - "Narasnnapeta" for
Narasannapeta, "Karirnganj" for Karimganj, "M1ZO" for MIZO - so the same
numeric judgement applies and is shared from pipelines.delimitation_common:
document order referees the printed serials, because a scan damages digits but
not the order of the entries on the page.

Schedules I onwards carry one state each, split into Part A for parliamentary
and Part B for assembly constituencies, under district headings. Each state's
village lists follow in an Appendix, which this parser stops at: the appendix
numbers its villages 1..n, and reading into it turns a village list into
phantom constituencies, which is exactly how the 1976 parse first went wrong.

Run:
    python -m pipelines.parse_dpaco_1961
    python -m pipelines.parse_dpaco_1961 --state AP
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, NamedTuple

from pipelines.delimitation_common import (
    PAGE_NUMBER,
    ROW_HEIGHT,
    SPLIT_RANGE,
    TOLERANCE,
    Row,
    fold,
    read_rows,
    ocr_suspect,
    repair_serials,
    reservation_of,
    sequence_check,
    tidy_name,
)

ROOT = Path(__file__).resolve().parent.parent
PDF = ROOT / "data" / "raw" / "eci_delimitation" / "dpaco_1961.pdf"
AC_OUT = ROOT / "schema" / "v0" / "ac_1961_order_register.json"
PC_OUT = ROOT / "schema" / "v0" / "pc_1961_order_register.json"
REPORT = ROOT / "docs" / "dpaco_1961_parse_report.json"

SOURCE_ID = "eci-dpaco-1961"
LICENCE = "Government Order (legal reference)"
GRADE = "C"
EDITION = "1961"

# ROW_HEIGHT, TOLERANCE and SPLIT_RANGE are imported from
# pipelines/delimitation_common.py along with the table reader itself. The
# boundary between the two columns is still found per page here, which is what
# this parser was built and tested on; the 1967 parser pools a whole part's
# pages instead, because its two table states jitter badly page by page.
#
# An extent shorter than this is a bare name, not a description of territory.
VILLAGE_EXTENT_CHARS = 25
# The share of a page's numbered rows that must be bare names before the page
# is read as a village list and skipped.
VILLAGE_LIST_SHARE = 0.6

PART_A = re.compile(r"Part\s*[-.–—]?\s*A\b[^\n]{0,24}Parl", re.I)
# "Part B-Assembly Constituencies", with room for what the scan does to it.
# Madras's heading on page 263 reads "Fart ... B- -Assembly Covshtu", and a
# pattern allowing only one character between the B and the word missed it, so
# forty pages of Madras stayed labelled Part A and the state's whole assembly
# part - 206 seats - was read as nothing at all. Loosening the separator admits
# page 263 and no other page in the order.
PART_B = re.compile(r"(?:Part\s*[-.–—]?\s*)?B\s*[-.–—\s]{0,4}Assembly\s+C", re.I)
SCHEDULE_HEAD = re.compile(r"SCHEDULE\s*[-.–—]?\s*([IVXL]{1,7})\b", re.I)
COLUMN_HEAD = re.compile(
    r"Serial\s*No|Extent\s+(of|in\s+terms)|name\s+of\s*$|^\s*Part\s*$|"
    r"^\s*\(?\d\)?\s*$|Constituenc|APPENDIX|ANNEXURE|DISTRICT",
    re.I,
)
DISTRICT_LINE = re.compile(r"^[A-Z][A-Z0-9 .,&'\-/()]{2,48}(DISTRICT|DlSTKIOT|DISTEICT)\b", re.I)

# An appendix of village lists, which ends the part. Unlike the 1976 order this
# edition prints the header in mixed case, so case cannot separate the header
# from the extents' constant cross-references to it ("specified in item (12) of
# the Appendix"). What separates them is that the header stands alone on its
# line, with nothing else on that line in either column.
# "Appendix", optionally with the page number the running head sets beside it.
# Madras's appendix head is one cell reading "Appendix 21", and a pattern that
# allowed nothing after the word missed every odd page of it, so six pages of
# village lists were read as constituencies. The trailing number is only
# allowed because this match means nothing on its own: it has to be confirmed
# by APPENDIX_BODY on the same page or the next before it ends a part.
APPENDIX_ALONE = re.compile(r"^\s*(APPENDIX|ANNEXURE)\s*\.?\s*\d{0,3}\s*\.?\s*$", re.I)
# The village lists themselves, which confirm an appendix has begun.
APPENDIX_BODY = re.compile(
    r"(Villages?|Hamlets?)\s+in\b.{0,90}?(included\s+in|excluded\s+from)", re.I | re.S)

ENTRY = re.compile(r"^[.,;:'\s]*(\d{1,3})\s*\.\s*(?=[^\d])")
# Madras prints its serials with no full stop at all - "9 Mylapore", "21
# Sriperumbudur" - where every other state in the order prints "9. Mylapore".
# This is only ever tried on the NAME column of the table, where a number
# followed by a name is the whole cell and there is nothing else it could be,
# and only after the dotted form has failed. The length limit keeps it off a
# line of extent prose that has strayed left of the column boundary.
ENTRY_DOTLESS_CELL = re.compile(r"^[.,;:'\s]*(\d{1,3})\s+(?=[A-Za-z])")
NAME_CELL_CHARS = 45
# A seat whose serial the OCR destroyed, recognised by its name alone. Kept
# narrow: in a table column a bare capitalised word IS the whole cell, so this
# would be far too loose applied to the extent column.
NAMED_ONLY = re.compile(r"^([A-Z][A-Za-z][A-Za-z .'()\-/]{2,40})$")

STATE_ALIASES = {
    "MADRAS": "TN",
    "MYSORE": "KA",
    "BOMBAY": "MH",
}


class ParseError(RuntimeError):
    pass


class Part(NamedTuple):
    schedule: str
    state_name: str
    kind: str
    first_page: int
    last_page: int


# The table reader - how a page's rows are rebuilt from word
# coordinates, and where the boundary between the two columns is -
# lives in pipelines/delimitation_common.py, because two of the 1967
# orders are set as tables inside an otherwise prose volume and need
# the same reading. ROW_HEIGHT, TOLERANCE and SPLIT_RANGE come from
# there too; this parser keeps its per-page boundary, which is what it
# was built and tested on.


def state_on_page(text: str) -> str | None:
    """The state named in a page's running head, if any resolves.

    Nearly every page of this order carries its state's name at the top, which
    turns out to be the only dependable way to tell whose seats are on it: the
    schedule headings themselves often omit the name, and the OCR mangles the
    roman numerals.

    The name is returned upper-cased, because it becomes half of the label a
    page is grouped by and the running head is not typeset consistently. Pages
    101 to 116 head "GUJARAT" and pages 105 to 146 head "Gujarat"; taking the
    case as given split one state's assembly part into two, and the smaller
    fragment was then published under the state's own code as though it were
    the whole of Gujarat. Karnataka's assembly part and West Bengal's
    parliamentary part split the same way.
    """
    from pipelines.states import UnknownStateError, resolve_state

    for line in text[:400].split("\n")[:7]:
        candidate = re.sub(r"\s+", " ", re.sub(r"[^A-Za-z &]", " ", line)).strip()
        if not 4 <= len(candidate) <= 28:
            continue
        if STATE_ALIASES.get(candidate.upper()):
            return candidate.upper()
        try:
            resolve_state(candidate)
            return candidate.upper()
        except (UnknownStateError, KeyError, ValueError):
            continue
    return None


def find_parts(pages: list[str]) -> tuple[list[Part], dict[tuple[str, str], list[int]], list[dict[str, Any]]]:
    """Group the pages by whose seats are on them and which part they belong to.

    This is not the page-range walk the 1976 parser does, because THIS SCAN HAS
    MISBOUND LEAVES. Page 54 is "SCHEDULE VI / Madhya Pradesh / A-Parliamentary
    Constituencies", sitting in the middle of Assam's pages, while Madhya
    Pradesh's own run is at 172 to 255. A parser that assumed a state's pages
    were contiguous would either lose those two leaves or hand Assam's assembly
    seats to Madhya Pradesh.

    So pages are labelled rather than sliced: each page takes the state from its
    running head, carrying the last one forward where a head is missing, and the
    part kind from the last Part A or Part B heading seen. Pages that end up
    with the same (state, kind) label are then parsed together in page order,
    wherever in the volume they happen to sit.
    """
    labelled: dict[tuple[str, str], list[int]] = {}
    schedules: dict[tuple[str, str], str] = {}
    problems: list[dict[str, Any]] = []
    state: str | None = None
    kind: str | None = None
    saw_marker = False

    for i, text in enumerate(pages):
        head = text[:600]
        named = state_on_page(text)
        if named:
            state = named
        if PART_A.search(head):
            kind, saw_marker = "pc", True
        elif PART_B.search(head):
            kind, saw_marker = "ac", True
        if state is None or kind is None:
            continue
        key = (state, kind)
        labelled.setdefault(key, []).append(i)
        if key not in schedules:
            m = SCHEDULE_HEAD.search(head)
            if m:
                schedules[key] = m.group(1).upper()

    if not saw_marker:
        raise ParseError("no Part A or Part B heading found; the text layer may be absent")

    parts: list[Part] = []
    for (state_name, kind_name), page_list in labelled.items():
        if not page_list:
            continue
        parts.append(Part(schedules.get((state_name, kind_name), ""), state_name,
                          kind_name, min(page_list), max(page_list)))
    return parts, labelled, problems


def resolve_code(state_name: str) -> tuple[str | None, str | None]:
    """Map a 1961 state name to a registry code, without guessing.

    Three of the names are of states that were later renamed rather than
    reorganised, and the registry does not alias the old names: Madras became
    Tamil Nadu in 1969, Mysore became Karnataka in 1973, and Bombay State was
    split into Gujarat and Maharashtra in 1960. Bombay should not appear in a
    1961 order at all, and is mapped only so that its appearance is visible
    rather than silently dropped.
    """
    key = STATE_ALIASES.get(re.sub(r"[^A-Za-z &]", " ", state_name).strip().upper())
    if key:
        return key, (
            f"the order names this state {state_name.strip()!r}; "
            "recorded under its present code"
        )
    from pipelines.states import UnknownStateError, resolve_state

    try:
        return resolve_state(state_name).state_code, None
    except (UnknownStateError, KeyError, ValueError):
        return None, f"no registry alias for the name {state_name.strip()!r}"


def is_village_list_page(rows: list[Row]) -> bool:
    """Whether a page is a list of villages rather than of constituencies.

    This is the single biggest source of error in reading this volume, and it
    cannot be settled by looking for a heading. Each state's order was typeset
    by its own office: most append their village lists under "Appendix", Madhya
    Pradesh heads them "Annexure", Uttar Pradesh interleaves them with the
    constituencies so there is no boundary to find at all, and West Bengal has
    none. But every one of them NUMBERS its villages 1..n, which is why reading
    into such a page invents hundreds of constituencies whose serials restart
    over and over.

    What separates the two kinds of page is not a word but a shape. A
    constituency's extent is a paragraph - a taluk, its exclusions, the villages
    specified in some item of the appendix. A village is a bare name. So a page
    whose numbered rows are mostly bare names is a village list, whatever it
    calls itself, and whatever state it belongs to.
    """
    numbered = [r for r in rows if ENTRY.match(r.left)]
    if len(numbered) < 4:
        return False
    bare = sum(1 for r in numbered if len(r.right.strip()) < VILLAGE_EXTENT_CHARS)
    return bare / len(numbered) >= VILLAGE_LIST_SHARE


def collect_entries(doc: Any, part: Part, page_list: list[int]) -> tuple[list[dict[str, Any]], int | None, int]:
    """Walk a part's pages and pair each seat name with its extent lines."""
    entries: list[dict[str, Any]] = []
    district: str | None = None
    appendix_page: int | None = None
    split: float | None = None
    unattached = 0
    village_pages = 0

    for p in page_list:
        if appendix_page is not None:
            break
        rows, split = read_rows(doc[p], split)
        if is_village_list_page(rows):
            village_pages += 1
            continue
        page_text = doc[p].get_text()
        for row in rows:
            line = row.left or row.right
            # Madras sets its appendix running head across both columns, as
            # "Appendix" in one and the page number in the other, so a test
            # that needed one column empty never fired and the parse read on
            # into the village lists: 845 entries for a state with 206 seats.
            # The number was reported, and the part withheld, so nothing wrong
            # was published - but a figure like that in a report is worse than
            # no figure, because it looks like a measurement.
            if row.left and row.right:
                if APPENDIX_ALONE.match(row.left) and PAGE_NUMBER.match(row.right):
                    line = row.left
                elif APPENDIX_ALONE.match(row.right) and PAGE_NUMBER.match(row.left):
                    line = row.right
            if APPENDIX_ALONE.match(line) and not (
                    row.left and row.right and line not in (row.left, row.right)):
                # Confirm with the village-list wording on this page or the
                # next, so a stray "Appendix" in an extent cannot end the part.
                ahead = page_text + (doc[p + 1].get_text() if p + 1 < doc.page_count else "")
                if APPENDIX_BODY.search(ahead):
                    appendix_page = p + 1
                    break
            if COLUMN_HEAD.search(row.left) or COLUMN_HEAD.search(row.right):
                continue
            joined = f"{row.left} {row.right}".strip()
            if DISTRICT_LINE.match(joined):
                # "SRIKAKULAM | DISTRICT .." puts the name in one column and
                # the word in the other, so a per-column test reads the name as
                # a seat and shifts every serial in the state by one.
                district = re.sub(r"\s+", " ", joined).strip(" .")
                continue
            if row.left:
                m = ENTRY.match(row.left)
                if m is None and len(row.left) <= NAME_CELL_CHARS:
                    m = ENTRY_DOTLESS_CELL.match(row.left)
                if m:
                    entries.append({
                        "serial": int(m.group(1)),
                        "district": district,
                        "name_raw": row.left[m.end():].strip(),
                        "extent_lines": [],
                        "page": p + 1,
                    })
                    if row.right:
                        entries[-1]["extent_lines"].append(row.right)
                    continue
            if row.right:
                if entries and row.y >= entries[-1].get("_y", -1e9) - TOLERANCE:
                    entries[-1]["extent_lines"].append(row.right)
                elif entries:
                    entries[-1]["extent_lines"].append(row.right)
                else:
                    unattached += 1
    return entries, appendix_page, unattached, village_pages


def finish(entries: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    numbered = repair_serials(entries)
    rows: list[dict[str, Any]] = []
    for entry in numbered:
        extent = re.sub(r"\s+", " ", " ".join(entry["extent_lines"])).strip()
        extent = re.sub(r"^[.,;:\s]+", "", extent)
        reservation, name = reservation_of(entry["name_raw"])
        name = tidy_name(name)
        row: dict[str, Any] = {
            "name_en": name,
            "name_raw": entry["name_raw"],
            "reservation": reservation,
            "extent": extent,
            "page": entry["page"],
            "name_ocr_suspect": ocr_suspect(name),
            "serial_ocr_repaired": entry["serial_ocr_repaired"],
        }
        if kind == "pc":
            row["pc_no"] = entry["serial"]
            row["pc_no_as_printed"] = entry["serial_as_printed"]
            refs = sorted({int(n) for n in re.findall(r"\b(\d{1,3})\s*[-–—]", extent)})
            row["assembly_constituencies"] = refs
        else:
            row["seat_no"] = entry["serial"]
            row["seat_no_as_printed"] = entry["serial_as_printed"]
            row["district"] = entry["district"]
        rows.append(row)
    return rows


def build(pdf: Path, only: set[str] | None = None) -> dict[str, Any]:
    import pymupdf

    if not pdf.exists():
        raise ParseError(
            f"{pdf} is absent. It is a 22 MB scan of a government order and is "
            "not committed; see sources/in/sources.yaml for where it came from."
        )
    with pymupdf.open(pdf) as doc:
        pages = [doc[i].get_text() for i in range(doc.page_count)]
        parts, labelled, problems = find_parts(pages)

        ac: dict[str, list[dict[str, Any]]] = {}
        pc: dict[str, list[dict[str, Any]]] = {}
        meta: dict[str, dict[str, Any]] = {}
        checks: dict[str, dict[str, Any]] = {}
        orphans: list[dict[str, Any]] = []
        withheld: list[dict[str, Any]] = []

        for part in parts:
            code, note = resolve_code(part.state_name)
            key = code or f"UNRESOLVED:{part.state_name.strip()}"
            if only and key not in only:
                continue
            meta.setdefault(key, {
                "schedule": part.schedule or None,
                "state_name_in_order": part.state_name.strip(),
                "state_code": code,
            })
            if note:
                meta[key]["state_code_note"] = note

            page_list = labelled[(part.state_name, part.kind)]
            entries, appendix_page, unattached, village_pages = collect_entries(
                doc, part, page_list)
            if appendix_page is not None:
                meta[key]["appendix_page"] = appendix_page
            if village_pages:
                meta[key]["village_list_pages_skipped"] = village_pages
            if unattached:
                orphans.append({"state": key, "part": part.kind,
                                "extent_lines_before_any_seat": unattached})
            rows = finish(entries, part.kind)
            serials = [r.get("pc_no") or r.get("seat_no") for r in rows]
            check = sequence_check([s for s in serials if s])
            check["pages"] = [part.first_page + 1, part.last_page + 1]
            check["page_count"] = len(page_list)
            existing = checks.setdefault(key, {})
            if part.kind in existing:
                # Two runs of pages resolved to the same state and part, which
                # means the running head was read two different ways and there
                # is no telling which run is the state's real part or whether
                # together they are one. Keeping the larger is what this code
                # used to do, and it silently left the smaller run's seats
                # published under the state's code; picking either is a guess,
                # so the state is withheld and the collision is recorded.
                target = pc if part.kind == "pc" else ac
                target.pop(key, None)
                reason = (
                    f"two runs of pages both resolved to {key} {part.kind}: "
                    f"pages {existing[part.kind]['pages']} and "
                    f"{check['pages']}; which is the state's part cannot be "
                    "told from the scan"
                )
                for item in withheld:
                    if item["state"] == key and item["part"] == part.kind:
                        break
                else:
                    withheld.append({"state": key, "part": part.kind,
                                     "seats_found": check["seats"],
                                     "highest_serial": check["highest"],
                                     "pages": check.get("page_count"),
                                     "reasons": [reason]})
                existing[part.kind]["published"] = False
                existing[part.kind].setdefault("withheld_because", []).append(reason)
                problems.append({"page": check["pages"][0], "problem": reason})
                continue
            existing[part.kind] = check
            reasons = gate(rows, check, part.kind)
            check["published"] = not reasons
            check["withheld_because"] = reasons
            if reasons:
                withheld.append({"state": key, "part": part.kind,
                                 "seats_found": check["seats"],
                                 "highest_serial": check["highest"],
                                 "pages": check.get("page_count"),
                                 "reasons": reasons})
                continue
            (pc if part.kind == "pc" else ac)[key] = rows

    return {"pages": len(pages), "ac": ac, "pc": pc, "meta": meta,
            "checks": checks, "problems": problems, "orphans": orphans,
            "withheld": withheld}


#
# A state is published only if its parse passes these, because this volume is a
# compilation of orders typeset by fifteen different offices and no single set
# of rules reads all of them. Uttar Pradesh interleaves its village lists with
# its constituencies instead of appending them, Madhya Pradesh heads its lists
# "Annexure" where the others use "Appendix", West Bengal has none, and Tamil
# Nadu's Part B heading is not recognised at all, so its forty pages stay
# labelled Part A and nothing matches. Those states come out inflated or empty,
# and a register that pooled them with the sound ones would report about 4,500
# assembly seats where there were roughly 3,100 - confidently, and wrongly.
#
# So the gate is per state rather than per document. A state that fails is
# named, measured and left out, which is worth more than a total that cannot be
# trusted anywhere. None of these bars needs an outside authority: they are
# questions about the parse's own coherence.
#
# More entries than serial numbers means phantom rows.
# A state where most serials had to be inferred from position is a state whose
# rows were not read correctly, whatever the totals look like.
MAX_REPAIRED_SHARE = 0.25
# A seat with no extent text is a row whose columns did not pair up.
MIN_EXTENT_RECOVERY = 0.90


def gate(rows: list[dict[str, Any]], check: dict[str, Any], kind: str) -> list[str]:
    """Reasons this state's part must not be published. Empty means it may be."""
    reasons: list[str] = []
    if not rows:
        reasons.append("no constituencies were recognised on its pages")
        return reasons
    if check["seats"] > check["highest"]:
        reasons.append(
            f"{check['seats']} entries against a highest serial of "
            f"{check['highest']}, so some are phantom rows"
        )
    repaired = sum(1 for r in rows if r["serial_ocr_repaired"]) / len(rows)
    if repaired > MAX_REPAIRED_SHARE:
        reasons.append(
            f"{repaired:.0%} of serials had to be inferred from document order, "
            f"above the {MAX_REPAIRED_SHARE:.0%} bar"
        )
    if kind == "ac":
        with_extent = sum(1 for r in rows if r["extent"]) / len(rows)
        if with_extent < MIN_EXTENT_RECOVERY:
            reasons.append(
                f"only {with_extent:.0%} of seats kept an extent, below the "
                f"{MIN_EXTENT_RECOVERY:.0%} bar, so the columns did not pair up"
            )
    return reasons


def summarise(built: dict[str, Any]) -> dict[str, Any]:
    ac_rows = [r for rows in built["ac"].values() for r in rows]
    pc_rows = [r for rows in built["pc"].values() for r in rows]
    empty_extent = sum(1 for r in ac_rows if not r["extent"])
    return {
        "ac_seats": len(ac_rows),
        "pc_seats": len(pc_rows),
        "ac_states": len(built["ac"]),
        "pc_states": len(built["pc"]),
        "ac_names_ocr_suspect": sum(1 for r in ac_rows if r["name_ocr_suspect"]),
        "pc_names_ocr_suspect": sum(1 for r in pc_rows if r["name_ocr_suspect"]),
        "ac_name_suspect_rate": round(
            sum(1 for r in ac_rows if r["name_ocr_suspect"]) / len(ac_rows), 4)
        if ac_rows else None,
        "ac_seats_with_no_extent": empty_extent,
        "ac_extent_recovery_rate": round(1 - empty_extent / len(ac_rows), 4) if ac_rows else None,
        "serials_repaired": sum(1 for r in ac_rows + pc_rows if r["serial_ocr_repaired"]),
        "ac_states_contiguous": sum(1 for v in built["checks"].values()
                                    if v.get("ac", {}).get("contiguous")),
        "pc_states_contiguous": sum(1 for v in built["checks"].values()
                                    if v.get("pc", {}).get("contiguous")),
        "ac_missing_serials": {k: v["ac"]["missing"] for k, v in built["checks"].items()
                               if v.get("ac", {}).get("missing")},
        "pc_missing_serials": {k: v["pc"]["missing"] for k, v in built["checks"].items()
                               if v.get("pc", {}).get("missing")},
        "states_withheld": len(built["withheld"]),
        "withheld": built["withheld"],
        "reservation_counts": {
            "ac": dict(Counter(r["reservation"] for r in ac_rows)),
            "pc": dict(Counter(r["reservation"] for r in pc_rows)),
        },
    }


def completeness(built: dict[str, Any], kind: str) -> dict[str, dict[str, Any]]:
    """Per state, how much of its part this register actually holds.

    Passing the integrity bars is not the same as being whole. A state can be
    published with no phantom rows, no doubtful serials and every extent paired
    up, and still be missing seats the scan did not yield: Andhra Pradesh's
    assembly part numbers up to 300, which is right, but only 265 of those
    numbers were recovered. The missing ones are reported in the parse report,
    which a reader of the register has no reason to open, so each state says
    here how many of its seats are present and which numbers are not.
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


def write_outputs(built: dict[str, Any], summary: dict[str, Any], pdf: Path) -> None:
    common = {"source_id": SOURCE_ID, "licence": LICENCE, "grade": GRADE,
              "edition": EDITION}
    scan_note = (
        "Parsed from a SCAN with an OCR text layer, and from a TWO-COLUMN TABLE "
        "rather than the running prose of the 1976 order, so the rows were "
        "rebuilt from word coordinates: the widest gap in the x positions where "
        "words begin gives the column boundary, and each extent line is attached "
        "to the last seat name at or above it. Characters are not reliable - "
        "'Narasnnapeta' for Narasannapeta, 'Karirnganj' for Karimganj. "
        f"{summary['ac_names_ocr_suspect']} assembly and "
        f"{summary['pc_names_ocr_suspect']} parliamentary names are flagged "
        "name_ocr_suspect, and THAT IS A FLOOR, NOT THE DAMAGE RATE: the flag "
        "catches only mechanical tells - a digit inside a name, a glyph no "
        "name is set in, a name beginning in lower case because its first "
        "letter is gone, a capital standing inside a word where a letter was "
        "misread - so a misreading that is still a plausible word passes it. "
        "An unflagged name "
        "is not a verified one. Nothing is auto-corrected; name_raw keeps the "
        "original for a reader to judge."
    )
    coverage = (
        f"PARTIAL, AND DELIBERATELY SO. {summary['ac_seats']} assembly seats in "
        f"{summary['ac_states']} states and {summary['pc_seats']} parliamentary "
        f"seats in {summary['pc_states']} states are published here. "
        f"{summary['states_withheld']} state parts were parsed and then WITHHELD "
        "because the parse did not pass its own integrity bars; each is named "
        "with its measurements in docs/dpaco_1961_parse_report.json. This volume "
        "is a compilation of orders typeset by fifteen different offices, and no "
        "one set of rules reads them all: Uttar Pradesh interleaves its village "
        "lists with its constituencies, Madhya Pradesh heads them 'Annexure' "
        "where others use 'Appendix', West Bengal has none, and Tamil Nadu's "
        "Part B heading is not recognised at all. Pooling the states that failed "
        "with the ones that worked would have reported about 4,500 assembly "
        "seats where there were roughly 3,100. A state absent from this register "
        "is therefore NOT a state with no seats in the 1961 order - it is a "
        "state this parse could not read well enough to publish. Nor is a state "
        "PRESENT here necessarily a complete one: passing the integrity bars "
        "means the rows that were read are coherent, not that none are missing. "
        "Each state's 'completeness' entry gives the seats published, the "
        "highest serial the order prints, and the serial numbers that were not "
        "recovered; only the states marked complete hold their whole part."
    )
    verification = (
        "There is no usable summary table in this order to check a parse "
        f"against, so the test applied is the document's own arithmetic: "
        "serial numbers must run 1..N within a state and part. "
        f"{summary['ac_states_contiguous']} states' assembly serials and "
        f"{summary['pc_states_contiguous']} states' parliamentary serials do so "
        "with no gap or repeat, and every seat not accounted for is listed by "
        "number in docs/dpaco_1961_parse_report.json. Because the rows are "
        "reassembled geometrically, a second measure matters here that does not "
        "arise for the 1976 order: whether each seat kept its extent at all. "
        f"{summary['ac_extent_recovery_rate']:.1%} of assembly seats carry one, "
        f"and the {summary['ac_seats_with_no_extent']} that do not are reported "
        "rather than dropped."
    )

    AC_OUT.write_text(json.dumps({
        "reference": "Assembly constituencies as defined by the Delimitation Order, 1961",
        **common,
        "note": (
            "The 1956 order as amended and revised under section 7 of the "
            "Two-Member Constituencies (Abolition) Act, 1961, and so the map of "
            "the 1962 and 1967 general elections. The extent text is captured "
            "verbatim and is NOT a village list: the units are taluks, tahsils, "
            "firkas, hoblis, circles and municipal wards, and the order's village "
            "lists are in a per-state Appendix which is not parsed. " + scan_note
        ),
        "coverage": coverage,
        "verification": verification,
        "reservation_caveat": (
            "Reservation here is only what is marked against an individual seat, "
            "as '(SC)' or '(ST)' after its name. This order predates the state "
            "reorganisations of 1963 to 1972, and where it states a state's "
            "reservation once rather than per seat this column will not show it."
        ),
        "geometry": (
            "None. This is the legal text of the 1961 order. No boundary "
            "geometry exists in this archive for the 1961 edition, and the "
            "extents cannot be resolved to units from the text alone. Of its "
            "2,053 assembly constituencies, 81 per cent are defined wholly or "
            "partly by revenue micro-units - patwari and revenue inspector "
            "circles, parganas, firkas, gram panchayats, police stations - for "
            "which this archive holds no boundary at any vintage, and 872 "
            "subtract one of them from a larger area. Its parliamentary table "
            "is a different case: all 306 seats are lists of assembly "
            "constituencies, so a 1961 parliamentary map is an exact dissolve "
            "of a 1961 assembly map, and waits only on that. Measured by "
            "pipelines/audit_extent_resolvability.py; see "
            "docs/extent_resolvability_report.json."
        ),
        "states": summary["ac_states"],
        "constituencies": summary["ac_seats"],
        "completeness": completeness(built, "ac"),
        "schedules": built["meta"],
        "register": built["ac"],
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    PC_OUT.write_text(json.dumps({
        "reference": (
            "Parliamentary constituencies as defined by the Delimitation Order, 1961"
        ),
        **common,
        "note": (
            "Part A of each schedule states a parliamentary constituency's "
            "extent. Unlike the 1976 and 2008 orders, this edition usually "
            "describes it in the same territorial units as an assembly seat "
            "rather than as a list of assembly seat numbers, so "
            "assembly_constituencies is populated only where numbered "
            "references actually appear and is empty for most seats. That is a "
            "property of the order, not a parse failure. " + scan_note
        ),
        "coverage": coverage,
        "verification": verification,
        "states": summary["pc_states"],
        "parliamentary_constituencies": summary["pc_seats"],
        "completeness": completeness(built, "pc"),
        "schedules": built["meta"],
        "register": built["pc"],
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    REPORT.write_text(json.dumps({
        "source_id": SOURCE_ID,
        "pdf": str(pdf.relative_to(ROOT)).replace("\\", "/"),
        "pages": built["pages"],
        "summary": summary,
        "per_state_checks": built["checks"],
        "structure_problems": built["problems"],
        "unattached_extent_lines": built["orphans"],
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pdf", default=str(PDF))
    ap.add_argument("--state", action="append")
    args = ap.parse_args(argv)

    built = build(Path(args.pdf), set(args.state) if args.state else None)
    summary = summarise(built)
    write_outputs(built, summary, Path(args.pdf))

    print(f"pages                  {built['pages']}")
    print(f"assembly seats         {summary['ac_seats']} in {summary['ac_states']} states")
    print(f"parliamentary seats    {summary['pc_seats']} in {summary['pc_states']} states")
    print(f"AC serials contiguous  {summary['ac_states_contiguous']}/{summary['ac_states']}")
    print(f"PC serials contiguous  {summary['pc_states_contiguous']}/{summary['pc_states']}")
    print(f"extent recovered       {summary['ac_extent_recovery_rate']} "
          f"({summary['ac_seats_with_no_extent']} seats with none)")
    print(f"names OCR-suspect      {summary['ac_names_ocr_suspect']} ac, "
          f"{summary['pc_names_ocr_suspect']} pc")
    print(f"serials repaired       {summary['serials_repaired']}")
    print(f"states withheld        {summary['states_withheld']}")
    for item in built["withheld"]:
        print(f"  WITHHELD {item['state']} {item['part']}: {item['reasons'][0]}")
    for problem in built["problems"]:
        print(f"  problem: {problem}")
    print(f"wrote {AC_OUT.relative_to(ROOT)}")
    print(f"wrote {PC_OUT.relative_to(ROOT)}")
    print(f"wrote {REPORT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
