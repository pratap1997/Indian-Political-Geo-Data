"""Tests for the 1951 orders read from the Gazette issues.

This is the first 1951 constituency register this project publishes, so the
tests here are about why it may be published at all, and about the specific
mistakes that produced a wrong answer on the way - each of those is a test,
because every one of them looked right until something independent disagreed.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipelines"))

import parse_dpaco_1951_gazette as G  # noqa: E402

REGISTER = ROOT / "schema" / "v0" / "ac_1951_gazette_register.json"
REPORT = ROOT / "docs" / "dpaco_1951_gazette_parse_report.json"


class TestStitchingCellsBrokenAcrossRows(unittest.TestCase):
    """Both halves of this went wrong once, in opposite directions."""

    def test_a_line_break_hyphen_before_lower_case_goes(self):
        self.assertEqual(G.stitch("Ajmer Munici-", "pality."),
                         "Ajmer Municipality.")
        self.assertEqual(G.stitch("Military area of Aj-", "mer."),
                         "Military area of Ajmer.")

    def test_a_hyphen_before_a_capital_stays(self):
        """The printing broke the word at a hyphen it already had."""
        self.assertEqual(G.stitch("Ajmer-VI (Dhai-Din-Ka-", "Jhopra)"),
                         "Ajmer-VI (Dhai-Din-Ka-Jhopra)")
        self.assertEqual(G.stitch("BEAWAR SUB-", "DIVISION"),
                         "BEAWAR SUB-DIVISION")

    def test_without_a_hyphen_the_halves_join_on_a_space(self):
        self.assertEqual(G.stitch("Pushkar", "South"), "Pushkar South")

    def test_an_empty_half_contributes_nothing(self):
        self.assertEqual(G.stitch("", "Kekri"), "Kekri")
        self.assertEqual(G.stitch("Kekri", ""), "Kekri")


class TestNames(unittest.TestCase):
    def test_letter_spacing_is_undone(self):
        """This printing sets some names letter by letter."""
        self.assertEqual(G.join_name("K e k r i"), "Kekri")
        self.assertEqual(G.join_name("Jethana"), "Jethana")

    def test_a_single_stray_letter_is_not_glued_on(self):
        self.assertEqual(G.join_name("Derathu c"), "Derathu c")

    def test_leader_dots_and_dirt_come_off_the_ends(self):
        self.assertEqual(G.clean_name("Shamgarh * <"), "Shamgarh")
        self.assertEqual(G.clean_name("Srinagar �"), "Srinagar")
        self.assertEqual(G.clean_name(". . Bhinai . . ."), "Bhinai")

    def test_a_closing_bracket_is_part_of_the_name(self):
        self.assertEqual(G.clean_name("Ajmer-I (South West)"),
                         "Ajmer-I (South West)")

    def test_nothing_inside_a_name_is_altered(self):
        """The OCR's letter swaps are left alone rather than guessed at."""
        self.assertEqual(G.clean_name("Nnyanagar"), "Nnyanagar")
        self.assertEqual(G.clean_name("Beawar Oity North"),
                         "Beawar Oity North")


class TestFigures(unittest.TestCase):
    def test_the_digits_and_the_letters_put_for_them(self):
        self.assertEqual(G.digits("2"), 2)
        self.assertEqual(G.digits("I"), 1)
        self.assertEqual(G.digits("X"), 1)

    def test_an_empty_cell_is_nought(self):
        self.assertEqual(G.digits("••"), 0)
        self.assertEqual(G.digits(".."), 0)

    def test_a_blank_cell_is_not_a_figure(self):
        self.assertIsNone(G.digits(""))
        self.assertIsNone(G.digits("   "))

    def test_words_are_not_figures(self):
        for token in ("Girdawar", "Appendix", "Ward"):
            self.assertIsNone(G.digits(token))


class TestWhiteBands(unittest.TestCase):
    """Why boundaries are measured from word boxes and not from word starts."""

    def band(self, boxes):
        words = [(x0, 0.0, x1, 10.0, text) for x0, x1, text in boxes]
        return G.white_bands(words)

    def test_a_gap_inside_a_word_is_not_a_band(self):
        """The failure this method exists to fix.

        On the first Ajmer page the widest gap between word STARTS is the 28
        points between "Ajmer-I" and "(South West)", which beats the 12 points
        between the names and the extents. Ranked by width that put the
        name/extent boundary at x=83, in the middle of the first word of every
        name. A word runs through x=83, so measuring between boxes there is no
        gap at all.
        """
        bands = self.band([(60.0, 95.0, "Ajmer-I"),
                           (97.0, 170.0, "(South West)"),
                           (180.0, 360.0, "Ward Nos.")])
        self.assertEqual([(round(a), round(b)) for a, b in bands],
                         [(170, 180)])

    def test_a_mark_with_no_letter_or_digit_cannot_define_a_column(self):
        """A single bullet otherwise bridged two count columns into one."""
        with_mark = self.band([(380.0, 390.0, "1"), (395.0, 396.0, "•"),
                               (405.0, 412.0, "1")])
        self.assertEqual([(round(a), round(b)) for a, b in with_mark],
                         [(390, 405)])

    def test_bands_narrower_than_the_minimum_are_not_boundaries(self):
        bands = self.band([(10.0, 20.0, "a"), (21.0, 30.0, "b")])
        self.assertEqual(bands, [])


