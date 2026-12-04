"""Map villages to parliamentary constituencies, two independent ways.

There are two routes from a village to its parliamentary seat, and the point
of building both is that they can disagree.

  composed  village -> assembly constituency, by area, then assembly ->
            parliamentary, by the Delimitation Order's own Table B. Half of
            this is geometry and half is law.

  spatial   village -> parliamentary constituency directly, by area against
            the parliamentary boundary layer. All geometry, and it never
            consults the order.

They share the village layer and nothing else: the composed route depends on
the assembly layer and the order, the spatial route on the parliamentary
layer. So where they agree, three independently produced datasets agree, and
where they disagree one of them is wrong in a way neither could reveal alone.
That disagreement rate is the output worth having; the crosswalk itself is
almost a by-product.

A caution about Andhra Pradesh and Telangana. The order predates the 2014
bifurcation, so its Andhra Pradesh is the undivided state with 42
parliamentary seats numbered 1 to 42. The geometry layer is a 2019 release and
splits those into Andhra Pradesh 25 and Telangana 17, renumbered within each.
The two routes therefore cannot be compared by seat number anywhere in the
country without silently mismatching those 42, so the comparison is made on
folded seat names throughout.
"""

from __future__ import annotations

import argparse
import json
import re
import time
import uuid
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from pipelines.crs import INDIA_AEA, WGS84_PROJJSON
from pipelines.states import UnknownStateError, resolve_state

ROOT = Path(__file__).resolve().parent.parent
PC_LAYER = ROOT / "boundaries" / "in" / "in_pc_2008.parquet"
PC_ORDER = ROOT / "schema" / "v0" / "pc_2008_order_register.json"
REPORT_PATH = ROOT / "docs" / "village_pc_crosswalk_report.json"

METHOD = "composed_area_and_schedule"
GRADE = "D"
MIN_SHARE = 0.005

# Telangana's villages were crosswalked against undivided Andhra Pradesh's
# assembly seats, so their parliamentary seats come from the same schedule.
PREDECESSOR = {"TG": "AP"}


class ComposeError(RuntimeError):
    """Raised when an input is missing or does not look as expected."""


def fold(name: str) -> str:
    """Fold a seat name for comparison across two independent sources."""
    n = re.sub(r"\((sc|st|bl)\)", "", str(name or "").lower())
    return re.sub(r"[^a-z0-9]", "", n)


def edit_distance(a: str, b: str) -> int:
    """Levenshtein distance, for deciding whether two spellings are one name."""
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(
                min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            )
        prev = cur
    return prev[-1]


DIRECTIONS = ("north", "south", "east", "west", "central", "rural", "urban")


def directions(name: str) -> frozenset[str]:
    """Directional qualifiers in a seat name, which distinguish siblings."""
    low = str(name or "").lower()
    return frozenset(d for d in DIRECTIONS if re.search(rf"\b{d}\b", low))


def same_seat(a: str, b: str) -> bool:
    """Do these two names refer to the same seat, allowing for truncation?

    On a handful of states' Table B pages the columns interleave and the seat
    name is cut short - the order yields "Nainital-Udham" where the boundary
    layer has "Nainital-Udhamsingh Nagar". Treating a prefix as a match keeps
    the audit measuring what it is for, which is whether the two routes land
    on the same constituency, rather than how cleanly the name parsed. Strict
    equality is reported alongside so the distinction stays visible.
    """
    x, y = fold(a), fold(b)
    if not x or not y:
        return False
    # Directional qualifiers separate sibling seats and must agree exactly.
    # Without this, "North Goa" and "South Goa" fold to within two characters
    # of each other and match, and a name truncated to "ARUNACHAL" prefixes
    # both "Arunachal West" and "Arunachal East" - so a parse failure would
    # have been counted as agreement with whichever seat it landed on.
    if directions(a) != directions(b):
        return False
    if x == y:
        return True
    short, long = (x, y) if len(x) <= len(y) else (y, x)
    if len(short) >= 5 and long.startswith(short):
        return True
    # Transliteration varies between the order and the boundary layer -
    # Hassan and Haasan, Chikkballapur and Chikballapur, Davanagere and
    # Davangere - and in Karnataka alone those five spellings accounted for
    # 6,861 of 6,906 apparent disagreements. Two spellings within a couple of
    # characters of each other are one seat, not two.
    return len(short) >= 6 and edit_distance(x, y) <= 2


