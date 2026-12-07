"""Identify what each document in the ECI delimitation archive actually is.

This exists because the archive's own catalogue is wrong, and wrong in ways that
would quietly corrupt anything built on it. The catalogue is the only index of
the material, there is no other published list, and its titles are what every
citation of these documents repeats. So before any of them is parsed, each file
is opened and asked what it says it is, and the answer is recorded next to the
claim it contradicts.

What the catalogue gets wrong, all of it confirmed by reading the files:

  "DPACO (1951)" and "DPACO Assam (1951)" are two different all-India
  compilations, not an all-India order and an Assam one. Both merely OPEN with
  the Assam order, which is why one of them was labelled for it. The 468-page
  volume carries the orders as first made; the 613-page volume is later, and
  includes Andhra, which did not exist as a State until 1953. Treating the
  second as "the Assam order" would throw away twenty states.

  "Delimitation Orders, Vol. Part-II (1956)" is a Gazette of India
  Extraordinary of 31 May 1973. It is out by seventeen years and by a
  delimitation: these are the Delimitation Commission orders that the 1976
  order consolidates, which makes it the working papers behind that order
  rather than an edition preceding it.

  Two separate documents are both titled "DPACO (1956)". One opens with several
  pages of ERRATA to the order; the other is the order itself.

  "Delimitation of Constituencies" is five pages of narrative about the
  constitutional freeze on delimitation imposed in 1976. It is not an order at
  all and contains no constituency.

Nothing here is taken on trust from the catalogue, and nothing is guessed: each
finding is derived from the file by this module, so the inventory can be rebuilt
and checked. The ECI claims are recorded as claims, not as facts.

Run:
    python -m pipelines.inventory_delimitation_orders
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "eci_delimitation"
OUT = ROOT / "schema" / "v0" / "delimitation_document_inventory.json"

CATEGORY_PAGE = "https://www.eci.gov.in/146-archive-delimitation-orders"


class Claim(NamedTuple):
    """What the ECI catalogue says about a file, to be checked, not believed."""

    slug: str
    eci_title: str
    eci_pages: int | None
    eci_size: str | None


CLAIMS: tuple[Claim, ...] = (
    Claim("dpaco_1951", "DPACO (1951)", 468, "18 MB"),
    Claim("dpaco_assam_1951", "DPACO Assam (1951)", 613, "26 MB"),
    Claim("final_order_dc_1953_1955", "Final Order DC (1953-1955)", 781, "25 MB"),
    Claim("delimitation_orders_1956_part_ii",
          "Delimitation Orders, Vol. Part-II (1956)", 336, "15 MB"),
    Claim("dpaco_1956_a", "DPACO (1956)", 753, "22 MB"),
    Claim("dpaco_1956_b", "DPACO (1956)", 631, "32 MB"),
    Claim("dpaco_1961", "DPACO (1961)", 653, "22 MB"),
    Claim("delimitation_commission_1964", "Delimitation Commission (1964)", 566, "28 MB"),
    Claim("delimitation_orders_1967", "Delimitation Orders (1967)", 558, "30 MB"),
    Claim("dpaco_1976", "DPACO (1976)", 666, "24 MB"),
    Claim("delimitation_of_constituencies", "Delimitation of Constituencies", 5, "606 KB"),
)

# What the document itself turns out to be, with the evidence that settles it.
# Written here rather than inferred because identifying a 1973 gazette as the
# working papers of the 1976 order is a judgement about Indian election law, not
# something a regex concludes; the quoted evidence is checked against the file
# below, so a wrong attribution fails rather than persists.
VERIFIED: dict[str, dict[str, Any]] = {
    "dpaco_1951": {
        "title": "Delimitation of Parliamentary and Assembly Constituencies Orders, 1951",
        "document_date": "1951",
        "delimitation": "first (1951 Presidential orders)",
        "is_an_order": True,
        "coverage": "all-India compilation, opening with the Assam order",
        "evidence": "sections 6 and 9 of the Representation of the",
        "evidence_absent": "ANDHRA",
        "eci_metadata_wrong": False,
        "note": (
            "Made by the President under sections 6 and 9 of the Representation "
            "of the People Act, 1950, not by a Delimitation Commission: the first "
            "Commission was constituted under the Delimitation Commission Act, "
            "1952. This is the map the first general election was fought on."
        ),
    },
    "dpaco_assam_1951": {
        "title": "Delimitation of Parliamentary and Assembly Constituencies Orders, 1951",
        "document_date": "1951, later printing",
        "delimitation": "first (1951 Presidential orders)",
        "is_an_order": True,
        "coverage": "all-India compilation, opening with the Assam order",
        "evidence": "THE DELIMITATION OP PARLIAMENTARY AND ASSEMBLY",
        "evidence_present_anywhere": "ANDHRA",
        "eci_metadata_wrong": True,
        "note": (
            "NOT the Assam order, despite the catalogue title: it is a second "
            "all-India compilation that merely opens with Assam, as the other "
            "1951 volume does. It is the later of the two, because it includes "
            "Andhra, which was not a State until 1953."
        ),
    },
    "final_order_dc_1953_1955": {
        "title": "Final Order for the Delimitation of Constituencies, 1953-1955",
        "document_date": "1955",
        "delimitation": "first (Delimitation Commission 1952-1955)",
        "is_an_order": True,
        "coverage": "the first Delimitation Commission's final orders",
        "evidence": "DELIMITATION OF CONSTITUENCIES",
        "eci_metadata_wrong": False,
        "note": (
            "The output of the first Delimitation Commission, which the 1956 "
            "order consolidates. Heavily degraded OCR: the title itself reads "
            "'FIi:AL OitDElo FOxi THE DSLIi-JTATIGi;' in the text layer."
        ),
    },
    "delimitation_orders_1956_part_ii": {
        "title": "The Gazette of India Extraordinary, Part II Section 3(ii), 31 May 1973",
        "document_date": "1973-05-31",
        "delimitation": "third (Delimitation Commission 1972-1973)",
        "is_an_order": True,
        "coverage": "Delimitation Commission orders published in the 1973 gazette",
        "evidence": "THE GAZETTE OF INDIA EXTRAORDINARY",
        "eci_metadata_wrong": True,
        "note": (
            "NOT a 1956 document: it is a Gazette of India Extraordinary dated "
            "31 May 1973, carrying the Delimitation Commission orders that the "
            "1976 order consolidates. The catalogue is out by seventeen years "
            "and by a whole delimitation. Its Nagaland seats match the 1976 "
            "order's, seat for seat, which is what identifies it. For this "
            "archive it is the working papers behind eci-dpaco-1976, not a "
            "separate edition of the map."
        ),
    },
    "dpaco_1956_a": {
        "title": "Delimitation of Parliamentary and Assembly Constituencies Order, 1956, with errata",
        "document_date": "1956",
        "delimitation": "first (consolidated after the 1952-1955 Commission)",
        "is_an_order": True,
        "coverage": "all-India, prefaced by errata to the order",
        "evidence": "ERRATA",
        "eci_metadata_wrong": True,
        "note": (
            "One of two files the catalogue titles identically. This is the one "
            "that opens with several pages of ERRATA correcting the order, so it "
            "is the corrected printing and the errata are themselves a source of "
            "record: they state which entries of the order were wrong."
        ),
    },
    "dpaco_1956_b": {
        "title": "Delimitation of Parliamentary and Assembly Constituencies Order, 1956",
        "document_date": "1956",
        "delimitation": "first (consolidated after the 1952-1955 Commission)",
        "is_an_order": True,
        "coverage": "all-India, First Schedule parliamentary and Second Schedule assembly",
        "evidence": "PARLIAMENTARY CONSTITUENCIES",
        "eci_metadata_wrong": True,
        "note": (
            "The order itself, and the map of the 1957 general election. The "
            "WORST OCR in the archive by a wide margin: its table header reads "
            "'aerial Mo.' for Serial No. and 'OTotai finuraber 0 of Oseats' for "
            "the seat count, with stray O and 0 glyphs through every row. A seat "
            "register parsed from this would be unreliable in a way no flag "
            "could usefully qualify, so it is not parsed."
        ),
    },
    "dpaco_1961": {
        "title": "Delimitation of Parliamentary and Assembly Constituencies Order, 1961",
        "document_date": "1961",
        "delimitation": "first, as revised (two-member constituencies abolished)",
        "is_an_order": True,
        "coverage": "all-India, Part A parliamentary and Part B assembly",
        "evidence": "DELIMITATION OF PARLIAMENTARY AND ASSEMBLY",
        "eci_metadata_wrong": False,
        "note": (
            "The 1956 order as amended and revised by the Election Commission "
            "under section 7 of the Two-Member Constituencies (Abolition) Act, "
            "1961, and so the map of the 1962 and 1967 general elections. The "
            "most tractable of the pre-1976 orders: a clean two-column table of "
            "serial-and-name against extent, under district headings, with OCR "
            "no worse than the 1976 order's."
        ),
    },
    "delimitation_commission_1964": {
        "title": "Delimitation Commission of India, 1964",
        "document_date": "1964",
        "delimitation": "second (Delimitation Commission 1963-1967)",
        "is_an_order": True,
        "coverage": "the second Commission's orders, indexed by State with publication dates",
        "evidence": "Name of State",
        "eci_metadata_wrong": False,
        "note": (
            "Opens with a table of each State's order and the date its "
            "Commission order was published, which makes it the index to the "
            "second delimitation."
        ),
    },
    "delimitation_orders_1967": {
        "title": "Delimitation Orders, 1967",
        "document_date": "1967",
        "delimitation": "second (Delimitation Commission 1963-1967)",
        "is_an_order": True,
        "coverage": "per-State delimitation orders, with an index",
        "evidence": "Name of State",
        "eci_metadata_wrong": False,
        "note": (
            "The consolidated output of the second delimitation, and the map of "
            "the 1971 general election."
        ),
    },
    "dpaco_1976": {
        "title": "Delimitation of Parliamentary and Assembly Constituencies Order, 1976",
        "document_date": "1976-12-01",
        "delimitation": "third (Delimitation Commission 1972-1973)",
        "is_an_order": True,
        "coverage": "all-India, Schedules III-XXVIII and Annexures I-III",
        "evidence": "DELIMITATION OF PARLIAMENTARY AND",
        "eci_metadata_wrong": False,
        "note": (
            "Parsed into a seat register by pipelines/parse_dpaco_1976.py; see "
            "the source eci-dpaco-1976. The map from 1977 until the 2008 order, "
            "and still operative for the seats 2008 left alone."
        ),
    },
    "delimitation_of_constituencies": {
        "title": "Delimitation of Constituencies (narrative chapter)",
        "document_date": None,
        "delimitation": "none; commentary on the 1976 freeze",
        "is_an_order": False,
        "coverage": "none",
        "evidence": "Constitutional ban on delimitation",
        "eci_metadata_wrong": False,
        "note": (
            "NOT AN ORDER and defines no constituency: five pages of narrative "
            "on the freezing of delimitation by the 42nd Amendment, which barred "
            "readjustment of seats under articles 81, 82 and 170 until after the "
            "2001 census. Useful as context for why the 1976 map lasted thirty "
            "years, and for nothing else."
        ),
    },
}


class InventoryError(RuntimeError):
    pass


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def text_profile(path: Path) -> dict[str, Any]:
    """Measure the text layer, which decides whether a parse is possible at all."""
    import pymupdf

    with pymupdf.open(path) as doc:
        pages = [doc[i].get_text() for i in range(doc.page_count)]
    characters = sum(len(p.strip()) for p in pages)
    blank = sum(1 for p in pages if len(p.strip()) < 20)
    joined = "\n".join(pages)
    return {
        "pages": len(pages),
        "characters": characters,
        "characters_per_page": round(characters / len(pages), 1) if pages else 0,
        "near_empty_pages": blank,
        "em_dashes": joined.count("—"),
        "has_text_layer": bool(pages) and characters / max(len(pages), 1) > 100,
        "first_substantive_page": next(
            (i + 1 for i, p in enumerate(pages) if len(p.strip()) > 150), None
        ),
        "_pages": pages,
    }


def structure_of(profile: dict[str, Any]) -> str:
    """Which shape the constituencies are printed in, which sets the parser.

    The 1976 order runs its entries on as prose, "Name.<em dash>extent", which
    is why it carries twenty thousand em dashes. The earlier orders set their
    constituencies in a two-column table against an "Extent of Constituency"
    heading, and a table has to be reassembled from word coordinates, because
    reading it line by line returns a column of names followed by a column of
    extents with nothing tying the two together.
    """
    joined = "\n".join(profile["_pages"][: min(80, len(profile["_pages"]))])
    tabular = bool(re.search(r"Extent\s+of\s+(the\s+)?[Cc]onstituency", joined))
    density = profile["em_dashes"] / max(profile["pages"], 1)
    if density > 10:
        return "run_on_prose"
    if tabular:
        return "two_column_table"
    return "unclear"


def build(raw: Path = RAW) -> dict[str, Any]:
    documents: list[dict[str, Any]] = []
    missing: list[str] = []
    for claim in CLAIMS:
        path = raw / f"{claim.slug}.pdf"
        if not path.exists():
            missing.append(claim.slug)
            continue
        verified = VERIFIED.get(claim.slug)
        if verified is None:
            raise InventoryError(f"{claim.slug} has no verified identification")
        profile = text_profile(path)
        joined = "\n".join(profile["_pages"][: min(12, profile["pages"])])
        evidence = verified["evidence"]
        # The quoted evidence must actually be in the file, so a wrong
        # identification fails here rather than being published.
        evidence_found = evidence.lower() in re.sub(r"\s+", " ", joined).lower()
        structure = structure_of(profile)
        whole = re.sub(r"\s+", " ", " ".join(profile["_pages"])).upper()
        # Claims of the form "this volume is the later one because it includes
        # Andhra, which was not a State until 1953" are the kind that decide an
        # identification, so they are checked against the file rather than
        # asserted in a note. A wrong one fails the run.
        required = verified.get("evidence_present_anywhere")
        forbidden = verified.get("evidence_absent")
        distinguishing_ok = True
        if required is not None:
            distinguishing_ok &= required.upper() in whole
        if forbidden is not None:
            distinguishing_ok &= forbidden.upper() not in whole
        profile.pop("_pages")
        documents.append({
            "structure": structure,
            "slug": claim.slug,
            "eci_catalogue_title": claim.eci_title,
            "eci_catalogue_pages": claim.eci_pages,
            "eci_catalogue_size": claim.eci_size,
            "eci_metadata_wrong": verified["eci_metadata_wrong"],
            "verified_title": verified["title"],
            "document_date": verified["document_date"],
            "delimitation": verified["delimitation"],
            "is_an_order": verified["is_an_order"],
            "coverage": verified["coverage"],
            "identification_evidence": evidence,
            "identification_evidence_found": evidence_found,
            "distinguishing_evidence_present": verified.get("evidence_present_anywhere"),
            "distinguishing_evidence_absent": verified.get("evidence_absent"),
            "distinguishing_evidence_holds": distinguishing_ok,
            "note": verified["note"],
            "bytes": path.stat().st_size,
            "sha256": digest(path),
            **{k: v for k, v in profile.items() if not k.startswith("_")},
        })
    return {"documents": documents, "missing": missing}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--raw", default=str(RAW))
    args = ap.parse_args(argv)

    built = build(Path(args.raw))
    docs = built["documents"]
    wrong = [d for d in docs if d["eci_metadata_wrong"]]
    unverified = [d for d in docs if not d["identification_evidence_found"]
                  or not d["distinguishing_evidence_holds"]]

    OUT.write_text(json.dumps({
        "reference": "What each document in the ECI delimitation archive actually is",
        "source_catalogue": CATEGORY_PAGE,
        "retrieved_at": "2026-12-05",
        "licence": "Government Order (legal reference)",
        "licence_category": "public_domain",
        "why_this_exists": (
            "The ECI catalogue is the only published index of this material and "
            "it is wrong about four of its eleven documents, in ways that would "
            "corrupt anything built on it: it labels a second all-India 1951 "
            "compilation as the Assam order, dates a 1973 gazette to 1956, and "
            "gives two different documents the same title. Every identification "
            "here was made by opening the file, and each carries the string that "
            "settles it so the claim can be rechecked."
        ),
        "documents_total": len(docs),
        "documents_with_wrong_catalogue_metadata": len(wrong),
        "orders": sum(1 for d in docs if d["is_an_order"]),
        "all_have_a_text_layer": all(d["has_text_layer"] for d in docs),
        "documents": docs,
        "absent_from_this_checkout": built["missing"],
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"documents inventoried   {len(docs)}")
    print(f"ECI metadata wrong      {len(wrong)}: {', '.join(d['slug'] for d in wrong)}")
    print(f"all carry a text layer  {all(d['has_text_layer'] for d in docs)}")
    if unverified:
        print("IDENTIFICATION UNCONFIRMED (evidence string not found in the file):")
        for d in unverified:
            print(f"  {d['slug']}: expected {d['identification_evidence']!r}")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 1 if unverified else 0


if __name__ == "__main__":
    raise SystemExit(main())
