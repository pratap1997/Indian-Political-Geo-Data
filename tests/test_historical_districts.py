"""Tests for the 1941-1991 district ingest and the district lineage tables.

The layers themselves are checked by validation/validate.py against the
manifests, and these layers are not committed, so the tests here must pass on a
checkout where the parquet files do not exist. What is tested is the judgement
the ingest encodes, which is what would quietly rot:

  - that the licence stays closed. This source's upstream grants no
    redistribution right, so the manifest must keep every layer untracked and
    the source register must not claim an open category. A future edit that
    flips either, perhaps by trusting the mirror's CC0 claim, is the single
    most damaging mistake available here, so it is the first thing tested.
  - that the grade and method cannot drift upward.
  - that the snapshots chain without a gap and meet in-district-2001.
  - that unnamed polygons stay out of the district layers.
  - that the event and lineage builders behave on the real tables when those
    have been downloaded, and skip cleanly when they have not.
"""

from __future__ import annotations

import json
import unittest
from datetime import date
from pathlib import Path

import pyarrow.parquet as pq
import yaml

from pipelines.ingest_historical_districts import (
    GRADE,
    METHOD,
    SOURCE_ID,
    YEARS,
    EVENT_FILES,
    HistoricalIngestError,
    RAW_DIR,
    TIMESERIES,
    _year,
    change_events,
    fold,
    require,
)

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "boundaries" / "in" / "manifest.yaml"
SOURCES = ROOT / "sources" / "in" / "sources.yaml"
QUALITY = ROOT / "schema" / "v0" / "historical_district_quality.json"


def manifest_layers() -> dict[str, dict]:
    data = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
    return {
        layer["layer_id"]: layer
        for layer in data["layers"]
        if layer.get("source_id") == SOURCE_ID
    }


def source_entry() -> dict:
    data = yaml.safe_load(SOURCES.read_text(encoding="utf-8"))
    return next(s for s in data["sources"] if s["source_id"] == SOURCE_ID)


def have_raw(name: str) -> bool:
    return (RAW_DIR / name).exists()


class TestLicenceStaysClosed(unittest.TestCase):
    """The upstream grants no redistribution right. Nothing may assume otherwise."""

    def test_source_is_not_registered_as_open(self) -> None:
        entry = source_entry()
        self.assertEqual(entry["licence_category"], "restricted_or_unclear")
        self.assertFalse(
            entry["redistributable"],
            "India State Stories grants no redistribution right; the mirror's "
            "CC0-1.0 claim is not the producer's to make",
        )

    def test_licence_text_does_not_claim_cc0(self) -> None:
        text = str(source_entry()["licence"]).lower()
        self.assertNotIn("cc0-1.0 only", text)
        self.assertIn("no redistribution right", text)

    def test_every_layer_is_untracked_and_rebuildable(self) -> None:
        layers = manifest_layers()
        self.assertTrue(layers, "no layers registered against this source")
        for lid, layer in layers.items():
            with self.subTest(layer=lid):
                self.assertFalse(
                    layer.get("tracked", True),
                    f"{lid} must stay untracked: committing it would redistribute "
                    f"data this project has no licence to redistribute",
                )
                self.assertIn("rebuild", layer, f"{lid} has no rebuild command")
                self.assertTrue(layer.get("source_sha256"), f"{lid} has no source_sha256")

    def test_layer_files_are_gitignored(self) -> None:
        patterns = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("boundaries/in/in_district_19", patterns)
        self.assertIn("lineage/", patterns)

    def test_committed_2001_and_2011_layers_are_from_another_source(self) -> None:
        """The open DataMeet layers must not be reassigned to this source."""
        data = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
        for lid in ("in-district-2001", "in-district-2011"):
            layer = next(x for x in data["layers"] if x["layer_id"] == lid)
            self.assertNotEqual(layer["source_id"], SOURCE_ID)
            self.assertTrue(layer.get("tracked", True))


