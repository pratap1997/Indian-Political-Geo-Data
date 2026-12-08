"""Fetch and ingest Survey of India village boundaries from the National Water Data Portal.

This closes the largest hole in the archive. Villages have been a complete gap:
the only candidate until now was the DataMeet ODbL set, which is census-2001
vintage, covers 8 states, carries no LGD codes, and comes with the project's own
warning of "many errors both in data and boundaries". Neither pilot state was in
it.

This source is better on every axis that matters:

  authority   every feature carries src_agency "Survey of India (SOI)", the
              national mapping authority, rather than a community redraw
  coverage    all 36 states and union territories, including both pilot states
  codes       LGD codes for village, gram panchayat, block, subdistrict and
              district. Verified against our own census-coded layer: NWIC gives
              Chittoor dtcode 503 where the 2011 census code is 554, so these
              are the Local Government Directory series, not census codes. The
              ramseraph audit concluded LGD codes were unobtainable; they are
              obtainable here.
  licence     redistributable with attribution

Licence, in the portal's own words
----------------------------------
The National Water Data Portal's Copyright Policy states that material "may be
reproduced free of charge in any format or media without requiring specific
permission", subject to being reproduced accurately, not used in a derogatory or
misleading context, and with the source "prominently acknowledged" when
published onward. The CKAN record declares license_id "other-open". That is a
permissive attribution licence with no share-alike and no non-commercial clause,
so this geometry may enter the open core - the first authoritative village
geometry in the register that can.

Two caveats are recorded rather than smoothed over. The policy excludes material
"explicitly identified as being the copyright of a third party", and the
disclaimer directs users to the producing agency for clarification; the dataset
names Survey of India as producer, which is a Government of India body, but the
interaction of those two statements has not been confirmed with either agency.
And the portal's own metadata is internally inconsistent: the owning
organisation is listed as "Geological Survey of India" while the data producer
is described as Survey of India, with a blurb that describes GSI's remit. The
file's own src_agency field says Survey of India (SOI), which is what is
recorded.

Vintage
-------
Not published. Andhra Pradesh arrives with 13 districts, which is the structure
before its April 2022 reorganisation into 26, so that file is no later than
2022. Vintage must be established per state before any layer is graded above C.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import uuid
import zipfile
from datetime import date
from pathlib import Path
from typing import Any, Iterable

import pyarrow as pa
import pyarrow.parquet as pq

from pipelines.crs import WGS84_PROJJSON
from pipelines.states import UnknownStateError, resolve_state

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "nwic"
SOURCE_ID = "nwic-soi-village-boundaries"
LICENCE = "Government open data, attribution required (NWDP Copyright Policy)"
GRADE = "C"
METHOD = "official_vector"

CKAN_PACKAGE = "https://nwdp.nwic.gov.in/api/3/action/package_show?id=village-boundary"
# The source ships EPSG:7755 (WGS 84 / India NSF LCC). The archive's master
# format is EPSG:4326, so every geometry is reprojected on the way in.
SOURCE_CRS = "EPSG:7755"
TARGET_CRS = "EPSG:4326"

# The source names its files by its own abbreviations, which mostly match this
# archive's state codes but not always. Recorded rather than guessed, so an
# offline rerun finds an already-downloaded archive instead of refetching it.
ARCHIVE_STEM = {
    "LA": "lk",      # Ladakh
    "TG": "ts",      # Telangana
    "DH": "dh_dd",   # Dadra and Nagar Haveli and Daman and Diu
    "CT": "cg",      # Chhattisgarh
    "OR": "or",      # Odisha - matches, listed so the set is readable
}

_SLUG = re.compile(r"[^a-z0-9]+")
# Several property names in the source carry a trailing newline inside the key
# itself - "total_population_village\n" - so lookups strip before comparing.
_KEY = re.compile(r"\s+")


class VillageIngestError(RuntimeError):
    """Raised when the source does not look the way the ingest expects."""


def slug(value: str) -> str:
    # "&" folds to "and" first: the portal writes "Dadra and Nagar Haveli and
    # Daman & Diu" where the registry writes it out in full, and without this
    # the two never match.
    text_in = str(value or "").lower().replace("&", " and ")
    return _SLUG.sub("-", text_in).strip("-") or "unnamed"


def stable_uuid(key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"https://ipgc.in/id/{key}"))


def clean_props(props: dict[str, Any]) -> dict[str, Any]:
    """Normalise the source's property keys, which carry embedded newlines."""
    return {_KEY.sub("", str(k)).strip().lower(): v for k, v in props.items()}


