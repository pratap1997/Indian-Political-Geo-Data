"""Annexure III of the 1976 order: Delhi's Metropolitan Council constituencies.

Delhi's seven parliamentary seats are stated as lists of Metropolitan Council
constituencies, and this archive could not check or draw them because it held
no register of those constituencies at all. The order carries one, in
Annexure III, which the main parse skipped: the parse report groups it with
Annexures I and II as "printed as a block/elakha table, not as serial-and-
extent entries". That is true of the Jammu and Kashmir and Sikkim annexures.
It is not true of this one, which is as regular as any schedule in the
volume -- "1. Sarojini Nagar.--Block Nos. 333 to 350 in Census Charge No. 7
..." -- and reads with the same machinery as the rest.

Delhi had no Legislative Assembly between 1956 and 1993. These are
Metropolitan Council constituencies, a different body, and they are kept in
their own register rather than filed under Delhi in the assembly register,
where they would read as something they are not.

This does NOT make Delhi's parliamentary map drawable, and the point of
parsing it is partly to say why not in the order's own words. The extents are
written in Delhi Municipal Corporation wards and in 1971 census charges and
block numbers. This archive holds no ward geometry and no census block
geometry for any year, and the 1993 delimitation that created Delhi's
seventy-seat Legislative Assembly redrew these boundaries rather than
renumbering them, so nothing modern stands in for them.

Writes schema/v0/mc_1976_delhi_register.json and
docs/dpaco_1976_delhi_parse_report.json.
"""

from __future__ import annotations

import collections
import json
import re
from pathlib import Path
from typing import Any

from pipelines.delimitation_common import (
    ocr_suspect,
    repair_serials,
    reservation_of,
    sequence_check,
    split_entries,
    split_name_and_extent,
    tidy_name,
)

ROOT = Path(__file__).resolve().parent.parent
PDF = ROOT / "data" / "raw" / "eci_delimitation" / "dpaco_1976.pdf"
OUT = ROOT / "schema" / "v0" / "mc_1976_delhi_register.json"
REPORT = ROOT / "docs" / "dpaco_1976_delhi_parse_report.json"

SOURCE_ID = "eci-dpaco-1976"
# Zero-based page indices, as pymupdf counts them. Annexure III opens on the
# first and the entries run to the last.
PAGES = range(659, 664)
EXPECTED = 56

# What the extents are written in. Measured rather than described, because
# this vocabulary is the whole reason the seats cannot be drawn.
UNITS = {
    "municipal ward": r"\bwards?\b",
    "census charge": r"census\s+charge",
    "census block": r"block\s+nos?\b",
    "cantonment": r"cantonment",
    "municipal committee": r"municipal\s+committee",
    "municipal corporation": r"municipal\s+corporation",
    "village": r"\bvillages?\b",
}


def lines_of(pages: range) -> list[str]:
    import pymupdf

    if not PDF.exists():
        raise SystemExit(f"missing {PDF.relative_to(ROOT)}")
    doc = pymupdf.open(PDF)
    out: list[str] = []
    for index in pages:
        if index >= len(doc):
            break
        out.extend(doc[index].get_text().splitlines())
    return out


