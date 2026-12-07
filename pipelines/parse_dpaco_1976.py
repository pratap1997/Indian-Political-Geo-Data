"""Parse the Delimitation of Parliamentary and Assembly Constituencies Order, 1976.

This is the legal record of India's third delimitation - the one that fixed the
constituency map used from 1977 until the 2008 order replaced it, and which is
still the operative order for the seats the 2008 order left alone. Reading it
gives the archive a seat register for an edition that has none.

It differs from the 2008 order in one way that governs everything here. The 2008
PDF carries a clean digital text layer, so parsing it is mostly a question of
reading columns in the right order. The 1976 PDF is a SCAN with an OCR layer of
middling quality, and the OCR damages exactly the characters that matter most:

    "T?ble showing the allocation of seats"      (Table)
    "i4i-Palrnaner(SC)"                          (141-Palmaner)
    "Parliamentar5'c<rstituercies"               (Parliamentary constituencies)
    "I I ."                                      (11.)
    "Sang3ria"                                   (Sangaria)

So a parse of this document cannot be presented the way the 2008 parse was. Two
consequences are built into this pipeline rather than left to a reader:

GRADE. The register is graded C, not A. The structure is recovered reliably; the
individual characters are not. Names and extents carry OCR damage at a rate this
pipeline measures and publishes rather than estimates.

VERIFICATION WITHOUT AN AUTHORITY. Schedules I and II of the order carry the
seat totals that would be the natural cross-check, but they are tables, and the
OCR has collapsed their columns into unusable rubble ("IC" for 10, "I I ." for
11, counts and SC/ST columns interleaved). They are not parsed, and nothing here
is checked against them. What is checked instead is the document's own internal
arithmetic: within a state and a part, constituency serial numbers must run 1..N
with no gap and no repeat. That test needs no outside authority, it is exactly
the thing OCR breaks, and every seat it cannot account for is reported by number.

The order's own structure, as printed:

    Schedule I      Lok Sabha seat allocation            (table, not parsed)
    Schedule II     Legislative Assembly seat counts     (table, not parsed)
    Schedules III-XXVIII   one per State/UT, each split into
                    Part A - parliamentary constituencies, stated as a list of
                             assembly constituencies, as in 2008
                    Part B - assembly constituencies, stated as extent prose
                             (taluks, tahsils, circles, villages, wards)
    Annexure I      Jammu and Kashmir assembly constituencies
    Annexure II     Sikkim assembly constituencies
    Annexure III    Delhi Metropolitan Council constituencies

Not every schedule has both parts: Jammu and Kashmir (IX) and Delhi (XXV) carry
parliamentary constituencies only, their assembly seats being in the annexures.

Run:
    python -m pipelines.parse_dpaco_1976
    python -m pipelines.parse_dpaco_1976 --state AP --state KL
"""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any, Iterable, NamedTuple

from pipelines.delimitation_common import (
    AC_REF,
    COLUMN_HEAD,
    CORROBORATION,
    DISTRICT_LINE,
    EM,
    ENTRY_LINE,
    ENTRY_START,
    LOOKAHEAD,
    MAX_JUMP,
    NOT_A_NAME,
    PAGE_NUMBER,
    RESERVATION,
    ROMAN,
    ROMAN_START,
    fold,
    _entry_opening,
    ocr_suspect,
    parse_ac,
    parse_pc,
    repair_serials,
    reservation_of,
    roman_to_int,
    sequence_check,
    single_digit_variant,
    split_entries,
    split_name_and_extent,
    tidy_name,
)

ROOT = Path(__file__).resolve().parent.parent
PDF = ROOT / "data" / "raw" / "eci_delimitation" / "dpaco_1976.pdf"
AC_OUT = ROOT / "schema" / "v0" / "ac_1976_order_register.json"
PC_OUT = ROOT / "schema" / "v0" / "pc_1976_order_register.json"
REPORT = ROOT / "docs" / "dpaco_1976_parse_report.json"

