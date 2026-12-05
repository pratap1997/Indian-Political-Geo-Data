"""Build the viewer's data file from the committed layers.

The viewer needs every constituency in one file a browser can parse quickly.
GeoJSON at a drawable tolerance is 7.6 MB for the two layers, most of it
repeated coordinate text, so each ring is written instead as scaled integer
deltas: coordinates multiplied by 10,000 - about 11 metres, finer than the
simplification already applied - and stored as differences from the previous
point. That is 2.8 MB for the same shapes, and the viewer rebuilds absolute
degrees once on load.

The output is derived entirely from files that are committed, so it is built
rather than stored, like the village-to-parliamentary crosswalk.
"""

from __future__ import annotations

import argparse
import collections
import glob
import json
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
AC_LAYER = ROOT / "boundaries" / "in" / "in_ac_2008.parquet"
PC_LAYER = ROOT / "boundaries" / "in" / "in_pc_2008.parquet"
DISTRICT_LAYER = ROOT / "boundaries" / "in" / "in_district_2011.parquet"
AC_REGISTER = ROOT / "schema" / "v0" / "ac_2008_order_register.json"
PC_REGISTER = ROOT / "schema" / "v0" / "pc_2008_order_register.json"
OUT = ROOT / "viewer" / "india.json"
VILLAGE_DIR = ROOT / "viewer" / "villages"
DISTRICT_DIR = ROOT / "viewer" / "districts"

# Every census the archive holds districts for. 1941-1991 come from the
# historical snapshots, which are rebuild-on-demand and may simply be absent;
# 2001 and 2011 are committed. A year is written only if its layer is there, so
# a checkout that has never run the historical ingest still builds a viewer.
DISTRICT_YEARS = (1941, 1951, 1961, 1971, 1981, 1991, 2001, 2011)

# Which publisher each year comes from, because one of them imposes a condition
# on anyone who shows it. India State Stories grants no redistribution right
# and requires acknowledgement, so the viewer has to name it on screen whenever
# one of its years is drawn - and these files must never be published.
DISTRICT_SOURCE = {
    2001: ("DataMeet", "CC BY 4.0", False),
    2011: ("DataMeet", "CC BY 4.0", False),
}
HISTORICAL_SOURCE = (
    "India State Stories, from the Administrative Atlas of India",
    "No redistribution right; attribution required",
    True,
)

# Villages are drawn far closer in than constituencies, so they keep more
# detail - about 220 m - and are written one file per state, fetched only when
# someone asks to see them. All of them in one file would be some 40 MB.
VILLAGE_TOLERANCE = 0.002

# About 650 m at this latitude: coarse enough to halve the file, fine enough
# that a seat keeps its recognisable shape on a screen-sized map.
TOLERANCE = 0.006
SCALE = 10_000


class ViewerBuildError(RuntimeError):
    """Raised when an input the viewer needs is missing."""


def rings(geom: Any, tolerance: float) -> list[list[tuple[float, float]]]:
    """Exterior rings of a simplified geometry, holes dropped."""
    simplified = geom.simplify(tolerance, preserve_topology=True)
    polys = [simplified] if simplified.geom_type == "Polygon" else list(simplified.geoms)
    out = []
    for poly in polys:
        if poly.is_empty:
            continue
        coords = list(poly.exterior.coords)
        if len(coords) >= 4:
            out.append(coords)
    return out


def pack(coords: list[tuple[float, float]]) -> list[int]:
    """Scaled integer deltas, which is what makes the file small enough."""
    out: list[int] = []
    px = py = 0
    for x, y in coords:
        X, Y = round(x * SCALE), round(y * SCALE)
        out.append(X - px)
        out.append(Y - py)
        px, py = X, Y
    return out


def load_layer(path: Path, columns: list[str]) -> list[dict[str, Any]]:
    if not path.exists():
        raise ViewerBuildError(f"missing {path.relative_to(ROOT)}")
    return pq.read_table(path, columns=columns).to_pylist()


def village_counts() -> collections.Counter:
    """Villages per assembly seat, taking each village's largest overlap.

    Counted against the state the SEAT belongs to, not the state the village
    is in. They differ for Telangana: its villages match seats of undivided
    Andhra Pradesh, because the 2008 order predates the bifurcation and the
    assembly layer files all 294 of those seats under AP. Keying on the
    village's own state instead left Telangana's 10,718 villages counted
    against a state that has no seats in the layer, so every Telangana-area
    seat showed no villages at all.
    """
    counts: collections.Counter = collections.Counter()
    for f in glob.glob(str(ROOT / "boundaries" / "*" / "*crosswalk_village_ac_2008.parquet")):
        table = pq.read_table(f)
        has_seat_state = "to_seat_state_code" in table.column_names
        for r in table.to_pylist():
            if not r["is_dominant"]:
                continue
            state = (
                r.get("to_seat_state_code") or r["state_code"]
                if has_seat_state
                else r["state_code"]
            )
            counts[(state, r["to_seat_no"])] += 1
    return counts



