"""Tests for the reconstructed 1977-2008 parliamentary layer.

The same two things the assembly layer's tests hold - the licence and the
vintage - plus the one that is particular to a reconstruction: its
composition. This layer claims each parliamentary seat is a group of named
assembly seats, and that claim is checkable against the assembly layer
without reference to anything else.
"""

from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "pre2008_pc_ingest_report.json"
LAYER = "boundaries/in/in_pc_pre2008.parquet"


class TestTheLicenceIsRespected(unittest.TestCase):
    def test_the_layer_is_not_committed(self):
        tracked = subprocess.run(
            ["git", "ls-files", "--error-unmatch", LAYER],
            cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(tracked.returncode, 0,
                            "research-use geometry must not be committed")

    def test_it_is_in_gitignore(self):
        self.assertIn("in_pc_pre2008.parquet",
                      (ROOT / ".gitignore").read_text(encoding="utf-8"))

    def test_the_source_is_marked_not_redistributable(self):
        sources = yaml.safe_load(
            (ROOT / "sources" / "in" / "sources.yaml").read_text(
                encoding="utf-8"))
        entry = next(s for s in sources["sources"]
                     if s["source_id"] == "sukhtankar-patnam-pre2008-pc")
        self.assertFalse(entry["redistributable"])
        self.assertIn("credit", entry["licence"].lower())


@unittest.skipUnless(REPORT.exists(), "run pipelines/ingest_pre2008_pc.py")
class TestTheReconstruction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_every_cited_assembly_seat_exists_in_the_assembly_layer(self):
        check = self.report["composition_checked_against_the_assembly_layer"]
        self.assertEqual(check["found_in_the_assembly_layer"],
                         check["assembly_numbers_cited"],
                         "a parliamentary seat cannot be composed of an "
                         "assembly seat that is not in the assembly layer")
        self.assertEqual(check["seats_citing_an_absent_assembly"], [])

    def test_the_composition_is_the_full_2584(self):
        check = self.report["composition_checked_against_the_assembly_layer"]
        self.assertEqual(check["assembly_numbers_cited"], 2584)

    def test_it_matches_the_1976_register_far_better_than_the_2008_one(self):
        older = self.report["agreement_with_the_1976_register"]["share"]
        newer = self.report["agreement_with_the_2008_register"]["share"]
        self.assertGreater(older, 2 * newer)
        self.assertGreaterEqual(older, 0.85)

    def test_the_coverage_is_stated_and_partial(self):
        self.assertEqual(self.report["features"], 338)
        self.assertEqual(self.report["states"], 16)
        # The gap must be named in the report, not left to be inferred from
        # the counts: a reader taking this for a national map would be wrong
        # by 205 seats.
        said = self.report["it_is_not_a_national_map"]
        self.assertIn("Uttar Pradesh", said)
        self.assertIn("543", said)
        self.assertEqual(sum(self.report["seats_per_state"].values()), 338)

    def test_no_state_went_unresolved(self):
        self.assertEqual(self.report["unresolved_states"], [])

    def test_the_credit_travels_with_the_data(self):
        self.assertIn("Sukhtankar", self.report["credit_required"])
        self.assertIn("Patnam", self.report["credit_required"])


if __name__ == "__main__":
    unittest.main()
