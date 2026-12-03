"""Ingest polling station points, match to AC polygons, and report unmatched stations."""

from __future__ import annotations

import csv
import uuid
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
from shapely import STRtree, from_wkb, to_wkb
from shapely.geometry import Point

ROOT = Path(__file__).resolve().parent.parent

# Guardrail: reject CSVs containing personal elector fields
FORBIDDEN_PII_COLUMNS = {"elector_name", "voter_name", "age", "gender", "father_name", "house_no", "epic_no"}


def match_stations_to_ac(
    stations: list[dict[str, Any]],
    ac_parquet_path: Path,
    source_id: str,
    reference_date: date,
    grade: str = "B",
    method: str = "official_vector",
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Spatially join station points to AC polygons. Returns (matched_rows, unmatched_rows)."""
    ac_table = pq.read_table(ac_parquet_path, columns=["version_id", "name_en", "geometry"])
    ac_vids = ac_table["version_id"].to_pylist()
    ac_geoms = [from_wkb(w) for w in ac_table["geometry"].to_pylist()]
    tree = STRtree(ac_geoms)

    matched: list[dict[str, Any]] = []
    unmatched: list[dict[str, Any]] = []

    for st in stations:
        pt = Point(float(st["lon"]), float(st["lat"]))
        ac_vid = None
        for idx in tree.query(pt):
            if ac_geoms[int(idx)].covers(pt):
                ac_vid = ac_vids[int(idx)]
                break

        if ac_vid is None:
            unmatched.append(st)
            continue

        sid = str(
            uuid.uuid5(
                uuid.NAMESPACE_URL,
                f"https://ipgc.in/ps/{ac_vid}/{st['station_no']}/{reference_date.isoformat()}",
            )
        )
        matched.append(
            {
                "station_id": sid,
                "ac_version_id": ac_vid,
                "station_no": str(st["station_no"]),
                "station_name": str(st["station_name"]),
                "point": to_wkb(pt),
                "reference_date": reference_date,
                "method": method,
                "grade": grade,
                "source_id": source_id,
            }
        )

    return matched, unmatched


def ingest_polling_csv(
    csv_path: Path,
    ac_parquet_path: Path,
    out_parquet_path: Path,
    source_id: str,
    reference_date: date,
) -> tuple[int, int]:
    """Read a polling station CSV, enforce PII guardrails, match to ACs, and write GeoParquet."""
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        cols = {c.strip().lower() for c in (reader.fieldnames or [])}
        pii_found = cols & FORBIDDEN_PII_COLUMNS
        if pii_found:
            raise ValueError(f"Refusing to ingest CSV with forbidden PII columns: {sorted(pii_found)}")
        stations = list(reader)

    matched, unmatched = match_stations_to_ac(stations, ac_parquet_path, source_id, reference_date)

    out_parquet_path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.table(
        {
            "station_id": pa.array([r["station_id"] for r in matched], type=pa.string()),
            "ac_version_id": pa.array([r["ac_version_id"] for r in matched], type=pa.string()),
            "station_no": pa.array([r["station_no"] for r in matched], type=pa.string()),
            "station_name": pa.array([r["station_name"] for r in matched], type=pa.string()),
            "point": pa.array([r["point"] for r in matched], type=pa.binary()),
            "reference_date": pa.array([r["reference_date"] for r in matched], type=pa.date32()),
            "method": pa.array([r["method"] for r in matched], type=pa.string()),
            "grade": pa.array([r["grade"] for r in matched], type=pa.string()),
            "source_id": pa.array([r["source_id"] for r in matched], type=pa.string()),
        }
    )
    pq.write_table(table, out_parquet_path, compression="zstd")
    return len(matched), len(unmatched)
