"""Shared machinery for reading India's delimitation orders off scanned paper.

Four editions of the order sit in this archive and no two are printed alike:
1976 runs its entries on as prose, 1961 and 1951 set them in two-column tables,
2008 is clean digital text. What they have in common is the OCR, and the OCR
fails the same way every time - worst on digits, which are the load-bearing part
of a seat register. So the numeric judgement lives here, once, rather than being
reinvented per edition and getting it subtly wrong the second time.

The central idea is in repair_serials: a scan damages the printed numerals but
not the ORDER of the entries on the page, so the two signals can referee each
other. Everything else here is the small vocabulary that goes with it - reading
a reservation marker, folding a name for comparison, deciding whether a name
looks damaged, and checking that a state's serials run 1..N.
"""

from __future__ import annotations

import re
import unicodedata
import statistics
from collections import Counter
from typing import Any, Iterable, NamedTuple

EM = "—"

# How many following entries vote on a disputed serial number.
LOOKAHEAD = 5
# The largest jump in serial numbers accepted as a real gap rather than a
# misread digit. Fifteen is the largest genuine gap the 1976 document shows, so
# twenty leaves room without admitting a misread leading digit as ninety lost
# seats. Raising it readmits the West Bengal failure described in repair_serials.
MAX_JUMP = 20
# How many consecutive following serials must corroborate a reading that differs
# from the expected one by a single digit before it is believed over document
# order. One successor is not enough: a damaged digit and its damaged neighbour
# agree with each other.
CORROBORATION = 3

ROMAN = {
    "I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8,
    "IX": 9, "X": 10, "XI": 11, "XII": 12, "XIII": 13, "XIV": 14, "XV": 15,
    "XVI": 16, "XVII": 17, "XVIII": 18, "XIX": 19, "XX": 20, "XXI": 21,
    "XXII": 22, "XXIII": 23, "XXIV": 24, "XXV": 25, "XXVI": 26, "XXVII": 27,
    "XXVIII": 28,
}

RESERVATION = re.compile(r"\(\s*(S\s*C|S\s*T|SC|ST)\s*\)", re.I)


def fold(value: str) -> str:
    """Case- and punctuation-insensitive form, for comparing OCR'd names."""
    text = unicodedata.normalize("NFKD", value)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "", text.lower())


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


#
# Reading the prose editions
#
# The 1976 and 1967 orders both set their constituencies as running prose
# rather than as a table, and the machinery below reads that shape. It lived in
# the 1976 parser first and was moved here when the 1967 volume turned out to
# print the same way, because the judgements in it - what opens an entry, what
# is a heading, what is a wrapped name - were paid for by reading damaged pages
# and should not be worked out twice.
#
COLUMN_HEAD = re.compile(r"^Serial\s*n[o0]", re.I)
DISTRICT_LINE = re.compile(r"^[A-Z][A-Z0-9 .,&'\-/()]{1,60}(DISTRICT|REGION)\b.*$")
# A page number, sometimes OCR'd with a space or a letter in place of a digit.
PAGE_NUMBER = re.compile(r"^[\(\[]?\s*[0-9ioIlO]{1,4}\s*[0-9ioIlO]{0,3}\s*[\)\]]?$")

# A constituency entry opens with its serial and a full stop. The leading
# character class absorbs the stray marks these scans sprinkle before a serial
# (",283." and ".284." both appear on page 295 of the 1976 order). A digit may
# not follow the full stop: that is how an extent's "45-Lingampalli" is kept
# from opening a new entry, and a bare number in a table from opening an empty
# one.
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
AC_REF = re.compile(r"(\d{1,3})\s*[-–—]\s*([A-Za-z][A-Za-z .'\-]*)")

