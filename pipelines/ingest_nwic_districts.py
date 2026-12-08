"""Ingest Survey of India district boundaries from the National Water Data Portal.

The archive's districts stop at the 2011 census: 641 units, filed under the
state structure of fifteen years ago. India has created districts steadily
since, and nothing in the register reflects that. This layer does: 733
districts across all 36 states and union territories, from the same portal,
the same producing agency and the same licence as the village boundaries
already ingested, so the hard question -- may this be redistributed -- was
settled when that layer was.

What it is not
--------------
It is not a census layer and must never be read as one. The 2001 and 2011
layers carry census district codes and can be joined to census tables; this
one carries LGD codes and cannot. It is also not dated: the portal publishes
no vintage, so valid_from is bounded by evidence from the file itself rather
than stated as fact, and the layer stays grade C until a vintage is
established.

Run it against the archive as downloaded:
    python -m pipelines.ingest_nwic_districts --archive PATH_TO.zip
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import uuid
import zipfile
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from pipelines.crs import WGS84_PROJJSON
from pipelines.states import UnknownStateError, resolve_state

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "boundaries" / "in" / "in_district_soi.parquet"
REPORT = ROOT / "docs" / "nwic_district_ingest_report.json"

SOURCE_ID = "nwic-soi-district-boundaries"
LICENCE = "Government open data, attribution required (NWDP Copyright Policy)"
GRADE = "C"
METHOD = "official_vector"
LAYER_ID = "in-district-soi"

SOURCE_CRS = "EPSG:7755"
TARGET_CRS = "EPSG:4326"

# The portal publishes no vintage for this file either. These are districts
# whose creation date is known and whose presence or absence bounds it. They
# are checked rather than assumed, and the finding is written into the report
# instead of into a valid_from that would look like a fact.
VINTAGE_WITNESSES = {
    "Kamjong": ("MN", 2016),
    "Noney": ("MN", 2016),
    "Chengalpattu": ("TN", 2019),
    "Ranipet": ("TN", 2019),
    "Mayiladuthurai": ("TN", 2020),
    "Malerkotla": ("PB", 2021),
    "Anakapalli": ("AP", 2022),
    "Konaseema": ("AP", 2022),
    "Mauganj": ("MP", 2023),
}

# Stated, not published. The witnesses above bound the file to the window
# between Tamil Nadu's November 2019 districts, which are in it, and its March
# 2020 one, which is not; this date sits inside that window. It is a
# placeholder within measured bounds, not a published vintage, and the report
# carries the bounds so a reader can check the reasoning rather than trust it.
#
# A first draft of this pipeline guessed 2023 and the file's own contents
# disagreed, which is the whole reason the witnesses are checked at all.
VALID_FROM = date(2019, 12, 1)

_SLUG = re.compile(r"[^a-z0-9]+")
_KEY = re.compile(r"\s+")


RAW = ROOT / "data" / "raw" / "nwic"
# The same portal and the same CKAN shape as the village boundaries, declaring
# the same licence: other-open. Checked rather than assumed by inheritance.
CKAN_PACKAGE = "https://nwdp.nwic.gov.in/api/3/action/package_show?id=district-boundary"


class DistrictIngestError(RuntimeError):
    """Raised when the source does not look the way this ingest expects."""


def fetch(dest_dir: Path = RAW) -> Path:
    """Download the GeoJSON resource the portal lists, so a rebuild can run.

    A layer this size is not committed, so its manifest carries a rebuild
    command; a rebuild command that needs a file the operator must find for
    themselves is not a rebuild command.
    """
    import requests

    meta = requests.get(CKAN_PACKAGE, timeout=120).json()
    if not meta.get("success"):
        raise DistrictIngestError(f"portal did not return the package: {CKAN_PACKAGE}")
    resources = [
        r for r in meta["result"].get("resources", [])
        if str(r.get("format", "")).lower() == "geojson"
    ]
    if not resources:
        raise DistrictIngestError("the portal lists no GeoJSON resource for districts")
    url = resources[0]["url"]
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / "district_nwic_geojson.zip"
    with requests.get(url, stream=True, timeout=600) as response:
        response.raise_for_status()
        with dest.open("wb") as f:
            for chunk in response.iter_content(1 << 20):
                f.write(chunk)
    return dest


def slug(value: str) -> str:
    out = str(value or "").lower().replace("&", " and ")
    return _SLUG.sub("-", out).strip("-") or "unnamed"


def stable_uuid(key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"https://ipgc.in/id/{key}"))


def clean_props(props: dict[str, Any]) -> dict[str, Any]:
    return {_KEY.sub("", str(k)).strip().lower(): v for k, v in props.items()}


def text(value: Any) -> str | None:
    s = str(value or "").strip()
    return s or None


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_geojson(archive: Path) -> dict[str, Any]:
    with zipfile.ZipFile(archive) as z:
        names = [n for n in z.namelist() if n.lower().endswith((".geojson", ".json"))]
        if len(names) != 1:
            raise DistrictIngestError(
                f"expected one GeoJSON in {archive.name}, found {names}"
            )
        with z.open(names[0]) as f:
            data = json.load(f)
    crs = json.dumps(data.get("crs") or {})
    if "7755" not in crs:
        raise DistrictIngestError(
            f"expected EPSG:7755, found {crs!r}; reprojecting on a guess would "
            f"put every district in the wrong place"
        )
    return data


def build_rows(features: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    import pyproj
    from shapely import to_wkb, transform
    from shapely.geometry import shape
    from shapely.validation import make_valid

    transformer = pyproj.Transformer.from_crs(SOURCE_CRS, TARGET_CRS, always_xy=True)

    def to_wgs84(geom: Any) -> Any:
        return transform(
            geom, lambda c: list(zip(*transformer.transform(c[:, 0], c[:, 1])))
        )

    rows: list[dict[str, Any]] = []
    keys: list[str] = []
    repaired = 0
    unresolved: dict[str, int] = {}
    per_state: dict[str, int] = {}

    for feature in features:
        props = clean_props(feature["properties"])
        name = text(props.get("district")) or "(unnamed)"
        # The registry is the authority on what a state is called and which
        # code it carries. The file writes TS for Telangana where this archive
        # writes TG, so the full name is resolved rather than the abbreviation
        # trusted.
        state_name = text(props.get("state_name")) or text(props.get("state")) or ""
        try:
            resolved = resolve_state(state_name, on_date=VALID_FROM)
            state_code = resolved.state_code
        except UnknownStateError:
            unresolved[state_name] = unresolved.get(state_name, 0) + 1
            continue

        geom = shape(feature["geometry"])
        if not geom.is_valid:
            geom = make_valid(geom)
            repaired += 1
        geom = to_wgs84(geom)

        dtcode = text(props.get("dtcode"))
        codes = {
            # LGD, not census. The 2001 and 2011 layers carry census codes and
            # these do not join to them; saying so here is cheaper than a
            # reader discovering it through a silent mismatch.
            "lgd_district_code": dtcode,
            "lgd_state_code": text(props.get("stcode")),
            "code_scheme": "lgd_unverified",
            "upstream_state_abbr": text(props.get("state")),
            "upstream_state_name": state_name,
            "src_agency": text(props.get("src_agency")),
            "dataset_name": text(props.get("ds_name")),
            "upstream_crs": SOURCE_CRS,
        }
        per_state[state_code] = per_state.get(state_code, 0) + 1
        rows.append(
            {
                "version_id": None, "entity_id": None,
                "state_code": state_code, "unit_type": "district",
                "name_en": name, "name_local": None, "aliases": [],
                "seat_no": None, "reservation": "NA",
                "valid_from": VALID_FROM, "valid_to": None, "is_draft": False,
                "method": METHOD, "grade": GRADE,
                "source_id": SOURCE_ID, "licence": LICENCE, "event_id": None,
                "official_codes": codes, "geometry": to_wkb(geom),
            }
        )
        keys.append(
            f"{state_code}:district:lgd:{dtcode}" if dtcode
            else f"{state_code}:district:name:{slug(name)}"
        )

    seen: dict[str, int] = {}
    duplicates = 0
    for i, key in enumerate(keys):
        if key in seen:
            seen[key] += 1
            duplicates += 1
            keys[i] = f"{key}#dup{seen[key]}"
        else:
            seen[key] = 1

    for row, key in zip(rows, keys):
        row["version_id"] = stable_uuid(f"{key}:v1")
        row["entity_id"] = stable_uuid(key)
        row["official_codes"] = json.dumps(row["official_codes"], ensure_ascii=False)
    rows.sort(key=lambda r: (r["state_code"], r["name_en"]))

    report = {
        "districts": len(rows),
        "states": len(per_state),
        "per_state": dict(sorted(per_state.items())),
        "geometries_repaired": repaired,
        "duplicate_keys_disambiguated": duplicates,
        "with_lgd_district_code": sum(
            1 for r in rows if json.loads(r["official_codes"])["lgd_district_code"]
        ),
        "state_names_not_in_the_registry": unresolved,
    }
    return rows, report


def vintage_evidence(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Bound the file's date by districts whose creation year is known."""
    present = {(r["state_code"], r["name_en"].strip().lower()) for r in rows}
    found: dict[str, int] = {}
    absent: dict[str, int] = {}
    for name, (code, year) in VINTAGE_WITNESSES.items():
        if (code, name.lower()) in present:
            found[name] = year
        else:
            absent[name] = year
    latest_present = max(found.values()) if found else None
    earliest_absent = min(absent.values()) if absent else None
    return {
        "what_this_is": (
            "The portal publishes no vintage. These are districts whose year of "
            "creation is known; which are present and which are not bounds the "
            "file's date from both sides."
        ),
        "present": found,
        "absent": absent,
        "not_earlier_than": latest_present,
        "probably_not_later_than": earliest_absent,
        "valid_from_is_a_placeholder": (
            f"valid_from is stated as {VALID_FROM.isoformat()} and is NOT "
            f"published by the source. The layer stays grade {GRADE} until a "
            f"vintage is established with the agency."
        ),
    }


