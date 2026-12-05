"""Tests for the 1951 Order survey.

This pipeline publishes a refusal, so most of these tests exist to stop the
refusal being quietly reversed. If a later change starts publishing rows, it
has to break a test that says why it should not, and the test says what would
have to be true instead.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipelines"))

import parse_dpaco_1951 as P  # noqa: E402

REPORT = ROOT / "docs" / "dpaco_1951_parse_report.json"
AC = ROOT / "schema" / "v0" / "ac_1951_order_register.json"
PC = ROOT / "schema" / "v0" / "pc_1951_order_register.json"


class TestTheOpeningSentence(unittest.TestCase):
    """The sentence that identifies an order, with the damage this scan does."""

    def match(self, text: str) -> str | None:
        found = P.ORDER_OPENING.search(text)
        return found.group(1).strip() if found else None

    def test_the_undamaged_sentence(self):
        self.assertEqual(
            self.match("The constituencies into which the State of Assam "
                       "shall be divided for the purpose of elections"),
            "Assam")

    def test_divided_spelt_aivided(self):
        """Bombay's order, which was lost entirely until this was allowed."""
        self.assertEqual(
            self.match("the constituencies into which the State of Bombay "
                       "shall be\naivided for the purpose of elections"),
            "Bombay")

    def test_shall_split_into_two_words(self):
        """Vindhya Pradesh's order prints "sh all be divided"."""
        self.assertEqual(
            self.match("the State of Vindhya Pradesh\nsh all be divided for "
                       "the purpose"),
            "Vindhya Pradesh")

    def test_a_sentence_that_is_not_an_opening_is_not_matched(self):
        self.assertIsNone(self.match(
            "such of the patwari circles of the State of Bombay as are "
            "specified in item (22) of the Appendix"))


class TestTheTableHeadings(unittest.TestCase):
    def letters(self, text: str) -> list[str | None]:
        out = []
        for match in P.TABLE_HEAD.finditer(text):
            lettered, house = match.group(1), match.group(2)
            out.append(lettered.upper() if lettered
                       else P.LETTER_OF_HOUSE.get((house or "").upper()))
        return out

    def test_the_lettered_headings(self):
        self.assertEqual(
            self.letters("TABLE A.—PARLIAMENTARY CONSTITUENCIES."), ["A"])
        self.assertEqual(
            self.letters("TABLE B.—ASSEMBLY CONSTITUENCIES."), ["B"])

    def test_the_damaged_headings_this_scan_prints(self):
        self.assertEqual(self.letters("TABLE B.—ASSEMBLY CONSTITUEKCIES"),
                         ["B"])
        self.assertEqual(self.letters("TABLE A.-PARLIAMENTARY C0NSTITUENCIES"),
                         ["A"])

    def test_an_unlettered_assembly_heading(self):
        """Himachal Pradesh's, which has no letter because it has no Table A."""
        self.assertEqual(self.letters("TABLE\nASSEMBLY CONSTITUENCIES"), ["B"])

    def test_a_bare_table_word_names_no_house(self):
        """The Part C tables, which the column headings have to find instead."""
        self.assertEqual(self.letters("TABLE\nName of Constituency"), [])

    def test_the_column_headings_are_found_through_the_damage(self):
        for text in ("Name of Constituency", "Name .of Constituency",
                     "‘Name of Constituency", "Name of C0nstituency"):
            self.assertTrue(P.NAME_HEAD.search(text), text)
        for text in ("Extent of Constituency", "Extent of C0nstituency"):
            self.assertTrue(P.EXTENT_HEAD.search(text), text)

    def test_the_column_headings_do_not_match_prose(self):
        self.assertIsNone(P.NAME_HEAD.search(
            "the name of the constituency shall be as shown"))


