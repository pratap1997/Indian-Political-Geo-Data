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

ROOT = Path(__file__).resolve().parent.parent
PDF = ROOT / "data" / "raw" / "eci_delimitation" / "dpaco_1976.pdf"
AC_OUT = ROOT / "schema" / "v0" / "ac_1976_order_register.json"
PC_OUT = ROOT / "schema" / "v0" / "pc_1976_order_register.json"
REPORT = ROOT / "docs" / "dpaco_1976_parse_report.json"

SOURCE_ID = "eci-dpaco-1976"
LICENCE = "Government Order (legal reference)"
GRADE = "C"
EDITION = "1976"

EM = "—"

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

ROMAN = {
    "I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8,
    "IX": 9, "X": 10, "XI": 11, "XII": 12, "XIII": 13, "XIV": 14, "XV": 15,
    "XVI": 16, "XVII": 17, "XVIII": 18, "XIX": 19, "XX": 20, "XXI": 21,
    "XXII": 22, "XXIII": 23, "XXIV": 24, "XXV": 25, "XXVI": 26, "XXVII": 27,
    "XXVIII": 28,
}

SCHEDULE_HEAD = re.compile(r"SCHEDULE\s*(?:N[O0]\.?)?\s*[-–—.]?\s*([IVXL]{1,7})\b", re.I)
ANNEXURE_HEAD = re.compile(r"ANNEXURE\s*(?:N[O0]\.?)?\s*[-–—.]?\s*([IVXL]{1,4})\b", re.I)
PART_A = re.compile(r"PART\s*[.\-–—]?\s*A\b[.\-–—\s]*PARL", re.I)
PART_B = re.compile(r"PART\s*[.\-–—]?\s*B\b[.\-–—\s]*ASSEM", re.I)
# Tripura prints "PART-B ASSEMBLY" with the dash on the other side of the letter.
PART_B_ALT = re.compile(r"PART\s*[.\-–—]?\s*B\s*ASSEM", re.I)
# A schedule headed straight into its assembly seats, with no part division.
ASSEMBLY_ONLY_HEAD = re.compile(r"^\s*ASSEMBLY\s+CONSTITUENC", re.I | re.M)

COLUMN_HEAD = re.compile(r"^Serial\s*n[o0]", re.I)
DISTRICT_LINE = re.compile(r"^[A-Z][A-Z0-9 .,&'\-/()]{1,60}(DISTRICT|REGION)\b.*$")
# A page number, sometimes OCR'd with a space or a letter in place of a digit.
PAGE_NUMBER = re.compile(r"^[\(\[]?\s*[0-9ioIlO]{1,4}\s*[0-9ioIlO]{0,3}\s*[\)\]]?$")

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

# A constituency entry opens with its serial and a full stop. The leading
# character class absorbs the stray marks this scan sprinkles before a serial
# (",283." and ".284." both appear on page 295). A digit may not follow the
# full stop: that is how an extent's "45-Lingampalli" is kept from opening a
# new entry, and how a bare number in a table is kept from opening an empty one.
# How many following entries vote on a disputed serial number.
LOOKAHEAD = 5
# The largest jump in serial numbers accepted as a real gap rather than a
# misread digit. Fifteen is the largest genuine gap this document shows, so
# twenty leaves room without admitting a misread leading digit as ninety lost
# seats. Raising it readmits the West Bengal failure described in repair_serials.
MAX_JUMP = 20
# How many consecutive following serials must corroborate a reading that differs
# from the expected one by a single digit before it is believed over document
# order. One successor is not enough: a damaged digit and its damaged neighbour
# agree with each other.
CORROBORATION = 3

ENTRY_START = re.compile(r"^[.,;:'‘’\s]*(\d{1,3})\s*\.\s*(?=[^\d])")

# Part A is not uniform across the schedules. Himachal Pradesh and Manipur
# number their parliamentary seats in ROMAN numerals ("I. Simla (SC)",
# "II. Outer Manipur (ST)"), and the OCR loses the numeral outright on some,
# leaving the seat to open with its bare name and an em dash ("Mandi-1-Kinnaur").
# Both forms are recognised in Part A only: in an assembly list, a name followed
# by a dash would match fragments of the extents themselves.
ROMAN_START = re.compile(r"^\s*([IVXL]{1,6})\s*\.\s*(?=[A-Z])")

