"""The assembly map of India as it stood on the eve of the 2008 delimitation.

4,109 constituencies, digitised from Election Commission sources by Sandip
Sukhtankar and Manasa Patnam and published on the author's university page.
This is the layer this archive has been missing: whole-country constituency
geometry from before 2008, which the orders' own text cannot produce and
which no open dataset supplies. See docs/extent_resolvability_report.json for
why the text route is closed.

IT IS NOT OPEN AND IT IS NOT REDISTRIBUTED. The author's terms are research
use with credit to Sandip Sukhtankar and Manasa Patnam. So the built layer is
NOT committed to this repository: it is rebuilt from the author's own
download by the command in the manifest, and the checksums there prove which
file was read. Anything derived from it that this archive does publish must
carry that credit.

WHAT VINTAGE IT IS, exactly, because "pre-2008" is not a date. The file is the
map in force immediately BEFORE the 2008 order, which is not one date across
the country: Uttar Pradesh holds 403 seats here and not the 425 of the 1976
order, Jharkhand 81, Chhattisgarh 90 and Uttaranchal 70, so the file already
reflects the reorganisations of November 2000. valid_from is therefore set per
state rather than nationally - 1976 where the 1976 order's seats stood
untouched, 2000 for the three states constituted that year, 1987 for Arunachal
Pradesh and Mizoram whose assemblies were enlarged on statehood - and
valid_to is the 2008 order for every row. Each of those dates is an event,
not an estimate.

HOW IT IS CHECKED, and this is the part worth reading. A file asserting to be
the pre-2008 map should agree with this archive's 1976 register MORE than
with its 2008 register, because the 2008 order redrew the seats. Both
comparisons are computed, state by state, and written to the report. If the
file agreed better with 2008 it would not be what it claims, and the check
would say so instead of the ingest quietly succeeding.

WHAT IS KNOWN TO BE WRONG WITH IT, from the author's own documentation and
from this reading: Jammu and Kashmir carries 76 records where the assembly
has 87 seats; the State column disagrees with the modal label for its ST_CODE
on 59 rows, so the state is taken from ST_CODE and never from that column;
and the Hindi name field is in a legacy font encoding that is not recoverable
text, so it is dropped rather than imported as mojibake.
"""

from __future__ import annotations

import hashlib
import json
import uuid
import zipfile
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import shapefile
from shapely import make_valid, to_wkb
from shapely.geometry import MultiPolygon, Polygon, shape

from pipelines.crs import WGS84_PROJJSON
from pipelines.delimitation_common import fold
from pipelines.states import resolve_state_code

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "sukhtankar_pre2008"
ARCHIVE = RAW / "ac_all_final_april_2012.zip"
EXTRACTED = RAW / "extracted"
OUT = ROOT / "boundaries" / "in" / "in_ac_pre2008.parquet"
REPORT = ROOT / "docs" / "pre2008_ac_ingest_report.json"

SOURCE_ID = "sukhtankar-patnam-pre2008-ac"
LICENCE = ("Research use with credit to Sandip Sukhtankar and Manasa Patnam; "
           "not redistributable")
# The author's own download, whose bytes the manifest pins.
ARCHIVE_SHA256 = \
    "711de3c81f5b824bf225136b65c54da91bbe55fe48cc00e28cd3c9e90b187626"

# Every row's validity ends with the 2008 order.
VALID_TO = date(2008, 5, 19)
# And begins when its state's seats took the shape the file shows.
DELIMITED_1976 = date(1976, 12, 1)
STATE_START = {
    # Constituted on 9 November 2000, with their seats numbered afresh.
    "UK": date(2000, 11, 9), "JH": date(2000, 11, 15),
    "CT": date(2000, 11, 1),
    # Assemblies enlarged from 30 seats on statehood in February 1987.
    "AR": date(1987, 2, 20), "MZ": date(1987, 2, 20),
}

# The reservation markers the file uses, all four of which this archive's
# vocabulary already knows. BL is Bhutia-Lepcha, a reservation that exists
# only in Sikkim and covers 12 of its 32 assembly seats; the source marks
# exactly those 12 and is right to. NA is for a feature that is not a
# territorial constituency.
RESERVATION = {"GEN": "GEN", "SC": "SC", "ST": "ST", "BL": "BL", "": "NA"}


