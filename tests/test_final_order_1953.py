"""Tests for the Final Order of the first Delimitation Commission, 1953-55.

This edition is read through a table of six columns rather than two, and almost
every judgement pinned here was paid for by a page of the volume that defeated
an earlier, more obvious method. Three claims are guarded hardest.

The first is the GRID. A grid that is one column out is the worst failure this
parser can have, and the quietest: columns four and five hold the seats
reserved for the Scheduled Castes and for the Scheduled Tribes, both of them
one or two digits or the word Nil, so reading one as the other produces a
register that is wrong about reservation and looks perfectly well-formed. The
tests here fix the three different methods that find the three kinds of column
and the witnesses that have to confirm the result.

The second is SEATS AGAINST CONSTITUENCIES. Two-member constituencies were
lawful until 1961, so this order's seat totals exceed its constituency counts.
Nothing here may equate them.

The third is the GATE. At the time of writing this volume publishes NOTHING:
no state part clears the archive's bars, because the scan loses between two
and five per cent of every part's entries and the bar for publication is that
the serials run 1..N with no gap at all. That is the honest outcome and the
tests below exist to stop it being improved by lowering the bar.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]

from pipelines import parse_final_order_1953 as fo  # noqa: E402
from pipelines.delimitation_common import (  # noqa: E402
    Cells,
    EXTENT_CHARS,
    MIN_COLUMN,
    NUMERIC_SHARE,
    SERIAL_SHARE,
    _count_columns,
    _serial_boundary,
    content_witness,
    widest_gaps,
)

AC_OUT = ROOT / "schema" / "v0" / "ac_1953_order_register.json"
PC_OUT = ROOT / "schema" / "v0" / "pc_1953_order_register.json"
REPORT = ROOT / "docs" / "final_order_1953_parse_report.json"
SOURCES = ROOT / "sources" / "in" / "sources.yaml"


def word(x, y, text):
    """A PyMuPDF word tuple: (x0, y0, x1, y1, text, block, line, word)."""
    return (float(x), float(y), float(x) + 6.0 * len(text), float(y) + 5.0,
            text, 0, 0, 0)


def row(y, *cells):
    return Cells(float(y), tuple(cells))


class TestTheSerialCell(unittest.TestCase):
    """A serial is not always alone in its cell, and all three forms are one."""

    def test_a_plain_serial(self):
        self.assertEqual(fo.serial_in_cell("47"), (47, ""))
        self.assertEqual(fo.serial_in_cell(" 119. "), (119, ""))

    def test_letter_spacing_is_closed_up(self):
        # The scan sets numbers one character to a word as readily as names:
        # page 92 prints Assam's eleventh seat as "I I" and its twenty-second
        # as "2 2". Both were being lost outright.
        self.assertEqual(fo.serial_in_cell("I I"), (11, ""))
        self.assertEqual(fo.serial_in_cell("2 2"), (22, ""))

    def test_the_scan_substitutions_for_digits(self):
        self.assertEqual(fo.serial_in_cell("IO"), (10, ""))
        self.assertEqual(fo.serial_in_cell("l"), (1, ""))

    def test_a_name_that_crossed_the_boundary_is_given_back(self):
        # "21 North" on page 93: the serial column caught the first word of
        # "North Cachar Hills". The serial is read and the word is returned
        # so it can be put back on the name.
        self.assertEqual(fo.serial_in_cell("21 North"), (21, "North"))

    def test_what_is_not_a_serial(self):
        self.assertEqual(fo.serial_in_cell(""), (None, ""))
        self.assertEqual(fo.serial_in_cell("Mikir")[0], None)
        # Nothing in this order is numbered zero.
        self.assertEqual(fo.serial_in_cell("0")[0], None)
        # Four digits is a folio or a gazette page, not a serial.
        self.assertEqual(fo.serial_in_cell("1726")[0], None)


class TestTheCountCells(unittest.TestCase):
    def test_nil_as_this_scan_spells_it(self):
        for spelling in ("Nil", "NU", "Na", "Nfl", "Ni"):
            self.assertEqual(fo._count(spelling), (0, True), spelling)

    def test_a_dash_means_nil_too(self):
        self.assertEqual(fo._count("—"), (0, True))

    def test_digit_substitutions(self):
        self.assertEqual(fo._count("I"), (1, True))
        self.assertEqual(fo._count("2"), (2, True))

    def test_a_blank_cell_is_not_legible(self):
        self.assertEqual(fo._count("   "), (None, False))

    def test_a_constituency_count_is_at_most_two_digits(self):
        # No seat in this order returns more than three members, so a
        # three-digit cell in a state table is damage and must not be read as
        # a figure. The determination table is the exception and asks wide.
        self.assertEqual(fo._count("430"), (None, False))
        self.assertEqual(fo._count("430", wide=True), (430, True))


class TestTheBlockAssembly(unittest.TestCase):
    """A constituency's serial and its name are usually on different rows."""

    def test_a_block_reaches_back_for_a_name_above_its_serial(self):
        rows = [row(0, "", "Katlicherra", "Katlicherra thana", "", "", ""),
                row(6, "9", "", "", "1", "Nil", "Nil"),
                row(12, "", "", "and circles", "", "", "")]
        got = fo.blocks(rows)
        self.assertEqual(len(got), 1)
        self.assertEqual(len(got[0]), 3)
        self.assertEqual(got[0][0].cells[1], "Katlicherra")

    def test_blocks_do_not_steal_each_others_names(self):
        # Two entries, each with its name a row above its serial. Without the
        # two conditions on the reach-back the first block swallows the
        # second's name and the second comes out unnamed.
        rows = [row(0, "", "Alpha", "a thana", "1", "Nil", "Nil"),
                row(6, "1", "", "", "", "", ""),
                row(12, "", "Beta", "b thana", "1", "Nil", "Nil"),
                row(18, "2", "", "", "", "", "")]
        got = fo.blocks(rows)
        self.assertEqual(len(got), 2)
        self.assertEqual(got[0][0].cells[1], "Alpha")
        self.assertEqual(got[1][0].cells[1], "Beta")
        # And no row is in two blocks.
        self.assertEqual(sum(len(b) for b in got), len(rows))

    def test_a_serial_beside_its_own_name_needs_no_reach_back(self):
        rows = [row(0, "14", "Lakhipur", "Lakhipur thana", "1", "Nil", "Nil"),
                row(6, "15", "Sonai", "Sonai thana", "1", "Nil", "Nil")]
        got = fo.blocks(rows)
        self.assertEqual([len(b) for b in got], [1, 1])


