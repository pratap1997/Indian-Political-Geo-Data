"""Tests for the pre-2008 parliamentary seats dissolved from the assembly map.

This layer is the most easily misread thing in the archive. It is the legally
correct shape -- the order defines a parliamentary seat as a list of assembly
seats -- which makes it look authoritative, and roughly one seat in six is
materially wrong with no way to tell which. So the tests hold the licence,
the draft marking, and above all that the layer never stops saying what its
measured error is.
"""

from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "pc_pre2008_derived_report.json"
LAYER = "boundaries/in/in_pc_pre2008_derived.parquet"


class TestItInheritsTheParentLicence(unittest.TestCase):
    def test_it_is_gitignored(self):
        self.assertIn("in_pc_pre2008_derived.parquet",
                      (ROOT / ".gitignore").read_text(encoding="utf-8"))

    def test_it_is_not_tracked(self):
        tracked = subprocess.run(
            ["git", "ls-files", "--error-unmatch", LAYER],
            cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(tracked.returncode, 0)

    def test_the_source_is_not_redistributable(self):
        data = yaml.safe_load(
            (ROOT / "sources" / "in" / "sources.yaml").read_text(encoding="utf-8"))
        entry = next(s for s in data["sources"]
                     if s["source_id"] == "derived-pc-pre2008-dissolve")
        self.assertFalse(entry["redistributable"])
        self.assertIn("Sukhtankar", entry["licence"])


class TestTheManifestWarnsBeforeTheData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        manifest = yaml.safe_load(
            (ROOT / "boundaries" / "in" / "manifest.yaml").read_text(encoding="utf-8"))
        cls.entry = next(l for l in manifest["layers"]
                         if l["layer_id"] == "in-pc-pre2008-derived")

    def test_it_says_it_is_not_a_map_to_draw_from(self):
        self.assertIn("NOT A MAP TO DRAW FROM", self.entry["notes"])

    def test_it_states_the_error_rate_not_only_the_median(self):
        notes = self.entry["notes"]
        self.assertIn("one seat in six", notes)
        self.assertIn("0.04", notes)

    def test_it_names_the_four_states_that_cannot_be_derived_at_all(self):
        notes = self.entry["notes"]
        for fragment in ("Delhi", "Jammu and Kashmir", "Arunachal", "Goa"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, notes)


@unittest.skipUnless(REPORT.exists(), "run pipelines/derive_pc_pre2008.py")
class TestTheMethodWasMeasured(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))
        cls.check = cls.report["measured_against_what_is_already_held"]

    def test_it_was_checked_against_geometry_already_held(self):
        self.assertGreater(self.check["seats_compared"], 150)
        self.assertEqual(self.check["median_iou"], 1.0)

    def test_the_failures_are_reported_and_not_hidden_by_the_median(self):
        self.assertGreater(self.check["below_0_80"], 0)
        self.assertTrue(self.check["worst"])
        self.assertLess(self.check["worst"][0]["iou"], 0.2)

    def test_only_the_three_recoverable_states_were_written(self):
        written = {s for s, b in self.report["per_state"].items()
                   if b.get("derived") and not b.get("already_held")}
        self.assertEqual(written, {"UP", "BR", "MP"})

    def test_it_explains_why_names_work_where_numbers_do_not(self):
        self.assertIn("renumbering leaves names alone",
                      self.report["why_it_matches_on_names"].replace("A ", ""))

    def test_it_justifies_the_territory_assumption(self):
        why = self.report["why_the_territory_is_the_same"]
        self.assertIn("clean carves", why)
        self.assertIn("320", why)


@unittest.skipUnless((ROOT / LAYER).exists(), "run pipelines/derive_pc_pre2008.py")
class TestEveryRowCarriesItsUncertainty(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pyarrow.parquet as pq
        cls.rows = pq.read_table(
            ROOT / LAYER,
            columns=["state_code", "seat_no", "grade", "is_draft", "official_codes"],
        ).to_pylist()

    def test_every_row_is_draft_and_grade_d(self):
        for row in self.rows:
            with self.subTest(seat=(row["state_code"], row["seat_no"])):
                self.assertTrue(row["is_draft"])
                self.assertEqual(row["grade"], "D")

    def test_every_row_records_what_it_was_built_from(self):
        for row in self.rows:
            codes = json.loads(row["official_codes"])
            with self.subTest(seat=(row["state_code"], row["seat_no"])):
                self.assertEqual(codes["derived_from"], "in-ac-pre2008")
                self.assertEqual(codes["matched_on"], "name")
                self.assertTrue(codes["assembly_constituencies_1976"])
                self.assertIn("fewer_components_than_typical", codes)

    def test_the_component_lists_are_the_same_length_on_both_sides(self):
        for row in self.rows:
            codes = json.loads(row["official_codes"])
            with self.subTest(seat=(row["state_code"], row["seat_no"])):
                self.assertEqual(len(codes["assembly_constituencies_1976"]),
                                 len(codes["assembly_seats_in_the_layer"]))


if __name__ == "__main__":
    unittest.main()