class TestTheStateNames(unittest.TestCase):
    def test_the_names_this_volume_uses(self):
        self.assertEqual(P.canonical("Assam"), "ASSAM")
        self.assertEqual(P.canonical("Patiala and East Punjab States Union"),
                         "PEPSU")
        self.assertEqual(P.canonical("Travancore—Cochin"),
                         "TRAVANCORE-COCHIN")

    def test_a_name_that_is_no_state_is_not_snapped_to_one(self):
        """The bug this test exists for.

        canonical once returned the nearest known name whatever the distance,
        so any sentence matching the opening pattern was filed as some state -
        and because the first match for a state wins, a spurious one would
        consume that state's name and hide its real order.
        """
        self.assertEqual(P.canonical("Fisheries and Ports"), "FISHERIES AND PORTS")
        self.assertEqual(P.canonical("Zanzibar"), "ZANZIBAR")

    def test_no_two_known_names_are_within_the_slack_of_each_other(self):
        names = (list(P.CODES) + list(P.ALIASES.values())
                 + ["HYDERABAD", "MADHYA BHARAT", "SAURASHTRA", "AJMER",
                    "BHOPAL", "BILASPUR", "COORG", "KUTCH",
                    "VINDHYA PRADESH"])
        ordered = sorted(set(names))
        for index, left in enumerate(ordered):
            for right in ordered[index + 1:]:
                gap = P._distance(P.normalise(left), P.normalise(right))
                self.assertGreater(gap, P.NAME_SLACK,
                                   f"{left} and {right} are {gap} apart")


