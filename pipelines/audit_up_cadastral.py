"""Inventory the NCOG Uttar Pradesh cadastre, to see what it could draw.

The pre-2008 constituency gap is blocked because the orders write their
extents in revenue units no open dataset maps. This file is the first source
this project has found that carries some of those units on every parcel:
pargana, tahsil, development block and a village code.

Before anything is dissolved into polygons, the question is whether the units
are actually there and whether their NAMES are the order's names. So this
pass reads the file once -- 17.5 GB of GeoJSON Lines, streamed through 7-Zip
and never written to disk -- and records only what it found: the distinct
units, how many parcels each holds, and the bounding box each covers.

Geometry comes later, and only if this says it is worth building.

Run it against the archive you downloaded:
    python -m pipelines.audit_up_cadastral PATH_TO.7z
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "up_cadastral_inventory.json"

SEVEN_ZIP = [
    r"C:\Program Files\7-Zip\7z.exe",
    r"C:\Program Files (x86)\7-Zip\7z.exe",
    "7z",
]

# The fields that matter, in the order of how coarse they are. A unit is only
# useful to this project if the delimitation orders name it.
UNITS = ["district", "tahsil", "pargana", "block_name", "village_co"]


def seven_zip() -> str:
    for candidate in SEVEN_ZIP:
        if candidate == "7z" or Path(candidate).exists():
            return candidate
    raise SystemExit("7-Zip not found; install it or extract the archive yourself")


class Box:
    """A bounding box and a parcel count, which is all pass one keeps."""

    __slots__ = ("n", "x0", "y0", "x1", "y1")

    def __init__(self) -> None:
        self.n = 0
        self.x0 = self.y0 = 1e9
        self.x1 = self.y1 = -1e9

    def add(self, x: float, y: float) -> None:
        self.n += 1
        if x < self.x0:
            self.x0 = x
        if x > self.x1:
            self.x1 = x
        if y < self.y0:
            self.y0 = y
        if y > self.y1:
            self.y1 = y

    def as_dict(self) -> dict[str, Any]:
        return {
            "parcels": self.n,
            "bbox": [round(self.x0, 5), round(self.y0, 5),
                     round(self.x1, 5), round(self.y1, 5)],
        }


def first_point(geometry: dict[str, Any]) -> tuple[float, float] | None:
    """One point per parcel is enough for a bounding box, and is cheap.

    A parcel is a few metres across, so which of its vertices is taken makes
    no difference at the scale any of this is read at.
    """
    coords = geometry.get("coordinates")
    while isinstance(coords, list) and coords:
        if isinstance(coords[0], (int, float)):
            return float(coords[0]), float(coords[1])
        coords = coords[0]
    return None


def run(archive: Path, limit: int = 0) -> dict[str, Any]:
    boxes: dict[str, dict[str, Box]] = {unit: defaultdict(Box) for unit in UNITS}
    # The combinations are what a dissolve would key on, so they are counted
    # too: a block that spans two tahsils is a different thing to draw.
    combos: dict[tuple[str, ...], Box] = defaultdict(Box)
    spelling: dict[str, set[str]] = defaultdict(set)

    parcels = 0
    unreadable = 0
    missing: dict[str, int] = defaultdict(int)
    started = time.time()

    proc = subprocess.Popen(
        [seven_zip(), "e", "-so", str(archive)],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        bufsize=1024 * 1024,
    )
    assert proc.stdout is not None
    for raw in proc.stdout:
        line = raw.strip().rstrip(b",")
        if not line.startswith(b"{"):
            continue
        try:
            feature = json.loads(line)
        except Exception:
            unreadable += 1
            continue
        props = feature.get("properties") or {}
        geometry = feature.get("geometry") or {}
        point = first_point(geometry)
        if point is None:
            unreadable += 1
            continue
        parcels += 1
        for unit in UNITS:
            value = props.get(unit)
            if value in (None, ""):
                missing[unit] += 1
                continue
            boxes[unit][str(value).strip().upper()].add(*point)
        district = str(props.get("district") or "").strip().upper()
        tahsil = str(props.get("tahsil") or "").strip().upper()
        block = str(props.get("block_name") or "").strip().upper()
        pargana = str(props.get("pargana") or "").strip().upper()
        combos[(district, tahsil, block)].add(*point)
        if district and pargana:
            spelling[district].add(pargana)
        if limit and parcels >= limit:
            proc.kill()
            break
    proc.stdout.close()
    proc.wait()

    elapsed = time.time() - started
    return {
        "reference": "What the NCOG Uttar Pradesh cadastre could be dissolved into",
        "generated_by": "pipelines/audit_up_cadastral.py",
        "source_file": archive.name,
        "licence": (
            "UNESTABLISHED. Nothing derived from this file may be published "
            "until the National Centre of Geo-Informatics' terms are read and "
            "recorded in sources/in/sources.yaml."
        ),
        "this_is_an_inventory_not_geometry": (
            "Pass one records which revenue units the file carries, how many "
            "parcels each holds and the box each covers. No boundary is drawn "
            "here, and a bounding box is not a boundary."
        ),
        "the_vintage_problem": (
            "These parcels are current. An extent written in 1967 or 1976 names "
            "the units of that year. Parganas are old and change slowly; "
            "development blocks were created in the 1950s and have been split "
            "repeatedly since, so a 2025 block is the weakest of these as "
            "evidence about a 1967 one. Any layer built from this must carry "
            "that as its grade, not as a footnote."
        ),
        "parcels_read": parcels,
        "unreadable_lines": unreadable,
        "parcels_missing_a_unit": dict(missing),
        "seconds": round(elapsed, 1),
        "units": {
            unit: {
                "distinct": len(boxes[unit]),
                "largest": sorted(
                    ({"name": k, **v.as_dict()} for k, v in boxes[unit].items()),
                    key=lambda e: -e["parcels"],
                )[:15],
            }
            for unit in UNITS
        },
        "district_tahsil_block_combinations": len(combos),
        "parganas_per_district": {k: sorted(v) for k, v in sorted(spelling.items())},
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("archive", help="the NCOG .7z as downloaded")
    ap.add_argument("--limit", type=int, default=0,
                    help="stop after this many parcels (for a quick look)")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(argv)

    report = run(Path(args.archive), args.limit)
    Path(args.out).write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"{report['parcels_read']:,} parcels in {report['seconds']}s")
    for unit in UNITS:
        print(f"  {unit:12} {report['units'][unit]['distinct']:>8,} distinct")
    print(f"  district/tahsil/block combinations: "
          f"{report['district_tahsil_block_combinations']:,}")
    print(f"wrote {Path(args.out).name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
