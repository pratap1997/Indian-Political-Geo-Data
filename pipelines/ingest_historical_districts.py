"""Ingest historical district snapshots for 1941-1991, and district lineage.

Until now the archive's earliest geometry was the 2001 census districts, so it
could say what was here in 2001 but nothing about the four preceding decades.
The India State Stories project digitised the Administrative Atlas of India
(Census of India) into district boundaries for every census from 1941 to 2001,
and compiled a district evolution database of splits, carve-outs, new districts
and renamings from 1951 onward. ramSeraph republishes both. This pipeline turns
the six pre-2001 snapshots into layers, and the evolution tables into the
change_event and lineage records the schema has always declared and never held.

Three things about this source have to be stated plainly, because a reader who
assumes otherwise will be misled.

LICENCE. The republishing repository states CC0-1.0. The upstream project does
not: its terms grant no redistribution right, require that "any use of the
data, materials, or resources from this website should be properly acknowledged
and credited", and ask users to "respect copyright and intellectual property
rights". A mirror cannot widen a licence it was not given, so this source is
registered as restricted_or_unclear and not redistributable, and every table
built here is rebuilt on demand rather than committed. Nothing in this module's
output belongs in git until the upstream terms are settled in writing.

ACCURACY. The producer's own disclaimer says the maps "are for representative
purposes and may not achieve high spatial accuracy. Please use them with
caution." Grade C, method georeferenced_map, and no claim beyond that.

EXTENT. The geometry is clipped to the present-day territory of the Indian
union, while keeping the historical name. In 1941 this is severe: Sylhet
district appears as the 0.10 square degrees that became Karimganj rather than
the district that ran west to Habiganj, and Gurdaspur loses Shakargarh tehsil.
The names are 1941's; the outlines are only the parts of them India kept. Any
area or population figure derived from these shapes is a figure for the Indian
remnant of a district, not for the district.

State codes are assigned geometrically - each historical district takes the
modern state it overlaps most, computed against the 2011 district layer - not
by name. Hyderabad State, PEPSU and Madhya Bharat have no modern code, and a
1941 Bombay district can be in either Maharashtra, Gujarat or Karnataka today.
The historical attribution is kept verbatim in official_codes.state_name_en;
state_code answers "where is this now", which is the question a reader asks.
"""

from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import re
import sys
import uuid
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
from shapely import from_wkb, to_wkb
from shapely.errors import GEOSException
from shapely.geometry import GeometryCollection, MultiPolygon, Polygon
from shapely.ops import unary_union
from shapely import STRtree, make_valid

from pipelines.crs import WGS84_PROJJSON

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw" / "ramseraph_historical"
OUT_DIR = ROOT / "boundaries" / "in"
LINEAGE_DIR = ROOT / "lineage"
RELEASE = (
    "https://github.com/ramSeraph/indian_admin_boundaries/releases/download/historical"
)

SOURCE_ID = "ramseraph-historical-districts"
LICENCE = "No redistribution right granted upstream; attribution required for use"
GRADE = "C"
METHOD = "georeferenced_map"

# Snapshots this pipeline builds. 2001 is deliberately absent as a layer: the
# archive already holds in-district-2001 from DataMeet, which is an official
# vector at grade B, and two layers for one date and one unit type would make
# "what was here on 1 March 2001" ambiguous. The 2001 snapshot is downloaded
# anyway and used to check this source against that one - see cross_check().
YEARS = (1941, 1951, 1961, 1971, 1981, 1991)
CHECK_YEAR = 2001

# The Indian census reference date is sunrise on 1 March of the census year, so
# a snapshot is the administrative structure as at that moment, and each runs
# until the next census. 1991's valid_to meets in-district-2001's valid_from.
SNAPSHOT_DAY = (3, 1)

# The column holding the historical parent unit differs by snapshot. In 1941
# there were no states: there were British provinces, princely agencies and
# individual princely states, which is what "Admin Divi" holds.
PARENT_COLUMN = {
    1941: "Admin Divi",
    1951: "State",
    1961: "State",
    1971: "State",
    1981: "State",
    1991: "State",
    2001: "State",
}
NAME_COLUMN = {1941: "Districts"}