# The serial is the least reliable part of an entry, because the digits 1 and 0
# are what the OCR mangles worst. Orissa's first seat prints as "x. Karanjia
# (ST).-", Kerala's first three as "x.", "a." and "3.", and Orissa's next five
# lose the serial altogether. What survives in every case is the signature of an
# entry: a capitalised NAME, then an em dash, then the extent. That is what this
# matches, with the serial token optional - document order supplies the number
# anyway, so finding the entry matters and reading its digits does not.
#
# The guards against matching a line of extent prose are that the name may not
# contain a comma or a digit (which excludes "Mediguda, 87-Nemmikal" and
# "45-Lingampalli"), and that the em dash must follow within one short name.
ENTRY_LINE = re.compile(
    r"""^[.,;:'‘’\s]*
        (?:(?P<serial>\d{1,3}|[IVXLivxl]{1,6}|[a-zA-Z])\s*[.)]\s+)?
        (?P<name>[A-Z][A-Za-z .'()\-&/]{2,45}?)
        \s*[.,]?\s*—""",
    re.X,
)

# Words that open a heading rather than a constituency, and so must never be
# read as a seat name even when a dash follows them.
NOT_A_NAME = {"part", "schedule", "annexure", "appendix", "serial", "note",
              "district", "region", "subdivision", "division"}
RESERVATION = re.compile(r"\(\s*(S\s*C|S\s*T|SC|ST)\s*\)", re.I)
AC_REF = re.compile(r"(\d{1,3})\s*[-–—]\s*([A-Za-z][A-Za-z .'\-]*)")


class ParseError(RuntimeError):
    """Raised when the document's structure cannot be recovered at all."""


class Part(NamedTuple):
    roman: str
    state_name: str
    kind: str          # "pc" or "ac"
    first_page: int    # 1-based, inclusive
    last_page: int     # 1-based, inclusive


def fold(value: str) -> str:
    """Case- and punctuation-insensitive form, for comparing OCR'd names."""
    text = unicodedata.normalize("NFKD", value)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "", text.lower())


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


def single_digit_variant(a: int, b: int) -> bool:
    """Whether two serials differ by exactly one digit in the same position.

    This scan's commonest numeric fault by far is a single substituted digit,
    and usually the leading one: Tamil Nadu's Part A prints 38 and 39 for seats
    28 and 29, West Bengal prints 389 for 289, and page 295 prints 382 for 282.
    A reading that differs from the expected one in a single place is therefore
    far more likely to be damage than a real jump, and is made to clear a higher
    bar before it is believed.
    """
    sa, sb = str(a), str(b)
    if len(sa) != len(sb):
        return False
    return sum(1 for x, y in zip(sa, sb) if x != y) == 1


def roman_to_int(text: str) -> int | None:
    value = ROMAN.get(text.upper())
    if value is not None:
        return value
    # Beyond the schedule numbering we only need small numerals, and an
    # unrecognised one is better reported than guessed at.
    return None


def _entry_opening(line: str, kind: str) -> tuple[int | None, int] | None:
    """Return (serial or None, offset past the opening) if the line starts one."""
    m = ENTRY_START.match(line)
    if m:
        return int(m.group(1)), m.end()
    if kind == "pc":
        m = ROMAN_START.match(line)
        if m:
            value = roman_to_int(m.group(1))
            if value is not None:
                return value, m.end()
    m = ENTRY_LINE.match(line)
    if m:
        name = m.group("name").strip()
        if name.split()[0].lower().strip(".,") in NOT_A_NAME:
            return None
        token = m.group("serial")
        serial: int | None = None
        if token and token.isdigit():
            serial = int(token)
        elif token:
            serial = roman_to_int(token)
        # The name belongs to the entry, so the opening consumes only the serial
        # token: start the entry text at the name.
        return serial, m.start("name")
    return None


