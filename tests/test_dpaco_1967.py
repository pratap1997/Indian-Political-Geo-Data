"""Tests for the 1967 delimitation orders parse.

The 1967 volume is a bound compilation of gazette issues, and almost everything
that can go wrong with it goes wrong at a boundary: which pages are one order,
which state an order is for, where a table starts, and where the appendix takes
over and starts inventing seats. Those are the judgements pinned here, each one
against the page in the volume that forced it.

Two kinds of claim are guarded especially hard, because both were wrong in an
earlier draft of this work and the register went out saying something untrue.

The first is completeness. Passing the integrity bars means the rows that were
read are coherent, not that none are missing, and not one of the fifteen
published assembly parts is whole. The register has to say so per state.

The second is absence. Where no heading for a table was recognised, nothing was
read from it, and that is ALL that can be claimed: Delhi genuinely has no
assembly table and Kerala genuinely does, and nothing in the text tells them
apart. A test here fails if the code ever starts asserting that an order
contains no such table.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import yaml

from pipelines.delimitation_common import (
    ENTRY_DOTLESS,
    LEADER_ONLY,
    _entry_opening,
    split_entries,
    widest_gap,
)
from pipelines.parse_dpaco_1967 import (
    AMENDS_STATE,
    APPENDIX_LINE,
    COLUMN_ENTRY,
    COLUMN_LAYOUT_GAP,
    DETERMINES,
    HYPHEN_BREAK,
    MAX_CONTRADICTION_SHARE,
    MAX_REPAIRED_SHARE,
    MIN_PARTITION_AGREEMENT,
    gate,
    partition_check,
    resolve_code,
    section_heads,
)

ROOT = Path(__file__).resolve().parent.parent
AC = ROOT / "schema" / "v0" / "ac_1967_order_register.json"
PC = ROOT / "schema" / "v0" / "pc_1967_order_register.json"
REPORT = ROOT / "docs" / "dpaco_1967_parse_report.json"
SOURCES = ROOT / "sources" / "in" / "sources.yaml"


def load(path: Path) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def dehyphenate(text: str) -> str:
    previous = None
    while previous != text:
        previous = text
        text = HYPHEN_BREAK.sub(r"\1\2", text)
    return text


class TestDeHyphenation(unittest.TestCase):
    """The gazette breaks words at line ends constantly, names included."""

    def test_a_name_broken_across_lines_is_rejoined(self) -> None:
        self.assertEqual(dehyphenate("Srika-\nkulam"), "Srikakulam")
        self.assertEqual(dehyphenate("Harischand-\nrapuram"), "Harischandrapuram")

    def test_prose_broken_across_lines_is_rejoined(self) -> None:
        """Why the determining clause is found at all: it is hyphenated in
        half the orders, and Uttar Pradesh's publication sentence reads
        'in respct of' besides."""
        self.assertIn("delimitation", dehyphenate("delimita-\ntion of"))

    def test_a_genuine_hyphenated_name_survives(self) -> None:
        """Requiring lower case after the break is what protects these. A
        hyphen before a capital is part of the name."""
        self.assertEqual(dehyphenate("Neravy-\nGrand Aldee"),
                         "Neravy-\nGrand Aldee")
        self.assertEqual(dehyphenate("Jammu-\nKashmir"), "Jammu-\nKashmir")

    def test_it_runs_to_a_fixed_point(self) -> None:
        """Two breaks in one word happen, and one pass leaves the second."""
        self.assertEqual(dehyphenate("Visa-\nva-\ndar"), "Visavadar")


class TestOrderBoundaries(unittest.TestCase):
    def test_the_determining_clause_names_the_state(self) -> None:
        clause = ("(1) The territorial constituencies into which the State of "
                  "Andhra Pradesh shall be divided for the purpose of elections")
        m = DETERMINES.search(clause)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1).strip(), "Andhra Pradesh")

    def test_it_reads_a_union_territory_too(self) -> None:
        clause = ("The territorial constituencies into which the Union "
                  "Territory of Himachal Pradesh shall be divided")
        m = DETERMINES.search(clause)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1).strip(), "Himachal Pradesh")

    def test_an_amending_order_names_the_state_it_amends(self) -> None:
        """Amendments carry no determining clause, which is how they are told
        from a main order; this is how they are still attributed."""
        m = AMENDS_STATE.search(
            "we make the following amendments in the said Order in respect of "
            "the State of Bihar, namely:")
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1).strip(), "Bihar")

    def test_madras_and_mysore_resolve_to_their_modern_codes(self) -> None:
        for name, code in (("Madras", "TN"), ("Mysore", "KA")):
            with self.subTest(name=name):
                resolved, note = resolve_code(name)
                self.assertEqual(resolved, code)
                self.assertIn("renamed", note)

    def test_goa_daman_and_diu_is_carried_as_a_documented_composite(self) -> None:
        code, note = resolve_code("Goa, Daman and Diu")
        self.assertEqual(code, "GDD")
        self.assertIn("composite", note)

    def test_an_unknown_name_is_not_guessed_at(self) -> None:
        code, note = resolve_code("Pondicherrv")
        self.assertIsNone(code)
        self.assertIn("Pondicherrv", note)


class TestTableHeadings(unittest.TestCase):
    """"TABLE A" is not the marker; the heading under it is.

    The letter prints nine ways across the volume and sometimes not at all,
    while PARLIAMENTARY CONSTITUENCIES and ASSEMBLY CONSTITUENCIES also say
    which table they open.
    """

    def test_a_heading_on_one_line_is_found(self) -> None:
        self.assertEqual(section_heads(["TABLE A", "PARLIAMENTARY CONSTITUENCIES"]),
                         {1: "pc"})

    def test_a_heading_split_across_two_lines_is_found(self) -> None:
        heads = section_heads(["PARLIAMENTARY", "CONSTITUENCIES", "1. Srikakulam.—x"])
        self.assertEqual(heads[0], "pc")
        self.assertEqual(heads[1], "", "the heading's second line is not an entry")

    def test_the_letter_need_not_survive(self) -> None:
        self.assertEqual(section_heads(["TABLE.", "ASSEMBLY CONSTITUENCIES"]),
                         {1: "ac"})

    def test_a_heading_welded_to_the_table_label_is_found(self) -> None:
        self.assertEqual(
            section_heads(["TABLE B—ASSEMBLY CONSTITUENCIES"]), {0: "ac"})

    def test_the_determining_clause_is_not_mistaken_for_a_heading(self) -> None:
        """It names both tables in lower case, several lines before either
        arrives. Excluding lower case is the whole guard."""
        self.assertEqual(section_heads([
            "the delimitation of parliamentary and assembly constituencies in",
            "the State of Andhra Pradesh were published on the 25th February,",
        ]), {})


class TestTheAppendixBoundary(unittest.TestCase):
    """The single largest source of phantom seats in this volume."""

    def test_an_appendix_heading_ends_the_reading(self) -> None:
        for line in ("APPENDIX", "ANNEXURE", "APPENDIX.", "APPENDIX I"):
            with self.subTest(line=line):
                self.assertIsNotNone(APPENDIX_LINE.match(line))

    def test_an_inline_reference_to_the_appendix_does_not(self) -> None:
        """These appear in almost every extent in the volume, and the OCR wraps
        them onto a line of their own often enough that a case-blind test ends
        a state's part after its first seat."""
        for line in ("of the Appendix, in Walajapet taluk.",
                     "excluding the panchayats specified in item (8) of the",
                     "Appendix], in Arkonam taluk.",
                     "specified in item (3) of the Appendix."):
            with self.subTest(line=line):
                self.assertIsNone(APPENDIX_LINE.match(line))


