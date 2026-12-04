"""Validation gates for IPGC manifests, events, sources, and boundary files."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
import yaml
from shapely import from_wkb

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipelines.states import registry_codes  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

# Manifests and source registers may be scoped to the whole country.
NATIONAL_SCOPE = "IN"
VOCAB_PATH = ROOT / "schema" / "v0" / "vocabularies.json"
TABLES_PATH = ROOT / "schema" / "v0" / "tables.json"


def load_vocabularies() -> dict[str, Any]:
    """Load controlled vocabularies from schema/v0/vocabularies.json."""
    with VOCAB_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def parse_iso_date(value: Any, label: str, errors: list[str]) -> date | None:
    """Parse an ISO YYYY-MM-DD date string if present."""
    if value is None:
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        errors.append(f"{label}: invalid ISO date '{value}'")
        return None


def validate_sources(vocab: dict[str, Any], errors: list[str]) -> set[str]:
    """Validate all sources/*/sources.yaml files and return known source_ids."""
    known_ids: set[str] = set()
    valid_licences = set(vocab["licence_categories"].keys())
    valid_grades = set(vocab["quality_grades"].keys())
    valid_units = set(vocab["unit_types"])

    for path in sorted((ROOT / "sources").glob("*/sources.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        scope = data.get("state_code")
        if scope not in registry_codes() and scope != NATIONAL_SCOPE:
            errors.append(
                f"{path}: state_code '{scope}' is not a registry code or '{NATIONAL_SCOPE}'"
            )
        for src in data.get("sources", []):
            sid = src.get("source_id")
            if not sid:
                errors.append(f"{path}: source entry missing source_id")
                continue
            if sid in known_ids:
                errors.append(f"{path}: duplicate source_id '{sid}'")
            known_ids.add(sid)

            for req in ("publisher", "title", "url", "licence", "licence_category"):
                if not src.get(req):
                    errors.append(f"{path} [{sid}]: missing required field '{req}'")

            cat = src.get("licence_category")
            if cat not in valid_licences:
                errors.append(f"{path} [{sid}]: invalid licence_category '{cat}'")
            if cat in ("non_commercial", "restricted_or_unclear") and src.get("redistributable"):
                errors.append(
                    f"{path} [{sid}]: '{cat}' source cannot have redistributable=true"
                )

            grade = src.get("expected_grade")
            if grade and grade not in valid_grades:
                errors.append(f"{path} [{sid}]: invalid expected_grade '{grade}'")

            for layer in src.get("layers", []):
                if layer not in valid_units and layer not in ("polling_station", "polling_part"):
                    errors.append(f"{path} [{sid}]: unknown layer '{layer}'")

    return known_ids


