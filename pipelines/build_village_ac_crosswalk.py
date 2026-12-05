"""Map villages to assembly constituencies, by area.

This is the join the archive was built to make possible. Villages are where
administrative data lives - population, land use, schemes, the LGD hierarchy -
and constituencies are where political outcomes live. Neither source knows
about the other, so the link has to be computed from geometry.

Method
------
For each village, the share of its area falling inside each constituency.
Areas are measured in India Albers Equal Area, never in degrees. A village
wholly inside one seat gets a single row with area_share 1.0, which is the
overwhelmingly common case and is detected with a `covers` test rather than an
intersection, because intersecting two detailed polygons to learn something a
containment test already settled is the difference between minutes and hours
at this scale.

What this crosswalk is not
--------------------------
It is an estimate, and it inherits every defect of both inputs, so it is graded
D and each row says why.

The constituency layer is the 2008 delimitation and is known to be incomplete.
Twenty-four seats are absent. In Gujarat the territory of twenty Ahmedabad and
Surat seats sits in the unassigned layer, so villages there match no seat at
all - visible, at least. Madhya Pradesh is worse: the four missing Indore seats
had their territory absorbed into five neighbouring polygons, so a village in
inner Indore will match a seat that is positively WRONG rather than missing.
Those five seats are flagged on every row they produce.

The two inputs also have different vintages. The village layer is Survey of
India with no published date; the constituency layer is the 2008 order. A
village created or redrawn since will still be matched, because geometry does
not know it is out of date. The crosswalk is a spatial statement about two
particular files, not a legal statement about which seat a village votes in.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from pipelines.crs import INDIA_AEA
from pipelines.states import UnknownStateError, resolve_state

ROOT = Path(__file__).resolve().parent.parent
AC_LAYER = ROOT / "boundaries" / "in" / "in_ac_2008.parquet"
GAPS_PATH = ROOT / "schema" / "v0" / "ac_2008_gaps.json"
REPORT_PATH = ROOT / "docs" / "village_ac_crosswalk_report.json"

METHOD = "area_weighted"
GRADE = "D"
# Below this the overlap is a sliver from imperfect edges in two independently
# drawn layers, not a real division of a village between two seats.
MIN_SHARE = 0.005

# States whose 2008 constituencies are filed under a predecessor's code because
# the state did not exist when the order was made. in-ac-2008 holds 294 seats
# under AP - the undivided Andhra Pradesh total of 175 plus 119 - and nothing
# under TG, so a Telangana village has no seat of its own to match. Matching it
# against the predecessor's seats is the correct answer and is recorded as such
# on every row, rather than leaving an entire state out of the crosswalk.
PREDECESSOR_AC_STATE = {
    "TG": ("AP", "Telangana was formed in 2014 from Andhra Pradesh; the 2008 "
                 "delimitation predates it, so these seats are filed under AP."),
}


class CrosswalkError(RuntimeError):
    """Raised when an input is missing or does not look as expected."""


def stable_uuid(key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"https://ipgc.in/cw/{key}"))


def absorbing_seats() -> dict[str, set[int]]:
    """Seats known to hold territory belonging to a constituency that is absent.

    A village matching one of these is attributed to a seat that is too large,
    so the answer may be confidently wrong rather than merely uncertain. That
    is worth a flag on the row, not a footnote in a readme.
    """
    if not GAPS_PATH.exists():
        return {}
    out: dict[str, set[int]] = {}
    for gap in json.loads(GAPS_PATH.read_text(encoding="utf-8"))["gaps"]:
        if gap.get("failure_mode") != "absorbed_into_neighbours":
            continue
        out.setdefault(gap["state_code"], set()).update(gap.get("absorbing_seats", []))
    return out


def load_acs(state_code: str) -> list[dict[str, Any]]:
    """Projected constituency geometry for one state."""
    from shapely import from_wkb, transform
    import pyproj

    if not AC_LAYER.exists():
        raise CrosswalkError(f"missing {AC_LAYER}")
    table = pq.read_table(
        AC_LAYER, columns=["version_id", "state_code", "seat_no", "name_en", "geometry"]
    )
    transformer = pyproj.Transformer.from_crs("EPSG:4326", INDIA_AEA, always_xy=True)

    def project(geom: Any) -> Any:
        return transform(
            geom, lambda c: list(zip(*transformer.transform(c[:, 0], c[:, 1])))
        )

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
        out.append(
            {
                "version_id": vid,
                "seat_no": seat,
                "name_en": name,
                "geom": project(from_wkb(wkb)),
            }
        )
    return out


def build_for_state(state_code: str, min_share: float = MIN_SHARE) -> dict[str, Any]:
    """Compute the village-to-constituency crosswalk for one state."""
    from shapely import STRtree, from_wkb, transform
    from shapely.validation import make_valid
    import pyproj

    village_path = (
        ROOT / "boundaries" / state_code.lower() / f"{state_code.lower()}_village_soi.parquet"
    )
    if not village_path.exists():
        raise CrosswalkError(
            f"{state_code}: village layer not built. Run:\n"
            f'  python -m pipelines.ingest_nwic_villages "{state_code}" --fetch'
        )

    acs = load_acs(state_code)
    seat_state = state_code
    predecessor_note = None
    if not acs and state_code in PREDECESSOR_AC_STATE:
        seat_state, predecessor_note = PREDECESSOR_AC_STATE[state_code]
        acs = load_acs(seat_state)
    if not acs:
        return {
            "state_code": state_code,
            "skipped": (
                "no constituencies in in-ac-2008 for this state; it has no "
                "legislative assembly under that edition"
            ),
            "villages": 0,
            "links": 0,
        }
    tree = STRtree([a["geom"] for a in acs])
    suspect = absorbing_seats().get(state_code, set())

    table = pq.read_table(
        village_path, columns=["version_id", "name_en", "official_codes", "geometry"]
    )
    transformer = pyproj.Transformer.from_crs("EPSG:4326", INDIA_AEA, always_xy=True)

    def project(geom: Any) -> Any:
        return transform(
            geom, lambda c: list(zip(*transformer.transform(c[:, 0], c[:, 1])))
        )

    links: list[dict[str, Any]] = []
    unmatched = 0
    split = 0
    whole = 0
    second_shares: list[float] = []
    partial_cover = 0
    started = time.time()

    vids = table["version_id"].to_pylist()
    names = table["name_en"].to_pylist()
    codes = table["official_codes"].to_pylist()
    geoms = table["geometry"].to_pylist()

    for vid, name, raw_codes, wkb in zip(vids, names, codes, geoms):
        geom = from_wkb(wkb)
        if not geom.is_valid:
            geom = make_valid(geom)
        geom = project(geom)
        area = geom.area
        if area <= 0:
            unmatched += 1
            continue

        candidates = [acs[int(i)] for i in tree.query(geom)]
        if not candidates:
            unmatched += 1
            continue

        # Fast path: wholly inside one seat, which is the usual case. A
        # containment test is far cheaper than intersecting two detailed
        # polygons, and at 654,000 villages that difference decides whether
        # this is runnable at all.
        inside = next((a for a in candidates if a["geom"].covers(geom)), None)
        if inside is not None:
            whole += 1
            shares = [(inside, 1.0)]
        else:
            shares = []
            for a in candidates:
                try:
                    inter = geom.intersection(a["geom"]).area
                except Exception:  # noqa: BLE001 - a bad ring must not stop a state
                    continue
                share = inter / area
                if share >= min_share:
                    shares.append((a, round(min(share, 1.0), 6)))
            if not shares:
                unmatched += 1
                continue
            if len(shares) > 1:
                split += 1
                second_shares.append(sorted((sh for _, sh in shares), reverse=True)[1])
            if sum(sh for _, sh in shares) < 0.95:
                partial_cover += 1

        lgd = json.loads(raw_codes).get("lgd_village_code")
        # Most consumers want one seat per village. The dominant share is that
        # answer, and village_matched_share says how much of the village the
        # crosswalk accounted for at all - well under 1.0 means part of it fell
        # outside every constituency in the layer.
        best = max(sh for _, sh in shares)
        matched = round(min(sum(sh for _, sh in shares), 1.0), 6)
        for ac, share in shares:
            links.append(
                {
                    "crosswalk_id": stable_uuid(f"{vid}/{ac['version_id']}"),
                    "from_version": vid,
                    "from_name": name,
                    "from_lgd_village_code": lgd,
                    "to_version": ac["version_id"],
                    "to_name": ac["name_en"],
                    "to_seat_no": ac["seat_no"],
                    "to_seat_state_code": seat_state,
                    "state_code": state_code,
                    "area_share": share,
                    "population_share": None,
                    "is_dominant": share == best,
                    "village_matched_share": matched,
                    "method": METHOD,
                    "grade": GRADE,
                    # True where the seat is known to hold territory belonging
                    # to a constituency absent from the layer, so the village
                    # may be attributed to the wrong seat entirely.
                    "to_seat_absorbs_absent_seat": ac["seat_no"] in suspect,
                    "source_id": "nwic-soi-village-boundaries+datameet-maps-in-ac-2008",
                }
            )

    return {
        "state_code": state_code,
        "villages": len(vids),
        "links": len(links),
        "villages_wholly_in_one_seat": whole,
        "villages_split_across_seats": split,
        "villages_unmatched": unmatched,
        "constituencies": len(acs),
        "seat_state_code": seat_state,
        "predecessor_note": predecessor_note,
        "rows_touching_an_absorbing_seat": sum(
            1 for r in links if r["to_seat_absorbs_absent_seat"]
        ),
        # Assembly constituencies are built from whole villages by the
        # delimitation order, so in two perfectly aligned layers almost nothing
        # would straddle. This number is therefore a measurement of how far the
        # constituency layer departs from Survey of India village geometry, and
        # belongs in the report as a property of the inputs.
        "median_second_share": (
            round(sorted(second_shares)[len(second_shares) // 2], 4)
            if second_shares else None
        ),
        "villages_under_95pct_covered": partial_cover,
        "seconds": round(time.time() - started, 1),
        "_links": links,
    }


SCHEMA = pa.schema(
    [
        ("crosswalk_id", pa.string()),
        ("from_version", pa.string()),
        ("from_name", pa.string()),
        ("from_lgd_village_code", pa.string()),
        ("to_version", pa.string()),
        ("to_name", pa.string()),
        ("to_seat_no", pa.int32()),
        ("to_seat_state_code", pa.string()),
        ("state_code", pa.string()),
        ("area_share", pa.float64()),
        ("population_share", pa.float64()),
        ("method", pa.string()),
        ("grade", pa.string()),
        ("is_dominant", pa.bool_()),
        ("village_matched_share", pa.float64()),
        ("to_seat_absorbs_absent_seat", pa.bool_()),
        ("source_id", pa.string()),
    ]
)


def write_links(links: list[dict[str, Any]], state_code: str) -> Path:
    out = (
        ROOT / "boundaries" / state_code.lower()
        / f"{state_code.lower()}_crosswalk_village_ac_2008.parquet"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    table = pa.table(
        {f.name: pa.array([r[f.name] for r in links], f.type) for f in SCHEMA},
        schema=SCHEMA,
    )
    pq.write_table(table, out, compression="zstd")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("states", nargs="*", help="registry codes or names; omit for all built")
    ap.add_argument("--min-share", type=float, default=MIN_SHARE)
    args = ap.parse_args(argv)

    if args.states:
        try:
            codes = [resolve_state(s).state_code for s in args.states]
        except UnknownStateError as exc:
            print(f"unknown state: {exc}")
            return 1
    else:
        codes = sorted(
            p.parent.name.upper()
            for p in (ROOT / "boundaries").glob("*/*_village_soi.parquet")
        )

    reports: list[dict[str, Any]] = []
    failures: list[tuple[str, str]] = []
    for code in codes:
        try:
            rep = build_for_state(code, args.min_share)
        except CrosswalkError as exc:
            print(f"{code}: {exc}")
            failures.append((code, str(exc)))
            continue
        except Exception as exc:  # noqa: BLE001 - one state must not end the run
            print(f"{code}: {type(exc).__name__}: {exc}")
            failures.append((code, f"{type(exc).__name__}: {exc}"))
            continue
        links = rep.pop("_links", [])
        if rep.get("skipped"):
            print(f"{code}: {rep['skipped']}")
            reports.append(rep)
            continue
        path = write_links(links, code)
        rep["file"] = str(path.relative_to(ROOT)).replace("\\", "/")
        rep["size_mb"] = round(path.stat().st_size / 1e6, 2)
        reports.append(rep)
        pct = 100.0 * (rep["villages"] - rep["villages_unmatched"]) / max(rep["villages"], 1)
        print(
            f"{code}: {rep['links']:>7,} links for {rep['villages']:>7,} villages "
            f"({pct:5.1f}% matched, {rep['villages_split_across_seats']:>5,} split) "
            f"{rep['seconds']:>6}s"
        )

    totals = {
        "states": len([r for r in reports if not r.get("skipped")]),
        "villages": sum(r.get("villages", 0) for r in reports),
        "links": sum(r.get("links", 0) for r in reports),
        "unmatched": sum(r.get("villages_unmatched", 0) for r in reports),
        "split_across_seats": sum(r.get("villages_split_across_seats", 0) for r in reports),
        "rows_touching_an_absorbing_seat": sum(
            r.get("rows_touching_an_absorbing_seat", 0) for r in reports
        ),
        "size_mb": round(sum(r.get("size_mb", 0) for r in reports), 1),
    }
    REPORT_PATH.write_text(
        json.dumps(
            {
                "reference": "Area-weighted crosswalk from Survey of India villages to 2008 assembly constituencies",
                "generated": date.today().isoformat(),
                "method": METHOD,
                "grade": GRADE,
                "area_crs": INDIA_AEA,
                "min_share": args.min_share,
                "caveat": (
                    "An estimate that inherits both inputs' defects. The 2008 AC "
                    "layer is missing 24 seats: in Gujarat the territory is "
                    "unassigned so villages there match nothing, while in Madhya "
                    "Pradesh it was absorbed into neighbouring seats, so a village "
                    "in inner Indore is attributed to the WRONG seat. Rows whose "
                    "seat is known to absorb an absent one carry "
                    "to_seat_absorbs_absent_seat. The two inputs also have "
                    "different vintages."
                ),
                "totals": totals,
                "states": reports,
                "failures": [{"state": s, "error": e} for s, e in failures],
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"\ntotals: {json.dumps(totals)}")
    print(f"wrote {REPORT_PATH.relative_to(ROOT)}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