class TestTheTwoSerialForms(unittest.TestCase):
    """Madras prints "28 ARKONAM.—" and Andhra Pradesh "28. Arkonam.—"."""

    def test_a_dotless_serial_is_read_when_asked_for(self) -> None:
        line = "28 ARKONAM.—Arkonam municipality, Arkonam union"
        self.assertIsNone(_entry_opening(line, "ac"))
        opening = _entry_opening(line, "ac", dotless_serials=True)
        self.assertIsNotNone(opening)
        self.assertEqual(opening[0], 28)

    def test_the_em_dash_is_required(self) -> None:
        """The guard that keeps it off extent prose, which is full of bare
        numbers followed by capitalised names."""
        for line in ("58, 71 to 74 and 76 in Jatara RIC",
                     "4 Shikarpur, 5 Sikta and 6 Lauria",
                     "1 Sagolmang Circles No. 1, 4 and 6"):
            with self.subTest(line=line):
                self.assertIsNone(ENTRY_DOTLESS.match(line))

    def test_the_dotted_form_still_reads_without_the_flag(self) -> None:
        opening = _entry_opening("28. Arkonam.—Arkonam municipality", "ac")
        self.assertIsNotNone(opening)
        self.assertEqual(opening[0], 28)

    def test_a_heading_word_is_never_a_seat_name(self) -> None:
        self.assertIsNone(_entry_opening(
            "3 DISTRICT.—something", "ac", dotless_serials=True))

    def test_both_readings_agree_on_an_order_that_dots_its_serials(self) -> None:
        lines = ["1. Ichapuram.—Ichapuram taluk.",
                 "2. Sompeta.—Sompeta taluk."]
        plain, _ = split_entries(lines, "ac")
        dotless, _ = split_entries(lines, "ac", dotless_serials=True)
        self.assertEqual([e["serial"] for e in plain], [1, 2])
        self.assertEqual([e["serial"] for e in dotless], [1, 2])


