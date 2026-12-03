"""Build a polling station and part register from Form 20 result-sheet extracts.

Form 20 is the final result sheet a Returning Officer publishes per constituency,
tabulated by polling station serial number. The extracts therefore give a dated
roster of stations per AC, which is what `polling_station` and `polling_part`
need - but they carry **no coordinates**, so stations are registered without
geometry and graded accordingly. `pipelines/ingest_polling.py` remains the path
for station points when a point source is found.

Licensing: Form 20 sheets are published by state Chief Electoral Officers whose
reuse terms are unconfirmed (source `local-eci-scraper-form20`,
`redistributable: false`). The station register is therefore written to
`data/polling/`, which is gitignored. Only the aggregate inventory - counts per
state, election and AC - is committed, as a coverage statement rather than a
redistribution of the source.

The extracts are heterogeneous: across 277 files and 27 states the same field
appears as `ac_no`, `constituency_no` or inside `ac_name`, so column aliases are
resolved explicitly and anything unresolved is reported rather than guessed.
"""

from __future__ import annotations

import csv
import json
import re
import sys
import uuid
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any, Iterable

import pyarrow as pa
import pyarrow.parquet as pq

from pipelines.ingest_polling import FORBIDDEN_PII_COLUMNS
from pipelines.states import UnknownStateError, resolve_state

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "polling"
INVENTORY_PATH = ROOT / "docs" / "polling_inventory.json"
SOURCE_ID = "local-eci-scraper-form20"

# The same logical field appears under several names across the extracts.
AC_NO_FIELDS = ("ac_no", "constituency_no", "assembly_constituency_no")
AC_NAME_FIELDS = (
    "ac_name",
    "assembly_constituency_name",
    "constituency_name",
    "district_or_constituency",
)
STATION_FIELDS = ("polling_station_no", "ps_no", "station_no")
STATE_FIELDS = ("state", "state_or_ut", "state_name")

# "010 - Chotila" and "10-Chotila" both carry the number inside the name.
_LEADING_NO = re.compile(r"^\s*0*(\d{1,3})\s*[-.:]\s*(.+)$")
_INT = re.compile(r"^\d{1,5}$")


class Form20Error(RuntimeError):
    """Raised when an extract cannot be normalised without guessing."""


def _first(row: dict[str, Any], fields: Iterable[str]) -> str:
    for f in fields:
        v = (row.get(f) or "").strip()
        if v:
            return v
    return ""


def assert_no_pii(columns: Iterable[str], label: str) -> None:
    """Refuse any extract carrying elector-level fields."""
    found = sorted(FORBIDDEN_PII_COLUMNS & {c.strip().lower() for c in columns})
    if found:
        raise Form20Error(
            f"{label}: refusing to ingest, elector-level columns present: {found}"
        )


def parse_ac(row: dict[str, Any]) -> tuple[int | None, str | None]:
    """Resolve the AC number and name, including numbers embedded in the name."""
    name = _first(row, AC_NAME_FIELDS)
    ac_name: str | None = name or None
    ac_no: int | None = None

    match = _LEADING_NO.match(name) if name else None
    if match:
        ac_no = int(match.group(1))
        ac_name = match.group(2).strip()

    raw_no = _first(row, AC_NO_FIELDS)
    if ac_no is None and _INT.match(raw_no):
        ac_no = int(raw_no)
    elif ac_no is not None and _INT.match(raw_no) and int(raw_no) != ac_no:
        # The name's number wins: the bare column is frequently a row index in
        # these extracts (e.g. ac_no 2 against ac_name "010 - Chotila").
        pass
    return ac_no, ac_name


def reference_date(row: dict[str, Any]) -> date | None:
    """A Form 20 sheet describes the roll used at one poll; the year is its anchor."""
    year = (row.get("year") or "").strip()
    if not _INT.match(year):
        return None
    y = int(year)
    if not 1950 <= y <= 2100:
        return None
    # Only the year is published in these extracts, so 1 January is used as an
    # explicit placeholder rather than implying a poll date we do not have.
    return date(y, 1, 1)


def load_ac_index() -> dict[tuple[str, int], dict[str, str]]:
    """Map (state_code, seat_no) to the AC boundary version it belongs to."""
    path = ROOT / "boundaries" / "in" / "in_ac_2008.parquet"
    table = pq.read_table(path, columns=["state_code", "seat_no", "version_id", "name_en"])
    index: dict[tuple[str, int], dict[str, str]] = {}
    for st, no, vid, nm in zip(
        table["state_code"].to_pylist(),
        table["seat_no"].to_pylist(),
        table["version_id"].to_pylist(),
        table["name_en"].to_pylist(),
    ):
        index[(st, no)] = {"version_id": vid, "name_en": nm}
    return index


def stable_id(*parts: Any) -> str:
    key = ":".join(str(p) for p in parts)
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"https://ipgc.in/id/polling/{key}"))