class TestTheHeadings(unittest.TestCase):
    def test_the_table_heading_survives_damage_inside_the_word(self):
        # Andhra's assembly table is headed "CONSTITUEKCIES". Requiring
        # CONSTITUENC missed it, and because the assembly heading is what ENDS
        # the parliamentary table, Andhra's 22 parliamentary seats were read
        # as a 129-entry table running fifty pages.
        found = fo.SECTION_HEAD.search("TABLE B—ASSEMBLY CONSTITUEKCIES")
        self.assertIsNotNone(found)
        self.assertEqual(fo.SECTION_KIND[found.group(1).upper()], "ac")

    def test_both_kinds_are_recognised(self):
        parl = fo.SECTION_HEAD.search("TABLE A-PARLIAMENTARY CONSTITUENCIES")
        self.assertIsNotNone(parl)
        self.assertEqual(fo.SECTION_KIND[parl.group(1).upper()], "pc")

    def test_the_village_list_boundary_includes_schedule(self):
        # Andhra's village lists are headed SCHEDULE, not APPENDIX, and
        # fourteen pages of them sit inside its assembly table's page range.
        for heading in ("APPENDIX", "ANNEXURE", "SCHEDULE"):
            self.assertIsNotNone(fo.APPENDIX_LINE.search(heading), heading)

    def test_the_boundary_is_case_sensitive(self):
        # The word appears in running prose - "specified in item (1) of the
        # Appendix" - and that sentence must not end a table.
        self.assertIsNone(fo.APPENDIX_LINE.search(
            "as are specified in item (1) of the Appendix, in Shillong"))