class TestThePartitionCrossCheck(unittest.TestCase):
    """Table A cites assembly seat numbers, so each table tests the other.

    The point of these tests is that the three kinds of mismatch are NOT
    interchangeable, because an earlier version reported them as one number and
    that number said nothing.
    """

    @staticmethod
    def pc(*groups: list[int]) -> list[dict]:
        return [{"assembly_constituencies": g} for g in groups]

    @staticmethod
    def ac(highest: int, missing: tuple[int, ...] = ()) -> list[dict]:
        return [{"seat_no": n} for n in range(1, highest + 1)
                if n not in missing]

    def test_a_clean_partition_agrees_exactly(self) -> None:
        check = partition_check(self.pc([1, 2], [3, 4]), self.ac(4))
        self.assertEqual(check["agreement"], 1.0)
        self.assertEqual(check["claimed_by_none"], [])
        self.assertEqual(check["beyond_the_highest_serial"], [])

    def test_a_seat_no_extent_cites_is_a_reference_table_a_lost(self) -> None:
        check = partition_check(self.pc([1, 2]), self.ac(4))
        self.assertEqual(check["claimed_by_none"], [3, 4])
        self.assertEqual(check["confirms_a_seat_table_b_lost"], [])

    def test_a_number_table_b_lost_is_confirmed_by_table_a(self) -> None:
        """The useful case. Andhra Pradesh's Table B loses the entry numbered
        97; Table A, forty pages away, says seat 97 exists."""
        check = partition_check(self.pc([1, 2, 3, 4]), self.ac(4, missing=(3,)))
        self.assertEqual(check["confirms_a_seat_table_b_lost"], [3])
        self.assertEqual(check["beyond_the_highest_serial"], [])

    def test_a_citation_above_the_highest_serial_is_a_contradiction(self) -> None:
        """The only mismatch here that means the numbering is wrong rather
        than that something was lost."""
        check = partition_check(self.pc([1, 2, 300]), self.ac(2))
        self.assertEqual(check["beyond_the_highest_serial"], [300])
        self.assertEqual(check["confirms_a_seat_table_b_lost"], [])

    def test_a_seat_claimed_twice_is_reported(self) -> None:
        check = partition_check(self.pc([1, 2], [2, 3]), self.ac(3))
        self.assertEqual(check["claimed_by_two_or_more"], [2])

    def test_it_says_nothing_when_a_table_is_empty(self) -> None:
        self.assertIsNone(partition_check(self.pc([1, 2]), [])["agreement"])