def ingest_extract(
    csv_path: Path,
    ac_index: dict[tuple[str, int], dict[str, str]],
    state_hint: str | None = None,
) -> dict[str, Any]:
    """Normalise one Form 20 extract into station and part rows plus a report."""
    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        columns = reader.fieldnames or []
        assert_no_pii(columns, csv_path.name)
        rows = list(reader)

    stations: list[dict[str, Any]] = []
    parts: list[dict[str, Any]] = []
    seen: set[tuple[str, int, str, str]] = set()
    unmatched_acs: Counter[int] = Counter()
    skipped = Counter()
    per_ac: Counter[int] = Counter()
    states: Counter[str] = Counter()
    elections: Counter[str] = Counter()

    for row in rows:
        station_no = _first(row, STATION_FIELDS)
        if not station_no:
            skipped["no_station_no"] += 1
            continue

        raw_state = _first(row, STATE_FIELDS) or (state_hint or "")
        try:
            state_code = resolve_state(raw_state).state_code if raw_state else None
        except UnknownStateError:
            skipped["unresolved_state"] += 1
            continue
        if state_code is None:
            skipped["no_state"] += 1
            continue

        ac_no, ac_name = parse_ac(row)
        if ac_no is None:
            skipped["no_ac_no"] += 1
            continue

        ref = reference_date(row)
        if ref is None:
            skipped["no_year"] += 1
            continue

        election = (row.get("election_type") or "").strip() or "unknown"
        key = (state_code, ac_no, str(station_no), f"{election}:{ref.year}")
        if key in seen:
            # Form 20 lists one row per candidate per station in some extracts.
            continue
        seen.add(key)

        linked = ac_index.get((state_code, ac_no))
        if linked is None:
            unmatched_acs[ac_no] += 1

        station_id = stable_id(state_code, "ac", ac_no, election, ref.year, "ps", station_no)
        stations.append(
            {
                "station_id": station_id,
                "ac_version_id": linked["version_id"] if linked else None,
                "state_code": state_code,
                "ac_no": ac_no,
                "ac_name": ac_name,
                "station_no": str(station_no),
                "station_name": None,
                "point": None,
                "reference_date": ref,
                "election": election,
                "grade": "D" if linked is None else "C",
                "source_id": SOURCE_ID,
            }
        )
        parts.append(
            {
                "part_id": stable_id(station_id, "part", station_no),
                "station_id": station_id,
                "part_no": str(station_no),
                "section_names": None,
                "reference_date": ref,
                "source_id": SOURCE_ID,
            }
        )
        per_ac[ac_no] += 1
        states[state_code] += 1
        elections[f"{election}:{ref.year}"] += 1

    return {
        "file": csv_path.name,
        "rows_read": len(rows),
        "stations": stations,
        "parts": parts,
        "report": {
            "file": csv_path.name,
            "rows_read": len(rows),
            "stations_registered": len(stations),
            "states": dict(states),
            "elections": dict(elections),
            "acs_covered": len(per_ac),
            "acs_unmatched_to_geometry": sorted(unmatched_acs),
            "stations_without_geometry_link": sum(unmatched_acs.values()),
            "skipped": dict(skipped),
        },
    }


def write_register(stations: list[dict[str, Any]], parts: list[dict[str, Any]], stem: str) -> Path:
    """Write the station and part register to the gitignored data/polling directory."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    st = pa.table(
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
            "source_id": pa.array([r["source_id"] for r in stations], pa.string()),
        }
    )
    pq.write_table(st, OUT_DIR / f"{stem}_polling_station.parquet", compression="zstd")
    pt = pa.table(
        {
            "part_id": pa.array([r["part_id"] for r in parts], pa.string()),
            "station_id": pa.array([r["station_id"] for r in parts], pa.string()),
            "part_no": pa.array([r["part_no"] for r in parts], pa.string()),
            "section_names": pa.array([r["section_names"] for r in parts], pa.string()),
            "reference_date": pa.array([r["reference_date"] for r in parts], pa.date32()),
            "source_id": pa.array([r["source_id"] for r in parts], pa.string()),
        }
    )
    pq.write_table(pt, OUT_DIR / f"{stem}_polling_part.parquet", compression="zstd")
    return OUT_DIR / f"{stem}_polling_station.parquet"


def main(argv: list[str] | None = None) -> int:
    """Ingest the named Form 20 extracts and write the register plus inventory."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print(
            "usage: python -m pipelines.ingest_form20 <extract.csv> [...]\n"
            "  Each argument is a Form 20 extract CSV. The station register is written to\n"
            "  data/polling/ (gitignored, source not redistributable); the aggregate\n"
            "  inventory is written to docs/polling_inventory.json."
        )
        return 2

    ac_index = load_ac_index()
    inventory: list[dict[str, Any]] = []
    if INVENTORY_PATH.exists():
        inventory = json.loads(INVENTORY_PATH.read_text(encoding="utf-8")).get("extracts", [])
    by_file = {entry["file"]: entry for entry in inventory}

    for arg in argv:
        path = Path(arg)
        if not path.exists():
            print(f"missing: {path}")
            return 1
        result = ingest_extract(path, ac_index)
        stem = path.stem
        write_register(result["stations"], result["parts"], stem)
        by_file[result["report"]["file"]] = result["report"]
        rep = result["report"]
        print(
            f"{path.name}: {rep['stations_registered']} stations across "
            f"{rep['acs_covered']} ACs, {rep['stations_without_geometry_link']} without an "
            f"AC geometry link, skipped {rep['skipped'] or '{}'}"
        )

    merged = sorted(by_file.values(), key=lambda r: r["file"])
    INVENTORY_PATH.write_text(
        json.dumps(
            {
                "inventory": "Form 20 polling station register coverage",
                "source_id": SOURCE_ID,
                "redistributable": False,
                "note": (
                    "Counts only. The station register itself is written to data/polling/, "
                    "which is gitignored, because the Form 20 licence terms are unconfirmed. "
                    "Stations carry no coordinates: Form 20 publishes station serial numbers, "
                    "not locations."
                ),
                "extracts": merged,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"\nWrote {INVENTORY_PATH.relative_to(ROOT)} ({len(merged)} extract(s))")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
