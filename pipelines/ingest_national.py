"""Ingest national all-India AC, PC, and District layers from DataMeet into GeoParquet."""

from __future__ import annotations

import json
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

ROOT = Path(__file__).resolve().parent.parent


def ingest_national_ac() -> tuple[int, int]:
    """Ingest all-India AC boundaries from DataMeet India_AC.shp."""
    sf = shapefile.Reader(str(RAW_DIR / "India_AC.shp"))
    rows: list[dict[str, Any]] = []
    repaired = 0

    for idx, sr in enumerate(sf.iterShapeRecords()):
        rec = sr.record.as_dict()
        st_code = str(rec.get("ST_CODE", "")).strip() or "IN"
        st_name = str(rec.get("ST_NAME", "")).strip()
        seat_no = int(rec.get("AC_NO") or 0)
        name_en, res, aliases = clean_name_and_reservation(str(rec.get("AC_NAME") or ""))
        geom, was_rep = normalise_polygon(shape(sr.shape.__geo_interface__))
        if was_rep:
            repaired += 1

        entity_key = f"IN:{st_code}:ac:2008:{seat_no}:{idx}"
        rows.append(
            {
                "version_id": stable_uuid(f"{entity_key}:v1"),
                "entity_id": stable_uuid(entity_key),
                "state_code": st_name,
                "unit_type": "ac",
                "name_en": name_en,
                "name_local": None,
                "aliases": aliases,
                "seat_no": seat_no,
                "reservation": res,
                "valid_from": date(2008, 5, 19),
                "valid_to": None,
                "is_draft": False,
                "method": "official_vector",
                "grade": "B",
                "source_id": "datameet-maps-in-ac-2008",
                "licence": "CC BY 4.0",
                "event_id": None,
                "official_codes": json.dumps(
                    {
                        "eci_st_code": rec.get("ST_CODE"),
                        "eci_ac_no": seat_no,
                        "eci_pc_no": rec.get("PC_NO"),
                        "eci_pc_id": rec.get("PC_ID"),
                        "dist_name": rec.get("DIST_NAME"),
                    }
                ),
                "geometry": to_wkb(geom),
            }
        )

    write_geoparquet(rows, ROOT / "boundaries" / "in" / "in_ac_2008.parquet")
    return len(rows), repaired


def ingest_national_pc() -> tuple[int, int]:
    """Ingest all-India PC boundaries from DataMeet india_pc_2019_simplified.geojson."""
    gj = json.loads((RAW_DIR / "india_pc_2019_simplified.geojson").read_text(encoding="utf-8"))
    rows: list[dict[str, Any]] = []
    repaired = 0

    for idx, feat in enumerate(gj["features"]):
        props = feat["properties"]
        st_code = str(props.get("st_code", "")).strip() or "IN"
        st_name = str(props.get("st_name") or "").strip()
        seat_no = int(props.get("pc_no") or 0)
        name_en, res, aliases = clean_name_and_reservation(
            str(props.get("pc_name") or ""), props.get("pc_category")
        )
        geom, was_rep = normalise_polygon(shape(feat["geometry"]))
        if was_rep:
            repaired += 1

        entity_key = f"IN:{st_code}:pc:2008:{seat_no}:{idx}"
        rows.append(
            {
                "version_id": stable_uuid(f"{entity_key}:v1"),
                "entity_id": stable_uuid(entity_key),
                "state_code": st_name,
                "unit_type": "pc",
                "name_en": name_en,
                "name_local": props.get("pc_name_hi"),
                "aliases": aliases,
                "seat_no": seat_no,
                "reservation": res,
                "valid_from": date(2008, 5, 19),
                "valid_to": None,
                "is_draft": False,
                "method": "official_vector",
                "grade": "B",
                "source_id": "datameet-maps-in-pc-2019",
                "licence": "CC BY 4.0",
                "event_id": None,
                "official_codes": json.dumps(
                    {
                        "eci_st_code": props.get("st_code"),
                        "eci_pc_no": seat_no,
                        "eci_pc_id": props.get("pc_id"),
                        "wikidata_qid": props.get("wikidata_qid"),
                    }
                ),
                "geometry": to_wkb(geom),
            }
        )

    write_geoparquet(rows, ROOT / "boundaries" / "in" / "in_pc_2008.parquet")
    return len(rows), repaired


def ingest_national_districts(year: str, valid_from: date, valid_to: date | None) -> tuple[int, int]:
    """Ingest all-India Census 2001 or 2011 district boundaries."""
    sf = shapefile.Reader(str(RAW_DIR / f"{year}_Dist.shp"))
    rows: list[dict[str, Any]] = []
    repaired = 0

    for idx, sr in enumerate(sf.iterShapeRecords()):
        rec = sr.record.as_dict()
        st_name = str(rec.get("ST_NM") or "").strip()
        dt_code = str(rec.get("DT_CEN_CD", "")).strip().zfill(2)
        dist_name = str(rec.get("DISTRICT") or "").strip()
        geom, was_rep = normalise_polygon(shape(sr.shape.__geo_interface__))
        if was_rep:
            repaired += 1

        entity_key = f"IN:{st_name.lower()}:district:{year}:{dt_code}:{idx}"
        rows.append(
            {
                "version_id": stable_uuid(f"{entity_key}:v1"),
                "entity_id": stable_uuid(entity_key),
                "state_code": st_name,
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
                "official_codes": json.dumps(
                    {
                        f"census_{year}_state": str(rec.get("ST_CEN_CD", "")).strip(),
                        f"census_{year}_district": dt_code,
                        "censuscode": rec.get("censuscode"),
                    }
                ),
                "geometry": to_wkb(geom),
            }
        )

    write_geoparquet(rows, ROOT / "boundaries" / "in" / f"in_district_{year}.parquet")
    return len(rows), repaired


def main() -> None:
    ensure_raw_files()
    ac_n, ac_r = ingest_national_ac()
    print(f"Wrote IN AC 2008: {ac_n} features ({ac_r} repaired)")
    pc_n, pc_r = ingest_national_pc()
    print(f"Wrote IN PC 2008: {pc_n} features ({pc_r} repaired)")
    d01_n, d01_r = ingest_national_districts("2001", date(2001, 3, 1), date(2011, 3, 1))
    print(f"Wrote IN District 2001: {d01_n} features ({d01_r} repaired)")
    d11_n, d11_r = ingest_national_districts("2011", date(2011, 3, 1), None)
    print(f"Wrote IN District 2011: {d11_n} features ({d11_r} repaired)")


if __name__ == "__main__":
    main()