class TestTheSurvey(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_the_orders_are_found(self):
        """Twenty-five states, which is the whole Union before 1956.

        The earlier note in sources.yaml said this volume held sixteen. It
        holds the nine Part A states, the seven Part B states and the nine
        Part C states that were given an order - Bilaspur was not, having no
        Legislative Assembly.
        """
        self.assertEqual(len(self.report["orders"]), 25)

    def test_the_orders_stop_where_the_amendments_begin(self):
        self.assertEqual(
            self.report["amendments_and_council_orders_from_page"], 541)

    def test_each_order_runs_in_page_order_and_does_not_overlap(self):
        last = -1
        for order in self.report["orders"]:
            self.assertGreater(order["first_page"], last, order["state_name"])
            self.assertGreaterEqual(order["last_page"], order["first_page"])
            last = order["last_page"]

    def test_a_table_is_inside_its_own_order(self):
        for order in self.report["orders"]:
            for name, table in order["tables"].items():
                self.assertGreaterEqual(table["first_page"],
                                        order["first_page"],
                                        f"{order['state_name']} {name}")
                self.assertLessEqual(table["last_page"], order["last_page"],
                                     f"{order['state_name']} {name}")

    def test_table_a_and_table_b_do_not_overlap(self):
        for order in self.report["orders"]:
            a = order["tables"].get("TABLE A")
            b = order["tables"].get("TABLE B")
            if a and b:
                self.assertLess(a["last_page"], b["first_page"],
                                order["state_name"])

    def test_the_part_c_orders_cover_the_assembly_only(self):
        """And so are not missing a Table A.

        The Part C states were delimited under section 4(2) of the Government
        of Part C States Act, 1951 rather than sections 6 and 9 of the
        Representation of the People Act, 1950, and were given an assembly
        order alone. Their having no Table A is constitutional history, not a
        page this parse could not find.
        """
        for state in ("Ajmer", "Bhopal", "Coorg", "Delhi",
                      "Himachal Pradesh", "Vindhya Pradesh"):
            order = next(o for o in self.report["orders"]
                         if o["state_name"] == state)
            self.assertEqual(order["houses_the_order_covers"], "ASSEMBLY",
                             state)
            self.assertNotIn("A", order["tables_not_found"], state)
            self.assertIn("TABLE B", order["tables"], state)

    def test_the_part_a_orders_cover_both_houses(self):
        for state in ("Assam", "Bihar", "Bombay", "Madras", "Orissa",
                      "Punjab", "Uttar Pradesh", "West Bengal"):
            order = next(o for o in self.report["orders"]
                         if o["state_name"] == state)
            self.assertIn("ASSEMBLY", order["houses_the_order_covers"], state)
            self.assertIn("TABLE A", order["tables"], state)
            self.assertIn("TABLE B", order["tables"], state)


class TestTheRefusalStands(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_nothing_is_published(self):
        self.assertEqual(self.report["published"], {"pc": 0, "ac": 0})
        for path in (AC, PC):
            register = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(register["rows"], [])

    def test_every_table_is_withheld_with_a_reason(self):
        for order in self.report["orders"]:
            for name, table in order["tables"].items():
                verdict = table["verdict"]
                self.assertFalse(verdict["published"],
                                 f"{order['state_name']} {name}")
                self.assertTrue(verdict["reasons"],
                                f"{order['state_name']} {name}")

    def test_matching_the_seat_total_is_not_enough_to_publish(self):
        """Ajmer, which is the interesting case and the reason the gate is two-part.

        Ajmer's assembly table reads 30 seats against the 30 the state is
        known to have had - exactly right, on three pages where the scan kept
        column 3 on all three. It is still withheld, because 67 rows carry
        name-column text against 30 seats, so there is no way to cut those
        pages into constituencies. A total is not a register.

        It also shows the refusal is about the scan and not the method: where
        the column survives, the arithmetic closes.
        """
        matched = self.report[
            "tables_whose_seats_match_but_whose_entries_cannot_be_bounded"]
        self.assertIn("Ajmer TABLE B", matched)
        for order in self.report["orders"]:
            for name, table in order["tables"].items():
                if f"{order['state_name']} {name}" in matched:
                    self.assertFalse(table["verdict"]["published"])
                    self.assertTrue(
                        any("rows carry name-column text" in reason
                            for reason in table["verdict"]["reasons"]),
                        f"{order['state_name']} {name}")

    def test_most_tables_do_not_even_read_their_seat_total(self):
        matched = set(self.report[
            "tables_whose_seats_match_but_whose_entries_cannot_be_bounded"])
        checkable = [f"{order['state_name']} {name}"
                     for order in self.report["orders"]
                     for name, table in order["tables"].items()
                     if table["verdict"].get("seats_expected") is not None]
        self.assertGreater(len(checkable), 20)
        self.assertLess(len(matched) / len(checkable), 0.2)

    def test_the_council_of_states_orders_are_recognised_as_such(self):
        """Kutch, Manipur and Tripura, which had no Legislative Assembly.

        Their 1951 orders are Delimitation of Council of States
        Constituencies Orders, made under section 27C of the Representation of
        the People Act, 1950 - a third house. They have neither a Table A nor
        a Table B, and reporting them as missing both was this survey reading
        its own gap as the document's.
        """
        for state in ("Kutch", "Manipur", "Tripura"):
            order = next(o for o in self.report["orders"]
                         if o["state_name"] == state)
            self.assertEqual(order["houses_the_order_covers"],
                             "COUNCIL OF STATES", state)
            self.assertEqual(order["tables_not_found"], [], state)
            self.assertEqual(order["tables"], {}, state)

    def test_the_scan_loses_much_of_the_count_column(self):
        """The cause, measured the way that actually bears on a parse.

        Just over half the table pages - 260 of 489 - carry at least one count
        token, so it is not true that most pages lose the column outright.
        What matters is how much of it survives, and the answer is about three
        fifths: 2,254 seats read against the 3,657 the checkable tables are
        known to hold. Two tables of thirty-one come within five per cent, and
        the median table reads 58 per cent of its seats. A column present on a
        page but missing two rows in five is no more usable than an absent
        one, because there is no way to tell which rows lost theirs.
        """
        measured = carrying = read = expected = 0
        close = 0
        for order in self.report["orders"]:
            for table in order["tables"].values():
                measured += table["pages_measured"]
                carrying += table["pages_carrying_any_count_token"]
                want = table["verdict"].get("seats_expected")
                if want:
                    read += table["seats_read"]
                    expected += want
                    if 0.95 <= table["seats_read"] / want <= 1.05:
                        close += 1
        self.assertGreater(measured, 400)
        self.assertGreater(expected, 3000)
        self.assertLess(read / expected, 0.75)
        self.assertLessEqual(close, 4)

    def test_rows_cannot_stand_in_for_constituencies(self):
        """Name-column rows far exceed the seats, so they are not entries."""
        worse = 0
        for order in self.report["orders"]:
            for table in order["tables"].values():
                expected = table["verdict"].get("seats_expected")
                if expected and table["rows_carrying_name_column_text"] > expected:
                    worse += 1
        self.assertGreater(worse, 5)

    def test_the_registers_say_what_would_unblock_them(self):
        for path in (AC, PC):
            register = json.loads(path.read_text(encoding="utf-8"))
            text = register["what_would_unblock_this"].lower()
            self.assertIn("not a referee", text)
            self.assertIn("scan", text)

    def test_the_registers_do_not_blame_the_missing_referee(self):
        """Because the referee exists now and is not the problem."""
        for path in (AC, PC):
            register = json.loads(path.read_text(encoding="utf-8"))
            self.assertIn("first_general_election_seats_1951.json",
                          register["coverage"])


if __name__ == "__main__":
    unittest.main()