SOURCE_ID = "eci-dpaco-1976"
LICENCE = "Government Order (legal reference)"
GRADE = "C"
EDITION = "1976"


# The schedule and annexure numbering of the order, as printed in its table of
# contents. The roman numeral is the document's own key; the name is what its
# schedule header page prints. Goa, Daman and Diu was one Union Territory in
# 1976 and has no modern state code, so it is carried as a documented composite
# rather than silently split or dropped.
COMPOSITE_CODE = "GDD"
COMPOSITE_PARTS = ("GA", "DD")

SCHEDULES: tuple[tuple[str, str], ...] = (
    ("III", "ANDHRA PRADESH"),
    ("IV", "ASSAM"),
    ("V", "BIHAR"),
    ("VI", "GUJARAT"),
    ("VII", "HARYANA"),
    ("VIII", "HIMACHAL PRADESH"),
    ("IX", "JAMMU AND KASHMIR"),
    ("X", "KARNATAKA"),
    ("XI", "KERALA"),
    ("XII", "MADHYA PRADESH"),
    ("XIII", "MAHARASHTRA"),
    ("XIV", "MANIPUR"),
    ("XV", "MEGHALAYA"),
    ("XVI", "NAGALAND"),
    ("XVII", "ORISSA"),
    ("XVIII", "PUNJAB"),
    ("XIX", "RAJASTHAN"),
    ("XX", "TAMIL NADU"),
    ("XXI", "TRIPURA"),
    ("XXII", "UTTAR PRADESH"),
    ("XXIII", "WEST BENGAL"),
    ("XXIV", "ARUNACHAL PRADESH"),
    ("XXV", "DELHI"),
    ("XXVI", "GOA, DAMAN AND DIU"),
    ("XXVII", "MIZORAM"),
    ("XXVIII", "PONDICHERRY"),
)

ANNEXURES: tuple[tuple[str, str, str], ...] = (
    ("I", "JAMMU AND KASHMIR", "assembly constituencies"),
    ("II", "SIKKIM", "assembly constituencies"),
    ("III", "DELHI", "metropolitan council constituencies"),
)

# Schedules that print parliamentary constituencies only; their assembly seats
# are in an annexure. Recording this means a missing Part B is a known fact
# about the order rather than a silent hole in the parse.
PC_ONLY = {"IX", "XXV"}


SCHEDULE_HEAD = re.compile(r"SCHEDULE\s*(?:N[O0]\.?)?\s*[-–—.]?\s*([IVXL]{1,7})\b", re.I)
ANNEXURE_HEAD = re.compile(r"ANNEXURE\s*(?:N[O0]\.?)?\s*[-–—.]?\s*([IVXL]{1,4})\b", re.I)
PART_A = re.compile(r"PART\s*[.\-–—]?\s*A\b[.\-–—\s]*PARL", re.I)
PART_B = re.compile(r"PART\s*[.\-–—]?\s*B\b[.\-–—\s]*ASSEM", re.I)
# Tripura prints "PART-B ASSEMBLY" with the dash on the other side of the letter.
PART_B_ALT = re.compile(r"PART\s*[.\-–—]?\s*B\s*ASSEM", re.I)
# A schedule headed straight into its assembly seats, with no part division.
ASSEMBLY_ONLY_HEAD = re.compile(r"^\s*ASSEMBLY\s+CONSTITUENC", re.I | re.M)

# The machinery that reads an entry out of running prose - what opens one,
# what is a heading, what is a wrapped name, how a parliamentary extent's
# assembly references are found - lives in pipelines/delimitation_common.py,
# because the 1967 volume prints the same way and the judgements in it were
# paid for by reading these pages.

