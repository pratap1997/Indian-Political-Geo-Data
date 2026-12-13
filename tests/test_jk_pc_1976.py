"""Tests for Jammu and Kashmir's 1976 parliamentary seats.

This is the only state whose parliamentary extent the 1976 order states in
districts rather than assembly constituencies, so it is the only one no
dissolve of the assembly map could ever have produced. The tests hold the
three things that make it sound: the right districts, the right vintage of
them, and a clear line between the error this pipeline introduces (none) and
the error it inherits (all of it).
"""

from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path

import yaml

from pipelines.derive_jk_pc_1976 import LEAST_DISSOLVE_FIDELITY, SEATS, SPELLING

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "jk_pc_1976_report.json"
LAYER = "boundaries/jk/jk_pc_1976.parquet"


class TestItInheritsTheParentLicence(unittest.TestCase):
    def test_it_is_gitignored_and_untracked(self):
        self.assertIn("jk_pc_1976.parquet",
                      (ROOT / ".gitignore").read_text(encoding="utf-8"))
        tracked = subprocess.run(
            ["git", "ls-files", "--error-unmatch", LAYER],
            cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(tracked.returncode, 0)

    def test_the_source_grants_no_redistribution_right(self):
        data = yaml.safe_load(
            (ROOT / "sources" / "in" / "sources.yaml").read_text(encoding="utf-8"))
        entry = next(s for s in data["sources"]
                     if s["source_id"] == "derived-jk-pc-1976-districts")
        self.assertFalse(entry["redistributable"])
        self.assertIn("India State Stories", entry["licence"])


class TestTheSeatsAreTheOrdersOwn(unittest.TestCase):
    def test_six_seats_over_ten_districts(self):
        self.assertEqual(len(SEATS), 6)
        used = [d for _, districts in SEATS.values() for d in districts]
        self.assertEqual(len(used), 10)
        self.assertEqual(len(set(used)), 10, "a district in two seats")
        self.assertEqual(set(used), set(SPELLING))

    def test_the_multi_district_seats_are_the_right_ones(self):
        self.assertEqual(SEATS[5][1], ["udhampur", "doda", "kathua"])
        self.assertEqual(SEATS[6][1], ["jammu", "rajouri", "poonch"])

    def test_the_single_district_seats_name_themselves(self):
        for number in (1, 2, 3, 4):
            name, districts = SEATS[number]
            with self.subTest(seat=number):
                self.assertEqual(len(districts), 1)
                self.assertEqual(districts[0], name.lower())


@unittest.skipUnless(REPORT.exists(), "run pipelines/derive_jk_pc_1976.py")
class TestTheReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_every_district_was_used_exactly_once(self):
        self.assertTrue(self.report["each_district_used_exactly_once"])
        self.assertEqual(self.report["districts_unused"], [])
        self.assertEqual(sorted(self.report["districts_used"].values()), [1] * 10)

    def test_the_seat_names_match_the_order(self):
        self.assertEqual(self.report["the_order_itself"]["mismatched"], {})
        self.assertEqual(self.report["the_order_itself"]["seats_in_the_order"], 6)

    def test_the_order_s_own_date_note_is_recorded(self):
        note = self.report["the_order_itself"]["note_the_order_attaches"]
        self.assertIn("1st day of August, 1975", note)

    def test_the_dissolve_itself_loses_nothing(self):
        block = self.report["the_dissolve_loses_nothing"]
        self.assertGreaterEqual(block["six_seats_against_ten_districts"],
                                LEAST_DISSOLVE_FIDELITY)

    def test_the_inherited_error_is_separated_from_the_introduced_one(self):
        text = self.report["the_error_is_inherited_not_introduced"]
        self.assertIn("0.8967", text)
        self.assertIn("in-district-1971 by itself", text)

    def test_it_explains_choosing_the_further_away_census(self):
        why = self.report["why_the_1971_layer_and_not_1981"]
        for created_in_1979 in ("Badgam", "Kargil", "Kupwara", "Pulwama"):
            with self.subTest(district=created_in_1979):
                self.assertIn(created_in_1979, why)

    def test_it_says_why_no_dissolve_of_the_assembly_map_could_work(self):
        self.assertIn("its own Act", self.report["why_this_state_is_different"])


@unittest.skipUnless((ROOT / LAYER).exists(), "run pipelines/derive_jk_pc_1976.py")
class TestTheLayer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pyarrow.parquet as pq
        cls.rows = pq.read_table(
            ROOT / LAYER,
            columns=["state_code", "seat_no", "name_en", "grade", "is_draft",
                     "valid_from", "official_codes"],
        ).to_pylist()

    def test_six_seats_numbered_one_to_six(self):
        self.assertEqual(sorted(r["seat_no"] for r in self.rows), [1, 2, 3, 4, 5, 6])
        self.assertTrue(all(r["state_code"] == "JK" for r in self.rows))

    def test_every_seat_is_draft_grade_d_and_dated_1976(self):
        for row in self.rows:
            with self.subTest(seat=row["seat_no"]):
                self.assertTrue(row["is_draft"])
                self.assertEqual(row["grade"], "D")
                self.assertEqual(str(row["valid_from"]), "1976-12-01")

    def test_every_seat_records_the_districts_it_was_built_from(self):
        for row in self.rows:
            codes = json.loads(row["official_codes"])
            with self.subTest(seat=row["seat_no"]):
                self.assertTrue(codes["districts_named_by_the_order"])
                self.assertEqual(codes["districts_meant_as_on"], "1975-08-01")
                self.assertEqual(codes["drawn_from"], "in-district-1971")
                self.assertEqual(
                    len(codes["districts_named_by_the_order"]),
                    len(codes["districts_as_the_1971_layer_spells_them"]))


if __name__ == "__main__":
    unittest.main()