# The evolution tables, and how each maps onto the schema's event vocabulary.
# A carve-out and a new district are both one unit becoming two or more, which
# the vocabulary calls a split; a renaming is a rename.
EVENT_FILES = (
    ("District_splits_and_carveouts_1951_to_2024.csv", "split", "District-Before", "District-After"),
    ("New_districts_created_1951_to_2024.csv", "split", "Old districts", "New District"),
    ("District_name_changes_1951_to_2021.csv", "rename", "Old Name", "New Name"),
)
TIMESERIES = "District_Timeseries_1951-2024.csv"

# Years the time series carries a column for. Lineage can only be drawn between
# two of these when the archive holds geometry for both, which is why 1941 has
# no lineage at all: the series starts at 1951.
SERIES_YEARS = (1951, 1961, 1971, 1981, 1991, 2001, 2011, 2024)

ASSET_NAMES = [f"India-State-Districts-{y}.parquet" for y in (*YEARS, CHECK_YEAR)] + [
    name for name, _, _, _ in EVENT_FILES
] + [TIMESERIES]


class HistoricalIngestError(RuntimeError):
    """Raised when an input is missing or fails a check."""


def stable_uuid(key: str) -> str:
    """Return a deterministic, meaningless UUIDv5 string for a logical key."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"https://ipgc.in/id/{key}"))


def fold(value: Any) -> str:
    """Reduce a name to letters and digits for comparison across sources."""
    return re.sub(r"[^a-z0-9]", "", str(value or "").lower())


def fetch(force: bool = False) -> dict[str, str]:
    """Download the release assets if absent and return their checksums."""
    import requests

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    checksums: dict[str, str] = {}
    for name in ASSET_NAMES:
        dest = RAW_DIR / name
        if force or not dest.exists():
            resp = requests.get(f"{RELEASE}/{name}", timeout=120)
            resp.raise_for_status()
            dest.write_bytes(resp.content)
        checksums[name] = hashlib.sha256(dest.read_bytes()).hexdigest()
    return checksums


def require(name: str) -> Path:
    path = RAW_DIR / name
    if not path.exists():
        raise HistoricalIngestError(
            f"missing {path.relative_to(ROOT)} - run with --fetch to download it"
        )
    return path


def normalise_polygon(geom: Any) -> tuple[MultiPolygon, bool]:
    """Repair invalid geometry if needed and coerce to MultiPolygon."""
    repaired = False
    if not geom.is_valid:
        try:
            geom = make_valid(geom, method="structure", keep_collapsed=False)
        except (GEOSException, TypeError):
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
    raise ValueError(f"unsupported geometry after repair: {geom.geom_type}")


def modern_states() -> tuple[STRtree, list[str], list[Any]]:
    """Dissolve the 2011 district layer into one polygon per modern state."""
    path = OUT_DIR / "in_district_2011.parquet"
    if not path.exists():
        raise HistoricalIngestError(
            f"{path.relative_to(ROOT)} is needed to place historical districts "
            f"in modern states; build or restore it first"
        )
    rows = pq.read_table(path, columns=["state_code", "geometry"]).to_pylist()
    by_state: dict[str, list[Any]] = collections.defaultdict(list)
    for r in rows:
        by_state[r["state_code"]].append(from_wkb(r["geometry"]))
    codes = sorted(by_state)
    polys = [unary_union(by_state[c]) for c in codes]
    return STRtree(polys), codes, polys


def assign_state(
    geom: Any,
    tree: STRtree,
    codes: list[str],
    polys: list[Any],
    parent_name: str | None = None,
) -> tuple[str, float]:
    """Return the modern state a historical district mostly lies in.

    The share returned is how much of the district the winning state covers. It
    is reported rather than hidden: a district straddling a modern border, or
    one whose Indian remnant is a sliver, shows a low share, and that is a fact
    about the record worth keeping. Bidar comes out at 0.39 because the
    Hyderabad State district really is divided between three modern states, and
    1941 Sylhet at 0.25 because only its Karimganj end is in India at all.

    Where there is no overlap to measure, the historical name is tried before
    geometry. Small islands are the case that matters: an Andaman island drawn
    3 km from where the official vector puts it overlaps nothing, and the
    nearest mainland state to it is Tamil Nadu, so geometry alone filed two
    1961 Andaman records under TN. The source names the parent as "Andaman and
    Nicobar Islands"; that name is better evidence than proximity.
    """
    hits = tree.query(geom)
    best_code, best_area = None, 0.0
    total = geom.area or 1.0
    for i in hits:
        try:
            area = geom.intersection(polys[int(i)]).area
        except GEOSException:
            continue
        if area > best_area:
            best_area, best_code = area, codes[int(i)]
    if best_code is not None:
        return best_code, best_area / total

    if parent_name:
        from pipelines.states import UnknownStateError, resolve_state

        try:
            return resolve_state(parent_name).state_code, 0.0
        except (UnknownStateError, KeyError, ValueError):
            pass

    # Offshore and unnamed: fall back to the nearest state rather than
    # dropping the record silently.
    nearest = tree.nearest(geom)
    if nearest is None:
        raise HistoricalIngestError("no modern state found for a district")
    return codes[int(nearest)], 0.0


def write_geoparquet(rows: list[dict[str, Any]], out_path: Path) -> None:
    """Write normalised rows to a GeoParquet 1.1.0 file."""
    if not rows:
        raise HistoricalIngestError(f"no rows to write for {out_path}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.table(
        {
            "version_id": pa.array([r["version_id"] for r in rows], pa.string()),
            "entity_id": pa.array([r["entity_id"] for r in rows], pa.string()),
            "state_code": pa.array([r["state_code"] for r in rows], pa.string()),
            "unit_type": pa.array([r["unit_type"] for r in rows], pa.string()),
            "name_en": pa.array([r["name_en"] for r in rows], pa.string()),
            "name_local": pa.array([r["name_local"] for r in rows], pa.string()),
            "aliases": pa.array([r["aliases"] for r in rows], pa.list_(pa.string())),
            "seat_no": pa.array([r["seat_no"] for r in rows], pa.int32()),
            "reservation": pa.array([r["reservation"] for r in rows], pa.string()),
            "valid_from": pa.array([r["valid_from"] for r in rows], pa.date32()),
            "valid_to": pa.array([r["valid_to"] for r in rows], pa.date32()),
            "is_draft": pa.array([r["is_draft"] for r in rows], pa.bool_()),
            "method": pa.array([r["method"] for r in rows], pa.string()),
            "grade": pa.array([r["grade"] for r in rows], pa.string()),
            "source_id": pa.array([r["source_id"] for r in rows], pa.string()),
            "licence": pa.array([r["licence"] for r in rows], pa.string()),
            "event_id": pa.array([r["event_id"] for r in rows], pa.string()),
            "official_codes": pa.array([r["official_codes"] for r in rows], pa.string()),
            "geometry": pa.array([r["geometry"] for r in rows], pa.binary()),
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
    table = table.replace_schema_metadata(
        {**(table.schema.metadata or {}), b"geo": json.dumps(geo_meta).encode("utf-8")}
    )
    pq.write_table(table, out_path, compression="zstd")


def snapshot_rows(year: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Read one snapshot and return (district rows, unassigned-area rows).

    Every snapshot but 1941 and 1971 carries polygons with no district name:
    15 in 1951, 19 in 1961, 1 in 1981, 12 in 1991. They are not errors and not
    districts - they are the Rann of Kutch, uninhabited tracts, and slivers the
    atlas left unlabelled. Dropping them would silently shrink the country, and
    keeping them among the districts would put nameless rows in a layer whose
    row count is supposed to be a district count. They go to a companion
    unassigned_area layer instead, which is what the archive already does for
    the parts of the 2008 assembly map no seat covers.
    """
    tree, codes, polys = modern_states()
    parent_col = PARENT_COLUMN[year]
    name_col = NAME_COLUMN.get(year, "District")
    path = require(f"India-State-Districts-{year}.parquet")
    table = pq.read_table(path)
    extra = [c for c in table.column_names if c not in (parent_col, name_col, "geometry", "bbox")]
    rows_in = table.to_pylist()

    valid_from = date(year, *SNAPSHOT_DAY)
    nxt = next((y for y in (*YEARS, CHECK_YEAR) if y > year), CHECK_YEAR)
    valid_to = date(nxt, *SNAPSHOT_DAY)

    rows: list[dict[str, Any]] = []
    spare: list[dict[str, Any]] = []
    repaired = 0
    seen: collections.Counter = collections.Counter()
    for position, rec in enumerate(rows_in):
        name = str(rec.get(name_col) or "").strip()
        parent = str(rec.get(parent_col) or "").strip()
        unnamed = not name
        if unnamed:
            name = f"Unnamed area {len(spare) + 1} ({year})"
        geom, was_repaired = normalise_polygon(from_wkb(rec["geometry"]))
        repaired += was_repaired
        state_code, share = assign_state(geom, tree, codes, polys, parent)

        # Two districts of the same name under different historical parents do
        # occur, so the key includes the parent and an occurrence number.
        if unnamed:
            # No name to key on, so the key is the record's position in the
            # published file, which is stable for a given source checksum.
            entity_key = f"IN:unassigned:{year}:{position}"
        else:
            base = f"IN:district:{year}:{fold(parent)}:{fold(name)}"
            seen[base] += 1
            entity_key = base if seen[base] == 1 else f"{base}#{seen[base]}"

        (spare if unnamed else rows).append(
            {
                "version_id": stable_uuid(f"{entity_key}:v1"),
                "entity_id": stable_uuid(entity_key),
                "state_code": state_code,
                "unit_type": "unassigned_area" if unnamed else "district",
                "name_en": name,
                "name_local": None,
                "aliases": [],
                "seat_no": None,
                "reservation": "NA",
                "valid_from": valid_from,
                "valid_to": valid_to,
                "is_draft": False,
                "method": METHOD,
                "grade": GRADE,
                "source_id": SOURCE_ID,
                "licence": LICENCE,
                "event_id": None,
                "official_codes": json.dumps(
                    {
                        "state_name_en": parent or None,
                        "unnamed_in_source": unnamed,
                        "upstream_row": position,
                        "historical_parent_type": (
                            "province_or_princely_agency" if year == 1941 else "state"
                        ),
                        "modern_state_assignment": "largest_overlap_2011",
                        "modern_state_share": round(share, 4),
                        "upstream": {k: rec.get(k) for k in extra},
                        "extent_note": (
                            "Clipped to the present-day territory of the Indian "
                            "union; the name is the historical one, the outline "
                            "is only the part India now holds."
                        ),
                    },
                    ensure_ascii=False,
                ),
                "geometry": to_wkb(geom),
            }
        )
    for group in (rows, spare):
        group.sort(key=lambda r: (r["state_code"], fold(r["name_en"])))
    straddling = sum(
        1
        for r in rows
        if json.loads(r["official_codes"])["modern_state_share"] < 0.5
    )
    print(
        f"  {year}: {len(rows):>4} districts"
        + (f" + {len(spare)} unnamed areas" if spare else "")
        + f", {repaired} geometries repaired"
        + (f", {straddling} mostly outside the state assigned" if straddling else "")
    )
    return rows, spare