class TestTheGate(unittest.TestCase):
    def test_the_bars_stay_strict(self) -> None:
        self.assertLessEqual(MAX_REPAIRED_SHARE, 0.30)
        self.assertGreaterEqual(MIN_PARTITION_AGREEMENT, 0.50)
        self.assertLessEqual(MAX_CONTRADICTION_SHARE, 0.10)

    def test_phantom_rows_are_refused(self) -> None:
        rows = [{"serial_ocr_repaired": False} for _ in range(10)]
        reasons = gate(rows, {"seats": 10, "highest": 4}, "ac", None)
        self.assertTrue(any("phantom" in r for r in reasons))

    def test_a_part_whose_serials_were_mostly_guessed_is_refused(self) -> None:
        rows = [{"serial_ocr_repaired": True} for _ in range(10)]
        reasons = gate(rows, {"seats": 10, "highest": 10}, "ac", None)
        self.assertTrue(any("inferred from document order" in r for r in reasons))

    def test_tables_that_disagree_badly_are_refused(self) -> None:
        rows = [{"serial_ocr_repaired": False} for _ in range(10)]
        partition = {"agreement": 0.43, "assembly_seats_read": 10,
                     "beyond_the_highest_serial": []}
        reasons = gate(rows, {"seats": 10, "highest": 10}, "pc", partition)
        self.assertTrue(any("one of the two tables was misread" in r
                            for r in reasons))

    def test_contradictory_numbering_is_refused(self) -> None:
        rows = [{"serial_ocr_repaired": False} for _ in range(10)]
        partition = {"agreement": 0.95, "assembly_seats_read": 10,
                     "beyond_the_highest_serial": [300, 301]}
        reasons = gate(rows, {"seats": 10, "highest": 10}, "pc", partition)
        self.assertTrue(any("contradict each other" in r for r in reasons))

    def test_an_incomplete_but_coherent_part_is_not_refused(self) -> None:
        """Assam accounts for 84% of its assembly seats. Withholding it would
        hide a sound seat list to hide a known gap in its extents."""
        rows = [{"serial_ocr_repaired": False} for _ in range(10)]
        partition = {"agreement": 0.84, "assembly_seats_read": 10,
                     "beyond_the_highest_serial": []}
        self.assertEqual(gate(rows, {"seats": 10, "highest": 10}, "pc",
                              partition), [])

    def test_an_empty_part_is_refused(self) -> None:
        self.assertTrue(gate([], {"seats": 0, "highest": 0}, "ac", None))


class TestTheRegistersDoNotOverclaim(unittest.TestCase):
    def test_coverage_leads_with_being_partial(self) -> None:
        for path in (AC, PC):
            register = load(path)
            if register is None:
                self.skipTest(f"{path.name} not built locally")
            with self.subTest(register=path.name):
                self.assertIn("PARTIAL", register["coverage"])
                self.assertIn("NOT A STATE WITH NO SEATS", register["coverage"])

    def test_a_published_state_declares_how_much_of_it_is_there(self) -> None:
        for path in (AC, PC):
            register = load(path)
            if register is None:
                self.skipTest(f"{path.name} not built locally")
            with self.subTest(register=path.name):
                self.assertEqual(set(register["completeness"]),
                                 set(register["register"]))
                for code, entry in register["completeness"].items():
                    self.assertEqual(entry["seats_published"],
                                     len(register["register"][code]), code)
                    if entry["serials_not_recovered"]:
                        self.assertFalse(entry["complete"], code)

    def test_it_warns_that_a_published_state_may_be_partial(self) -> None:
        register = load(AC)
        if register is None:
            self.skipTest("register not built locally")
        self.assertIn("Nor is", register["coverage"])
        self.assertIn("complete one", register["coverage"])

    def test_it_says_the_amendments_are_not_applied(self) -> None:
        """The register holds each order as originally made. A reader who takes
        it for the law at the 1967 election is wrong for any state that had an
        amending order, and most did."""
        for path in (AC, PC):
            register = load(path)
            if register is None:
                self.skipTest(f"{path.name} not built locally")
            with self.subTest(register=path.name):
                note = register["as_originally_made"]
                self.assertIn("AS ORIGINALLY MADE", note)
                self.assertIn("NONE OF THEM IS APPLIED", note)

    def test_the_cross_check_is_published_not_buried(self) -> None:
        register = load(AC)
        if register is None:
            self.skipTest("register not built locally")
        self.assertTrue(register["partition"])
        for code, check in register["partition"].items():
            with self.subTest(state=code):
                self.assertIn("agreement", check)
                self.assertIn("confirms_a_seat_table_b_lost", check)
                self.assertIn("beyond_the_highest_serial", check)

    def test_it_claims_no_geometry(self) -> None:
        register = load(AC)
        if register is None:
            self.skipTest("register not built locally")
        self.assertTrue(register["geometry"].startswith("None"))

    def test_no_published_part_has_phantom_rows(self) -> None:
        report = load(REPORT)
        if report is None:
            self.skipTest("report not built locally")
        for code, parts in report["per_state_checks"].items():
            for kind in ("ac", "pc"):
                check = parts.get(kind, {})
                if not check.get("published"):
                    continue
                with self.subTest(state=code, part=kind):
                    self.assertLessEqual(check["seats"], check["highest"])

    def test_only_parts_that_passed_the_gate_are_published(self) -> None:
        report = load(REPORT)
        ac = load(AC)
        pc = load(PC)
        if report is None or ac is None or pc is None:
            self.skipTest("1967 outputs not built locally")
        for code, parts in report["per_state_checks"].items():
            for kind, register in (("ac", ac), ("pc", pc)):
                check = parts.get(kind, {})
                if "published" not in check:
                    continue
                with self.subTest(state=code, part=kind):
                    self.assertEqual(check["published"],
                                     code in register["register"])

    def test_every_withheld_part_says_why(self) -> None:
        report = load(REPORT)
        if report is None:
            self.skipTest("report not built locally")
        for item in report["summary"]["withheld"]:
            with self.subTest(state=item["state"], part=item["part"]):
                self.assertTrue(item["reasons"])
                self.assertTrue(all(r.strip() for r in item["reasons"]))