def fold_name(name: str) -> str:
    import re

    return re.sub(r"[^a-z0-9]", "", str(name or "").lower())


def link_districts(
    districts: list[dict[str, Any]], ac: list[dict[str, Any]]
) -> dict[str, int]:
    """Count assembly seats per district, by matching the order's district name.

    The two do not share a key. The district layer is the 2011 census; the
    district against each seat is whatever the 2008 order called it, and the
    names differ both in transliteration (Bardhaman for Barddhaman, Ahmedabad
    for Ahmadabad) and in substance, since districts have been split and
    renamed since. So names are matched exactly first and then within an edit
    distance of two, which links 94.1% of seats; the rest are left unlinked
    rather than forced onto a neighbour.
    """
    from pipelines.build_village_pc_crosswalk import edit_distance

    by_state: dict[str, list[tuple[str, str]]] = collections.defaultdict(list)
    for d in districts:
        by_state[d["s"]].append((fold_name(d["m"]), d["s"] + ":" + str(d["n"])))

    counts: collections.Counter = collections.Counter()
    for seat in ac:
        name = seat.get("d")
        if not name:
            continue
        target = fold_name(name)
        candidates = by_state.get(seat["s"], [])
        key = next((k for f, k in candidates if f == target), None)
        if key is None:
            best, best_d = None, 99
            for f, k in candidates:
                dist = edit_distance(target, f)
                if dist < best_d:
                    best_d, best = dist, k
                    best_f = f
            if best is not None and best_d <= 2 and min(len(target), len(best_f)) >= 5:
                key = best
        if key is not None:
            counts[key] += 1
    return dict(counts)


def build(tolerance: float = TOLERANCE) -> dict[str, Any]:
    from shapely import from_wkb

    ac_rows = load_layer(
        AC_LAYER, ["state_code", "seat_no", "name_en", "reservation", "geometry"]
    )
    pc_rows = load_layer(PC_LAYER, ["state_code", "seat_no", "name_en", "geometry"])

    def shape_feature(row: dict[str, Any], with_reservation: bool) -> dict[str, Any] | None:
        rr = rings(from_wkb(row["geometry"]), tolerance)
        if not rr:
            return None
        f = {
            "s": row["state_code"],
            "n": row["seat_no"],
            "m": row["name_en"],
            "g": [pack(c) for c in rr],
        }
        if with_reservation:
            f["r"] = row["reservation"]
        return f

    ac = [f for f in (shape_feature(r, True) for r in ac_rows) if f]
    pc = [f for f in (shape_feature(r, False) for r in pc_rows) if f]

    districts: list[dict[str, Any]] = []
    if DISTRICT_LAYER.exists():
        rows = load_layer(
            DISTRICT_LAYER, ["state_code", "name_en", "geometry"]
        )
        for i, r in enumerate(rows, start=1):
            r = dict(r)
            r["seat_no"] = i
            f = shape_feature(r, False)
            if f:
                districts.append(f)

    # Attributes the geometry does not carry: district and the parliamentary
    # seat come from the order, village counts from the crosswalk.
    district: dict[tuple[str, int], str] = {}
    if AC_REGISTER.exists():
        register = json.loads(AC_REGISTER.read_text(encoding="utf-8"))["register"]
        for state, seats in register.items():
            for c in seats:
                if c.get("district"):
                    district[(state, c["seat_no"])] = c["district"]

    ac_to_pc: dict[tuple[str, int], int] = {}
    if PC_REGISTER.exists():
        register = json.loads(PC_REGISTER.read_text(encoding="utf-8"))["register"]
        for state, pcs in register.items():
            for p in pcs:
                for a in p["assembly_constituencies"]:
                    ac_to_pc[(state, a)] = p["pc_no"]

    counts = village_counts()
    villages = 0
    for f in ac:
        key = (f["s"], f["n"])
        f["v"] = counts.get(key, 0)
        villages += f["v"]
        if key in district:
            f["d"] = district[key]
        if key in ac_to_pc:
            f["p"] = ac_to_pc[key]

    # After the seats carry their district, not before: the link is made on
    # that name.
    seats_in_district = link_districts(districts, ac)
    for f in districts:
        f["a"] = seats_in_district.get(f["s"] + ":" + str(f["n"]), 0)

    return {
        "ac": ac,
        "pc": pc,
        "district": districts,
        "meta": {
            "district_note": (
                "Districts are the 2011 census layer. The seat count on each is "
                "the number of assembly constituencies the 2008 order places in "
                "a district of that name, matched by name across two sources of "
                "different vintage - 94.1% of seats link, and the rest are left "
                "unlinked rather than forced onto a neighbour."
            ),
            "states": sorted({f["s"] for f in ac}),
            "villages": villages,
            "tolerance_degrees": tolerance,
            "coordinate_scale": SCALE,
        },
    }