def read_archive() -> list[dict[str, Any]]:
    if not ARCHIVE.exists():
        raise SystemExit(
            f"{ARCHIVE} is absent. It is the author's own download:\n"
            "  https://uva.theopenscholar.com/sandip-sukhtankar/data\n"
            "It is not committed here, because its terms are research use "
            "with credit and not redistribution.")
    digest = hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()
    if digest != ARCHIVE_SHA256:
        raise SystemExit(f"{ARCHIVE} is not the file this pipeline was "
                         f"written against:\n  expected {ARCHIVE_SHA256}\n"
                         f"  found    {digest}")

    EXTRACTED.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ARCHIVE) as archive:
        for name in archive.namelist():
            if "/" in name or "\\" in name or ".." in name:
                raise SystemExit(f"unsafe path in archive: {name}")
        archive.extractall(EXTRACTED)

    # latin-1 with replacement: the Hindi name field is in a legacy font
    # encoding and strict UTF-8 cannot read the file at all.
    reader = shapefile.Reader(str(EXTRACTED / "AC_All_Final.shp"),
                              encoding="latin-1", encodingErrors="replace")
    fields = [f[0] for f in reader.fields[1:]]
    out = []
    for record, shaperec in zip(reader.records(), reader.shapes()):
        row = dict(zip(fields, list(record)))
        row["_shape"] = shaperec
        out.append(row)
    return out


def state_of(rows: list[dict[str, Any]]) -> dict[str, str | None]:
    """Resolve each ST_CODE to this archive's code by its MODAL state name.

    Never by the State column of the row itself: the author documents that it
    disagrees with the modal label for its ST_CODE on 59 rows.
    """
    seen: dict[str, Counter] = defaultdict(Counter)
    for row in rows:
        seen[row["ST_CODE"]][str(row.get("State") or "").strip()] += 1
    resolved: dict[str, str | None] = {}
    for code, names in seen.items():
        label = names.most_common(1)[0][0]
        try:
            resolved[code] = resolve_state_code(label)
        except Exception:
            resolved[code] = None
    return resolved


def geometry_of(raw: Any) -> bytes | None:
    try:
        geom = shape(raw.__geo_interface__)
    except Exception:
        return None
    if geom.is_empty:
        return None
    if not geom.is_valid:
        geom = make_valid(geom)
    if isinstance(geom, Polygon):
        geom = MultiPolygon([geom])
    return to_wkb(geom)


def agreement(rows: list[dict[str, Any]], codes: dict[str, str | None],
              register_name: str) -> dict[str, Any]:
    """How well does this file's naming match one of our text registers?"""
    register = json.loads(
        (ROOT / "schema" / "v0" / register_name).read_text(encoding="utf-8")
    ).get("register", {})
    mine: dict[str, dict[int, str]] = {}
    for state, entries in register.items():
        mine[state] = {e["seat_no"]: (e.get("name_en") or "")
                       for e in entries if e.get("seat_no")}

    per_state: dict[str, dict[str, int]] = {}
    agree = comparable = 0
    for row in rows:
        code = codes.get(row["ST_CODE"])
        if not code or code not in mine:
            continue
        number = int(row["AC_NO"]) if row["AC_NO"] else None
        theirs = mine[code].get(number)
        if theirs is None:
            continue
        comparable += 1
        bucket = per_state.setdefault(code, {"comparable": 0, "agree": 0})
        bucket["comparable"] += 1
        if fold(theirs) == fold(str(row.get("AC_NAME") or "")):
            agree += 1
            bucket["agree"] += 1
    return {
        "register": register_name,
        "comparable": comparable,
        "agree_on_name_and_number": agree,
        "share": round(agree / comparable, 4) if comparable else 0.0,
        "per_state": {k: {**v, "share": round(v["agree"] / v["comparable"], 3)}
                      for k, v in sorted(per_state.items())
                      if v["comparable"]},
    }


