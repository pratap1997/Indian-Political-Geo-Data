"""Generate docs/COVERAGE.md from boundary manifests and source registers."""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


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

    lines.append("")
    return "\n".join(lines)


def main() -> None:
    out = ROOT / "docs" / "COVERAGE.md"
    out.write_text(generate_report(), encoding="utf-8")
    print(f"Wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
