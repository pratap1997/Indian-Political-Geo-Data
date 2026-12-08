"""Tests for the Survey of India district layer.

Two things make this layer easy to misuse, so both are pinned here. It looks
like the census district layers and is not one -- its codes are LGD and the
two do not join -- and it looks current and is not: the portal publishes no
vintage, and the file's own contents put it in 2019-2020, not today.
"""

from __future__ import annotations

import json
import subprocess
import unittest
from datetime import date
from pathlib import Path

import yaml

from pipelines.ingest_nwic_districts import VALID_FROM
from pipelines.states import resolve_state

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "nwic_district_ingest_report.json"
LAYER = "boundaries/in/in_district_soi.parquet"


class TestTheLayerIsRebuiltNotCommitted(unittest.TestCase):
    def test_it_is_gitignored(self):
        self.assertIn("in_district_soi.parquet",
                      (ROOT / ".gitignore").read_text(encoding="utf-8"))

    def test_it_is_not_tracked(self):
        tracked = subprocess.run(
            ["git", "ls-files", "--error-unmatch", LAYER],
            cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(tracked.returncode, 0)

    def test_the_manifest_gives_a_rebuild_command_and_both_digests(self):
        manifest = yaml.safe_load(
            (ROOT / "boundaries" / "in" / "manifest.yaml").read_text(encoding="utf-8"))
        entry = next(l for l in manifest["layers"] if l["layer_id"] == "in-district-soi")
        self.assertFalse(entry["tracked"])
        self.assertIn("--fetch", entry["rebuild"])
        self.assertTrue(entry["source_sha256"])
        self.assertTrue(entry["build_sha256"])


class TestTheSourceIsRegistered(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = yaml.safe_load(
            (ROOT / "sources" / "in" / "sources.yaml").read_text(encoding="utf-8"))
        cls.entry = next(s for s in data["sources"]
                         if s["source_id"] == "nwic-soi-district-boundaries")

    def test_it_is_redistributable_with_attribution(self):
        self.assertTrue(self.entry["redistributable"])
        self.assertEqual(self.entry["licence_category"], "open_permissive")
        self.assertIn("attribution", self.entry["licence"].lower())

    def test_the_licence_was_checked_and_not_inherited(self):
        self.assertIn("other-open", self.entry["notes"])
        self.assertIn("rather than inherited", self.entry["notes"])


class TestTheRegistryAbsorbsTheSourceSpelling(unittest.TestCase):
    def test_the_misspelt_union_territory_resolves(self):
        """The file writes Havelli with two Ls; three districts hung on it."""
        resolved = resolve_state("Dadra & Nagar Havelli and Daman & Diu",
                                 on_date=VALID_FROM)
        self.assertEqual(resolved.state_code, "DH")


@unittest.skipUnless(REPORT.exists(),
                     "run pipelines/ingest_nwic_districts.py")
class TestTheIngest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_every_district_resolved_to_a_registry_state(self):
        self.assertEqual(self.report["state_names_not_in_the_registry"], {})
        self.assertEqual(self.report["states"], 36)
        self.assertEqual(self.report["districts"], 733)

    def test_every_district_carries_an_lgd_code(self):
        self.assertEqual(self.report["with_lgd_district_code"],
                         self.report["districts"])

    def test_it_says_it_is_not_a_census_layer(self):
        text = self.report["these_are_not_census_districts"]
        self.assertIn("LGD", text)
        self.assertIn("do not join", text)

    def test_the_vintage_is_bounded_by_evidence_not_asserted(self):
        vintage = self.report["vintage"]
        self.assertIn("Chengalpattu", vintage["present"])
        self.assertIn("Mayiladuthurai", vintage["absent"])
        self.assertEqual(vintage["not_earlier_than"], 2019)
        self.assertEqual(vintage["probably_not_later_than"], 2020)

    def test_the_stated_date_sits_inside_the_window_the_evidence_allows(self):
        vintage = self.report["vintage"]
        self.assertGreaterEqual(VALID_FROM, date(vintage["not_earlier_than"], 1, 1))
        self.assertLessEqual(VALID_FROM, date(vintage["probably_not_later_than"], 12, 31))

    def test_the_difference_from_2011_is_reported_as_reorganisation(self):
        block = self.report["against_the_2011_census_layer"]
        self.assertEqual(block["districts_2011"], 641)
        self.assertEqual(block["net"], 92)
        # Telangana had no districts of its own in 2011: it did not exist.
        self.assertEqual(block["per_state_difference"]["TG"], 33)
        self.assertIn("reorganisation, not an error", block["what_this_compares"])


if __name__ == "__main__":
    unittest.main()