class TestTheStateNames(unittest.TestCase):
    def test_a_damaged_name_is_matched_to_the_known_one(self):
        self.assertEqual(fo.canonical_state("Madbya Pradesh"), "MADHYA PRADESH")

    def test_an_unrelated_name_is_left_alone(self):
        self.assertEqual(fo.canonical_state("Ruritania"), "RURITANIA")

    def test_no_two_known_names_are_within_the_slack_of_each_other(self):
        # The whole safety of the fuzzy match rests on this: a tolerance of
        # two characters cannot turn one state of this order into another.
        known = sorted({fo._normalise(name) for name
                        in set(fo.STATE_ALIASES) | set(fo.DISSOLVED)})
        for i, a in enumerate(known):
            for b in known[i + 1:]:
                self.assertGreater(
                    fo._distance(a, b), fo.NAME_SLACK,
                    f"{a!r} and {b!r} are within the name slack of each other")

    def test_a_dissolved_state_gets_no_code_and_says_why(self):
        code, note = fo.resolve_code("Hyderabad")
        self.assertIsNone(code)
        self.assertIn("States Reorganisation Act", note)

    def test_a_surviving_state_gets_its_code(self):
        self.assertEqual(fo.resolve_code("Madras")[0], "TN")
        self.assertEqual(fo.resolve_code("Mysore")[0], "KA")

    def test_dissolved_states_are_not_folded_into_successors(self):
        # A 1955 Hyderabad seat is not an Andhra Pradesh, Karnataka or
        # Maharashtra seat, and must never be filed as one.
        for name in sorted(fo.DISSOLVED):
            self.assertIsNone(fo.resolve_code(name)[0], name)


class TestTheGrid(unittest.TestCase):
    def test_the_serial_boundary_uses_the_page_not_the_row(self):
        # The serial's own row usually holds nothing else until the seat count
        # three hundred points away, so a boundary set halfway to that lands
        # in mid-extent. The reference is the leftmost non-serial word on the
        # page, which is the start of the name column.
        words = [word(82, 0, "1"), word(300, 0, "1"),
                 word(83, 12, "2"), word(300, 12, "1"),
                 word(84, 24, "3"), word(300, 24, "1"),
                 word(97, 6, "Ichapuram"), word(172, 6, "Ichapuram")]
        got = _serial_boundary(words, 497.0)
        self.assertIsNotNone(got)
        self.assertGreater(got, 88.0)
        self.assertLess(got, 97.0)

    def test_a_page_without_serials_has_no_grid_of_its_own(self):
        words = [word(97, 0, "Ichapuram"), word(172, 0, "taluk")]
        self.assertIsNone(_serial_boundary(words, 497.0))

    def test_the_count_columns_are_found_from_their_content(self):
        words = []
        for index, y in enumerate((0, 12, 24, 36)):
            words.append(word(60, y, str(index + 1)))
            words.append(word(180, y, "Somethingratherlong"))
            words.append(word(300, y, "1"))
            words.append(word(340, y, "Nil"))
            words.append(word(380, y, "Nil"))
        got = _count_columns(words, 497.0, 3)
        self.assertIsNotNone(got)
        self.assertEqual(len(got), 3)
        self.assertTrue(all(a < b for a, b in zip(got, got[1:])))
        # Each boundary sits left of the column it opens.
        self.assertLess(got[0], 300.0)
        self.assertGreater(got[0], 180.0)
        self.assertLess(got[1], 340.0)
        self.assertLess(got[2], 380.0)

    def test_gaps_must_be_separated_to_count_as_boundaries(self):
        # Ranking gaps by width alone put two boundaries inside one band of
        # white space, which fused the serial and the name and left an empty
        # column between them.
        got = widest_gaps([0.0, 10.0, 100.0, 140.0, 300.0], 2)
        self.assertEqual(len(got), 2)
        self.assertGreaterEqual(abs(got[1] - got[0]), MIN_COLUMN)


