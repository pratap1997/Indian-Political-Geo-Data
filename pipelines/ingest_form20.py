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
RENUMBERING_PATH = ROOT / "schema" / "v0" / "ac_renumbering.json"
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
# Fields that name an ASSEMBLY constituency. district_or_pc_name and pc_name are
# deliberately absent: matching a PC name against the AC index would invent links.
AC_NAME_LOOKUP_FIELDS = (
    "ac_name",
    "assembly_constituency_name",
    "constituency_name",
    "district_or_constituency",
)
STATE_FIELDS = ("state", "state_or_ut", "state_name")
ELECTION_FIELDS = ("election_type", "election_subtype", "election_category", "sub_event")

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


def load_renumbering() -> dict[str, Any]:
    """When AC numbering changed, per state."""
    return json.loads(RENUMBERING_PATH.read_text(encoding="utf-8"))


def linkable(state_code: str, poll: date, spec: dict[str, Any]) -> tuple[bool, str]:
    """Whether a roster of this date may be linked to the 2008 AC geometry.

    A seat number only identifies a seat within one delimitation edition, so a
    roster from outside the 2008 window for that state is left unlinked with the
    reason recorded. Attaching it would produce a confidently wrong answer.
    """
    start = date.fromisoformat(spec["edition_start"])
    if poll < start:
        return False, "pre_2008_edition"
    for entry in spec["renumbered_after_2008"]:
        if entry["state_code"] != state_code:
            continue
        if entry.get("never_linkable"):
            return False, f"renumbered_{entry['effective_date'][:4]}"
        until = entry.get("linkable_until")
        if until and poll >= date.fromisoformat(until):
            return False, f"renumbered_{entry['effective_date'][:4]}"
    return True, "linked"


def normalise_seat_name(name: str) -> str:
    """Fold a constituency name for lookup: drop reservation suffix and punctuation."""
    n = re.sub(r"\((SC|ST)\)", "", str(name or ""), flags=re.IGNORECASE)
    return re.sub(r"[^a-z0-9]+", " ", n.lower()).strip()


