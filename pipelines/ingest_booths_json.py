"""Register polling stations from booth-level JSON result dumps.

This is the complement to `ingest_form20.py`. Form 20 identifies a station by its
*serial number* and gives no name; these dumps identify it by its *locality* -
"UCHCHA PRATHMIK VIDYALAYA ROOM NO. 1 RAHNA" - and give no serial. So this
pipeline fills `station_name`, which the Form 20 register leaves null, and leaves
`station_no` null in turn. Neither source carries coordinates.

Because a station here has no serial number, no `polling_part` rows are produced:
a part is identified by its number, and inventing one from a name would fabricate
an identifier the source does not have.

Licensing: the dumps are a third-party product with unconfirmed terms (source
`local-chanakyya-booths`, `redistributable: false`), so the register is written to
the gitignored `data/polling/` and only aggregate counts are committed.
"""

from __future__ import annotations

import gzip
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from pipelines.ingest_form20 import (
    INVENTORY_PATH,
    OUT_DIR,
    Form20Error,
    linkable,
    load_ac_index,
    load_renumbering,
    stable_id,
)
from pipelines.ingest_polling import FORBIDDEN_PII_COLUMNS
from pipelines.states import UnknownStateError, resolve_state

ROOT = Path(__file__).resolve().parent.parent
SOURCE_ID = "local-chanakyya-booths"

AC_KEY = "Assembly Cons No"
YEAR_KEY = "Year"
TYPE_KEY = "Election Type"
BOOTH_KEY = "Locality/Pooling Booth"


def normalise_election(value: Any) -> str:
    """ASSEMBLY and Assembly are the same election type."""
    return str(value or "unknown").strip().lower() or "unknown"


def read_dump(path: Path) -> list[dict[str, Any]]:
    """Read one .json.gz booth dump."""
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as fh:  # type: ignore[operator]
        data = json.load(fh)
    if not isinstance(data, list):
        raise Form20Error(f"{path.name}: expected a list of booth rows")
    return data


def assert_no_pii(rows: list[dict[str, Any]], label: str) -> None:
    """Refuse a dump carrying elector-level fields.

    'Candidate Name' is a candidate standing for election, which is public, and is
    not an elector field - but it is dropped rather than registered, since the
    station register has no use for it.
    """
    keys = {k.strip().lower() for row in rows[:500] for k in row}
    found = sorted(FORBIDDEN_PII_COLUMNS & keys)
    if found:
        raise Form20Error(f"{label}: refusing to ingest, elector-level keys present: {found}")


def ingest_dump(
    path: Path,
    state_code: str,
    ac_index: dict[tuple[str, int], dict[str, str]],
    renumbering: dict[str, Any],
) -> tuple[list[dict[str, Any]], Counter[str], Counter[str], Counter[str]]:
    """Collapse a dump's candidate rows into one station row per booth."""
    rows = read_dump(path)
    assert_no_pii(rows, path.name)

    stations: dict[tuple[str, int, str, str], dict[str, Any]] = {}
    link_status: Counter[str] = Counter()
    skipped: Counter[str] = Counter()
    elections: Counter[str] = Counter()

    for row in rows:
        raw_ac = str(row.get(AC_KEY) or "").strip()
        if not raw_ac.isdigit():
            skipped["no_ac_no"] += 1
            continue
        ac_no = int(raw_ac)

        year = str(row.get(YEAR_KEY) or "").strip()
        if not year.isdigit() or not 1950 <= int(year) <= 2100:
            skipped["no_year"] += 1
            continue
        ref = date(int(year), 1, 1)

        booth = str(row.get(BOOTH_KEY) or "").strip()
        if not booth:
            skipped["no_booth_name"] += 1
            continue

        election = normalise_election(row.get(TYPE_KEY))
        key = (state_code, ac_no, election + year, booth)
        if key in stations:
            continue  # one row per candidate in the source; one station here

        may_link, reason = linkable(state_code, ref, renumbering)
        linked = ac_index.get((state_code, ac_no)) if may_link else None
        status = reason if not may_link else ("linked" if linked else "no_geometry_for_seat")
        link_status[status] += 1
        elections[f"{election}:{year}"] += 1

        station_id = stable_id(state_code, "ac", ac_no, election, year, "booth", booth)
        stations[key] = {
            "station_id": station_id,
            "ac_version_id": linked["version_id"] if linked else None,
            "state_code": state_code,
            "ac_no": ac_no,
            "ac_name": linked["name_en"] if linked else None,
            # The source identifies a station by locality, not by serial number.
            "station_no": None,
            "station_name": booth,
            "point": None,
            "reference_date": ref,
            "election": election,
            "grade": "C" if linked else "D",
            "link_status": status,
            "name_also_matches_pc": False,
            "source_id": SOURCE_ID,
        }

    return list(stations.values()), link_status, skipped, elections