# The serial with no full stop after it, used by some of the 1967 orders. The
# em dash is required, and is the whole guard: see _entry_opening.
ENTRY_DOTLESS = re.compile(
    r"""^[.,;:'‘’\s]*
        (?P<serial>\d{1,3})\s+
        (?P<name>[A-Z][A-Za-z .'()\-&/]{2,45}?)
        \s*[.,]?\s*—""",
    re.X,
)
# The 1967 volume writes a parliamentary extent's assembly references as
# "(1) Ichapuram" in some states and "1-Dhanaha" in others, sometimes both in
# one order. AC_REF reads the second form; this reads the first. The following
# word must be capitalised, which is what keeps "item (5) of the Appendix" from
# being read as a reference to assembly constituency 5.
AC_REF_PAREN = re.compile(r"\(\s*(\d{1,3})\s*\)\s*([A-Z][A-Za-z .'\-]*)")


def _entry_opening(line: str, kind: str,
                   dotless_serials: bool = False) -> tuple[int | None, int] | None:
    """Return (serial or None, offset past the opening) if the line starts one.

    dotless_serials admits the form Madras, Manipur and Tripura use in the 1967
    orders, where the serial is followed by a space and no full stop at all:
    "28 ARKONAM.<em dash>Arkonam municipality". Without it Madras yields
    nineteen assembly seats out of two hundred and thirty-four, because only the
    few entries whose full stop survived the scan are seen.

    It is off by default, and when on it still requires the em dash to follow
    within a short name. That is what keeps it from firing on extent prose,
    which is full of bare numbers followed by capitalised names ("58, 71 to 74
    and 76 in Jatara RIC") but does not carry an em dash.
    """
    m = ENTRY_START.match(line)
    if m:
        return int(m.group(1)), m.end()
    if dotless_serials:
        m = ENTRY_DOTLESS.match(line)
        if m:
            name = m.group("name").strip()
            if name.split()[0].lower().strip(".,") in NOT_A_NAME:
                return None
            return int(m.group("serial")), m.start("name")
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


def split_entries(lines: Iterable[str], kind: str = "ac",
                  dotless_serials: bool = False) -> tuple[list[dict[str, Any]], list[str]]:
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
        opening = _entry_opening(bare, kind, dotless_serials)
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


def parse_pc(entries: list[dict[str, Any]],
             paren_refs: bool = False) -> list[dict[str, Any]]:
    """Parliamentary entries, with the assembly seats their extent cites.

    paren_refs adds the "(1) Ichapuram" form of a reference, which the 1967
    volume uses in about half its states and the 1976 order does not use at
    all. It is off by default so that reading one edition cannot change how
    another is read.
    """
    out = []
    for e in entries:
        name_raw, extent = split_name_and_extent(e["text"])
        reservation, name = reservation_of(name_raw)
        refs: list[int] = []
        unresolved: list[str] = []
        if paren_refs:
            for m in AC_REF_PAREN.finditer(extent):
                refs.append(int(m.group(1)))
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


#
# Reading the two-column editions
#
# The 1961 order sets its constituencies as a table rather than as prose, and so
# do two of the 1967 orders: Madhya Pradesh's and Kerala's, inside a volume that
# is otherwise prose throughout. Reading a table line by line returns a column
# of names followed by a column of extents with nothing tying them together, so
# the rows have to be rebuilt from where the words sit on the page. This was
# written for the 1961 order and moved here when the 1967 volume turned out to
# need it for two of its states.

# Rows are bucketed by y to this precision, in points. The body text of these
# orders sets about six points to the line.
ROW_HEIGHT = 6.0
# How far ABOVE a seat name an extent line may start and still belong to it.
# The two columns are not typeset on a shared baseline, so an extent's first
# line commonly sits a point or two high; without this, every multi-line extent
# loses its opening clause.
TOLERANCE = 7.0
# A column boundary outside this band is rejected as spurious: a page of nothing
# but extent text has no real gap, and the widest gap on it means nothing.
SPLIT_RANGE = (90.0, 300.0)

# A leader dot, and nothing else. Madhya Pradesh's 1967 order fills the space
# between a seat's name and its extent with rows of them -
# "26. Kolaras . . . . Kolaras tahsil:" - and they are typographic filler, not
# content. They matter because they defeat the whole method: the column boundary
# is found from the widest gap between the x positions at which words begin, and
# leader dots are words that begin all the way across the gap. With them in,
# Madhya Pradesh's boundary lands at x=105 and cuts its seat names in half.
LEADER_ONLY = re.compile(r"^[.,;:·•�'‘’\-]{1,3}$")