# Every schedule that qualifies a constituency's extent by naming individual
# villages prints those lists in an APPENDIX after the constituency entries.
# The appendix numbers its villages 1..n, so parsing past this line turns a
# village list into hundreds of phantom constituencies. It ends the part.
#
# Case matters here and the match is deliberately NOT case-insensitive. The
# extents cross-refer to the appendix constantly ("excluding the villages
# specified in item (5) of the Appendix"), and the OCR wraps that reference
# onto a line of its own often enough that a case-blind test ends Gujarat's
# Part B after three seats. Every real appendix header in this document is set
# in capitals; every inline reference is not.
APPENDIX_LINE = re.compile(r"^\s*APPEND[IL1][XK]\s*\.?\s*$")



class ParseError(RuntimeError):
    """Raised when the document's structure cannot be recovered at all."""


class Part(NamedTuple):
    roman: str
    state_name: str
    kind: str          # "pc" or "ac"
    first_page: int    # 1-based, inclusive
    last_page: int     # 1-based, inclusive


def resolve_code(state_name: str) -> tuple[str | None, str | None]:
    """Return (state_code, note). Never guesses: an unresolved name says so."""
    if fold(state_name) == fold("GOA, DAMAN AND DIU"):
        return COMPOSITE_CODE, (
            "a single Union Territory in 1976, later separated into Goa and into "
            "Daman and Diu; carried as a composite of " + "+".join(COMPOSITE_PARTS)
        )
    from pipelines.states import UnknownStateError, resolve_state

    try:
        return resolve_state(state_name).state_code, None
    except (UnknownStateError, KeyError, ValueError):
        return None, f"no registry alias for the schedule name {state_name!r}"


def read_pages(pdf: Path) -> list[str]:
    import pymupdf

    if not pdf.exists():
        raise ParseError(
            f"{pdf} is absent. It is a 24 MB scan of a government order and is not "
            "committed; see sources/in/sources.yaml for where it came from."
        )
    with pymupdf.open(pdf) as doc:
        return [doc[i].get_text() for i in range(doc.page_count)]


def find_parts(pages: list[str]) -> tuple[list[Part], list[dict[str, Any]]]:
    """Locate every schedule's Part A and Part B by page range.

    The schedule header is matched against the order's own numbering rather than
    trusted blindly, so a header the OCR mangled past recognition shows up as a
    missing schedule instead of silently absorbing the previous one's seats.
    """
    by_roman = dict(SCHEDULES)
    starts: list[tuple[int, str]] = []
    for i, text in enumerate(pages):
        if i < 2:  # the table of contents names every schedule; skip it
            continue
        head = SCHEDULE_HEAD.search(text[:400])
        if head:
            roman = head.group(1).upper()
            if roman in by_roman:
                starts.append((i, roman))

    # Fall back for schedule headers the OCR broke: a page whose top names a
    # state we have not opened yet, between the schedules we did find.
    found = {r for _, r in starts}
    for roman, name in SCHEDULES:
        if roman in found:
            continue
        target = fold(name)
        for i, text in enumerate(pages[3:], start=3):
            head = fold(" ".join(text.strip().split("\n")[:3]))
            if target and target in head and "SCHEDULE" in text[:200].upper():
                starts.append((i, roman))
                found.add(roman)
                break

    starts.sort()
    if not starts:
        raise ParseError("no schedule headers found; the text layer may be absent")

    parts: list[Part] = []
    problems: list[dict[str, Any]] = []
    for idx, (page, roman) in enumerate(starts):
        end = starts[idx + 1][0] - 1 if idx + 1 < len(starts) else _annexure_start(pages) - 1
        name = by_roman[roman]
        b_page = None
        for p in range(page, end + 1):
            if PART_B.search(pages[p]) or PART_B_ALT.search(pages[p]):
                b_page = p
                break
        a_page = page if any(PART_A.search(pages[p]) for p in range(page, min(page + 3, end + 1))) else page
        if b_page is None:
            has_part_a = any(PART_A.search(pages[p]) for p in range(page, min(page + 3, end + 1)))
            if roman in PC_ONLY:
                # Jammu and Kashmir and Delhi print parliamentary seats only;
                # their assembly seats are in an annexure.
                parts.append(Part(roman, name, "pc", a_page, end))
                continue
            if not has_part_a and ASSEMBLY_ONLY_HEAD.search(pages[page][:400]):
                # Nagaland, Mizoram and Pondicherry are not divided into parts
                # at all: each returns a single Lok Sabha seat, allocated in
                # Schedule I rather than described by an extent, so the whole
                # schedule is an assembly list. Reading it as parliamentary
                # would file 60 assembly seats as 60 parliamentary ones.
                parts.append(Part(roman, name, "ac", page, end))
                continue
            problems.append({
                "schedule": roman,
                "state": name,
                "problem": "no Part B header recognised; assembly seats not parsed",
            })
            parts.append(Part(roman, name, "pc", a_page, end))
            continue
        parts.append(Part(roman, name, "pc", a_page, b_page - 1))
        parts.append(Part(roman, name, "ac", b_page, end))
    for roman, name in SCHEDULES:
        if roman not in found:
            problems.append({
                "schedule": roman,
                "state": name,
                "problem": "schedule header not found in the text layer",
            })
    return parts, problems