class TestGradeAndMethod(unittest.TestCase):
    def test_grade_is_c(self) -> None:
        self.assertEqual(GRADE, "C")

    def test_method_is_a_georeferenced_map(self) -> None:
        self.assertEqual(METHOD, "georeferenced_map")

    def test_source_expects_grade_c(self) -> None:
        self.assertEqual(source_entry()["expected_grade"], "C")


class TestSnapshotChain(unittest.TestCase):
    """Six snapshots, a decade apart, meeting in-district-2001 with no gap."""

    def test_years_are_the_censuses_from_1941_to_1991(self) -> None:
        self.assertEqual(YEARS, (1941, 1951, 1961, 1971, 1981, 1991))

    def test_2001_is_not_published_as_a_layer(self) -> None:
        """Two layers for one date and unit type would make a date query ambiguous."""
        self.assertNotIn("in-district-2001", manifest_layers())

    def test_validity_chains_without_gap_or_overlap(self) -> None:
        layers = manifest_layers()
        district = sorted(
            (v for k, v in layers.items() if v["unit_type"] == "district"),
            key=lambda layer: layer["valid_from"],
        )
        self.assertEqual(len(district), len(YEARS))
        for year, layer in zip(YEARS, district):
            self.assertEqual(date.fromisoformat(layer["valid_from"]), date(year, 3, 1))
        for earlier, later in zip(district, district[1:]):
            self.assertEqual(
                earlier["valid_to"],
                later["valid_from"],
                "a gap or overlap between snapshots would leave a date with no answer",
            )
        self.assertEqual(
            district[-1]["valid_to"],
            "2001-03-01",
            "1991 must hand over to in-district-2001",
        )

    def test_unassigned_companions_share_their_district_layer_dates(self) -> None:
        layers = manifest_layers()
        for lid, layer in layers.items():
            if layer["unit_type"] != "unassigned_area":
                continue
            with self.subTest(layer=lid):
                parent = layers[lid.replace("-unassigned", "")]
                self.assertEqual(layer["valid_from"], parent["valid_from"])
                self.assertEqual(layer["valid_to"], parent["valid_to"])

    def test_unassigned_layers_exist_for_the_years_that_need_them(self) -> None:
        """1941 and 1971 label every polygon; the other four do not."""
        layers = manifest_layers()
        with_spare = {
            int(lid.split("-")[2])
            for lid, layer in layers.items()
            if layer["unit_type"] == "unassigned_area"
        }
        self.assertEqual(with_spare, {1951, 1961, 1981, 1991})