class TestTheDocumentIdentifiesItself(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_the_sro_and_gazette_number_agree_with_what_was_fetched(self):
        """A wrong issue must not be readable as a right one.

        archive.org's own item numbering is not the gazette's: item
        in.gazette.e.1951.182 is dated 7 December and is a different issue
        entirely. The issue read here was located by its date and is confirmed
        by the S.R.O. number and the number printed on its first page.
        """
        for state, record in self.report["orders"].items():
            identity = record["identity"]
            self.assertTrue(identity["sro_agrees"], state)
            self.assertTrue(identity["gazette_number_agrees"], state)

    def test_ajmer_is_the_order_it_claims_to_be(self):
        identity = self.report["orders"]["AJMER"]["identity"]
        self.assertEqual(identity["sro_printed"], "1787")
        self.assertEqual(identity["gazette_number_printed"], 182)

    def test_the_file_is_the_one_whose_checksum_was_recorded(self):
        for state, record in self.report["orders"].items():
            self.assertTrue(record["checksum_agrees"], state)

    def test_the_column_count_comes_from_the_order_not_from_a_guess(self):
        """Ajmer reserves for the Castes only, so its table has four columns.

        A four-column table read as five would put the Scheduled Caste
        figures in the Scheduled Tribe column and be wrong about reservation
        while staying perfectly well-formed.
        """
        record = self.report["orders"]["AJMER"]
        self.assertEqual(record["columns"], 4)
        self.assertIn("Castes only", record["columns_decided_by"])


class TestEveryPageWasReadOnAConfirmedGrid(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_no_table_page_was_refused(self):
        for state, record in self.report["orders"].items():
            self.assertEqual(record["table_pages_refused"], [], state)
            self.assertEqual(record["table_pages_measured"],
                             record["table_pages"], state)

    def test_each_page_content_confirms_its_own_grid(self):
        for state, record in self.report["orders"].items():
            for page, seen in record["page_witnesses"].items():
                self.assertTrue(seen["confirmed"], f"{state} page {page}")
                self.assertGreaterEqual(seen["name_cells_mostly_letters"], 0.8)
                self.assertGreaterEqual(seen["extent_mean_characters"], 9.0)

    def test_the_appendix_is_not_read_as_table(self):
        """Page 3 of the Ajmer issue is the village lists."""
        record = self.report["orders"]["AJMER"]
        self.assertEqual(record["pages"], 4)
        self.assertNotIn(3, record["table_pages"])


class TestAjmerChecksOut(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.register = json.loads(REGISTER.read_text(encoding="utf-8"))
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))
        cls.verdict = cls.report["orders"]["AJMER"]["verdict"]

    def test_it_is_published(self):
        self.assertEqual(self.register["states_published"], ["AJMER"])
        self.assertEqual(len(self.register["rows"]), 24)

    def test_every_check_passed(self):
        failed = [check for check, passed in self.verdict["checks"].items()
                  if not passed]
        self.assertEqual(failed, [])

    def test_the_seats_are_the_seats_ajmer_is_known_to_have_had(self):
        """The check that comes from outside this document.

        30 assembly seats, from the Election Commission's own statistical
        report by way of schema/v0/first_general_election_seats_1951.json.
        Nothing about this read contributed to that figure.
        """
        self.assertEqual(self.verdict["seats"], 30)
        self.assertEqual(self.verdict["seats_expected"], 30)

    def test_the_constituencies_account_for_the_seats(self):
        """18 single-member and 6 double-member make 30.

        This is the check that caught the real error. Nayanagar's seat figure
        is printed a point above its name, either side of a fixed row bucket,
        so the figure went to Masuda's row and the nameless remainder was
        folded into Masuda as a wrapped name. Two constituencies became one
        and the table read 29 seats.
        """
        self.assertEqual(self.verdict["constituencies"], 24)
        self.assertEqual(self.verdict["single_member"], 18)
        self.assertEqual(self.verdict["double_member"], 6)
        self.assertEqual(self.verdict["triple_member"], 0)
        self.assertEqual(
            self.verdict["single_member"] + 2 * self.verdict["double_member"]
            + 3 * self.verdict["triple_member"], 30)

    def test_masuda_and_nayanagar_are_two_constituencies(self):
        names = [row["constituency_name"] for row in self.register["rows"]]
        self.assertIn("Masuda", names)
        self.assertEqual(sum(1 for name in names if "asuda" in name), 1)
        self.assertTrue(any("yanagar" in name for name in names))

    def test_the_divisions_are_whole_and_not_their_last_line(self):
        """A heading set over two lines was leaving six seats under "DIVISION"."""
        divisions = {row["district_or_division"]
                     for row in self.register["rows"]}
        self.assertNotIn("DIVISION", divisions)
        self.assertNotIn("SUB-DIVISIONS", divisions)
        self.assertEqual(len(divisions), 5)
        self.assertIn("AJMER CITY", divisions)

    def test_the_wrapped_name_kept_its_hyphen(self):
        names = [row["constituency_name"] for row in self.register["rows"]]
        self.assertIn("Ajmer-VI (Dhai-Din-Ka-Jhopra)", names)

    def test_every_entry_has_a_name_an_extent_and_a_seat_count(self):
        for row in self.register["rows"]:
            self.assertTrue(row["constituency_name"], row)
            self.assertTrue(row["extent"], row)
            self.assertIn(row["seats"], (1, 2, 3), row)

    def test_no_constituency_reserves_more_than_it_holds(self):
        for row in self.register["rows"]:
            reserved = ((row["seats_reserved_sc"] or 0)
                        + (row["seats_reserved_st"] or 0))
            self.assertLessEqual(reserved, row["seats"], row)

    def test_there_is_no_scheduled_tribe_column_to_read(self):
        for row in self.register["rows"]:
            self.assertIsNone(row["seats_reserved_st"])


class TestTheGateCannotBeQuietlyLoosened(unittest.TestCase):
    """Each check must actually be able to refuse."""

    def entries(self):
        return [{"name": "A", "extent": "somewhere at all", "seats": 2,
                 "seats_reserved_sc": 1, "seats_reserved_st": None},
                {"name": "B", "extent": "somewhere else too", "seats": 1,
                 "seats_reserved_sc": None, "seats_reserved_st": None}]

    def identity(self):
        return {"sro_agrees": True, "gazette_number_agrees": True}

    def test_a_good_table_passes(self):
        verdict = G.judge(self.entries(), {"seats": 3}, self.identity(),
                          [1], [])
        self.assertTrue(verdict["published"], verdict["checks"])

    def test_a_wrong_seat_total_refuses(self):
        verdict = G.judge(self.entries(), {"seats": 4}, self.identity(),
                          [1], [])
        self.assertFalse(verdict["published"])

    def test_an_unknown_seat_total_refuses(self):
        verdict = G.judge(self.entries(), None, self.identity(), [1], [])
        self.assertFalse(verdict["published"])

    def test_an_entry_with_no_extent_refuses(self):
        entries = self.entries()
        entries[1]["extent"] = ""
        verdict = G.judge(entries, {"seats": 3}, self.identity(), [1], [])
        self.assertFalse(verdict["published"])

    def test_a_refused_page_refuses_the_whole_table(self):
        verdict = G.judge(self.entries(), {"seats": 3}, self.identity(),
                          [1], [2])
        self.assertFalse(verdict["published"])

    def test_a_document_that_is_not_the_right_issue_refuses(self):
        verdict = G.judge(self.entries(), {"seats": 3},
                          {"sro_agrees": False, "gazette_number_agrees": True},
                          [1], [])
        self.assertFalse(verdict["published"])

    def test_over_reservation_refuses(self):
        entries = self.entries()
        entries[1]["seats_reserved_sc"] = 2
        verdict = G.judge(entries, {"seats": 3}, self.identity(), [1], [])
        self.assertFalse(verdict["published"])


class TestTheRegisterSaysWhatItDoesAndDoesNotKnow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.register = json.loads(REGISTER.read_text(encoding="utf-8"))

    def test_it_distinguishes_a_null_reservation_from_a_nought(self):
        text = self.register["a_null_reservation_is_not_a_nought"].lower()
        self.assertIn("lower bound", text)
        self.assertIn("corroborates and does not verify", text)

    def test_it_says_names_are_not_corrected(self):
        text = self.register["names_are_not_corrected"].lower()
        self.assertIn("ajmer-m", text)
        self.assertIn("heuristic", text)

    def test_it_does_not_call_position_a_serial(self):
        text = self.register["position_is_not_a_serial"].lower()
        self.assertIn("no serial numbers", text)

    def test_it_keeps_seats_and_constituencies_apart(self):
        text = self.register["seats_are_not_constituencies"].lower()
        self.assertIn("1961", text)
        self.assertIn("24 constituencies", text)

    def test_it_names_the_three_checks(self):
        text = self.register["how_a_state_is_verified"].lower()
        for phrase in ("independently known", "account for the seats",
                       "name, an extent and a seat count"):
            self.assertIn(phrase, text)

    def test_every_row_cites_the_order_and_the_gazette(self):
        for row in self.register["rows"]:
            self.assertIn("Ajmer", row["legal_order"])
            self.assertIn("No. 182", row["gazette"])
            self.assertIn("S.R.O. 1787", row["gazette"])


if __name__ == "__main__":
    unittest.main()