class TestAbsenceIsNotClaimed(unittest.TestCase):
    """An unrecognised heading is not a missing table, and must not read as one.

    Delhi's order genuinely has no assembly table. Kerala's genuinely has one,
    set in two columns, whose heading the scan destroyed. Nothing in the text
    distinguishes them, so the code records only that no heading was recognised.
    """

    def test_an_unread_table_is_reported_as_unread_not_as_absent(self) -> None:
        report = load(REPORT)
        if report is None:
            self.skipTest("report not built locally")
        unread = [(code, kind)
                  for code, parts in report["per_state_checks"].items()
                  for kind in ("ac", "pc")
                  if parts.get(kind, {}).get("table_heading_recognised") is False]
        self.assertTrue(unread, "the volume has at least Delhi and Kerala")
        for code, kind in unread:
            with self.subTest(state=code, part=kind):
                note = report["per_state_checks"][code][kind]["note"]
                self.assertIn("cannot be told", note)
                self.assertIn("no heading", note)

    def test_orders_that_delimit_but_were_not_read_are_named(self) -> None:
        """Pondicherry and Jammu and Kashmir each got an order that is in this
        volume and is not in these registers."""
        report = load(REPORT)
        if report is None:
            self.skipTest("report not built locally")
        unread = [o for o in report["orders_not_read"]
                  if o["delimits_constituencies"]]
        self.assertTrue(unread)
        for item in unread:
            with self.subTest(pages=item["pages"]):
                self.assertTrue(item["why"].strip())
                self.assertEqual(len(item["pages"]), 2)
        register = load(AC)
        if register is not None:
            self.assertIn("DO delimit constituencies and were", register["coverage"])

    def test_the_run_that_holds_two_orders_is_recorded_as_a_problem(self) -> None:
        """Pages 524 to 543 hold a Jammu and Kashmir order and the Delhi
        Metropolitan Council's. Only the first is read, and silence about that
        would turn the second into a state with no seats."""
        report = load(REPORT)
        if report is None:
            self.skipTest("report not built locally")
        collisions = [p for p in report["structure_problems"]
                      if "name more than one state" in p["problem"]]
        self.assertTrue(collisions)
        for item in collisions:
            self.assertIn("is NOT read", item["problem"])


class TestTheSourceRecord(unittest.TestCase):
    def entry(self) -> dict:
        data = yaml.safe_load(SOURCES.read_text(encoding="utf-8"))
        for item in data["sources"]:
            if item["source_id"] == "eci-delimitation-orders-1967":
                return item
        self.fail("eci-delimitation-orders-1967 is not in sources.yaml")

    def test_it_is_registered_as_a_public_domain_order(self) -> None:
        entry = self.entry()
        self.assertEqual(entry["licence_category"], "public_domain")
        self.assertEqual(entry["edition"], "1967")
        self.assertEqual(entry["expected_grade"], "C")
        self.assertEqual(len(entry["checksum_sha256"]), 64)

    def test_it_records_that_the_order_numbers_are_unreliable(self) -> None:
        self.assertIn("ORDER NUMBERS CANNOT BE TRUSTED", self.entry()["notes"])

    def test_it_records_the_appendix_trap_with_its_cost(self) -> None:
        notes = self.entry()["notes"]
        self.assertIn("1,249 seats instead of 168", notes)

    def test_it_records_that_the_parse_is_partial(self) -> None:
        notes = self.entry()["notes"]
        self.assertIn("PARSED ONLY IN PART", notes)
        self.assertIn("NOT A STATE WITH NO SEATS", notes)

    def test_it_records_that_the_amendments_are_not_applied(self) -> None:
        self.assertIn("AS ORIGINALLY MADE", self.entry()["notes"])


if __name__ == "__main__":
    unittest.main()