class TestBuiltLayers(unittest.TestCase):
    """Checks that apply only where the layers have been built locally."""

    def layer_path(self, lid: str) -> Path:
        return ROOT / manifest_layers()[lid]["file"]

    def test_district_layers_hold_no_unnamed_polygons(self) -> None:
        checked = 0
        for lid, layer in manifest_layers().items():
            if layer["unit_type"] != "district":
                continue
            path = ROOT / layer["file"]
            if not path.exists():
                continue
            checked += 1
            rows = pq.read_table(path, columns=["unit_type", "official_codes"]).to_pylist()
            with self.subTest(layer=lid):
                self.assertTrue(all(r["unit_type"] == "district" for r in rows))
                self.assertFalse(
                    any(json.loads(r["official_codes"])["unnamed_in_source"] for r in rows),
                    "an unnamed polygon belongs in the unassigned_area companion",
                )
        if not checked:
            self.skipTest("no historical layers built locally")

    def test_every_row_records_how_its_state_was_assigned(self) -> None:
        checked = 0
        for layer in manifest_layers().values():
            path = ROOT / layer["file"]
            if not path.exists():
                continue
            checked += 1
            for r in pq.read_table(path, columns=["official_codes"]).to_pylist():
                oc = json.loads(r["official_codes"])
                self.assertEqual(oc["modern_state_assignment"], "largest_overlap_2011")
                self.assertIsInstance(oc["modern_state_share"], (int, float))
                self.assertIn("extent_note", oc)
        if not checked:
            self.skipTest("no historical layers built locally")

    def test_historical_parent_is_kept_verbatim(self) -> None:
        path = self.layer_path("in-district-1941")
        if not path.exists():
            self.skipTest("1941 layer not built locally")
        rows = pq.read_table(path, columns=["name_en", "official_codes"]).to_pylist()
        parents = {json.loads(r["official_codes"])["state_name_en"] for r in rows}
        # 1941 had no states. If these turn into modern state names, the
        # historical attribution has been lost.
        self.assertIn("Hyderabad", parents)
        self.assertIn("Rajputana Agency", parents)
        for r in rows:
            self.assertEqual(
                json.loads(r["official_codes"])["historical_parent_type"],
                "province_or_princely_agency",
            )

    def test_row_counts_match_the_manifest(self) -> None:
        checked = 0
        for lid, layer in manifest_layers().items():
            path = ROOT / layer["file"]
            if not path.exists():
                continue
            checked += 1
            with self.subTest(layer=lid):
                self.assertEqual(
                    pq.ParquetFile(path).metadata.num_rows, layer["expected_count"]
                )
        if not checked:
            self.skipTest("no historical layers built locally")


class TestYearParsing(unittest.TestCase):
    def test_spreadsheet_floats_are_years(self) -> None:
        self.assertEqual(_year("1974.0"), 1974)
        self.assertEqual(_year("1953"), 1953)

    def test_blank_and_junk_are_not_years(self) -> None:
        for value in ("", "   ", None, "n/a", "-"):
            self.assertIsNone(_year(value))


