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

    Digits inside a name, a lone letter, a glyph no name is set in, a name
    that begins in lower case, or a capital standing inside a word. This
    flags a name as not-to-be-trusted; it does not correct it, because
    guessing at a legal name is worse than marking it.

    The last two were added when West Bengal's parliamentary table became
    the first published table whose names are badly damaged. A name printed
    in this register begins with a capital, so one that begins in lower case
    has lost its first letter - the Gazette's "Ghatal" arrives as "hatal".
    And a capital directly after a lower-case letter inside a word is a
    letter the scan misread for one - "Howrah" arrives as "HowTah".

    The flag remains a floor and not the damage rate. It cannot see a letter
    swapped for another of the same case, so "Bankura" read as "Bankuia",
    "Berhampore" as "Berhumpors" and "Barrackpore" as "Bfuraekpore" go
    through it unflagged. Only a name list this archive does not have could
    catch those, and inventing one would be correcting the law from memory.
    """
    if not name:
        return True
    if re.search(r"\d", name):
        return True
    if len(name) < 3:
        return True
    if re.search(r"[^A-Za-z .'\-()&/,]", name):
        return True
    if name[:1].islower():
        return True
    if re.search(r"[a-z][A-Z]", name):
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
ENTRY_START = re.compile(r"^[.,;:'‘’•*>°·~�\s]*(\d{1,3})\s*\.\s*(?=[^\d])")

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
#
# WHETHER THE NAME IS CLOSED before the dash - by a full stop, a comma or the
# bracket of a reservation marker - is the strongest signal this pattern has,
# and it is captured rather than required. Without any such test the pattern
# fires on the CONTINUATION of a wrapped extent, because an extent is full of
# "NN—Placename" pairs and a line breaking just before one of those dashes
# leaves a capitalised phrase in front of it. Every spurious entry the 1976
# cross-check exposed was one of these: Gujarat's "Cantonment and the
# villages—", the second half of Naroda's extent, and Haryana's "P.Cs. no—", a
# duplicated fragment of Sirsa's. But requiring the closer outright loses real
# seats, because Himachal Pradesh's schedule does not print one at all
# ("5. Chopal—Chopal tahsil."). So the closer is optional here and
# _opener_is_credible weighs it. See docs/boundaries_in_crosscheck_report.json.
ENTRY_LINE = re.compile(
    r"""^[.,;:'‘’•*>°·~�\s]*
        (?:(?P<serial>\d{1,3}|[IVXLivxl]{1,6}|[a-zA-Z])\s*[.)]\s+)?
        (?P<name>[A-Z][A-Za-z .'()\-&/]{2,45}?)
        \s*(?P<closer>[.,)])?\s*—""",
    re.X,
)

# The same pattern, plus a serial made of the letters this scan substitutes
# for digits. Orissa opens seats with "iO. Udala (ST).-" for 10, "3Z.
# Rajnagar.-" for 32 and "So. Gunupur (ST).-" for 80, and without this the
# line opens no entry at all and the seat is simply lost. The token's VALUE is
# not trusted - it is not digits, so the serial comes through as None and
# document order numbers the entry - but recognising it is what lets the entry
# exist. The character set is deliberately narrow and excludes t and r, so
# that "Dr. Radhakrishnan Nagar" and "St. Thomas Mount" keep their honorifics
# instead of having them eaten as a serial.
#
# It is OPT-IN, and on for the 1976 order alone. Turning it on for the 1967
# volume costs that order 46 entries, and the 1967 order has no outside
# referee in this archive to say whether those 46 were real, so it is not
# imposed on a register that cannot be checked. See
# docs/boundaries_in_crosscheck_report.json for what can be checked.
ENTRY_LINE_LOOKALIKE = re.compile(
    r"""^[.,;:'‘’•*>°·~�\s]*
        (?:(?P<serial>\d{1,3}|[IVXLivxl]{1,6}|[a-zA-Z]
                     |[0-9OoIilLZzSsBbGgQq]{2,3})\s*[.)]\s+)?
        (?P<name>[A-Z][A-Za-z .'()\-&/]{2,45}?)
        \s*(?P<closer>[.,)])?\s*—""",
    re.X,
)

# How many words a name may run to when it is the ONLY evidence that a line
# opens an entry. "Jubbal-Kotkhai" and "Paonta Doon" are real; "Cantonment and
# the villages" is the tail of somebody's extent.
LONGEST_UNSUPPORTED_NAME = 2


def _opener_is_credible(serial: str | None, name: str,
                        closer: str | None) -> bool:
    """Decide whether a bare "Name—" line really opens a constituency entry.

    Three tiers, weakest last. A closed name is good evidence on its own, and
    so is a serial. With neither, the name itself is all there is, so it must
    look like a name and nothing else: at most two words, and no word carrying
    an internal full stop. That is what separates Himachal Pradesh's real
    "Doon—Doon K.C. in Nalagarh tahsil" from Haryana's "P.Cs. no—Bhaudin" and
    Gujarat's "Cantonment and the villages—".
    """
    if closer or serial:
        return True
    words = name.split()
    if len(words) > LONGEST_UNSUPPORTED_NAME:
        return False
    # An abbreviation carries a full stop with a LETTER after it ("P.Cs.").
    # A trailing stop, or the ".-—" the scanner leaves on "Katoria.-—Katoria
    # police station", is not an abbreviation and must not disqualify a real
    # seat: that test deleted Katoria and Kakdwip before it was written this
    # way.
    return not any(re.search(r"\.\w", word) for word in words)

# Words that open a heading rather than a constituency, and so must never be
# read as a seat name even when a dash follows them.
NOT_A_NAME = {"part", "schedule", "annexure", "appendix", "serial", "note",
              "district", "region", "subdivision", "division"}
AC_REF = re.compile(r"(\d{1,3})\s*[-–—]\s*([A-Za-z][A-Za-z .'\-]*)")

# The serial with no full stop after it, used by some of the 1967 orders. The
# em dash is required, and is the whole guard: see _entry_opening.
ENTRY_DOTLESS = re.compile(
    r"""^[.,;:'‘’•*>°·~�\s]*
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
                   dotless_serials: bool = False,
                   lookalike_serials: bool = False
                   ) -> tuple[int | None, int] | None:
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
            if name.split()[0].lower().strip(".,-") in NOT_A_NAME:
                return None
            return int(m.group("serial")), m.start("name")
    if kind == "pc":
        m = ROMAN_START.match(line)
        if m:
            value = roman_to_int(m.group(1))
            if value is not None:
                return value, m.end()
    m = (ENTRY_LINE_LOOKALIKE if lookalike_serials else ENTRY_LINE).match(line)
    if m:
        name = m.group("name").strip()
        if name.split()[0].lower().strip(".,-") in NOT_A_NAME:
            return None
        if not _opener_is_credible(m.group("serial"), name,
                                   m.group("closer")):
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
                  dotless_serials: bool = False,
                  lookalike_serials: bool = False
                  ) -> tuple[list[dict[str, Any]], list[str]]:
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
        opening = _entry_opening(bare, kind, dotless_serials,
                                 lookalike_serials)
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


# Marks that can stand in front of an entry's name without being part of it.
# A LEADING EM DASH is the one that matters: Tripura's Birganj reaches here as
# "-Birganj.-Birganj and Chelagang tahsils", and splitting on the first em
# dash then cuts at position nought and hands the register a seat with no name
# and its whole text as the extent. Fourteen entries across the 1976 order
# arrive this way.
NAME_LEADER = " 	.,;:*>‘’'—–-•·�"


def split_name_and_extent(text: str) -> tuple[str, str]:
    """An entry reads "Name.<em dash>extent". Split on the first em dash."""
    text = text.lstrip(NAME_LEADER)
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


# ---------------------------------------------------------------------------
# Tables of more than two columns
#
# The 1953-55 Final Order and the 1951 orders are not two-column tables. They
# are set as five or six: serial, name, extent, total seats, seats reserved for
# the Scheduled Castes, seats reserved for the Scheduled Tribes. The two-column
# machinery above cannot read them, and the obvious generalisations do not work
# either. Two were tried and measured before this one:
#
#   - An x histogram of word starts over a run of pages, looking for the empty
#     bands between columns. There are none. The extent column holds wrapped
#     prose that begins at every x position across its own width, so the
#     histogram is dense from the left margin to the right one.
#   - Clustering the short tokens in the right-hand third ("1", "2", "Nil").
#     The clusters are real but they drift: between gazette issues in the one
#     bound volume the reserved-seat columns move by fifteen points, and on the
#     many pages where every seat is single-member and unreserved the three
#     columns hold so little ink that two of them vanish into one cluster.
#
# What does work is the widest-gaps method of widest_gap above, applied to the
# DATA ROWS ALONE. The header block is the whole difficulty: the stacked column
# headings ("Total num- ber of seats", "Sche- duled Castes") put words at x
# positions that no data row uses, and they fill in exactly the gaps that the
# boundaries live in. Drop every row at or above the printed column-number row
# and the five widest gaps on a page ARE the five boundaries, by a wide margin -
# on the Andhra Table A page they measure 72, 42, 31, 16 and 15 points against
# nothing above 8 inside the extent column.
#
# And the printed column-number row is then an independent witness to the
# result. It is typeset ("1 2 3 4 5 6"), it is not used to find the boundaries,
# and every one of its numbers must land in its own measured column. A page
# where it does not is a page whose grid is wrong, and is refused rather than
# read: see column_grid.

# A column number as printed, with the OCR variants these scans produce for 1
# and 6. The brackets and stops are the compositor's, and vary by issue.
COLUMN_NUMBER = re.compile(r"^[\[\(]?\s*([0-9IilO]{1,2})\s*[.,;:\]\)]?$")
# How far a printed column number may sit from the measured middle of its own
# column and still be taken as confirming it. The numbers are centred by eye
# and the columns are not all the same width, so this is generous; what it is
# really testing is that number i is inside column i and not in its neighbour.
ANCHOR_SLACK = 0.5
# Below this many data rows a page's gaps are not worth measuring: a page with
# two rows on it has no columns, only words.
MIN_GRID_ROWS = 3


class Cells(NamedTuple):
    """One row of a table of several columns, as text, left to right."""
    y: float
    cells: tuple[str, ...]


def _digit_like(token: str) -> int | None:
    """The integer a printed column number stands for, or None."""
    match = COLUMN_NUMBER.match(token.strip())
    if match is None:
        return None
    text = match.group(1)
    for bad, good in (("I", "1"), ("i", "1"), ("l", "1"), ("O", "0")):
        text = text.replace(bad, good)
    try:
        value = int(text)
    except ValueError:
        return None
    return value if 1 <= value <= 12 else None


def column_numbers(page: Any, columns: int,
                   row_height: float = ROW_HEIGHT
                   ) -> tuple[float, list[float]] | None:
    """The printed column-number row ("1 2 3 4 5 6"), and where its numbers sit.

    Returns (the y below which the numbers end, the x of each number) or None.

    The run must read 1, 2, 3 ... in x order and must account for most of the
    columns asked for. It is gathered over a window two rows deep rather than
    one, because the row does not always sit on one baseline: on the Andhra
    Table B pages "4 5 6" print a point higher than "1 2 3" and fall in a
    different y bucket, which a single-row scan reads as two runs and rejects.
    """
    words = [(x0, y0, word) for x0, y0, _x1, _y1, word, *_
             in page.get_text("words")]
    for _x, top, _w in sorted(words, key=lambda item: item[1]):
        window = sorted((x, y, w) for x, y, w in words
                        if top <= y < top + 2 * row_height)
        values = [_digit_like(word) for _x, _y, word in window]
        if any(value is None for value in values):
            continue
        if values != list(range(1, len(values) + 1)):
            continue
        if not columns - 1 <= len(values) <= columns:
            continue
        return (max(y for _x, y, _w in window) + row_height,
                [x for x, _y, _w in window])
    return None


# What each column of these tables holds, used to confirm a measured grid. The
# figures are deliberately loose: OCR damage, blank cells and district headings
# running across the name column all push them about, and the test is not "is
# this column clean" but "is this column the one I think it is".
#
# This is the witness that matters, and it is worth saying why it is not the
# printed column-number row. That row is the better evidence where it prints,
# because it is typeset and wholly independent of the measurement - but it
# prints on only 134 of this volume's 781 pages. The content test is available
# on every page, and it tests the failure that actually costs something: a grid
# one column out reads the Scheduled Caste figure as the Scheduled Tribe one,
# and both columns hold the same short tokens, so nothing downstream would
# ever notice.
NUMERIC_CELL = re.compile(r"^[\[\(]?\s*(?:[0-9IilO]{1,2}|[Nn][A-Za-z]{1,2}|[-——.*·�\s]+)\s*[.,;:\]\)]?$")
# The least share of a numeric column's filled cells that must look numeric.
# A serial, as printed. Three characters, because these orders run past a
# hundred seats; the seat-count columns never do, which is why they get the
# tighter NUMERIC_CELL above.
SERIAL_TOKEN = re.compile(r"^[\[\(]?\s*([0-9IilO]{1,3})\s*[.,;:\]\)]?$")
NUMERIC_SHARE = 0.70
# The least share of a serial column's filled cells that must look numeric.
SERIAL_SHARE = 0.55
# The least mean length, in characters, of the extent column's filled cells.
EXTENT_CHARS = 9.0


def _share(cells: list[str], test: Any) -> float | None:
    """The share of this column's filled cells that pass, or None if it is empty.

    None and not zero, because an empty column is no evidence either way and
    must not be read as evidence against the grid. The 1953-55 Final Order has
    many continuation pages carrying one long entry whose seat count does not
    reprint, and scoring those columns zero refused every one of them.
    """
    filled = [cell for cell in cells if cell.strip()]
    if not filled:
        return None
    return sum(1 for cell in filled if test(cell)) / len(filled)


def content_witness(rows: list["Cells"], columns: int) -> dict[str, Any]:
    """Does each measured column hold what that column of the table holds?

    Column 0 is the serial, 1 the name, 2 the extent, and every column from 3
    on a count of seats. A column that is empty on this page abstains; one that
    has content has to pass. The serial, the extent and at least one seat
    column must all have content, or the page has not shown enough of itself
    to be judged.
    """
    if not rows:
        return {"confirmed": False, "why": "no rows"}
    by_column = [[row.cells[index] for row in rows] for index in range(columns)]
    serial = _share(by_column[0], lambda cell: SERIAL_TOKEN.match(cell.strip()))
    extent_cells = [cell for cell in by_column[2] if cell.strip()]
    extent = (sum(len(cell) for cell in extent_cells) / len(extent_cells)
              if extent_cells else None)
    counts = [_share(column, lambda cell: NUMERIC_CELL.match(cell.strip()))
              for column in by_column[3:]]
    judged = [share for share in counts if share is not None]
    confirmed = (serial is not None and serial >= SERIAL_SHARE
                 and extent is not None and extent >= EXTENT_CHARS
                 and bool(judged)
                 and all(share >= NUMERIC_SHARE for share in judged))
    # Confirmed and contradicted are not opposites, and the difference is what
    # lets a continuation page be read at all. A page that shows few serials
    # and no seat counts cannot CONFIRM a grid - it has too little on it - but
    # neither does it contradict one. Only a column that has content and fails
    # its own test contradicts.
    contradicted = ((serial is not None and serial < SERIAL_SHARE)
                    or (extent is not None and extent < EXTENT_CHARS)
                    or any(share < NUMERIC_SHARE for share in judged))
    return {"confirmed": confirmed,
            "contradicted": contradicted,
            "serial_numeric_share": None if serial is None else round(serial, 3),
            "extent_mean_characters": None if extent is None else round(extent, 1),
            "seat_column_numeric_shares": [None if s is None else round(s, 3)
                                           for s in counts],
            "seat_columns_empty_on_this_page":
                sum(1 for share in counts if share is None)}


# The narrowest a column of these tables may be measured as, in points. It
# exists because ranking gaps by width alone does not work: the serial column
# is about fifteen points wide, while the band to the right of the short seat
# names is often sixty points of white. Take the five widest gaps on an Andhra
# Table B page and two of them come out of that one band, leaving the serial
# and the name fused in a single cell and an empty column between them. A
# boundary has to earn its place by being far from the boundaries already
# found, not merely by being wide.
MIN_COLUMN = 20.0


def widest_gaps(starts: Iterable[float], count: int,
                minimum_column: float = MIN_COLUMN) -> list[float]:
    """The middles of the `count` widest well-separated gaps between these x.

    Greedy, widest first, skipping any gap whose middle falls within
    minimum_column of a boundary already taken. Returned left to right, which
    is the order the columns are in.
    """
    ordered = sorted(set(round(x, 1) for x in starts))
    gaps = sorted(((ordered[i + 1] - ordered[i]),
                   (ordered[i] + ordered[i + 1]) / 2)
                  for i in range(len(ordered) - 1))
    taken: list[float] = []
    for _width, middle in reversed(gaps):
        if len(taken) == count:
            break
        if all(abs(middle - already) >= minimum_column for already in taken):
            taken.append(middle)
    return sorted(taken)


class Grid(NamedTuple):
    """A page's column geometry, and what confirmed it."""
    boundaries: tuple[float, ...]
    start_y: float
    witnesses: tuple[str, ...]
    content: dict[str, Any]


# Where the right-hand count columns begin, as a share of page width. They
# hold the total number of seats and the seats reserved for the Scheduled
# Castes and Tribes, and on every issue of this volume they sit in the right
# half of the measure.
COUNT_BAND = 0.52
# How far apart two count tokens must be to be in different columns.
COUNT_GAP = 11.0
# The fewest tokens a count column must show on a page to be found.
MIN_COUNT_TOKENS = 2
# A cell of a count column, as printed: a small number, a Nil, or a dash.
SHORT_TOKEN = re.compile(
    r"^[\[\(]?\s*(?:[0-9IilO]{1,2}|[Nn][A-Za-z0-9]{0,2}|[-—–.*·�]{1,2})"
    r"\s*[.,;:\]\)]?$")


def _count_columns(words: list[Any], width: float, needed: int,
                   band: float | None = None) -> list[float] | None:
    """Boundaries separating the right-hand count columns, from their content.

    Found by what they hold rather than by the gaps around them, for the same
    reason the serial column is. Ranking gaps by width cannot be trusted to
    pick the right bands: the white space to the right of a short seat name is
    wider than the space between the extent and the seat count, so on Andhra's
    assembly pages the ranking put two boundaries inside the name column and
    read every extent as if it were the total number of seats.

    The count columns, by contrast, are the only columns on the page whose
    whole vocabulary is known: a digit or two, or Nil, or a dash. Clustering
    those tokens in the right half of the measure finds the columns directly.

    `band` is how far across the page the search starts, as a share of the
    width, and it has to be given for a page set narrower than the 1953-55
    volume's. Those are wide double-page scans where half the measure is extent
    and the counts have the rest; the 1951 gazette pages are 441 points across
    with all three count columns inside the rightmost sixty, so a search from
    the halfway mark there clusters extent prose instead and puts the
    boundaries in mid-sentence.
    """
    xs = sorted(word[0] for word in words
                if word[0] > width * (COUNT_BAND if band is None else band)
                and SHORT_TOKEN.match(word[4].strip()))
    clusters: list[list[float]] = []
    for x in xs:
        if clusters and x - clusters[-1][-1] <= COUNT_GAP:
            clusters[-1].append(x)
        else:
            clusters.append([x])
    clusters = [cluster for cluster in clusters
                if len(cluster) >= MIN_COUNT_TOKENS]
    if len(clusters) < needed:
        return None
    # The rightmost `needed` of them. Anything further left is extent text that
    # happens to be short - a stray "1" or a lone "in".
    clusters = clusters[-needed:]
    starts = sorted(word[0] for word in words)
    out: list[float] = []
    for index, cluster in enumerate(clusters):
        left = min(cluster)
        if index:
            previous = max(clusters[index - 1])
        else:
            before = [x for x in starts if x < left]
            if not before:
                return None
            previous = max(before)
        if previous >= left:
            return None
        out.append((previous + left) / 2)
    if any(a >= b for a, b in zip(out, out[1:])):
        return None
    return out


def measure_grid(page: Any, columns: int,
                 row_height: float = ROW_HEIGHT) -> tuple[list[float], float] | None:
    """This page's column boundaries, measured from its own data rows.

    Returns (the boundaries, the y the data starts below), or None.

    Three different methods, one per kind of column, because no single one
    works for all of them:

      the serial column, from its content (see _serial_boundary);
      the count columns, from theirs (see _count_columns);
      the one boundary left over, between the name and the extent, from the
      widest gap between word starts in the space those two share.

    Only that last boundary is found by ranking gaps, and it is the only one
    where ranking is safe, because by then the band it has to fall in is
    already closed at both ends.
    """
    numbers = column_numbers(page, columns, row_height)
    start_y = numbers[0] if numbers else _header_bottom(page, row_height)
    words = [w for w in page.get_text("words") if w[1] > start_y]
    rows = {int(w[1] / row_height) for w in words}
    if len(rows) < MIN_GRID_ROWS or len(words) < columns:
        return None
    usable = _measurable(words, row_height,
                         foot=float(page.rect.height) * FOOT_MARGIN)
    serial = _serial_boundary(usable, page.rect.width, row_height)
    if serial is None:
        return None
    counts = _count_columns(usable, float(page.rect.width), columns - 3)
    if counts is None or counts[0] <= serial:
        return None
    middle = widest_gaps([w[0] for w in usable
                          if serial < w[0] < counts[0]], 1)
    if not middle:
        return None
    boundaries = [serial] + middle + counts
    if len(boundaries) != columns - 1:
        return None
    if any(a >= b for a, b in zip(boundaries, boundaries[1:])):
        return None
    return boundaries, start_y


# Rows that are on a table page but are not rows OF the table, and which have
# to come out before the column boundaries are measured. A district heading is
# the one that matters: it is centred over the name column, so on the Andhra
# Table B pages "SRIKAKULAM" begins at x=124, in the middle of the white band
# to the right of the seat names, and splits that band into two gaps that both
# beat the narrow serial gap. This is the same fault the 1967 order's leader
# dots cause, and it has the same cure: a word that begins inside a gap
# destroys the gap, so take it out first.
#
# A row of nothing but a number is dropped only in the bottom margin, where it
# is the folio. Anywhere else it is a serial whose name is set on the line
# above or below it, which is how most of these entries are typeset - and
# dropping those took the serials out of a hundred and six pages of the
# 1953-55 volume and left them looking like prose.
def _measurable(words: list[Any], row_height: float = ROW_HEIGHT,
                foot: float | None = None) -> list[Any]:
    """This page's words, less the rows that are not rows of the table."""
    buckets: dict[int, list[Any]] = {}
    for word in words:
        buckets.setdefault(int(word[1] / row_height), []).append(word)
    keep: list[Any] = []
    for key in sorted(buckets):
        items = sorted(buckets[key], key=lambda w: w[0])
        text = " ".join(w[4] for w in items).strip()
        if DISTRICT_LINE.match(text):
            continue
        if (foot is not None and PAGE_NUMBER.match(text)
                and min(w[1] for w in items) >= foot):
            continue
        keep.extend(items)
    return keep


# The last word of the stacked column headings. Where the printed column-number
# row is missing, the data begins below the lowest of these.
HEADER_FOOT = re.compile(r"^(seats|Castes?|Tribes?|duled|ber|No[.,]?)$", re.I)
HEADER_TOP = re.compile(r"^(Serial|Name|Extent|Total)$", re.I)


def _header_bottom(page: Any, row_height: float = ROW_HEIGHT) -> float:
    """The y below which a page's data rows start, judged from its headings."""
    words = [(y0, word) for _x0, y0, _x1, _y1, word, *_ in page.get_text("words")]
    tops = [y for y, word in words if HEADER_TOP.match(word)]
    if not tops:
        return 0.0
    first = min(tops)
    feet = [y for y, word in words if HEADER_FOOT.match(word) and y >= first]
    return (max(feet) if feet else first) + row_height


# How far into the page the serial column may reach, as a share of its width.
SERIAL_BAND = 0.30
# Where a page's bottom margin begins, as a share of its height.
FOOT_MARGIN = 0.94
# The fewest serials a page must show for its serial boundary to be measured.
MIN_SERIALS = 3


def _serial_boundary(words: list[Any], width: float,
                     row_height: float = ROW_HEIGHT) -> float | None:
    """Where the serial column ends, measured from the serials themselves.

    The other boundaries are found by ranking the gaps between word starts by
    width, and this one cannot be, because it is not wide. The serial column is
    about fifteen points across and the gap to the right of it is narrower than
    gaps that occur INSIDE the extent column, where a wrapped clause begins at
    one indent and the line below it at another. On the Andhra Table B pages
    that gap measures twelve points against the extent's twenty-three, so no
    ranking by width will ever find it, and a grid built without it fuses the
    serial and the name into one cell.

    So this column is found by what it holds instead. It is the only column
    whose content is known before the page is read: short numbers, at the far
    left, one to a row. The boundary is set between the right edge of the
    widest of them and the start of whatever follows it on the same rows.
    """
    buckets: dict[int, list[Any]] = {}
    for word in words:
        buckets.setdefault(int(word[1] / row_height), []).append(word)
    ends: list[float] = []
    serials: list[Any] = []
    for items in buckets.values():
        items = sorted(items, key=lambda w: w[0])
        first = items[0]
        if first[0] > width * SERIAL_BAND:
            continue
        if not SERIAL_TOKEN.match(first[4].strip()):
            continue
        ends.append(first[2])
        serials.append(first)
    if len(ends) < MIN_SERIALS:
        return None
    right = max(ends)
    # The leftmost word on the page that is not one of those serials. Taken
    # across the whole page and not along the serial's own row, because that
    # row frequently holds nothing else until the seat count three hundred
    # points away, and a boundary set halfway to that lands in mid-extent.
    others = [word[0] for word in words
              if word[0] > right and word not in serials]
    if not others:
        return right + row_height / 2
    return (right + min(others)) / 2


def column_grid(page: Any, columns: int, row_height: float = ROW_HEIGHT,
                carried: "Grid | None" = None) -> "Grid | None":
    """A page's grid, confirmed, or None where the page has none to trust.

    Two witnesses, recorded by name on every page that is read:

      "column numbers" - the printed "1 2 3 4 5 6" row, each number falling in
      its own measured column. The best evidence there is, because it is
      typeset and plays no part in the measurement, and it prints on under a
      fifth of this volume's pages.

      "content" - each measured column holds what that column of the table
      holds: integers in the serial, prose in the extent, short counts in the
      seat columns. Available on every page.

    A page needs at least one. Where the measurement yields no grid at all, the
    grid carried in from the page before is tried instead and must itself pass
    the content witness - pages within one gazette issue are set alike, so a
    continuation page that prints neither headings nor numbers is read on its
    neighbour's geometry or not at all.
    """
    measured = measure_grid(page, columns, row_height)
    candidates: list[tuple[tuple[float, ...], float, bool]] = []
    if measured is not None:
        candidates.append((tuple(measured[0]), measured[1], True))
    if carried is not None:
        candidates.append((carried.boundaries,
                           measured[1] if measured else _header_bottom(page, row_height),
                           False))
    for boundaries, start_y, own in candidates:
        rows = read_cells(page, list(boundaries), start_y, row_height)
        content = content_witness(rows, columns)
        witnesses: list[str] = []
        numbers = column_numbers(page, columns, row_height)
        if own and numbers is not None:
            edges = [0.0] + list(boundaries) + [float(page.rect.width)]
            if all(edges[i] <= x <= edges[i + 1]
                   for i, x in enumerate(numbers[1])
                   if i + 1 < len(edges)):
                witnesses.append("column numbers")
        if content.get("confirmed"):
            witnesses.append("content")
        if not own:
            # A carried grid needs only that this page does not contradict it.
            # Pages within one gazette issue are set alike, so a continuation
            # page that prints neither headings nor enough serials to anchor
            # its own grid is read on its neighbour's geometry. Eighty-four
            # pages of the 1953-55 volume are of exactly that kind, each one
            # sitting between two pages that did anchor their own.
            witnesses = [w for w in witnesses if w == "content"]
            if not content.get("contradicted"):
                witnesses.append("carried geometry")
        if witnesses:
            return Grid(boundaries, start_y, tuple(witnesses), content)
    return None


def read_cells(page: Any, boundaries: list[float], start_y: float,
               row_height: float = ROW_HEIGHT) -> list[Cells]:
    """A page's data rows, each split into cells by the given boundaries."""
    buckets: dict[int, list[tuple[float, float, str]]] = {}
    for x0, y0, _x1, _y1, word, *_ in page.get_text("words"):
        if y0 <= start_y:
            continue
        buckets.setdefault(int(y0 / row_height), []).append((x0, y0, word))
    out: list[Cells] = []
    for key in sorted(buckets):
        items = sorted(buckets[key])
        cells = [""] * (len(boundaries) + 1)
        for x, _y, word in items:
            index = sum(1 for b in boundaries if x >= b)
            cells[index] = (cells[index] + " " + word).strip()
        if not any(cells):
            continue
        out.append(Cells(min(y for _x, y, _w in items), tuple(cells)))
    return out
