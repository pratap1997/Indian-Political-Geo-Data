"""Tests for the cross-check against boundaries.in's independent reading.

The pipeline's job is to locate disagreements without pretending to settle
them, so the tests that matter are the ones holding its classifier honest: a
difference called alignment drift must really be the neighbouring seat's name,
and a state whose numbering cannot be compared must not be compared.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipelines.crosscheck_boundaries_in import (
    POST_2008_GROUPS,
    PRE_2008_COMPARABLE,
    PRE_2008_NOT_COMPARABLE,
    RAW,
    build,
    classify_name_difference,
    compare,
    reservation_of,
)

ROOT = Path(__file__).resolve().parents[1]
HAVE_RAW = (RAW / "uttar-pradesh" / "data.json").exists()


def seats(pairs):
    return [{"ac_no": n, "name": name, "type": "GEN"} for n, name in pairs]


def ours(pairs):
    return [{"seat_no": n, "name_en": name, "reservation": "GEN"}
            for n, name in pairs]


class TestTheClassifierNamesTheRightFault(unittest.TestCase):
    def setUp(self):
        self.theirs = {n: r for n, r in
                       zip([78, 79, 80, 81],
                           seats([(78, "Naroda"), (79, "Gandhinagar"),
                                  (80, "Kalol"), (81, "Kadi")]))}

    def test_holding_the_previous_seats_name_means_our_number_is_too_high(
            self):
        # Gujarat: our seat 80 reads "Gandhinagar", which they number 79,
        # because a spurious row at 79 pushed everything down.
        kind = classify_name_difference(80, "Gandhinagar", self.theirs)
        self.assertEqual(kind, "alignment_drift_our_number_too_high")

    def test_holding_the_next_seats_name_means_our_number_is_too_low(self):
        kind = classify_name_difference(79, "Kalol", self.theirs)
        self.assertEqual(kind, "alignment_drift_our_number_too_low")

    def test_a_long_name_is_the_extent_leaking_in(self):
        leaked = ("Sitai.--Sitai police station and Gosanimari I, "
                  "Gosanimari II Petla, Bara Soulmari in Dinhata")
        self.assertEqual(classify_name_difference(79, leaked, self.theirs),
                         "name_holds_extent")

    def test_a_romanisation_difference_is_not_a_disagreement(self):
        theirs = {1: {"ac_no": 1, "name": "Ichchapuram", "type": "GEN"}}
        self.assertEqual(classify_name_difference(1, "Ichapuram", theirs),
                         "spelling_variant")

    def test_a_real_difference_is_called_a_disagreement(self):
        theirs = {47: {"ac_no": 47, "name": "Sampara", "type": "GEN"}}
        self.assertEqual(classify_name_difference(47, "Nagrakata", theirs),
                         "disagreement")

    def test_drift_beats_spelling_when_both_could_apply(self):
        # A neighbour match is the stronger signal and must win.
        theirs = {5: {"ac_no": 5, "name": "Kalol", "type": "GEN"},
                  6: {"ac_no": 6, "name": "Kalola", "type": "GEN"}}
        self.assertEqual(classify_name_difference(5, "Kalola", theirs),
                         "alignment_drift_our_number_too_low")


class TestTheComparison(unittest.TestCase):
    def test_it_finds_the_seats_only_one_side_has(self):
        result = compare(ours([(1, "A"), (3, "C")]),
                         seats([(1, "A"), (2, "B"), (3, "C")]))
        self.assertEqual(result["seats_only_in_their_reading"], [2])
        self.assertEqual(result["seats_only_in_our_reading"], [])
        self.assertEqual(result["matched_on_seat_number"], 2)

    def test_identical_readings_produce_no_findings(self):
        rows = [(1, "A"), (2, "B"), (3, "C")]
        result = compare(ours(rows), seats(rows))
        self.assertEqual(result["names_that_differ"], [])
        self.assertEqual(result["reservations_that_differ"], [])
        self.assertIsNone(result["first_seat_where_the_numbering_drifts"])
        self.assertIsNone(result["the_row_where_the_drift_begins"])

    def test_it_reports_where_the_drift_starts(self):
        theirs = seats([(1, "A"), (2, "B"), (3, "C"), (4, "D")])
        mine = ours([(1, "A"), (2, "B"), (3, "B"), (4, "C")])
        result = compare(mine, theirs)
        self.assertEqual(result["first_seat_where_the_numbering_drifts"], 3)
        self.assertEqual(result["the_row_where_the_drift_begins"]["seat_no"], 2)

    def test_a_matching_seat_count_does_not_mean_a_matching_register(self):
        # The case Haryana used to demonstrate before it was fixed: the same
        # number of seats on both sides, every one of them misnumbered.
        theirs = seats([(1, "A"), (2, "B"), (3, "C")])
        mine = ours([(1, "junk"), (2, "A"), (3, "B")])
        result = compare(mine, theirs)
        self.assertEqual(result["ours"], result["theirs"])
        self.assertEqual(result["seats_only_in_their_reading"], [])
        self.assertEqual(result["seats_showing_alignment_drift"], 2)

    def test_a_blank_reservation_reads_as_general(self):
        for value in (None, "", "   ", "gen", "GEN"):
            with self.subTest(value=value):
                self.assertEqual(reservation_of(value), "GEN")
        self.assertEqual(reservation_of("sc"), "SC")
        self.assertEqual(reservation_of("ST"), "ST")

    def test_a_reservation_difference_is_reported_with_both_sides(self):
        mine = [{"seat_no": 1, "name_en": "A", "reservation": "SC"}]
        theirs = [{"ac_no": 1, "name": "A", "type": "GEN"}]
        result = compare(mine, theirs)
        self.assertEqual(result["reservations_that_differ"],
                         [{"seat_no": 1, "name": "A",
                           "ours": "SC", "theirs": "GEN"}])


class TestOnlyComparableStatesAreCompared(unittest.TestCase):
    def test_the_states_split_before_2008_are_excluded(self):
        for slug in ("bihar", "jharkhand", "madhya-pradesh", "chhattisgarh",
                     "uttar-pradesh", "uttarakhand"):
            with self.subTest(slug=slug):
                self.assertIn(slug, PRE_2008_NOT_COMPARABLE)
                for slugs in PRE_2008_COMPARABLE.values():
                    self.assertNotIn(slug, slugs)

    def test_andhra_pradesh_and_telangana_are_pooled_because_they_split_later(
            self):
        self.assertEqual(PRE_2008_COMPARABLE["AP"],
                         ["andhra-pradesh", "telangana"])
        self.assertNotIn("telangana", PRE_2008_NOT_COMPARABLE)

    def test_every_comparable_slug_exists_in_the_2008_mapping_too(self):
        post = {s for slugs in POST_2008_GROUPS.values() for s in slugs}
        for slugs in PRE_2008_COMPARABLE.values():
            for slug in slugs:
                with self.subTest(slug=slug):
                    self.assertIn(slug, post)


@unittest.skipUnless(HAVE_RAW, "data/raw/boundaries_in is not present")
class TestTheFindingHolds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = build()

    def test_both_readings_match_the_verified_2008_referee_everywhere(self):
        post = self.report["post_2008"]
        judged = post["states_judged_against_the_referee"]
        self.assertEqual(post["their_counts_matching_the_referee"], judged)
        self.assertEqual(post["our_counts_matching_the_referee"], judged)

    def test_jammu_kashmir_is_exempt_from_the_2008_referee(self):
        record = self.report["post_2008"]["states"]["JK"]
        self.assertFalse(record["referee_applies"])

    def test_our_1976_reading_is_never_longer_than_theirs(self):
        for code, record in self.report["pre_2008"]["states"].items():
            with self.subTest(code=code):
                self.assertLessEqual(record["ours"], record["theirs"],
                                     "this parse loses seats, it does not "
                                     "invent them")

    def test_the_shortfall_is_the_sum_of_the_per_state_shortfalls(self):
        pre = self.report["pre_2008"]
        self.assertEqual(pre["we_are_short_by"],
                         pre["their_seats"] - pre["our_seats"])

    def test_the_states_whose_drift_was_fixed_stay_fixed(self):
        # Gujarat, Haryana and Himachal Pradesh drifted by 27, 8 and 0 seats
        # before the 1976 parser stopped reading wrapped extent lines as new
        # entries. All three must now read straight through.
        for code in ("GJ", "HR", "HP"):
            with self.subTest(code=code):
                record = self.report["pre_2008"]["states"][code]
                self.assertEqual(record["seats_showing_alignment_drift"], 0)
                self.assertIsNone(record["the_row_where_the_drift_begins"])

    def test_rows_correct_on_both_number_and_name_do_not_regress(self):
        """The metric a parser change must be judged by, pinned.

        Not the seat count. A change that widened the 1976 opener to admit
        serials the scanner had turned into letters lifted the count from
        2,314 to 2,363 and was reverted, because this number fell from 2,027
        to 1,927: it was finding real entries and giving them wrong serials.
        A seat recovered onto the wrong number is worse than one still
        missing, because it also displaces its neighbours.
        """
        correct = sum(record["names_agree"]
                      for record in self.report["pre_2008"]["states"].values())
        self.assertGreaterEqual(correct, 2027, "a parser change has reduced "
                                "the rows that agree on number AND name")

    def test_the_report_on_disk_matches_a_fresh_run(self):
        path = ROOT / "docs" / "boundaries_in_crosscheck_report.json"
        self.assertTrue(path.exists(),
                        "run pipelines/crosscheck_boundaries_in.py")
        on_disk = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(on_disk["pre_2008"]["we_are_short_by"],
                         self.report["pre_2008"]["we_are_short_by"])


if __name__ == "__main__":
    unittest.main()
