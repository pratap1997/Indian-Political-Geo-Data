"""Export master GeoParquet layers to GeoJSON and UTF-8 Shapefile derivatives."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
import shapefile
from shapely import from_wkb
from shapely.geometry import mapping

ROOT = Path(__file__).resolve().parent.parent
EXPORTS_DIR = ROOT / "data" / "exports"

WGS84_WKT = (
    'GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563]],'
    'PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433]]'
)


def _str(val: Any) -> str:
    return "" if val is None else str(val)


def export_layer(parquet_path: Path, out_dir: Path) -> tuple[Path, Path]:
    """Export one GeoParquet file to GeoJSON and Shapefile (with UTF-8 .cpg)."""
    table = pq.read_table(parquet_path)
    meta = table.schema.metadata or {}
    if b"geo" not in meta:
        raise ValueError(f"Skipping non-geo Parquet file: {parquet_path}")

    out_dir.mkdir(parents=True, exist_ok=True)
    stem = parquet_path.stem
    geojson_path = out_dir / f"{stem}.geojson"
    shp_path = out_dir / f"{stem}.shp"

    rows = table.to_pylist()
    features: list[dict[str, Any]] = []

    w = shapefile.Writer(str(shp_path), shapeType=shapefile.POLYGON, encoding="utf-8")
    w.field("version_id", "C", size=36)
    w.field("entity_id", "C", size=36)
    w.field("state_code", "C", size=4)
    w.field("unit_type", "C", size=12)
    w.field("name_en", "C", size=80)
    w.field("name_local", "C", size=80)
    w.field("seat_no", "N", size=6)
    w.field("reserv", "C", size=4)
    w.field("valid_from", "C", size=10)
    w.field("valid_to", "C", size=10)
    w.field("is_draft", "L", size=1)
    w.field("grade", "C", size=1)
    w.field("source_id", "C", size=40)
    w.field("licence", "C", size=32)

    for row in rows:
        geom = from_wkb(row["geometry"])
        geo_iface = mapping(geom)
        props = {
            "version_id": row["version_id"],
            "entity_id": row["entity_id"],
            "state_code": row["state_code"],
            "unit_type": row["unit_type"],
            "name_en": row["name_en"],
            "name_local": row["name_local"],
            "aliases": row["aliases"],
            "seat_no": row["seat_no"],
            "reservation": row["reservation"],
            "valid_from": _str(row["valid_from"]),
            "valid_to": row["valid_to"].isoformat() if row["valid_to"] else None,
            "is_draft": row["is_draft"],
            "method": row["method"],
            "grade": row["grade"],
            "source_id": row["source_id"],
            "licence": row["licence"],
            "event_id": row["event_id"],
        }
        features.append({"type": "Feature", "properties": props, "geometry": geo_iface})

        w.shape(geo_iface)
        w.record(
            _str(row["version_id"]),
            _str(row["entity_id"]),
            _str(row["state_code"]),
            _str(row["unit_type"]),
            _str(row["name_en"])[:80],
            _str(row["name_local"])[:80],
            row["seat_no"] if row["seat_no"] is not None else 0,
            _str(row["reservation"]),
            _str(row["valid_from"]),
            _str(row["valid_to"]),
            bool(row["is_draft"]),
            _str(row["grade"]),
            _str(row["source_id"])[:40],
            _str(row["licence"])[:32],
        )

    w.close()
    (out_dir / f"{stem}.prj").write_text(WGS84_WKT, encoding="utf-8")
    (out_dir / f"{stem}.cpg").write_text("UTF-8", encoding="utf-8")

    fc = {"type": "FeatureCollection", "name": stem, "features": features}
    geojson_path.write_text(json.dumps(fc, ensure_ascii=False), encoding="utf-8")
    return geojson_path, shp_path


def main() -> None:
    count = 0
    for pq_path in sorted((ROOT / "boundaries").glob("*/*.parquet")):
        if "crosswalk" in pq_path.name:
            continue
        state_dir = pq_path.parent.name
        gj, shp = export_layer(pq_path, EXPORTS_DIR / state_dir)
        print(f"Exported {pq_path.name} -> {gj.relative_to(ROOT)}, {shp.relative_to(ROOT)}")
        count += 1
    print(f"Exported {count} layer(s) to GeoJSON + UTF-8 Shapefile.")


if __name__ == "__main__":
    main()