def build() -> dict[str, Any]:
    rows = read_archive()
    codes = state_of(rows)

    built: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []
    for row in rows:
        code = codes.get(row["ST_CODE"])
        wkb = geometry_of(row.pop("_shape"))
        number = int(row["AC_NO"]) if row.get("AC_NO") else None
        if code is None or wkb is None or number is None:
            dropped.append({"st_code": row.get("ST_CODE"),
                            "ac_no": row.get("AC_NO"),
                            "ac_name": row.get("AC_NAME"),
                            "why": "unresolved state" if code is None else
                                   ("no geometry" if wkb is None
                                    else "no seat number")})
            continue
        name = str(row.get("AC_NAME") or "").strip().title()
        built.append({
            "version_id": str(uuid.uuid5(uuid.NAMESPACE_URL,
                                         f"{SOURCE_ID}/{code}/{number}")),
            "entity_id": str(uuid.uuid5(uuid.NAMESPACE_URL,
                                        f"ac-pre2008/{code}/{number}")),
            "state_code": code,
            "unit_type": "ac",
            "name_en": name,
            "name_local": None,
            "aliases": [],
            "seat_no": number,
            "reservation": RESERVATION.get(
                str(row.get("AC_TYPE") or "").strip().upper(), "NA"),
            "valid_from": STATE_START.get(code, DELIMITED_1976),
            "valid_to": VALID_TO,
            "is_draft": False,
            "method": "third_party_digitisation",
            "grade": "C",
            "source_id": SOURCE_ID,
            "licence": LICENCE,
            "event_id": None,
            "official_codes": json.dumps({
                "eci_state_code": row.get("ST_CODE"),
                "ac_no": number,
                "pc_no": row.get("PC_NO"),
                "pc_name": (str(row.get("PC_NAME") or "").strip() or None),
                "district_name": (str(row.get("DIST_NAME") or "").strip()
                                  or None),
                "ac_type_as_published": str(row.get("AC_TYPE") or "").strip(),
                "code_scheme": "eci_pre2008",
            }, ensure_ascii=False),
            "geometry": wkb,
        })

    table = pa.Table.from_pylist(built)
    metadata = {
        b"geo": json.dumps({
            "version": "1.1.0", "primary_column": "geometry",
            "columns": {"geometry": {
                "encoding": "WKB", "geometry_types": ["MultiPolygon"],
                "crs": WGS84_PROJJSON}},
        }).encode("utf-8")
    }
    table = table.replace_schema_metadata(metadata)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, OUT)

    against_1976 = agreement(rows, codes, "ac_1976_order_register.json")
    against_2008 = agreement(rows, codes, "ac_2008_order_register.json")

    return {
        "reference": "India's assembly constituencies as they stood before "
                     "the 2008 delimitation",
        "generated_by": "pipelines/ingest_pre2008_ac.py",
        "source_id": SOURCE_ID,
        "licence": LICENCE,
        "credit_required":
            "Sandip Sukhtankar and Manasa Patnam. Anything derived from this "
            "layer and published must carry that credit.",
        "not_committed":
            "The built layer is in .gitignore. It is rebuilt from the "
            "author's own download, whose sha256 this pipeline checks before "
            "reading a byte of it.",
        "archive_sha256": ARCHIVE_SHA256,
        "features": len(built),
        "dropped": dropped,
        "states": len({row["state_code"] for row in built}),
        "the_vintage_is_not_one_date":
            "The file is the map in force immediately before the 2008 order, "
            "and it already reflects the reorganisations of November 2000: "
            "Uttar Pradesh holds 403 seats here, not the 425 of the 1976 "
            "order. valid_from is therefore per state and valid_to is the "
            "2008 order throughout.",
        "does_it_look_like_the_pre_2008_map":
            "A file claiming this vintage should agree with this archive's "
            "1976 register MORE than with its 2008 register, because 2008 "
            "redrew the seats. Both are measured below. Neither register is "
            "clean - the 1976 one is OCR off a damaged scan and is itself "
            "short of seats - so these are comparisons between two imperfect "
            "readings, and what matters is which way they lean.",
        "agreement_with_the_1976_register": against_1976,
        "agreement_with_the_2008_register": against_2008,
        "known_faults_in_the_source": [
            "Jammu and Kashmir carries 76 records where the assembly has 87 "
            "seats.",
            "The State column disagrees with the modal label for its ST_CODE "
            "on 59 rows; the state is taken from ST_CODE throughout.",
            "The Hindi name field is in a legacy font encoding that is not "
            "recoverable text, and is dropped rather than imported as "
            "mojibake.",
            "One row carries no seat number and no name. It is Sikkim's "
            "Sangha seat, elected by monasteries rather than by territory: "
            "Sikkim's 32 rows are numbered 0 to 31, the 31 numbered seats "
            "are all named, no row is named Sangha, and row 0 is the blank "
            "one. It is dropped, because a seat with no territory should not "
            "carry a polygon.",
        ],
    }


def main() -> None:
    report = build()
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)} - {report['features']} features "
          f"across {report['states']} states")
    print(f"Wrote {REPORT.relative_to(ROOT)}")
    for key in ("agreement_with_the_1976_register",
                "agreement_with_the_2008_register"):
        block = report[key]
        print(f"  {block['register']:34s} "
              f"{block['agree_on_name_and_number']:5d}/{block['comparable']:5d}"
              f"  {100 * block['share']:.1f}%")
    if report["dropped"]:
        print(f"  dropped {len(report['dropped'])} rows")


if __name__ == "__main__":
    main()