def _annexure_start(pages: list[str]) -> int:
    """First page of Annexure I, which ends the last schedule."""
    for i in range(len(pages) - 1, 2, -1):
        m = ANNEXURE_HEAD.search(pages[i][:300])
        if m and m.group(1).upper() == "I":
            return i
    return len(pages)


def clean_lines(pages: list[str], part: Part) -> tuple[list[str], int | None]:
    """Page text with running heads, page numbers and part headers removed.

    Returns the lines and the 1-based page on which an APPENDIX ended the part,
    so the report can say where reading stopped and why.
    """
    out: list[str] = []
    appendix_page: int | None = None
    for p in range(part.first_page, part.last_page + 1):
        if appendix_page is not None:
            break
        for raw in pages[p].split("\n"):
            if APPENDIX_LINE.match(raw.strip()):
                appendix_page = p + 1
                break
            line = raw.rstrip()
            bare = line.strip()
            if not bare:
                continue
            if COLUMN_HEAD.match(bare):
                continue
            if SCHEDULE_HEAD.search(bare) or ANNEXURE_HEAD.search(bare):
                continue
            if PART_A.search(bare) or PART_B.search(bare) or PART_B_ALT.search(bare):
                continue
            if re.fullmatch(r"PART\s*[.\-–—]?\s*[AB]?", bare, re.I):
                continue
            if re.fullmatch(r"(PARLIAMENTARY|ASSEMBLY|CONSTITUENCIES|PARLIAMENTARY\s+CONSTITUENCIES)", bare, re.I):
                continue
            if fold(bare) == fold(part.state_name):
                continue
            if PAGE_NUMBER.match(bare):
                continue
            out.append(line)
    return out, appendix_page




# The tail of a wrapped extent, caught by the shape of its last item rather
# than by merely holding a digit. An extent is a list of "NN-Placename" pairs,
# so its tail ends mid-list: "Hulka, 44", "Sadanpur, 7", "Navalar
# Nedunchezhian Nagar, 115", "Chak Mohammad Nagar and 32^". Testing for a
# digit alone is what must NOT be done - it also matches real seats whose name
# the scanner damaged ("Sang3ria" for Sangaria, "1W alappuram" for
# Malappuram), and real seats whose name never got split from their extent
# because the dash came through as a hyphen ("Radaur (SC).-Radaur K.C. and
# Babain K.C."). Eleven real constituencies were dropped by that looser rule.
_EXTENT_TAIL = __import__("re").compile(r"""(?:,|\s+and)\s*\W{0,2}\d+\W{0,2}$""")


