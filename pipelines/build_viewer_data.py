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
AC_REGISTER = ROOT / "schema" / "v0" / "ac_2008_order_register.json"
PC_REGISTER = ROOT / "schema" / "v0" / "pc_2008_order_register.json"
OUT = ROOT / "viewer" / "india.json"
VILLAGE_DIR = ROOT / "viewer" / "villages"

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

    return {
        "ac": ac,
        "pc": pc,
        "meta": {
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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tolerance", type=float, default=TOLERANCE)
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--villages", action="store_true",
                    help="also write one village file per state (about 40 MB in all)")
    args = ap.parse_args(argv)

    data = build(args.tolerance)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    size = out.stat().st_size
    print(
        f"{len(data['ac'])} assembly and {len(data['pc'])} parliamentary seats, "
        f"{data['meta']['villages']:,} villages matched"
    )
    print(f"wrote {out.relative_to(ROOT)} ({size / 1e6:.2f} MB)")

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