def write_stations(stations: list[dict[str, Any]], stem: str) -> Path:
    """Write the station register to the gitignored data/polling directory."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    table = pa.table(
        {
            "station_id": pa.array([r["station_id"] for r in stations], pa.string()),
            "ac_version_id": pa.array([r["ac_version_id"] for r in stations], pa.string()),
            "state_code": pa.array([r["state_code"] for r in stations], pa.string()),
            "ac_no": pa.array([r["ac_no"] for r in stations], pa.int32()),
            "ac_name": pa.array([r["ac_name"] for r in stations], pa.string()),
            "station_no": pa.array([r["station_no"] for r in stations], pa.string()),
            "station_name": pa.array([r["station_name"] for r in stations], pa.string()),
            "point": pa.array([r["point"] for r in stations], pa.binary()),
            "reference_date": pa.array([r["reference_date"] for r in stations], pa.date32()),
            "election": pa.array([r["election"] for r in stations], pa.string()),
            "grade": pa.array([r["grade"] for r in stations], pa.string()),
            "link_status": pa.array([r["link_status"] for r in stations], pa.string()),
            "source_id": pa.array([r["source_id"] for r in stations], pa.string()),
        }
    )
    out = OUT_DIR / f"{stem}_polling_station.parquet"
    pq.write_table(table, out, compression="zstd")
    return out


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) < 2:
        print(
            "usage: python -m pipelines.ingest_booths_json <state> <dir-or-file> [...]\n"
            "  <state> is any registry name or alias, e.g. 'Uttar Pradesh' or UP.\n"
            "  Station register goes to data/polling/ (gitignored); counts go to\n"
            "  docs/polling_inventory.json."
        )
        return 2

    try:
        state_code = resolve_state(argv[0]).state_code
    except UnknownStateError as exc:
        print(f"unknown state: {exc}")
        return 1

    targets: list[Path] = []
    for arg in argv[1:]:
        path = Path(arg)
        if not path.exists():
            print(f"missing: {path}")
            return 1
        targets.extend(sorted(path.rglob("*.json.gz")) if path.is_dir() else [path])

    ac_index = load_ac_index()
    renumbering = load_renumbering()
    all_stations: list[dict[str, Any]] = []
    link_status: Counter[str] = Counter()
    skipped: Counter[str] = Counter()
    elections: Counter[str] = Counter()
    failures: list[dict[str, str]] = []

    for path in targets:
        try:
            stations, ls, sk, el = ingest_dump(path, state_code, ac_index, renumbering)
        except Exception as exc:  # noqa: BLE001 - one bad dump must not stop the pass
            failures.append({"file": path.name, "error": f"{type(exc).__name__}: {exc}"})
            continue
        all_stations.extend(stations)
        link_status.update(ls)
        skipped.update(sk)
        elections.update(el)

    if all_stations:
        write_stations(all_stations, f"{state_code.lower()}_booths_json")

    label = f"chanakyya/{state_code}"
    report = {
        "file": label,
        "rows_read": len(all_stations),
        "stations_registered": len(all_stations),
        "states": {state_code: len(all_stations)},
        "elections": dict(elections),
        "acs_covered": len({s["ac_no"] for s in all_stations}),
        "acs_unmatched_to_geometry": sorted(
            {s["ac_no"] for s in all_stations if s["ac_version_id"] is None}
        ),
        "stations_without_geometry_link": sum(
            1 for s in all_stations if s["ac_version_id"] is None
        ),
        "link_status": dict(link_status),
        "ac_no_source": {"number": len(all_stations)},
        "skipped": dict(skipped),
        "station_identity": "locality_name",
        "source_id": SOURCE_ID,
        "state_hint": state_code,
        "files_read": len(targets),
    }

    inv: dict[str, Any] = {"extracts": []}
    if INVENTORY_PATH.exists():
        inv = json.loads(INVENTORY_PATH.read_text(encoding="utf-8"))
    extracts = [e for e in inv.get("extracts", []) if e.get("file") != label]
    extracts.append(report)
    extracts.sort(key=lambda r: r["file"])
    inv["extracts"] = extracts
    inv["failures"] = (inv.get("failures") or []) + failures
    totals = {
        "files": len(extracts),
        "stations": sum(e["stations_registered"] for e in extracts),
        "linked": sum((e.get("link_status") or {}).get("linked", 0) for e in extracts),
        "unlinked": sum(e["stations_without_geometry_link"] for e in extracts),
        "refused_or_failed": len(inv["failures"]),
    }
    inv["totals"] = totals
    INVENTORY_PATH.write_text(json.dumps(inv, indent=2) + "\n", encoding="utf-8")

    print(
        f"{label}: {len(all_stations)} stations from {len(targets)} dump(s) across "
        f"{report['acs_covered']} ACs; link={dict(link_status)}; skipped={dict(skipped)}"
    )
    print(f"Elections: {dict(elections)}")
    print(f"Wrote {INVENTORY_PATH.relative_to(ROOT)} (totals: {totals})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
