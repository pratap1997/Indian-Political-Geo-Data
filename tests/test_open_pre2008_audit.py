"""Tests for the search for openly-licensed pre-2008 assembly geometry.

The answer was no, and a recorded no is worth as much as a yes here: without
it the same five candidates get re-chased, including a 30-state download and
a projection fit that cannot work. These tests hold the two reasons the best
candidate was refused, and the fact that it was refused on its licence rather
than on its quality -- it is the Election Commission's own data and the right
edition.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "docs" / "open_pre2008_assembly_geometry_audit.json"


def source(source_id: str) -> dict:
    data = yaml.safe_load(
        (ROOT / "sources" / "in" / "sources.yaml").read_text(encoding="utf-8"))
    return next(s for s in data["sources"] if s["source_id"] == source_id)


class TestTheEciLayerIsRecordedAndRefused(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entry = source("eci-gis-ac-pre2008")

    def test_it_is_not_redistributable(self):
        self.assertFalse(self.entry["redistributable"])
        self.assertEqual(self.entry["licence_category"], "restricted_or_unclear")

    def test_the_licence_is_quoted_not_summarised(self):
        """A paraphrase of a licence is not a licence."""
        licence = self.entry["licence"]
        self.assertIn("quoted in print/electronic/other media", licence)
        self.assertIn("clearly acknowledged", licence)

    def test_it_says_why_quotation_is_not_reproduction(self):
        notes = self.entry["notes"]
        self.assertIn("not to reproduce a dataset", notes)
        self.assertIn("nwic-soi-village-boundaries", notes)

    def test_the_mirror_claim_is_rejected_on_the_established_reasoning(self):
        notes = self.entry["notes"]
        self.assertIn("MIT", notes)
        self.assertIn("ramseraph-historical-districts", notes)

    def test_it_was_refused_on_licence_not_on_being_the_wrong_data(self):
        notes = self.entry["notes"]
        self.assertIn("403 of 403", notes)
        self.assertEqual(self.entry["status"], "audited_not_usable_licence_and_crs")


@unittest.skipUnless(AUDIT.exists(), "the audit record is missing")
class TestTheAuditRecord(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(AUDIT.read_text(encoding="utf-8"))
        cls.by_name = {c["name"]: c for c in cls.report["candidates"]}

    def test_every_candidate_carries_a_verdict(self):
        for name, candidate in self.by_name.items():
            with self.subTest(candidate=name):
                self.assertTrue(
                    candidate.get("verdict") or candidate.get("blocker_licence"),
                    "a candidate with no verdict invites a re-chase")

    def test_the_noncommercial_ones_are_named(self):
        joined = json.dumps(self.report)
        self.assertIn("CC-BY-SA-NC 4.0", joined)
        self.assertIn("CC-BY-NC-SA 4.0", joined)

    def test_the_georeferencing_blocker_is_measured(self):
        block = self.by_name[
            "ECI GIS layers, mirrored by DataMeet at datameet/maps eci/"
        ]["blocker_georeferencing"]
        affine = block["evidence"]["after_a_plain_bbox_affine"]
        self.assertLess(affine["per_seat_median_iou"], 0.6)
        self.assertGreater(affine["state_outline_iou"], 0.9)

    def test_it_explains_why_control_points_are_not_a_way_round(self):
        block = self.by_name[
            "ECI GIS layers, mirrored by DataMeet at datameet/maps eci/"
        ]["blocker_georeferencing"]
        self.assertIn("restricted layer", block["why_control_points_do_not_help"])

    def test_it_records_what_the_search_did_establish(self):
        self.assertIn("Election Commission", self.report["what_this_does_establish"])


if __name__ == "__main__":
    unittest.main()