def write_layer(rows: list[dict[str, Any]], path: Path) -> None:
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
                "geometry_types": ["MultiPolygon"],
                "crs": WGS84_PROJJSON,
            }
        },
    }
    existing = table.schema.metadata or {}
    table = table.replace_schema_metadata(
        {**existing, b"geo": json.dumps(geo_meta).encode("utf-8")}
    )
    pq.write_table(table, path, compression="zstd")


def compare_with_2011(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """What this layer adds over the census layer the archive already holds."""
    census = ROOT / "boundaries" / "in" / "in_district_2011.parquet"
    if not census.exists():
        return {"note": "in-district-2011 not built here; no comparison made"}
    old = pq.read_table(census, columns=["state_code"]).to_pylist()
    old_counts: dict[str, int] = {}
    for row in old:
        old_counts[row["state_code"]] = old_counts.get(row["state_code"], 0) + 1
    new_counts: dict[str, int] = {}
    for row in rows:
        new_counts[row["state_code"]] = new_counts.get(row["state_code"], 0) + 1
    gained = {
        code: new_counts.get(code, 0) - old_counts.get(code, 0)
        for code in sorted(set(old_counts) | set(new_counts))
        if new_counts.get(code, 0) != old_counts.get(code, 0)
    }
    return {
        "what_this_compares": (
            "District counts per state against in-district-2011. A difference "
            "is a reorganisation, not an error, and the two layers are not "
            "joinable: one carries census codes and this one carries LGD."
        ),
        "districts_2011": len(old),
        "districts_here": len(rows),
        "net": len(rows) - len(old),
        "per_state_difference": gained,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--archive", help="district_nwic_geojson.zip, if already downloaded")
    ap.add_argument("--fetch", action="store_true",
                    help="download it from the portal first")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(argv)

    if args.fetch:
        archive = fetch()
    elif args.archive:
        archive = Path(args.archive)
    else:
        raise SystemExit("give --archive PATH or --fetch")
    if not archive.exists():
        raise SystemExit(f"no such archive: {archive}")

    data = read_geojson(archive)
    rows, report = build_rows(data["features"])
    if not rows:
        raise DistrictIngestError("no districts resolved; refusing to write a layer")

    out = Path(args.out)
    write_layer(rows, out)

    report.update(
        {
            "reference": "Survey of India district boundaries, from the National Water Data Portal",
            "generated_by": "pipelines/ingest_nwic_districts.py",
            "source_id": SOURCE_ID,
            "licence": LICENCE,
            "layer_id": LAYER_ID,
            "file": str(out.relative_to(ROOT)).replace("\\", "/"),
            "source_archive": archive.name,
            "source_sha256": sha256(archive),
            "size_mb": round(out.stat().st_size / 1e6, 2),
            "these_are_not_census_districts": (
                "Codes here are LGD. The 2001 and 2011 layers carry census "
                "codes. The two do not join, and a district of the same name "
                "in both may not have the same boundary."
            ),
            "vintage": vintage_evidence(rows),
            "against_the_2011_census_layer": compare_with_2011(rows),
        }
    )
    REPORT.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Wrote {out.relative_to(ROOT)} - {report['districts']} districts "
          f"across {report['states']} states ({report['size_mb']} MB)")
    print(f"  against the 2011 census layer: "
          f"{report['against_the_2011_census_layer'].get('net', 0):+d} districts")
    print(f"  vintage not earlier than {report['vintage']['not_earlier_than']}")
    if report["state_names_not_in_the_registry"]:
        print(f"  UNRESOLVED: {report['state_names_not_in_the_registry']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
