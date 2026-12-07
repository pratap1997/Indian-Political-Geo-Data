"""Tests for the pre-2008 assembly layer.

Two things need holding here. The licence, because this layer is the first in
the archive that may not be redistributed and the easiest way to breach that
is to commit it by accident. And the vintage, because "pre-2008" is a claim
about time that the file itself cannot prove: it is established by the layer
agreeing with this archive's 1976 register far better than with its 2008 one,
and that lean is what the tests pin.
"""

from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "pre2008_ac_ingest_report.json"
LAYER = "boundaries/in/in_ac_pre2008.parquet"


class TestTheLicenceIsRespected(unittest.TestCase):
    def test_the_layer_is_not_committed(self):
        tracked = subprocess.run(
            ["git", "ls-files", "--error-unmatch", LAYER],
            cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(
            tracked.returncode, 0,
            "the pre-2008 layer is research-use with credit and must not be "
            "committed; it is rebuilt from the author's own download")

    def test_it_is_in_gitignore(self):
        ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("in_ac_pre2008.parquet", ignore)

    def test_the_source_is_marked_not_redistributable(self):
        sources = yaml.safe_load(
            (ROOT / "sources" / "in" / "sources.yaml").read_text(
                encoding="utf-8"))
        entry = next(s for s in sources["sources"]
                     if s["source_id"] == "sukhtankar-patnam-pre2008-ac")
        self.assertFalse(entry["redistributable"])
        self.assertEqual(entry["licence_category"], "restricted_or_unclear")
        self.assertIn("credit", entry["licence"].lower())

    def test_the_manifest_does_not_track_it(self):
        manifest = yaml.safe_load(
            (ROOT / "boundaries" / "in" / "manifest.yaml").read_text(
                encoding="utf-8"))
        layer = next(L for L in manifest["layers"]
                     if L["layer_id"] == "in-ac-pre2008")
        self.assertFalse(layer["tracked"])
        self.assertTrue(layer["rebuild"])
        self.assertEqual(len(layer["source_sha256"]), 64)


@unittest.skipUnless(REPORT.exists(), "run pipelines/ingest_pre2008_ac.py")
class TestTheVintageIsEvidenced(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_it_matches_the_1976_register_far_better_than_the_2008_one(self):
        older = self.report["agreement_with_the_1976_register"]["share"]
        newer = self.report["agreement_with_the_2008_register"]["share"]
        self.assertGreater(
            older, 2 * newer,
            "a map from before the 2008 delimitation must look more like the "
            "1976 order than like the order that replaced it")

    def test_the_lean_is_at_least_what_was_measured(self):
        self.assertGreaterEqual(
            self.report["agreement_with_the_1976_register"]["share"], 0.70)
        self.assertLessEqual(
            self.report["agreement_with_the_2008_register"]["share"], 0.20)

    def test_almost_every_source_row_is_kept(self):
        self.assertEqual(self.report["features"], 4108)
        self.assertEqual(self.report["states"], 30)
        self.assertLessEqual(len(self.report["dropped"]), 1)

    def test_a_dropped_row_says_why(self):
        for row in self.report["dropped"]:
            with self.subTest(row=row):
                self.assertTrue(row["why"])

    def test_the_credit_is_recorded_with_the_data(self):
        self.assertIn("Sukhtankar", self.report["credit_required"])
        self.assertIn("Patnam", self.report["credit_required"])

    def test_the_sources_known_faults_are_written_down(self):
        faults = " ".join(self.report["known_faults_in_the_source"])
        self.assertIn("Jammu and Kashmir", faults)
        self.assertIn("ST_CODE", faults)


class TestTheRegistryLearnedTheAlias(unittest.TestCase):
    def test_tamilnadu_without_a_space_resolves(self):
        from pipelines.states import resolve_state_code
        self.assertEqual(resolve_state_code("Tamilnadu"), "TN")

    def test_the_alias_is_in_the_registry_not_the_pipeline(self):
        states = json.loads(
            (ROOT / "schema" / "v0" / "states.json").read_text(
                encoding="utf-8"))["states"]
        tamil = next(s for s in states if s["state_code"] == "TN")
        self.assertIn("TAMILNADU", tamil["aliases"])


if __name__ == "__main__":
    unittest.main()
