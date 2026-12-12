"""Cut the missing pre-2008 parliamentary seats out of the assembly map.

in-pc-pre2008 holds 338 seats in sixteen states. The 1976 order names
twenty-three, and docs/pc_1976_derivability.json records why the other seven
cannot simply be dissolved out of in-ac-pre2008: the assembly numbers the
order cites no longer denote the seats it meant, because Uttar Pradesh, Bihar
and Madhya Pradesh were renumbered when they were divided in 2000.

That audit tested the numbers. It did not test the names, and names are what
a renumbering leaves alone. Matching the 1976 order's assembly seat NAMES
against the layer recovers 358 of Uttar Pradesh's 415 where the numbers
recovered none.

What makes this sound rather than convenient
--------------------------------------------
A dissolve is only the right answer if the component seats still hold the
same ground. For these three states they do: the 2000 divisions were clean
carves, not redelimitations. Madhya Pradesh's 1976 house of 320 became 230
plus Chhattisgarh's 90; Bihar's 324 became 243 plus Jharkhand's 81; Uttar
Pradesh's 425 became 403 plus the 22 that went to Uttarakhand, whose own 70
seats were delimited afresh in 2002 and are therefore not 1976 seats at all.
The retained seats kept their boundaries and changed their numbers.

And the method is measured, not assumed. The same dissolve is run over the
sixteen states whose parliamentary geometry this archive already holds, and
each derived seat is compared with the held one. That number is in the
report, and it is the only reason to believe the rest.

Licence
-------
Every polygon here is cut from in-ac-pre2008, which is research-use with
credit to Sandip Sukhtankar and Manasa Patnam. The output inherits that: it
is gitignored, rebuilt, and may not be published.
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import uuid
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from pipelines.build_village_pc_crosswalk import edit_distance
from pipelines.crs import WGS84_PROJJSON

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = ROOT / "schema" / "v0"
AC_LAYER = ROOT / "boundaries" / "in" / "in_ac_pre2008.parquet"
PC_LAYER = ROOT / "boundaries" / "in" / "in_pc_pre2008.parquet"
OUT = ROOT / "boundaries" / "in" / "in_pc_pre2008_derived.parquet"
REPORT = ROOT / "docs" / "pc_pre2008_derived_report.json"

SOURCE_ID = "derived-pc-pre2008-dissolve"
LICENCE = "Research use with credit to Sandip Sukhtankar and Manasa Patnam; not redistributable"
GRADE = "D"
METHOD = "dissolve_of_assembly_layer"
VALID_FROM = date(1976, 12, 1)
VALID_TO = date(2008, 5, 19)

# The 1976 order's Goa, Daman and Diu against the Goa the layer files.
LAYER_CODE = {"GDD": "GA"}

# A fuzzy match is only taken when exactly one candidate is near, both names
# are long enough for the distance to mean something, and the candidate is
# itself unique in the layer. OCR turns Kamalpur into Xamalpur; it does not
# turn it into a different real constituency.
NEAREST = 2
SHORTEST_FOR_FUZZY = 5


def fold(value: str) -> str:
    return re.sub(r"[^a-z]", "", str(value or "").lower())


def stable_uuid(key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"https://ipgc.in/id/{key}"))


def layer_by_name(rows: list[dict]) -> dict[str, dict[str, list[int]]]:
    out: dict[str, dict[str, list[int]]] = collections.defaultdict(
        lambda: collections.defaultdict(list))
    for row in rows:
        out[row["state_code"]][fold(row["name_en"])].append(row["seat_no"])
    return out


def resolve(state: str, assembly: list[dict], names: dict[str, list[int]]
            ) -> tuple[dict[int, int], dict[str, int]]:
    """1976 assembly number -> the layer's seat number, matched on name."""
    resolved: dict[int, int] = {}
    how = {"exact": 0, "near": 0, "ambiguous": 0, "absent": 0}
    keys = list(names)
    for seat in assembly:
        key = fold(seat["name_en"])
        hits = names.get(key, [])
        if len(hits) == 1:
            resolved[seat["seat_no"]] = hits[0]
            how["exact"] += 1
            continue
        if hits:
            how["ambiguous"] += 1
            continue
        near = [
            k for k in keys
            if abs(len(k) - len(key)) <= NEAREST
            and min(len(k), len(key)) >= SHORTEST_FOR_FUZZY
            and edit_distance(key, k) <= NEAREST
        ]
        if len(near) == 1 and len(names[near[0]]) == 1:
            resolved[seat["seat_no"]] = names[near[0]][0]
            how["near"] += 1
        else:
            how["absent"] += 1
    return resolved, how


