"""Tests for the sub-district layer, and for the block source that was refused.

The sub-district tier is the one the delimitation orders are mostly written
in, so the temptation is to treat this layer as the answer to the pre-2008
gap. It is not: it is incomplete, it is current rather than historical, and
the unit it holds is not the same unit in every state. All three are pinned
here, along with the reason the PMGSY block layer was audited and left alone.
"""

from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "soi_subdistrict_ingest_report.json"


def source(source_id: str) -> dict:
    data = yaml.safe_load(
        (ROOT / "sources" / "in" / "sources.yaml").read_text(encoding="utf-8"))
    return next(s for s in data["sources"] if s["source_id"] == source_id)


class TestTheLayerIsRebuiltNotCommitted(unittest.TestCase):
    def test_both_layers_are_gitignored(self):
        ignored = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("in_subdistrict_soi.parquet", ignored)
        self.assertIn("in_subdistrict_soi_unassigned.parquet", ignored)

    def test_they_are_not_tracked(self):
        for name in ("in_subdistrict_soi.parquet",
                     "in_subdistrict_soi_unassigned.parquet"):
            tracked = subprocess.run(
                ["git", "ls-files", "--error-unmatch", f"boundaries/in/{name}"],
                cwd=ROOT, capture_output=True, text=True)
            with self.subTest(name=name):
                self.assertNotEqual(tracked.returncode, 0)


class TestTheLicenceWasReadPerAsset(unittest.TestCase):
    def test_the_asset_licence_line_is_recorded_not_the_repo_claim(self):
        entry = source("indianopenmaps-soi-subdistricts")
        self.assertTrue(entry["redistributable"])
        self.assertIn("read on 2026-12-08", entry["notes"])
        self.assertIn("Survey Of India", entry["notes"])

    def test_the_not_so_open_sibling_is_named_and_avoided(self):
        notes = source("indianopenmaps-soi-subdistricts")["notes"]
        self.assertIn("not-so-open", notes)
        self.assertIn("LGD_Subdistricts", notes)


class TestTheBlockSourceWasRefusedForCause(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entry = source("pmgsy-block-boundaries")

    def test_it_is_recorded_as_audited_and_not_used(self):
        self.assertEqual(self.entry["status"], "audited_not_usable_unlabelled")

    def test_the_reason_is_the_missing_names_not_the_licence(self):
        notes = self.entry["notes"]
        self.assertTrue(self.entry["redistributable"],
                        "it was refused for being unlabelled, not for its licence")
        self.assertIn("no block name", notes)
        self.assertIn("14.5%", notes)

    def test_no_block_layer_was_written(self):
        manifest = yaml.safe_load(
            (ROOT / "boundaries" / "in" / "manifest.yaml").read_text(encoding="utf-8"))
        self.assertFalse([l for l in manifest["layers"] if l["unit_type"] == "block"])


@unittest.skipUnless(REPORT.exists(), "run pipelines/ingest_soi_subdistricts.py")
class TestItDoesNotOverclaim(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_it_states_the_shortfall_against_the_directory(self):
        block = self.report["against_the_directory"]
        self.assertEqual(block["lgd_sub_districts_on_2026_12_08"], 7112)
        self.assertEqual(block["held_here"], self.report["subdistricts"])
        self.assertGreater(block["shortfall"], 2000)
        self.assertIn("Bihar", block["why_this_is_not_simply_missing_data"])

    def test_it_says_the_unit_is_not_the_same_unit_everywhere(self):
        self.assertIn("not agree on what",
                      self.report["against_the_directory"]["why_this_is_not_simply_missing_data"])

    def test_it_states_the_vintage_mismatch_before_anyone_builds_on_it(self):
        text = self.report["the_vintage_problem"]
        self.assertIn("current sub-districts", text)
        self.assertIn("grade", text)

    def test_it_records_why_the_tier_was_wanted(self):
        self.assertIn("90.8%", self.report["why_this_tier_matters"])

    def test_disputed_ground_is_kept_but_never_given_a_state_it_lacks(self):
        refused = self.report["refused_for_having_no_state"]
        self.assertEqual(len(refused), 1)
        self.assertEqual(refused[0]["upstream_state"], "DISPUTED")
        self.assertIn("invent the fact in dispute", refused[0]["why"])
        self.assertEqual(len(refused[0]["bounds"]), 4)

    def test_every_published_subdistrict_resolved_to_a_registry_state(self):
        self.assertEqual(self.report["state_names_not_in_the_registry"], {})
        self.assertEqual(self.report["states"], 36)


if __name__ == "__main__":
    unittest.main()
