"""Ingest national all-India AC, PC, and District layers from DataMeet into GeoParquet.

State names arrive in inconsistent upstream spellings, so every row's state is
resolved through the schema/v0/states.json registry (see pipelines/states.py).
`state_code` holds the canonical code; the upstream string is kept as an
attribute, and date/code disagreements are flagged rather than corrected.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

import shapefile
from shapely import to_wkb
from shapely.geometry import shape

from pipelines.ingest_datameet import (
    RAW_DIR,
    clean_name_and_reservation,
    ensure_raw_files,
    normalise_polygon,
    stable_uuid,
    write_geoparquet,
)
from pipelines.states import ResolvedState, resolve_state, state_attributes

ROOT = Path(__file__).resolve().parent.parent
AC_2008_EFFECTIVE = date(2008, 5, 19)

_SLUG = re.compile(r"[^a-z0-9]+")


def slug(value: str) -> str:
    """Lowercase slug used inside entity keys, so keys do not depend on row order."""
    return _SLUG.sub("-", str(value or "").lower()).strip("-") or "unnamed"


def disambiguate(keys: list[str]) -> list[str]:
    """Append a deterministic suffix to duplicate entity keys.

    Entity identity must not depend on file row order, so collisions are
    numbered by sorted position rather than by the order rows happen to appear.
    A collision means two units share state, seat number and name — currently
    true of 50 AC pairs in the DataMeet file, which the edition audit must fix.
    """
    counts = Counter(keys)
    if all(v == 1 for v in counts.values()):
        return keys
    order: dict[str, int] = {}
    out: list[str] = []
    for key in keys:
        if counts[key] == 1:
            out.append(key)
            continue
        order[key] = order.get(key, 0) + 1
        out.append(f"{key}#dup{order[key]}")
    return out


def _conflict_rows(resolved: list[ResolvedState], layer_id: str) -> list[dict[str, Any]]:
    """Summarise flagged state resolutions for the coverage dashboard."""
    seen: dict[tuple[str, str, bool, bool], int] = Counter()
    for r in resolved:
        if r.has_conflict:
            seen[(r.state_code, r.upstream_name, r.date_conflict, r.code_conflict)] += 1
    return [
        {
            "layer_id": layer_id,
            "state_code": code,
            "upstream_name": name,
            "date_conflict": dc,
            "code_conflict": cc,
            "features": n,
        }
        for (code, name, dc, cc), n in sorted(seen.items())
    ]


def ingest_national_ac() -> tuple[int, int, list[dict[str, Any]]]:
    """Ingest all-India AC boundaries from DataMeet India_AC.shp."""
    sf = shapefile.Reader(str(RAW_DIR / "India_AC.shp"))
    rows: list[dict[str, Any]] = []
    keys: list[str] = []
    resolved_all: list[ResolvedState] = []
    repaired = 0

    for sr in sf.iterShapeRecords():
        rec = sr.record.as_dict()
        upstream_code = str(rec.get("ST_CODE", "")).strip()
        resolved = resolve_state(
            rec.get("ST_NAME"), census_code=upstream_code, on_date=AC_2008_EFFECTIVE
        )
        resolved_all.append(resolved)
        seat_no = int(rec.get("AC_NO") or 0)
        name_en, res, aliases = clean_name_and_reservation(str(rec.get("AC_NAME") or ""))
        geom, was_rep = normalise_polygon(shape(sr.shape.__geo_interface__))
        if was_rep:
            repaired += 1

        keys.append(f"{resolved.state_code}:ac:2008:{seat_no}:{slug(name_en)}")
        rows.append(
            {
                "state_code": resolved.state_code,
                "unit_type": "ac",
                "name_en": name_en,
                "name_local": None,
                "aliases": aliases,
                "seat_no": seat_no,
                "reservation": res,
                "valid_from": AC_2008_EFFECTIVE,
                "valid_to": None,
                "is_draft": False,
                "method": "official_vector",
                "grade": "B",
                "source_id": "datameet-maps-in-ac-2008",
                "licence": "CC BY 4.0",
                "event_id": None,
                "official_codes": {
                    **state_attributes(resolved, upstream_code),
                    "eci_ac_no": seat_no,
                    "eci_pc_no": rec.get("PC_NO"),
                    "eci_pc_id": rec.get("PC_ID"),
                    "dist_name": rec.get("DIST_NAME"),
                },
                "geometry": to_wkb(geom),
            }
        )

    _finalise(rows, keys)
    write_geoparquet(rows, ROOT / "boundaries" / "in" / "in_ac_2008.parquet")
    return len(rows), repaired, _conflict_rows(resolved_all, "in-ac-2008")


def ingest_national_pc() -> tuple[int, int, list[dict[str, Any]]]:
    """Ingest all-India PC boundaries from DataMeet india_pc_2019_simplified.geojson."""
    gj = json.loads((RAW_DIR / "india_pc_2019_simplified.geojson").read_text(encoding="utf-8"))
    rows: list[dict[str, Any]] = []
    keys: list[str] = []
    resolved_all: list[ResolvedState] = []
    repaired = 0

    for feat in gj["features"]:
        props = feat["properties"]
        upstream_code = str(props.get("st_code", "")).strip()
        resolved = resolve_state(
            props.get("st_name"), census_code=upstream_code, on_date=AC_2008_EFFECTIVE
        )
        resolved_all.append(resolved)
        seat_no = int(props.get("pc_no") or 0)
        name_en, res, aliases = clean_name_and_reservation(
            str(props.get("pc_name") or ""), props.get("pc_category")
        )
        geom, was_rep = normalise_polygon(shape(feat["geometry"]))
        if was_rep:
            repaired += 1

        keys.append(f"{resolved.state_code}:pc:2008:{seat_no}:{slug(name_en)}")
        rows.append(
            {
                "state_code": resolved.state_code,
                "unit_type": "pc",
                "name_en": name_en,
                "name_local": props.get("pc_name_hi"),
                "aliases": aliases,
                "seat_no": seat_no,
                "reservation": res,
                "valid_from": AC_2008_EFFECTIVE,
                "valid_to": None,
                "is_draft": False,
                "method": "official_vector",
                "grade": "B",
                "source_id": "datameet-maps-in-pc-2019",
                "licence": "CC BY 4.0",
                "event_id": None,
                "official_codes": {
                    **state_attributes(resolved, upstream_code),
                    "eci_pc_no": seat_no,
                    "eci_pc_id": props.get("pc_id"),
                    "wikidata_qid": props.get("wikidata_qid"),
                },
                "geometry": to_wkb(geom),
            }
        )

    _finalise(rows, keys)
    write_geoparquet(rows, ROOT / "boundaries" / "in" / "in_pc_2008.parquet")
    return len(rows), repaired, _conflict_rows(resolved_all, "in-pc-2008")


def ingest_national_districts(
    year: str, valid_from: date, valid_to: date | None
) -> tuple[int, int, list[dict[str, Any]]]:
    """Ingest all-India Census 2001 or 2011 district boundaries."""
    sf = shapefile.Reader(str(RAW_DIR / f"{year}_Dist.shp"))
    rows: list[dict[str, Any]] = []
    keys: list[str] = []
    resolved_all: list[ResolvedState] = []
    repaired = 0

    for sr in sf.iterShapeRecords():
        rec = sr.record.as_dict()
        upstream_code = str(rec.get("ST_CEN_CD", "")).strip()
        resolved = resolve_state(
            rec.get("ST_NM"), census_code=upstream_code, on_date=valid_from
        )
        resolved_all.append(resolved)
        dt_code = str(rec.get("DT_CEN_CD", "")).strip().zfill(2)
        dist_name = str(rec.get("DISTRICT") or "").strip()
        geom, was_rep = normalise_polygon(shape(sr.shape.__geo_interface__))
        if was_rep:
            repaired += 1

        keys.append(f"{resolved.state_code}:district:{year}:{dt_code}:{slug(dist_name)}")
        rows.append(
            {
                "state_code": resolved.state_code,
                "unit_type": "district",
                "name_en": dist_name,
                "name_local": None,
                "aliases": [],
                "seat_no": None,
                "reservation": "NA",
                "valid_from": valid_from,
                "valid_to": valid_to,
                "is_draft": False,
                "method": "official_vector",
                "grade": "B",
                "source_id": f"datameet-districts-in-{year}",
                "licence": "CC BY 4.0",
                "event_id": None,
                "official_codes": {
                    **state_attributes(resolved, upstream_code),
                    f"census_{year}_district": dt_code,
                    "censuscode": rec.get("censuscode"),
                },
                "geometry": to_wkb(geom),
            }
        )

    _finalise(rows, keys)
    write_geoparquet(rows, ROOT / "boundaries" / "in" / f"in_district_{year}.parquet")
    return len(rows), repaired, _conflict_rows(resolved_all, f"in-district-{year}")


def _finalise(rows: list[dict[str, Any]], keys: list[str]) -> None:
    """Attach deterministic ids and serialise official_codes, in a stable order."""
    for row, key in zip(rows, disambiguate(keys)):
        row["version_id"] = stable_uuid(f"{key}:v1")
        row["entity_id"] = stable_uuid(key)
        row["official_codes"] = json.dumps(row["official_codes"])
    rows.sort(key=lambda r: (r["state_code"], r["seat_no"] or 0, r["name_en"]))


def main() -> None:
    ensure_raw_files()
    conflicts: list[dict[str, Any]] = []

    ac_n, ac_r, ac_c = ingest_national_ac()
    print(f"Wrote IN AC 2008: {ac_n} features ({ac_r} repaired)")
    pc_n, pc_r, pc_c = ingest_national_pc()
    print(f"Wrote IN PC 2008: {pc_n} features ({pc_r} repaired)")
    d01_n, d01_r, d01_c = ingest_national_districts("2001", date(2001, 3, 1), date(2011, 3, 1))
    print(f"Wrote IN District 2001: {d01_n} features ({d01_r} repaired)")
    d11_n, d11_r, d11_c = ingest_national_districts("2011", date(2011, 3, 1), None)
    print(f"Wrote IN District 2011: {d11_n} features ({d11_r} repaired)")

    conflicts = ac_c + pc_c + d01_c + d11_c
    out = ROOT / "boundaries" / "in" / "state_conflicts.json"
    out.write_text(json.dumps(conflicts, indent=2) + "\n", encoding="utf-8")
    if conflicts:
        print(f"\n{len(conflicts)} flagged state resolution(s) -> {out.relative_to(ROOT)}:")
        for c in conflicts:
            flags = ", ".join(
                f for f, on in (("date", c["date_conflict"]), ("code", c["code_conflict"])) if on
            )
            print(
                f"  [{c['layer_id']}] {c['state_code']} <- {c['upstream_name']!r} "
                f"({c['features']} features; {flags} conflict)"
            )


if __name__ == "__main__":
    main()