def build_villages(tolerance: float = VILLAGE_TOLERANCE) -> list[dict[str, Any]]:
    """One file per state: every village, tagged with the seat it falls in.

    Written separately from the constituency file because the two are used at
    different moments. A viewer opens on constituencies and only wants
    villages once a state has been chosen, by which point fetching a few
    megabytes for that state alone is reasonable.
    """
    from shapely import from_wkb

    VILLAGE_DIR.mkdir(parents=True, exist_ok=True)
    built: list[dict[str, Any]] = []
    for layer in sorted((ROOT / "boundaries").glob("*/*_village_soi.parquet")):
        code = layer.parent.name.upper()
        crosswalk = layer.parent / f"{code.lower()}_crosswalk_village_ac_2008.parquet"
        seat_of: dict[str, int] = {}
        if crosswalk.exists():
            cw = pq.read_table(
                crosswalk, columns=["from_version", "to_seat_no", "is_dominant"]
            ).to_pylist()
            for r in cw:
                if r["is_dominant"]:
                    seat_of[r["from_version"]] = r["to_seat_no"]

        rows = pq.read_table(
            layer, columns=["version_id", "name_en", "geometry"]
        ).to_pylist()
        feats = []
        for r in rows:
            rr = rings(from_wkb(r["geometry"]), tolerance)
            if not rr:
                continue
            f: dict[str, Any] = {"m": r["name_en"], "g": [pack(c) for c in rr]}
            seat = seat_of.get(r["version_id"])
            if seat is not None:
                f["a"] = seat
            feats.append(f)
        out = VILLAGE_DIR / f"{code}.json"
        out.write_text(
            json.dumps({"state": code, "villages": feats}, separators=(",", ":")),
            encoding="utf-8",
        )
        built.append(
            {"state": code, "villages": len(feats), "mb": round(out.stat().st_size / 1e6, 2)}
        )
        print(f"  {code}: {len(feats):>7,} villages  {built[-1]['mb']:>6} MB")
    return built


