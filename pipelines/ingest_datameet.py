"""Ingest and normalise DataMeet 2008 AC and PC boundaries for UP and Uttarakhand."""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import requests
import shapefile
from shapely import make_valid, to_wkb
from shapely.errors import GEOSException
from shapely.geometry import GeometryCollection, MultiPolygon, Polygon, shape

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw" / "datameet"

DATAMEET_FILES = {
    "India_AC.shp": "https://raw.githubusercontent.com/datameet/maps/master/assembly-constituencies/India_AC.shp",
    "India_AC.dbf": "https://raw.githubusercontent.com/datameet/maps/master/assembly-constituencies/India_AC.dbf",
    "India_AC.shx": "https://raw.githubusercontent.com/datameet/maps/master/assembly-constituencies/India_AC.shx",
    "India_AC.prj": "https://raw.githubusercontent.com/datameet/maps/master/assembly-constituencies/India_AC.prj",
    "india_pc_2019_simplified.geojson": "https://raw.githubusercontent.com/datameet/maps/master/parliamentary-constituencies/india_pc_2019_simplified.geojson",
    "2001_Dist.shp": "https://raw.githubusercontent.com/datameet/maps/master/Districts/Census_2001/2001_Dist.shp",
    "2001_Dist.dbf": "https://raw.githubusercontent.com/datameet/maps/master/Districts/Census_2001/2001_Dist.dbf",
    "2001_Dist.shx": "https://raw.githubusercontent.com/datameet/maps/master/Districts/Census_2001/2001_Dist.shx",
    "2001_Dist.prj": "https://raw.githubusercontent.com/datameet/maps/master/Districts/Census_2001/2001_Dist.prj",
    "2011_Dist.shp": "https://raw.githubusercontent.com/datameet/maps/master/Districts/Census_2011/2011_Dist.shp",
    "2011_Dist.dbf": "https://raw.githubusercontent.com/datameet/maps/master/Districts/Census_2011/2011_Dist.dbf",
    "2011_Dist.shx": "https://raw.githubusercontent.com/datameet/maps/master/Districts/Census_2011/2011_Dist.shx",
    "2011_Dist.prj": "https://raw.githubusercontent.com/datameet/maps/master/Districts/Census_2011/2011_Dist.prj",
}

WGS84_PROJJSON = {
    "$schema": "https://proj.org/schemas/v0.7/projjson.schema.json",
    "type": "GeographicCRS",
    "name": "WGS 84",
    "datum": {
        "type": "GeodeticReferenceFrame",
        "name": "World Geodetic System 1984",
        "ellipsoid": {
            "name": "WGS 84",
            "semi_major_axis": 6378137,
            "inverse_flattening": 298.257223563,
        },
    },
    "coordinate_system": {
        "subtype": "ellipsoidal",
        "axis": [
            {"name": "Geodetic latitude", "abbreviation": "Lat", "direction": "north", "unit": "degree"},
            {"name": "Geodetic longitude", "abbreviation": "Lon", "direction": "east", "unit": "degree"},
        ],
    },
    "id": {"authority": "EPSG", "code": 4326},
}

RES_PATTERN = re.compile(r"\s*\((SC|ST)\)\s*$", re.IGNORECASE)


def ensure_raw_files() -> dict[str, str]:
    """Download DataMeet raw files if absent and return SHA-256 checksums."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    checksums: dict[str, str] = {}
    for name, url in DATAMEET_FILES.items():
        dest = RAW_DIR / name
        if not dest.exists():
            resp = requests.get(url, timeout=60)
            resp.raise_for_status()
            dest.write_bytes(resp.content)
        checksums[name] = hashlib.sha256(dest.read_bytes()).hexdigest()
    return checksums


def stable_uuid(key: str) -> str:
    """Return a deterministic, meaningless UUIDv5 string for a logical key."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"https://ipgc.in/id/{key}"))


def clean_name_and_reservation(raw_name: str, explicit_res: str | None = None) -> tuple[str, str, list[str]]:
    """Extract clean English name, reservation (GEN/SC/ST), and aliases."""
    name = raw_name.strip()
    aliases: list[str] = []
    match = RES_PATTERN.search(name)
    res = (explicit_res or "GEN").strip().upper()
    if res not in ("GEN", "SC", "ST", "NA"):
        res = "GEN"
    if match:
        res = match.group(1).upper()
        cleaned = RES_PATTERN.sub("", name).strip()
        if cleaned != name:
            aliases.append(name)
        name = cleaned
    return name, res, aliases