class TestTheContentWitness(unittest.TestCase):
    def test_a_well_formed_page_is_confirmed(self):
        rows = [row(0, "1", "Alpha", "Alpha taluk of Somewhere", "1", "Nil", "Nil"),
                row(6, "2", "Beta", "Beta taluk of Somewhere", "1", "Nil", "Nil"),
                row(12, "3", "Gamma", "Gamma taluk of Somewhere", "2", "1", "Nil")]
        got = content_witness(rows, 6)
        self.assertTrue(got["confirmed"])
        self.assertFalse(got["contradicted"])

    def test_an_empty_column_abstains_rather_than_refusing(self):
        # A continuation page carrying one long entry does not reprint its
        # seat count. Scoring that column zero refused every such page.
        rows = [row(0, "1", "Alpha", "a very long extent clause indeed", "", "Nil", "Nil"),
                row(6, "2", "Beta", "another long extent clause here", "", "Nil", "Nil"),
                row(12, "3", "Gamma", "a third long extent clause now", "", "Nil", "Nil")]
        got = content_witness(rows, 6)
        self.assertEqual(got["seat_columns_empty_on_this_page"], 1)
        self.assertFalse(got["contradicted"])

    def test_a_grid_one_column_out_is_contradicted(self):
        # The failure this witness exists for: the extent has landed in the
        # seat column, so a column that should hold counts holds prose.
        rows = [row(0, "1", "Alpha", "1", "Alpha taluk of Somewhere", "Nil", "Nil"),
                row(6, "2", "Beta", "1", "Beta taluk of Somewhere", "Nil", "Nil"),
                row(12, "3", "Gamma", "2", "Gamma taluk of Somewhere", "1", "Nil")]
        got = content_witness(rows, 6)
        self.assertFalse(got["confirmed"])
        self.assertTrue(got["contradicted"])

    def test_confirmed_and_contradicted_are_not_opposites(self):
        # Nothing may collapse these two into one answer: "this page cannot
        # vouch for the grid" and "this page disproves the grid" are the
        # difference between reading a continuation page and corrupting it.
        rows = [row(0, "1", "Alpha", "a very long extent clause indeed", "", "", ""),
                row(6, "2", "Beta", "another long extent clause here", "", "", ""),
                row(12, "3", "Gamma", "a third long extent clause now", "", "", "")]
        got = content_witness(rows, 6)
        self.assertFalse(got["confirmed"])
        self.assertFalse(got["contradicted"])


class TestTheDeterminationOfNumbers(unittest.TestCase):
    """Final Order No. 1 is the referee, so it may not be half-read."""

    def setUp(self):
        if not REPORT.exists():
            self.skipTest("the 1953-55 parse report has not been generated")
        self.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_the_determination_was_read_for_some_states(self):
        self.assertGreater(len(self.report["determination"]), 0)

    def test_every_determination_carries_all_three_figures(self):
        # Half a referee is worse than none: a line reading "108 5" might be
        # 108 seats with 5 reserved and none for the Tribes, or a line whose
        # first figure the scan lost. A partial row is dropped.
        for state, figures in self.report["determination"].items():
            for kind in ("pc", "ac"):
                if f"{kind}_seats" not in figures:
                    continue
                for key in ("reserved_sc", "reserved_st"):
                    self.assertIn(f"{kind}_{key}", figures,
                                  f"{state} {kind} has seats but not {key}")

    def test_the_figures_that_were_read_are_the_historical_ones(self):
        # A spot check against the record, because a referee that is wrong is
        # worse than no referee. These are the 1953 determinations for the
        # legislative assemblies of states whose figures are not in dispute.
        known = {"ANDHRA": 196, "ORISSA": 140, "UTTAR PRADESH": 430,
                 "RAJASTHAN": 168, "PUNJAB": 119}
        for state, seats in known.items():
            figures = self.report["determination"].get(state)
            if figures is None or "ac_seats" not in figures:
                continue
            self.assertEqual(figures["ac_seats"], seats, state)

    def test_only_states_this_order_names_are_recorded(self):
        allowed = set(fo.STATE_ALIASES) | set(fo.DISSOLVED)
        for state in self.report["determination"]:
            self.assertIn(state, allowed)


