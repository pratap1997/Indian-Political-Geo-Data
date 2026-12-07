"""Assemble the atlas as a site that may lawfully be published.

The viewer directory is not publishable. It is a working directory: it holds
whatever has been built locally, and six of the eight district years in it are
digitised from the Administrative Atlas of India under terms that grant no
redistribution right at all. Copying viewer/ to a web host would publish them.

So publishing is not a copy. It is a filter, and this module is that filter.
Every file it includes must trace to a source the register marks
redistributable; anything else is refused by name, and a refusal is an error
rather than a warning, because the failure mode here is silent and legal.

Writes site/ -- gitignored, rebuilt, never committed.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
VIEWER = ROOT / "viewer"
SITE = ROOT / "site"
REGISTER = ROOT / "docs" / "register.json"


class NotPublishable(RuntimeError):
    """Raised when something without a redistribution right would be published."""


def sources() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for path in sorted((ROOT / "sources").glob("*/sources.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for src in data.get("sources", []):
            out[src["source_id"]] = src
    return out


def credits_for(source_ids: set[str]) -> list[dict[str, str]]:
    """Attribution is a licence condition for most of these, not a courtesy."""
    known = sources()
    out = []
    # One line per publisher and licence. Four DataMeet layers are four
    # entries in the register and one credit on the page; repeating the name
    # four times satisfies nobody and reads as a bug.
    seen: set[tuple[str, str]] = set()
    for sid in sorted(source_ids):
        src = known.get(sid)
        if src is None:
            raise NotPublishable(f"{sid} is not in any sources.yaml")
        if not src.get("redistributable"):
            raise NotPublishable(
                f"{sid} carries no redistribution right and cannot be published"
            )
        publisher = src.get("publisher") or src.get("name") or sid
        licence = " ".join(str(src.get("licence", "")).split())
        if (publisher, licence) in seen:
            out[[c["publisher"] for c in out].index(publisher)]["source_ids"].append(sid)
            continue
        seen.add((publisher, licence))
        out.append(
            {
                "source_ids": [sid],
                "licence": licence,
                "url": src.get("url", ""),
                "publisher": publisher,
            }
        )
    return out


def seat_sources() -> set[str]:
    """Every source behind a drawn constituency, read from the register."""
    if not REGISTER.exists():
        raise NotPublishable("docs/register.json is missing; run pipelines/build_register.py")
    register = json.loads(REGISTER.read_text(encoding="utf-8"))
    index_path = VIEWER / "seats" / "index.json"
    if not index_path.exists():
        raise NotPublishable(
            "viewer/seats/index.json is missing; run "
            "python -m pipelines.build_viewer_data --epochs"
        )
    drawn = {
        lic["layer_id"]
        for entry in json.loads(index_path.read_text(encoding="utf-8")).values()
        for lic in entry["licences"]
    }
    out: set[str] = set()
    for sheet in register["register"]:
        for layer in sheet["geometry"]:
            if layer["layer_id"] not in drawn:
                continue
            if layer["sheet_status"] != "open_geometry":
                raise NotPublishable(
                    f"{layer['layer_id']} is drawn by the atlas but the register "
                    f"calls it {layer['sheet_status']}"
                )
            out.add(sheet_source(register, layer["layer_id"]))
    return out


def sheet_source(register: dict[str, Any], layer_id: str) -> str:
    for sheet in register["register"]:
        for layer in sheet["geometry"]:
            if layer["layer_id"] == layer_id:
                # The register stores the manifest path; the source id lives
                # in the manifest beside the layer.
                manifest = yaml.safe_load(
                    (ROOT / layer["manifest"]).read_text(encoding="utf-8")
                )
                for entry in manifest.get("layers", []):
                    if entry["layer_id"] == layer_id:
                        return entry["source_id"]
    raise NotPublishable(f"no source recorded for {layer_id}")


def build(include_villages: bool = False) -> dict[str, Any]:
    # Empty the directory rather than removing it. A web server serving the
    # site holds it as its working directory, and on Windows that makes the
    # directory itself undeletable while every file inside it is replaceable.
    SITE.mkdir(parents=True, exist_ok=True)
    for child in SITE.iterdir():
        shutil.rmtree(child) if child.is_dir() else child.unlink()

    included: list[str] = []
    refused: list[dict[str, str]] = []
    source_ids: set[str] = set()

    def copy(rel: str) -> None:
        src = VIEWER / rel
        if not src.exists():
            raise NotPublishable(f"viewer/{rel} is missing; build the viewer data first")
        dst = SITE / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        included.append(rel)

    copy("index.html")

    # The 2008 file. Its geometry is DataMeet's; the village counts on each
    # seat are numbers derived from the Survey of India layer, not that
    # layer's geometry, but the condition travels with them either way.
    copy("india.json")
    source_ids |= {
        "datameet-maps-in-ac-2008",
        "datameet-maps-in-pc-2019",
        "datameet-districts-in-2011",
        "nwic-soi-village-boundaries",
    }

    # Constituency editions. Each file states its own redistributability and
    # is refused if it does not.
    seats_index = json.loads((VIEWER / "seats" / "index.json").read_text(encoding="utf-8"))
    for key, entry in sorted(seats_index.items()):
        if not entry.get("every_layer_here_is_redistributable"):
            refused.append({"file": f"seats/{key}.json", "why": "declares a restricted layer"})
            continue
        copy(f"seats/{key}.json")
    copy("seats/index.json")
    source_ids |= seat_sources()

    # District years, which is where the refusals actually happen.
    district_index_path = VIEWER / "districts" / "index.json"
    if district_index_path.exists():
        district_index = json.loads(district_index_path.read_text(encoding="utf-8"))
        kept: dict[str, Any] = {}
        for year, entry in sorted(district_index.items()):
            if entry.get("restricted"):
                refused.append(
                    {
                        "file": f"districts/{year}.json",
                        "why": "digitised from the Administrative Atlas of India; "
                               "no redistribution right",
                    }
                )
                continue
            copy(f"districts/{year}.json")
            kept[year] = entry
            source_ids.add(f"datameet-districts-in-{year}")
        # The index must list only what is served, or the page offers a year
        # that is not there and the slider fetches a 404.
        (SITE / "districts" / "index.json").write_text(
            json.dumps(kept, separators=(",", ":")), encoding="utf-8"
        )
        included.append("districts/index.json")

    if include_villages:
        village_index = VIEWER / "villages" / "index.json"
        if village_index.exists():
            copy("villages/index.json")
            for state in json.loads(village_index.read_text(encoding="utf-8")):
                copy(f"villages/{state}.json")
            source_ids.add("nwic-soi-village-boundaries")

    credits = credits_for(source_ids)
    manifest = {
        "reference": "The India Constituency Atlas, as a publishable site",
        "generated_by": "pipelines/build_publishable_site.py",
        "what_this_is": (
            "Everything in this directory traces to a source that grants a "
            "redistribution right. Anything that does not was refused by name "
            "and is listed under refused, not quietly omitted."
        ),
        "files": sorted(included),
        "refused": refused,
        "attribution_is_a_condition": credits,
        "bytes": sum((SITE / f).stat().st_size for f in included),
    }
    (SITE / "ATTRIBUTION.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    lines = [
        "# Attribution",
        "",
        "The India Constituency Atlas is built by the India Political Geography",
        "Commons from the sources below. Attribution is a licence condition for",
        "these, not a courtesy.",
        "",
    ]
    for c in credits:
        lines.append(f"- **{c['publisher']}** — {c['licence']}" + (f" — {c['url']}" if c["url"] else ""))
    lines.extend(
        [
            "",
            "## What is deliberately not here",
            "",
            "District boundaries for 1941 to 1991 are digitised from the",
            "Administrative Atlas of India by India State Stories and carry no",
            "redistribution right, so they are not published. They can be rebuilt",
            "locally with `python -m pipelines.build_viewer_data --districts`.",
            "",
            "Constituency geometry for the pre-2008 editions of most states is held",
            "under research-use terms and is likewise not published. The atlas says",
            "so on the face of each edition, state by state, with the reason.",
            "",
        ]
    )
    (SITE / "ATTRIBUTION.md").write_text("\n".join(lines), encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--villages", action="store_true",
                    help="include the per-state village layers (about 40 MB)")
    args = ap.parse_args(argv)
    manifest = build(args.villages)
    print(f"site/ holds {len(manifest['files'])} files, "
          f"{manifest['bytes'] / 1e6:.1f} MB")
    for entry in manifest["refused"]:
        print(f"  refused {entry['file']}: {entry['why']}")
    print(f"  attribution required for {len(manifest['attribution_is_a_condition'])} sources")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
