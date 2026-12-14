"""Tests for Nagaland's 1976 parliamentary seat, and the two not derived.

The sibling layers in this pipeline are justified by a seat-by-seat reading
of two registers against each other. This one cannot be: the 1976 order gives
Nagaland no parliamentary schedule, because a one-seat territory needs no
list of component constituencies. A different kind of evidence therefore
carries it, and these tests hold that the difference is stated rather than
smoothed over -- and that the same argument was refused for the two
territories where the territory itself is not held at the right date.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs" / "deferred_delimitation_evidence.json"
LAYER = ROOT / "boundaries" / "nl" / "nl_pc_1976.parquet"


@unittest.skipUnless(EVIDENCE.exists(),
                     "run pipelines/extend_deferred_delimitation.py")
class TestTheEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        cls.written = {r["layer_id"]: r for r in cls.report["layers_written"]}

    def test_the_layer_was_written(self):
        self.assertIn("nl-pc-1976", self.written)
        self.assertEqual(self.written["nl-pc-1976"]["features"], 1)

    def test_it_is_carried_by_an_outline_check_not_a_register_check(self):
        evidence = self.written["nl-pc-1976"]["evidence"]
        self.assertNotIn("agree_on_name_and_number", evidence)
        self.assertGreaterEqual(
            evidence["outline_agreement"],
            self.report["least_outline_agreement_required"])

    def test_it_says_why_there_is_no_register_to_compare(self):
        evidence = self.written["nl-pc-1976"]["evidence"]
        self.assertIn("one-seat territory", evidence["why_no_register_comparison"])

    def test_it_admits_the_name_is_not_read_from_the_1976_order(self):
        evidence = self.written["nl-pc-1976"]["evidence"]
        self.assertIn("2008", evidence["seat_name_carried_from"])

    def test_the_siblings_still_use_the_register_check(self):
        """The new path must not have replaced the old evidence."""
        for layer_id in ("as-pc-1976", "mn-pc-1976", "nl-ac-1976"):
            with self.subTest(layer=layer_id):
                self.assertIn("agree_on_name_and_number",
                              self.written[layer_id]["evidence"])


@unittest.skipUnless(EVIDENCE.exists(),
                     "run pipelines/extend_deferred_delimitation.py")
class TestArunachalsParliamentarySeats(unittest.TestCase):
    """Deferred, and excluded from the assembly legs for an assembly reason."""

    @classmethod
    def setUpClass(cls):
        report = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        cls.report = report
        cls.written = {r["layer_id"]: r for r in report["layers_written"]}

    def test_the_two_seats_were_written(self):
        self.assertIn("ar-pc-1976", self.written)
        self.assertEqual(self.written["ar-pc-1976"]["features"], 2)

    def test_both_seats_agree_with_the_1976_order(self):
        evidence = self.written["ar-pc-1976"]["evidence"]
        self.assertEqual(evidence["comparable"], 2)
        self.assertEqual(evidence["agree_on_name_and_number"], 2)

    def test_it_was_checked_against_the_layer_not_the_damaged_register(self):
        evidence = self.written["ar-pc-1976"]["evidence"]
        self.assertIn("OCR rubble", evidence["compared_against"])
        printed = " ".join(str(n) for _, n in evidence["the_2008_register_says"])
        self.assertIn("ARUNAHCAL", printed,
                      "the damaged reading is kept, not quietly corrected")

    def test_no_assembly_layer_was_written_for_it(self):
        self.assertNotIn("ar-ac-1976", self.written)

    def test_the_assembly_exclusion_says_it_is_about_the_assembly(self):
        why = self.report["deferred_but_not_the_1976_map"]["AR"]
        self.assertIn("ASSEMBLY", why)
        self.assertIn("parliamentary seats were never resized", why)


@unittest.skipUnless(EVIDENCE.exists(),
                     "run pipelines/extend_deferred_delimitation.py")
class TestGoaDamanAndDiuCannotFollow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(EVIDENCE.read_text(encoding="utf-8"))

    def test_no_layer_was_written(self):
        written = {r["state_code"] for r in self.report["layers_written"]}
        for code in ("GDD", "GA", "DD"):
            with self.subTest(code=code):
                self.assertNotIn(code, written)

    def test_the_reason_is_that_the_seats_did_not_survive(self):
        why = self.report["why_goa_daman_and_diu_cannot_follow"]
        self.assertIn("Daman", why)
        self.assertIn("1987", why)
        self.assertIn("North Goa", why)

    def test_it_also_says_why_a_dissolve_fails(self):
        why = self.report["why_goa_daman_and_diu_cannot_follow"]
        self.assertIn("2 of the 1976 order's 30", why)


@unittest.skipUnless(EVIDENCE.exists(),
                     "run pipelines/extend_deferred_delimitation.py")
class TestTheTwoThatWereRefused(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.block = json.loads(
            EVIDENCE.read_text(encoding="utf-8"))["single_seat_territories_considered"]

    def test_mizoram_and_puducherry_are_named_with_reasons(self):
        for code in ("MZ", "PY"):
            with self.subTest(code=code):
                self.assertIn("not done", self.block[code])

    def test_nagaland_is_recorded_as_done(self):
        self.assertIn("done:", self.block["NL"])

    def test_the_historical_layers_are_excluded_for_cause(self):
        why = self.block["why_the_historical_district_layers_cannot_settle_it"]
        self.assertIn("3.7", why)
        self.assertIn("about the layer and not about any boundary", why)


class TestTheManifest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        manifest = yaml.safe_load(
            (ROOT / "boundaries" / "nl" / "manifest.yaml").read_text(encoding="utf-8"))
        cls.entry = next(l for l in manifest["layers"] if l["layer_id"] == "nl-pc-1976")

    def test_it_is_dated_to_1976_and_still_in_force(self):
        self.assertEqual(str(self.entry["valid_from"]), "1976-12-01")
        self.assertIsNone(self.entry["valid_to"])

    def test_the_notes_say_the_evidence_is_different_from_its_siblings(self):
        notes = self.entry["notes"]
        self.assertIn("no parliamentary schedule", notes)
        self.assertIn("one-seat territory", notes)

    def test_the_notes_name_the_two_territories_left_undone(self):
        self.assertIn("Mizoram and Puducherry", self.entry["notes"])


@unittest.skipUnless(LAYER.exists(),
                     "run pipelines/extend_deferred_delimitation.py")
class TestTheLayer(unittest.TestCase):
    def test_it_holds_exactly_one_seat_dated_to_1976(self):
        import pyarrow.parquet as pq

        rows = pq.read_table(
            LAYER, columns=["state_code", "seat_no", "valid_from", "method"]
        ).to_pylist()
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["state_code"], "NL")
        self.assertEqual(row["seat_no"], 1)
        self.assertEqual(str(row["valid_from"]), "1976-12-01")
        self.assertEqual(row["method"], "same_map_delimitation_deferred")


if __name__ == "__main__":
    unittest.main()
