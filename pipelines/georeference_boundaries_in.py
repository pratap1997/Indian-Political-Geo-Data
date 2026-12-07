"""A second opinion on the pre-2008 assembly map, fitted out of a picture.

boundaries.in publishes its maps as rendered SVG with no coordinate system:
an arbitrary viewBox, no projection, no anchor. docs/ records why that is not
a map. It can still be made into one, approximately, by fitting it to
something whose coordinates are known - and the result is useful for exactly
one thing, which is checking somebody else's reconstruction.

WHAT IT IS FOR. The archive's national pre-2008 assembly layer,
in-ac-pre2008, is a third-party digitisation whose positional accuracy is
recorded as not established. This layer is an INDEPENDENT reconstruction of
the same map by a different author from different sources, so the two can be
set against each other. Where they agree, neither is wildly wrong. Where they
disagree, the doubt has a seat number.

WHAT IT IS NOT FOR. Drawing anything. Its own error was measured before it
was built, on Assam, whose pre-2008 map this archive already holds exactly
because delimitation was deferred there:

    fitted on 126 labelled seats   median IoU 0.871, median error   665 m
    fitted on the state outline    median IoU 0.791, median error 1,505 m

The second line is the honest one, because labelled control points exist only
for the three deferred states. Everywhere else the state outline is the only
anchor that owes nothing to the layer being judged, and it pins the edges
well - outline overlap 0.978 - while constraining the interior loosely. So
this layer carries a noise floor of roughly a kilometre and a half. It can
catch a seat that is displaced or swapped. It cannot certify one that is
merely imprecise, and a disagreement of 0.2 IoU with in-ac-pre2008 says
nothing at all.

WHY THE FIT USES THE STATE OUTLINE AND NOT THE LAYER IT JUDGES. Fitting this
map onto in-ac-pre2008's own seats would force the two into agreement and the
comparison would measure nothing. The outline comes from in-ac-2008, which is
DataMeet's work under CC BY 2.5 India and shares no ancestry with the layer
under test. The union of a state's assembly constituencies is the state,
whichever edition drew them, so an outline from 2008 anchors a map from 1976
without telling it where any seat belongs.

SIX STATES ARE LEFT OUT. Andhra Pradesh, Chhattisgarh, Madhya Pradesh, Tamil
Nadu, Telangana and Uttar Pradesh draw their cities as insets - separate
cutouts at another scale, moved elsewhere on the canvas, with the transform
baked into the coordinates and recorded nowhere. Those need a transform
solved per inset before the state can be fitted at all, and guessing one
would put whole cities in the wrong place.
"""

from __future__ import annotations

import json
import math
import re
import statistics
import uuid
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
from shapely import from_wkb, make_valid, to_wkb
from shapely.affinity import affine_transform
from shapely.geometry import MultiPolygon, Polygon
from shapely.ops import unary_union

from pipelines.crs import WGS84_PROJJSON

ROOT = Path(__file__).resolve().parents[1]
SVG_DIR = ROOT / "data" / "raw" / "boundaries_in" / "states"
# The anchor must be a COMPLETE outline, and in-ac-2008 is not one: it is
# flagged incomplete and holds 162 of Gujarat's 182 seats, so the union of it
# is a state with pieces missing and the fit lands askew - Gujarat's outline
# overlap was 0.530 against it. The 2001 district layer is complete, is the
# right vintage for a map in force until 2008, and is DataMeet's work, so it
# still shares no ancestry with the layer under test.
ANCHOR = ROOT / "boundaries" / "in" / "in_district_2001.parquet"
UNDER_TEST = ROOT / "boundaries" / "in" / "in_ac_pre2008.parquet"
OUT = ROOT / "boundaries" / "in" / "in_ac_pre2008_boundariesin.parquet"
REPORT = ROOT / "docs" / "boundaries_in_georeference_report.json"

SOURCE_ID = "boundaries-in-pre2008-georeferenced"
LICENCE = ("Derived from boundaries.in by permission; research use with "
           "attribution to Deepesh Gulgulia; not redistributable")

# A state is only drawn if its outline could actually be fitted. Below this
# the transform is wrong and every seat it places is wrong with it: Gujarat
# fitted to 0.537 and its seats then agreed with nothing, which is this
# method failing rather than evidence about anything. The bar sits just under
# the worst state that plainly succeeded, West Bengal at 0.936.
LEAST_OUTLINE_FIT = 0.93

