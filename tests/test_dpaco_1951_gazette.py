"""Tests for the 1951 orders read from the Gazette issues they appeared in.

Most of these are not tests of a happy path. They are the specific mistakes
that produced a wrong answer on the way here, each one kept as a test because
every one of them looked right until something independent disagreed - and
several of them are about the reader REFUSING, because one state publishes
out of twenty-nine tables and the twenty-eight refusals are the main result.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipelines"))

import delimitation_common as C  # noqa: E402
import parse_dpaco_1951_gazette as G  # noqa: E402

AC = ROOT / "schema" / "v0" / "ac_1951_gazette_register.json"
PC = ROOT / "schema" / "v0" / "pc_1951_gazette_register.json"
REPORT = ROOT / "docs" / "dpaco_1951_gazette_parse_report.json"


def tables() -> list[dict]:
    built = json.loads(REPORT.read_text(encoding="utf-8"))
    return [t for issue in built["issues"] for t in issue.get("tables", [])]


def table(state: str, house: str) -> dict:
    for found in tables():
        if found["state_name"] == state and found["house_key"] == house:
            return found
    raise AssertionError(f"no {house} table for {state}")


class TestTheIssuesAreTheRightIssues(unittest.TestCase):
    """How an order is addressed, which is the thing this work established."""

    def test_the_archive_item_number_is_not_the_gazette_number(self):
        """The trap that cost the most time.

        archive.org numbers its items in.gazette.e.1951.N and N is NOT the
        gazette's own issue number. Ajmer's order is in Gazette No. 182 and
        lives in item 231; item 182 is a different issue, dated 7 December.
        """
        issues = json.loads(REPORT.read_text(encoding="utf-8"))["issues"]
        pairs = {issue["archive_item"]: issue["gazette_number"]
                 for issue in issues}
        self.assertEqual(pairs["in.gazette.e.1951.231"], 182)
        self.assertNotIn("in.gazette.e.1951.182", pairs)
        differ = sum(1 for item, number in pairs.items()
                     if int(item.rsplit(".", 1)[1]) != number)
        self.assertGreater(differ, len(pairs) // 2)

    def test_the_may_orders_run_consecutively(self):
        """S.R.O. 696 to 705 for Gazette No. 71 to 80, one state each."""
        expected = {71: "696", 72: "697", 73: "698", 74: "699", 75: "700",
                    76: "701", 77: "702", 78: "703", 79: "704", 80: "705"}
        seen = {}
        for issue in G.ISSUES:
            for order in issue["orders"]:
                if issue["gazette_number"] in expected:
                    seen[issue["gazette_number"]] = order["sro"]
        self.assertEqual(seen, expected)

    def test_the_eighteenth_of_may_orders_are_lettered_not_numbered(self):
        """Six orders share one S.R.O. 706, distinguished by a letter.

        706A Bombay, 706B Madhya Pradesh, 706C Madras, 706D Mysore, 706E
        Punjab, 706F Uttar Pradesh - and S.R.O. 706 with no letter is the
        Part C States parliamentary order. Dropping the letter, which is what
        a regex for a bare number does, makes all seven indistinguishable.
        """
        by_sro = {}
        for issue in G.ISSUES:
            for order in issue["orders"]:
                if order["sro"] and order["sro"].startswith("706"):
                    by_sro[order["sro"]] = order["state"]
        self.assertEqual(by_sro, {
            "706": "PART C STATES", "706A": "BOMBAY",
            "706B": "MADHYA PRADESH", "706C": "MADRAS", "706D": "MYSORE",
            "706E": "PUNJAB", "706F": "UTTAR PRADESH"})

    def test_the_sro_regex_keeps_the_letter(self):
        self.assertEqual(G.SRO_LINE.findall("S.R.O. 706A.-The following"),
                         ["706A"])
        self.assertEqual(G.SRO_LINE.findall("S.R.O. 1787.-The following"),
                         ["1787"])

    def test_a_masthead_with_no_bracket_still_reads(self):
        """Bombay's closing bracket is lost and Travancore's N reads as H."""
        self.assertEqual(
            G.GAZETTE_NUMBER.search("AUTHORITY No. 83 NEW DELHI, FRIDAY"
                                    ).group(1), "83")
        self.assertEqual(
            G.GAZETTE_NUMBER.search("AUTHORITY Ho. 80] NEW DELHI, TUESDAY"
                                    ).group(1), "80")

    def test_every_file_is_the_one_whose_checksum_was_recorded(self):
        issues = json.loads(REPORT.read_text(encoding="utf-8"))["issues"]
        for issue in issues:
            self.assertTrue(issue.get("checksum_agrees"), issue["local"])

    def test_every_order_proves_itself_by_its_own_title(self):
        """The check that does not depend on a number surviving the scan."""
        for found in tables():
            self.assertTrue(found["identity"]["title_names_expected_state"],
                            f"{found['state_name']} {found['house_key']}")

    def test_the_title_match_tolerates_the_scans_spelling(self):
        self.assertEqual(G.normalise("SAUKASHTRA"), "SAUKASHTRA")
        self.assertLessEqual(
            G.distance(G.normalise("SAUKASHTRA"), G.normalise("Saurashtra")),
            2)
        self.assertGreater(
            G.distance(G.normalise("BIHAR"), G.normalise("Bombay")), 2)


class TestFindingTheTables(unittest.TestCase):
    def test_a_battered_heading_is_still_a_heading(self):
        """What these scans actually print."""
        for text, letter in (
                ("TABLE A . - *-PAKLIAMENTAIiY CONSTITUENCIES.", "A"),
                ("TABLE A—PARLIMENTABY CONSTITUENCIES", "A"),
                ("TABLE B.—ASSEMBLY CONSTITUENCIES.", "B")):
            found = G.TABLE_HEAD.findall(text)
            self.assertTrue(found, text)
            self.assertEqual(found[0][0].upper(), letter, text)

    def test_a_bare_table_with_the_column_headings_after_it_is_a_heading(self):
        """Bhopal and Coorg head their single table "TABLE" and nothing more."""
        found = G.TABLE_HEAD.findall("TABLE Name of Constituency 1 SEHORE")
        self.assertTrue(found)
        self.assertEqual(found[0][0], "")

    def test_the_house_word_is_read_by_distance(self):
        self.assertEqual(G.house_of_word("PAKLIAMENTAIiY"), "pc")
        self.assertEqual(G.house_of_word("PARLIMENTABY"), "pc")
        self.assertEqual(G.house_of_word("ASSEMBLY"), "ac")
        self.assertIsNone(G.house_of_word("CONSTITUENCIES"))

    def test_the_letter_fixes_the_house_and_position_does_not(self):
        self.assertEqual(G.HOUSE_OF_LETTER, {"A": "pc", "B": "ac"})

    def test_six_orders_in_one_issue_are_told_apart(self):
        """The 15 November issue carries six orders, three of them read.

        Three of those tables are headed nothing but "TABLE", so the only
        thing saying which order a table belongs to is which title came
        before it.
        """
        issues = json.loads(REPORT.read_text(encoding="utf-8"))["issues"]
        issue = next(i for i in issues
                     if i["archive_item"] == "in.gazette.e.1951.240")
        states = {t["state_name"]: t["table_pages"] for t in issue["tables"]}
        self.assertEqual(sorted(states), ["Bhopal", "Coorg",
                                          "Vindhya Pradesh"])
        self.assertLess(max(states["Bhopal"]), min(states["Coorg"]))
        self.assertLess(max(states["Coorg"]), min(states["Vindhya Pradesh"]))

    def test_the_council_of_states_orders_are_named_and_not_read(self):
        """Kutch, Manipur and Tripura had no assembly at all."""
        issues = json.loads(REPORT.read_text(encoding="utf-8"))["issues"]
        issue = next(i for i in issues
                     if i["archive_item"] == "in.gazette.e.1951.240")
        also = " ".join(issue["also_in_this_issue"])
        for state in ("Kutch", "Manipur", "Tripura"):
            self.assertIn(state, also)
        self.assertNotIn(state, [t["state_name"] for t in issue["tables"]])

    def test_a_two_house_order_with_no_heading_anywhere_is_refused(self):
        """Five issues lost the word TABLE completely.

        Those orders cover both houses, so nothing in the document says where
        the parliamentary table ends and the assembly table begins. Guessing
        would put parliamentary constituencies in the assembly register, so
        the pair is refused instead - and refused visibly.
        """
        issues = json.loads(REPORT.read_text(encoding="utf-8"))["issues"]
        missing = {}
        for issue in issues:
            for name in issue.get("orders_whose_table_was_not_found", []):
                missing.setdefault(name.split(" (")[0], set()).add(name)
        self.assertEqual(sorted(missing), ["MADRAS", "PEPSU", "RAJASTHAN",
                                           "SAURASHTRA",
                                           "TRAVANCORE-COCHIN"])
        for state, names in missing.items():
            self.assertEqual(len(names), 2, state)


class TestTheGrid(unittest.TestCase):
    """Why each boundary is taken from the witness that can see it."""

    def bands(self, boxes):
        words = [(x0, 0.0, x1, 10.0, text) for x0, x1, text in boxes]
        return G.white_bands(words)

    def test_a_gap_inside_a_word_is_not_a_band(self):
        """Ranking gaps between word STARTS put the boundary inside a name.

        On Ajmer's first page the widest gap between word starts is the 28
        points inside "Ajmer-I (South West)", which beats the 12 points
        between the names and the extents, and the boundary came out at x=83
        - in the middle of the first word of every name. A boundary cannot
        cut through a word, so the bands are measured between word BOXES.
        """
        bands = self.bands([(60.0, 95.0, "Ajmer-I"),
                            (97.0, 170.0, "(South West)"),
                            (180.0, 360.0, "Ward Nos.")])
        self.assertEqual([(round(a), round(b)) for a, b in bands],
                         [(170, 180)])

    def test_a_mark_with_no_letter_or_digit_cannot_define_a_column(self):
        bands = self.bands([(380.0, 390.0, "1"), (395.0, 396.0, "•"),
                            (405.0, 412.0, "1")])
        self.assertEqual([(round(a), round(b)) for a, b in bands],
                         [(390, 405)])

    def test_the_column_numbers_place_the_count_columns_not_the_wide_ones(self):
        """Midway between two column numbers is the boundary only for equal
        columns, which the count columns are and the name and extent are not.

        Ajmer's "1" is centred at x=121 and its "2" at x=277; midway is 199,
        which is inside the extent text. Taking the numbers for those two
        boundaries anyway is how this read halved Ajmer for one revision.
        """
        geometry = G.Geometry(4, 21.4)
        self.assertEqual(geometry.ratio(2), 0.5)
        self.assertFalse(geometry.learnt(0))
        self.assertFalse(geometry.learnt(1))

    def test_a_table_with_no_measurable_page_places_nothing(self):
        """A geometry that learnt nothing must not place a boundary.

        Without a learnt ratio for the name and extent boundaries there is no
        evidence about where they fall, and 0.5 would be a guess, so place()
        declines rather than defaulting.
        """
        geometry = G.Geometry(4, 21.4)

        class Page:
            class rect:
                width = 440.0
                height = 660.0

        self.assertIsNone(geometry.place(Page(), {0: 121.0, 1: 277.0,
                                                  2: 387.0, 3: 408.0}))

    def test_the_banded_grid_checks_itself_against_the_printed_numbers(self):
        """A page learnt from must have its boundaries between the right
        numbers, or it would teach the table a geometry that is wrong."""
        anchors = {0: 121.0, 1: 277.0, 2: 387.0, 3: 408.0}
        bands = [(175.0, 180.0), (367.0, 381.0), (390.0, 404.0)]
        self.assertIsNotNone(G.banded_grid(_Page(), 4, bands, anchors))
        # Three bands that all fall inside the extent prose.
        self.assertIsNone(G.banded_grid(_Page(), 4,
                                        [(200.0, 210.0), (230.0, 240.0),
                                         (250.0, 260.0)], anchors))

    def test_a_misread_column_number_is_dropped_not_trusted(self):
        """Assam's second assembly page prints 1 2 3 4 then 9 for the 5."""
        tokens = [_word("1", 110, 115), _word("2", 264, 270),
                  _word("3", 368, 373), _word("4", 386, 392),
                  _word("9", 405, 411)]
        self.assertEqual(sorted(G._anchors_in(tokens, 5)), [0, 1, 2, 3])