class Row(NamedTuple):
    y: float
    left: str
    right: str


def widest_gap(page: Any, drop_leaders: bool = False,
               split_range: tuple[float, float] = SPLIT_RANGE
               ) -> tuple[float, float | None]:
    """The widest gap between the x positions at which this page's words BEGIN.

    Begin, not end: an extent line can run right up to the right margin, but no
    extent begins in the name column. Returns the gap's width and its middle,
    which is the column boundary if the page has columns at all.

    A boundary outside split_range is rejected as spurious, and the width is
    what says whether the page is a table: on a page of running prose the
    widest gap between word starts is a few points, because entries begin all
    across the measure, while on a two-column page it is tens of points wide.
    """
    starts = sorted({round(w[0], 1) for w in page.get_text("words")
                     if not (drop_leaders and LEADER_ONLY.match(w[4].strip()))})
    best = (0.0, None)
    for i in range(len(starts) - 1):
        candidate = (starts[i] + starts[i + 1]) / 2
        width = starts[i + 1] - starts[i]
        if split_range[0] <= candidate <= split_range[1] and width > best[0]:
            best = (width, candidate)
    return best


def column_layout(pages: list[Any], minimum_gap: float,
                  drop_leaders: bool = False,
                  split_range: tuple[float, float] = SPLIT_RANGE
                  ) -> tuple[bool, float | None, float]:
    """Is this run of pages set as a two-column table, and where is the column?

    Returns (is a table, the boundary, the median gap that decided it).

    Both answers are the MEDIAN of the per-page figures, and that matters twice
    over. Pooling the pages instead - taking every word on all of them at once -
    was the first thing tried here and it is useless: forty pages between them
    occupy every x position, so the gap that is a hundred points wide on any one
    page closes to two. And taking a single page's boundary jitters, which is
    how Madhya Pradesh's reserved seats lost their "(SC)" into the extent
    column on the pages where the boundary landed low. The median of the pages
    has neither fault.
    """
    gaps = [widest_gap(page, drop_leaders, split_range) for page in pages]
    widths = [w for w, _c in gaps]
    splits = [c for _w, c in gaps if c is not None]
    if not widths or not splits:
        return False, None, 0.0
    median_gap = statistics.median(widths)
    return median_gap >= minimum_gap, statistics.median(splits), median_gap


def column_split(pages: list[Any], drop_leaders: bool = False,
                 split_range: tuple[float, float] = SPLIT_RANGE) -> float | None:
    """The column boundary for a run of pages: the median of their own."""
    _is_table, split, _gap = column_layout(pages, 0.0, drop_leaders, split_range)
    return split


def read_rows(page: Any, previous_split: float | None = None,
              drop_leaders: bool = False,
              split_range: tuple[float, float] = SPLIT_RANGE,
              row_height: float = ROW_HEIGHT,
              fixed_split: float | None = None) -> tuple[list[Row], float | None]:
    """Rebuild a page's table rows from word coordinates.

    By default the boundary is found from this page, falling back to the one
    carried in from the page before where this page has no usable gap. That is
    what the 1961 parser does and what it was tested on.

    fixed_split overrides all of that with one boundary for the whole run, which
    is what the 1967 parser passes: see column_split for why.
    """
    words = page.get_text("words")
    if drop_leaders:
        words = [w for w in words if not LEADER_ONLY.match(w[4].strip())]
    if not words:
        return [], previous_split
    split = fixed_split
    if split is None:
        split = column_split([page], drop_leaders, split_range) or previous_split
    if split is None:
        return [], None

    buckets: dict[int, list[tuple[float, float, str]]] = {}
    for x0, y0, _x1, _y1, word, *_ in words:
        buckets.setdefault(int(y0 / row_height), []).append((x0, y0, word))
    rows: list[Row] = []
    for key in sorted(buckets):
        items = sorted(buckets[key])
        left = " ".join(w for x, _y, w in items if x < split).strip()
        right = " ".join(w for x, _y, w in items if x >= split).strip()
        if not left and not right:
            continue
        rows.append(Row(min(y for _x, y, _w in items), left, right))
    return rows, split
