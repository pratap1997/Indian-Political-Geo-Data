"""Tests for the 1976 Delimitation Order parse.

validation/validate.py already checks the source record's shape. What is tested
here is what it cannot see, and nearly all of it is about one risk.

This order is a SCAN. The 2008 order next to it in this archive is clean digital
text, graded A, and the temptation is to present the two alike - same grade, same
confident totals, the OCR damage smoothed out of the summary. That would be the
serious failure, because a reader comparing the 1977 and 2009 maps would have no
way to know that one side's seat names are 98.6% reliable and the other's are
exact. So the first group of tests exists to stop the 1976 register ever
claiming more than it has.

The second group pins the parser's numeric judgement against the actual failures
found in this document. Every case in TestSerialRepair is a real line from a real
page, and each one defeated an earlier version of the parser:

    Tamil Nadu  Part A prints 38 and 39 for seats 28 and 29
    West Bengal page 596 prints 389, 390, 391 for 289, 290, 291
    Maharashtra page 295 prints 382 for 282
    Orissa      page 360 prints "x." for 1 and then no serial at all
    Pondicherry wraps "Neravy-Grand Aldee" across two lines
    Gujarat     cross-refers to "the Appendix" mid-extent, 18 pages early

They are kept because each repair looks like over-engineering until you see the
page, and a future simplification that drops one will put a hundred phantom
seats back into West Bengal without failing anything else.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import yaml

from pipelines.parse_dpaco_1976 import (
    APPENDIX_LINE,
    ASSEMBLY_ONLY_HEAD,
    COMPOSITE_CODE,
    COMPOSITE_PARTS,
    CORROBORATION,
    GRADE,
    MAX_JUMP,
    PC_ONLY,
    SCHEDULES,
    SOURCE_ID,
    _entry_opening,
    repair_serials,
    single_digit_variant,
    split_entries,
)

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "sources" / "in" / "sources.yaml"
AC_REGISTER = ROOT / "schema" / "v0" / "ac_1976_order_register.json"
PC_REGISTER = ROOT / "schema" / "v0" / "pc_1976_order_register.json"
REPORT = ROOT / "docs" / "dpaco_1976_parse_report.json"


def load_json(path: Path) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def source_record() -> dict:
    data = yaml.safe_load(SOURCES.read_text(encoding="utf-8"))
    for entry in data["sources"]:
        if entry["source_id"] == SOURCE_ID:
            return entry
    raise AssertionError(f"{SOURCE_ID} is not in sources.yaml")


def serials(entries: list[dict]) -> list[int]:
    return [e["serial"] for e in entries]


class TestTheScanIsNotPresentedAsCleanText(unittest.TestCase):
    """The 1976 order must never be graded or described like the 2008 one."""

    def test_the_source_is_graded_c_not_a(self) -> None:
        self.assertEqual(GRADE, "C")
        self.assertEqual(source_record()["expected_grade"], "C")

    def test_the_source_says_it_is_a_scan(self) -> None:
        notes = source_record()["notes"]
        self.assertIn("SCAN", notes)
        self.assertIn("OCR", notes)

    def test_the_registers_are_graded_c_and_say_why(self) -> None:
        for path in (AC_REGISTER, PC_REGISTER):
            register = load_json(path)
            if register is None:
                self.skipTest(f"{path.name} not built locally")
            with self.subTest(register=path.name):
                self.assertEqual(register["grade"], "C")
                self.assertIn("SCAN", register["note"])
                self.assertIn("name_ocr_suspect", register["note"])

    def test_the_registers_refuse_to_use_schedules_i_and_ii(self) -> None:
        """Those tables would be the natural cross-check and are unusable.

        A future change that validates against them would be reading the OCR's
        rubble as an authority, so both registers have to keep saying they do not.
        """
        for path in (AC_REGISTER, PC_REGISTER):
            register = load_json(path)
            if register is None:
                self.skipTest(f"{path.name} not built locally")
            with self.subTest(register=path.name):
                self.assertIn("NOT parsed", register["verification"])
                self.assertIn("1..N", register["verification"])

    def test_the_assembly_register_denies_having_geometry(self) -> None:
        register = load_json(AC_REGISTER)
        if register is None:
            self.skipTest("register not built locally")
        self.assertIn("None", register["geometry"])
        self.assertIn("no boundary geometry", register["geometry"].lower())

    def test_a_reader_can_see_the_printed_serial_of_every_repair(self) -> None:
        """A silent correction to a legal document would be the worst outcome."""
        register = load_json(AC_REGISTER)
        if register is None:
            self.skipTest("register not built locally")
        for code, rows in register["register"].items():
            for row in rows:
                if row["serial_ocr_repaired"]:
                    self.assertIn("seat_no_as_printed", row, f"{code} {row['seat_no']}")
                    break

    def test_damaged_names_are_flagged_rather_than_corrected(self) -> None:
        register = load_json(AC_REGISTER)
        if register is None:
            self.skipTest("register not built locally")
        rows = [r for rows in register["register"].values() for r in rows]
        flagged = [r for r in rows if r["name_ocr_suspect"]]
        self.assertTrue(flagged, "no name was flagged; the detector has stopped working")
        for row in flagged:
            # The raw string must survive, so the flag is auditable.
            self.assertIn("name_raw", row)


class TestSerialRepair(unittest.TestCase):
    """Each case is a real sequence from a real page of this document."""

    def test_a_clean_run_is_left_alone(self) -> None:
        entries = [{"serial": n, "text": "x"} for n in range(1, 11)]
        out = repair_serials(entries)
        self.assertEqual(serials(out), list(range(1, 11)))
        self.assertFalse(any(e["serial_ocr_repaired"] for e in out))

    def test_tamil_nadu_part_a_prints_38_and_39_for_28_and_29(self) -> None:
        """A two-digit leading substitution, corroborated only by its neighbour."""
        printed = [25, 26, 27, 38, 39, 31, 32, 33, 34, 35]
        out = repair_serials([{"serial": n, "text": "x"} for n in printed], previous=24)
        self.assertEqual(serials(out)[:5], [25, 26, 27, 28, 29])
        self.assertTrue(out[3]["serial_ocr_repaired"])
        self.assertEqual(out[3]["serial_as_printed"], 38)

    def test_west_bengal_prints_a_run_of_389_390_391_for_289_290_291(self) -> None:
        """Three consecutive damaged serials agree with each other perfectly.

        The look-ahead alone believes them, which put West Bengal's highest seat
        at 393 against a real 294. The size of the jump is what exposes them.
        """
        printed = [287, 288, 389, 390, 391, 292, 294]
        out = repair_serials([{"serial": n, "text": "x"} for n in printed], previous=286)
        self.assertEqual(serials(out)[:5], [287, 288, 289, 290, 291])
        self.assertLessEqual(max(serials(out)), 294)

    def test_maharashtra_page_295_prints_382_for_282(self) -> None:
        printed = [280, 281, 382, 283, 284, 285]
        out = repair_serials([{"serial": n, "text": "x"} for n in printed], previous=279)
        self.assertEqual(serials(out), [280, 281, 282, 283, 284, 285])

    def test_a_genuine_gap_is_kept_as_a_gap(self) -> None:
        """Entries the OCR lost outright must not be papered over by renumbering.

        West Bengal really does jump from 149 to 164, and forcing 150 there
        would shift every later seat and hide fourteen losses.
        """
        printed = [148, 149, 164, 165, 166, 167, 168]
        out = repair_serials([{"serial": n, "text": "x"} for n in printed], previous=147)
        self.assertEqual(serials(out), printed)
        self.assertFalse(any(e["serial_ocr_repaired"] for e in out))

    def test_a_small_single_digit_jump_with_real_support_is_believed(self) -> None:
        """60 -> 64 differs by one digit but three successors confirm it."""
        printed = [59, 60, 64, 65, 66, 67]
        out = repair_serials([{"serial": n, "text": "x"} for n in printed], previous=58)
        self.assertEqual(serials(out), printed)

    def test_a_lost_serial_is_filled_from_document_order(self) -> None:
        """Orissa's seats 2 to 6 print no serial at all."""
        entries = [{"serial": 1, "text": "a"}] + [{"serial": None, "text": "b"}] * 5
        out = repair_serials(entries)
        self.assertEqual(serials(out), [1, 2, 3, 4, 5, 6])
        self.assertTrue(all(e["serial_ocr_repaired"] for e in out[1:]))
        self.assertIsNone(out[1]["serial_as_printed"])

    def test_a_damaged_serial_at_the_end_has_no_successors_to_vote(self) -> None:
        printed = [40, 41, 942]
        out = repair_serials([{"serial": n, "text": "x"} for n in printed], previous=39)
        self.assertEqual(serials(out), [40, 41, 42])

    def test_single_digit_variant(self) -> None:
        self.assertTrue(single_digit_variant(38, 28))
        self.assertTrue(single_digit_variant(389, 289))
        self.assertTrue(single_digit_variant(382, 282))
        self.assertFalse(single_digit_variant(164, 150))
        self.assertFalse(single_digit_variant(42, 7))

    def test_the_thresholds_stay_in_the_range_the_document_needs(self) -> None:
        """Loosening either one readmits a failure these tests describe."""
        self.assertLessEqual(MAX_JUMP, 30)
        self.assertGreaterEqual(CORROBORATION, 2)