def _is_continuation_fragment(entry: dict[str, Any]) -> bool:
    """A row that is the tail of somebody's extent, not a constituency.

    Such a row is worse than useless: it consumes a serial, and repair_serials
    will not step back over it, so every real seat after it is numbered one
    too high until a genuine gap absorbs the offset. Tamil Nadu loses the
    numbering of six seats to one of these.
    """
    name_raw, _ = split_name_and_extent(entry.get("text") or "")
    name = reservation_of(name_raw)[1].strip()
    return bool(_EXTENT_TAIL.search(name))


def build(pdf: Path, only: set[str] | None = None) -> dict[str, Any]:
    pages = read_pages(pdf)
    parts, problems = find_parts(pages)

    ac_register: dict[str, list[dict[str, Any]]] = {}
    pc_register: dict[str, list[dict[str, Any]]] = {}
    meta: dict[str, dict[str, Any]] = {}
    checks: dict[str, dict[str, Any]] = {}
    orphan_report: list[dict[str, Any]] = []

    for part in parts:
        code, note = resolve_code(part.state_name)
        key = code or f"UNRESOLVED:{part.state_name}"
        if only and key not in only:
            continue
        meta.setdefault(key, {
            "schedule": part.roman,
            "schedule_no": ROMAN.get(part.roman),
            "state_name_in_order": part.state_name,
            "state_code": code,
        })
        if note:
            meta[key]["state_code_note"] = note
        if code == COMPOSITE_CODE:
            meta[key]["historical_composite"] = list(COMPOSITE_PARTS)

        lines, appendix_page = clean_lines(pages, part)
        # The 1976 scan substitutes letters for digits in its serials more
        # than any other edition here, and it is the one edition with an
        # outside referee to show the recovery is real.
        entries, orphans = split_entries(lines, part.kind,
                                         lookalike_serials=True)
        entries = [e for e in entries if not _is_continuation_fragment(e)]
        entries = repair_serials(entries)
        if appendix_page is not None:
            meta[key]["appendix_page"] = appendix_page
            meta[key]["appendix_note"] = (
                "the schedule's village lists begin here; they qualify the extents "
                "above and are not parsed into constituencies"
            )
        if orphans:
            orphan_report.append({
                "state": key,
                "part": part.kind,
                "unattached_lines": len(orphans),
                "sample": orphans[:5],
            })
        rows = parse_pc(entries) if part.kind == "pc" else parse_ac(entries)
        serials = [r.get("pc_no") or r.get("seat_no") for r in rows]
        checks.setdefault(key, {})[part.kind] = sequence_check([s for s in serials if s])
        checks[key][part.kind]["pages"] = [part.first_page + 1, part.last_page + 1]
        if part.kind == "pc":
            pc_register[key] = rows
        else:
            ac_register[key] = rows

    return {
        "pages": len(pages),
        "ac": ac_register,
        "pc": pc_register,
        "meta": meta,
        "checks": checks,
        "problems": problems,
        "orphans": orphan_report,
    }


def partition_check(built: dict[str, Any]) -> dict[str, Any]:
    """Do the state's assembly seats partition its parliamentary ones?

    This is the one real cross-check the document affords, and it is a good one,
    because Part A and Part B are separate passages of OCR'd text that were
    never compared when the scan was made. Part A says which assembly seats make
    up each parliamentary seat; Part B lists those assembly seats independently.
    If both were read correctly, every assembly seat of a state belongs to
    exactly one of its parliamentary seats. Agreement is therefore evidence
    about both readings at once, and it needs no outside authority - unlike
    Schedules I and II, whose columns the OCR destroyed.
    """
    assigned = total = doubled = unrecognised = 0
    complete = 0
    per_state: dict[str, Any] = {}
    for code, rows in built["pc"].items():
        seats = {r["seat_no"] for r in built["ac"].get(code, [])}
        claims: Counter[int] = Counter()
        for row in rows:
            claims.update(row["assembly_constituencies"])
        mine = [n for n in claims if n in seats]
        twice = sorted(n for n, k in claims.items() if k > 1 and n in seats)
        foreign = sorted(n for n in claims if n not in seats)
        total += len(seats)
        assigned += len(mine)
        doubled += len(twice)
        unrecognised += len(foreign)
        if seats and len(mine) == len(seats) and not twice:
            complete += 1
        per_state[code] = {
            "assembly_seats": len(seats),
            "assigned_to_a_parliamentary_seat": len(mine),
            "claimed_by_two": twice,
            "references_not_a_seat_of_the_state": len(foreign),
        }
    return {
        "assembly_seats_assigned": assigned,
        "assembly_seats_total": total,
        "assigned_share": round(assigned / total, 4) if total else None,
        "claimed_by_two_parliamentary_seats": doubled,
        "references_not_a_seat_of_the_state": unrecognised,
        "states_complete_and_non_overlapping": complete,
        "per_state": per_state,
    }


