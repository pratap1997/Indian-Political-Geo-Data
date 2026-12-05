"""Coordinate reference systems used by the archive.

This module holds constants and nothing else. It exists because the GeoParquet
CRS description used to live in `ingest_datameet`, which imports `requests` at
module level to download its source files. Any pipeline that needed the CRS
therefore pulled an HTTP client in with it, and CI - which installs only
pyyaml, pyarrow and shapely - failed to import those pipelines at all.

A constant that every writer needs should not depend on a network library, so
it lives here instead.
"""

from __future__ import annotations

from typing import Any

# The archive's master CRS. GeoParquet records the CRS as PROJJSON rather than
# an authority code, so the full description is written into every layer.
WGS84_PROJJSON: dict[str, Any] = {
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
            {
                "name": "Geodetic latitude",
                "abbreviation": "Lat",
                "direction": "north",
                "unit": "degree",
            },
            {
                "name": "Geodetic longitude",
                "abbreviation": "Lon",
                "direction": "east",
                "unit": "degree",
            },
        ],
    },
    "id": {"authority": "EPSG", "code": 4326},
}

# India Albers Equal Area, for area and crosswalk computation. Areas must never
# be measured in degrees.
INDIA_AEA = (
    "+proj=aea +lat_1=12 +lat_2=28 +lat_0=20 +lon_0=80 "
    "+datum=WGS84 +units=m +no_defs"
)


def geoparquet_metadata(
    geometry_types: list[str] | None = None, column: str = "geometry"
) -> dict[str, Any]:
    """The `geo` metadata block a GeoParquet layer must carry."""
    return {
        "version": "1.1.0",
        "primary_column": column,
        "columns": {
            column: {
                "encoding": "WKB",
                "geometry_types": geometry_types or ["MultiPolygon"],
                "crs": WGS84_PROJJSON,
            }
        },
    }