def normalise_polygon(geom: Any) -> tuple[MultiPolygon, bool]:
    """Repair invalid geometry if needed and coerce to MultiPolygon."""
    repaired = False
    if not geom.is_valid:
        try:
            geom = make_valid(geom, method="structure", keep_collapsed=False)
        except GEOSException:
            geom = geom.buffer(0)
        repaired = True
    if isinstance(geom, Polygon):
        return MultiPolygon([geom]), repaired
    if isinstance(geom, MultiPolygon):
        return geom, repaired
    if isinstance(geom, GeometryCollection):
        polys: list[Polygon] = []
        for part in geom.geoms:
            if isinstance(part, Polygon):
                polys.append(part)
            elif isinstance(part, MultiPolygon):
                polys.extend(part.geoms)
        if polys:
            return MultiPolygon(polys), repaired
    raise ValueError(f"Unsupported geometry type after repair: {geom.geom_type}")


def write_geoparquet(rows: list[dict[str, Any]], out_path: Path) -> None:
    """Write normalised rows to a GeoParquet 1.1.0 file."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        raise ValueError(f"No rows to write for {out_path}")

    table = pa.table(
        {
            "version_id": pa.array([r["version_id"] for r in rows], type=pa.string()),
            "entity_id": pa.array([r["entity_id"] for r in rows], type=pa.string()),
            "state_code": pa.array([r["state_code"] for r in rows], type=pa.string()),
            "unit_type": pa.array([r["unit_type"] for r in rows], type=pa.string()),
            "name_en": pa.array([r["name_en"] for r in rows], type=pa.string()),
            "name_local": pa.array([r["name_local"] for r in rows], type=pa.string()),
            "aliases": pa.array([r["aliases"] for r in rows], type=pa.list_(pa.string())),
            "seat_no": pa.array([r["seat_no"] for r in rows], type=pa.int32()),
            "reservation": pa.array([r["reservation"] for r in rows], type=pa.string()),
            "valid_from": pa.array([r["valid_from"] for r in rows], type=pa.date32()),
            "valid_to": pa.array([r["valid_to"] for r in rows], type=pa.date32()),
            "is_draft": pa.array([r["is_draft"] for r in rows], type=pa.bool_()),
            "method": pa.array([r["method"] for r in rows], type=pa.string()),
            "grade": pa.array([r["grade"] for r in rows], type=pa.string()),
            "source_id": pa.array([r["source_id"] for r in rows], type=pa.string()),
            "licence": pa.array([r["licence"] for r in rows], type=pa.string()),
            "event_id": pa.array([r["event_id"] for r in rows], type=pa.string()),
            "official_codes": pa.array([r["official_codes"] for r in rows], type=pa.string()),
            "geometry": pa.array([r["geometry"] for r in rows], type=pa.binary()),
        }
    )

    geo_meta = {
        "version": "1.1.0",
        "primary_column": "geometry",
        "columns": {
            "geometry": {
                "encoding": "WKB",
                "geometry_types": ["MultiPolygon"],
                "crs": WGS84_PROJJSON,
            }
        },
    }
    existing_meta = table.schema.metadata or {}
    merged_meta = {**existing_meta, b"geo": json.dumps(geo_meta).encode("utf-8")}
    table = table.replace_schema_metadata(merged_meta)
    pq.write_table(table, out_path, compression="zstd")


def ingest_ac(state_filter: str, state_code: str, source_id: str, event_id: str) -> tuple[int, int]:
    """Ingest 2008 AC boundaries for one state from DataMeet India_AC.shp."""
    sf = shapefile.Reader(str(RAW_DIR / "India_AC.shp"))
    rows: list[dict[str, Any]] = []
    repaired_count = 0

    for sr in sf.iterShapeRecords():
        rec = sr.record.as_dict()
        if str(rec.get("ST_NAME", "")).strip().upper() != state_filter:
            continue
        seat_no = int(rec["AC_NO"])
        name_en, res, aliases = clean_name_and_reservation(str(rec["AC_NAME"]))
        geom, was_repaired = normalise_polygon(shape(sr.shape.__geo_interface__))
        if was_repaired:
            repaired_count += 1

        entity_key = f"{state_code}:ac:2008:{seat_no}"
        rows.append(
            {
                "version_id": stable_uuid(f"{entity_key}:v1"),
                "entity_id": stable_uuid(entity_key),
                "state_code": state_code,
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
                "source_id": source_id,
                "licence": "CC BY 4.0",
                "event_id": event_id,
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

    rows.sort(key=lambda r: r["seat_no"])
    out_path = ROOT / "boundaries" / state_code.lower() / f"{state_code.lower()}_ac_2008.parquet"
    write_geoparquet(rows, out_path)
    return len(rows), repaired_count


def ingest_pc(state_filter: str, state_code: str, source_id: str, event_id: str) -> tuple[int, int]:
    """Ingest 2008 PC boundaries for one state from DataMeet india_pc_2019_simplified.geojson."""
    gj = json.loads((RAW_DIR / "india_pc_2019_simplified.geojson").read_text(encoding="utf-8"))
    rows: list[dict[str, Any]] = []
    repaired_count = 0

    for feat in gj["features"]:
        props = feat["properties"]
        if str(props.get("st_name", "")).strip().upper() != state_filter:
            continue
        seat_no = int(props["pc_no"])
        name_en, res, aliases = clean_name_and_reservation(
            str(props["pc_name"]), props.get("pc_category")
        )
        geom, was_repaired = normalise_polygon(shape(feat["geometry"]))
        if was_repaired:
            repaired_count += 1

        entity_key = f"{state_code}:pc:2008:{seat_no}"
        rows.append(
            {
                "version_id": stable_uuid(f"{entity_key}:v1"),
                "entity_id": stable_uuid(entity_key),
                "state_code": state_code,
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
                "source_id": source_id,
                "licence": "CC BY 4.0",
                "event_id": event_id,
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

    rows.sort(key=lambda r: r["seat_no"])
    out_path = ROOT / "boundaries" / state_code.lower() / f"{state_code.lower()}_pc_2008.parquet"
    write_geoparquet(rows, out_path)
    return len(rows), repaired_count


def ingest_districts(
    year: str,
    state_filter: str,
    state_code: str,
    source_id: str,
    valid_from: date,
    valid_to: date | None,
) -> tuple[int, int]:
    """Ingest Census 2001 or 2011 district boundaries for one state."""
    sf = shapefile.Reader(str(RAW_DIR / f"{year}_Dist.shp"))
    rows: list[dict[str, Any]] = []
    repaired_count = 0

    for sr in sf.iterShapeRecords():
        rec = sr.record.as_dict()
        if str(rec.get("ST_NM", "")).strip().upper() != state_filter:
            continue
        dt_code = str(rec.get("DT_CEN_CD", "")).strip().zfill(2)
        dist_name = str(rec.get("DISTRICT", "")).strip()
        geom, was_repaired = normalise_polygon(shape(sr.shape.__geo_interface__))
        if was_repaired:
            repaired_count += 1

        entity_key = f"{state_code}:district:{year}:{dt_code}:{dist_name.lower()}"
        rows.append(
            {
                "version_id": stable_uuid(f"{entity_key}:v1"),
                "entity_id": stable_uuid(entity_key),
                "state_code": state_code,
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
                "source_id": source_id,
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

    rows.sort(key=lambda r: r["name_en"])
    out_path = ROOT / "boundaries" / state_code.lower() / f"{state_code.lower()}_district_{year}.parquet"
    write_geoparquet(rows, out_path)
    return len(rows), repaired_count


def main() -> None:
    checksums = ensure_raw_files()
    print("Raw checksums (SHA-256):")
    for k, v in checksums.items():
        print(f"  {k}: {v[:16]}...")

    targets = [
        ("AC", "UTTAR PRADESH", "UP", "datameet-maps-up-2008", "up-delimitation-2008"),
        ("PC", "UTTAR PRADESH", "UP", "datameet-maps-up-2008", "up-delimitation-2008"),
        ("AC", "UTTARKHAND", "UK", "datameet-maps-uk-2008", "uk-delimitation-2008"),
        ("PC", "UTTARAKHAND", "UK", "datameet-maps-uk-2008", "uk-delimitation-2008"),
    ]
    for kind, st_filter, st_code, src_id, evt_id in targets:
        if kind == "AC":
            count, rep = ingest_ac(st_filter, st_code, src_id, evt_id)
        else:
            count, rep = ingest_pc(st_filter, st_code, src_id, evt_id)
        print(f"Wrote {st_code} {kind} 2008: {count} features ({rep} geometries repaired)")

    district_targets = [
        ("2001", "UTTAR PRADESH", "UP", "datameet-districts-up-2001", date(2001, 3, 1), date(2011, 3, 1)),
        ("2011", "UTTAR PRADESH", "UP", "datameet-districts-up-2011", date(2011, 3, 1), None),
        ("2001", "UTTARAKHAND", "UK", "datameet-districts-uk-2001", date(2001, 3, 1), date(2011, 3, 1)),
        ("2011", "UTTARAKHAND", "UK", "datameet-districts-uk-2011", date(2011, 3, 1), None),
    ]
    for yr, st_filter, st_code, src_id, v_from, v_to in district_targets:
        count, rep = ingest_districts(yr, st_filter, st_code, src_id, v_from, v_to)
        print(f"Wrote {st_code} District {yr}: {count} features ({rep} geometries repaired)")


if __name__ == "__main__":
    main()