def load_name_index() -> tuple[dict[tuple[str, str], list[int]], dict[str, set[str]]]:
    """Index AC seats by folded name, plus PC names per state for clash flagging."""
    ac = pq.read_table(
        ROOT / "boundaries" / "in" / "in_ac_2008.parquet",
        columns=["state_code", "seat_no", "name_en"],
    )
    pc = pq.read_table(
        ROOT / "boundaries" / "in" / "in_pc_2008.parquet",
        columns=["state_code", "name_en"],
    )
    names: dict[tuple[str, str], list[int]] = defaultdict(list)
    for st, no, nm in zip(
        ac["state_code"].to_pylist(), ac["seat_no"].to_pylist(), ac["name_en"].to_pylist()
    ):
        names[(st, normalise_seat_name(nm))].append(no)
    pc_names: dict[str, set[str]] = defaultdict(set)
    for st, nm in zip(pc["state_code"].to_pylist(), pc["name_en"].to_pylist()):
        pc_names[st].add(normalise_seat_name(nm))
    return names, pc_names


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
    # Streamed, not listed: the corpus is 4.6 GB and single extracts reach 56 MB
    # because raw_cells repeats each row's text.
    stations: list[dict[str, Any]] = []
    parts: list[dict[str, Any]] = []
    seen: set[tuple[str, int, str, str]] = set()
    unmatched_acs: Counter[int] = Counter()
    link_status: Counter[str] = Counter()
    ac_no_source: Counter[str] = Counter()
    skipped = Counter()
    renumbering = load_renumbering()
    name_index, pc_names = load_name_index()
    per_ac: Counter[int] = Counter()
    states: Counter[str] = Counter()
    elections: Counter[str] = Counter()

    rows_read = 0
    fh = csv_path.open("r", encoding="utf-8-sig", newline="")
    reader = csv.DictReader(fh)
    assert_no_pii(reader.fieldnames or [], csv_path.name)
    for row in reader:
        rows_read += 1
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

        ref = reference_date(row)
        if ref is None:
            skipped["no_year"] += 1
            continue

        may_link, link_reason = linkable(state_code, ref, renumbering)
        ac_no, ac_name = parse_ac(row)
        name_clashes_pc = False
        if ac_no is None:
            # Some extracts carry only a constituency name. Resolving it against
            # the AC layer is valid only inside the 2008 window: across editions a
            # name can belong to a differently numbered seat.
            if not may_link:
                skipped["no_ac_no_outside_edition"] += 1
                continue
            raw_name = _first(row, AC_NAME_LOOKUP_FIELDS)
            folded = normalise_seat_name(raw_name)
            hits = name_index.get((state_code, folded), []) if folded else []
            if len(hits) == 1:
                ac_no = hits[0]
                ac_name = raw_name or ac_name
                ac_no_source["name_lookup"] += 1
                name_clashes_pc = folded in pc_names.get(state_code, set())
            elif len(hits) > 1:
                skipped["name_ambiguous"] += 1
                continue
            else:
                skipped["no_ac_no"] += 1
                continue
        else:
            ac_no_source["number"] += 1

        election = _first(row, ELECTION_FIELDS) or "unknown"
        key = (state_code, ac_no, str(station_no), f"{election}:{ref.year}")
        if key in seen:
            # Form 20 lists one row per candidate per station in some extracts.
            continue
        seen.add(key)

        linked = ac_index.get((state_code, ac_no)) if may_link else None
        if not may_link:
            link_status[link_reason] += 1
        elif linked is None:
            unmatched_acs[ac_no] += 1
            link_status["no_geometry_for_seat"] += 1
        else:
            link_status["linked"] += 1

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
                "grade": "C" if linked else "D",
                "link_status": link_reason if not may_link else (
                    "linked" if linked else "no_geometry_for_seat"
                ),
                "name_also_matches_pc": name_clashes_pc,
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

    fh.close()
    return {
        "file": csv_path.name,
        "rows_read": rows_read,
        "stations": stations,
        "parts": parts,
        "report": {
            "file": csv_path.name,
            "rows_read": rows_read,
            "stations_registered": len(stations),
            "states": dict(states),
            "elections": dict(elections),
            "acs_covered": len(per_ac),
            "acs_unmatched_to_geometry": sorted(unmatched_acs),
            "stations_without_geometry_link": len(stations) - link_status["linked"],
            "link_status": dict(link_status),
            "ac_no_source": dict(ac_no_source),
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
            "link_status": pa.array([r["link_status"] for r in stations], pa.string()),
            "name_also_matches_pc": pa.array(
                [r["name_also_matches_pc"] for r in stations], pa.bool_()
            ),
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

    targets: list[Path] = []
    for arg in argv:
        path = Path(arg)
        if not path.exists():
            print(f"missing: {path}")
            return 1
        targets.extend(sorted(path.rglob("*.csv")) if path.is_dir() else [path])

    failures: list[dict[str, str]] = []
    for path in targets:
        # by_state layouts name the state in the directory; many extracts omit
        # the state column entirely.
        hint = path.parent.name.replace("_", " ") if path.parent.name else None
        try:
            result = ingest_extract(path, ac_index, state_hint=hint)
        except Form20Error as exc:
            failures.append({"file": path.name, "error": str(exc)})
            print(f"{path.name}: REFUSED - {exc}")
            continue
        except Exception as exc:  # noqa: BLE001 - one bad file must not stop the pass
            failures.append({"file": path.name, "error": f"{type(exc).__name__}: {exc}"})
            print(f"{path.name}: FAILED - {type(exc).__name__}: {exc}")
            continue

        rep = result["report"]
        label = f"{path.parent.name}/{rep['file']}"
        if result["stations"]:
            write_register(result["stations"], result["parts"], f"{path.parent.name}_{path.stem}")
        rep["state_hint"] = hint
        by_file[label] = {**rep, "file": label}
        print(
            f"{label}: {rep['stations_registered']} stations, "
            f"{rep['acs_covered']} ACs, link={rep['link_status'] or '{}'}, "
            f"skipped={rep['skipped'] or '{}'}"
        )

    merged = sorted(by_file.values(), key=lambda r: r["file"])
    totals = {
        "files": len(merged),
        "stations": sum(r["stations_registered"] for r in merged),
        "linked": sum((r.get("link_status") or {}).get("linked", 0) for r in merged),
        "unlinked": sum(r["stations_without_geometry_link"] for r in merged),
        "refused_or_failed": len(failures),
    }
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
                "totals": totals,
                "failures": failures,
                "extracts": merged,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"\nWrote {INVENTORY_PATH.relative_to(ROOT)} ({len(merged)} extract(s))")
    print(
        f"Totals: {totals['stations']} stations from {totals['files']} extract(s); "
        f"{totals['linked']} linked, {totals['unlinked']} unlinked, "
        f"{totals['refused_or_failed']} refused/failed"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