def summarise(built: dict[str, Any]) -> dict[str, Any]:
    ac = built["ac"]
    pc = built["pc"]
    ac_rows = [r for rows in ac.values() for r in rows]
    pc_rows = [r for rows in pc.values() for r in rows]
    ac_suspect = sum(1 for r in ac_rows if r["name_ocr_suspect"])
    pc_suspect = sum(1 for r in pc_rows if r["name_ocr_suspect"])
    ac_missing = {k: v["ac"]["missing"] for k, v in built["checks"].items()
                  if "ac" in v and v["ac"]["missing"]}
    pc_missing = {k: v["pc"]["missing"] for k, v in built["checks"].items()
                  if "pc" in v and v["pc"]["missing"]}
    ac_repeated = {k: v["ac"]["repeated"] for k, v in built["checks"].items()
                   if "ac" in v and v["ac"]["repeated"]}
    pc_repeated = {k: v["pc"]["repeated"] for k, v in built["checks"].items()
                   if "pc" in v and v["pc"]["repeated"]}
    refs = sum(len(r["assembly_constituencies"]) for r in pc_rows)
    unreadable = sum(len(r["assembly_constituencies_unreadable"]) for r in pc_rows)
    return {
        "ac_seats": len(ac_rows),
        "pc_seats": len(pc_rows),
        "ac_states": len(ac),
        "pc_states": len(pc),
        "ac_names_ocr_suspect": ac_suspect,
        "pc_names_ocr_suspect": pc_suspect,
        "ac_name_suspect_rate": round(ac_suspect / len(ac_rows), 4) if ac_rows else None,
        "pc_name_suspect_rate": round(pc_suspect / len(pc_rows), 4) if pc_rows else None,
        "ac_missing_serials": ac_missing,
        "pc_missing_serials": pc_missing,
        "ac_repeated_serials": ac_repeated,
        "pc_repeated_serials": pc_repeated,
        "ac_states_contiguous": sum(1 for v in built["checks"].values()
                                    if v.get("ac", {}).get("contiguous")),
        "pc_states_contiguous": sum(1 for v in built["checks"].values()
                                    if v.get("pc", {}).get("contiguous")),
        "pc_ac_references": refs,
        "pc_ac_references_unreadable": unreadable,
        "partition": partition_check(built),
        "reservation_counts": {
            "ac": dict(Counter(r["reservation"] for r in ac_rows)),
            "pc": dict(Counter(r["reservation"] for r in pc_rows)),
        },
    }