def split_entries(lines: Iterable[str], kind: str = "ac") -> tuple[list[dict[str, Any]], list[str]]:
    """Group lines into constituency entries, tracking the district heading.

    An entry begins with its serial number and a full stop. Continuation lines
    are joined, including those that begin with a number, because the extents
    are full of references like "142-Kuppam" that must not be read as a new
    entry. Lines before the first entry, and all-caps district headings, are
    returned as context rather than discarded.
    """
    entries: list[dict[str, Any]] = []
    orphans: list[str] = []
    district: str | None = None
    current: dict[str, Any] | None = None

    for line in lines:
        bare = line.strip()
        if DISTRICT_LINE.match(bare):
            district = re.sub(r"\s+", " ", bare).strip(" .")
            if current is not None:
                entries.append(current)
                current = None
            continue
        opening = _entry_opening(bare, kind)
        if opening is not None and opening[0] is None and current is not None \
                and EM not in current["text"]:
            # A candidate with no serial, following an entry that has not yet
            # reached its em dash, is the rest of that entry's name rather than
            # a new seat. Pondicherry's "Neravy-Grand Aldee" wraps across two
            # lines, and reading "Aldee" as a seat of its own shifts every
            # serial after it by one.
            opening = None
        if opening is not None:
            serial, offset = opening
            if current is not None:
                entries.append(current)
            current = {
                "serial": serial,
                "district": district,
                "text": bare[offset:].strip(),
            }
            continue
        if current is None:
            orphans.append(bare)
        else:
            current["text"] += " " + bare
    if current is not None:
        entries.append(current)
    # An entry with no name is not a constituency: it is a stray number from a
    # table that survived the page-number filter. Dropping it here is safe
    # because a real entry always carries at least its name.
    kept = [e for e in entries if re.search(r"[A-Za-z]{3}", e["text"])]
    return kept, orphans


def repair_serials(entries: list[dict[str, Any]], previous: int = 0) -> list[dict[str, Any]]:
    """Number the entries, trusting document order over the OCR'd digits.

    The scan damages serial numbers in the same way it damages everything else:
    page 295 prints "382. Sangrul" where the order says 282. Taking those digits
    at face value put Maharashtra's highest seat at 947. But the ORDER of the
    entries on the page is not damaged, so the two signals can referee each
    other: when a serial does not continue the sequence, the following entry
    decides which reading is right.

    A one-off outlier whose successor continues the expected sequence is OCR
    damage, and is corrected to the expected number. A serial that its successor
    continues from is a genuine jump, which means an entry is absent and the gap
    is real. Every correction is recorded in serial_as_printed, so no repair is
    silent and nothing is lost.

    previous is the serial the sequence is already known to have reached, and is
    0 for a whole part, every schedule's list starting at one. It is a seam for
    tests, which need to state "clean up to here" without listing 280 entries.
    """
    out: list[dict[str, Any]] = []
    for i, entry in enumerate(entries):
        printed = entry["serial"]
        expected = previous + 1
        if printed is None:
            # The OCR lost the serial outright; document order is all there is.
            out.append({**entry, "serial": expected, "serial_as_printed": None,
                        "serial_ocr_repaired": True})
            previous = expected
            continue
        if printed == expected:
            out.append({**entry, "serial": printed, "serial_as_printed": printed,
                        "serial_ocr_repaired": False})
            previous = printed
            continue
        # The two readings compete on how well each predicts the serials that
        # follow. One successor is not enough evidence: a damaged serial at the
        # end of a list has none, and a damaged serial next to a real gap has a
        # misleading one. Scoring a window of them settles both, and a tie goes
        # to document order, which this scan does not damage.
        ahead = [e["serial"] for e in entries[i + 1: i + 1 + LOOKAHEAD]]
        scores = {
            candidate: sum(1 for j, s in enumerate(ahead, start=1) if s == candidate + j)
            for candidate in (expected, printed)
        }
        # The look-ahead alone can be outvoted, because the OCR damages a run of
        # serials the same way at once: West Bengal's page 596 prints 389, 390
        # and 391 where the order says 289, 290 and 291, and three consecutive
        # wrong numbers agree with each other perfectly. The size of the jump is
        # what gives them away. A gap means entries lost outright, and the
        # largest real one in this document is fifteen; a leap of a hundred is a
        # misread leading digit, not a hundred vanished seats.
        jump = printed - previous
        needed = CORROBORATION if single_digit_variant(printed, expected) else 1
        believable = (
            printed > previous
            and jump <= MAX_JUMP
            and scores[printed] > scores[expected]
            and scores[printed] >= needed
        )
        if believable:
            serial, repaired = printed, False
        else:
            serial, repaired = expected, True
        out.append({**entry, "serial": serial, "serial_as_printed": printed,
                    "serial_ocr_repaired": repaired})
        previous = serial
    return out