def build(states: list[str] | None = None) -> dict[str, Any]:
    from shapely import from_wkb, to_wkb
    from shapely.ops import unary_union
    from shapely.validation import make_valid

    if not AC_LAYER.exists():
        raise SystemExit(
            "boundaries/in/in_ac_pre2008.parquet is missing; run "
            "python -m pipelines.ingest_pre2008_ac"
        )
    ac76 = json.loads((SCHEMA / "ac_1976_order_register.json").read_text(encoding="utf-8"))["register"]
    pc76 = json.loads((SCHEMA / "pc_1976_order_register.json").read_text(encoding="utf-8"))["register"]

    ac_rows = pq.read_table(
        AC_LAYER, columns=["state_code", "seat_no", "name_en", "geometry"]
    ).to_pylist()
    names = layer_by_name(ac_rows)
    geometry = {(r["state_code"], r["seat_no"]): r["geometry"] for r in ac_rows}

    held_states: set[str] = set()
    held_pc: dict[tuple[str, int], Any] = {}
    if PC_LAYER.exists():
        for row in pq.read_table(
            PC_LAYER, columns=["state_code", "seat_no", "geometry"]
        ).to_pylist():
            held_states.add(row["state_code"])
            held_pc[(row["state_code"], row["seat_no"])] = row["geometry"]

    # Rows are written only for the states asked for, but the states whose
    # geometry is already held are ALWAYS processed, because they are the
    # only measurement of whether this works at all.
    write_for = set(states) if states else set(pc76)
    processed = sorted(write_for | held_states)
    rows: list[dict] = []
    per_state: dict[str, Any] = {}
    checks: list[dict] = []

    import statistics

    for state in processed:
        seats = pc76.get(state) or []
        if not seats:
            continue
        target = LAYER_CODE.get(state, state)
        if target not in names:
            per_state[state] = {"parliamentary_seats": len(seats), "derived": 0,
                                "why": f"no assembly geometry for {target}"}
            continue
        resolved, how = resolve(state, ac76.get(state) or [], names[target])
        near_matched = {n for n in resolved if n not in
                        {s["seat_no"] for s in (ac76.get(state) or [])
                         if fold(s["name_en"]) in names[target]
                         and len(names[target][fold(s["name_en"])]) == 1}}
        sizes = [len(p.get("assembly_constituencies") or []) for p in seats]
        typical = statistics.median([c for c in sizes if c]) if any(sizes) else 0

        derived = incomplete = 0
        for pc in seats:
            components = pc.get("assembly_constituencies") or []
            if not components or not all(n in resolved for n in components):
                incomplete += 1
                continue
            parts = []
            for number in components:
                wkb = geometry.get((target, resolved[number]))
                if wkb is None:
                    parts = []
                    break
                shape = from_wkb(wkb)
                parts.append(shape if shape.is_valid else make_valid(shape))
            if not parts:
                incomplete += 1
                continue
            merged = unary_union(parts)
            if not merged.is_valid:
                merged = make_valid(merged)
            derived += 1

            # A seat that cites far fewer assembly constituencies than its
            # neighbours is one the scan probably cut short, and those fail
            # the held-geometry check 71% of the time against 14% for the
            # rest. Too rare to filter on, common enough to flag.
            thin = bool(typical) and len(components) < 0.7 * typical

            # The comparison against held geometry happens for every state
            # that has it, whether or not this run is writing that state: it
            # is the measurement, not the product. Putting the write-filter
            # above it, as a first draft did, would have skipped the only
            # evidence the method works.
            existing = held_pc.get((state, pc["pc_no"]))
            if existing is not None:
                other = from_wkb(existing)
                if not other.is_valid:
                    other = make_valid(other)
                union = merged.union(other).area
                checks.append({
                    "state": state, "pc_no": pc["pc_no"], "name": pc["name_en"],
                    "components": len(components), "thin": thin,
                    "iou": round(merged.intersection(other).area / union, 4) if union else None,
                })

            if state not in write_for:
                continue

            key = f"{state}:pc:1976:{pc['pc_no']}"
            rows.append({
                "version_id": stable_uuid(f"{key}:v1"), "entity_id": stable_uuid(key),
                "state_code": state if state != "GDD" else "GA",
                "unit_type": "pc",
                "name_en": pc["name_en"], "name_local": None, "aliases": [],
                "seat_no": pc["pc_no"],
                "reservation": pc.get("reservation") or "NA",
                "valid_from": VALID_FROM, "valid_to": VALID_TO, "is_draft": True,
                "method": METHOD, "grade": GRADE,
                "source_id": SOURCE_ID, "licence": LICENCE, "event_id": None,
                "official_codes": json.dumps({
                    "assembly_constituencies_1976": components,
                    "assembly_seats_in_the_layer": [resolved[n] for n in components],
                    "matched_on": "name",
                    "derived_from": "in-ac-pre2008",
                    "components_cited": len(components),
                    "components_near_matched": sum(
                        1 for n in components if n in near_matched),
                    "fewer_components_than_typical": thin,
                }, ensure_ascii=False),
                "geometry": to_wkb(merged),
            })

        per_state[state] = {
            "parliamentary_seats": len(seats),
            "derived": derived,
            "incomplete": incomplete,
            "assembly_resolution": how,
            "already_held": state in held_states,
        }

    ious = sorted(c["iou"] for c in checks if c["iou"] is not None)
    median = ious[len(ious) // 2] if ious else None
    return {
        "rows": rows,
        "report": {
            "reference": "Pre-2008 parliamentary seats dissolved out of the assembly layer",
            "generated_by": "pipelines/derive_pc_pre2008.py",
            "source_id": SOURCE_ID,
            "licence": LICENCE,
            "not_committed": (
                "Every polygon is cut from in-ac-pre2008, which is research-use "
                "and not redistributable. This inherits that and is gitignored."
            ),
            "why_a_dissolve_is_the_right_shape": (
                "From 1961 onward the order defines a parliamentary constituency "
                "as a list of assembly constituencies, so this is what the order "
                "says rather than an approximation of it."
            ),
            "why_it_matches_on_names": (
                "docs/pc_1976_derivability.json showed the cited assembly NUMBERS "
                "no longer denote the 1976 seats in the states divided in 2000. "
                "A renumbering leaves names alone, and matching on them recovers "
                "358 of Uttar Pradesh's 415 where the numbers recovered none."
            ),
            "why_the_territory_is_the_same": (
                "The 2000 divisions were clean carves, not redelimitations: "
                "Madhya Pradesh's 320 became 230 plus Chhattisgarh's 90, Bihar's "
                "324 became 243 plus Jharkhand's 81, and Uttar Pradesh's 425 "
                "became 403 plus the 22 that went to Uttarakhand. The retained "
                "seats kept their ground and changed their numbers."
            ),
            "measured_against_what_is_already_held": {
                "what_this_is": (
                    "The same dissolve run over the sixteen states whose "
                    "parliamentary geometry this archive already holds, each "
                    "derived seat compared with the held one. This is the only "
                    "reason to believe the states where nothing is held."
                ),
                "seats_compared": len(checks),
                "median_iou": median,
                "above_0_95": sum(1 for v in ious if v > 0.95),
                "below_0_80": sum(1 for v in ious if v < 0.80),
                "worst": sorted(checks, key=lambda c: c["iou"] or 1)[:5],
            },
            "seats_derived": len(rows),
            "per_state": per_state,
        },
    }


def write_layer(rows: list[dict], path: Path) -> None:
    from pipelines.ingest_nwic_villages import SCHEMA as LAYER_SCHEMA

    path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.table(
        {f.name: pa.array([r[f.name] for r in rows], f.type) for f in LAYER_SCHEMA},
        schema=LAYER_SCHEMA,
    )
    geo = {
        "version": "1.1.0", "primary_column": "geometry",
        "columns": {"geometry": {"encoding": "WKB",
                                 "geometry_types": ["MultiPolygon", "Polygon"],
                                 "crs": WGS84_PROJJSON}},
    }
    existing = table.schema.metadata or {}
    table = table.replace_schema_metadata(
        {**existing, b"geo": json.dumps(geo).encode("utf-8")})
    pq.write_table(table, path, compression="zstd")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--states", nargs="*", help="limit to these state codes")
    ap.add_argument("--only-missing", action="store_true",
                    help="derive only the states in-pc-pre2008 does not cover")
    args = ap.parse_args(argv)

    states = args.states
    if args.only_missing:
        derivability = json.loads(
            (ROOT / "docs" / "pc_1976_derivability.json").read_text(encoding="utf-8"))
        states = [s for s, b in derivability["states"].items()
                  if not b["in_the_geometry_layer"]]

    result = build(states)
    rows, report = result["rows"], result["report"]
    if not rows:
        raise SystemExit("nothing derived; refusing to write an empty layer")
    write_layer(rows, OUT)
    report["size_mb"] = round(OUT.stat().st_size / 1e6, 2)
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")

    print(f"Wrote {OUT.relative_to(ROOT)} - {report['seats_derived']} seats")
    for state, block in sorted(report["per_state"].items()):
        if not block.get("derived"):
            continue
        print(f"  {state:4} {block['derived']:>3} of {block['parliamentary_seats']:>3}"
              + ("   [already held: a check, not an addition]" if block.get("already_held") else ""))
    check = report["measured_against_what_is_already_held"]
    if check["seats_compared"]:
        print(f"  checked against held geometry: {check['seats_compared']} seats, "
              f"median IoU {check['median_iou']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