def write_outputs(built: dict[str, Any], summary: dict[str, Any], pdf: Path) -> None:
    common = {
        "source_id": SOURCE_ID,
        "licence": LICENCE,
        "grade": GRADE,
        "edition": EDITION,
    }
    ocr_note = (
        "Parsed from a SCAN with an OCR text layer, not from digital text. The "
        "structure - which schedule, which part, which serial number, which "
        f"district - is recovered reliably: {summary['ac_states_contiguous']} "
        "states' assembly serials and "
        f"{summary['pc_states_contiguous']} states' parliamentary serials run "
        "1..N with no gap or repeat. Individual CHARACTERS are not reliable. "
        f"{summary['ac_names_ocr_suspect']} assembly and "
        f"{summary['pc_names_ocr_suspect']} parliamentary seat names are flagged "
        "name_ocr_suspect. READ THAT FIGURE AS A FLOOR, NOT AS THE DAMAGE RATE. "
        "The flag catches names carrying a mechanical tell - a digit inside a "
        "name, a stray symbol, a name too short to be one, a name beginning in "
        "lower case, a capital standing inside a word - and those are only "
        "the damage a machine can see. It cannot catch a misreading that is "
        "still a plausible word, and this scan produces plenty: Kerala's seat 5 "
        "is printed 'Payyatitiur' for Payyannur and its seat 4 'Trikkarpur' for "
        "Trikaripur, neither of which trips any rule. An unflagged name is "
        "therefore not a verified one. Nothing is auto-corrected either: "
        "guessing at the spelling of a legal name would be worse than marking "
        "it, so the raw string is kept in name_raw for a reader to judge. If "
        "you need the true spelling of a particular seat, check the page."
    )
    verification_note = (
        "Schedules I and II of the order carry the seat totals that would be "
        "the natural cross-check, but the OCR has collapsed their columns into "
        "unusable rubble ('IC' for 10, 'I I .' for 11, counts interleaved with "
        "the SC and ST columns). They are deliberately NOT parsed, and nothing "
        "here is validated against them. The check applied instead is the "
        "document's own arithmetic: serial numbers must run 1..N within a state "
        "and part. Every seat not accounted for is listed by number in "
        "docs/dpaco_1976_parse_report.json rather than summarised away."
    )

    AC_OUT.write_text(json.dumps({
        "reference": "Assembly constituencies as defined by the Delimitation Order, 1976",
        **common,
        "note": (
            "The extent text is captured verbatim and is NOT a village list: the "
            "units vary by state and include taluks, tahsils, circles, hoblis, "
            "Revenue Inspector Circles, Patwari Circles and municipal wards. It is "
            "recorded so the units can be resolved later, not because they have been. "
            + ocr_note
        ),
        "verification": verification_note,
        "reservation_caveat": (
            "Reservation here is only what is marked against an individual seat, as "
            "'(SC)' or '(ST)' after its name. The order states some states' "
            "reservation once for the state rather than per seat, so this column is "
            "not a reservation register for those states. Schedule II carries the "
            "state-wide allocation and is not parsed, for the reason given under "
            "verification."
        ),
        "geometry": (
            "None. This is the legal text of the 1976 order: seat names, "
            "reservations and extents. No boundary geometry exists in this archive "
            "for the 1976 edition, and the extents cannot be resolved to "
            "units from the text alone. Of its 3,683 assembly constituencies, "
            "91 per cent - the worst of any edition - are defined wholly or "
            "partly by revenue micro-units, and the order does not even name "
            "many of them: Uttar Pradesh numbers its lekhpal circles, and a "
            "bare circle number inside a 1976 pargana cannot be matched "
            "against anything but that department's own paper of that decade. "
            "1,456 extents subtract such a unit from a larger area. All but "
            "twelve of its 523 parliamentary seats are lists of assembly "
            "constituencies, so a 1976 parliamentary map is an exact dissolve "
            "of a 1976 assembly map, and waits only on that. Measured by "
            "pipelines/audit_extent_resolvability.py; see "
            "docs/extent_resolvability_report.json."
        ),
        "states": summary["ac_states"],
        "constituencies": summary["ac_seats"],
        "schedules": built["meta"],
        "register": built["ac"],
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    PC_OUT.write_text(json.dumps({
        "reference": (
            "Parliamentary constituencies and their assembly constituencies, as "
            "defined by the Delimitation Order, 1976"
        ),
        **common,
        "note": (
            "Part A of each schedule states a parliamentary constituency's extent as "
            "an explicit list of assembly constituencies, which is the one place in "
            "the order where a constituency is defined in terms this archive already "
            "holds. assembly_constituencies holds the numbers that could be read; a "
            "token that looks like a reference but whose number the OCR destroyed is "
            "kept in assembly_constituencies_unreadable rather than dropped. "
            + ocr_note
        ),
        "verification": verification_note,
        "ac_to_pc_coverage": (
            f"{summary['partition']['assembly_seats_assigned']} of "
            f"{summary['partition']['assembly_seats_total']} assembly seats are "
            "assigned to a parliamentary one, "
            f"{summary['partition']['assigned_share']:.1%}. This is the one real "
            "cross-check the document affords and the strongest evidence here "
            "that the parse is sound: Part A and Part B are separate passages of "
            "OCR'd text that were never compared when the scan was made, and a "
            "state's assembly seats must partition its parliamentary ones. Only "
            f"{summary['partition']['claimed_by_two_parliamentary_seats']} seats "
            "in the whole country are claimed by two parliamentary constituencies. "
            f"{summary['partition']['references_not_a_seat_of_the_state']} "
            "references point at a number that is not a seat of the state; 55 of "
            "those are Delhi's, whose assembly seats are in Annexure III and are "
            "not parsed, and the rest are numbers the OCR damaged. Per-state "
            "figures are in docs/dpaco_1976_parse_report.json."
        ),
        "reference_integrity": (
            f"{summary['pc_ac_references']} assembly-constituency references were "
            f"read; {summary['pc_ac_references_unreadable']} tokens looked like a "
            "reference but could not be resolved to a number and are listed per seat."
        ),
        "states": summary["pc_states"],
        "parliamentary_constituencies": summary["pc_seats"],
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
        "unattached_lines": built["orphans"],
        "annexures_not_parsed": [
            {"annexure": a, "state": s, "contents": c,
             "reason": "printed as a block/elakha table, not as serial-and-extent entries"}
            for a, s, c in ANNEXURES
        ],
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pdf", default=str(PDF))
    ap.add_argument("--state", action="append", help="limit to these state codes")
    args = ap.parse_args(argv)

    built = build(Path(args.pdf), set(args.state) if args.state else None)
    summary = summarise(built)
    write_outputs(built, summary, Path(args.pdf))

    print(f"pages                  {built['pages']}")
    print(f"assembly seats         {summary['ac_seats']} in {summary['ac_states']} states")
    print(f"parliamentary seats    {summary['pc_seats']} in {summary['pc_states']} states")
    print(f"AC serials contiguous  {summary['ac_states_contiguous']}/{summary['ac_states']} states")
    print(f"PC serials contiguous  {summary['pc_states_contiguous']}/{summary['pc_states']} states")
    print(f"AC names OCR-suspect   {summary['ac_names_ocr_suspect']} ({summary['ac_name_suspect_rate']})")
    print(f"PC names OCR-suspect   {summary['pc_names_ocr_suspect']} ({summary['pc_name_suspect_rate']})")
    print(f"PC->AC references      {summary['pc_ac_references']} read, "
          f"{summary['pc_ac_references_unreadable']} unreadable")
    if summary["ac_missing_serials"]:
        print("AC serials missing:")
        for k, v in sorted(summary["ac_missing_serials"].items()):
            print(f"  {k}: {v}")
    if summary["pc_missing_serials"]:
        print("PC serials missing:")
        for k, v in sorted(summary["pc_missing_serials"].items()):
            print(f"  {k}: {v}")
    if built["problems"]:
        print("structure problems:")
        for p in built["problems"]:
            print(f"  {p['schedule']} {p['state']}: {p['problem']}")
    print(f"wrote {AC_OUT.relative_to(ROOT)}")
    print(f"wrote {PC_OUT.relative_to(ROOT)}")
    print(f"wrote {REPORT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