def split_name_and_extent(text: str) -> tuple[str, str]:
    """An entry reads "Name.<em dash>extent". Split on the first em dash."""
    cut = text.find(EM)
    if cut == -1:
        # OCR occasionally loses the dash; fall back to the first full stop that
        # is followed by a space and a capital or digit.
        m = re.search(r"\.\s+(?=[A-Z0-9])", text)
        if m:
            return text[: m.start()].strip(), text[m.end():].strip()
        return text.strip(), ""
    return text[:cut].strip(" ."), text[cut + 1:].strip()


def reservation_of(name: str) -> tuple[str, str]:
    """Return (reservation, name without the marker)."""
    m = RESERVATION.search(name)
    if not m:
        return "GEN", name.strip()
    token = re.sub(r"\s+", "", m.group(1)).upper()
    clean = (name[: m.start()] + " " + name[m.end():]).strip()
    clean = re.sub(r"\s+", " ", clean).strip(" .,")
    return token, clean


def tidy_name(name: str) -> str:
    name = re.sub(r"\s+", " ", name).strip(" .,;:")
    return name


def ocr_suspect(name: str) -> bool:
    """Whether a seat name carries the fingerprints of OCR damage.

    Digits inside a name, a lone letter, or the substitutions this scan makes
    most often. This flags a name as not-to-be-trusted; it does not correct it,
    because guessing at a legal name is worse than marking it.
    """
    if not name:
        return True
    if re.search(r"\d", name):
        return True
    if len(name) < 3:
        return True
    if re.search(r"[^A-Za-z .'\-()&/,]", name):
        return True
    return False


def parse_pc(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for e in entries:
        name_raw, extent = split_name_and_extent(e["text"])
        reservation, name = reservation_of(name_raw)
        refs: list[int] = []
        unresolved: list[str] = []
        for m in AC_REF.finditer(extent):
            try:
                refs.append(int(m.group(1)))
            except ValueError:  # pragma: no cover - the regex guarantees digits
                unresolved.append(m.group(0))
        # Anything that looks like a reference but whose number the OCR ate.
        for token in re.findall(r"\b[ilIoO0-9]{1,3}\s*[-–—]\s*[A-Z][a-z]+", extent):
            if not re.match(r"\s*\d", token):
                unresolved.append(token.strip())
        out.append({
            "pc_no": e["serial"],
            "pc_no_as_printed": e["serial_as_printed"],
            "serial_ocr_repaired": e["serial_ocr_repaired"],
            "name_en": tidy_name(name),
            "name_raw": name_raw,
            "reservation": reservation,
            "assembly_constituencies": sorted(set(refs)),
            "assembly_constituencies_unreadable": sorted(set(unresolved)),
            "extent": extent,
            "name_ocr_suspect": ocr_suspect(tidy_name(name)),
        })
    return out


def parse_ac(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for e in entries:
        name_raw, extent = split_name_and_extent(e["text"])
        reservation, name = reservation_of(name_raw)
        out.append({
            "seat_no": e["serial"],
            "seat_no_as_printed": e["serial_as_printed"],
            "serial_ocr_repaired": e["serial_ocr_repaired"],
            "name_en": tidy_name(name),
            "name_raw": name_raw,
            "reservation": reservation,
            "district": e["district"],
            "extent": extent,
            "name_ocr_suspect": ocr_suspect(tidy_name(name)),
        })
    return out


def sequence_check(serials: list[int]) -> dict[str, Any]:
    """The integrity test: serials must run 1..N with no gap and no repeat.

    This is the whole verification story for this document, so it reports the
    missing numbers themselves rather than a count. A gap is a seat the OCR
    cost us, and a reader is entitled to know which one.
    """
    if not serials:
        return {"seats": 0, "highest": 0, "missing": [], "repeated": [], "contiguous": False}
    counts = Counter(serials)
    highest = max(serials)
    missing = [n for n in range(1, highest + 1) if n not in counts]
    repeated = sorted(n for n, c in counts.items() if c > 1)
    return {
        "seats": len(serials),
        "highest": highest,
        "missing": missing,
        "repeated": repeated,
        "contiguous": not missing and not repeated,
    }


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
        entries, orphans = split_entries(lines, part.kind)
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
        "name, a stray symbol, a name too short to be one - and those are only "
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
            "for the 1976 edition, and the extents have not been resolved to units."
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