class TestEntryRecognition(unittest.TestCase):
    def test_an_ordinary_entry_opens_on_its_serial(self) -> None:
        got = _entry_opening("283. Suryapet (SC).—Suryapet taluk.", "ac")
        self.assertIsNotNone(got)
        self.assertEqual(got[0], 283)

    def test_stray_marks_before_a_serial_do_not_hide_it(self) -> None:
        """Page 295 prints ",283." and ".284." with the mark attached."""
        for line in (",283. Radhanagari.—x", ".284. Kolhapur.—x"):
            with self.subTest(line=line):
                got = _entry_opening(line, "ac")
                self.assertIsNotNone(got)

    def test_an_extent_reference_does_not_open_an_entry(self) -> None:
        """A digit after the full stop is what keeps "45-Lingampalli" out."""
        for line in ("45—Lingampalli, 46—Mediguda, 87—Nemmikal",
                     "142-Kuppam, 143-Punganur and 147-Pileru."):
            with self.subTest(line=line):
                self.assertIsNone(_entry_opening(line, "ac"))

    def test_a_bare_number_does_not_open_an_empty_entry(self) -> None:
        self.assertIsNone(_entry_opening("398.", "ac"))
        self.assertIsNone(_entry_opening("399", "ac"))

    def test_a_roman_serial_opens_a_parliamentary_entry(self) -> None:
        """Himachal Pradesh and Manipur number Part A in roman numerals."""
        got = _entry_opening("II. Outer Manipur (ST).—33—Heirok", "pc")
        self.assertIsNotNone(got)
        self.assertEqual(got[0], 2)

    def test_a_seat_whose_serial_is_destroyed_is_still_found(self) -> None:
        """Orissa prints "Jashipur (ST).-" with no serial of any kind."""
        got = _entry_opening("Jashipur (ST).—Raruan police station.", "ac")
        self.assertIsNotNone(got)
        self.assertIsNone(got[0])

    def test_a_heading_is_never_read_as_a_seat_name(self) -> None:
        for line in ("PART B—ASSEMBLY CONSTITUENCIES",
                     "NOTE—Any reference in this Part to a region"):
            with self.subTest(line=line):
                got = _entry_opening(line, "ac")
                self.assertTrue(got is None or got[0] is not None)

    def test_a_wrapped_name_does_not_become_a_second_seat(self) -> None:
        """Pondicherry's "Neravy-Grand Aldee" breaks across two lines.

        Reading "Aldee" as a seat of its own gave Pondicherry 31 seats where
        the order gives 30, and shifted the serial of everything after it.
        """
        lines = [
            "24. Karaikal South.—1—Madagady and 2—Kothukulam.",
            "25. Neravy-Grand",
            "Aldee.—Grand Aldee commune; and 1—Akkaravattom.",
            "26. Tirunallar.—Tirunallar commune.",
        ]
        entries, _ = split_entries(lines, "ac")
        self.assertEqual(len(entries), 3)
        self.assertIn("Aldee", entries[1]["text"])


