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
            notes = (src.get("notes") or "").replace("|", "/")
            lines.append(
                f"| {st} | `{src['source_id']}` | {src.get('licence', '')} | "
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

    lines.extend(conflict_section())
    lines.append("")
    return "\n".join(lines)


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
