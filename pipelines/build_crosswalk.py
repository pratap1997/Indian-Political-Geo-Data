"""Build area-weighted crosswalks between IPGC GeoParquet layers using India Albers Equal Area."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pyproj
from shapely import STRtree, from_wkb, transform

ROOT = Path(__file__).resolve().parent.parent
INDIA_AEA = "+proj=aea +lat_1=12 +lat_2=28 +lat_0=20 +lon_0=80 +datum=WGS84 +units=m +no_defs"
TRANSFORMER = pyproj.Transformer.from_crs("EPSG:4326", INDIA_AEA, always_xy=True)


def project_aea(geom: Any) -> Any:
    """Project a WGS 84 Shapely geometry to India Albers Equal Area."""
    return transform(geom, lambda coords: list(zip(*TRANSFORMER.transform(coords[:, 0], coords[:, 1]))))


def load_layer(path: Path) -> list[dict[str, Any]]:
    """Load version_id, name_en, source_id, and projected AEA geometry."""
    table = pq.read_table(path, columns=["version_id", "name_en", "source_id", "geometry"])
    rows: list[dict[str, Any]] = []
    for vid, name, sid, wkb in zip(
        table["version_id"].to_pylist(),
        table["name_en"].to_pylist(),
        table["source_id"].to_pylist(),
        table["geometry"].to_pylist(),
    ):
        geom = project_aea(from_wkb(wkb))
        rows.append({"version_id": vid, "name_en": name, "source_id": sid, "geom": geom})
    return rows


def build_crosswalk(
    from_path: Path,
    to_path: Path,
    out_path: Path,
    min_share: float = 0.01,
) -> int:
    """Compute area_share crosswalk from `from_path` units to `to_path` units."""
    src_rows = load_layer(from_path)
    dst_rows = load_layer(to_path)
    dst_tree = STRtree([r["geom"] for r in dst_rows])

    links: list[dict[str, Any]] = []
    for s in src_rows:
        s_area = s["geom"].area
        if s_area <= 0:
            continue
        for idx in dst_tree.query(s["geom"]):
            d = dst_rows[int(idx)]
            inter_area = s["geom"].intersection(d["geom"]).area
            share = round(inter_area / s_area, 6)
            if share < min_share:
                continue
            cid = str(
                uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    f"https://ipgc.in/cw/{s['version_id']}/{d['version_id']}",
                )
            )
            links.append(
                {
                    "crosswalk_id": cid,
                    "from_version": s["version_id"],
                    "from_name": s["name_en"],
                    "to_version": d["version_id"],
                    "to_name": d["name_en"],
                    "area_share": min(share, 1.0),
                    "population_share": None,
                    "method": "area_weighted",
                    "source_id": s["source_id"],
                }
            )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.table(
        {
            "crosswalk_id": pa.array([r["crosswalk_id"] for r in links], type=pa.string()),
            "from_version": pa.array([r["from_version"] for r in links], type=pa.string()),
            "from_name": pa.array([r["from_name"] for r in links], type=pa.string()),
            "to_version": pa.array([r["to_version"] for r in links], type=pa.string()),
            "to_name": pa.array([r["to_name"] for r in links], type=pa.string()),
            "area_share": pa.array([r["area_share"] for r in links], type=pa.float64()),
            "population_share": pa.array([r["population_share"] for r in links], type=pa.float64()),
            "method": pa.array([r["method"] for r in links], type=pa.string()),
            "source_id": pa.array([r["source_id"] for r in links], type=pa.string()),
        }
    )
    pq.write_table(table, out_path, compression="zstd")
    return len(links)


def main() -> None:
    jobs = [
        (
            ROOT / "boundaries" / "up" / "up_district_2001.parquet",
            ROOT / "boundaries" / "up" / "up_district_2011.parquet",
            ROOT / "boundaries" / "up" / "up_crosswalk_dist_2001_2011.parquet",
        ),
        (
            ROOT / "boundaries" / "up" / "up_ac_2008.parquet",
            ROOT / "boundaries" / "up" / "up_district_2011.parquet",
            ROOT / "boundaries" / "up" / "up_crosswalk_ac_2008_dist_2011.parquet",
        ),
        (
            ROOT / "boundaries" / "uk" / "uk_ac_2008.parquet",
            ROOT / "boundaries" / "uk" / "uk_district_2011.parquet",
            ROOT / "boundaries" / "uk" / "uk_crosswalk_ac_2008_dist_2011.parquet",
        ),
    ]
    for src, dst, out in jobs:
        n = build_crosswalk(src, dst, out)
        print(f"Wrote {out.relative_to(ROOT)}: {n} crosswalk links")


if __name__ == "__main__":
    main()