# And a state is only drawn if its constituencies are bigger than the error.
# Delhi fitted its outline to 0.966 and still agreed with nothing, because 70
# seats in a small territory are about 2.6 km across against a method whose
# error is 1.5 km: the seats are smaller than the uncertainty, and matching
# them even by shape alone reached 0.207. Assam's are 12.3 km, eight times
# the error, and it agrees at 0.913. The bar is four times the error floor.
ERROR_FLOOR_KM = 1.5
LEAST_SEAT_RADIUS_KM = 4 * ERROR_FLOOR_KM

VALID_FROM = date(1976, 12, 1)
VALID_TO = date(2008, 5, 19)

# The sixteen states whose plates carry no inset. See the module docstring.
STATES = {
    "assam": "AS", "bihar": "BR", "delhi": "DL", "gujarat": "GJ",
    "haryana": "HR", "himachal-pradesh": "HP", "jammu-kashmir": "JK",
    "jharkhand": "JH", "karnataka": "KA", "kerala": "KL",
    "maharashtra": "MH", "odisha": "OR", "punjab": "PB", "rajasthan": "RJ",
    "uttarakhand": "UK", "west-bengal": "WB",
}

# What the Assam trial measured, carried here so the layer states its own
# accuracy instead of leaving a reader to assume one.
MEASURED_ON_ASSAM = {
    "fitted_on_126_labelled_seats": {"median_iou": 0.871,
                                     "median_centroid_error_m": 665},
    "fitted_on_the_state_outline": {"median_iou": 0.791,
                                    "median_centroid_error_m": 1505},
    "note": "The second is the method used here. The first is unavailable "
            "outside the three states whose pre-2008 map is already known.",
}


def svg_seats(path: Path) -> dict[int, MultiPolygon]:
    """Every path grouped onto its seat: a seat may be drawn in several."""
    text = path.read_text(encoding="utf-8", errors="replace")
    parts: dict[int, list[Polygon]] = defaultdict(list)
    for tag in re.findall(r"<path[^>]*>", text):
        seat = re.search(r'data-ac="(\d+)"', tag)
        draw = re.search(r'\sd="([^"]+)"', tag)
        if not seat or not draw:
            continue
        nums = [float(n) for n in re.findall(r"-?\d+\.?\d*", draw.group(1))]
        points = list(zip(nums[0::2], nums[1::2]))
        if len(points) < 3:
            continue
        polygon = Polygon(points)
        if not polygon.is_valid:
            polygon = polygon.buffer(0)
        if not polygon.is_empty:
            parts[int(seat.group(1))].append(polygon)
    out = {}
    for seat, pieces in parts.items():
        merged = unary_union(pieces)
        out[seat] = (merged if isinstance(merged, MultiPolygon)
                     else MultiPolygon([merged]))
    return out


def by_state(path: Path) -> dict[str, dict[int, Any]]:
    table = pq.read_table(path, columns=["state_code", "seat_no", "geometry"])
    out: dict[str, dict[int, Any]] = defaultdict(dict)
    for row in table.to_pylist():
        out[row["state_code"]][row["seat_no"]] = from_wkb(row["geometry"])
    return out


def outlines_by_state(path: Path) -> dict[str, Any]:
    """The union of every feature in a state, whatever it is keyed by.

    Districts carry no seat number, so they cannot be read with by_state:
    keying on a null seat would keep one district per state and the anchor
    would be a fragment of the outline rather than the whole of it.
    """
    table = pq.read_table(path, columns=["state_code", "geometry"])
    pieces: dict[str, list[Any]] = defaultdict(list)
    for row in table.to_pylist():
        pieces[row["state_code"]].append(from_wkb(row["geometry"]))
    return {code: unary_union(parts) for code, parts in pieces.items()}


def valid(geom):
    return geom if geom.is_valid else make_valid(geom)


def overlap(a, b) -> float:
    union = a.union(b).area
    return a.intersection(b).area / union if union else 0.0


