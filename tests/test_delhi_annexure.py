"""Tests for Annexure III: Delhi's Metropolitan Council constituencies.

Parsing this does not make Delhi's parliamentary map drawable, and the tests
are written to keep that clear. What it does is close a hole in the record --
the order's own definition of what Delhi's seven seats are made of -- and
replace a stale reason with the right one: the table is no longer missing,
the units it is written in are the problem.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "schema" / "v0" / "mc_1976_delhi_register.json"
DERIVABILITY = ROOT / "docs" / "pc_1976_derivability.json"


@unittest.skipUnless(REGISTER.exists(), "run pipelines/parse_dpaco_1976_delhi.py")
class TestTheRegister(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.register = json.loads(REGISTER.read_text(encoding="utf-8"))
        cls.rows = cls.register["rows"]

    def test_it_is_not_filed_as_an_assembly_register(self):
        """Delhi had no Legislative Assembly between 1956 and 1993."""
        self.assertEqual(self.register["house"], "Metropolitan Council")
        self.assertIn("NOT assembly constituencies", self.register["what_this_is"])
        assembly = json.loads(
            (ROOT / "schema" / "v0" / "ac_1976_order_register.json").read_text(
                encoding="utf-8"))["register"]
        self.assertNotIn("DL", assembly,
                         "these must not be filed under Delhi in the assembly register")

    def test_it_reads_most_of_the_annexure_and_says_what_it_missed(self):
        self.assertGreaterEqual(self.register["constituencies"], 53)
        self.assertEqual(self.register["expected"], 56)
        self.assertEqual(self.register["sequence"]["highest"], 56)
        # The residue is recorded rather than forced.
        self.assertTrue(self.register["sequence"]["missing"])

    def test_no_serial_is_repeated(self):
        self.assertEqual(self.register["sequence"]["repeated"], [])
        numbers = [r["mc_no"] for r in self.rows]
        self.assertEqual(len(numbers), len(set(numbers)))

    def test_every_row_carries_a_number_a_name_and_an_extent(self):
        for row in self.rows:
            with self.subTest(number=row["mc_no"]):
                self.assertIsInstance(row["mc_no"], int)
                self.assertTrue(row["name_en"])
                self.assertTrue(row["extent"])

    def test_reservation_is_read_where_the_order_marks_it(self):
        reserved = [r for r in self.rows if r["reservation"] == "SC"]
        self.assertTrue(reserved, "the annexure marks several seats (SC)")
        for row in reserved:
            with self.subTest(number=row["mc_no"]):
                self.assertNotIn("(SC)", row["name_en"])


@unittest.skipUnless(REGISTER.exists(), "run pipelines/parse_dpaco_1976_delhi.py")
class TestItDoesNotClaimToMakeDelhiDrawable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.register = json.loads(REGISTER.read_text(encoding="utf-8"))

    def test_it_says_so_in_its_own_words(self):
        text = self.register["it_does_not_make_delhi_drawable"]
        self.assertIn("ward", text)
        self.assertIn("census", text)
        self.assertIn("1993", text)

    def test_the_vocabulary_is_measured_not_described(self):
        vocabulary = self.register["the_vocabulary_the_extents_use"]
        self.assertGreater(vocabulary["municipal ward"], 30)
        self.assertGreater(vocabulary["census charge"], 0)
        self.assertGreater(vocabulary["census block"], 0)

    def test_no_delhi_parliamentary_layer_was_written(self):
        import yaml

        manifest = yaml.safe_load(
            (ROOT / "boundaries" / "dl" / "manifest.yaml").read_text(encoding="utf-8")
        ) if (ROOT / "boundaries" / "dl" / "manifest.yaml").exists() else {"layers": []}
        self.assertFalse([l for l in manifest.get("layers", [])
                          if l.get("unit_type") == "pc"])


@unittest.skipUnless(REGISTER.exists(), "run pipelines/parse_dpaco_1976_delhi.py")
class TestItCheckedAgainstTheParliamentarySeats(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.check = json.loads(
            REGISTER.read_text(encoding="utf-8"))["against_the_parliamentary_seats"]

    def test_the_seven_seats_cite_what_the_annexure_defines(self):
        self.assertEqual(self.check["parliamentary_seats"], 7)
        self.assertGreaterEqual(self.check["found_in_the_annexure"], 52)

    def test_whatever_is_still_absent_is_named(self):
        for entry in self.check["seats_citing_something_absent"]:
            with self.subTest(pc=entry["pc_no"]):
                self.assertTrue(entry["not_in_the_annexure"])


@unittest.skipUnless(DERIVABILITY.exists(), "run pipelines/audit_pc_derivability.py")
class TestTheStaleReasonWasReplaced(unittest.TestCase):
    def test_delhi_no_longer_says_the_table_is_missing(self):
        states = json.loads(DERIVABILITY.read_text(encoding="utf-8"))["states"]
        delhi = states["DL"]
        self.assertEqual(delhi["obstacle"], "extents_name_units_nothing_open_maps")
        self.assertNotIn("no_assembly_table", delhi["obstacle"])
        self.assertIn("ARE held", delhi["why"])


if __name__ == "__main__":
    unittest.main()