class TestTheGateCannotBeQuietlyLoosened(unittest.TestCase):
    def test_the_bars_are_what_they_say_they_are(self):
        self.assertEqual(fo.MAX_REPAIRED_SHARE, 0.25)
        self.assertEqual(fo.MAX_UNREAD_SEATS_SHARE, 0.10)
        self.assertEqual(fo.MAX_DETERMINATION_DRIFT, 0.02)
        self.assertEqual(SERIAL_SHARE, 0.55)
        self.assertEqual(NUMERIC_SHARE, 0.70)
        self.assertEqual(EXTENT_CHARS, 9.0)

    def test_a_part_with_a_gap_in_its_serials_is_withheld(self):
        table = {"pages_read": [1], "pages_not_read": [], "appendix_from": None}
        numbered = [{"serial": 1, "serial_ocr_repaired": False,
                     "counts_read": True, "seats": 1,
                     "seats_reserved_sc": 0, "seats_reserved_st": 0},
                    {"serial": 3, "serial_ocr_repaired": False,
                     "counts_read": True, "seats": 1,
                     "seats_reserved_sc": 0, "seats_reserved_st": 0}]
        check = {"contiguous": False, "highest": 3, "missing": [2],
                 "repeated": [], "seats": 2}
        got = fo.gate(table, numbered, check, None, "ac")
        self.assertFalse(got["published"])
        self.assertTrue(any("1..3" in reason for reason in got["why_withheld"]))

    def test_appendix_pages_are_not_counted_as_a_failure_to_read(self):
        # They are excluded on purpose. Counting them penalised the parser for
        # doing the right thing: Andhra's assembly table has fourteen pages of
        # village lists after it and could never have cleared any bar.
        table = {"pages_read": [10, 11], "pages_not_read": [12, 13],
                 "appendix_from": 12}
        numbered = [{"serial": 1, "serial_ocr_repaired": False,
                     "counts_read": True, "seats": 1,
                     "seats_reserved_sc": 0, "seats_reserved_st": 0}]
        check = {"contiguous": True, "highest": 1, "missing": [],
                 "repeated": [], "seats": 1}
        got = fo.gate(table, numbered, check, None, "ac")
        self.assertEqual(got["table_pages_refused"], [])
        self.assertTrue(got["published"], got["why_withheld"])

    def test_a_refused_table_page_still_withholds(self):
        table = {"pages_read": [10], "pages_not_read": [11],
                 "appendix_from": None}
        numbered = [{"serial": 1, "serial_ocr_repaired": False,
                     "counts_read": True, "seats": 1,
                     "seats_reserved_sc": 0, "seats_reserved_st": 0}]
        check = {"contiguous": True, "highest": 1, "missing": [],
                 "repeated": [], "seats": 1}
        self.assertFalse(fo.gate(table, numbered, check, None, "ac")["published"])

    def test_structure_and_counts_are_gated_separately(self):
        # A part whose serials run clean but whose figures are half illegible
        # is worth publishing without the figures. Withholding it entirely
        # would throw away a hundred names and extents to avoid one digit.
        table = {"pages_read": [10], "pages_not_read": [], "appendix_from": None}
        numbered = [{"serial": n, "serial_ocr_repaired": False,
                     "counts_read": n == 1, "seats": 1,
                     "seats_reserved_sc": 0, "seats_reserved_st": 0}
                    for n in (1, 2, 3)]
        check = {"contiguous": True, "highest": 3, "missing": [],
                 "repeated": [], "seats": 3}
        got = fo.gate(table, numbered, check, None, "ac")
        self.assertTrue(got["published"])
        self.assertFalse(got["counts_published"])
        self.assertTrue(got["why_counts_withheld"])

    def test_the_determination_withholds_counts_that_disagree_with_it(self):
        table = {"pages_read": [10], "pages_not_read": [], "appendix_from": None}
        numbered = [{"serial": n, "serial_ocr_repaired": False,
                     "counts_read": True, "seats": 1,
                     "seats_reserved_sc": 0, "seats_reserved_st": 0}
                    for n in (1, 2, 3)]
        check = {"contiguous": True, "highest": 3, "missing": [],
                 "repeated": [], "seats": 3}
        got = fo.gate(table, numbered, check, {"ac_seats": 90}, "ac")
        self.assertTrue(got["published"])
        self.assertFalse(got["counts_published"])
        self.assertEqual(got["determination"]["seats_read"], 3)
        self.assertEqual(got["determination"]["seats_determined"], 90)