class _Page:
    class rect:
        width = 440.0
        height = 660.0


def _word(text, x0, x1):
    return (float(x0), 100.0, float(x1), 108.0, text)


class TestFigures(unittest.TestCase):
    def test_the_digits_and_the_letters_put_for_them(self):
        self.assertEqual(G.digits("2"), 2)
        self.assertEqual(G.digits("I"), 1)
        self.assertEqual(G.digits("X"), 1)

    def test_an_empty_cell_is_nought_and_a_blank_one_is_not_a_figure(self):
        self.assertEqual(G.digits("••"), 0)
        self.assertEqual(G.digits(".."), 0)
        self.assertIsNone(G.digits(""))
        self.assertIsNone(G.digits("   "))

    def test_words_are_not_figures(self):
        for token in ("Girdawar", "Appendix", "Ward"):
            self.assertIsNone(G.digits(token))


class TestStitchingCellsBrokenAcrossRows(unittest.TestCase):
    def test_a_line_break_hyphen_before_lower_case_goes(self):
        self.assertEqual(G.stitch("Ajmer Munici-", "pality."),
                         "Ajmer Municipality.")

    def test_a_hyphen_before_a_capital_stays(self):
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
        self.assertEqual(G.join_name("K e k r i"), "Kekri")
        self.assertEqual(G.join_name("Jethana"), "Jethana")

    def test_leader_dots_and_dirt_come_off_the_ends(self):
        self.assertEqual(G.clean_name("Shamgarh * <"), "Shamgarh")
        self.assertEqual(G.clean_name(". . Bhinai . . ."), "Bhinai")

    def test_a_closing_bracket_is_part_of_the_name(self):
        self.assertEqual(G.clean_name("Ajmer-I (South West)"),
                         "Ajmer-I (South West)")

    def test_nothing_inside_a_name_is_altered(self):
        self.assertEqual(G.clean_name("Nnyanagar"), "Nnyanagar")
        self.assertEqual(G.clean_name("Beawar Oity North"),
                         "Beawar Oity North")