class TestChangeEvents(unittest.TestCase):
    """The event builder, against the published tables when they are present."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.names = [name for name, _, _, _ in EVENT_FILES]
        if not all(have_raw(n) for n in cls.names):
            raise unittest.SkipTest("district evolution tables not downloaded")
        cls.events = change_events()

    def test_events_were_built(self) -> None:
        self.assertGreater(len(self.events), 500)

    def test_only_vocabulary_event_types(self) -> None:
        vocab = json.loads(
            (ROOT / "schema" / "v0" / "vocabularies.json").read_text(encoding="utf-8")
        )["event_types"]
        for e in self.events:
            self.assertIn(e["event_type"], vocab)

    def test_both_kinds_are_present(self) -> None:
        kinds = {e["event_type"] for e in self.events}
        self.assertEqual(kinds, {"split", "rename"})

    def test_no_event_claims_a_statute_it_does_not_have(self) -> None:
        """The source records what changed and when, never under which law."""
        for e in self.events:
            self.assertEqual(e["legal_order"], "unrecorded")
            self.assertIsNone(e["order_date"])
            self.assertIn("not known", e["notes"])

    def test_self_transitions_are_not_events(self) -> None:
        """A split lists the parent among its outcomes; that is not a change."""
        for e in self.events:
            self.assertNotEqual(
                fold(e["district_before"]),
                fold(e["district_after"]),
                f"{e['title']} records a district becoming itself",
            )

    def test_event_ids_are_unique(self) -> None:
        ids = [e["event_id"] for e in self.events]
        self.assertEqual(len(ids), len(set(ids)))

    def test_effective_dates_are_within_the_covered_span(self) -> None:
        for e in self.events:
            self.assertGreaterEqual(e["effective_date"], date(1951, 1, 1))
            self.assertLessEqual(e["effective_date"], date(2024, 12, 31))

    def test_rebuilding_gives_the_same_ids(self) -> None:
        """Event ids are derived, so a rebuild must not renumber history."""
        again = change_events()
        self.assertEqual(
            [e["event_id"] for e in self.events], [e["event_id"] for e in again]
        )


class TestLineage(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not have_raw(TIMESERIES):
            raise unittest.SkipTest("district time series not downloaded")
        built = [
            ROOT / layer["file"]
            for lid, layer in manifest_layers().items()
            if layer["unit_type"] == "district"
        ]
        if not any(p.exists() for p in built):
            raise unittest.SkipTest("no historical layers built locally")
        from pipelines.ingest_historical_districts import change_events, lineage

        cls.links, cls.report = lineage(change_events())

    def test_links_were_built(self) -> None:
        self.assertGreater(len(self.links), 1000)

    def test_endpoints_are_distinct_versions(self) -> None:
        for link in self.links:
            self.assertNotEqual(link["from_version"], link["to_version"])

    def test_link_ids_are_unique(self) -> None:
        ids = [link["lineage_id"] for link in self.links]
        self.assertEqual(len(ids), len(set(ids)))

    def test_links_run_forwards_in_time(self) -> None:
        for link in self.links:
            self.assertLess(link["from_year"], link["to_year"])

    def test_endpoints_resolve_to_real_boundary_versions(self) -> None:
        """Lineage referencing a version that does not exist would be fiction."""
        known: set[str] = set()
        for layer in manifest_layers().values():
            path = ROOT / layer["file"]
            if path.exists():
                known.update(
                    r["version_id"]
                    for r in pq.read_table(path, columns=["version_id"]).to_pylist()
                )
        for lid in ("in_district_2001", "in_district_2011"):
            path = ROOT / "boundaries" / "in" / f"{lid}.parquet"
            if path.exists():
                known.update(
                    r["version_id"]
                    for r in pq.read_table(path, columns=["version_id"]).to_pylist()
                )
        for link in self.links:
            for end in ("from_version", "to_version"):
                self.assertIn(link[end], known, f"{link['lineage_id']} points nowhere")

    def test_unresolved_pairs_are_counted_not_hidden(self) -> None:
        self.assertIn("unresolved_endpoint", self.report)
        self.assertIn("links_built", self.report)


class TestQualityRecord(unittest.TestCase):
    """The measured findings must stay in the repository, and stay honest."""

    def test_quality_file_exists(self) -> None:
        self.assertTrue(QUALITY.exists(), f"missing {QUALITY}")

    def test_findings_cover_the_known_defects(self) -> None:
        data = json.loads(QUALITY.read_text(encoding="utf-8"))
        names = {f["finding"] for f in data["findings"]}
        self.assertEqual(
            names,
            {
                "positional_accuracy",
                "displaced_records",
                "label_swaps",
                "clipped_extent",
                "unnamed_polygons",
                "state_column_is_modern",
            },
        )

    def test_the_goa_swap_is_recorded(self) -> None:
        data = json.loads(QUALITY.read_text(encoding="utf-8"))
        swaps = next(f for f in data["findings"] if f["finding"] == "label_swaps")
        names = {s["source_name"] for s in swaps["records"]}
        self.assertIn("North Goa", names)
        self.assertIn("South Goa", names)

    def test_displacement_is_stated_as_a_number(self) -> None:
        data = json.loads(QUALITY.read_text(encoding="utf-8"))
        cc = data["cross_check_2001"]
        self.assertGreater(cc["median_boundary_displacement_km"], 0)
        self.assertLess(cc["median_boundary_displacement_km"], 20)

    def test_not_fit_for_area_or_point_in_polygon(self) -> None:
        text = " ".join(
            json.loads(QUALITY.read_text(encoding="utf-8"))["not_fit_for"]
        ).lower()
        self.assertIn("area", text)
        self.assertIn("point-in-polygon", text)


class TestMissingInputs(unittest.TestCase):
    def test_require_names_the_fetch_flag(self) -> None:
        with self.assertRaises(HistoricalIngestError) as ctx:
            require("India-State-Districts-1899.parquet")
        self.assertIn("--fetch", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