def build_district_years(
    seats_by_district: dict[str, int] | None = None,
    tolerance: float = TOLERANCE,
) -> list[dict[str, Any]]:
    """One file per census year, so the viewer can run a slider over districts.

    The years are not equivalent and the viewer must not imply they are. 2011
    is the only one whose districts are linked to assembly seats, and the
    1941-1991 geometry carries a fixed error of about 3.7 km, measured against
    the 2001 official vector - which is why each year's file states its own
    source, licence and caveat rather than leaving the page to generalise.

    Written separately from india.json for two reasons: the historical years
    may not be built at all, and they may not be redistributed, so they have to
    be a thing the page asks for rather than a thing it carries.
    """
    from shapely import from_wkb

    DISTRICT_DIR.mkdir(parents=True, exist_ok=True)
    seats = seats_by_district or {}
    built: list[dict[str, Any]] = []

    for year in DISTRICT_YEARS:
        layer = ROOT / "boundaries" / "in" / f"in_district_{year}.parquet"
        if not layer.exists():
            continue
        spare_layer = ROOT / "boundaries" / "in" / f"in_district_{year}_unassigned.parquet"

        publisher, licence, restricted = DISTRICT_SOURCE.get(year, HISTORICAL_SOURCE)

        feats: list[dict[str, Any]] = []
        for path, unnamed in ((layer, False), (spare_layer, True)):
            if not path.exists():
                continue
            cols = ["state_code", "name_en", "official_codes", "geometry"]
            for i, row in enumerate(pq.read_table(path, columns=cols).to_pylist(), start=1):
                rr = rings(from_wkb(row["geometry"]), tolerance)
                if not rr:
                    continue
                f: dict[str, Any] = {
                    "s": row["state_code"],
                    "n": (10000 if unnamed else 0) + i,
                    "m": row["name_en"],
                    "g": [pack(c) for c in rr],
                }
                if unnamed:
                    f["u"] = 1
                try:
                    oc = json.loads(row["official_codes"] or "{}")
                except (TypeError, ValueError):
                    oc = {}
                # The historical parent is the whole point of the early years:
                # in 1941 there were no states, and a district sat under a
                # province or a princely agency. For 2001 and 2011 the same
                # field holds nothing but the modern state's own name, which
                # the state code already says, so it is left out.
                if restricted and oc.get("state_name_en"):
                    f["h"] = oc["state_name_en"]
                share = oc.get("modern_state_share")
                if isinstance(share, (int, float)) and share < 0.75:
                    f["q"] = round(float(share), 3)
                feats.append(f)

        if year == 2011:
            # Only 2011 has a link to the 2008 order, built elsewhere in this
            # module. Carrying it on other years would invite the reader to
            # read a 1961 district as holding 2008 seats.
            for f in feats:
                n = seats.get(f["s"] + ":" + fold_name(f["m"]))
                if n:
                    f["a"] = n

        named = [f for f in feats if not f.get("u")]
        payload = {
            "year": year,
            "valid_from": f"{year}-03-01",
            "districts": len(named),
            "unassigned": len(feats) - len(named),
            # Only 2011 carries a link to the 2008 order's seats. The viewer
            # needs to know the difference between "matched and found nothing"
            # and "never matched": without this flag it showed every 2001
            # district as unlinked, which reads as a failed join rather than a
            # join that was never attempted.
            "linked": any("a" in f for f in feats),
            "publisher": publisher,
            "licence": licence,
            "restricted": restricted,
            "caveat": (
                "Digitised from a census atlas: boundaries sit a median 3.7 km from "
                "an official vector's, so this is the shape of a district, not its "
                "extent. Not for area or point-in-polygon."
                if restricted
                else "Official vector, grade B."
            ),
            "features": feats,
        }
        out = DISTRICT_DIR / f"{year}.json"
        out.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        built.append(
            {
                "year": year,
                "districts": len(named),
                "unassigned": len(feats) - len(named),
                "restricted": restricted,
                "mb": round(out.stat().st_size / 1e6, 2),
            }
        )
        print(
            f"  {year}: {len(named):>4} districts"
            + (f" + {len(feats) - len(named)} unassigned" if len(feats) > len(named) else "")
            + f"  {built[-1]['mb']:>5} MB"
            + ("  [attribution required]" if restricted else "")
        )
    return built


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tolerance", type=float, default=TOLERANCE)
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--villages", action="store_true",
                    help="also write one village file per state (about 40 MB in all)")
    ap.add_argument("--districts", action="store_true",
                    help="also write one district file per census year, 1941-2011, "
                         "for the viewer's year slider")
    args = ap.parse_args(argv)

    data = build(args.tolerance)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    size = out.stat().st_size
    linked = sum(f.get("a", 0) for f in data["district"])
    print(
        f"{len(data['ac'])} assembly and {len(data['pc'])} parliamentary seats, "
        f"{len(data['district'])} districts, {data['meta']['villages']:,} villages matched"
    )
    print(f"  {linked} assembly seats linked to a district by name")
    print(f"wrote {out.relative_to(ROOT)} ({size / 1e6:.2f} MB)")

    if args.districts:
        print("district years:")
        seats = {
            f["s"] + ":" + fold_name(f["m"]): f["a"]
            for f in data["district"]
            if f.get("a")
        }
        years = build_district_years(seats, args.tolerance)
        index = {
            str(y["year"]): {
                "districts": y["districts"],
                "unassigned": y["unassigned"],
                "restricted": y["restricted"],
                "mb": y["mb"],
            }
            for y in years
        }
        (DISTRICT_DIR / "index.json").write_text(
            json.dumps(index, separators=(",", ":")), encoding="utf-8")
        restricted = [str(y["year"]) for y in years if y["restricted"]]
        print(
            f"wrote {len(years)} year files and an index "
            f"({sum(y['mb'] for y in years):.1f} MB in all)"
        )
        if restricted:
            print(
                f"  {', '.join(restricted)} may not be redistributed: do not publish "
                f"viewer/districts/ - see sources/in/sources.yaml"
            )

    if args.villages:
        print("village layers:")
        built = build_villages()
        index = {b["state"]: {"villages": b["villages"], "mb": b["mb"]} for b in built}
        (VILLAGE_DIR / "index.json").write_text(
            json.dumps(index, separators=(",", ":")), encoding="utf-8")
        total = sum(b["mb"] for b in built)
        print(f"wrote {len(built)} state files and an index ({total:.1f} MB in all)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