def stable_uuid(key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"https://ipgc.in/cw/{key}"))


def load_ac_to_pc() -> dict[str, dict[int, dict[str, Any]]]:
    """Assembly seat -> parliamentary seat, from the order's Table B."""
    if not PC_ORDER.exists():
        raise ComposeError(
            f"missing {PC_ORDER}; run python -m pipelines.parse_delimitation_order"
        )
    register = json.loads(PC_ORDER.read_text(encoding="utf-8"))["register"]
    out: dict[str, dict[int, dict[str, Any]]] = {}
    for state, pcs in register.items():
        mapping: dict[int, dict[str, Any]] = {}
        for pc in pcs:
            for ac_no in pc["assembly_constituencies"]:
                mapping[ac_no] = {
                    "pc_no": pc["pc_no"],
                    "pc_name": pc["name_en"],
                    "pc_reservation": pc["reservation"],
                }
        out[state] = mapping
    return out


def load_pcs(state_code: str) -> list[dict[str, Any]]:
    """Projected parliamentary geometry for one state."""
    import pyproj
    from shapely import from_wkb, transform

    table = pq.read_table(
        PC_LAYER, columns=["version_id", "state_code", "seat_no", "name_en", "geometry"]
    )
    transformer = pyproj.Transformer.from_crs("EPSG:4326", INDIA_AEA, always_xy=True)
    out: list[dict[str, Any]] = []
    for vid, st, seat, name, wkb in zip(
        table["version_id"].to_pylist(),
        table["state_code"].to_pylist(),
        table["seat_no"].to_pylist(),
        table["name_en"].to_pylist(),
        table["geometry"].to_pylist(),
    ):
        if st != state_code:
            continue
        geom = from_wkb(wkb)
        out.append(
            {
                "version_id": vid,
                "seat_no": seat,
                "name_en": name,
                "geom": transform(
                    geom,
                    lambda c: list(zip(*transformer.transform(c[:, 0], c[:, 1]))),
                ),
            }
        )
    return out


SCHEMA = pa.schema(
    [
        ("crosswalk_id", pa.string()),
        ("from_version", pa.string()),
        ("from_name", pa.string()),
        ("from_lgd_village_code", pa.string()),
        ("state_code", pa.string()),
        ("pc_no_order", pa.int32()),
        ("pc_name_order", pa.string()),
        ("pc_seat_state_code", pa.string()),
        ("area_share", pa.float64()),
        ("is_dominant", pa.bool_()),
        ("pc_name_spatial", pa.string()),
        ("routes_agree", pa.bool_()),
        ("method", pa.string()),
        ("grade", pa.string()),
        ("source_id", pa.string()),
    ]
)