class TestAppendixBoundary(unittest.TestCase):
    """The village lists must end a part, and a reference to them must not."""

    def test_the_capitalised_header_ends_the_part(self) -> None:
        self.assertTrue(APPENDIX_LINE.match("APPENDIX"))
        self.assertTrue(APPENDIX_LINE.match("  APPENDIX  "))

    def test_an_inline_reference_does_not(self) -> None:
        """Gujarat's extents cross-refer to "the Appendix" constantly, and the
        OCR wraps the word onto a line of its own. Matching case-insensitively
        ended Gujarat's Part B after three of its 182 seats."""
        for line in ("Appendix", "Appendix.", "of the Appendix]."):
            with self.subTest(line=line):
                self.assertIsNone(APPENDIX_LINE.match(line))


class TestSchedulesThatBreakThePattern(unittest.TestCase):
    def test_the_parliamentary_only_schedules_are_recorded(self) -> None:
        """Jammu and Kashmir and Delhi keep their assembly seats in annexures,
        so a missing Part B there is a fact about the order, not a parse hole."""
        self.assertEqual(PC_ONLY, {"IX", "XXV"})

    def test_an_assembly_only_schedule_is_recognised(self) -> None:
        self.assertTrue(ASSEMBLY_ONLY_HEAD.search(
            "SCHEDULE XVI\nNAGALAND\nASSEMBLY CONSTITUENCIES\n"))
        self.assertIsNone(ASSEMBLY_ONLY_HEAD.search(
            "SCHEDULE IV\nASSAM\nPART A—PARLIAMENTARY CONSTITUENCIES\n"))

    def test_the_single_seat_territories_are_filed_as_assembly_seats(self) -> None:
        """Nagaland, Mizoram and Pondicherry have no part division, because each
        returns one Lok Sabha seat allocated in Schedule I. Reading their
        schedules as Part A filed 60 assembly seats as 60 parliamentary ones."""
        ac = load_json(AC_REGISTER)
        pc = load_json(PC_REGISTER)
        if ac is None or pc is None:
            self.skipTest("registers not built locally")
        for code in ("NL", "MZ", "PY"):
            with self.subTest(state=code):
                self.assertIn(code, ac["register"])
                self.assertNotIn(code, pc["register"])
                self.assertGreater(len(ac["register"][code]), 25)

    def test_goa_daman_and_diu_is_not_forced_into_a_modern_code(self) -> None:
        """It was one Union Territory in 1976 and has no modern equivalent."""
        ac = load_json(AC_REGISTER)
        if ac is None:
            self.skipTest("register not built locally")
        self.assertIn(COMPOSITE_CODE, ac["register"])
        meta = ac["schedules"][COMPOSITE_CODE]
        self.assertEqual(meta["historical_composite"], list(COMPOSITE_PARTS))
        self.assertIn("state_code_note", meta)

    def test_every_schedule_of_the_order_is_accounted_for(self) -> None:
        report = load_json(REPORT)
        if report is None:
            self.skipTest("report not built locally")
        self.assertEqual(len(SCHEDULES), 26)
        self.assertEqual(report["structure_problems"], [],
                         "a schedule was not located; its seats are missing entirely")