class TestTheRegistersDoNotOverclaim(unittest.TestCase):
    def setUp(self):
        for path in (AC_OUT, PC_OUT):
            if not path.exists():
                self.skipTest("the 1953-55 registers have not been generated")
        self.ac = json.loads(AC_OUT.read_text(encoding="utf-8"))
        self.pc = json.loads(PC_OUT.read_text(encoding="utf-8"))
        self.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_only_published_parts_contribute_rows(self):
        published = {(p["state_name"], p["kind"]) for p in self.report["parts"]
                     if p["published"]}
        for register, kind in ((self.ac, "ac"), (self.pc, "pc")):
            for entry in register["rows"]:
                self.assertIn((entry["state_name"], kind), published)

    def test_no_reservation_is_asserted_where_the_counts_were_withheld(self):
        # In this order reservation IS the count columns. A part whose figures
        # were not published has no reservation to state, and saying "GEN"
        # would make every seat appear unreserved.
        for register in (self.ac, self.pc):
            for entry in register["rows"]:
                if not entry["counts_read"]:
                    self.assertIsNone(entry["reservation"])
                    self.assertIsNone(entry["seats"])

    def test_seats_and_constituencies_are_reported_separately(self):
        # Two-member constituencies were lawful until 1961, so these are
        # different numbers and the coverage block must give both.
        for register in (self.ac, self.pc):
            coverage = register["coverage"]
            self.assertIn("seats", coverage)
            self.assertIn("constituencies", coverage)
            self.assertIn("1961", coverage["note"])

    def test_the_coverage_does_not_claim_completeness(self):
        for register in (self.ac, self.pc):
            self.assertIn("necessarily", register["coverage"]["note"])

    def test_every_published_row_names_its_page(self):
        for register in (self.ac, self.pc):
            for entry in register["rows"]:
                self.assertIsInstance(entry["source_page"], int)
                self.assertEqual(entry["edition"], "1953-1955")


class TestAbsenceIsNotClaimed(unittest.TestCase):
    def setUp(self):
        if not REPORT.exists():
            self.skipTest("the 1953-55 parse report has not been generated")
        self.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_an_unrecognised_heading_claims_only_that(self):
        for part in self.report["parts"]:
            if part.get("table_heading_recognised"):
                continue
            self.assertTrue(
                any("cannot be told" in reason
                    for reason in part["why_withheld"]),
                f"{part['state_name']} {part['kind']} asserts more than it knows")

    def test_no_part_is_published_without_being_read(self):
        for part in self.report["parts"]:
            if part["published"]:
                self.assertGreater(part["constituencies"], 0)


class TestTheSourceRecord(unittest.TestCase):
    def setUp(self):
        if not SOURCES.exists():
            self.skipTest("sources.yaml is absent")
        self.sources = yaml.safe_load(SOURCES.read_text(encoding="utf-8"))

    def _find(self, source_id):
        for source in self.sources["sources"]:
            if source.get("source_id") == source_id:
                return source
        return None

    def test_the_final_order_is_recorded(self):
        source = self._find(fo.SOURCE_ID)
        self.assertIsNotNone(source, f"{fo.SOURCE_ID} is not in sources.yaml")
        self.assertEqual(source["licence_category"], "public_domain")
        self.assertEqual(source["expected_grade"], fo.GRADE)

    def test_the_notes_say_what_was_not_published_and_why(self):
        source = self._find(fo.SOURCE_ID)
        notes = (source or {}).get("notes", "")
        for claim in ("publishes nothing", "multi-member", "determination"):
            self.assertIn(claim, notes.lower(),
                          f"the source notes do not mention {claim}")


if __name__ == "__main__":
    unittest.main()
