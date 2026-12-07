"""Tests for the georeferenced cross-check layer.

This layer is unusual in the archive: it is deliberately inaccurate, and its
value depends entirely on refusing to be used as a map. So the tests hold the
two gates that keep bad states out, the licence that keeps it uncommitted,
and the self-description that stops a reader mistaking it for geometry.
"""

from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "boundaries_in_georeference_report.json"
LAYER = "boundaries/in/in_ac_pre2008_boundariesin.parquet"


class TestTheLicenceIsRespected(unittest.TestCase):
    def test_the_layer_is_not_committed(self):
        tracked = subprocess.run(
            ["git", "ls-files", "--error-unmatch", LAYER],
            cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(tracked.returncode, 0)

    def test_it_is_in_gitignore(self):
        self.assertIn("in_ac_pre2008_boundariesin.parquet",
                      (ROOT / ".gitignore").read_text(encoding="utf-8"))

    def test_the_source_credits_the_author_and_forbids_redistribution(self):
        sources = yaml.safe_load(
            (ROOT / "sources" / "in" / "sources.yaml").read_text(
                encoding="utf-8"))
        entry = next(s for s in sources["sources"]
                     if s["source_id"] == "boundaries-in-pre2008-georeferenced")
        self.assertFalse(entry["redistributable"])
        self.assertIn("Gulgulia", entry["licence"])


@unittest.skipUnless(REPORT.exists(),
                     "run pipelines/georeference_boundaries_in.py")
class TestItRefusesWhatItCannotDo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))
        cls.skipped = {s["state"]: s for s in cls.report["skipped"]}

    def test_states_whose_outline_would_not_fit_are_refused(self):
        for state in ("gujarat", "jammu-kashmir", "karnataka", "maharashtra"):
            with self.subTest(state=state):
                self.assertIn(state, self.skipped)
                self.assertIn("outline", self.skipped[state]["why"])

    def test_delhi_is_refused_for_being_finer_than_the_error(self):
        self.assertIn("delhi", self.skipped)
        self.assertIn("smaller than", self.skipped["delhi"]["why"])
        self.assertLess(self.skipped["delhi"]["median_seat_radius_km"], 6.0)

    def test_every_published_state_cleared_the_outline_bar(self):
        for code, block in self.report["per_state"].items():
            with self.subTest(code=code):
                self.assertGreaterEqual(
                    block["outline_overlap_after_fitting"], 0.93)

    def test_every_refusal_gives_its_reason_and_its_number(self):
        for state, block in self.skipped.items():
            with self.subTest(state=state):
                self.assertTrue(block["why"])
                self.assertTrue("outline_overlap" in block
                                or "median_seat_radius_km" in block)


@unittest.skipUnless(REPORT.exists(),
                     "run pipelines/georeference_boundaries_in.py")
class TestItDescribesItselfHonestly(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_it_states_its_own_error_before_any_result(self):
        measured = self.report["its_own_error_measured_before_it_was_built"]
        outline = measured["fitted_on_the_state_outline"]
        self.assertGreater(outline["median_centroid_error_m"], 1000)
        self.assertLess(outline["median_iou"],
                        measured["fitted_on_126_labelled_seats"]["median_iou"],
                        "the outline fit must be reported as the weaker one")

    def test_it_says_what_it_is_not_for(self):
        self.assertIn("Drawing", self.report["what_this_is_not_for"])

    def test_it_warns_that_small_disagreements_mean_nothing(self):
        floor = self.report["the_noise_floor"].lower()
        self.assertIn("means nothing", floor)
        self.assertIn("gross", floor)

    def test_the_anchor_is_independent_of_the_layer_under_test(self):
        why = self.report["why_the_anchor_is_in_ac_2008"]
        self.assertIn("force agreement", why)

    def test_the_counts_add_up(self):
        self.assertEqual(self.report["states"],
                         len(self.report["per_state"]))
        drawn = sum(b["seats_drawn"] for b in self.report["per_state"].values())
        self.assertEqual(drawn, self.report["features"])


if __name__ == "__main__":
    unittest.main()