def compose_state(state_code: str, ac_to_pc: dict[str, dict[int, dict[str, Any]]],
                  spatial: bool = True) -> dict[str, Any]:
    """Build both routes for one state and compare them."""
    from shapely import STRtree, from_wkb, transform
    from shapely.validation import make_valid
    import pyproj

    cw_path = (
        ROOT / "boundaries" / state_code.lower()
        / f"{state_code.lower()}_crosswalk_village_ac_2008.parquet"
    )
    if not cw_path.exists():
        return {"state_code": state_code, "skipped": "no village-to-AC crosswalk"}

    seat_state = PREDECESSOR.get(state_code, state_code)
    mapping = ac_to_pc.get(seat_state, {})
    if not mapping:
        return {
            "state_code": state_code,
            "skipped": f"no AC-to-PC mapping for {seat_state} in the order",
        }

    cw = pq.read_table(cw_path).to_pylist()
    # Fold the village's assembly shares onto parliamentary seats: two
    # assembly seats of one parliamentary seat contribute to the same total.
    by_village: dict[str, dict[str, Any]] = {}
    unmapped_acs: set[int] = set()
    for row in cw:
        pc = mapping.get(row["to_seat_no"])
        if pc is None:
            unmapped_acs.add(row["to_seat_no"])
            continue
        v = by_village.setdefault(
            row["from_version"],
            {
                "name": row["from_name"],
                "lgd": row["from_lgd_village_code"],
                "shares": defaultdict(float),
                "names": {},
            },
        )
        v["shares"][pc["pc_no"]] += row["area_share"]
        v["names"][pc["pc_no"]] = pc["pc_name"]

    # The spatial route, which never looks at the order.
    spatial_pc: dict[str, str] = {}
    layer_names: list[str] = []
    if spatial:
        pcs = load_pcs(state_code)
        layer_names = [p["name_en"] for p in pcs]
        if pcs:
            tree = STRtree([p["geom"] for p in pcs])
            vill_path = (
                ROOT / "boundaries" / state_code.lower()
                / f"{state_code.lower()}_village_soi.parquet"
            )
            if vill_path.exists():
                transformer = pyproj.Transformer.from_crs(
                    "EPSG:4326", INDIA_AEA, always_xy=True
                )
                vt = pq.read_table(vill_path, columns=["version_id", "geometry"])
                for vid, wkb in zip(
                    vt["version_id"].to_pylist(), vt["geometry"].to_pylist()
                ):
                    if vid not in by_village:
                        continue
                    g = from_wkb(wkb)
                    if not g.is_valid:
                        g = make_valid(g)
                    g = transform(
                        g,
                        lambda c: list(zip(*transformer.transform(c[:, 0], c[:, 1]))),
                    )
                    best, best_area = None, 0.0
                    for i in tree.query(g):
                        p = pcs[int(i)]
                        if p["geom"].covers(g):
                            best, best_area = p, float("inf")
                            break
                        try:
                            a = g.intersection(p["geom"]).area
                        except Exception:  # noqa: BLE001
                            continue
                        if a > best_area:
                            best, best_area = p, a
                    if best is not None:
                        spatial_pc[vid] = best["name_en"]

    rows: list[dict[str, Any]] = []
    agree = disagree = unchecked = exact = unverified_name = 0
    for vid, v in by_village.items():
        total = sum(v["shares"].values()) or 1.0
        best_pc = max(v["shares"].items(), key=lambda kv: kv[1])[0]
        sp = spatial_pc.get(vid)
        for pc_no, share in sorted(v["shares"].items()):
            dominant = pc_no == best_pc
            agrees = None
            if dominant and sp is not None:
                order_name = v["names"][pc_no]
                # If the order's parsed name matches no seat in the boundary
                # layer at all, the name itself failed to parse and the row
                # says nothing about geometry. Counting it as a disagreement
                # blames the maps for a defect in reading a PDF: Jharkhand's
                # page 174 interleaves its columns so badly that five seats
                # ended up named after a fragment of another seat's extent.
                known = any(same_seat(order_name, ln) for ln in layer_names)
                if not known:
                    unverified_name += 1
                    agrees = None
                else:
                    agrees = same_seat(sp, order_name)
                    if agrees:
                        agree += 1
                        if fold(sp) == fold(order_name):
                            exact += 1
                    else:
                        disagree += 1
            elif dominant:
                unchecked += 1
            rows.append(
                {
                    "crosswalk_id": stable_uuid(f"{vid}/pc/{seat_state}/{pc_no}"),
                    "from_version": vid,
                    "from_name": v["name"],
                    "from_lgd_village_code": v["lgd"],
                    "state_code": state_code,
                    "pc_no_order": pc_no,
                    "pc_name_order": v["names"][pc_no],
                    "pc_seat_state_code": seat_state,
                    "area_share": round(min(share / max(total, 1e-9), 1.0), 6),
                    "is_dominant": dominant,
                    "pc_name_spatial": sp if dominant else None,
                    "routes_agree": agrees,
                    "method": METHOD,
                    "grade": GRADE,
                    "source_id": (
                        "nwic-soi-village-boundaries+datameet-maps-in-ac-2008"
                        "+eci-delimitation-order-2008"
                    ),
                }
            )

    out = ROOT / "boundaries" / state_code.lower() / (
        f"{state_code.lower()}_crosswalk_village_pc_2008.parquet"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    table = pa.table(
        {f.name: pa.array([r[f.name] for r in rows], f.type) for f in SCHEMA},
        schema=SCHEMA,
    )
    table = table.replace_schema_metadata(
        {
            **(table.schema.metadata or {}),
            b"geo": json.dumps(
                {"version": "1.1.0", "primary_column": None, "columns": {}}
            ).encode("utf-8"),
        }
    )
    pq.write_table(table, out, compression="zstd")

    checked = agree + disagree
    return {
        "state_code": state_code,
        "pc_seat_state_code": seat_state,
        "villages": len(by_village),
        "links": len(rows),
        "villages_split_across_pcs": sum(
            1 for v in by_village.values() if len(v["shares"]) > 1
        ),
        "assembly_seats_with_no_pc": sorted(unmapped_acs)[:20],
        "routes_compared": checked,
        "routes_agree": agree,
        "routes_agree_exact_name": exact,
        "order_name_not_in_boundary_layer": unverified_name,
        "routes_disagree": disagree,
        "agreement_pct": round(100.0 * agree / checked, 1) if checked else None,
        "no_spatial_answer": unchecked,
        "file": str(out.relative_to(ROOT)).replace("\\", "/"),
        "size_mb": round(out.stat().st_size / 1e6, 2),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("states", nargs="*")
    ap.add_argument("--no-spatial", action="store_true",
                    help="skip the independent spatial route and its audit")
    args = ap.parse_args(argv)

    ac_to_pc = load_ac_to_pc()
    if args.states:
        try:
            codes = [resolve_state(s).state_code for s in args.states]
        except UnknownStateError as exc:
            print(f"unknown state: {exc}")
            return 1
    else:
        codes = sorted(
            p.parent.name.upper()
            for p in (ROOT / "boundaries").glob(
                "*/*_crosswalk_village_ac_2008.parquet"
            )
        )

    reports = []
    for code in codes:
        started = time.time()
        try:
            rep = compose_state(code, ac_to_pc, spatial=not args.no_spatial)
        except Exception as exc:  # noqa: BLE001 - one state must not end the run
            print(f"{code}: {type(exc).__name__}: {exc}")
            reports.append({"state_code": code, "error": f"{type(exc).__name__}: {exc}"})
            continue
        rep["seconds"] = round(time.time() - started, 1)
        reports.append(rep)
        if rep.get("skipped"):
            print(f"{code}: {rep['skipped']}")
            continue
        print(
            f"{code}: {rep['links']:>7,} links, {rep['villages']:>7,} villages, "
            f"routes agree {rep['agreement_pct']}% of {rep['routes_compared']:,} "
            f"({rep['seconds']}s)"
        )

    built = [r for r in reports if not r.get("skipped") and not r.get("error")]
    checked = sum(r["routes_compared"] for r in built)
    agreed = sum(r["routes_agree"] for r in built)
    totals = {
        "states": len(built),
        "routes_agree_exact_name": sum(
            r.get("routes_agree_exact_name", 0) for r in built
        ),
        "order_name_not_in_boundary_layer": sum(
            r.get("order_name_not_in_boundary_layer", 0) for r in built
        ),
        "villages": sum(r["villages"] for r in built),
        "links": sum(r["links"] for r in built),
        "routes_compared": checked,
        "routes_agree": agreed,
        "agreement_pct": round(100.0 * agreed / checked, 1) if checked else None,
        "size_mb": round(sum(r["size_mb"] for r in built), 1),
    }
    REPORT_PATH.write_text(
        json.dumps(
            {
                "reference": (
                    "Villages to parliamentary constituencies, composed from the "
                    "village-to-assembly crosswalk and the Delimitation Order's "
                    "Table B, and audited against an independent spatial join"
                ),
                "generated": date.today().isoformat(),
                "method": METHOD,
                "grade": GRADE,
                "audit": (
                    "routes_agree counts villages where the composed route "
                    "(area to assembly seat, then the order's schedule) and the "
                    "spatial route (area straight to the parliamentary layer) "
                    "name the same seat. The two share only the village layer, "
                    "so agreement is a check across three independently "
                    "produced datasets. Compared on folded seat names, not "
                    "numbers: the order predates the 2014 bifurcation and "
                    "numbers Andhra Pradesh's 42 seats as one undivided state, "
                    "where the geometry layer splits them into 25 and 17."
                ),
                "totals": totals,
                "states": reports,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"\ntotals: {json.dumps(totals)}")
    print(f"wrote {REPORT_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