def validate_events(
    vocab: dict[str, Any], known_sources: set[str], errors: list[str]
) -> None:
    """Validate all events/*/events.yaml files."""
    valid_event_types = set(vocab["event_types"])
    seen_events: set[str] = set()

    for path in sorted((ROOT / "events").glob("*/events.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for evt in data.get("events", []):
            eid = evt.get("event_id")
            if not eid:
                errors.append(f"{path}: event entry missing event_id")
                continue
            if eid in seen_events:
                errors.append(f"{path}: duplicate event_id '{eid}'")
            seen_events.add(eid)

            etype = evt.get("event_type")
            if etype not in valid_event_types:
                errors.append(f"{path} [{eid}]: invalid event_type '{etype}'")

            sid = evt.get("source_id")
            if sid not in known_sources:
                errors.append(f"{path} [{eid}]: unknown source_id '{sid}'")

            order_d = parse_iso_date(evt.get("order_date"), f"{path} [{eid}].order_date", errors)
            eff_d = parse_iso_date(
                evt.get("effective_date"), f"{path} [{eid}].effective_date", errors
            )
            if eff_d is None:
                errors.append(f"{path} [{eid}]: effective_date is required")
            elif order_d and order_d > eff_d:
                errors.append(
                    f"{path} [{eid}]: order_date ({order_d}) is after effective_date ({eff_d})"
                )


def validate_geoparquet(
    geom_path: Path,
    layer: dict[str, Any],
    vocab: dict[str, Any],
    required_cols: list[str],
    errors: list[str],
) -> None:
    """Validate GeoParquet metadata, seat count, attributes, and geometry validity."""
    lid = layer.get("layer_id", "<unknown>")
    table = pq.read_table(geom_path)
    meta = table.schema.metadata or {}
    if b"geo" not in meta:
        errors.append(f"{geom_path} [{lid}]: missing GeoParquet 'geo' metadata")

    missing_cols = [c for c in required_cols if c not in table.column_names]
    if missing_cols:
        errors.append(f"{geom_path} [{lid}]: missing columns {missing_cols}")
        return

    expected_count = layer.get("expected_count")
    if expected_count is not None and table.num_rows != expected_count:
        errors.append(
            f"{geom_path} [{lid}]: row count {table.num_rows} != expected_count {expected_count}"
        )

    if "state_code" not in table.column_names:
        errors.append(f"{geom_path} [{lid}]: missing 'state_code' column")
    else:
        known_codes = registry_codes()
        bad = sorted({c for c in table["state_code"].to_pylist() if c not in known_codes})
        if bad:
            errors.append(
                f"{geom_path} [{lid}]: state_code values not in schema/v0/states.json: {bad}"
            )

    valid_grades = set(vocab["quality_grades"].keys())
    valid_res = set(vocab["reservation_types"])
    grades = table["grade"].to_pylist()
    reservations = table["reservation"].to_pylist()
    wkbs = table["geometry"].to_pylist()

    for idx, (grade, res, wkb) in enumerate(zip(grades, reservations, wkbs)):
        if grade not in valid_grades:
            errors.append(f"{geom_path} [{lid}] row {idx}: invalid grade '{grade}'")
        if res not in valid_res:
            errors.append(f"{geom_path} [{lid}] row {idx}: invalid reservation '{res}'")
        if not wkb:
            errors.append(f"{geom_path} [{lid}] row {idx}: null/empty geometry")
            continue
        geom = from_wkb(wkb)
        if geom.is_empty or not geom.is_valid:
            errors.append(f"{geom_path} [{lid}] row {idx}: invalid or empty geometry")


def validate_boundaries(
    vocab: dict[str, Any], known_sources: set[str], errors: list[str]
) -> tuple[int, list[str], list[str]]:
    """Validate every boundaries/*/manifest.yaml.

    Returns (geoparquet_checked, not_built, checksum_drift).

    Some layers are too large to commit and are rebuilt from the published
    source instead; their manifests carry `tracked: false` with the checksums
    needed to verify a rebuild. For those, an absent file is the normal state,
    not an error - but an absent file that is NOT declared untracked still is,
    so a layer cannot go missing silently.
    """
    valid_units = set(vocab["unit_types"])
    tables_spec = json.loads(TABLES_PATH.read_text(encoding="utf-8"))
    bv_spec = next(t for t in tables_spec["tables"] if t["name"] == "boundary_version")
    required_cols = bv_spec["required_columns"]
    geoparquet_checked = 0
    not_built: list[str] = []
    checksum_drift: list[str] = []

    for path in sorted((ROOT / "boundaries").glob("*/manifest.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        manifest_scope = data.get("state_code")
        if manifest_scope not in registry_codes() and manifest_scope != NATIONAL_SCOPE:
            errors.append(
                f"{path}: state_code '{manifest_scope}' is not a registry code or "
                f"'{NATIONAL_SCOPE}'"
            )
        for layer in data.get("layers", []):
            lid = layer.get("layer_id", "<unknown>")
            if layer.get("unit_type") not in valid_units:
                errors.append(f"{path} [{lid}]: invalid unit_type '{layer.get('unit_type')}'")

            sid = layer.get("source_id")
            if sid not in known_sources:
                errors.append(f"{path} [{lid}]: unknown source_id '{sid}'")

            v_from = parse_iso_date(layer.get("valid_from"), f"{path} [{lid}].valid_from", errors)
            v_to = parse_iso_date(layer.get("valid_to"), f"{path} [{lid}].valid_to", errors)
            if v_from is None:
                errors.append(f"{path} [{lid}]: valid_from is required")
            elif v_to is not None and v_from >= v_to:
                errors.append(f"{path} [{lid}]: valid_from ({v_from}) must be < valid_to ({v_to})")

            rel_file = layer.get("file")
            if rel_file:
                geom_path = ROOT / rel_file
                tracked = layer.get("tracked", True)
                if not geom_path.exists():
                    if tracked:
                        errors.append(
                            f"{path} [{lid}]: referenced file not found: {rel_file}"
                        )
                    else:
                        if not layer.get("rebuild"):
                            errors.append(
                                f"{path} [{lid}]: tracked: false but no 'rebuild' "
                                f"command, so the layer cannot be reproduced"
                            )
                        if not layer.get("source_sha256"):
                            errors.append(
                                f"{path} [{lid}]: tracked: false but no "
                                f"'source_sha256', so a rebuild cannot be checked "
                                f"against the source it came from"
                            )
                        not_built.append(lid)
                else:
                    validate_geoparquet(geom_path, layer, vocab, required_cols, errors)
                    geoparquet_checked += 1
                    # Hashing every untracked layer costs half a gigabyte of
                    # reads on each run, for a signal that is informational
                    # rather than an error. It is therefore opt-in: the
                    # pipeline's own --verify does it on demand, and
                    # IPGC_CHECK_BUILD_SHA=1 turns it on here.
                    expected = layer.get("build_sha256")
                    if (
                        expected
                        and os.environ.get("IPGC_CHECK_BUILD_SHA") == "1"
                        and _sha256(geom_path) != expected
                    ):
                        checksum_drift.append(lid)

    return geoparquet_checked, not_built, checksum_drift


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_ac_edition(errors: list[str]) -> None:
    """Gate the AC layer against the 2008 order rather than against its own row count.

    A constituency layer must never hold two rows for one seat, and must never
    claim more seats than the legal order allows. Falling short is a documented
    gap, not an error: the coverage dashboard reports it.
    """
    spec_path = ROOT / "schema" / "v0" / "ac_2008_expected.json"
    if not spec_path.exists():
        return
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    # Seats that cannot have geometry (e.g. Sikkim's Sangha, elected by monasteries)
    # are subtracted: a boundary layer must not contain them.
    non_territorial = {
        code: len(seats) for code, seats in spec.get("non_territorial_seats", {}).items()
    }
    expected: dict[str, int] = {
        code: n - non_territorial.get(code, 0) for code, n in spec["states"].items()
    }

    # Applies to every AC layer of this edition, pilot layers included, so a
    # state whose seats arrive as multi-part features cannot pass unnoticed.
    #
    # Edition matters: the counts above are the 2008 order's. Jammu and Kashmir
    # went from 83 seats to 90 under the 2022 delimitation, so checking
    # jk-ac-2022 against the 2008 allocation would report a correct layer as
    # holding more seats than the law allows. A layer whose valid_from is after
    # an order that renumbered its state is governed by that order instead, and
    # has no expectation recorded here yet.
    renumbering = json.loads(
        (ROOT / "schema" / "v0" / "ac_renumbering.json").read_text(encoding="utf-8")
    )
    superseded: dict[str, date] = {}
    for entry in renumbering.get("renumbered_after_2008", []):
        eff = entry.get("effective_date")
        if eff:
            superseded[entry["state_code"]] = date.fromisoformat(eff)

    for ac_path in sorted(ROOT.glob("boundaries/*/*.parquet")):
        table = pq.read_table(ac_path)
        if "unit_type" not in table.column_names:
            continue
        if set(table["unit_type"].to_pylist()) != {"ac"}:
            continue
        starts = [d for d in table["valid_from"].to_pylist() if d]
        layer_start = min(starts) if starts else None
        layer_states = set(table["state_code"].to_pylist())
        if layer_start is not None and all(
            st in superseded and layer_start >= superseded[st] for st in layer_states
        ):
            # A post-renumbering edition: duplicate and zero-seat checks still
            # apply, but not the 2008 allocation.
            _check_ac_layer(ac_path, table, None, errors)
            continue
        _check_ac_layer(ac_path, table, expected, errors)


def _check_ac_layer(
    ac_path: Path, table: Any, expected: dict[str, int] | None, errors: list[str]
) -> None:
    """Duplicate-seat, zero-seat and over-legal-count checks for one AC layer.

    `expected` is None for a layer whose edition the 2008 allocation does not
    govern. The structural checks - no duplicate seat, no seat_no 0 - still run,
    because those are true of any constituency layer in any edition.
    """
    states = table["state_code"].to_pylist()
    seats = table["seat_no"].to_pylist()

    pairs = Counter(zip(states, seats))
    duplicates = sorted(pair for pair, n in pairs.items() if n > 1)
    if duplicates:
        errors.append(
            f"{ac_path}: {len(duplicates)} duplicate (state_code, seat_no) pair(s), "
            f"first few {duplicates[:5]} - multi-part seats must be dissolved"
        )

    zero_seats = sum(1 for s in seats if not s)
    if zero_seats:
        errors.append(
            f"{ac_path}: {zero_seats} row(s) with seat_no 0 - non-constituency areas "
            f"belong in the unassigned_area layer"
        )

    if expected is None:
        return

    present = Counter(states)
    for code, count in sorted(present.items()):
        allowed = expected.get(code)
        if allowed is None:
            errors.append(
                f"{ac_path}: {code} has {count} seats but no entry in "
                f"schema/v0/ac_2008_expected.json - either it has no assembly "
                f"under this edition or the reference table is incomplete"
            )
        elif count > allowed:
            errors.append(
                f"{ac_path}: {code} has {count} seats, more than the {allowed} territorial "
                f"seats in the 2008 order"
            )


def validate_manifest_counts(errors: list[str]) -> None:
    """A layer's expected_count may not exceed a legal_count it declares."""
    for path in sorted((ROOT / "boundaries").glob("*/manifest.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for layer in data.get("layers", []):
            legal = layer.get("legal_count")
            expected = layer.get("expected_count")
            if legal is not None and expected is not None and expected > legal:
                errors.append(
                    f"{path} [{layer.get('layer_id')}]: expected_count {expected} "
                    f"exceeds legal_count {legal}"
                )


def validate_ac_renumbering(errors: list[str]) -> None:
    """The edition table decides which rosters may be linked, so gate its shape."""
    path = ROOT / "schema" / "v0" / "ac_renumbering.json"
    if not path.exists():
        return
    spec = json.loads(path.read_text(encoding="utf-8"))
    known = registry_codes()
    try:
        date.fromisoformat(spec["edition_start"])
    except (KeyError, ValueError):
        errors.append(f"{path}: edition_start must be an ISO date")
    for entry in spec.get("renumbered_after_2008", []):
        code = entry.get("state_code")
        if code not in known:
            errors.append(f"{path}: state_code '{code}' is not a registry code")
        parse_iso_date(entry.get("effective_date"), f"{path} [{code}].effective_date", errors)
        if entry.get("linkable_until") is None and not entry.get("never_linkable"):
            errors.append(
                f"{path} [{code}]: needs either linkable_until or never_linkable"
            )
        if not (entry.get("reason") or "").strip():
            errors.append(f"{path} [{code}]: missing reason")


def validate_polling_inventory(errors: list[str]) -> None:
    """Gate the Form 20 polling inventory, and that its register stays unpublished.

    The Form 20 licence is unconfirmed, so the station register must remain in
    the gitignored data/polling directory and only counts may be committed.
    """
    inv_path = ROOT / "docs" / "polling_inventory.json"
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    if "data/polling/" not in [line.strip() for line in gitignore]:
        errors.append(
            ".gitignore: 'data/polling/' must stay ignored - the Form 20 station "
            "register is not redistributable"
        )
    tracked = sorted((ROOT / "data" / "polling").glob("*.parquet")) if (
        ROOT / "data" / "polling"
    ).exists() else []
    if not inv_path.exists():
        return

    inv = json.loads(inv_path.read_text(encoding="utf-8"))
    if inv.get("redistributable") is not False:
        errors.append(f"{inv_path}: must declare redistributable: false")

    for entry in inv.get("extracts", []):
        for key in (
            "file",
            "stations_registered",
            "acs_covered",
            "acs_unmatched_to_geometry",
            "stations_without_geometry_link",
        ):
            if key not in entry:
                errors.append(f"{inv_path} [{entry.get('file', '?')}]: missing '{key}'")
        if entry.get("stations_registered", 0) < 0:
            errors.append(f"{inv_path} [{entry['file']}]: negative station count")
        if entry.get("stations_registered", 0) > 0 and not entry.get("ac_no_source"):
            errors.append(
                f"{inv_path} [{entry['file']}]: stations registered without an "
                f"ac_no_source breakdown; how a seat number was obtained must be stated"
            )
        if entry.get("stations_registered", 0) > 0 and not entry.get("link_status"):
            errors.append(
                f"{inv_path} [{entry['file']}]: stations registered without a "
                f"link_status breakdown; an unlinked station must say why"
            )
    # The inventory is aggregate counts; it must never carry station-level rows.
    record_level = {"station_id", "station_no", "point", "ac_version_id", "part_id"}
    for entry in inv.get("extracts", []):
        leaked = sorted(record_level & set(entry))
        if leaked:
            errors.append(
                f"{inv_path} [{entry.get('file', '?')}]: carries record-level fields "
                f"{leaked}; the inventory may hold counts only"
            )
    _ = tracked


def validate_form20_pdf_inventory(errors: list[str]) -> None:
    """Gate the Form 20 PDF digitisation inventory.

    Three things must hold. The extracted tables stay unpublished, because the
    CEO reuse terms are unconfirmed. The inventory carries counts only, never
    rows. And every document states its checksum outcome: a digitised sheet
    without an arithmetic verdict is an unverified claim about an election, and
    this repository does not publish those.
    """
    inv_path = ROOT / "docs" / "form20_pdf_inventory.json"
    if not inv_path.exists():
        return

    gitignore = [
        line.strip()
        for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    ]
    if "data/polling/" not in gitignore:
        errors.append(
            ".gitignore: 'data/polling/' must stay ignored - digitised Form 20 "
            "tables are not redistributable"
        )

    inv = json.loads(inv_path.read_text(encoding="utf-8"))
    if inv.get("redistributable") is not False:
        errors.append(f"{inv_path}: must declare redistributable: false")

    record_level = {
        "station_id", "result_id", "tally_id", "station_no", "votes",
        "candidate_name_resolved", "point",
    }
    for doc in inv.get("documents", []):
        label = doc.get("file", "?")
        for key in ("file", "stations", "result_rows", "checksum_ok", "checksum_failed"):
            if key not in doc:
                errors.append(f"{inv_path} [{label}]: missing '{key}'")
        leaked = sorted(record_level & set(doc))
        if leaked:
            errors.append(
                f"{inv_path} [{label}]: carries record-level fields {leaked}; "
                f"the inventory may hold counts only"
            )
        stations = doc.get("stations", 0)
        ok = doc.get("checksum_ok", 0)
        bad = doc.get("checksum_failed", 0)
        if stations and ok + bad != stations:
            errors.append(
                f"{inv_path} [{label}]: {stations} stations but {ok + bad} checksum "
                f"verdicts; every digitised row must be either verified or flagged"
            )
        if stations and not doc.get("ac_no_source"):
            errors.append(
                f"{inv_path} [{label}]: rows registered without an ac_no_source; "
                f"how the seat number was obtained must be stated"
            )
        if doc.get("result_rows", 0) and not doc.get("engines"):
            errors.append(f"{inv_path} [{label}]: missing 'engines'")

    totals = inv.get("totals") or {}
    if inv.get("documents") and not totals:
        errors.append(f"{inv_path}: missing totals block")
    for key in ("documents", "stations", "result_rows", "checksum_ok", "checksum_failed"):
        if totals and key not in totals:
            errors.append(f"{inv_path}: totals missing '{key}'")
    if totals:
        summed = sum(d.get("stations", 0) for d in inv.get("documents", []))
        if totals.get("stations") != summed:
            errors.append(
                f"{inv_path}: totals.stations {totals.get('stations')} does not "
                f"match the sum of the documents ({summed})"
            )


def validate_booth_tables(errors: list[str]) -> None:
    """The new booth tables must be declared in the schema before use."""
    tables = json.loads(
        (ROOT / "schema" / "v0" / "tables.json").read_text(encoding="utf-8")
    )
    names = {t["name"] for t in tables.get("tables", [])}
    for required in ("booth_result", "booth_tally"):
        if required not in names:
            errors.append(f"schema/v0/tables.json: missing table '{required}'")


def main() -> int:
    """Run all validation gates and print a summary."""
    vocab = load_vocabularies()
    errors: list[str] = []

    known_sources = validate_sources(vocab, errors)
    validate_events(vocab, known_sources, errors)
    geoparquet_checked, not_built, drift = validate_boundaries(
        vocab, known_sources, errors
    )
    validate_ac_edition(errors)
    validate_manifest_counts(errors)
    validate_ac_renumbering(errors)
    validate_polling_inventory(errors)
    validate_form20_pdf_inventory(errors)
    validate_booth_tables(errors)

    if errors:
        print(f"VALIDATION FAILED ({len(errors)} error(s)):")
        for err in errors:
            print(f"  - {err}")
        return 1

    print(
        f"VALIDATION PASSED: {len(known_sources)} sources and "
        f"{geoparquet_checked} GeoParquet layer(s) verified against "
        f"{len(registry_codes())} registry state/UT codes."
    )
    if not_built:
        print(
            f"  {len(not_built)} layer(s) not built locally and rebuilt on demand: "
            f"{', '.join(sorted(not_built))}"
        )
        print("  Run the 'rebuild' command in each manifest entry to materialise them.")
    if drift:
        # Worth saying out loud rather than hiding: geometry repair depends on
        # the GEOS build, so a correct rebuild can still differ byte for byte.
        print(
            f"  {len(drift)} layer(s) differ from the recorded build_sha256: "
            f"{', '.join(sorted(drift))}"
        )
        print("  Expected across differing GEOS/pyarrow builds; check if unexpected.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