def ingest(years: tuple[int, ...] = YEARS) -> dict[str, int]:
    """Write one district layer per snapshot year, plus any unassigned areas."""
    built: dict[str, int] = {}
    for year in years:
        rows, spare = snapshot_rows(year)
        write_geoparquet(rows, OUT_DIR / f"in_district_{year}.parquet")
        built[f"in-district-{year}"] = len(rows)
        if spare:
            write_geoparquet(spare, OUT_DIR / f"in_district_{year}_unassigned.parquet")
            built[f"in-district-{year}-unassigned"] = len(spare)
    return built


def cross_check() -> dict[str, Any]:
    """Compare this source's 2001 snapshot with the DataMeet 2001 layer.

    The archive does not need a second 2001 layer, but it does need to know
    whether this source can be believed. The two were made independently - one
    digitised from a census atlas, one an official vector - so their agreement
    on the one year they share is the only direct evidence available about the
    quality of the five years they do not.
    """
    ours = OUT_DIR / "in_district_2001.parquet"
    if not ours.exists():
        raise HistoricalIngestError(f"{ours.relative_to(ROOT)} not found")
    tree, codes, polys = modern_states()

    mine = pq.read_table(ours, columns=["state_code", "name_en", "geometry"]).to_pylist()
    by_key: dict[tuple[str, str], Any] = {}
    for r in mine:
        by_key[(r["state_code"], fold(r["name_en"]))] = from_wkb(r["geometry"])

    by_state_ours: dict[str, list[tuple[str, Any]]] = collections.defaultdict(list)
    for (code, name), geom in by_key.items():
        by_state_ours[code].append((name, geom))

    theirs = [
        rec
        for rec in pq.read_table(require(f"India-State-Districts-{CHECK_YEAR}.parquet")).to_pylist()
        if str(rec.get("District") or "").strip()
    ]
    matched = 0
    ious: list[float] = []
    displacements: list[tuple[float, float]] = []
    unmatched: list[str] = []
    swaps: list[dict[str, Any]] = []
    displaced: list[dict[str, Any]] = []

    for rec in theirs:
        geom, _ = normalise_polygon(from_wkb(rec["geometry"]))
        state_code, _ = assign_state(geom, tree, codes, polys, str(rec.get("State") or ""))
        name = fold(rec.get("District"))
        other = by_key.get((state_code, name))
        if other is None:
            unmatched.append(f"{state_code}/{rec.get('District')}")
            continue
        matched += 1
        iou = geom.intersection(other).area / (geom.union(other).area or 1.0)
        ious.append(iou)

        # Mean distance between the two outlines: the area that disagrees,
        # divided by the length of boundary it is spread along. Unlike IoU this
        # does not depend on how big the district is, which is what makes it
        # possible to say whether the error is a property of the line work or
        # of the unit being measured.
        perimeter = (geom.length + other.length) / 2
        if perimeter:
            displacements.append((geom.symmetric_difference(other).area / perimeter, geom.area))

        # A district whose like-named counterpart barely overlaps, while some
        # other district in the same state overlaps it well, is a labelling
        # error upstream rather than a coarse outline. Worth finding: the
        # name is what every join in the archive would rely on.
        # A record that does not overlap its counterpart at all, and whose
        # centre is tens of kilometres away, is not a coarse outline - it is in
        # the wrong place. All nine of the 2001 snapshot's Delhi districts are
        # drawn some 700 km south-west, in the Arabian Sea. Finding that by
        # hand was luck; the archive should not depend on luck.
        apart = geom.centroid.distance(other.centroid) * 111
        if iou < 0.05 and apart > 50:
            displaced.append(
                {
                    "state_code": state_code,
                    "source_name": rec.get("District"),
                    "centroid_offset_km": round(apart, 1),
                }
            )

        if iou < 0.25:
            best_name, best_iou = None, iou
            for cand_name, cand in by_state_ours[state_code]:
                if cand_name == name:
                    continue
                cand_iou = geom.intersection(cand).area / (geom.union(cand).area or 1.0)
                if cand_iou > best_iou:
                    best_name, best_iou = cand_name, cand_iou
            if best_name and best_iou > max(0.3, iou * 4):
                swaps.append(
                    {
                        "state_code": state_code,
                        "source_name": rec.get("District"),
                        "iou_with_same_name": round(iou, 4),
                        "better_match": best_name,
                        "iou_with_better_match": round(best_iou, 4),
                    }
                )

    ious.sort()
    km = sorted(d * 111 for d, _ in displacements)
    large = sorted(d * 111 for d, a in displacements if a > 0.5)
    small = sorted(d * 111 for d, a in displacements if a <= 0.1)

    def median(values: list[float]) -> float | None:
        return round(values[len(values) // 2], 3) if values else None

    result = {
        "their_rows": len(theirs),
        "our_rows": len(mine),
        "matched_by_name": matched,
        "match_rate": round(matched / len(theirs), 4),
        "median_iou": median(ious),
        "iou_p10": median(ious[: max(1, len(ious) // 5)]),
        "iou_below_0_8": sum(1 for v in ious if v < 0.8),
        "median_boundary_displacement_km": median(km),
        "displacement_km_large_districts": median(large),
        "displacement_km_small_districts": median(small),
        "suspected_label_swaps": swaps,
        "displaced_records": displaced,
        "unmatched_sample": sorted(unmatched)[:15],
    }
    print(
        f"  matched {matched}/{len(theirs)} by name ({result['match_rate']:.1%}); "
        f"median IoU {result['median_iou']}, {result['iou_below_0_8']} below 0.80"
    )
    print(
        f"  boundaries sit a median {result['median_boundary_displacement_km']} km from the "
        f"official vector's - {result['displacement_km_large_districts']} km for large "
        f"districts, {result['displacement_km_small_districts']} km for small ones, so the "
        f"error is in the line work, not the unit"
    )
    if displaced:
        worst = max(d["centroid_offset_km"] for d in displaced)
        where = collections.Counter(d["state_code"] for d in displaced)
        print(
            f"  DISPLACED: {len(displaced)} records sit more than 50 km from their "
            f"counterpart, the worst by {worst:.0f} km - {dict(where)}"
        )
    for s in swaps:
        print(
            f"  LABEL SWAP: {s['state_code']}/{s['source_name']} overlaps "
            f"'{s['better_match']}' at IoU {s['iou_with_better_match']} but its own "
            f"name at only {s['iou_with_same_name']}"
        )
    return result


def _year(value: str) -> int | None:
    """Parse a spreadsheet year cell, which may arrive as '1974.0'."""
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def change_events() -> list[dict[str, Any]]:
    """Build change_event rows from the three district evolution tables.

    legal_order is required by the schema and is genuinely unknown here: the
    source records that a district split in a given year, not the statute or
    notification that did it. Writing "unrecorded" into the field is the honest
    entry - these rows answer "what changed, and when", and leave "under which
    law" open rather than inventing an order to fill a column.
    """
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for filename, event_type, before_col, after_col in EVENT_FILES:
        path = require(filename)
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            for rec in csv.DictReader(fh):
                if not any((v or "").strip() for v in rec.values()):
                    continue
                state = (rec.get("State/UT") or "").strip()
                before = (rec.get(before_col) or "").strip()
                after = (rec.get(after_col) or "").strip()
                if not (state and before and after):
                    continue
                year = _year(rec.get("Year"))
                decade = (rec.get("Decade") or "").strip()
                if year is None and decade:
                    # The name-change table gives only a decade. Dating such an
                    # event to the start of the decade would assert a year the
                    # source does not give, so the decade's closing census year
                    # is used and the imprecision is recorded in notes.
                    year = _year(decade.split("-")[-1])
                if year is None:
                    continue
                if event_type == "rename" and fold(before) == fold(after):
                    continue
                if event_type == "split" and fold(before) == fold(after):
                    # A split lists the parent among its own outcomes; that row
                    # says the parent survived, which is not itself an event.
                    continue
                key = f"{state}|{year}|{event_type}|{fold(before)}|{fold(after)}"
                if key in seen:
                    continue
                seen.add(key)
                dated_to_decade = _year(rec.get("Year")) is None
                rows.append(
                    {
                        "event_id": stable_uuid(f"event:{key}"),
                        "event_type": event_type,
                        "title": (
                            f"{before} renamed {after} ({state}, {year})"
                            if event_type == "rename"
                            else f"{after} carved out of {before} ({state}, {year})"
                        ),
                        "legal_order": "unrecorded",
                        "order_date": None,
                        "effective_date": date(year, 1, 1),
                        "census_reference_year": None,
                        "is_draft": False,
                        "source_id": SOURCE_ID,
                        "state_name_en": state,
                        "district_before": before,
                        "district_after": after,
                        "decade": decade or None,
                        "notes": (
                            "Year is the source's; the day is not known and is "
                            "recorded as 1 January. "
                            + (
                                f"The source dates this only to the decade {decade}, "
                                "so the year is that decade's closing census year."
                                if dated_to_decade
                                else "The statute or notification is not recorded "
                                "by the source."
                            )
                        ),
                    }
                )
    rows.sort(key=lambda r: (r["effective_date"], r["state_name_en"], r["title"]))
    counts = collections.Counter(r["event_type"] for r in rows)
    print(f"  change events: {len(rows)} ({dict(counts)})")
    return rows


def _version_index() -> dict[int, dict[tuple[str, str], str]]:
    """Map (state_code, folded district name) to version_id, per snapshot year.

    Lineage must reference real boundary_version rows, so it can only be drawn
    between years the archive actually holds geometry for. That is 1951-1991
    from this source and 2001 and 2011 from DataMeet; the series' 2024 column
    has no layer behind it and is therefore skipped.
    """
    index: dict[int, dict[tuple[str, str], str]] = {}
    for year in SERIES_YEARS:
        path = OUT_DIR / f"in_district_{year}.parquet"
        if not path.exists():
            continue
        rows = pq.read_table(path, columns=["state_code", "name_en", "version_id"]).to_pylist()
        index[year] = {(r["state_code"], fold(r["name_en"])): r["version_id"] for r in rows}
    return index


def lineage(events: list[dict[str, Any]] | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Build lineage rows linking each district to its successor decade by decade.

    The time series is one row per district trajectory, naming the (state,
    district) it occupied at each census. Read a pair of adjacent columns and
    every distinct pairing in it is a lineage link: the same name twice means
    the district persisted, two different names mean one became the other, and
    several rows sharing a predecessor mean it was divided.

    Links are only emitted where both endpoints resolve to a version_id in a
    layer the archive holds. Unresolved pairs are counted and reported, not
    quietly dropped - an unresolved endpoint usually means the time series and
    the atlas disagree about a district's name, which is a finding in itself.
    """
    index = _version_index()
    tree, codes, polys = modern_states()

    # The time series names states, not codes. Resolving a historical state
    # name to a code by hand would need a lookup table per census; instead the
    # geometry layers already carry the code, so a (year, folded district name)
    # that is unique within a year can be resolved without the state at all,
    # and only ambiguous names need the state to disambiguate.
    by_name: dict[int, dict[str, list[tuple[str, str]]]] = {}
    for year, mapping in index.items():
        d: dict[str, list[tuple[str, str]]] = collections.defaultdict(list)
        for (code, name), vid in mapping.items():
            d[name].append((code, vid))
        by_name[year] = d

    def resolve(year: int, state_name: str, district: str) -> str | None:
        hits = by_name.get(year, {}).get(fold(district))
        if not hits:
            return None
        if len(hits) == 1:
            return hits[0][1]
        # Ambiguous: prefer a candidate whose modern state code also appears in
        # the historical state's name, which covers Bihar/BR, Assam/AS and the
        # rest; otherwise give up rather than guess.
        want = fold(state_name)
        for code, vid in hits:
            if want.startswith(fold(code)) or fold(code) in want:
                return vid
        return None

    path = require(TIMESERIES)
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        records = [
            rec
            for rec in csv.DictReader(fh)
            if any((v or "").strip() for v in rec.values())
        ]
    if not records:
        raise HistoricalIngestError(f"{TIMESERIES} has no data rows")

    # Column names in the series carry stray trailing spaces ("1951-District ").
    cols: dict[int, tuple[str, str]] = {}
    for year in SERIES_YEARS:
        state_col = next((c for c in records[0] if c.strip().startswith(f"{year}-State")), None)
        dist_col = next((c for c in records[0] if c.strip().startswith(f"{year}-District")), None)
        if state_col and dist_col:
            cols[year] = (state_col, dist_col)

    event_by_pair: dict[tuple[str, str], str] = {}
    for evt in events or []:
        event_by_pair[(fold(evt["district_before"]), fold(evt["district_after"]))] = evt["event_id"]

    pairs: set[tuple[int, int, str, str, str, str]] = set()
    years = [y for y in SERIES_YEARS if y in cols]
    for rec in records:
        for a, b in zip(years, years[1:]):
            sa, da = rec[cols[a][0]].strip(), rec[cols[a][1]].strip()
            sb, db = rec[cols[b][0]].strip(), rec[cols[b][1]].strip()
            if da and db:
                pairs.add((a, b, sa, da, sb, db))

    rows: list[dict[str, Any]] = []
    stats = collections.Counter()
    for a, b, sa, da, sb, db in sorted(pairs):
        if a not in index or b not in index:
            stats["no_layer_for_year"] += 1
            continue
        va, vb = resolve(a, sa, da), resolve(b, sb, db)
        if va is None or vb is None:
            stats["unresolved_endpoint"] += 1
            continue
        continued = fold(da) == fold(db)
        stats["continued" if continued else "changed"] += 1
        rows.append(
            {
                "lineage_id": stable_uuid(f"lineage:{a}:{va}:{b}:{vb}"),
                "from_version": va,
                "to_version": vb,
                "event_id": event_by_pair.get((fold(da), fold(db))),
                "from_year": a,
                "to_year": b,
                "from_name": da,
                "to_name": db,
                "notes": (
                    "Same district name at both censuses; no change recorded."
                    if continued
                    else f"{da} ({a}) is recorded as {db} ({b})."
                ),
            }
        )
    rows.sort(key=lambda r: (r["from_year"], r["from_name"], r["to_name"]))
    linked = sum(1 for r in rows if r["event_id"])
    report = {
        "pairs_in_series": len(pairs),
        "links_built": len(rows),
        "links_with_an_event": linked,
        **{k: v for k, v in stats.items()},
    }
    print(
        f"  lineage: {len(rows)} links across {len(years) - 1} intervals "
        f"({stats['changed']} changes, {stats['continued']} continuations), "
        f"{linked} carrying an event id; "
        f"{stats['unresolved_endpoint']} pairs unresolved"
    )
    return rows, report


def write_table(rows: list[dict[str, Any]], out_path: Path, columns: list[str]) -> None:
    """Write a plain (non-geometry) table, with every column as a string or date."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    data: dict[str, Any] = {}
    for col in columns:
        values = [r.get(col) for r in rows]
        if col.endswith("_date"):
            data[col] = pa.array(values, pa.date32())
        elif isinstance(next((v for v in values if v is not None), None), bool):
            data[col] = pa.array(values, pa.bool_())
        elif isinstance(next((v for v in values if v is not None), None), int):
            data[col] = pa.array(values, pa.int32())
        else:
            data[col] = pa.array([None if v is None else str(v) for v in values], pa.string())
    pq.write_table(pa.table(data), out_path, compression="zstd")


EVENT_COLUMNS = [
    "event_id", "event_type", "title", "legal_order", "order_date",
    "effective_date", "census_reference_year", "is_draft", "source_id",
    "state_name_en", "district_before", "district_after", "decade", "notes",
]
LINEAGE_COLUMNS = [
    "lineage_id", "from_version", "to_version", "event_id",
    "from_year", "to_year", "from_name", "to_name", "notes",
]


def verify(checksums: dict[str, str]) -> int:
    """Check downloaded assets against the checksums in the manifest."""
    import yaml

    manifest = yaml.safe_load((OUT_DIR / "manifest.yaml").read_text(encoding="utf-8"))
    declared = {
        layer["source_archive"]: layer["source_sha256"]
        for layer in manifest.get("layers", [])
        if layer.get("source_id") == SOURCE_ID and layer.get("source_sha256")
    }
    problems = 0
    for name, expected in sorted(declared.items()):
        actual = checksums.get(name)
        if actual is None:
            print(f"  ? {name}: not downloaded")
            continue
        if actual != expected:
            print(f"  FAIL {name}: source_sha256 drift\n        declared {expected}\n        actual   {actual}")
            problems += 1
        else:
            print(f"  ok   {name}")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fetch", action="store_true", help="download the release assets if absent")
    ap.add_argument("--force-fetch", action="store_true", help="re-download even if present")
    ap.add_argument("--years", type=int, nargs="*", default=list(YEARS))
    ap.add_argument("--no-geometry", action="store_true", help="build only the event and lineage tables")
    ap.add_argument("--cross-check", action="store_true", help="also compare the 2001 snapshot with in-district-2001")
    ap.add_argument("--verify", action="store_true", help="check assets against the manifest checksums and exit")
    args = ap.parse_args(argv)

    checksums: dict[str, str] = {}
    if args.fetch or args.force_fetch:
        checksums = fetch(force=args.force_fetch)
    else:
        for name in ASSET_NAMES:
            path = RAW_DIR / name
            if path.exists():
                checksums[name] = hashlib.sha256(path.read_bytes()).hexdigest()

    if args.verify:
        print("verifying source assets against boundaries/in/manifest.yaml:")
        return 1 if verify(checksums) else 0

    report: dict[str, Any] = {"source_sha256": checksums}
    if not args.no_geometry:
        print("historical district snapshots:")
        built = ingest(tuple(args.years))
        report["layers"] = built
        for layer_id, n in built.items():
            out = OUT_DIR / (layer_id.replace("-", "_").replace("in_district", "in_district") + ".parquet")
            report.setdefault("build_sha256", {})[layer_id] = hashlib.sha256(
                out.read_bytes()
            ).hexdigest()
            print(f"  wrote {out.relative_to(ROOT)} ({n} rows, {out.stat().st_size / 1e6:.2f} MB)")

    if args.cross_check:
        print("checking this source against the DataMeet 2001 layer:")
        report["cross_check_2001"] = cross_check()

    print("district evolution:")
    events = change_events()
    links, lineage_report = lineage(events)
    LINEAGE_DIR.mkdir(parents=True, exist_ok=True)
    write_table(events, LINEAGE_DIR / "in_district_change_event.parquet", EVENT_COLUMNS)
    write_table(links, LINEAGE_DIR / "in_district_lineage.parquet", LINEAGE_COLUMNS)
    report["change_event"] = len(events)
    report["lineage"] = lineage_report
    for name in ("in_district_change_event", "in_district_lineage"):
        p = LINEAGE_DIR / f"{name}.parquet"
        print(f"  wrote {p.relative_to(ROOT)} ({p.stat().st_size / 1e3:.0f} KB)")

    (LINEAGE_DIR / "build_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(f"  wrote {(LINEAGE_DIR / 'build_report.json').relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
