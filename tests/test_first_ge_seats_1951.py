"""Tests for the first general election's seat register.

This register's only job is to be trusted by something else: a parse of the
1951 Order is checked against it. So the tests here are mostly about what it
must refuse to say. A referee that quietly fills a gap is worse than no
referee, because the parse it blesses then looks verified.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipelines"))

import parse_first_ge_seats_1951 as p  # noqa: E402

REGISTER = ROOT / "schema" / "v0" / "first_general_election_seats_1951.json"
REPORT = ROOT / "docs" / "first_ge_seats_1951_parse_report.json"


class TestTheAnchorsCheckEachOther(unittest.TestCase):
    """The subtotals are transcribed by hand, so they are checked by arithmetic.

    This is the load-bearing test of the file. Every figure published is
    verified against one of these subtotals, so a subtotal mistyped here would
    silently certify a wrong read. These checks catch that without opening the
    scan.
    """

    def test_every_table_reconciles(self):
        for kind, table in p.TABLES.items():
            problems = p.check_anchors(table["anchors"], table["parts"])
            self.assertEqual(problems, {}, f"{kind}: {problems}")

    def test_the_assembly_parts_add_to_the_printed_grand_total(self):
        seats = p.TABLES["ac"]["anchors"]["seats"]
        self.assertEqual(seats["A"] + seats["B"] + seats["C"], 3283)

    def test_the_reserved_seats_add_to_the_printed_grand_total(self):
        sc = p.TABLES["ac"]["anchors"]["seats_reserved_sc"]
        self.assertEqual(sc["A"] + sc["B"] + sc["C"], 477)

    def test_the_constituencies_account_for_the_seats(self):
        """2,124 single and 578 double leave exactly one triple of 3,283."""
        anchors = p.TABLES["ac"]["anchors"]
        single = anchors["constituencies_single"]["grand"]
        double = anchors["constituencies_double"]["grand"]
        seats = anchors["seats"]["grand"]
        self.assertEqual(seats - single - 2 * double, 3)

    def test_a_mistyped_subtotal_is_caught(self):
        broken = {"seats": {"A": 2294, "B": 761, "C": 229, "grand": 3283}}
        problems = p.check_anchors(broken, p.TABLES["ac"]["parts"])
        self.assertIn("seats", problems)

    def test_every_anchor_records_what_the_page_prints(self):
        for kind, table in p.TABLES.items():
            for column, record in table["anchors"].items():
                self.assertIn("printed_as", record, f"{kind} {column}")
                self.assertTrue(record["printed_as"], f"{kind} {column}")


class TestTheNamesCannotBeConfused(unittest.TestCase):
    def test_no_two_states_are_within_the_slack_of_each_other(self):
        """The guarantee behind allowing two letters of OCR damage.

        Without this, a tolerance loose enough to read "Asdam" as Assam could
        also read one state as a different one, and the figures would go to
        the wrong row while every sum still came out right.
        """
        names = {name for table in p.TABLES.values()
                 for states in table["parts"].values() for name in states}
        ordered = sorted(names)
        for i, left in enumerate(ordered):
            for right in ordered[i + 1:]:
                gap = p.distance(p.normalise(left), p.normalise(right))
                self.assertGreater(
                    gap, p.NAME_SLACK,
                    f"{left} and {right} are {gap} edits apart")

    def test_the_damaged_lines_on_these_pages_still_read(self):
        """Real lines from the two scans, with their real damage."""
        for line, name in (
            ("I.  Asdam  .", "ASSAM"),
            ("S-  Madras.", "MADRAS"),
            ("q.  West  Bengal  .", "WEST BENGAL"),
            ("*0.  Hyderabad  .", "HYDERABAD"),
            ("17.  Aimer  .", "AJMER"),
            ("13.  P.E.P.S.U.", "PEPSU"),
            ("16.  Travancorc-Cochin", "TRAVANCORE-COCHIN"),
            ("■».2.  Vindhya  Pradesh", "VINDHYA PRADESH"),
        ):
            self.assertTrue(p.looks_like(line, name), f"{line!r} -> {name}")

    def test_a_different_state_is_not_accepted(self):
        self.assertFalse(p.looks_like("4.  Madhya  Pradesh", "MADHYA BHARAT"))
        self.assertFalse(p.looks_like("2.  Bihar", "BOMBAY"))

    def test_a_total_line_is_not_a_state(self):
        for line in ("TOTAL  FOR  PART  'A'", "PART  'B'  STATES",
                     "«OTAL  FOR  PART", "GRAND  TOTAL  FOR  ALL"):
            self.assertTrue(
                all(not p.looks_like(line, name)
                    for table in p.TABLES.values()
                    for states in table["parts"].values()
                    for name in states), line)


class TestAFigureIsAFigure(unittest.TestCase):
    def test_the_digits_this_scan_damages(self):
        self.assertEqual(p.figure("2,294"), 2294)
        self.assertEqual(p.figure("3.283"), 3283)
        self.assertEqual(p.figure("I"), 1)
        self.assertEqual(p.figure("iO"), 10)

    def test_an_empty_cell_is_nought_not_missing(self):
        self.assertEqual(p.figure("•   •   •"), 0)
        self.assertEqual(p.figure("..."), 0)

    def test_a_single_mark_is_dirt_and_not_a_cell(self):
        """One mark is not an empty cell, and reading it as nought was a bug.

        A single stray glyph sits between a state's name and its figure on the
        House of the People page. Read as nought it took the figure's place
        and the whole Part A column came out as noughts.
        """
        for mark in ("•", "*", "a", "-", "—"):
            self.assertIsNone(p.figure(mark), mark)

    def test_words_are_not_figures(self):
        for token in ("Single", "Double", "Scheduled", "Castes", "STATES"):
            self.assertIsNone(p.figure(token))


class TestTheWindowSearch(unittest.TestCase):
    def test_a_run_adding_to_the_subtotal_is_found(self):
        figures = [p.Figure(i, v) for i, v in enumerate([9, 1, 2, 3, 4])]
        self.assertEqual(p.find_window(figures, 4, 10, -1),
                         ([1, 2, 3, 4], 4))

    def test_a_run_containing_the_subtotal_is_refused(self):
        """The subtotal printed at the column's foot is not a state's figure."""
        figures = [p.Figure(i, v) for i, v in enumerate([10, 0, 0, 0])]
        self.assertIsNone(p.find_window(figures, 4, 10, -1))

    def test_a_run_before_the_last_one_taken_is_not_reused(self):
        figures = [p.Figure(i, v) for i, v in enumerate([5, 5, 5, 5])]
        first = p.find_window(figures, 2, 10, -1)
        self.assertEqual(first, ([5, 5], 1))
        second = p.find_window(figures, 2, 10, first[1])
        self.assertEqual(second, ([5, 5], 3))

    def test_the_ceiling_rejects_the_impossible_run(self):
        """The real false positive from the Legislative Assemblies page.

        [1, 27, 136, 48, 4, 243, 66] adds to Part B's printed 525 and comes
        first in reading order, but it would give Saurashtra 243 single-member
        constituencies out of 60 seats. The column actually printed is
        [109, 59, 61, 40, 120, 50, 86], which also adds to 525.
        """
        wrong = [1, 27, 136, 48, 4, 243, 66]
        right = [109, 59, 61, 40, 120, 50, 86]
        seats = [175, 99, 99, 60, 160, 60, 108]
        self.assertEqual(sum(wrong), 525)
        self.assertEqual(sum(right), 525)
        figures = [p.Figure(i, v) for i, v in enumerate(wrong + right)]
        self.assertEqual(p.find_window(figures, 7, 525, -1)[0], wrong)
        self.assertEqual(
            p.find_window(figures, 7, 525, -1, seats)[0], right)


class TestTheRegisterSaysNothingItCannotCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.register = json.loads(REGISTER.read_text(encoding="utf-8"))
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_every_published_part_adds_to_its_printed_subtotal(self):
        for kind, table in self.report["tables"].items():
            for column, parts in table["columns"].items():
                for part, record in parts.items():
                    if "figures" not in record:
                        self.assertIn("withheld", record)
                        continue
                    self.assertEqual(sum(record["figures"]),
                                     record["subtotal"],
                                     f"{kind} {column} Part {part}")

    def test_every_published_part_has_one_figure_per_state(self):
        for kind, table in self.report["tables"].items():
            for column, parts in table["columns"].items():
                for part, record in parts.items():
                    if "figures" not in record:
                        continue
                    self.assertEqual(len(record["figures"]),
                                     len(p.TABLES[kind]["parts"][part]),
                                     f"{kind} {column} Part {part}")

    def test_no_state_reserves_or_divides_more_than_its_seats(self):
        for row in self.register["rows"]:
            seats = row["seats"]
            if seats is None:
                continue
            for column in ("seats_reserved_sc", "seats_reserved_st",
                           "constituencies_single", "constituencies_double",
                           "constituencies_triple"):
                value = row[column]
                if value is not None:
                    self.assertLessEqual(value, seats,
                                         f"{row['state_name']} {column}")

    def test_the_house_of_the_people_withholds_what_the_scan_destroyed(self):
        """Parts B and C of Table 1 must stay unpublished.

        Hyderabad's 25 prints as 'i "5' and the Part C rows carry no figures
        at all in reading order. If a later change starts publishing them, it
        is inventing them.
        """
        parts = self.report["tables"]["pc"]["columns"]["seats"]
        self.assertIn("figures", parts["A"])
        for part in ("B", "C"):
            self.assertNotIn("figures", parts[part])
            self.assertIn("withheld", parts[part])

    def test_a_withheld_figure_is_null_and_never_nought(self):
        for row in self.register["rows"]:
            if row["house"] == "House of the People":
                self.assertIsNone(row["seats_reserved_sc"])


class TestTheFiguresAreTheHistoricalOnes(unittest.TestCase):
    """Spot checks against the record, independent of how they were read."""

    @classmethod
    def setUpClass(cls):
        cls.rows = json.loads(REGISTER.read_text(encoding="utf-8"))["rows"]

    def seats(self, house: str, state: str):
        for row in self.rows:
            if row["house"] == house and row["state_name"] == state:
                return row["seats"]
        return None

    def test_the_assemblies(self):
        for state, seats in (("Uttar Pradesh", 430), ("Madras", 375),
                             ("Bihar", 330), ("Bombay", 315),
                             ("Orissa", 140), ("Hyderabad", 175),
                             ("Delhi", 48)):
            self.assertEqual(self.seats("Legislative Assembly", state), seats)

    def test_the_house_of_the_people(self):
        for state, seats in (("Uttar Pradesh", 86), ("Madras", 75),
                             ("Bihar", 55), ("Assam", 12)):
            self.assertEqual(self.seats("House of the People", state), seats)

    def test_it_agrees_with_the_1953_determination_where_they_overlap(self):
        """Two documents, read by two different readers, on the same figures.

        Orissa's 140 and Uttar Pradesh's 430 assembly seats were read earlier
        from the Delimitation Commission's Final Order of 1953-55 by an
        entirely separate pipeline. That they agree here is the strongest
        check either read has, because nothing is shared between them but the
        history.
        """
        self.assertEqual(self.seats("Legislative Assembly", "Orissa"), 140)
        self.assertEqual(
            self.seats("Legislative Assembly", "Uttar Pradesh"), 430)

    def test_every_assembly_state_has_its_seats(self):
        """All 22 of them, which is what makes this usable as a referee."""
        got = {row["state_name"] for row in self.rows
               if row["house"] == "Legislative Assembly"
               and row["seats"] is not None}
        self.assertEqual(len(got), 22)

    def test_the_states_without_an_assembly_are_absent_not_nought(self):
        """Bilaspur, Kutch, Manipur and Tripura returned electoral colleges.

        They had no Legislative Assembly in 1951, so a row giving them nought
        assembly seats would be a different and false claim.
        """
        names = {row["state_name"] for row in self.rows
                 if row["house"] == "Legislative Assembly"}
        for absent in ("Bilaspur", "Kutch", "Manipur", "Tripura"):
            self.assertNotIn(absent, names)


class TestTheRegisterSaysWhatItIsNot(unittest.TestCase):
    """The source is a substitute for the Act's schedule and must say so."""

    @classmethod
    def setUpClass(cls):
        cls.register = json.loads(REGISTER.read_text(encoding="utf-8"))

    def test_it_does_not_claim_to_be_the_act(self):
        text = self.register["what_this_is_not"].lower()
        self.assertIn("representation of the people act, 1950", text)
        self.assertIn("as substituted", text)

    def test_it_records_that_these_are_the_figures_at_the_election(self):
        self.assertIn("at the election",
                      self.register["what_this_is_not"].lower())

    def test_it_keeps_seats_and_constituencies_apart(self):
        text = self.register["seats_are_not_constituencies"].lower()
        self.assertIn("1961", text)
        self.assertIn("never added together", text)

    def test_it_distinguishes_a_null_from_a_nought(self):
        self.assertIn("nothing is claimed",
                      self.register["a_null_is_not_a_nought"].lower())


if __name__ == "__main__":
    unittest.main()
