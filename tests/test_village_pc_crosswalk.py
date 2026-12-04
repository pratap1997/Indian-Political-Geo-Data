"""Tests for the village-to-parliamentary crosswalk and its audit.

The crosswalk is built two ways on purpose - composed through the order's
schedule, and spatially against the parliamentary layer - so what is tested
here is mostly that the comparison between them stays honest.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipelines.build_village_pc_crosswalk import (
    GRADE,
    directions,
    METHOD,
    PREDECESSOR,
    fold,
    same_seat,
)

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "docs" / "village_pc_crosswalk_report.json"


class TestSeatNameComparison(unittest.TestCase):
    def test_identical_names_match(self) -> None:
        self.assertTrue(same_seat("Tripura West", "TRIPURA  WEST"))
        self.assertTrue(same_seat("Dumka (ST)", "Dumka"))

    def test_truncated_name_matches_its_full_form(self) -> None:
        # The order's columns interleave on some pages and cut the name short.
        self.assertTrue(same_seat("Nainital-Udham", "Nainital-Udhamsingh Nagar"))

    def test_different_seats_do_not_match(self) -> None:
        self.assertFalse(same_seat("North Goa", "South Goa"))
        self.assertFalse(same_seat("Dumka", "Godda"))

    def test_a_tiny_prefix_is_not_a_match(self) -> None:
        # Otherwise almost anything would match almost anything.
        self.assertFalse(same_seat("Du", "Dumka"))
        self.assertFalse(same_seat("", "Dumka"))

    def test_fold_strips_reservation_and_punctuation(self) -> None:
        self.assertEqual(fold("Peddapalle (SC)"), "peddapalle")


class TestProvenance(unittest.TestCase):
    def test_grade_and_method(self) -> None:
        # Half geometry, half schedule, so no better than the geometry half.
        self.assertEqual(GRADE, "D")
        self.assertEqual(METHOD, "composed_area_and_schedule")

    def test_telangana_inherits_undivided_andhra_pradesh(self) -> None:
        self.assertEqual(PREDECESSOR.get("TG"), "AP")


class TestReport(unittest.TestCase):
    def setUp(self) -> None:
        if not REPORT.exists():
            self.skipTest("no crosswalk report")
        self.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_both_routes_were_compared_at_scale(self) -> None:
        totals = self.report["totals"]
        self.assertGreater(totals["routes_compared"], 500_000)
        self.assertGreater(totals["agreement_pct"], 85.0)

    def test_exact_agreement_is_reported_alongside_tolerant(self) -> None:
        # Prefix tolerance must not be able to hide behind a single number.
        totals = self.report["totals"]
        self.assertIn("routes_agree_exact_name", totals)
        self.assertLessEqual(
            totals["routes_agree_exact_name"], totals["routes_agree"]
        )

    def test_the_audit_explains_what_it_compares(self) -> None:
        audit = self.report["audit"]
        self.assertIn("bifurcation", audit)
        self.assertIn("folded seat names", audit)

    def test_states_without_a_mapping_say_so(self) -> None:
        for state in self.report["states"]:
            if state.get("skipped"):
                self.assertTrue(state["skipped"].strip())

    def test_every_built_state_reports_its_agreement(self) -> None:
        for state in self.report["states"]:
            if state.get("skipped") or state.get("error"):
                continue
            self.assertIn("agreement_pct", state)
            self.assertIn("routes_compared", state)


if __name__ == "__main__":
    unittest.main()


class TestDirectionalSeats(unittest.TestCase):
    """Sibling seats differing only by direction must never be conflated."""

    def test_opposite_directions_are_different_seats(self) -> None:
        # "northgoa" and "southgoa" are two characters apart, so the
        # transliteration tolerance would otherwise merge them.
        self.assertFalse(same_seat("North Goa", "South Goa"))
        self.assertFalse(same_seat("Tripura West", "Tripura East"))
        self.assertFalse(same_seat("Arunachal West", "Arunachal East"))

    def test_a_truncated_name_does_not_match_either_sibling(self) -> None:
        # The order yields "ARUNACHAL" with the qualifier lost. Matching it to
        # a sibling by prefix would count a parse failure as agreement with
        # whichever seat happened to be there.
        self.assertFalse(same_seat("ARUNACHAL", "Arunachal West"))
        self.assertFalse(same_seat("ARUNACHAL", "Arunachal East"))

    def test_matching_directions_still_match(self) -> None:
        self.assertTrue(same_seat("Tripura West", "TRIPURA  WEST"))
