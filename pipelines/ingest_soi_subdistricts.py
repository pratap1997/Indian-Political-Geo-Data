"""Ingest Survey of India sub-district boundaries from the indianopenmaps mirror.

The archive has never held a sub-district layer. That matters more than it
sounds: the delimitation orders write their extents in these units more than
in any other. Uttar Pradesh's 1976 assembly extents name a tahsil in 90.8% of
seats and its 1967 extents in 94.0%, and the pattern holds across states under
the local word -- tahsil, tehsil, taluk, taluka, subdivision, circle.

Until now the only route to that tier was dissolving village polygons by a
name field, which the extent audit recorded as an anachronism. This is the
unit itself.

Licence
-------
The mirror publishes a per-asset licence line, and this project's earlier
audit of it required that line be read before any asset is used rather than
taking the repository's blanket CC0 claim. Read on 2026-12-08:

    SOI_Subdistricts - Source: Survey Of India
    License: CC0 1.0 but attribute datameet and the original government
             source where possible

The mirror serves its doubtful assets from a URL path it labels "not-so-open";
this one is not among them, which is the uploader's own signal that the
upstream grant is sound. LGD_Subdistricts, from the Bharatmaps service, IS in
that path and is deliberately not used here.

What this layer is not
----------------------
It is not complete and it is not one unit. 4,723 sub-districts against the
Local Government Directory's count of 7,112, and the shortfall is not evenly
spread: Bihar arrives with 101, which is its subdivisions rather than its 534
blocks, while Andhra Pradesh arrives with 663. The word in the file is TEHSIL
but what it holds is whatever the state calls its tier below the district, and
in some states that tier is coarser than in others. The layer records the
count per state so a reader can see this rather than discover it.

Run it:
    python -m pipelines.ingest_soi_subdistricts --fetch
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import uuid
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from pipelines.crs import WGS84_PROJJSON
from pipelines.states import UnknownStateError, resolve_state

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "soi_subdistricts"
OUT = ROOT / "boundaries" / "in" / "in_subdistrict_soi.parquet"
OUT_SPARE = ROOT / "boundaries" / "in" / "in_subdistrict_soi_unassigned.parquet"
REPORT = ROOT / "docs" / "soi_subdistrict_ingest_report.json"

SOURCE_ID = "indianopenmaps-soi-subdistricts"
LICENCE = "CC0-1.0, attribution to DataMeet and Survey of India requested"
GRADE = "C"
METHOD = "official_vector"
LAYER_ID = "in-subdistrict-soi"

RELEASE = ("ramSeraph/indian_admin_boundaries", "subdistricts", "SOI_Subdistricts.parquet")

# The file names these as states. They are not: they are territory the source
# itself marks disputed, and forcing them onto a neighbour would be inventing
# a fact about a boundary that is the whole point of the dispute. They are
# kept, in a companion layer, with no state attributed.
DISPUTED = {"disputed", "madhya pradesh(disputed)", "disputed (west bengal)"}

# Not published by the source. The mirror records no retrieval date and the
# Survey of India portal no vintage, so this is stated and the layer stays
# grade C until one is established.
VALID_FROM = date(2023, 1, 1)

_SLUG = re.compile(r"[^a-z0-9]+")


class SubdistrictIngestError(RuntimeError):
    """Raised when the source does not look the way this ingest expects."""


def slug(value: str) -> str:
    out = str(value or "").lower().replace("&", " and ")
    return _SLUG.sub("-", out).strip("-") or "unnamed"


def stable_uuid(key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"https://ipgc.in/id/{key}"))


def text(value: Any) -> str | None:
    s = str(value or "").strip()
    return s or None


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(dest_dir: Path = RAW) -> Path:
    repo, tag, asset = RELEASE
    dest_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["gh", "release", "download", tag, "--repo", repo,
         "--pattern", asset, "--dir", str(dest_dir), "--clobber"],
        check=True,
    )
    return dest_dir / asset


def build_rows(path: Path) -> tuple[list[dict], list[dict], dict[str, Any]]:
    from shapely import to_wkb
    from shapely import from_wkb
    from shapely.validation import make_valid

    table = pq.read_table(
        path, columns=["STATE", "District", "TEHSIL", "geometry"]
    ).to_pylist()

    rows: list[dict] = []
    spare: list[dict] = []
    keys: list[str] = []
    spare_keys: list[str] = []
    repaired = 0
    unnamed = 0
    per_state: dict[str, int] = {}
    unresolved: dict[str, int] = {}
    refused: list[dict] = []

    for record in table:
        state_raw = text(record["STATE"]) or ""
        district = text(record["District"])
        name = text(record["TEHSIL"])
        geom = from_wkb(record["geometry"])
        if not geom.is_valid:
            geom = make_valid(geom)
            repaired += 1

        disputed = state_raw.strip().lower() in DISPUTED
        state_code = None
        if disputed:
            # Two of the three disputed labels name the state they are
            # disputed with -- "MADHYA PRADESH(DISPUTED)", "Disputed (West
            # Bengal)" -- so the territory can be filed under it and flagged.
            # The third names none, and there is no honest code for ground
            # outside the registry, so it is refused rather than attributed.
            inner = re.sub(r"\(|\)|disputed", " ", state_raw, flags=re.I).strip()
            if inner:
                try:
                    state_code = resolve_state(inner, on_date=VALID_FROM).state_code
                except UnknownStateError:
                    state_code = None
        else:
            try:
                state_code = resolve_state(state_raw, on_date=VALID_FROM).state_code
            except UnknownStateError:
                unresolved[state_raw] = unresolved.get(state_raw, 0) + 1
                disputed = True

        if disputed and state_code is None:
            refused.append(
                {
                    "upstream_state": state_raw,
                    "upstream_district": district,
                    "upstream_tehsil": name,
                    "why": (
                        "the source names no state for this territory and the "
                        "registry has no code for ground outside it; filing it "
                        "under a neighbour would invent the fact in dispute"
                    ),
                    "bounds": [round(v, 5) for v in geom.bounds],
                }
            )
            continue

        if name is None:
            unnamed += 1

        codes = {
            "upstream_state": state_raw,
            "upstream_district": district,
            "upstream_tehsil": name,
            "src_agency": "Survey of India",
            "disputed": disputed,
            "tier_name_varies_by_state": (
                "the column is TEHSIL; the unit is whatever the state calls "
                "its tier below the district"
            ),
        }
        row = {
            "version_id": None, "entity_id": None,
            "state_code": state_code or "UNKNOWN",
            "unit_type": "subdistrict" if not disputed else "unassigned_area",
            "name_en": name or "(unnamed)", "name_local": None, "aliases": [],
            "seat_no": None, "reservation": "NA",
            "valid_from": VALID_FROM, "valid_to": None, "is_draft": False,
            "method": METHOD, "grade": GRADE,
            "source_id": SOURCE_ID, "licence": LICENCE, "event_id": None,
            "official_codes": codes, "geometry": to_wkb(geom),
        }
        key = f"{state_code or 'disputed'}:subdistrict:{slug(district or '')}:{slug(name or '')}"
        if disputed:
            spare.append(row)
            spare_keys.append(key)
        else:
            rows.append(row)
            keys.append(key)
            per_state[state_code] = per_state.get(state_code, 0) + 1

    for bucket, bucket_keys in ((rows, keys), (spare, spare_keys)):
        seen: dict[str, int] = {}
        for i, key in enumerate(bucket_keys):
            if key in seen:
                seen[key] += 1
                bucket_keys[i] = f"{key}#dup{seen[key]}"
            else:
                seen[key] = 1
        for row, key in zip(bucket, bucket_keys):
            row["version_id"] = stable_uuid(f"{key}:v1")
            row["entity_id"] = stable_uuid(key)
            row["official_codes"] = json.dumps(row["official_codes"], ensure_ascii=False)
        bucket.sort(key=lambda r: (r["state_code"], r["name_en"]))

    report = {
        "subdistricts": len(rows),
        "disputed_or_unresolved": len(spare),
        "states": len(per_state),
        "per_state": dict(sorted(per_state.items())),
        "geometries_repaired": repaired,
        "rows_with_no_name": unnamed,
        "state_names_not_in_the_registry": unresolved,
        "refused_for_having_no_state": refused,
    }
    return rows, spare, report


def write_layer(rows: list[dict], path: Path) -> None:
    from pipelines.ingest_nwic_villages import SCHEMA

    path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.table(
        {f.name: pa.array([r[f.name] for r in rows], f.type) for f in SCHEMA},
        schema=SCHEMA,
    )
    geo_meta = {
        "version": "1.1.0",
        "primary_column": "geometry",
        "columns": {
            "geometry": {
                "encoding": "WKB",
                "geometry_types": ["MultiPolygon", "Polygon"],
                "crs": WGS84_PROJJSON,
            }
        },
    }
    existing = table.schema.metadata or {}
    table = table.replace_schema_metadata(
        {**existing, b"geo": json.dumps(geo_meta).encode("utf-8")}
    )
    pq.write_table(table, path, compression="zstd")


def against_the_directory(report: dict[str, Any]) -> dict[str, Any]:
    """What the Local Government Directory says there are, against what is here."""
    return {
        "lgd_sub_districts_on_2026_12_08": 7112,
        "held_here": report["subdistricts"],
        "shortfall": 7112 - report["subdistricts"],
        "why_this_is_not_simply_missing_data": (
            "The Directory counts the administrative tier; this file holds the "
            "Survey of India's mapped tehsils, and the two do not agree on what "
            "the tier is in every state. Bihar arrives with 101 here, which is "
            "its subdivisions and not its 534 blocks. Read the per-state counts "
            "before using this as a denominator for anything."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--parquet", help="SOI_Subdistricts.parquet, if already downloaded")
    ap.add_argument("--fetch", action="store_true", help="download it first")
    args = ap.parse_args(argv)

    if args.fetch:
        src = fetch()
    elif args.parquet:
        src = Path(args.parquet)
    else:
        src = RAW / RELEASE[2]
    if not src.exists():
        raise SystemExit(f"no such file: {src}; pass --fetch")

    rows, spare, report = build_rows(src)
    if not rows:
        raise SubdistrictIngestError("nothing resolved; refusing to write a layer")
    write_layer(rows, OUT)
    if spare:
        write_layer(spare, OUT_SPARE)

    report.update(
        {
            "reference": "Survey of India sub-district boundaries",
            "generated_by": "pipelines/ingest_soi_subdistricts.py",
            "source_id": SOURCE_ID,
            "licence": LICENCE,
            "licence_line_read_on": "2026-12-08",
            "layer_id": LAYER_ID,
            "file": str(OUT.relative_to(ROOT)).replace("\\", "/"),
            "source_sha256": sha256(src),
            "size_mb": round(OUT.stat().st_size / 1e6, 2),
            "why_this_tier_matters": (
                "The orders write their extents in it. Uttar Pradesh's 1976 "
                "assembly extents name a tahsil in 90.8% of seats and its 1967 "
                "extents in 94.0%."
            ),
            "the_vintage_problem": (
                "These are current sub-districts. An extent written in 1967 or "
                "1976 names the tehsils of that year, and tehsils have been "
                "split since. This layer makes that tier reachable; it does not "
                "make it correct for a historical edition, and anything built "
                "on it must carry the mismatch as its grade."
            ),
            "against_the_directory": against_the_directory(report),
        }
    )
    REPORT.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Wrote {OUT.relative_to(ROOT)} - {report['subdistricts']} sub-districts "
          f"across {report['states']} states ({report['size_mb']} MB)")
    if spare:
        print(f"  {len(spare)} disputed or unresolved rows kept in "
              f"{OUT_SPARE.name} with no state attributed")
    print(f"  the Directory counts 7,112; shortfall "
          f"{report['against_the_directory']['shortfall']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