def text(value: Any) -> str | None:
    s = str(value or "").strip()
    return s or None


# ---------------------------------------------------------------------------
# Fetching
# ---------------------------------------------------------------------------


def list_resources(fmt: str = "GeoJSON") -> list[dict[str, Any]]:
    """Ask the portal which files exist, rather than hardcoding URLs.

    Resource ids are UUIDs that change when the portal is republished, so the
    catalogue is read live and the download URL taken from it.
    """
    import urllib.error
    import urllib.request

    payload = None
    last: Exception | None = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(CKAN_PACKAGE, timeout=120) as fh:
                payload = json.loads(fh.read().decode("utf-8"))
            break
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc
            if attempt < 3:
                wait = 5 * (attempt + 1)
                print(f"  catalogue unreachable ({exc}); retrying in {wait}s")
                time.sleep(wait)
    if payload is None:
        raise VillageIngestError(f"could not read the portal catalogue: {last}")
    if not payload.get("success"):
        raise VillageIngestError("CKAN package_show did not succeed")
    out = []
    for res in payload["result"]["resources"]:
        if (res.get("format") or "").upper() != fmt.upper():
            continue
        name = re.sub(
            r"^village boundary of\s*", "", (res.get("name") or ""), flags=re.I
        ).strip()
        out.append({"state_name": name, "url": res["url"], "size": res.get("size")})
    return out


def fetch(state_name: str, dest_dir: Path = RAW) -> Path:
    """Download one state's GeoJSON archive."""
    import urllib.request

    wanted = slug(state_name)
    matches = [r for r in list_resources() if slug(r["state_name"]).endswith(wanted)]
    if not matches:
        raise VillageIngestError(f"no GeoJSON resource for {state_name!r}")
    res = matches[0]
    dest_dir.mkdir(parents=True, exist_ok=True)
    out = dest_dir / Path(res["url"]).name
    if out.exists():
        return out
    print(f"  downloading {res['state_name']} ({(res['size'] or 0)/1e6:.0f} MB)")
    import urllib.error

    partial = out.with_suffix(out.suffix + ".part")
    last: Exception | None = None
    for attempt in range(4):
        try:
            urllib.request.urlretrieve(res["url"], partial)
            partial.replace(out)
            return out
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc
            partial.unlink(missing_ok=True)
            if attempt < 3:
                wait = 10 * (attempt + 1)
                print(f"  download failed ({exc}); retrying in {wait}s")
                time.sleep(wait)
    raise VillageIngestError(f"could not download {res['state_name']}: {last}")


def extract_geojson(archive: Path) -> Path:
    """Unpack the single GeoJSON inside a state archive, into its own directory."""
    target = archive.parent / "extract"
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as zf:
        names = [n for n in zf.namelist() if n.lower().endswith((".geojson", ".json"))]
        if len(names) != 1:
            raise VillageIngestError(f"{archive.name}: expected one GeoJSON, found {names}")
        out = target / Path(names[0]).name
        if not out.exists():
            zf.extract(names[0], target)
    return out


# ---------------------------------------------------------------------------
# Ingest
# ---------------------------------------------------------------------------