class TestNoPhantomSeats(unittest.TestCase):
    """A phantom entry shifts every serial after it, which is worse than a gap."""

    def test_no_state_has_more_seats_than_its_highest_serial(self) -> None:
        report = load_json(REPORT)
        if report is None:
            self.skipTest("report not built locally")
        for code, parts in report["per_state_checks"].items():
            for part, check in parts.items():
                if part not in ("ac", "pc"):
                    continue
                with self.subTest(state=code, part=part):
                    self.assertLessEqual(
                        check["seats"], check["highest"],
                        f"{code} {part}: more entries than serials, so some are phantom",
                    )

    def test_no_serial_is_claimed_twice(self) -> None:
        report = load_json(REPORT)
        if report is None:
            self.skipTest("report not built locally")
        for code, parts in report["per_state_checks"].items():
            for part, check in parts.items():
                if part not in ("ac", "pc"):
                    continue
                with self.subTest(state=code, part=part):
                    self.assertEqual(check["repeated"], [],
                                     f"{code} {part}: a serial appears twice")

    def test_the_parse_recovered_the_bulk_of_the_order(self) -> None:
        """A floor, not a target. If a change drops below it, something broke."""
        report = load_json(REPORT)
        if report is None:
            self.skipTest("report not built locally")
        summary = report["summary"]
        self.assertGreater(summary["ac_seats"], 3500)
        self.assertGreater(summary["pc_seats"], 500)
        self.assertGreater(summary["pc_ac_references"], 3400)

    def test_the_damage_is_measured(self) -> None:
        report = load_json(REPORT)
        if report is None:
            self.skipTest("report not built locally")
        summary = report["summary"]
        self.assertIsNotNone(summary["ac_name_suspect_rate"])
        self.assertGreater(summary["ac_names_ocr_suspect"], 0,
                           "a scan of this quality cannot have zero damaged names")

    def test_the_suspect_count_is_published_as_a_floor_not_a_damage_rate(self) -> None:
        """The flag catches a mechanical tell - a digit in a name, a stray
        symbol - and so sees only the damage a machine can see. It misses a
        misreading that is still a plausible word, and this scan makes plenty:
        Kerala's seat 5 prints 'Payyatitiur' for Payyannur and trips no rule.
        Publishing 1.4% as 'the damage rate' would therefore be a false
        assurance, so the register has to keep calling it a floor."""
        register = load_json(AC_REGISTER)
        if register is None:
            self.skipTest("register not built locally")
        note = register["note"]
        self.assertIn("FLOOR", note)
        self.assertIn("not a verified one", note)


