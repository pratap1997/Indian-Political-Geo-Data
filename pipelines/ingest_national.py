"""Ingest national all-India AC, PC, and District layers from DataMeet into GeoParquet.

Two normalisations matter here beyond attribute mapping:

* State names arrive in inconsistent upstream spellings, so every row's state is
  resolved through the schema/v0/states.json registry (see pipelines/states.py).
* The DataMeet AC shapefile stores one feature per *polygon part*, not per
  constituency: 50 seats are split across 2-3 features, and 34 features are not
  constituencies at all (AC_NO 0, blank name) but coastal slivers and the areas
  beyond the Line of Control. Parts are dissolved per seat, and non-constituency
  features move to a separate `unassigned_area` layer rather than being dropped.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import shapefile
from shapely import to_wkb
from shapely.geometry import shape
from shapely.ops import unary_union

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
GAPS_PATH = ROOT / "schema" / "v0" / "ac_2008_gaps.json"

# The PC geometry is the 2008 edition, but the file is the 2019 release, so its
# state attribution is post-bifurcation: Telangana's 17 seats are listed under TG
# rather than inside Andhra Pradesh. State is therefore resolved as of the file's
# edition date, and `state_attribution_as_of` records that on every row. Without
# this, every Telangana seat reads as a state that did not exist at valid_from.
PC_STATE_ATTRIBUTION_DATE = date(2019, 1, 1)

_SLUG = re.compile(r"[^a-z0-9]+")


def load_gaps() -> list[dict[str, Any]]:
    """Known gaps in the 2008 AC layer, with the diagnosis for each."""
    if not GAPS_PATH.exists():
        return []
    return json.loads(GAPS_PATH.read_text(encoding="utf-8"))["gaps"]


def slug(value: str) -> str:
    """Lowercase slug used inside entity keys, so keys do not depend on row order."""
    return _SLUG.sub("-", str(value or "").lower()).strip("-") or "unnamed"


def disambiguate(keys: list[str]) -> list[str]:
    """Append a deterministic suffix to duplicate entity keys."""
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
    seen: Counter[tuple[str, str, bool, bool]] = Counter()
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


def ingest_national_ac() -> tuple[int, int, list[dict[str, Any]], dict[str, Any]]:
    """Ingest all-India AC boundaries, dissolving multi-part seats.

    Returns (seat count, repaired count, state conflicts, edition report).
    """
    sf = shapefile.Reader(str(RAW_DIR / "India_AC.shp"))
    seats: dict[tuple[str, int, str], dict[str, Any]] = {}
    unassigned: list[dict[str, Any]] = []
    resolved_all: list[ResolvedState] = []

    for sr in sf.iterShapeRecords():
        rec = sr.record.as_dict()
        upstream_code = str(rec.get("ST_CODE", "")).strip()
        resolved = resolve_state(
            rec.get("ST_NAME"), census_code=upstream_code, on_date=AC_2008_EFFECTIVE
        )
        resolved_all.append(resolved)
        seat_no = int(rec.get("AC_NO") or 0)
        name_en, res, aliases = clean_name_and_reservation(str(rec.get("AC_NAME") or ""))
        geom = shape(sr.shape.__geo_interface__)

        if seat_no == 0 or not name_en:
            # Not a constituency: coastal/island slivers, and the J&K areas
            # beyond the Line of Control. Kept, in their own layer.
            unassigned.append(
                {
                    "resolved": resolved,
                    "upstream_code": upstream_code,
                    "dist_name": str(rec.get("DIST_NAME") or "").strip(),
                    "geometry": geom,
                }
            )
            continue

        key = (resolved.state_code, seat_no, name_en)
        entry = seats.setdefault(
            key,
            {
                "resolved": resolved,
                "upstream_code": upstream_code,
                "reservation": res,
                "aliases": aliases,
                "parts": [],
                "pc_no": rec.get("PC_NO"),
                "pc_id": rec.get("PC_ID"),
                "dist_names": set(),
            },
        )
        entry["parts"].append(geom)
        if rec.get("DIST_NAME"):
            entry["dist_names"].add(str(rec["DIST_NAME"]).strip())

    rows: list[dict[str, Any]] = []
    keys: list[str] = []
    repaired = 0
    multipart = 0

    for (state_code, seat_no, name_en), entry in seats.items():
        parts = entry["parts"]
        if len(parts) > 1:
            multipart += 1
        geom, was_rep = normalise_polygon(unary_union(parts) if len(parts) > 1 else parts[0])
        if was_rep:
            repaired += 1
        resolved = entry["resolved"]

        keys.append(f"{state_code}:ac:2008:{seat_no}:{slug(name_en)}")
        rows.append(
            {
                "state_code": state_code,
                "unit_type": "ac",
                "name_en": name_en,
                "name_local": None,
                "aliases": entry["aliases"],
                "seat_no": seat_no,
                "reservation": entry["reservation"],
                "valid_from": AC_2008_EFFECTIVE,
                "valid_to": None,
                "is_draft": False,
                "method": "official_vector",
                "grade": "B",
                "source_id": "datameet-maps-in-ac-2008",
                "licence": "CC BY 4.0",
                "event_id": None,
                "official_codes": {
                    **state_attributes(resolved, entry["upstream_code"]),
                    "eci_ac_no": seat_no,
                    "eci_pc_no": entry["pc_no"],
                    "eci_pc_id": entry["pc_id"],
                    "dist_name": "; ".join(sorted(entry["dist_names"])) or None,
                    "source_parts": len(parts),
                    **_absorption_warning(state_code, seat_no),
                },
                "geometry": to_wkb(geom),
            }
        )

    _finalise(rows, keys)
    write_geoparquet(rows, ROOT / "boundaries" / "in" / "in_ac_2008.parquet")
    unassigned_n = _write_unassigned(unassigned)
    report = _edition_report(rows, multipart, unassigned_n)
    return len(rows), repaired, _conflict_rows(resolved_all, "in-ac-2008"), report


def _write_unassigned(features: list[dict[str, Any]]) -> int:
    """Write non-constituency AC-file features to their own layer."""
    if not features:
        return 0
    # Order by state then descending area so entity keys do not depend on row order.
    features.sort(key=lambda f: (f["resolved"].state_code, -f["geometry"].area))
    rows: list[dict[str, Any]] = []
    keys: list[str] = []
    per_state: Counter[str] = Counter()

    for feat in features:
        resolved = feat["resolved"]
        per_state[resolved.state_code] += 1
        ordinal = per_state[resolved.state_code]
        dist = feat["dist_name"]
        label = f"Unassigned area {ordinal}, {resolved.name_en}"
        if dist:
            label = f"Unassigned area {ordinal}, {dist.title()}, {resolved.name_en}"
        geom, _ = normalise_polygon(feat["geometry"])

        keys.append(f"{resolved.state_code}:unassigned_area:2008:{slug(dist)}:{ordinal}")
        rows.append(
            {
                "state_code": resolved.state_code,
                "unit_type": "unassigned_area",
                "name_en": label,
                "name_local": None,
                "aliases": [],
                "seat_no": None,
                "reservation": "NA",
                "valid_from": AC_2008_EFFECTIVE,
                "valid_to": None,
                "is_draft": False,
                "method": "official_vector",
                "grade": "C",
                "source_id": "datameet-maps-in-ac-2008",
                "licence": "CC BY 4.0",
                "event_id": None,
                "official_codes": {
                    **state_attributes(resolved, feat["upstream_code"]),
                    "dist_name": dist or None,
                    "upstream_ac_no": 0,
                    "note": (
                        "AC_NO 0 with blank AC_NAME in the source shapefile: area not "
                        "assigned to any constituency, not a constituency itself"
                    ),
                    **_envelope_annotation(resolved.state_code, dist),
                },
                "geometry": to_wkb(geom),
            }
        )

    _finalise(rows, keys)
    write_geoparquet(rows, ROOT / "boundaries" / "in" / "in_ac_2008_unassigned.parquet")
    return len(rows)


def _edition_report(
    rows: list[dict[str, Any]], multipart: int, unassigned_n: int
) -> dict[str, Any]:
    """Compare per-state seat counts with the 2008 order and report shortfalls."""
    expected_spec = json.loads(
        (ROOT / "schema" / "v0" / "ac_2008_expected.json").read_text(encoding="utf-8")
    )
    legal: dict[str, int] = expected_spec["states"]
    non_territorial = {
        code: len(seats) for code, seats in expected_spec.get("non_territorial_seats", {}).items()
    }
    actual = Counter(r["state_code"] for r in rows)

    per_state = []
    for code in sorted(set(legal) | set(actual)):
        legal_n = legal.get(code)
        excluded = non_territorial.get(code, 0)
        # A non-territorial seat cannot have geometry, so it is not a shortfall.
        exp = None if legal_n is None else legal_n - excluded
        got = actual.get(code, 0)
        per_state.append(
            {
                "state_code": code,
                "legal": legal_n,
                "non_territorial": excluded,
                "expected": exp,
                "present": got,
                "delta": None if exp is None else got - exp,
            }
        )
    return {
        "layer_id": "in-ac-2008",
        "legal_total": expected_spec["total"],
        "expected_total": expected_spec["territorial_total"],
        "present_total": len(rows),
        "expected_status": expected_spec["status"],
        "non_territorial_seats": expected_spec.get("non_territorial_seats", {}),
        "multipart_seats_dissolved": multipart,
        "unassigned_features": unassigned_n,
        "per_state": per_state,
    }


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
            props.get("st_name"),
            census_code=upstream_code,
            on_date=PC_STATE_ATTRIBUTION_DATE,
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
                    "state_attribution_as_of": PC_STATE_ATTRIBUTION_DATE.isoformat(),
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
        resolved = resolve_state(rec.get("ST_NM"), census_code=upstream_code, on_date=valid_from)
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


def _absorption_warning(state_code: str, seat_no: int) -> dict[str, Any]:
    """Flag a seat whose polygon may contain the territory of an absent seat."""
    for gap in load_gaps():
        if gap["state_code"] != state_code:
            continue
        if gap.get("failure_mode") != "absorbed_into_neighbours":
            continue
        if seat_no in gap.get("absorbing_seats", []):
            return {
                "edition_warning": (
                    f"may include territory of absent seats "
                    f"{gap['seats'][0]}-{gap['seats'][-1]} ({gap['locality']}); "
                    f"see schema/v0/ac_2008_gaps.json"
                ),
                "absent_seats_nearby": gap["seats"],
            }
    return {}


def _envelope_annotation(state_code: str, dist_name: str) -> dict[str, Any]:
    """Mark an unassigned feature that holds the territory of absent seats."""
    for gap in load_gaps():
        if gap["state_code"] != state_code:
            continue
        if gap.get("failure_mode") != "attributes_lost":
            continue
        if (dist_name or "").upper() == gap["district_upstream"]:
            return {
                "contains_absent_acs": gap["seats"],
                "envelope_for": (
                    f"part of the envelope for {gap['locality']}: AC "
                    f"{gap['seats'][0]}-{gap['seats'][-1]}, {len(gap['seats'])} seats "
                    f"whose attributes are missing upstream"
                ),
            }
    return {}


def _finalise(rows: list[dict[str, Any]], keys: list[str]) -> None:
    """Attach deterministic ids and serialise official_codes, in a stable order."""
    for row, key in zip(rows, disambiguate(keys)):
        row["version_id"] = stable_uuid(f"{key}:v1")
        row["entity_id"] = stable_uuid(key)
        row["official_codes"] = json.dumps(row["official_codes"])
    rows.sort(key=lambda r: (r["state_code"], r["seat_no"] or 0, r["name_en"]))


def main() -> None:
    ensure_raw_files()

    ac_n, ac_r, ac_c, ac_report = ingest_national_ac()
    print(
        f"Wrote IN AC 2008: {ac_n} seats ({ac_r} repaired, "
        f"{ac_report['multipart_seats_dissolved']} multi-part seats dissolved, "
        f"{ac_report['unassigned_features']} non-constituency features split out)"
    )
    pc_n, pc_r, pc_c = ingest_national_pc()
    print(f"Wrote IN PC 2008: {pc_n} features ({pc_r} repaired)")
    d01_n, d01_r, d01_c = ingest_national_districts("2001", date(2001, 3, 1), date(2011, 3, 1))
    print(f"Wrote IN District 2001: {d01_n} features ({d01_r} repaired)")
    d11_n, d11_r, d11_c = ingest_national_districts("2011", date(2011, 3, 1), None)
    print(f"Wrote IN District 2011: {d11_n} features ({d11_r} repaired)")

    conflicts = ac_c + pc_c + d01_c + d11_c
    (ROOT / "boundaries" / "in" / "state_conflicts.json").write_text(
        json.dumps(conflicts, indent=2) + "\n", encoding="utf-8"
    )
    (ROOT / "boundaries" / "in" / "ac_edition_report.json").write_text(
        json.dumps(ac_report, indent=2) + "\n", encoding="utf-8"
    )

    shortfalls = [s for s in ac_report["per_state"] if s["delta"] not in (None, 0)]
    print(
        f"\nAC seats present {ac_report['present_total']} vs "
        f"{ac_report['expected_total']} territorial seats in the 2008 order "
        f"({ac_report['legal_total']} legal, "
        f"{ac_report['legal_total'] - ac_report['expected_total']} non-territorial; "
        f"{ac_report['expected_status']} reference)"
    )
    for s in shortfalls:
        print(f"  {s['state_code']}: {s['present']} of {s['expected']} ({s['delta']:+d})")
    if conflicts:
        print(f"\n{len(conflicts)} flagged state resolution(s):")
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