def fit(svg_outline, anchor_outline):
    """Axis-aligned affine from the bounding boxes, then local refinement.

    These plates are drawn north-up, so no rotation term is needed; the y
    scale is negative because SVG y grows downward and latitude grows up.
    """
    sx0, sy0, sx1, sy1 = svg_outline.bounds
    dx0, dy0, dx1, dy1 = anchor_outline.bounds
    matrix = [(dx1 - dx0) / (sx1 - sx0), 0.0, 0.0,
              -(dy1 - dy0) / (sy1 - sy0), 0.0, 0.0]
    matrix[4] = dx0 - matrix[0] * sx0
    matrix[5] = dy1 - matrix[3] * sy0

    best, best_score = matrix, overlap(
        valid(affine_transform(svg_outline, matrix)), anchor_outline)
    steps = [abs(matrix[0]) * 0.02, abs(matrix[0]) * 0.02,
             abs(matrix[3]) * 0.02, abs(matrix[3]) * 0.02,
             abs(matrix[4]) * 0.002, abs(matrix[5]) * 0.002]
    for _ in range(8):
        improved = False
        for i in range(6):
            for direction in (1, -1):
                trial = list(best)
                trial[i] += direction * steps[i]
                score = overlap(
                    valid(affine_transform(svg_outline, trial)),
                    anchor_outline)
                if score > best_score:
                    best, best_score, improved = trial, score, True
        if not improved:
            steps = [s / 2 for s in steps]
    return best, best_score