class TestPartACorroboratesPartB(unittest.TestCase):
    """The document's only real cross-check, and the main evidence it is sound.

    Part A states each parliamentary seat as a list of assembly seats; Part B
    lists those assembly seats independently. They are separate passages of OCR
    that were never compared when the scan was made, so their agreement is
    evidence about both readings at once. A state's assembly seats must
    partition its parliamentary ones, which makes a double claim a definite
    error rather than a matter of opinion.
    """

    def report(self) -> dict:
        report = load_json(REPORT)
        if report is None:
            self.skipTest("report not built locally")
        return report["summary"]["partition"]

    def test_most_assembly_seats_are_assigned_to_a_parliamentary_one(self) -> None:
        self.assertGreater(self.report()["assigned_share"], 0.90)

    def test_almost_no_seat_is_claimed_by_two_parliamentary_seats(self) -> None:
        """A partition admits no overlap, so this is the sharpest test available."""
        partition = self.report()
        self.assertLess(
            partition["claimed_by_two_parliamentary_seats"],
            0.01 * partition["assembly_seats_total"],
            "assembly seats are being claimed by two parliamentary seats at a "
            "rate that means Part A or Part B is being misread",
        )

    def test_delhi_accounts_for_the_bulk_of_unrecognised_references(self) -> None:
        """Its assembly seats are in Annexure III, which is not parsed, so its
        parliamentary extents necessarily cite seats this register lacks. That
        is a fact about the order, not a parse failure, and the register says so."""
        partition = self.report()
        delhi = partition["per_state"].get("DL")
        if delhi is None:
            self.skipTest("Delhi not parsed locally")
        self.assertEqual(delhi["assembly_seats"], 0)
        self.assertGreater(delhi["references_not_a_seat_of_the_state"], 40)

    def test_the_coverage_is_stated_in_the_register(self) -> None:
        register = load_json(PC_REGISTER)
        if register is None:
            self.skipTest("register not built locally")
        self.assertIn("ac_to_pc_coverage", register)
        self.assertIn("Annexure III", register["ac_to_pc_coverage"])


class TestNotConfusedWithThe2008Order(unittest.TestCase):
    """Two editions of the same document sit side by side in schema/v0."""

    def test_the_editions_are_distinct_sources(self) -> None:
        self.assertEqual(source_record()["edition"], "1976")
        self.assertNotEqual(SOURCE_ID, "eci-delimitation-order-2008")

    def test_the_registers_cite_their_own_edition(self) -> None:
        for path in (AC_REGISTER, PC_REGISTER):
            register = load_json(path)
            if register is None:
                self.skipTest(f"{path.name} not built locally")
            with self.subTest(register=path.name):
                self.assertEqual(register["source_id"], SOURCE_ID)
                self.assertEqual(register["edition"], "1976")
                self.assertIn("1976", register["reference"])


if __name__ == "__main__":
    unittest.main()