SCHEMA = pa.schema(
    [
        ("version_id", pa.string()), ("entity_id", pa.string()),
        ("state_code", pa.string()), ("unit_type", pa.string()),
        ("name_en", pa.string()), ("name_local", pa.string()),
        ("aliases", pa.list_(pa.string())), ("seat_no", pa.int32()),
        ("reservation", pa.string()), ("valid_from", pa.date32()),
        ("valid_to", pa.date32()), ("is_draft", pa.bool_()),
        ("method", pa.string()), ("grade", pa.string()),
        ("source_id", pa.string()), ("licence", pa.string()),
        ("event_id", pa.string()), ("official_codes", pa.string()),
        ("geometry", pa.binary()),
    ]
)


def build_rows(
    features: list[dict[str, Any]], state_code: str, valid_from: date
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Turn source features into village rows, reprojected to WGS 84."""
    import pyproj
    from shapely import to_wkb, transform
    from shapely.geometry import shape
    from shapely.validation import make_valid

    transformer = pyproj.Transformer.from_crs(SOURCE_CRS, TARGET_CRS, always_xy=True)

    def to_wgs84(geom: Any) -> Any:
        return transform(
            geom,
            lambda c: list(zip(*transformer.transform(c[:, 0], c[:, 1]))),
        )

    rows: list[dict[str, Any]] = []
    keys: list[str] = []
    repaired = 0
    no_name = 0
    districts: set[str] = set()

    for feature in features:
        props = clean_props(feature["properties"])
        name = text(props.get("village"))
        if name is None:
            no_name += 1
            name = "(unnamed)"
        geom = shape(feature["geometry"])
        if not geom.is_valid:
            geom = make_valid(geom)
            repaired += 1
        geom = to_wgs84(geom)

        vlcode = text(props.get("vlcode"))
        dtcode = text(props.get("dtcode"))
        if dtcode:
            districts.add(dtcode)

        codes = {
            # LGD, not census: verified against our own census-coded district
            # layer, where NWIC's Chittoor dtcode 503 is census code 554.
            "lgd_village_code": vlcode,
            # NOT an LGD code, and not called one. Measured across all 36
            # layers on 2026-12-08: 644,504 villages carry a bkcode, and
            # between them they use only 1,101 distinct values, 822 of which
            # appear in more than one state. The (state, code) pairs number
            # 6,548, which is close to the national block count of 7,392, so
            # this is a sequence within a state and nothing else. Joining on
            # it nationally silently merges blocks in different states.
            #
            # The three fields beside it were measured at the same time and
            # are national: district 732 distinct with 0 reused, subdistrict
            # 6,303 with 2, village 645,488 with 3,727. Those keep their
            # names; the collision counts are in docs/village_ingest_report.json.
            "block_code_within_state": text(props.get("bkcode")),
            "lgd_subdistrict_code": text(props.get("sdcode")),
            "lgd_district_code": dtcode,
            "lgd_state_code": text(props.get("stcode")),
            "code_scheme": "lgd_unverified",
            "gram_panchayat_name": text(props.get("gram_panchayat_name")),
            "block_name": text(props.get("block")),
            "subdistrict_name": text(props.get("subdistrict")),
            "district_name": text(props.get("district")),
            "src_agency": text(props.get("src_agency")),
            "upstream_crs": SOURCE_CRS,
        }
        rows.append(
            {
                "version_id": None, "entity_id": None,
                "state_code": state_code, "unit_type": "village",
                "name_en": name, "name_local": None, "aliases": [],
                "seat_no": None, "reservation": "NA",
                "valid_from": valid_from, "valid_to": None, "is_draft": False,
                "method": METHOD, "grade": GRADE,
                "source_id": SOURCE_ID, "licence": LICENCE, "event_id": None,
                "official_codes": codes, "geometry": to_wkb(geom),
            }
        )
        # The LGD village code is the identity where present; the administrative
        # path is the fallback, so two same-named villages in one block stay apart.
        if vlcode:
            keys.append(f"{state_code}:village:lgd:{vlcode}")
        else:
            keys.append(
                f"{state_code}:village:path:{slug(codes['district_name'] or '')}:"
                f"{slug(codes['subdistrict_name'] or '')}:{slug(name)}"
            )

    # Duplicate keys are disambiguated deterministically rather than dropped: a
    # repeated LGD code is a fact about the source worth keeping visible.
    seen: dict[str, int] = {}
    duplicates = 0
    for i, key in enumerate(keys):
        if key in seen:
            seen[key] += 1
            duplicates += 1
            keys[i] = f"{key}#dup{seen[key]}"
        else:
            seen[key] = 1

    for row, key in zip(rows, keys):
        row["version_id"] = stable_uuid(f"{key}:v1")
        row["entity_id"] = stable_uuid(key)
        row["official_codes"] = json.dumps(row["official_codes"], ensure_ascii=False)
    rows.sort(key=lambda r: (r["state_code"], r["name_en"]))

    report = {
        "villages": len(rows),
        "districts": len(districts),
        "geometries_repaired": repaired,
        "unnamed": no_name,
        "duplicate_keys_disambiguated": duplicates,
        "with_lgd_village_code": sum(
            1 for r in rows if json.loads(r["official_codes"])["lgd_village_code"]
        ),
    }
    return rows, report


def write_layer(rows: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.table(
        {f.name: pa.array([r[f.name] for r in rows], f.type) for f in SCHEMA},
        schema=SCHEMA,
    )
    geo_meta = {
        "version": "1.1.0",
        "primary_column": "geometry",
        "columns": {
            "geometry": {
                "encoding": "WKB",
                "geometry_types": ["MultiPolygon"],
                "crs": WGS84_PROJJSON,
            }
        },
    }
    existing = table.schema.metadata or {}
    table = table.replace_schema_metadata(
        {**existing, b"geo": json.dumps(geo_meta).encode("utf-8")}
    )
    pq.write_table(table, path, compression="zstd")


def ingest_state(
    state: str, valid_from: date, do_fetch: bool, write_manifest: bool = True
) -> dict[str, Any]:
    resolved = resolve_state(state)
    stem = ARCHIVE_STEM.get(resolved.state_code, resolved.state_code.lower())
    archives = sorted(RAW.glob(f"vb_soi_{stem}_geojson.zip"))
    if not archives:
        if not do_fetch:
            raise VillageIngestError(
                f"no local archive for {resolved.state_code}; pass --fetch to download"
            )
        archives = [fetch(resolved.name_en)]
    geojson = extract_geojson(archives[0])

    started = time.time()
    data = json.loads(geojson.read_text(encoding="utf-8"))
    crs = (data.get("crs") or {}).get("properties", {}).get("name", "")
    if "7755" not in crs:
        raise VillageIngestError(
            f"{geojson.name}: expected EPSG:7755, found {crs!r}; reprojection would be wrong"
        )
    rows, report = build_rows(data["features"], resolved.state_code, valid_from)
    out = ROOT / "boundaries" / resolved.state_code.lower() / (
        f"{resolved.state_code.lower()}_village_soi.parquet"
    )
    write_layer(rows, out)
    report.update(
        {
            "size_mb": round(out.stat().st_size / 1e6, 1),
            "source_sha256": sha256(archives[0]),
            "build_sha256": sha256(out),
            "state_code": resolved.state_code,
            "layer_id": f"{resolved.state_code.lower()}-village-soi",
            "file": str(out.relative_to(ROOT)).replace("\\", "/"),
            "archive": archives[0].name,
            "seconds": round(time.time() - started, 1),
        }
    )
    return report



def sha256(path: Path) -> str:
    """Streamed digest: these files reach 120 MB."""
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify() -> int:
    """Check every untracked village layer against the checksums in its manifest.

    Two different checks, because they mean different things. The source
    archive's digest is the reproducibility anchor: if it matches, the input is
    exactly what was ingested. The built layer's digest is only a fingerprint of
    one build - repaired geometry depends on the GEOS version, so a correct
    rebuild on another machine can differ byte for byte. A source mismatch is an
    error; a build mismatch is reported and is not.
    """
    import yaml

    problems = 0
    for manifest in sorted((ROOT / "boundaries").glob("*/manifest.yaml")):
        data = yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}
        for layer in data.get("layers", []):
            if layer.get("tracked", True):
                continue
            lid = layer["layer_id"]
            built = ROOT / layer["file"]
            archive = RAW / (layer.get("source_archive") or "")
            if archive.name and archive.exists() and layer.get("source_sha256"):
                got = sha256(archive)
                if got == layer["source_sha256"]:
                    print(f"  {lid}: source archive matches")
                else:
                    print(f"  {lid}: SOURCE MISMATCH - {archive.name} is not the file "
                          f"that was ingested")
                    problems += 1
            elif archive.name:
                print(f"  {lid}: source archive not downloaded ({archive.name})")
            if not built.exists():
                print(f"  {lid}: not built; run: {layer.get('rebuild')}")
                continue
            if layer.get("build_sha256"):
                got = sha256(built)
                if got == layer["build_sha256"]:
                    print(f"  {lid}: built layer matches the recorded build")
                else:
                    print(f"  {lid}: built layer differs from the recorded build "
                          f"(expected with a different GEOS/pyarrow build, not an error)")
    return 1 if problems else 0



MANIFEST_NOTE = (
    "Survey of India village boundaries for {name}: {villages:,} polygons across "
    "{districts} districts, {coded:,} carrying an LGD village code. Reprojected "
    "from the source's EPSG:7755 to EPSG:4326 on ingest. Not committed to git: "
    "at {size_mb} MB this layer is rebuilt from the published source with the "
    "command below, and the two checksums above distinguish the reproducibility "
    "anchor (source_sha256, a mismatch is an error) from a fingerprint of one "
    "build (build_sha256, which can differ with the GEOS version and is not). "
    "valid_from is stated, not published: the portal gives no vintage for any "
    "state, so it is a placeholder to be replaced once the vintage is "
    "established, and the layer stays grade C until then - the producer's "
    "authority is not evidence about this particular file. Attribution is a "
    "licence condition: the National Water Data Portal and Survey of India must "
    "be acknowledged wherever this layer is published."
)


def update_manifest(report: dict[str, Any], state_name: str, valid_from: date) -> None:
    """Write this layer's manifest entry, replacing any previous one.

    Generated rather than hand-written because the untracked-layer contract has
    six required fields across thirty-six states. A manual entry would drift
    from it silently, and validation would then refuse the layer.
    """
    import textwrap

    code = report["state_code"].lower()
    layer_id = report["layer_id"]
    path = ROOT / "boundaries" / code / "manifest.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)

    note = MANIFEST_NOTE.format(
        name=state_name,
        villages=report["villages"],
        districts=report["districts"],
        coded=report["with_lgd_village_code"],
        size_mb=report["size_mb"],
    )
    fields = [
        f"  - layer_id: {layer_id}",
        "    unit_type: village",
        '    edition: "soi"',
        f'    valid_from: "{valid_from.isoformat()}"',
        "    valid_to: null",
        f"    expected_count: {report['villages']}",
        f"    source_id: {SOURCE_ID}",
        f"    file: {report['file']}",
        "    tracked: false",
        f"    size_mb: {report['size_mb']}",
        f"    source_archive: {report['archive']}",
        f"    source_sha256: {report['source_sha256']}",
        f"    build_sha256: {report['build_sha256']}",
        f'    rebuild: python -m pipelines.ingest_nwic_villages "{state_name}" --fetch',
        "    status: verified",
        "    notes: >-",
        textwrap.fill(note, width=78, initial_indent="      ", subsequent_indent="      "),
    ]
    entry = "\n".join(fields) + "\n"

    if not path.exists():
        header = f"state_code: {report['state_code']}\nlayers:\n"
        path.write_text(header + entry, encoding="utf-8")
        return

    text_in = path.read_text(encoding="utf-8")
    marker = f"  - layer_id: {layer_id}\n"
    if marker in text_in:
        start = text_in.index(marker)
        nxt = text_in.find("\n  - layer_id: ", start + 1)
        end = len(text_in) if nxt == -1 else nxt + 1
        text_in = text_in[:start] + entry + text_in[end:]
    else:
        text_in = text_in.rstrip("\n") + "\n" + entry
    path.write_text(text_in, encoding="utf-8")


def backfill_manifests(valid_from: date) -> int:
    """Write manifest entries for every village layer already built on disk.

    Separate from ingest because rebuilding a hundred-megabyte layer just to
    regenerate twenty lines of YAML would be absurd, and because the checksums
    must describe the file that is actually there rather than one produced by a
    second run. Everything here is read back from the built layer and its
    source archive.
    """
    written = 0
    for parquet in sorted((ROOT / "boundaries").glob("*/*_village_soi.parquet")):
        code = parquet.parent.name.upper()
        try:
            resolved = resolve_state(code)
        except UnknownStateError:
            print(f"  {code}: not a registry code, skipped")
            continue

        table = pq.read_table(parquet, columns=["official_codes"])
        districts: set[str] = set()
        coded = 0
        for raw in table["official_codes"].to_pylist():
            codes = json.loads(raw)
            if codes.get("lgd_village_code"):
                coded += 1
            if codes.get("lgd_district_code"):
                districts.add(codes["lgd_district_code"])

        stem = ARCHIVE_STEM.get(resolved.state_code, resolved.state_code.lower())
        archive = RAW / f"vb_soi_{stem}_geojson.zip"
        if not archive.exists():
            print(f"  {resolved.state_code}: source archive missing, skipped")
            continue

        report = {
            "state_code": resolved.state_code,
            "layer_id": f"{resolved.state_code.lower()}-village-soi",
            "file": str(parquet.relative_to(ROOT)).replace("\\", "/"),
            "archive": archive.name,
            "villages": table.num_rows,
            "districts": len(districts),
            "with_lgd_village_code": coded,
            "size_mb": round(parquet.stat().st_size / 1e6, 1),
            "source_sha256": sha256(archive),
            "build_sha256": sha256(parquet),
        }
        update_manifest(report, resolved.name_en, valid_from)
        written += 1
        print(
            f"  {resolved.state_code}: {report['villages']:>7,} villages, "
            f"{report['districts']:>3} districts, {report['size_mb']:>6} MB"
        )
    print(f"wrote {written} manifest entr{'y' if written == 1 else 'ies'}")
    return 0


def audit_codes() -> int:
    """Measure whether each code field is national, and write what it finds.

    A field called lgd_something invites a national join. Three of these
    fields survive that; one did not, and was renamed rather than annotated.
    This keeps the measurement reproducible instead of leaving it in a commit
    message.
    """
    import collections
    import glob

    fields = [
        "lgd_village_code",
        "block_code_within_state",
        "lgd_subdistrict_code",
        "lgd_district_code",
    ]
    states_by_code: dict[str, dict[str, set[str]]] = {f: {} for f in fields}
    pairs: dict[str, set[tuple[str, str]]] = {f: set() for f in fields}
    villages = 0
    for path in sorted(glob.glob(str(ROOT / "boundaries" / "*" / "*_village_soi.parquet"))):
        table = pq.read_table(path, columns=["state_code", "official_codes"]).to_pylist()
        for row in table:
            codes = json.loads(row["official_codes"])
            villages += 1
            for field in fields:
                value = codes.get(field)
                if not value:
                    continue
                states_by_code[field].setdefault(str(value), set()).add(row["state_code"])
                pairs[field].add((row["state_code"], str(value)))

    out: dict[str, Any] = {
        "reference": "Are these code fields nationally unique, or sequences within a state?",
        "generated_by": "pipelines/ingest_nwic_villages.py --audit-codes",
        "why_this_matters": (
            "A field named lgd_something invites a national join. Where the "
            "code is only unique within a state, that join silently merges "
            "units in different states, and the merge is invisible because "
            "both sides have a value."
        ),
        "villages_read": villages,
        "fields": {},
    }
    for field in fields:
        reused = {
            code: sorted(states)
            for code, states in states_by_code[field].items()
            if len(states) > 1
        }
        present = len(states_by_code[field])
        out["fields"][field] = {
            "distinct_codes": present,
            "distinct_state_code_pairs": len(pairs[field]),
            "codes_in_more_than_one_state": len(reused),
            # A field with no values is not a national one. Saying so was the
            # first thing this audit got wrong about itself.
            "national": bool(present) and not reused,
            "no_values_found": not present,
            "example_collisions": dict(collections.OrderedDict(
                (k, v) for k, v in sorted(reused.items())[:3]
            )),
        }
    path = ROOT / "docs" / "village_code_audit.json"
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{villages:,} villages")
    for field, block in out["fields"].items():
        verdict = ("no values" if block["no_values_found"]
                   else "national" if block["national"] else "within-state")
        print(f"  {field:26} {block['distinct_codes']:>8,} distinct  "
              f"{block['codes_in_more_than_one_state']:>6,} reused  {verdict}")
    print(f"wrote {path.relative_to(ROOT)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("states", nargs="*", help="registry names or codes; omit to list")
    ap.add_argument("--fetch", action="store_true", help="download if not already local")
    ap.add_argument("--valid-from", default="2011-03-01",
                    help="vintage; unpublished upstream, so stated explicitly")
    ap.add_argument("--list", action="store_true", help="list what the portal offers")
    ap.add_argument("--audit-codes", action="store_true",
                    help="measure whether each code field is nationally unique")
    ap.add_argument("--verify", action="store_true",
                    help="check built layers against the checksums in their manifests")
    ap.add_argument("--manifests-only", action="store_true",
                    help="regenerate manifest entries from layers already built")
    args = ap.parse_args(argv)

    if args.audit_codes:
        return audit_codes()

    if args.verify:
        return verify()

    if args.manifests_only:
        return backfill_manifests(date.fromisoformat(args.valid_from))

    if args.list or not args.states:
        for res in list_resources():
            print(f"  {res['state_name']:40s} {(res['size'] or 0)/1e6:8.1f} MB")
        return 0

    valid_from = date.fromisoformat(args.valid_from)
    reports = []
    failures: list[tuple[str, str]] = []
    for state in args.states:
        try:
            rep = ingest_state(state, valid_from, args.fetch)
        except (VillageIngestError, UnknownStateError) as exc:
            print(f"{state}: {exc}")
            failures.append((state, str(exc)))
            continue
        except Exception as exc:  # noqa: BLE001 - a batch of 36 must not die on one
            print(f"{state}: {type(exc).__name__}: {exc}")
            failures.append((state, f"{type(exc).__name__}: {exc}"))
            continue
        reports.append(rep)
        print(
            f"{rep['state_code']}: {rep['villages']} villages across "
            f"{rep['districts']} districts, {rep['with_lgd_village_code']} with an "
            f"LGD code ({rep['seconds']}s) -> {rep['file']}"
        )

    if reports:
        path = ROOT / "docs" / "village_ingest_report.json"
        existing: dict[str, Any] = {}
        if path.exists():
            existing = json.loads(path.read_text(encoding="utf-8"))
        by_state = {r["state_code"]: r for r in existing.get("states", [])}
        for rep in reports:
            by_state[rep["state_code"]] = rep
        existing.update(
            {
                "reference": "Survey of India village boundaries ingested from the National Water Data Portal",
                "source_id": SOURCE_ID,
                "licence": LICENCE,
                "grade": GRADE,
                "states": sorted(by_state.values(), key=lambda r: r["state_code"]),
                "totals": {
                    "states": len(by_state),
                    "villages": sum(r["villages"] for r in by_state.values()),
                },
            }
        )
        path.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n",
                        encoding="utf-8")
        print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
