"""Tests for the sub-district name match.

This audit exists to stop the sub-district layer being read as the answer to
the pre-2008 gap. Its number must therefore be hard to flatter, and the three
bugs that flattered or damned it on the way are pinned here so they cannot
come back: a regular expression that matched only one of the two word orders
the orders use, sentence words counted as unit names, and reorganised states
searched only under their modern remnant.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipelines.audit_subdistrict_match import (
    SUCCESSORS,
    accept,
    fold,
    names_in,
)

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "subdistrict_name_match.json"


class TestItReadsBothWordOrders(unittest.TestCase):
    def test_name_before_the_tier_word(self):
        self.assertIn("kundapura", names_in("Kundapura taluk and the rest"))

    def test_tier_word_before_the_name(self):
        """Rajasthan writes 'Tehsil Sadulshahar'; this was read as 0% once."""
        self.assertIn("sadulshahar", names_in("1. Tehsil Sadulshahar 2. Tehsil Ganganagar"))

    def test_the_tier_word_is_never_taken_for_a_name(self):
        found = names_in("Tehsil Ganganagar (Partly)")
        self.assertNotIn("tehsil", found)
        self.assertIn("ganganagar", found)


class TestSentenceWordsAreNotUnits(unittest.TestCase):
    def test_filler_is_rejected(self):
        for word in ("and", "excluding", "specified", "nos", "the", "part"):
            with self.subTest(word=word):
                self.assertFalse(accept(word))

    def test_a_real_name_is_accepted(self):
        for word in ("ganganagar", "kundapura", "roorkee"):
            with self.subTest(word=word):
                self.assertTrue(accept(word))

    def test_tehsil_and_followed_by_a_name_yields_only_the_name(self):
        found = names_in("Tehsil Kundapura and Tehsil Udupi")
        self.assertEqual(sorted(set(found)), ["kundapura", "udupi"])


class TestReorganisedStatesAreSearchedWhole(unittest.TestCase):
    def test_undivided_uttar_pradesh_includes_uttarakhand(self):
        self.assertIn("UK", SUCCESSORS["UP"])

    def test_pre_1972_assam_includes_its_successors(self):
        for code in ("ML", "MZ", "NL", "AR"):
            with self.subTest(code=code):
                self.assertIn(code, SUCCESSORS["AS"])

    def test_pre_1966_punjab_includes_haryana(self):
        self.assertIn("HR", SUCCESSORS["PB"])


@unittest.skipUnless(REPORT.exists(), "run pipelines/audit_subdistrict_match.py")
class TestTheReportDoesNotFlatterItself(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_it_says_the_number_is_a_floor_not_an_estimate(self):
        self.assertIn("floor and not an estimate", self.report["what_would_raise_it"])

    def test_it_says_a_name_found_is_not_a_boundary_verified(self):
        self.assertIn("not a boundary verified", self.report["what_this_measures"])

    def test_it_refuses_to_let_the_average_stand_alone(self):
        finding = self.report["the_finding"]
        self.assertIn("poor summary", finding)
        self.assertIn("0%", finding)

    def test_the_zero_states_are_explained_rather_than_listed(self):
        finding = self.report["the_finding"]
        self.assertIn("Meghalaya", finding)
        self.assertIn("Assam", finding)

    def test_it_measured_a_substantial_number_of_mentions(self):
        self.assertGreater(self.report["mentions_checked"], 10000)
        self.assertLess(self.report["share_found"], 0.9,
                        "a near-perfect score would mean the matcher is too generous")


if __name__ == "__main__":
    unittest.main()