class TestAjmerChecksOut(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.table = table("Ajmer", "ac")
        cls.verdict = cls.table["verdict"]
        cls.register = json.loads(AC.read_text(encoding="utf-8"))
        cls.rows = [row for row in cls.register["rows"]
                    if row["state_name"] == "Ajmer"]

    def test_it_is_one_of_the_tables_that_publishes(self):
        self.assertIn("Ajmer", self.register["states_published"])
        self.assertEqual(len(self.rows), 24)

    def test_every_check_passed(self):
        failed = [c for c, passed in self.verdict["checks"].items()
                  if not passed]
        self.assertEqual(failed, [])

    def test_the_seats_are_the_seats_ajmer_is_known_to_have_had(self):
        """The check that comes from outside the document.

        30 assembly seats, from the Election Commission's statistical report
        by way of schema/v0/first_general_election_seats_1951.json. Nothing
        about this read contributed to that figure.
        """
        self.assertEqual(self.verdict["seats"], 30)
        self.assertEqual(self.verdict["seats_expected"], 30)

    def test_the_constituencies_account_for_the_seats(self):
        """The check that caught the real error.

        Nayanagar's seat figure is printed a point above its name, either
        side of a fixed row bucket, so the figure went to Masuda's row and
        the nameless remainder was folded into Masuda as a wrapped name. Two
        constituencies became one and the table read 29 seats.
        """
        self.assertEqual(self.verdict["constituencies"], 24)
        self.assertEqual(self.verdict["single_member"], 18)
        self.assertEqual(self.verdict["double_member"], 6)
        self.assertEqual(self.verdict["triple_member"], 0)
        self.assertEqual(self.verdict["single_member"]
                         + 2 * self.verdict["double_member"]
                         + 3 * self.verdict["triple_member"], 30)

    def test_masuda_and_nayanagar_are_two_constituencies(self):
        names = [row["constituency_name"] for row in self.rows]
        self.assertEqual(sum(1 for n in names if "asuda" in n), 1)
        self.assertTrue(any("yanagar" in n for n in names))

    def test_the_divisions_are_whole_and_not_their_last_line(self):
        divisions = {row["district_or_division"] for row in self.rows}
        self.assertNotIn("DIVISION", divisions)
        self.assertEqual(len(divisions), 5)

    def test_the_wrapped_name_kept_its_hyphen(self):
        names = [row["constituency_name"] for row in self.rows]
        self.assertIn("Ajmer-VI (Dhai-Din-Ka-Jhopra)", names)

    def test_the_column_count_comes_from_the_order_not_from_a_guess(self):
        """Ajmer reserves for the Castes only, so its table has four columns.

        Read as five, the Scheduled Caste figures would land in the Scheduled
        Tribe column: wrong about reservation and perfectly well-formed.
        """
        self.assertEqual(self.table["columns"], 4)
        self.assertIn("four columns", self.table["columns_decided_by"])
        self.assertIn("nor any page", self.table["columns_decided_by"])

    def test_no_page_of_it_was_refused(self):
        self.assertEqual(self.table["table_pages_refused"], [])

    def test_there_is_no_scheduled_tribe_column_to_read(self):
        for row in self.rows:
            self.assertIsNone(row["seats_reserved_st"])

    def test_every_row_cites_the_order_and_the_gazette(self):
        for row in self.rows:
            self.assertIn("Ajmer", row["legal_order"])
            self.assertIn("No. 182", row["gazette"])
            self.assertIn("S.R.O. 1787", row["gazette"])
            self.assertIn("Part C States Act", row["made_under"])


class TestTheRefusalsAreTheMainResult(unittest.TestCase):
    """Twenty-eight tables are withheld, and that has to stay true."""

    @classmethod
    def setUpClass(cls):
        cls.built = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_nothing_is_published_without_a_referee(self):
        """The seats register verified the House of the People column for the
        nine Part A states only, so every other parliamentary table is read
        and withheld however well it reads."""
        for found in tables():
            if found["verdict"]["published"]:
                self.assertIsNotNone(found["verdict"]["seats_expected"],
                                     found["state_name"])

    def test_the_part_b_parliamentary_tables_have_no_referee(self):
        for state in ("Hyderabad", "Madhya Bharat", "Mysore"):
            found = table(state, "pc")
            self.assertIsNone(found["verdict"]["seats_expected"], state)
            self.assertFalse(found["verdict"]["published"], state)

    def test_the_part_c_parliamentary_order_says_why_it_cannot_be_checked(self):
        """Nine states' parliamentary constituencies in one table."""
        found = table("Part C States", "pc")
        self.assertFalse(found["verdict"]["published"])
        self.assertIn("all nine", found["verdict"]["why_no_referee"])

    def test_a_table_short_of_its_own_seats_is_withheld(self):
        """Every withheld table is withheld for a stated reason."""
        for found in tables():
            if found["verdict"]["published"]:
                continue
            failed = [c for c, passed in found["verdict"]["checks"].items()
                      if not passed]
            self.assertTrue(failed, found["state_name"])

    def test_no_table_is_published_with_a_page_refused(self):
        for found in tables():
            if found["verdict"]["published"]:
                self.assertEqual(found["table_pages_refused"], [],
                                 found["state_name"])

    def test_the_count_of_published_tables_is_five(self):
        self.assertEqual(self.built["tables_published"], 5)
        self.assertEqual(self.built["published"],
                         ["Ajmer (ac)", "Coorg (ac)",
                          "Himachal Pradesh (ac)", "Vindhya Pradesh (ac)",
                          "West Bengal (pc)"])

    def test_twenty_four_of_twenty_nine_tables_are_still_withheld(self):
        self.assertEqual(self.built["tables_read"], 29)
        self.assertEqual(len(self.built["withheld"]), 24)

    def test_no_table_anywhere_reads_more_seats_than_its_referee_allows(self):
        """The one measurement that must never move.

        Every improvement to the reading is an improvement in how MUCH of
        the page is read, and the failure mode of reading more is reading
        rubbish: a heading counted as a constituency, an imprint line, a
        page of a different order. Those show up as seats the state never
        had. A table short of its referee is withheld and visible; a table
        OVER it would mean the referee had been satisfied by invention.
        """
        for found in tables():
            expected = found["verdict"]["seats_expected"]
            if expected is None:
                continue
            self.assertLessEqual(
                found["verdict"]["seats"], expected,
                f"{found['state_name']} ({found['house_key']})")


class TestTheGateCannotBeQuietlyLoosened(unittest.TestCase):
    def entries(self):
        return [{"name": "A", "extent": "somewhere at all", "seats": 2,
                 "seats_reserved_sc": 1, "seats_reserved_st": None},
                {"name": "B", "extent": "somewhere else too", "seats": 1,
                 "seats_reserved_sc": None, "seats_reserved_st": None}]

    def identity(self):
        return {"title_names_expected_state": True, "sro_agrees": True,
                "gazette_number_agrees": True}

    def test_a_good_table_passes(self):
        verdict = G.judge(self.entries(), {"seats": 3}, self.identity(),
                          [1], [])
        self.assertTrue(verdict["published"], verdict["checks"])

    def test_a_wrong_seat_total_refuses(self):
        self.assertFalse(G.judge(self.entries(), {"seats": 4},
                                 self.identity(), [1], [])["published"])

    def test_an_unknown_seat_total_refuses(self):
        self.assertFalse(G.judge(self.entries(), None, self.identity(),
                                 [1], [])["published"])

    def test_an_entry_with_no_extent_refuses(self):
        entries = self.entries()
        entries[1]["extent"] = ""
        self.assertFalse(G.judge(entries, {"seats": 3}, self.identity(),
                                 [1], [])["published"])

    def test_a_refused_page_refuses_the_whole_table(self):
        self.assertFalse(G.judge(self.entries(), {"seats": 3},
                                 self.identity(), [1], [2])["published"])

    def test_a_wrong_order_refuses(self):
        identity = self.identity()
        identity["title_names_expected_state"] = False
        self.assertFalse(G.judge(self.entries(), {"seats": 3}, identity,
                                 [1], [])["published"])

    def test_a_title_alone_is_not_enough(self):
        """A printed identifier must agree as well."""
        identity = {"title_names_expected_state": True, "sro_agrees": False,
                    "gazette_number_agrees": False}
        self.assertFalse(G.judge(self.entries(), {"seats": 3}, identity,
                                 [1], [])["published"])

    def test_over_reservation_refuses(self):
        entries = self.entries()
        entries[1]["seats_reserved_sc"] = 2
        self.assertFalse(G.judge(entries, {"seats": 3}, self.identity(),
                                 [1], [])["published"])

    def test_four_seats_in_one_constituency_refuses(self):
        entries = self.entries()
        entries[0]["seats"] = 4
        self.assertFalse(G.judge(entries, {"seats": 5}, self.identity(),
                                 [1], [])["published"])


class TestTheRegistersSayWhatTheyDoAndDoNotKnow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ac = json.loads(AC.read_text(encoding="utf-8"))
        cls.pc = json.loads(PC.read_text(encoding="utf-8"))

    def test_the_parliamentary_register_holds_west_bengal_and_nothing_else(self):
        self.assertEqual(self.pc["states_published"], ["West Bengal"])
        self.assertEqual({row["state_name"] for row in self.pc["rows"]},
                         {"West Bengal"})
        self.assertEqual(len(self.pc["rows"]), 26)
        self.assertEqual(sum(row["seats"] for row in self.pc["rows"]), 34)
        self.assertGreater(len(self.pc["states_read"]),
                           len(self.pc["states_published"]))

    def test_the_parliamentary_register_warns_that_its_names_are_damaged(self):
        text = self.pc["names_are_not_corrected"]
        self.assertIn("floor and not the damage rate", text)
        for example in ("hatal", "HowTah", "Bankuia", "Bfuraekpore"):
            self.assertIn(example, text)

    def test_both_registers_say_the_amendments_are_not_applied(self):
        for register in (self.ac, self.pc):
            text = register["the_amendments_are_read_and_not_applied"].lower()
            self.assertIn("1418", text)
            self.assertIn("1691", text)
            self.assertIn("as first made", text)

    def test_both_registers_say_what_is_missing_and_why(self):
        for register in (self.ac, self.pc):
            text = register["what_is_not_here_and_why"].lower()
            self.assertIn("no referee", text)
            self.assertIn("council of states", text)

    def test_a_null_reservation_is_not_a_nought(self):
        text = self.ac["a_null_reservation_is_not_a_nought"].lower()
        self.assertIn("lower bound", text)
        self.assertIn("corroborates and does not verify", text)

    def test_names_are_not_corrected(self):
        text = self.ac["names_are_not_corrected"].lower()
        self.assertIn("ajmer-m", text)
        self.assertIn("floor and not the damage rate", text)
        self.assertIn("nothing inside a name is altered", text)

    def test_position_is_not_a_serial(self):
        self.assertIn("no serial numbers",
                      self.ac["position_is_not_a_serial"].lower())

    def test_seats_and_constituencies_are_kept_apart(self):
        text = self.ac["seats_are_not_constituencies"].lower()
        self.assertIn("1961", text)
        self.assertIn("24 constituencies", text)

    def test_the_amendment_issues_are_recorded_with_their_numbers(self):
        built = json.loads(REPORT.read_text(encoding="utf-8"))
        numbers = {a["gazette_number"]
                   for a in built["amending_issues_read_and_not_applied"]}
        self.assertEqual(numbers, {146, 169})


class TestTheColumnRulesPrintedOnThePage(unittest.TestCase):
    """The third witness: the rules the table itself is ruled with.

    These are ruled tables - a vertical line between every pair of columns -
    and the line is printed whether or not either column has anything in it
    on that page, which is exactly what the other two witnesses fail at. The
    pages carry no vector drawings, one 1-bit bitmap each, so the rules have
    to be found in the image.
    """

    @classmethod
    def setUpClass(cls):
        cls.tables = tables()

    def test_some_pages_are_read_on_the_rules_and_only_on_the_rules(self):
        used = [w for t in self.tables for w in t["page_witnesses"].values()
                if w.get("grid_from", "").startswith("the column rules")]
        self.assertGreaterEqual(len(used), 15)

    def test_the_rules_are_only_tried_after_the_other_two_fail(self):
        """Order matters: the rules are a fallback, not a replacement.

        The white bands give the truest boundaries where they can be
        measured, so a page that yields them is read on them. The rules
        recover pages that yielded nothing at all.
        """
        self.assertLess(
            G.grid.__doc__.index("white bands"),
            G.grid.__doc__.index("rules")
            if "rules" in G.grid.__doc__ else len(G.grid.__doc__))

    def test_a_page_is_still_judged_on_its_content(self):
        """A grid from the rules buys a page a hearing, not a pass.

        Some pages gridded this way are still refused, which is the content
        witness doing its job on a witness that did not measure the content.
        """
        confirmed = refused = 0
        for found in self.tables:
            for seen in found["page_witnesses"].values():
                if not seen.get("grid_from", "").startswith("the column rules"):
                    continue
                if seen["confirmed"]:
                    confirmed += 1
                    self.assertGreaterEqual(
                        seen["name_cells_mostly_letters"], 0.8)
                    self.assertGreaterEqual(seen["extent_mean_characters"],
                                            9.0)
                else:
                    refused += 1
        self.assertGreater(confirmed, 0)
        self.assertGreater(refused, 0)

    def test_the_rules_must_stand_at_the_tables_own_pitch(self):
        """Being dark is not enough.

        On a page of dense extent prose a block of text stands out as
        sharply as a rule, and taking the strongest few columns put a
        boundary at x=304 on an Uttar Pradesh page whose real rules are at
        355 and 386. So the count-column rules are required to stand at the
        spacing the table's own column numbers show, and a candidate that
        does not is rejected rather than accepted for want of a better.
        """
        self.assertIn("pitch", G.ruled_grid.__doc__)
        self.assertIsNone(G.ruled_grid(_Page(), 4, None, {}, 100.0))


def _box(text, x0, x1, y0, y1):
    return (float(x0), float(y0), float(x1), float(y1), text)


class TestAGlyphInACountColumnMustMeasureLikeAFigure(unittest.TestCase):
    """The count columns of these tables collect things that are not counts.

    The rule printed between two columns comes through as a tall thin
    stroke that reads as "1". A horizontal border comes through as a "1"
    twice as wide as it is tall. A leader dot arrives as a bullet. Beside a
    real figure each makes a cell the figure reader refuses outright, so a
    constituency loses a count that was printed; alone in a cell, each is
    taken for a seat the constituency never had. Neither is caught by
    reading the characters, because the characters are right - it is the
    measure that is wrong.
    """

    MEASURE = (4.45, 12.0)   # West Bengal's numeral: four and a half by twelve

    def test_a_numeral_is_admitted(self):
        self.assertEqual(G._numeral(_box("1", 353.8, 358.2, 444.8, 456.8),
                                    self.MEASURE), "1")

    def test_a_numeral_keeps_its_leader_dot_out_of_the_figure(self):
        """Ajmer-V's count is the single token "1." - figure and dot in one
        box, seven and two thirds points wide against a numeral's five."""
        self.assertEqual(G._numeral(_box("1.", 100.0, 107.7, 320.0, 333.3),
                                    (4.95, 13.34)), "1")

    def test_the_printed_column_rule_is_not_a_figure(self):
        """Nabadwip's cell holds "1 |": the figure, then the rule. The rule
        is one and three quarter points wide and the full height of the
        line, and it is not a one."""
        self.assertIsNone(G._numeral(
            _box("|", 362.6, 364.4, 444.8, 456.8), self.MEASURE))

    def test_a_horizontal_border_is_not_a_figure(self):
        """West Bengal page 6 sets a border that reads "1", seven and four
        fifths points wide and two and three quarters tall."""
        self.assertIsNone(G._numeral(
            _box("1", 362.5, 370.3, 143.4, 146.2), self.MEASURE))

    def test_a_blob_is_not_a_figure(self):
        """Fifteen points by thirty-seven, and it reads as "1"."""
        self.assertIsNone(G._numeral(
            _box("1", 384.7, 399.8, 597.6, 635.0), self.MEASURE))

    def test_a_speck_is_not_a_figure(self):
        self.assertIsNone(G._numeral(
            _box("l", 100.0, 102.5, 100.0, 112.5), self.MEASURE))

    def test_a_cell_of_nothing_but_marks_yields_nothing(self):
        for mark in ("|", ".", "...", "•", "-", "*", "^"):
            self.assertIsNone(
                G._numeral(_box(mark, 100.0, 104.4, 100.0, 112.0),
                           self.MEASURE), mark)

    def test_the_measure_is_learnt_from_every_table(self):
        for found in tables():
            measure = found["seat_figure_measures"]
            self.assertIsNotNone(measure, found["state_name"])
            self.assertGreater(measure["width"], 1.0)
            self.assertGreater(measure["height"], 5.0)
            self.assertLess(measure["width"], measure["height"])

    def test_nothing_is_learnt_from_too_few_figures(self):
        """Below the floor the count columns are read exactly as they come,
        because a measure taken from two glyphs is not a measure."""
        self.assertGreaterEqual(G.MIN_NUMERALS, 3)

    def test_the_report_records_what_was_tried_and_not_used(self):
        """A method measured and rejected is a result, and it is written down.

        Otherwise the next person reads the digits off the image again and
        finds the same 97.8% the hard way.
        """
        note = json.loads(REPORT.read_text(encoding="utf-8"))[
            "a_refused_figure_is_not_a_lost_one"]
        self.assertIn("1 |", note["what_happened"])
        self.assertIn("123 of 260", note["what_it_cost_and_gained"])
        tried = note["what_was_tried_and_not_used"]
        self.assertIn("97.8%", tried)
        self.assertIn("nearest-neighbour", tried)
        self.assertIn("pins the figure", tried)

    def test_filtering_a_count_column_turns_a_veto_into_an_abstention(self):
        """Why the witness is never shown the filtered page.

        The witness asks whether this grid is the right grid. A count column
        that has really landed on extent text is the failure it exists to
        catch, and it catches it because that column comes back full of
        words, which are not figures. Filter the page first and those words
        are gone - the column arrives EMPTY, and an empty column abstains
        rather than vetoing. The verdict flips from refused to confirmed on
        a grid that is wrong. So read_table reads each page twice: raw for
        the witness, filtered for the figures.
        """
        def rows(third):
            return [C.Cells(float(100 + 12 * i),
                            (f"Name {i}", "a long extent of several places",
                             third, "1", ""))
                    for i in range(6)]

        landed_on_prose = G.witness(rows("Police Station of Somewhere"), 5)
        self.assertFalse(landed_on_prose["confirmed"])
        self.assertEqual(landed_on_prose["count_column_numeric_shares"][0],
                         0.0)

        filtered = G.witness(rows(""), 5)
        self.assertIsNone(filtered["count_column_numeric_shares"][0],
                          "an emptied column must abstain, which is the hole")
        self.assertTrue(filtered["confirmed"],
                        "and abstaining is what lets the wrong grid through")

    def test_the_pages_read_and_refused_are_counted(self):
        """These move whenever the measurement improves, and that is the
        point of pinning them: an improvement should be deliberate and a
        regression should fail here rather than pass quietly."""
        refused = sum(len(found["table_pages_refused"]) for found in tables())
        measured = sum(len(found["table_pages_measured"])
                       for found in tables())
        self.assertEqual(refused, 47)
        self.assertEqual(measured, 195)
        self.assertEqual(refused + measured,
                         sum(len(found["table_pages"]) for found in tables()))
        self.assertEqual(sum(len(found["blank_pages_not_part_of_the_table"])
                             for found in tables()), 7)


class _TextPage:
    """A page that answers the two questions these readers ask of one."""

    def __init__(self, words=(), text=None, height=660.0):
        self._words = [tuple(word) for word in words]
        self._text = text if text is not None else " ".join(
            word[4] for word in self._words)

        class rect:
            width = 440.0
        rect.height = height
        self.rect = rect

    def get_text(self, kind=None):
        return self._words if kind == "words" else self._text


class TestWhereTheTableStartsAndStops(unittest.TestCase):
    """A page is not all table, and both ends have to be found.

    Above the data stand the stacked column headings; below it, on the last
    page, stands the order's sign-off. Both are set ACROSS the count columns,
    so both are read as constituencies if they are not found, and the
    headings also corrupt the grid measurement because they are measured as
    though they were the table's own type.
    """

    def test_a_heading_word_is_recognised_through_the_scanning(self):
        for damaged, meant in (("Scheduled", "scheduled"),
                               ("Castos", "castes"),
                               ("Conatituency", "constituency"),
                               ("reserveil", "reserved")):
            self.assertEqual(G.heading_word(damaged), meant, damaged)

    def test_a_constituency_name_is_not_a_heading_word(self):
        for name in ("Nabadwip", "Ghatal", "Barrackpore", "Sehore", "Agar"):
            self.assertIsNone(G.heading_word(name), name)

    def test_a_short_token_is_never_a_heading_word(self):
        """Four letters is too little to be a damaged copy of anything."""
        for token in ("1", "No.", "Tota", "Ext"):
            self.assertIsNone(G.heading_word(token), token)

    def test_the_data_starts_below_the_lowest_heading_word(self):
        page = _TextPage([(80.0, 40.0, 130.0, 50.0, "Serial"),
                          (350.0, 60.0, 390.0, 72.0, "Scheduled"),
                          (350.0, 74.0, 390.0, 86.0, "Castes"),
                          (80.0, 120.0, 130.0, 130.0, "Nabadwip")])
        self.assertEqual(G.heading_bottom(page), 86.0)

    def test_a_heading_word_far_down_the_page_is_not_a_heading(self):
        """Otherwise a constituency or an extent that happens to read like a
        heading word would cut its own table in half."""
        page = _TextPage([(80.0, 500.0, 130.0, 512.0, "Scheduled")])
        self.assertEqual(G.heading_bottom(page), 0.0)

    def test_the_file_reference_closes_the_order(self):
        row = C.Cells(600.0, ("", "[No. F. 85(26)/51-C]", "", "", ""))
        self.assertTrue(G.closes_the_order(row))

    def test_a_signature_closes_the_order(self):
        for word in ("President", "President.", "Secretary", "SECRETARY"):
            row = C.Cells(600.0, ("", "", word, "", ""))
            self.assertTrue(G.closes_the_order(row), word)

    def test_a_constituency_within_two_letters_of_a_signature_does_not(self):
        """Why the signature has to stand alone in its row.

        Manawar, Manajur and Panagar are all within two letters of
        "manager", which was in this list, and truncating on them cut eight
        tables short. A sign-off is a single word in an otherwise empty
        row; a constituency has an extent beside it.
        """
        row = C.Cells(300.0, ("Manawar", "Manawar Tahsil", "1", "", ""))
        self.assertFalse(G.closes_the_order(row))
        row = C.Cells(300.0, ("Panagar", "Panagar and Patan Tahsils", "1",
                              "", ""))
        self.assertFalse(G.closes_the_order(row))

    def test_a_word_with_a_figure_beside_it_is_not_a_signature(self):
        row = C.Cells(300.0, ("", "", "Presiden1", "", ""))
        self.assertFalse(G.closes_the_order(row))

    def test_the_end_of_the_table_is_read_off_the_page_as_it_comes(self):
        """The regression this cost, written down so it cannot come back.

        A signature is set across the count columns - Vindhya Pradesh prints
        "President." in the seats column - and the figure filter throws it
        away as a glyph that cannot be a numeral. The row is then empty, the
        empty row is dropped, and the sign-off the table ends at is invisible
        in the filtered reading. The printer's imprint below it was read as
        two more constituencies and a table that reconciled at 60 seats of 60
        stopped publishing. So the cut is measured once, on the raw page, and
        applied to both readings.
        """
        page = _TextPage([(80.0, 100.0, 130.0, 110.0, "Nabadwip"),
                          (180.0, 100.0, 300.0, 110.0, "Police Station"),
                          (360.0, 100.0, 366.0, 110.0, "1"),
                          (360.0, 300.0, 420.0, 312.0, "President"),
                          (80.0, 400.0, 200.0, 410.0, "PRINTED IN INDIA BY"),
                          (80.0, 420.0, 200.0, 430.0, "THE MANAGER")])
        boundaries = [170.0, 350.0, 375.0, 400.0]
        self.assertEqual(G.table_bottom(page, boundaries, 50.0), 300.0)

        measure = (4.0, 10.7)
        rows = G.read_rows(page, boundaries, 50.0, measure,
                           G.table_bottom(page, boundaries, 50.0))
        self.assertEqual([row.cells[0] for row in rows], ["Nabadwip"])

    def test_a_page_the_order_does_not_close_on_is_read_whole(self):
        page = _TextPage([(80.0, 100.0, 130.0, 110.0, "Nabadwip"),
                          (180.0, 100.0, 300.0, 110.0, "Police Station"),
                          (80.0, 200.0, 130.0, 210.0, "Ghatal"),
                          (180.0, 200.0, 300.0, 210.0, "Police Station")])
        boundaries = [170.0, 350.0, 375.0, 400.0]
        self.assertIsNone(G.table_bottom(page, boundaries, 50.0))
        self.assertEqual(len(G.read_rows(page, boundaries, 50.0)), 2)


class TestAPageThatIsNotThisTables(unittest.TestCase):
    """Two ways the page range over-runs the table, and why each is safe.

    The range runs from the table's heading to the next thing recognised in
    the issue, so when the next thing is not recognised the range takes in
    pages that are not the table's. Both tests apply only to pages at the
    END of a range and only while there is more than one page left, because
    a page dropped from the MIDDLE would be data lost in silence.
    """

    def test_a_leaf_with_no_text_and_no_ink_is_blank(self):
        self.assertFalse(G.blank(_TextPage(text="Nabadwip")))

    def test_an_unread_page_is_not_a_blank_one(self):
        """The distinction the ink test exists to make.

        A page with no text layer might be an empty verso or might be a page
        the OCR failed on, and the second must go on blocking its table,
        because constituencies ARE being lost. Seven table pages have no
        text and no ink at all; the least inky page that has text measures
        0.0167 against a threshold of 0.002, so the two do not meet.
        """
        self.assertIn("unread", G.blank.__doc__)
        self.assertLess(G.INK_WHEN_BLANK, 0.0167)

    def test_the_blanks_dropped_are_all_at_the_end_of_their_range(self):
        for found in tables():
            dropped = found["blank_pages_not_part_of_the_table"]
            if not dropped:
                continue
            last = max(found["table_pages"])
            self.assertEqual(sorted(dropped),
                             sorted(range(last + 1, last + 1 + len(dropped))),
                             found["state_name"])

    def test_another_order_needs_both_of_its_marks(self):
        """Either mark alone is too easily met by a table page."""
        opening = ("MINISTRY OF LAW\nNOTIFICATION\nNew Delhi, the 15th "
                   "November, 1951.\nS.R.O. 1752 - The following Order made "
                   "by the President is published for general information")
        self.assertTrue(G.opens_another_order(_TextPage(text=opening)))
        self.assertFalse(G.opens_another_order(
            _TextPage(text="S.R.O. 1752 - and nothing else")))
        self.assertFalse(G.opens_another_order(
            _TextPage(text="NOTIFICATION and nothing else")))
        self.assertFalse(G.opens_another_order(
            _TextPage(text="Nabadwip  Police Station of Nabadwip  1")))


class TestTooSparseIsNotTheSameAsWrong(unittest.TestCase):
    """A column with one cell in it has not shown that the grid is wrong.

    The Scheduled Tribe column of most of these tables is nearly empty - a
    handful of reserved seats in a whole state - so on many pages it holds
    one cell or none. Judged like the others it vetoed pages whose other
    columns were plainly right.
    """

    @staticmethod
    def _rows(count, st):
        return [C.Cells(float(100 + 12 * i),
                        (f"Name {i}", "a long extent of several places",
                         count, "", st if i == 0 else ""))
                for i in range(6)]

    def test_a_column_too_sparse_to_judge_abstains(self):
        seen = G.witness(self._rows("1", "X"), 5)
        self.assertEqual(seen["count_column_cells"][2], 1)
        self.assertIsNone(seen["count_column_numeric_shares"][2])
        self.assertTrue(seen["confirmed"])

    def test_a_page_whose_every_column_is_sparse_is_judged_on_them(self):
        """Abstention cannot become a way of passing on no evidence.

        Separating these two was not optional: refusing any page with a
        sparse column cost four tables, and passing any page whose columns
        were ALL sparse would pass a page on nothing at all.
        """
        rows = [C.Cells(float(100 + 12 * i),
                        (f"Name {i}", "a long extent of several places",
                         "Police Station" if i == 0 else "", "", "")
                        ) for i in range(6)]
        self.assertFalse(G.witness(rows, 5)["confirmed"])
        self.assertGreaterEqual(G.MIN_CELLS_TO_JUDGE, 2)


class TestTheAppendixIsNotTheTable(unittest.TestCase):
    """Madhya Bharat's order is followed by an APPENDIX of village lists.

    Ten of the eighteen pages given to its table are that appendix, set the
    full width of the page with no columns at all. They were ten refused
    table pages and they are not table pages.
    """

    @classmethod
    def setUpClass(cls):
        cls.tables = tables()

    def _page(self, words, text=None):
        return _TextPage(words, text)

    def test_the_heading_and_an_item_together_open_an_appendix(self):
        page = self._page(
            [(24.7, 21.6, 53.2, 31.0, "SEC."),
             (98.6, 21.6, 307.3, 31.0, "THE GAZETTE OF INDIA EXTRAORDINARY"),
             (175.2, 46.0, 221.7, 56.0, "APPEJCDIX"),
             (151.7, 64.2, 246.3, 74.0, "Villages of Rajpur Tehail")],
            text="APPEJCDIX Villages of Rajpur Tehail")
        self.assertTrue(G.opens_an_appendix(page))

    def test_the_heading_alone_does_not(self):
        page = self._page([(175.2, 46.0, 221.7, 56.0, "APPENDIX")],
                          text="APPENDIX")
        self.assertFalse(G.opens_an_appendix(page))

    def test_an_extent_that_cites_the_appendix_does_not(self):
        """Why the word alone cannot decide it.

        The extent column refers to the appendix by item number on nearly
        every page of this order and of Bhopal's, so "Appendix" is on the
        page, sometimes alone on a line because the extent wraps. It is set
        in ordinary case and it is not a heading.
        """
        page = self._page(
            [(60.0, 197.0, 95.0, 207.0, "Such"),
             (100.0, 197.0, 180.0, 207.0, "of the villages of Beraaia"),
             (185.0, 197.0, 260.0, 207.0, "Tehsil as are specified"),
             (265.0, 197.0, 310.0, 207.0, "in item (2) of the"),
             (315.0, 197.0, 355.0, 207.0, "Appendix.")],
            text="Such of the villages of Beraaia Tehsil as are specified "
                 "in item (2) of the Appendix.")
        self.assertFalse(G.opens_an_appendix(page))

    def test_exactly_one_page_in_the_edition_opens_an_appendix(self):
        found = [(found["state_name"], found["house_key"],
                  found["pages_of_the_orders_appendix"])
                 for found in self.tables
                 if found["pages_of_the_orders_appendix"]]
        self.assertEqual(found, [("Madhya Bharat", "ac",
                                  [10, 11, 12, 13, 14, 15, 16, 17, 18, 19])])

    def test_an_appendix_page_is_not_counted_as_a_table_page(self):
        found = [f for f in self.tables if f["state_name"] == "Madhya Bharat"
                 and f["house_key"] == "ac"][0]
        for number in found["pages_of_the_orders_appendix"]:
            self.assertNotIn(number, found["table_pages"])
            self.assertNotIn(number, found["table_pages_refused"])

    def test_an_unmeasurable_page_is_never_dropped_for_being_unmeasurable(self):
        """The circularity this had to avoid.

        If a page left the range because it could not be measured, the gate
        would mean only that every page it managed to read was confirmed,
        which is no gate at all. A page leaves the range on positive
        evidence of what it is - blank, another order's, or the appendix -
        and on nothing else.
        """
        for found in self.tables:
            dropped = set(found["blank_pages_not_part_of_the_table"]
                          + found["pages_where_another_order_begins"]
                          + found["pages_of_the_orders_appendix"])
            self.assertFalse(dropped & set(found["table_pages_refused"]))


class TestAGroupingHeadingIsNotAConstituency(unittest.TestCase):
    """Several tables group their constituencies under a district heading."""

    def test_a_district_heading_is_recognised(self):
        for name in ("Mandi District", "Chamba District", "Goalpara District",
                     "North Cachar Hilh District", "BEAWAR SUB-DIVISION"):
            self.assertTrue(G.grouping_heading(name), name)

    def test_a_constituency_is_not(self):
        for name in ("Nabadwip", "Solan", "Thana", "Ajmer-VI", "Ponnampet"):
            self.assertFalse(G.grouping_heading(name), name)

    def test_a_single_word_is_never_a_grouping_heading(self):
        """"Thana" is a Bombay constituency and "District" alone is damage."""
        self.assertFalse(G.grouping_heading("Thana"))
        self.assertFalse(G.grouping_heading("District"))

    def test_a_constituency_named_for_a_taluka_keeps_its_seats(self):
        """The row decides, not the word. A constituency may be NAMED after a
        district or a taluka and eight here are, each with an extent beside
        it and a seat count, so none is touched."""
        rows = [C.Cells(100.0, ("Ratlam Tehsil", "Tho Ratlam Tohail", "1",
                                "", "")),
                C.Cells(112.0, ("Mandi District", "", "", "", "")),
                C.Cells(124.0, ("Solan", "Solan tehsil and Arki tehsil", "2",
                                "1", ""))]
        found = G.blocks(rows, 5)
        self.assertEqual([entry["name"] for entry in found],
                         ["Ratlam Tehsil", "Solan"])
        self.assertEqual(found[1]["district"], "Mandi District")

    def test_a_row_is_never_dropped_for_merely_having_no_extent(self):
        """A constituency whose extent the scan lost stays visible as damage.

        Bhopal's "Berasia" and "Am.ara.vad" have extents and no figures, and
        Bhopal is short exactly the two seats they would carry.
        """
        rows = [C.Cells(100.0, ("Berasia", "", "", "", ""))]
        self.assertEqual([entry["name"] for entry in G.blocks(rows, 5)],
                         ["Berasia"])


class TestTheFifthColumnMustBeFound(unittest.TestCase):
    """Three tables were read a column short because the recital was damaged.

    Bihar's assembly order prints it as "SshedoW Tribe-j" and Hyderabad's as
    "Scheduled Tribal", so a search for "Scheduled Tribes" found neither and
    both were read on four columns when they have five. Every Scheduled Tribe
    figure was then read as a Scheduled Caste reservation.
    """

    @classmethod
    def setUpClass(cls):
        cls.tables = tables()

    def test_the_heading_counts_only_over_a_count_column(self):
        height, width = 660.0, 440.0
        over_a_count_column = _TextPage(
            [(386.3, 88.0, 410.0, 98.0, "Tribes")], height=height)
        self.assertTrue(G.tribe_column_printed([over_a_count_column], [0]))
        # The same word at the left margin is a footnote legend, not a
        # column heading: Assam prints "For Plain Tribes" under its table.
        a_footnote = _TextPage([(60.0, 88.0, 95.0, 98.0, "Tribes")],
                               height=height)
        self.assertFalse(G.tribe_column_printed([a_footnote], [0]))
        # And far down the page it is not a heading either.
        far_down = _TextPage([(386.3, 500.0, 410.0, 510.0, "Tribes")],
                             height=height)
        self.assertFalse(G.tribe_column_printed([far_down], [0]))

    def test_the_spellings_this_scan_leaves(self):
        for word in ("Tribes", "Tribee", "Tribse", "Tribcaj", "Tribf",
                     "TribeJ", "Tribe*", "Tribes]"):
            page = _TextPage([(386.3, 88.0, 410.0, 98.0, word)])
            self.assertTrue(G.tribe_column_printed([page], [0]), word)

    def test_the_three_tables_that_needed_it_have_five_columns(self):
        for state, house in (("Bihar", "ac"), ("Hyderabad", "ac"),
                             ("Coorg", "ac")):
            found = [f for f in self.tables if f["state_name"] == state
                     and f["house_key"] == house][0]
            self.assertEqual(found["columns"], 5, state)
            self.assertIn("prints a Scheduled Tribes heading",
                          found["columns_decided_by"], state)

    def test_the_nine_four_column_tables_are_untouched(self):
        four = {(f["state_name"], f["house_key"]) for f in self.tables
                if f["columns"] == 4}
        self.assertEqual(four, {("Mysore", "ac"), ("Mysore", "pc"),
                                ("Punjab", "ac"), ("Punjab", "pc"),
                                ("Uttar Pradesh", "ac"),
                                ("Uttar Pradesh", "pc"),
                                ("Himachal Pradesh", "ac"), ("Ajmer", "ac"),
                                ("Delhi", "ac")})

    def test_the_referee_confirms_the_column_bihar_was_missing(self):
        """The independent check that settles it.

        Bihar is known to have reserved 44 assembly seats for the Scheduled
        Castes. Read on four columns the table gave 59, which is impossible
        and was its Tribe column; read on five it gives 38, short by the
        figures the scan lost. The gate now refuses a table that reads past
        the reserved seats the state is known to have had.
        """
        found = [f for f in self.tables if f["state_name"] == "Bihar"
                 and f["house_key"] == "ac"][0]
        verdict = found["verdict"]
        self.assertEqual(verdict["seats_reserved_sc_expected"], 44)
        self.assertLessEqual(verdict["seats_reserved_sc"], 44)
        self.assertTrue(verdict["checks"][
            "the Scheduled Caste seats are not more than the state reserved"])

    def test_no_table_reads_past_the_reserved_seats_it_is_known_to_have(self):
        for found in self.tables:
            self.assertTrue(
                found["verdict"]["checks"][
                    "the Scheduled Caste seats are not more than the state "
                    "reserved"],
                f"{found['state_name']} ({found['house_key']})")


class TestAFigureNoConstituencyCouldHold(unittest.TestCase):
    """A count cell reading 8 or 9 is not a seat count, whatever it measures."""

    @classmethod
    def setUpClass(cls):
        cls.tables = tables()

    def test_a_lawful_figure_is_kept(self):
        for cell, value in (("1", 1), ("2", 2), ("3", 3), ("l", 1)):
            self.assertEqual(G.seat_figure(cell), value, cell)

    def test_a_figure_above_three_is_refused(self):
        for cell in ("8", "9", "4", "12"):
            self.assertIsNone(G.seat_figure(cell), cell)

    def test_the_refusals_are_counted_and_not_silent(self):
        rows = [C.Cells(100.0, ("Makhtal", "Makhtal Taluk", "9", "1", "")),
                C.Cells(112.0, ("Solan", "Solan tehsil", "2", "1", ""))]
        self.assertEqual(G.impossible_figures(rows, 5), 1)
        total = sum(f["verdict"][
            "count_cells_holding_a_figure_no_constituency_could_hold"]
            for f in self.tables)
        self.assertEqual(total, 45)

    def test_hyderabads_phantom_seats_are_gone(self):
        """What this cost and gained.

        Four cells put 35 seats into Hyderabad's assembly table that the
        Gazette does not print, carrying it to 176 against the 175 Hyderabad
        is known to have had - the only over-read this reading has ever
        produced. It now reads 141 and is withheld for the 34 it is short,
        which is the truth about the scan.
        """
        found = [f for f in self.tables if f["state_name"] == "Hyderabad"
                 and f["house_key"] == "ac"][0]
        self.assertEqual(found["verdict"]["seats"], 141)
        self.assertEqual(found["verdict"]["seats_expected"], 175)
        self.assertFalse(found["verdict"]["published"])


class TestTheAmendingIssuesAreReadAndNotApplied(unittest.TestCase):
    """What the two amending issues of 1951 actually reach.

    These orders were altered before the election was held, and the register
    is the orders AS FIRST MADE. Reading the amending issues does not change
    that; what it settles is WHICH published table each instrument can reach,
    which was previously an open question and is now a list.
    """

    @classmethod
    def setUpClass(cls):
        cls.tables = tables()
        cls.ac = json.loads(AC.read_text(encoding="utf-8"))
        cls.pc = json.loads(PC.read_text(encoding="utf-8"))

    def test_the_september_issue_carries_nine_amendment_orders(self):
        """The record said six, by a range of S.R.O. numbers, and was short.

        Gazette No. 146 runs S.R.O. 1418 to 1426, and three of the states it
        amends - Madhya Pradesh, Punjab and Hyderabad - were missing from the
        record altogether.
        """
        issue = G.AMENDING_ISSUES[0]
        self.assertEqual(issue["gazette_number"], 146)
        self.assertEqual([order["sro"] for order in issue["orders"]],
                         [str(n) for n in range(1418, 1427)])
        self.assertIn("Madhya Pradesh",
                      [order["state"] for order in issue["orders"]])
        self.assertIn("Punjab", [order["state"] for order in issue["orders"]])
        self.assertIn("Hyderabad",
                      [order["state"] for order in issue["orders"]])

    def test_the_november_issue_carries_eleven_corrigenda(self):
        issue = G.AMENDING_ISSUES[1]
        self.assertEqual(issue["gazette_number"], 169)
        self.assertEqual([order["sro"] for order in issue["orders"]],
                         [str(n) for n in range(1691, 1702)])
        self.assertIn("Corrigenda", issue["what_these_are"])

    def test_the_two_issues_are_different_instruments(self):
        """September amends, November corrects, and they are not the same act.

        The September orders are made by the President under section 12 of
        the Representation of the People Act, 1950 and substitute entries.
        The November items are corrigenda signed by a Joint Secretary, set as
        tables of page number, constituency, column and correction, and eight
        of them correct an order "as modified by Parliament" - a stage of
        these orders' history this archive does not record at all.
        """
        self.assertIn("section 12", G.AMENDING_ISSUES[0]["what_these_are"])
        self.assertIn("Joint Secretary",
                      G.AMENDING_ISSUES[1]["what_these_are"])
        self.assertIn("modified by Parliament",
                      G.AMENDING_ISSUES[1]["what_these_are"])

    def test_an_order_cannot_be_amended_before_it_is_made(self):
        """Which is the whole answer for three of the five published tables.

        Coorg's, Vindhya Pradesh's and Ajmer's orders were made on 15 and 18
        November 1951, after both amending issues were published.
        """
        reached = G.amending_instruments("West Bengal", "pc", "1951-05-18")
        self.assertTrue(reached, "the September issue does name West Bengal")
        # The same instrument against an order made after it.
        later = G.amending_instruments("West Bengal", "pc", "1951-12-01")
        self.assertTrue(all(not item["reaches_this_table"] for item in later))
        self.assertIn("before this order was made", later[0]["why_not"])

    def test_west_bengals_published_table_is_not_reached(self):
        """Its amendment reaches Table B; the table published here is Table A.

        S.R.O. 1425 substitutes "Chhatri and Pathra" for "Chhatri, Dumuria
        and Chunpara" in the extents of Gopiballavpur and Jhargram, both
        assembly constituencies. West Bengal's ASSEMBLY table is withheld
        here, and its parliamentary table is untouched.
        """
        found = [f for f in self.tables if f["state_name"] == "West Bengal"
                 and f["house_key"] == "pc"][0]
        self.assertTrue(found["verdict"]["published"])
        instruments = found["amending_instruments"]
        self.assertEqual([item["sro"] for item in instruments], ["1425"])
        self.assertFalse(instruments[0]["reaches_this_table"])
        self.assertIn("Table B", instruments[0]["why_not"])

    def test_exactly_one_instrument_reaches_exactly_one_published_table(self):
        reaching = [(found["state_name"], found["house_key"], item["sro"])
                    for found in self.tables
                    if found["verdict"]["published"]
                    for item in found["amending_instruments"]
                    if item["reaches_this_table"]]
        self.assertEqual(reaching, [("Himachal Pradesh", "ac", "1701")])

    def test_the_correction_is_recorded_against_the_row_it_corrects(self):
        carrying = [row for row in self.ac["rows"]
                    if row["corrections_published_later"]]
        self.assertEqual(len(carrying), 1)
        row = carrying[0]
        self.assertEqual(row["state_name"], "Himachal Pradesh")
        self.assertEqual(row["constituency_name"], "Sandhol")
        fix = row["corrections_published_later"][0]
        self.assertEqual((fix["as_printed"], fix["read_instead"]),
                         ("Dhar", "Pihr"))
        self.assertEqual(fix["sro"], "1701")
        self.assertIn("page 1052", fix["the_order_says"])

    def test_the_word_the_correction_names_is_in_the_row_exactly_once(self):
        """A correction is only usable if the word it names is really there.

        This reading can change, and a correction saying to replace a word
        that is no longer in the row would be a false instruction. So the
        word is looked for, counted, and the record says how many times it
        was found.
        """
        fix = [row for row in self.ac["rows"]
               if row["corrections_published_later"]
               ][0]["corrections_published_later"][0]
        self.assertEqual(fix["times_the_word_is_in_this_row_as_read"], 1)
        self.assertTrue(fix["the_correction_is_unambiguous"])

    def test_the_boundary_is_a_name_boundary_and_not_a_word_boundary(self):
        """Why a plain word boundary would not do.

        Sandhol's extent also holds Gadi-Dhar, Dharta and Dharampur. A word
        boundary matches the "Dhar" in "Gadi-Dhar", because a hyphen is not a
        word character, and that village is not the one the corrigendum
        corrects. The hyphen has to count as part of the name.
        """
        row = [row for row in self.ac["rows"]
               if row["corrections_published_later"]][0]
        for other in ("Gadi-Dhar", "Dharta", "Dharampur"):
            self.assertIn(other, row["extent"])

    def test_the_correction_is_not_applied_to_the_extent(self):
        """The edition is the orders as first made, and stays so.

        Silently correcting one state's text would make the edition
        inconsistent with its own description of itself. The row carries both
        the text as printed and the correction, and the reader chooses.
        """
        row = [row for row in self.ac["rows"]
               if row["corrections_published_later"]][0]
        self.assertIn("Dhar", row["extent"])
        self.assertNotIn("Pihr", row["extent"])

    def test_every_other_published_row_carries_an_empty_list(self):
        for register in (self.ac, self.pc):
            carrying = sum(1 for row in register["rows"]
                           if row["corrections_published_later"])
            self.assertLessEqual(carrying, 1)
            for row in register["rows"]:
                self.assertIsInstance(row["corrections_published_later"],
                                      list)

    def test_both_registers_say_the_issues_were_read(self):
        for register in (self.ac, self.pc):
            note = register["the_amendments_are_read_and_not_applied"]
            self.assertIn("read", note)
            self.assertIn("1426", note)
            self.assertIn("1701", note)
            self.assertIn("modified by Parliament", note)


class TestTheSourceHasNoStrayControlCharacters(unittest.TestCase):
    """A guard against a mistake that has cost this pipeline twice.

    Patching a source file through a script that writes the new text as an
    ordinary Python string turns "\\b" into a BACKSPACE, and the result still
    parses, still runs, and silently never matches. It happened once to the
    pattern that recognises an order's file reference, which therefore never
    matched anything, and again to the word boundary used to find the word a
    corrigendum corrects. Neither was visible in a diff.
    """

    def test_no_pipeline_or_test_file_holds_a_control_character(self):
        root = Path(__file__).resolve().parents[1]
        for folder in ("pipelines", "tests"):
            for path in sorted((root / folder).glob("*.py")):
                text = path.read_text(encoding="utf-8")
                for index, char in enumerate(text):
                    if ord(char) < 32 and char not in "\n\t":
                        line = text[:index].count("\n") + 1
                        self.fail(f"{path.name}:{line} holds "
                                  f"U+{ord(char):04X}")


class TestALostSeatFigureIsVisibleNotFolded(unittest.TestCase):
    """What a row with a name but no seat count means.

    A name too long for its column is continued on the next row, and such a
    continuation has to be folded back into the entry above it or Ajmer-VI
    (Dhai-Din-Ka-Jhopra) becomes two constituencies. But a row carrying a
    whole new name and no seat count is a constituency whose figure the scan
    lost, and folding THAT makes two constituencies one.
    """

    def test_a_hyphen_at_the_break_means_the_name_continues(self):
        self.assertTrue(G.continues("Ajmer Munici-", "pality"))
        self.assertTrue(G.continues("BEAWAR SUB-", "DIVISION"))

    def test_an_unclosed_bracket_means_the_name_continues(self):
        """Ajmer-VI (Dhai-Din-Ka- / Jhopra) - and the tail arrives with
        extent text beside it, because a long name and a long extent wrap
        onto the same row. That is why asking whether the row has an extent
        of its own does not work, and it made 25 of Ajmer's 24."""
        self.assertTrue(G.continues("Ajmer-VI (Dhai-Din-Ka-", "Jhopra)"))

    def test_a_lower_case_start_means_the_name_continues(self):
        self.assertTrue(G.continues("Chikmagalur", "cum Mudigere"))

    def test_a_whole_new_capitalised_name_does_not_continue(self):
        """West Bengal's parliamentary table, the one that found this.

        It read 33 seats against the 34 it is known to have had with every
        page confirmed, and the fold had made one entry named
        "Xalna - Katwa . . . Navadwip": Kalna-Katwa and Nabadwip, two
        constituencies in one because Nabadwip's "1" did not survive.
        """
        self.assertFalse(G.continues("Xalna - Katwa", "Navadwip"))
        self.assertFalse(G.continues("Kekri", "Sarwar"))

    def test_the_lost_figures_are_counted_and_not_hidden(self):
        total = sum(t["verdict"].get(
            "entries_whose_seat_figure_the_scan_lost", 0) for t in tables())
        self.assertGreater(total, 100)

    def test_an_entry_with_no_seat_count_cannot_be_published(self):
        """Which is the right answer: the figure is gone and nothing here
        can supply it. The change makes a lost figure show up as a refusal
        instead of as a plausible wrong register."""
        entries = [{"name": "Kalna-Katwa", "extent": "the sub-divisions",
                    "seats": 1, "seats_reserved_sc": None,
                    "seats_reserved_st": None},
                   {"name": "Nabadwip", "extent": "the other sub-division",
                    "seats": None, "seats_reserved_sc": None,
                    "seats_reserved_st": None}]
        verdict = G.judge(entries, {"seats": 2},
                          {"title_names_expected_state": True,
                           "sro_agrees": True,
                           "gazette_number_agrees": True}, [1], [])
        self.assertFalse(verdict["published"])
        self.assertFalse(verdict["checks"][
            "every entry has a name, an extent and a seat count"])

    def test_west_bengals_parliamentary_table_now_accounts_for_all_34_seats(self):
        """The figure was never lost. It was printed, and refused.

        This table read 33 seats against the 34 it is known to have had,
        with every page confirmed, and Nabadwip had no count. The cell was
        not empty: it holds "1 |", the figure and the printed rule between
        the seats column and the next, and the figure reader would not take
        a cell with a rule in it. Measuring the glyphs against this table's
        own numerals throws the rule out - one and three quarter points
        wide against a numeral's four and a half, and sitting two tenths of
        a point inside the measured boundary - and the figure stands.
        """
        found = table("West Bengal", "pc")
        self.assertEqual(found["table_pages_refused"], [])
        self.assertEqual(found["verdict"]["seats"], 34)
        self.assertEqual(found["verdict"]["seats_expected"], 34)
        self.assertEqual(found["verdict"]["constituencies"], 26)
        self.assertEqual(found["verdict"][
            "entries_whose_seat_figure_the_scan_lost"], 0)
        self.assertTrue(found["verdict"]["published"],
                        found["verdict"]["checks"])
        nabadwip = [entry for entry in found["entries"]
                    if entry["name"] == "Navadwip"]
        self.assertEqual(len(nabadwip), 1)
        self.assertEqual(nabadwip[0]["seats"], 1)

    def test_a_figure_is_still_shown_as_lost_where_it_really_is_lost(self):
        """The recovery must not have quietly emptied the refusals."""
        lost = sum(found["verdict"][
            "entries_whose_seat_figure_the_scan_lost"] for found in tables())
        self.assertGreater(lost, 100)


if __name__ == "__main__":
    unittest.main()