def build() -> dict[str, Any]:
    anchors = outlines_by_state(ANCHOR)
    tested = by_state(UNDER_TEST) if UNDER_TEST.exists() else {}

    rows: list[dict[str, Any]] = []
    per_state: dict[str, Any] = {}
    skipped: list[dict[str, str]] = []

    for slug, code in sorted(STATES.items()):
        svg_path = SVG_DIR / slug / "map-pre2008.svg"
        if not svg_path.exists() or code not in anchors:
            skipped.append({"state": slug, "why": "no plate or no anchor"})
            continue
        seats = svg_seats(svg_path)
        if not seats:
            skipped.append({"state": slug, "why": "no seats parsed"})
            continue

        svg_outline = valid(unary_union(list(seats.values())))
        anchor_outline = valid(anchors[code])
        matrix, outline_iou = fit(svg_outline, anchor_outline)

        if outline_iou < LEAST_OUTLINE_FIT:
            skipped.append({
                "state": slug, "state_code": code,
                "why": "the state outline could not be fitted",
                "outline_overlap": round(outline_iou, 4),
                "bar": LEAST_OUTLINE_FIT})
            continue

        # Equivalent radius of the median seat, in km, at this latitude.
        lat = anchor_outline.centroid.y
        km2 = (111.32 * math.cos(math.radians(lat))) * 110.574
        radii = sorted(math.sqrt(abs(g.area) * km2 / math.pi)
                       for g in (valid(affine_transform(s, matrix))
                                 for s in seats.values()))
        median_radius = radii[len(radii) // 2]
        if median_radius < LEAST_SEAT_RADIUS_KM:
            skipped.append({
                "state": slug, "state_code": code,
                "why": "its constituencies are smaller than this method's "
                       "error",
                "median_seat_radius_km": round(median_radius, 1),
                "bar_km": LEAST_SEAT_RADIUS_KM})
            continue

        placed = {}
        for seat, geom in seats.items():
            moved = valid(affine_transform(geom, matrix))
            if isinstance(moved, Polygon):
                moved = MultiPolygon([moved])
            placed[seat] = moved

        # Set against the layer this exists to judge.
        comparison = []
        for seat, geom in sorted(placed.items()):
            other = tested.get(code, {}).get(seat)
            if other is None:
                continue
            comparison.append((overlap(geom, valid(other)), seat))
        comparison.sort()
        scores = [c for c, _ in comparison]

        per_state[code] = {
            "slug": slug,
            "seats_drawn": len(placed),
            "outline_overlap_after_fitting": round(outline_iou, 4),
            "compared_with_in_ac_pre2008": len(comparison),
            "agreement_median": (round(statistics.median(scores), 3)
                                 if scores else None),
            "agreement_p10": (round(scores[int(0.1 * len(scores))], 3)
                              if scores else None),
            "seats_below_0_50": [s for v, s in comparison if v < 0.50],
            "worst": ({"seat_no": comparison[0][1],
                       "agreement": round(comparison[0][0], 3)}
                      if comparison else None),
        }

        for seat, geom in sorted(placed.items()):
            rows.append({
                "version_id": str(uuid.uuid5(uuid.NAMESPACE_URL,
                                             f"{SOURCE_ID}/{code}/{seat}")),
                "entity_id": str(uuid.uuid5(uuid.NAMESPACE_URL,
                                            f"ac-pre2008/{code}/{seat}")),
                "state_code": code,
                "unit_type": "ac",
                "name_en": None,
                "name_local": None,
                "aliases": [],
                "seat_no": seat,
                "reservation": "NA",
                "valid_from": VALID_FROM,
                "valid_to": VALID_TO,
                "is_draft": True,
                "method": "georeferenced_from_rendered_cartography",
                "grade": "D",
                "source_id": SOURCE_ID,
                "licence": LICENCE,
                "event_id": None,
                "official_codes": json.dumps({
                    "boundaries_in_slug": slug,
                    "ac_no": seat,
                    "fit": "state outline, axis-aligned affine",
                    "outline_overlap": round(outline_iou, 4),
                    "code_scheme": "boundaries_in",
                }, ensure_ascii=False),
                "geometry": to_wkb(geom),
            })

    table = pa.Table.from_pylist(rows).replace_schema_metadata({
        b"geo": json.dumps({
            "version": "1.1.0", "primary_column": "geometry",
            "columns": {"geometry": {
                "encoding": "WKB", "geometry_types": ["MultiPolygon"],
                "crs": WGS84_PROJJSON}},
        }).encode("utf-8")})
    pq.write_table(table, OUT)

    everything = [v["agreement_median"] for v in per_state.values()
                  if v["agreement_median"] is not None]
    flagged = {code: v["seats_below_0_50"] for code, v in per_state.items()
               if v["seats_below_0_50"]}

    return {
        "reference": "boundaries.in's pre-2008 plates, georeferenced, as a "
                     "second opinion on in-ac-pre2008",
        "generated_by": "pipelines/georeference_boundaries_in.py",
        "source_id": SOURCE_ID,
        "licence": LICENCE,
        "not_committed":
            "Derived from a source held by permission and not "
            "redistributable; gitignored and rebuilt.",
        "features": len(rows),
        "states": len(per_state),
        "what_this_is_for":
            "Checking in-ac-pre2008, which is a third-party digitisation "
            "whose positional accuracy is not established. Two independent "
            "reconstructions of one map bound each other's error where they "
            "agree and localise the doubt where they do not.",
        "what_this_is_not_for":
            "Drawing anything. Every polygon here is fitted out of a "
            "rendered picture and is grade D, is_draft true.",
        "its_own_error_measured_before_it_was_built": MEASURED_ON_ASSAM,
        "the_noise_floor":
            "About a kilometre and a half. A disagreement with in-ac-pre2008 "
            "below roughly 0.2 IoU is this layer's own error and means "
            "nothing; only gross disagreement is evidence about the other "
            "layer.",
        "why_the_anchor_is_in_ac_2008":
            "Fitting onto the layer under test would force agreement and "
            "measure nothing. in-ac-2008 is DataMeet's work and shares no "
            "ancestry with it; the union of a state's seats is the state, "
            "whichever edition drew them.",
        "states_left_out": {
            "andhra-pradesh": 2, "chhattisgarh": 1, "madhya-pradesh": 2,
            "tamil-nadu": 2, "telangana": 1, "uttar-pradesh": 3,
            "why": "these plates carry city insets, drawn at another scale "
                   "and moved on the canvas with the transform baked into "
                   "the coordinates and recorded nowhere",
        },
        "agreement_with_in_ac_pre2008_overall": {
            "median_of_state_medians": (round(statistics.median(everything), 3)
                                        if everything else None),
            "states_measured": len(everything),
        },
        "seats_where_the_two_reconstructions_disagree_grossly": flagged,
        "per_state": per_state,
        "skipped": skipped,
    }


def main() -> None:
    report = build()
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)} - {report['features']} seats "
          f"across {report['states']} states")
    print(f"{'state':6s}{'seats':>7s}{'outline':>9s}{'agree':>8s}"
          f"{'p10':>7s}{'gross':>7s}")
    for code, block in sorted(report["per_state"].items()):
        print(f"{code:6s}{block['seats_drawn']:7d}"
              f"{block['outline_overlap_after_fitting']:9.3f}"
              f"{block['agreement_median'] or 0:8.3f}"
              f"{block['agreement_p10'] or 0:7.3f}"
              f"{len(block['seats_below_0_50']):7d}")
    overall = report["agreement_with_in_ac_pre2008_overall"]
    print(f"\nmedian of state medians: {overall['median_of_state_medians']}")


if __name__ == "__main__":
    main()