def build() -> dict[str, Any]:
    # dotless_serials because the scan drops the stop after several numbers
    # ("34 Ghonda" for "34. Ghonda"), and it is measured rather than assumed:
    # with it the annexure yields 53 entries against 50, and the seven
    # parliamentary seats find 52 of the 55 numbers they cite against 49.
    # lookalike_serials is deliberately NOT set: it changes nothing here, and
    # the 1967 order shows it costs entries where it does not help.
    entries, orphans = split_entries(lines_of(PAGES), "ac", dotless_serials=True)
    entries = repair_serials(entries)

    rows: list[dict[str, Any]] = []
    for entry in entries:
        name_raw, extent = split_name_and_extent(entry.get("text") or "")
        reservation, bare = reservation_of(name_raw)
        name = tidy_name(bare)
        if not name:
            continue
        rows.append({
            "mc_no": entry.get("serial"),
            "mc_no_as_printed": entry.get("serial_as_printed"),
            "name_en": name,
            "name_raw": name_raw.strip(),
            "reservation": reservation,
            "extent": extent.strip(),
            "name_ocr_suspect": ocr_suspect(name),
        })

    rows = [r for r in rows if isinstance(r.get("mc_no"), int)]
    rows.sort(key=lambda r: r["mc_no"])
    serials = [r["mc_no"] for r in rows]

    vocabulary: collections.Counter = collections.Counter()
    for row in rows:
        for label, pattern in UNITS.items():
            if re.search(pattern, row["extent"], re.I):
                vocabulary[label] += 1

    return {
        "register": "mc_1976_delhi",
        "edition": "1976",
        "house": "Metropolitan Council",
        "source_id": SOURCE_ID,
        "quality_grade": "C",
        "licence_category": "government_order",
        "what_this_is": (
            "Annexure III of the Delimitation Order, 1976: the Metropolitan "
            "Council constituencies of Delhi, which its seven parliamentary "
            "seats are composed of. Delhi had no Legislative Assembly between "
            "1956 and 1993, so these are NOT assembly constituencies and are "
            "kept out of the assembly register where they would read as some."
        ),
        "why_the_main_parse_skipped_it": (
            "docs/dpaco_1976_parse_report.json groups this annexure with the "
            "Jammu and Kashmir and Sikkim ones as printed in a table rather "
            "than as serial-and-extent entries. That holds for those two and "
            "not for this one, which reads with the same machinery as the "
            "schedules."
        ),
        "it_does_not_make_delhi_drawable": (
            "The extents are written in Delhi Municipal Corporation wards and "
            "in 1971 census charges and block numbers. This archive holds no "
            "ward geometry and no census block geometry for any year, and "
            "nothing open has been found that does. The 1993 delimitation "
            "that created Delhi's seventy-seat Legislative Assembly redrew "
            "these boundaries rather than renumbering them, so no modern "
            "layer stands in for them either."
        ),
        "constituencies": len(rows),
        "expected": EXPECTED,
        "sequence": sequence_check(serials),
        "the_vocabulary_the_extents_use": dict(vocabulary.most_common()),
        "unattached_lines": len(orphans),
        "rows": rows,
    }


def check_the_parliamentary_seats(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Every constituency Delhi's seven parliamentary seats cite should be here."""
    register = json.loads(
        (ROOT / "schema" / "v0" / "pc_1976_order_register.json").read_text(
            encoding="utf-8"))["register"].get("DL") or []
    held = {r["mc_no"] for r in rows}
    cited: list[int] = []
    missing: list[dict[str, Any]] = []
    for seat in register:
        numbers = seat.get("assembly_constituencies") or []
        cited.extend(numbers)
        absent = [n for n in numbers if n not in held]
        if absent:
            missing.append({"pc_no": seat["pc_no"], "name": seat["name_en"],
                            "not_in_the_annexure": absent})
    unreadable = sum(len(s.get("assembly_constituencies_unreadable") or [])
                     for s in register)
    return {
        "what_this_tests": (
            "Delhi's parliamentary seats cite Metropolitan Council "
            "constituencies by number. Every number should be one this "
            "annexure defines; a number that is not would mean the two parts "
            "of the order have been read inconsistently."
        ),
        "parliamentary_seats": len(register),
        "numbers_cited": len(cited),
        "numbers_unreadable_in_the_scan": unreadable,
        "found_in_the_annexure": len(cited) - sum(
            len(m["not_in_the_annexure"]) for m in missing),
        "seats_citing_something_absent": missing,
        "constituencies_never_cited": sorted(held - set(cited)),
    }


def main() -> int:
    register = build()
    register["against_the_parliamentary_seats"] = check_the_parliamentary_seats(
        register["rows"])
    OUT.write_text(json.dumps(register, indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    report = {k: v for k, v in register.items() if k != "rows"}
    report["generated_by"] = "pipelines/parse_dpaco_1976_delhi.py"
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")

    print(f"{register['constituencies']} of {EXPECTED} Metropolitan Council "
          f"constituencies")
    print(f"  sequence: {register['sequence']}")
    print(f"  extents use: {register['the_vocabulary_the_extents_use']}")
    check = register["against_the_parliamentary_seats"]
    print(f"  parliamentary seats cite {check['numbers_cited']} numbers, "
          f"{check['found_in_the_annexure']} found here")
    if check["seats_citing_something_absent"]:
        print(f"  MISSING: {check['seats_citing_something_absent']}")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
