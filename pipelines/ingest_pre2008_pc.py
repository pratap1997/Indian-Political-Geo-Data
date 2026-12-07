"""The parliamentary map of 1977 to 2008, for the sixteen states it covers.

338 constituencies, reconstructed from the pre-2008 assembly polygons by
grouping them on the Election Commission's own statements of which assembly
seats each parliamentary seat contained. Same authors and same terms as the
assembly layer this archive ingested beside it: research use with credit to
Sandip Sukhtankar and Manasa Patnam, not redistributable, not committed.

WHY A RECONSTRUCTION IS THE RIGHT SHAPE HERE and not a compromise. From 1961
onwards a parliamentary extent in the delimitation orders is not a
description of territory at all: it is a list of assembly constituencies.
docs/extent_resolvability_report.json measures that - 306 of 306 parliamentary
seats in 1961, 429 of 435 in 1967, 511 of 523 in 1976. So the parliamentary
map IS the dissolve of the assembly map, by law and not by approximation, and
a layer built that way is doing exactly what the order says. What makes it a
reconstruction rather than a transcription is only that the membership had to
be read off the Commission's published composition tables.

IT IS NOT A NATIONAL MAP. Sixteen states, complete within each: Maharashtra
48 seats, Andhra Pradesh 42, West Bengal 42, Tamil Nadu 39, and down to two
each for Manipur, Meghalaya and Tripura. Uttar Pradesh, Bihar, Madhya Pradesh
and the rest are absent, so this is 338 of the 543 seats of that era and the
gap is a property of the source, recorded here rather than papered over.

HOW IT IS CHECKED, twice. First against this archive's own text: a
parliamentary map of this vintage should name its seats more like the 1976
register than like the 2008 one. Second, and better, against the assembly
layer ingested from the same authors: every assembly number this layer cites
as part of a parliamentary seat must actually exist in that state's assembly
layer. That second check uses nothing but the two files and is the stronger
of the two, because it tests the composition rather than the spelling.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from pipelines.crs import WGS84_PROJJSON
from pipelines.delimitation_common import fold

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "pre2008_pc_reconstructed"
SOURCE_FILE = RAW / "india-pc-pre2008-reconstructed.parquet"
AC_LAYER = ROOT / "boundaries" / "in" / "in_ac_pre2008.parquet"
OUT = ROOT / "boundaries" / "in" / "in_pc_pre2008.parquet"
REPORT = ROOT / "docs" / "pre2008_pc_ingest_report.json"

SOURCE_ID = "sukhtankar-patnam-pre2008-pc"
LICENCE = ("Research use with credit to Sandip Sukhtankar and Manasa Patnam; "
           "not redistributable")
SOURCE_SHA256 = \
    "baf9c527f0d215cd91ef8fdbab306e92fdd2e6a998e2bb73f755306d45485fad"

# The source states the window itself, on every row: first election 1977,
# last 2008. The 1976 order's first poll was the general election of 1977.
VALID_FROM = date(1977, 3, 16)
VALID_TO = date(2008, 5, 19)


def read_source() -> list[dict[str, Any]]:
    if not SOURCE_FILE.exists():
        raise SystemExit(
            f"{SOURCE_FILE} is absent. It is published at\n"
            "  https://github.com/yashveeeeeeer/india-geodata/releases\n"
            "and is not committed here: its terms are research use with "
            "credit, not redistribution.")
    digest = hashlib.sha256(SOURCE_FILE.read_bytes()).hexdigest()
    if digest != SOURCE_SHA256:
        raise SystemExit(f"{SOURCE_FILE} is not the file this pipeline was "
                         f"written against:\n  expected {SOURCE_SHA256}\n"
                         f"  found    {digest}")
    return pq.read_table(SOURCE_FILE).to_pylist()


def eci_codes_from_the_assembly_layer() -> dict[str, str]:
    """Map the Election Commission's state codes onto this archive's.

    Taken from the assembly layer rather than restated, so the two layers
    cannot disagree about which state S01 is.
    """
    if not AC_LAYER.exists():
        raise SystemExit(
            f"{AC_LAYER} is absent. Build it first:\n"
            "  python -m pipelines.ingest_pre2008_ac")
    table = pq.read_table(AC_LAYER, columns=["state_code", "official_codes"])
    seen: dict[str, Counter] = defaultdict(Counter)
    for row in table.to_pylist():
        codes = json.loads(row["official_codes"])
        eci = codes.get("eci_state_code")
        if eci:
            seen[eci][row["state_code"]] += 1
    return {eci: names.most_common(1)[0][0] for eci, names in seen.items()}


def assembly_seats_held() -> dict[str, set[int]]:
    table = pq.read_table(AC_LAYER, columns=["state_code", "seat_no"])
    held: dict[str, set[int]] = defaultdict(set)
    for row in table.to_pylist():
        held[row["state_code"]].add(row["seat_no"])
    return held


def numbers_in(value: Any) -> list[int]:
    return [int(token) for token in str(value or "").split()
            if token.isdigit()]


def agreement(rows: list[dict[str, Any]], codes: dict[str, str],
              register_name: str) -> dict[str, Any]:
    register = json.loads(
        (ROOT / "schema" / "v0" / register_name).read_text(encoding="utf-8")
    ).get("register", {})
    mine = {state: {(e.get("pc_no") or e.get("seat_no")): (e.get("name_en")
                                                           or "")
                    for e in entries
                    if (e.get("pc_no") or e.get("seat_no"))}
            for state, entries in register.items()}
    agree = comparable = 0
    for row in rows:
        code = codes.get(row["state_code"])
        theirs = mine.get(code, {}).get(row["pc"]) if code else None
        if theirs is None:
            continue
        comparable += 1
        if fold(theirs) == fold(str(row.get("pc_name") or "")):
            agree += 1
    return {"register": register_name, "comparable": comparable,
            "agree_on_name_and_number": agree,
            "share": round(agree / comparable, 4) if comparable else 0.0}


def build() -> dict[str, Any]:
    source = read_source()
    codes = eci_codes_from_the_assembly_layer()
    held = assembly_seats_held()

    built: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    missing_members: list[dict[str, Any]] = []
    cited = matched = 0

    for row in source:
        code = codes.get(row["state_code"])
        if code is None:
            unresolved.append({"state_code": row["state_code"],
                               "pc": row["pc"], "pc_name": row["pc_name"]})
            continue
        members = numbers_in(row.get("assembly_numbers"))
        absent = [n for n in members if n not in held.get(code, set())]
        cited += len(members)
        matched += len(members) - len(absent)
        if absent:
            missing_members.append({
                "state_code": code, "pc": row["pc"],
                "pc_name": row["pc_name"],
                "assembly_numbers_not_in_the_assembly_layer": absent})

        built.append({
            "version_id": str(uuid.uuid5(
                uuid.NAMESPACE_URL, f"{SOURCE_ID}/{code}/{row['pc']}")),
            "entity_id": str(uuid.uuid5(
                uuid.NAMESPACE_URL, f"pc-pre2008/{code}/{row['pc']}")),
            "state_code": code,
            "unit_type": "pc",
            "name_en": str(row.get("pc_name") or "").strip(),
            "name_local": None,
            "aliases": [v for v in
                        str(row.get("name_variants") or "").split("|") if v],
            "seat_no": int(row["pc"]),
            "reservation": "NA",
            "valid_from": VALID_FROM,
            "valid_to": VALID_TO,
            "is_draft": False,
            "method": "dissolved_from_assembly_constituencies",
            "grade": "C",
            "source_id": SOURCE_ID,
            "licence": LICENCE,
            "event_id": None,
            "official_codes": json.dumps({
                "eci_state_code": row["state_code"],
                "pc_no": int(row["pc"]),
                "assembly_numbers": members,
                "assembly_count": row.get("assembly_count"),
                "composition_pdf_page": row.get("composition_pdf_page"),
                "code_scheme": "eci_pre2008",
            }, ensure_ascii=False),
            "geometry": row["geometry"],
        })

    table = pa.Table.from_pylist(built)
    table = table.replace_schema_metadata({
        b"geo": json.dumps({
            "version": "1.1.0", "primary_column": "geometry",
            "columns": {"geometry": {
                "encoding": "WKB", "geometry_types": ["MultiPolygon"],
                "crs": WGS84_PROJJSON}},
        }).encode("utf-8")})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, OUT)

    per_state = Counter(row["state_code"] for row in built)
    return {
        "reference": "India's parliamentary constituencies from 1977 to 2008, "
                     "for the sixteen states the source covers",
        "generated_by": "pipelines/ingest_pre2008_pc.py",
        "source_id": SOURCE_ID,
        "licence": LICENCE,
        "credit_required":
            "Sandip Sukhtankar and Manasa Patnam. Anything derived from this "
            "layer and published must carry that credit.",
        "not_committed":
            "The built layer is in .gitignore and is rebuilt from the "
            "published file, whose sha256 this pipeline checks first.",
        "source_sha256": SOURCE_SHA256,
        "features": len(built),
        "states": len(per_state),
        "seats_per_state": dict(sorted(per_state.items())),
        "it_is_not_a_national_map":
            f"{len(built)} seats across {len(per_state)} states, complete "
            "within each. Uttar Pradesh, Bihar, Madhya Pradesh and the rest "
            "are absent from the source, so this is a part of the 543 seats "
            "of that era and not all of them.",
        "a_dissolve_is_what_the_order_says":
            "From 1961 onwards a parliamentary extent in these orders is a "
            "list of assembly constituencies rather than a description of "
            "territory - 306 of 306 in 1961, 429 of 435 in 1967, 511 of 523 "
            "in 1976, measured in docs/extent_resolvability_report.json. So "
            "grouping assembly polygons is the method the law describes, not "
            "an approximation of it.",
        "composition_checked_against_the_assembly_layer": {
            "what_this_tests":
                "Every assembly number this layer cites as part of a "
                "parliamentary seat should exist in the assembly layer "
                "ingested from the same authors. This tests the composition "
                "itself rather than the spelling of names.",
            "assembly_numbers_cited": cited,
            "found_in_the_assembly_layer": matched,
            "share": round(matched / cited, 4) if cited else 0.0,
            "seats_citing_an_absent_assembly": missing_members,
        },
        "agreement_with_the_1976_register":
            agreement(source, codes, "pc_1976_order_register.json"),
        "agreement_with_the_2008_register":
            agreement(source, codes, "pc_2008_order_register.json"),
        "unresolved_states": unresolved,
    }


def main() -> None:
    report = build()
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)} - {report['features']} seats "
          f"across {report['states']} states")
    check = report["composition_checked_against_the_assembly_layer"]
    print(f"  assembly members found: "
          f"{check['found_in_the_assembly_layer']}/"
          f"{check['assembly_numbers_cited']} "
          f"({100 * check['share']:.1f}%)")
    for key in ("agreement_with_the_1976_register",
                "agreement_with_the_2008_register"):
        block = report[key]
        print(f"  {block['register']:34s} "
              f"{block['agree_on_name_and_number']:4d}/{block['comparable']:4d}"
              f"  {100 * block['share']:.1f}%")


if __name__ == "__main__":
    main()