class TestWhichReaderAnOrderGets(unittest.TestCase):
    """Decided by measuring the typesetting, never by scoring the readings.

    This is the test that matters most in this file, because the obvious
    alternative - run both readers and keep whichever finds more seats - was
    tried and is wrong. It picks the column reader for Manipur's parliamentary
    table, where that reader finds eleven seats in a territory that had two,
    and it picks the column reader for Andhra Pradesh's assembly table, where
    it finds 310 seats and has to guess every single serial from position.
    """

    def test_the_threshold_sits_between_the_measured_layouts(self) -> None:
        """Measured over each order's own pages: the table orders come out at
        20.4, 30.1 and 30.8 points, the widest prose order at 17.0."""
        self.assertGreater(COLUMN_LAYOUT_GAP, 17.0)
        self.assertLessEqual(COLUMN_LAYOUT_GAP, 20.4)

    def test_every_order_records_which_reader_read_it(self) -> None:
        register = load(AC)
        if register is None:
            self.skipTest("register not built locally")
        for code, order in register["orders"].items():
            with self.subTest(state=code):
                self.assertIn(order["read_as"], ("prose", "two_column_table"))
                self.assertIsNotNone(order["median_column_gap_points"])

    def test_the_reader_chosen_matches_the_measurement(self) -> None:
        register = load(AC)
        if register is None:
            self.skipTest("register not built locally")
        for code, order in register["orders"].items():
            with self.subTest(state=code):
                measured = order["median_column_gap_points"]
                self.assertEqual(order["read_as"] == "two_column_table",
                                 measured >= COLUMN_LAYOUT_GAP,
                                 f"{code}: read as {order['read_as']} at a "
                                 f"measured gap of {measured}")

    def test_the_table_orders_are_the_ones_expected(self) -> None:
        """Madhya Pradesh, Kerala and Tripura. If this set ever changes, the
        threshold moved and somebody should look at why."""
        register = load(AC)
        if register is None:
            self.skipTest("register not built locally")
        tables = {code for code, order in register["orders"].items()
                  if order["read_as"] == "two_column_table"}
        self.assertEqual(tables, {"MP", "KL", "TR"})


class TestTheColumnReader(unittest.TestCase):
    def test_leader_dots_are_not_words(self) -> None:
        """Madhya Pradesh's "26. Kolaras . . . . Kolaras tahsil:" - the dots
        are typographic filler, and with them counted as words the column
        boundary lands in the middle of the seat names."""
        for token in (".", "..", ". .", ",", "-", "\u2019"):
            with self.subTest(token=token):
                self.assertIsNotNone(LEADER_ONLY.match(token.replace(" ", "")))

    def test_a_real_word_is_not_a_leader(self) -> None:
        for token in ("Kolaras", "tahsil:", "(SC).", "26.", "1-Dhanaha"):
            with self.subTest(token=token):
                self.assertIsNone(LEADER_ONLY.match(token))

    def test_a_serial_in_the_name_cell_is_read_with_or_without_its_dot(self) -> None:
        for cell, serial in (("26. Kolaras", 26), ("34- Kharagpur", 34),
                             ("1 Manjeshwar", 1), ("29. Raghogarh (SC).", 29)):
            with self.subTest(cell=cell):
                m = COLUMN_ENTRY.match(cell)
                self.assertIsNotNone(m)
                self.assertEqual(int(m.group(1)), serial)

    def test_the_widest_gap_is_measured_where_words_begin(self) -> None:
        """Not where they end: an extent line can run to the right margin, but
        no extent begins in the name column."""
        class FakePage:
            def __init__(self, words):
                self._words = words

            def get_text(self, _kind="words"):
                return self._words

        # names at x=50 and x=74, extents at x=210: a table.
        table = FakePage([(50, 10, 60, 16, "26.", 0, 0, 0),
                          (74, 10, 120, 16, "Kolaras", 0, 0, 0),
                          (210, 10, 260, 16, "Kolaras", 0, 0, 0)])
        width, boundary = widest_gap(table)
        self.assertGreater(width, 100)
        self.assertTrue(100 < boundary < 200)

    def test_a_prose_page_has_no_wide_gap(self) -> None:
        class FakePage:
            def __init__(self, words):
                self._words = words

            def get_text(self, _kind="words"):
                return self._words

        prose = FakePage([(x, 10, x + 10, 16, "word", 0, 0, 0)
                          for x in range(40, 420, 12)])
        width, _boundary = widest_gap(prose)
        self.assertLess(width, COLUMN_LAYOUT_GAP)
