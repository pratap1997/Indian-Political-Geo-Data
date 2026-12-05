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
from collections import Counter
from typing import Any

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
