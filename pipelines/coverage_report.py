"""Generate docs/COVERAGE.md from boundary manifests and source registers."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import pyarrow.parquet as pq
import yaml

from pipelines.states import load_registry, registry_entry

ROOT = Path(__file__).resolve().parent.parent

# DataMeet's indian_village_boundaries repo covers these states only (ODbL).
ODBL_VILLAGE_STATES = {"BR", "GA", "GJ", "KA", "KL", "MH", "OR", "RJ", "SK"}


def generate_report() -> str:
    lines: list[str] = [
        "# Coverage & Gap Tracker",
        "",
        "Generated from `boundaries/*/manifest.yaml` and `sources/*/sources.yaml`.",
        "",
        "## Boundary Layers",
        "",
        "| State | Layer ID | Type | Edition | Valid From | Valid To | Expected Count | Status | Source |",
        "| --- | --- | --- | --- | --- | --- | ---: | --- | --- |",
    ]

    for mpath in sorted((ROOT / "boundaries").glob("*/manifest.yaml")):
        data = yaml.safe_load(mpath.read_text(encoding="utf-8")) or {}
        st = data.get("state_code", "?")
        for layer in data.get("layers", []):
            v_to = layer.get("valid_to") or "present"
            lines.append(
                f"| {st} | `{layer['layer_id']}` | `{layer['unit_type']}` | "
                f"{layer.get('edition', '')} | {layer.get('valid_from', '')} | {v_to} | "
                f"{layer.get('expected_count', '')} | `{layer.get('status', '')}` | "
                f"`{layer.get('source_id', '')}` |"
            )

    lines.extend(
        [
            "",
            "## Source Audit & Gaps",
            "",
            "| State | Source ID | Licence | Category | Redistributable | Status | Notes |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
    )

    for spath in sorted((ROOT / "sources").glob("*/sources.yaml")):
        data = yaml.safe_load(spath.read_text(encoding="utf-8")) or {}
        st = data.get("state_code", "?")
        for src in data.get("sources", []):
            # A note may run to several paragraphs. A newline inside a table
            # cell ends the row, so twelve of these notes were silently
            # breaking the source table: fold the whole note onto one line.
            notes = " ".join((src.get("notes") or "").split()).replace("|", "/")
            licence = " ".join(str(src.get("licence", "")).split())
            lines.append(
                f"| {st} | `{src['source_id']}` | {licence.replace('|', '/')} | "
                f"`{src.get('licence_category', '')}` | {src.get('redistributable', False)} | "
                f"`{src.get('status', '')}` | {notes} |"
            )

    lines.extend(
        [
            "",
            "## National State / UT Coverage (from GeoParquet)",
            "",
            "State codes are canonical IPGC codes from `schema/v0/states.json`; upstream",
            "name spellings are resolved through `pipelines/states.py`.",
            "",
        ]
    )
    counts: dict[str, dict[str, int]] = defaultdict(lambda: {"ac": 0, "pc": 0, "d01": 0, "d11": 0})
    in_dir = ROOT / "boundaries" / "in"
    layer_map = [
        ("in_ac_2008.parquet", "ac"),
        ("in_pc_2008.parquet", "pc"),
        ("in_district_2001.parquet", "d01"),
        ("in_district_2011.parquet", "d11"),
    ]
    for fname, key in layer_map:
        fpath = in_dir / fname
        if fpath.exists():
            tbl = pq.read_table(fpath, columns=["state_code"])
            for st in tbl["state_code"].to_pylist():
                norm = (st or "UNKNOWN").strip().upper()
                counts[norm][key] += 1

    registry_order = [e["state_code"] for e in load_registry()["states"]]
    if counts:
        lines.extend(
            [
                "| Code | State / UT | AC (2008) | PC (2008) | Dist (2001) | Dist (2011) | DataMeet ODbL Villages |",
                "| --- | --- | ---: | ---: | ---: | ---: | --- |",
            ]
        )
        for st in sorted(
            counts, key=lambda c: (registry_order.index(c) if c in registry_order else 999, c)
        ):
            c = counts[st]
            name = registry_entry(st)["name_en"] if st in registry_order else "UNRESOLVED"
            vil = "available (ODbL)" if st in ODBL_VILLAGE_STATES else "gap"
            lines.append(
                f"| {st} | {name} | {c['ac']} | {c['pc']} | {c['d01']} | {c['d11']} | {vil} |"
            )
        lines.extend(
            [
                "",
                f"{len(counts)} of {len(registry_order)} registry entries carry geometry.",
            ]
        )

    lines.extend(ac_edition_section())
    lines.extend(ac_gap_section())
    lines.extend(polling_section())
    lines.extend(conflict_section())
    lines.append("")
    return "\n".join(lines)


def ac_edition_section() -> list[str]:
    """Report the AC layer against the 2008 order, naming the seats still missing."""
    report_path = ROOT / "boundaries" / "in" / "ac_edition_report.json"
    lines = ["", "## AC 2008 Edition Audit", ""]
    if not report_path.exists():
        lines.append("No edition report found; run `python -m pipelines.ingest_national`.")
        return lines

    report = json.loads(report_path.read_text(encoding="utf-8"))
    short = [s for s in report["per_state"] if s["delta"] not in (None, 0)]
    lines.extend(
        [
            f"The source shapefile holds one feature per polygon *part*, not per seat. "
            f"{report['multipart_seats_dissolved']} seats arrived as 2-3 separate features "
            f"and were dissolved; {report['unassigned_features']} features carrying "
            f"`AC_NO 0` and a blank name were not constituencies at all and moved to "
            f"`in-ac-2008-unassigned`.",
            "",
            f"- Seats present: **{report['present_total']}**",
            f"- Seats in the 2008 order: **{report['legal_total']}**, of which "
            f"**{report['expected_total']}** can have geometry "
            f"(reference status: `{report['expected_status']}`, "
            f"see `schema/v0/ac_2008_expected.json`)",
            f"- Shortfall: **{report['expected_total'] - report['present_total']}** seats",
            "",
        ]
    )
    non_terr = report.get("non_territorial_seats") or {}
    if non_terr:
        lines.extend(
            [
                "Non-territorial seats, excluded from the geometry target because they have "
                "no electorate defined by area:",
                "",
                "| State | Seat | Name | Reason | Status |",
                "| --- | ---: | --- | --- | --- |",
            ]
        )
        for code, seats in sorted(non_terr.items()):
            for seat in seats:
                lines.append(
                    f"| {code} | {seat['seat_no']} | {seat['name']} | {seat['reason']} "
                    f"| `{seat.get('status', '')}` |"
                )
        lines.append("")

    if short:
        lines.extend(
            [
                "| State | Present | Territorial seats in the 2008 order | Delta |",
                "| --- | ---: | ---: | ---: |",
            ]
        )
        for s in short:
            lines.append(
                f"| {s['state_code']} | {s['present']} | {s['expected']} | {s['delta']:+d} |"
            )
        lines.extend(
            [
                "",
                "These are missing geometry, not naming errors: the seat numbers are absent "
                "from the source file. `ramseraph-lgd-boundaries` was audited as a fill on "
                "2026-12-03 and **does not supply them** - it draws on the same upstream "
                "Bharatmaps AC/PC service and has byte-identical gaps (Gujarat 45-56 and "
                "160-167, Madhya Pradesh 205-208). A genuinely independent source is needed: "
                "the ECI order schedules or state CEO maps, digitised.",
            ]
        )
    else:
        lines.append("Every state matches the 2008 order.")
    return lines


def compact_runs(numbers: list[int]) -> str:
    """Render [45..56, 160..167] as "45-56, 160-167" rather than one false range."""
    if not numbers:
        return ""
    runs: list[tuple[int, int]] = []
    start = prev = numbers[0]
    for n in numbers[1:]:
        if n == prev + 1:
            prev = n
            continue
        runs.append((start, prev))
        start = prev = n
    runs.append((start, prev))
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in runs)


def polling_section() -> list[str]:
    """Report Form 20 station register coverage: counts only, aggregated by state."""
    path = ROOT / "docs" / "polling_inventory.json"
    if not path.exists():
        return []
    inv = json.loads(path.read_text(encoding="utf-8"))
    extracts = inv.get("extracts", [])
    if not extracts:
        return []
    totals = inv.get("totals", {})

    lines = [
        "",
        "## Polling Station Register (Form 20)",
        "",
        "Built by `pipelines/ingest_form20.py` from state CEO Form 20 result sheets. "
        "Form 20 is tabulated by polling station serial number, so it gives a dated "
        "station roster per AC but **no coordinates**: stations are registered without "
        "geometry. The register itself stays in the gitignored `data/polling/` because "
        f"the licence terms of `{inv.get('source_id')}` are unconfirmed; only these "
        "counts are published.",
        "",
    ]
    if totals:
        lines.extend(
            [
                f"- Extracts processed: **{totals.get('files', 0)}**",
                f"- Stations registered: **{totals.get('stations', 0):,}**",
                f"- Linked to an AC boundary: **{totals.get('linked', 0):,}**",
                f"- Unlinked: **{totals.get('unlinked', 0):,}**",
                f"- Refused or failed: **{totals.get('refused_or_failed', 0)}**",
                "",
            ]
        )

    reasons: dict[str, int] = defaultdict(int)
    by_state: dict[str, dict[str, int]] = defaultdict(
        lambda: {"files": 0, "stations": 0, "linked": 0}
    )
    years: set[str] = set()
    for e in extracts:
        for reason, n in (e.get("link_status") or {}).items():
            reasons[reason] += n
        state = (e.get("state_hint") or e["file"].split("/")[0]).title()
        by_state[state]["files"] += 1
        by_state[state]["stations"] += e.get("stations_registered", 0)
        by_state[state]["linked"] += (e.get("link_status") or {}).get("linked", 0)
        for label in (e.get("elections") or {}):
            if ":" in label:
                years.add(label.rsplit(":", 1)[1])

    if years:
        span = f"{min(years)}-{max(years)}"
        lines.append(f"Elections covered span **{span}**.")
        lines.append("")

    if reasons:
        lines.extend(
            [
                "Why a station is unlinked. A Form 20 roster names its constituency by "
                "number, and a number only means the same seat inside one delimitation "
                "edition, so rosters outside the 2008 window are registered without "
                "geometry rather than attached to a seat that shares a number "
                "(`schema/v0/ac_renumbering.json`).",
                "",
                "| link_status | Stations | Meaning |",
                "| --- | ---: | --- |",
            ]
        )
        meaning = {
            "linked": "attached to a 2008-edition AC boundary",
            "no_geometry_for_seat": "right edition, but this repo has no geometry for that seat",
            "pre_2008_edition": "poll predates 19 May 2008, so it used 1976-order numbering",
            "renumbered_2014": "Andhra Pradesh bifurcation renumbered the seats",
            "renumbered_2019": "state or UT has no 2008-edition assembly numbering",
            "renumbered_2022": "Jammu and Kashmir delimitation renumbered the seats",
            "renumbered_2023": "Assam delimitation redrew boundaries and numbering",
        }
        for reason, n in sorted(reasons.items(), key=lambda kv: -kv[1]):
            lines.append(f"| `{reason}` | {n:,} | {meaning.get(reason, '')} |")
        lines.append("")

    lines.extend(
        [
            "| State | Extracts | Stations | Linked |",
            "| --- | ---: | ---: | ---: |",
        ]
    )
    for state in sorted(by_state):
        c = by_state[state]
        lines.append(f"| {state} | {c['files']} | {c['stations']:,} | {c['linked']:,} |")

    failures = inv.get("failures") or []
    if failures:
        lines.extend(["", f"{len(failures)} extract(s) refused or failed:", ""])
        for f in failures[:20]:
            lines.append(f"- `{f['file']}`: {f['error']}")

    lines.extend(
        [
            "",
            "The Gujarat 2022 extract is an independent check on the AC gap: its unlinked "
            "stations fall in exactly the 20 seat numbers that the spatial analysis found "
            "missing, reached from the electoral side rather than the geometric one. Those "
            "4,467 stations are real and have no constituency boundary to attach to.",
        ]
    )
    return lines


def ac_gap_section() -> list[str]:
    """Per-gap diagnosis for the AC layer: what is missing, and in what way."""
    path = ROOT / "schema" / "v0" / "ac_2008_gaps.json"
    if not path.exists():
        return []
    spec = json.loads(path.read_text(encoding="utf-8"))
    lines = ["", "### Gap diagnosis", "", f"Investigated {spec['investigated_on']}.", ""]
    for mode, text in spec["failure_modes"].items():
        lines.append(f"- **`{mode}`** - {text}")
    lines.extend(
        [
            "",
            "| State | Seats | Locality | Failure | Envelope | Accounted |",
            "| --- | --- | --- | --- | ---: | ---: |",
        ]
    )
    for gap in spec["gaps"]:
        seats = f"{gap['seats'][0]}-{gap['seats'][-1]} ({len(gap['seats'])})"
        lines.append(
            f"| {gap['state_code']} | {seats} | {gap['locality']} | "
            f"`{gap['failure_mode']}` | {gap['envelope_km2']} km2 | "
            f"{gap['envelope_accounted_pct']}% |"
        )
    lines.extend(
        [
            "",
            "Gujarat's 20 seats are not absent from the source: their territory is there "
            "but carries `AC_NO 0` and a blank name, so it sits in `in-ac-2008-unassigned`, "
            "where the two envelope features are annotated with the seat numbers they "
            "contain. Splitting an envelope into its seats needs the order's ward-level "
            "schedule.",
            "",
            "Madhya Pradesh's 4 are worse than missing. Indore district is fully tiled by "
            "the five seats that are present, so the absent inner-city seats' territory is "
            "inside those polygons and a point query there returns the wrong constituency. "
            "Those five rows carry an `edition_warning` in `official_codes`.",
            "",
            "Seat names for all 24 are recorded in `schema/v0/ac_2008_gaps.json`, read from "
            "Wikipedia's numbered lists as a cross-check (CC BY-SA 4.0, so kept out of the "
            "published layers) and pending replacement by the ECI order itself.",
        ]
    )
    return lines


def conflict_section() -> list[str]:
    """Report state resolutions flagged during ingest, and the layers they affect."""
    conflicts_path = ROOT / "boundaries" / "in" / "state_conflicts.json"
    lines = ["", "## Flagged Conflicts", ""]
    if not conflicts_path.exists():
        lines.append("No conflict report found; run `python -m pipelines.ingest_national`.")
        return lines

    conflicts = json.loads(conflicts_path.read_text(encoding="utf-8"))
    if not conflicts:
        lines.append("No state-resolution conflicts.")
        return lines

    lines.extend(
        [
            "Rows whose state resolved to a registry entry that disagrees with the layer's",
            "validity date or its upstream code. These are edition problems, not naming",
            "problems: the geometry is kept and flagged, never silently reassigned.",
            "",
            "| Layer | Code | Upstream Name | Features | Date Conflict | Code Conflict |",
            "| --- | --- | --- | ---: | --- | --- |",
        ]
    )
    for c in conflicts:
        lines.append(
            f"| `{c['layer_id']}` | {c['state_code']} | {c['upstream_name']} | "
            f"{c['features']} | {c['date_conflict']} | {c['code_conflict']} |"
        )
    return lines


def main() -> None:
    out = ROOT / "docs" / "COVERAGE.md"
    out.write_text(generate_report(), encoding="utf-8")
    print(f"Wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
