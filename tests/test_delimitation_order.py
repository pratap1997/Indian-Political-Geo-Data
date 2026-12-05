"""Tests for the Delimitation Order, 2008 parser.

The order is the legal definition of the 2008 edition, so the register built
from it is checked against facts that are true of the order itself - its seat
totals, its reserved-seat markers, the shape of its headings - rather than
against the parser's own output.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from pipelines.parse_delimitation_order import (
    DISTRICT,
    NAME_MAX,
    TABLE_A,
    TABLE_B,
    schedule_label,
    split_reservation,
    tidy,
)

ROOT = Path(__file__).resolve().parent.parent
REGISTER = ROOT / "schema" / "v0" / "ac_2008_order_register.json"
REPORT = ROOT / "docs" / "delimitation_order_parse_report.json"
EXPECTED = ROOT / "schema" / "v0" / "ac_2008_expected.json"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


class TestHeadings(unittest.TestCase):
    def test_both_table_and_part_spellings(self) -> None:
        # The order uses both, inconsistently, and matching only one lost a
        # third of the country.
        self.assertTrue(TABLE_A.search("TABLE A - ASSEMBLY CONSTITUENCIES"))
        self.assertTrue(TABLE_A.search("PART A - ASSEMBLY CONSTITUENCIES"))
        self.assertTrue(TABLE_A.search("PART A—ASSEMBLY CONSTITUENCIES"))
        self.assertTrue(TABLE_B.search("PART B - PARLIAMENTARY CONSTITUENCIES"))

    def test_bare_assembly_heading(self) -> None:
        # The Jammu and Kashmir annexure has no TABLE or PART prefix.
        self.assertTrue(TABLE_A.search("ASSEMBLY CONSTITUENCIES & THEIR EXTENT"))

    def test_extent_text_is_not_a_heading(self) -> None:
        # Maharashtra has a revenue circle called "Wadi (Part B)". Matching it
        # flipped the parser into the parliamentary table and discarded 238
        # assembly seats, so this is the regression that matters most.
        self.assertIsNone(
            TABLE_B.search("Bori, Wadi (Part B), Villages - Walani, Brahmanwada")
        )
        self.assertIsNone(
            TABLE_A.search("Revenue Circle Wadi (Part A), Villages, Bandhara")
        )

    def test_column_header_is_not_a_heading(self) -> None:
        self.assertIsNone(
            TABLE_A.search("Sl. No. & Name Extent of Assembly Constituencies")
        )

    def test_district_rule_variants(self) -> None:
        for line in (
            "1 – DISTRICT : ADILABAD",
            "4 - DISTRICT: MEDAK",
            "07 - DISTRICT : AHMEDABAD",
        ):
            self.assertIsNotNone(DISTRICT.match(line), line)


class TestScheduleLabels(unittest.TestCase):
    def test_roman_numerals(self) -> None:
        self.assertEqual(schedule_label("XXVIII"), ("XXVIII", ""))
        self.assertEqual(schedule_label("III"), ("III", ""))

    def test_annexure_carries_its_name_inline(self) -> None:
        # Jammu and Kashmir's 87 assembly seats hang off an Annexure, with the
        # label and the state name on one line.
        label, name = schedule_label("Annexure      Jammu and Kashmir")
        self.assertEqual(label, "Annexure")
        self.assertEqual(name, "Jammu and Kashmir")

    def test_ordinary_text_is_not_a_label(self) -> None:
        self.assertEqual(schedule_label("Andhra Pradesh")[0], None)


class TestReservation(unittest.TestCase):
    def test_trailing_marker(self) -> None:
        self.assertEqual(split_reservation("Chennur (SC)"), ("Chennur", "SC"))
        self.assertEqual(split_reservation("Boath (ST)"), ("Boath", "ST"))
        self.assertEqual(split_reservation("Gangtok(BL)"), ("Gangtok", "BL"))

    def test_marker_not_at_the_end(self) -> None:
        # Gujarat's urban seats run extent text into the name column, leaving
        # the marker mid-string; an end-anchored match read them as general.
        name, res = split_reservation("Asarwa (SC) Ahmedabad (Part)")
        self.assertEqual(res, "SC")
        self.assertTrue(name.startswith("Asarwa"))

    def test_leading_separator_is_stripped(self) -> None:
        self.assertEqual(split_reservation("- Naranpura")[0], "Naranpura")
        self.assertEqual(split_reservation("-Indore-2")[0], "Indore-2")

    def test_unmarked_is_general(self) -> None:
        self.assertEqual(split_reservation("Sirpur"), ("Sirpur", "GEN"))


class TestRegister(unittest.TestCase):
    def setUp(self) -> None:
        if not REGISTER.exists():
            self.skipTest("register not built")
        self.data = load(REGISTER)
        self.register = self.data["register"]

    def test_total_matches_the_territorial_count(self) -> None:
        # 4,120 seats in law, less Sikkim's Sangha, which is elected by
        # monasteries and has no territory and so no entry in Table A.
        total = sum(len(v) for v in self.register.values())
        expected = load(EXPECTED)
        self.assertEqual(total, expected["territorial_total"])
        self.assertEqual(total, 4119)

    def test_every_state_matches_its_expected_count(self) -> None:
        expected = load(EXPECTED)["states"]
        off = {
            code: (len(seats), expected[code])
            for code, seats in self.register.items()
            if code in expected and len(seats) != expected[code]
        }
        # Sikkim is the one legitimate shortfall, for the Sangha seat.
        self.assertEqual(set(off), {"SK"}, off)
        self.assertEqual(off["SK"], (31, 32))

    def test_seat_numbers_are_a_complete_run(self) -> None:
        for code, seats in self.register.items():
            numbers = sorted(c["seat_no"] for c in seats)
            self.assertEqual(len(numbers), len(set(numbers)), code)
            if code != "SK":
                self.assertEqual(numbers, list(range(1, len(numbers) + 1)), code)

    def test_names_are_present_and_plausible(self) -> None:
        over = [
            (code, c["seat_no"], c["name_en"])
            for code, seats in self.register.items()
            for c in seats
            if not c["name_en"] or len(c["name_en"]) > NAME_MAX * 3
        ]
        self.assertEqual(over, [], over[:3])

    def test_reservations_are_from_the_vocabulary(self) -> None:
        vocab = set(
            load(ROOT / "schema" / "v0" / "vocabularies.json")["reservation_types"]
        )
        used = {c["reservation"] for seats in self.register.values() for c in seats}
        self.assertTrue(used <= vocab, used - vocab)

    def test_the_reservation_caveat_is_stated(self) -> None:
        # The column is unreliable for the north-eastern states and must not be
        # presented as a reservation register without saying so.
        caveat = self.data.get("reservation_caveat", "")
        self.assertIn("Arunachal", caveat)
        self.assertIn("Schedule II", caveat)

    def test_extent_is_captured_for_nearly_every_seat(self) -> None:
        missing = [
            (code, c["seat_no"])
            for code, seats in self.register.items()
            for c in seats
            if not c["extent"]
        ]
        self.assertLess(len(missing), 60, missing[:5])


class TestGapSeatsRecovered(unittest.TestCase):
    def test_the_24_absent_seats_are_named_by_the_order(self) -> None:
        if not REGISTER.exists():
            self.skipTest("register not built")
        register = load(REGISTER)["register"]
        gaps = load(ROOT / "schema" / "v0" / "ac_2008_gaps.json")["gaps"]
        for gap in gaps:
            for seat in gap["seats"]:
                entry = next(
                    (c for c in register.get(gap["state_code"], [])
                     if c["seat_no"] == seat),
                    None,
                )
                self.assertIsNotNone(entry, f"{gap['state_code']} {seat}")
                assert entry is not None
                self.assertTrue(entry["name_en"], f"{gap['state_code']} {seat}")
                self.assertTrue(entry["district"], f"{gap['state_code']} {seat}")

    def test_gujarat_reserved_city_seats_are_marked(self) -> None:
        if not REGISTER.exists():
            self.skipTest("register not built")
        register = load(REGISTER)["register"]
        by_no = {c["seat_no"]: c for c in register["GJ"]}
        # Danilimda and Asarwa are SC in the order; an end-anchored
        # reservation match reported both as general.
        self.assertEqual(by_no[54]["reservation"], "SC")
        self.assertEqual(by_no[56]["reservation"], "SC")


class TestReport(unittest.TestCase):
    def test_report_records_per_state_completeness(self) -> None:
        if not REPORT.exists():
            self.skipTest("no parse report")
        report = load(REPORT)
        self.assertGreaterEqual(report["totals"]["states_parsed"], 30)
        self.assertEqual(report["totals"]["constituencies"], 4119)
        for state in report["states"]:
            if state.get("skipped"):
                continue
            self.assertIn("found", state)
            self.assertIn("complete", state)


if __name__ == "__main__":
    unittest.main()


class TestParliamentaryRegister(unittest.TestCase):
    """Table B states each parliamentary seat's extent as a list of assembly
    seats, which is the AC-to-PC mapping as the order itself gives it."""

    def setUp(self) -> None:
        path = ROOT / "schema" / "v0" / "pc_2008_order_register.json"
        if not path.exists():
            self.skipTest("parliamentary register not built")
        self.data = load(path)
        self.register = self.data["register"]

    def test_most_of_the_543_seats_are_present(self) -> None:
        total = sum(len(v) for v in self.register.values())
        self.assertGreaterEqual(total, 530)
        self.assertLessEqual(total, 543)

    def test_undivided_andhra_pradesh(self) -> None:
        # The order predates the 2014 bifurcation, so its Andhra Pradesh is
        # 42 seats - the 25 of today plus Telangana's 17 - and there is no
        # Telangana schedule at all.
        self.assertEqual(len(self.register["AP"]), 42)
        self.assertNotIn("TG", self.register)

    def test_assembly_seats_partition_the_parliamentary_ones(self) -> None:
        # The real test of the mapping: within a state, an assembly seat
        # belongs to exactly one parliamentary seat. A handful of doubles
        # survive where a page interleaves its columns; a large number would
        # mean the extents are being misread.
        doubled = 0
        for code, pcs in self.register.items():
            counts: dict[int, int] = {}
            for pc in pcs:
                for n in pc["assembly_constituencies"]:
                    counts[n] = counts.get(n, 0) + 1
            doubled += sum(1 for c in counts.values() if c > 1)
        self.assertLess(doubled, 15, f"{doubled} assembly seats in two PCs")

    def test_no_reference_points_outside_its_state(self) -> None:
        # Every number read out of an extent had to match a real seat of that
        # state, so anything left over would be a misparse.
        stray = {
            code: pc["assembly_constituencies_unrecognised"]
            for code, pcs in self.register.items()
            for pc in pcs
            if pc["assembly_constituencies_unrecognised"]
        }
        self.assertEqual(stray, {})

    def test_single_member_states_cover_all_their_assembly_seats(self) -> None:
        # Mizoram, Sikkim and Puducherry return one member, and the order
        # gives the extent as the whole state rather than a seat list.
        ac = load(REGISTER)["register"]
        for code in ("MZ", "SK", "PY"):
            if code not in self.register:
                continue
            self.assertEqual(len(self.register[code]), 1, code)
            assigned = set(self.register[code][0]["assembly_constituencies"])
            self.assertEqual(assigned, {c["seat_no"] for c in ac[code]}, code)

    def test_coverage_is_stated_rather_than_implied(self) -> None:
        self.assertIn("Schedule I", self.data["coverage"])
        self.assertIn("94.4%", self.data["ac_to_pc_coverage"])


class TestScheduleII(unittest.TestCase):
    """Schedule II is the legal reserved-seat allocation per state."""

    def setUp(self) -> None:
        path = ROOT / "schema" / "v0" / "ac_2008_schedule_ii.json"
        if not path.exists():
            self.skipTest("Schedule II not parsed")
        self.data = load(path)

    def test_allocation_totals_reconcile_with_the_legal_count(self) -> None:
        # Schedule II's 2008 column covers every state with an assembly except
        # Jammu and Kashmir, which that order did not redelimit. Its total plus
        # J&K's 87 is the order's 4,120.
        total = sum(r["total_2008"] for r in self.data["allocation"])
        self.assertEqual(total, 4033)
        self.assertEqual(total + 87, 4120)

    def test_sikkim_footnote_is_the_authority_for_bl(self) -> None:
        # One seat for Sanghas, two SC and twelve Bhutia-Lepcha. This is why
        # the vocabulary carries BL and why the Sangha seat is non-territorial.
        note = self.data["sikkim_note"]
        self.assertIn("Sangha", note)
        self.assertIn("Bhutia-Lepcha", note)
        self.assertIn("7(1A)", note)
        sikkim = next(
            r for r in self.data["allocation"] if r["state_name"].startswith("Sikkim")
        )
        self.assertEqual(sikkim["total_2008"], 32)
        self.assertEqual(sikkim["sc_2008"], 2)
        self.assertEqual(sikkim["st_2008"], 12)

    def test_jammu_kashmir_has_no_2008_allocation(self) -> None:
        jk = next(
            r for r in self.data["allocation"] if r["state_name"].startswith("Jammu")
        )
        self.assertEqual(jk["total_2008"], 0)
        self.assertEqual(jk["total_1976"], 76)
        self.assertIn("87", self.data["jammu_kashmir_note"])

    def test_reservation_is_reconciled_or_flagged_never_guessed(self) -> None:
        verdicts = {
            v["verdict"] for v in self.data["reservation_reconciliation"].values()
        }
        self.assertTrue(
            verdicts
            <= {
                "order_table_a_corroborated",
                "union_corroborated",
                "no_combination_matches_schedule_ii",
                "no_legal_allocation",
            },
            verdicts,
        )

    def test_corroborated_states_actually_match_the_allocation(self) -> None:
        for code, v in self.data["reservation_reconciliation"].items():
            if not v["verdict"].endswith("corroborated"):
                continue
            legal = v["schedule_ii_sc_st"]
            chosen = (
                v["order_table_a_sc_st"]
                if v["verdict"] == "order_table_a_corroborated"
                else None
            )
            if chosen is not None:
                self.assertEqual(chosen, legal, code)

    def test_register_marks_each_seat_with_its_reservation_source(self) -> None:
        register = load(REGISTER)["register"]
        for code, seats in register.items():
            for seat in seats:
                self.assertIn("reservation_source", seat)
                self.assertIn("reservation_corroborated", seat)


class TestReservationReconciliation(unittest.TestCase):
    """Three incomplete sources, arbitrated by the legal allocation."""

    def setUp(self) -> None:
        path = ROOT / "schema" / "v0" / "ac_2008_schedule_ii.json"
        if not path.exists():
            self.skipTest("Schedule II not parsed")
        self.recon = load(path)["reservation_reconciliation"]

    def test_most_states_are_settled(self) -> None:
        settled = sum(
            1 for v in self.recon.values() if v["verdict"].endswith("corroborated")
        )
        self.assertGreaterEqual(settled, 24)

    def test_table_b_is_used_as_a_third_source(self) -> None:
        # Table B restates each seat's reservation when listing it, and alone
        # reproduces the legal allocation in several states where Table A does
        # not. Every state must report what it contributed.
        for code, v in self.recon.items():
            self.assertIn("table_b_sc_st", v, code)
            self.assertIn("union_sc_st", v, code)

    def test_a_settled_state_matches_its_legal_allocation(self) -> None:
        for code, v in self.recon.items():
            if v["verdict"] != "union_corroborated":
                continue
            self.assertEqual(v["shortfall_sc_st"], [0, 0], code)

    def test_unsettled_states_quantify_what_is_missing(self) -> None:
        # An unresolved state must say exactly how far off it is, so the gap
        # is a stated quantity rather than an unknown.
        for code, v in self.recon.items():
            if not v["verdict"].startswith("no_combination"):
                continue
            self.assertIsNotNone(v["shortfall_sc_st"], code)
            self.assertNotEqual(v["shortfall_sc_st"], [0, 0], code)
            self.assertIn("seats_claimed_by_only_one_source", v)

    def test_arithmetic_resolution_only_touches_contradicted_seats(self) -> None:
        for code, v in self.recon.items():
            if not v["reservation_source"].endswith("arithmetic"):
                continue
            # It may only have reconsidered seats the sources disagreed about.
            self.assertTrue(v["seats_with_conflicting_sources"], code)
            self.assertLessEqual(len(v["seats_with_conflicting_sources"]), 4, code)
            self.assertEqual(v["shortfall_sc_st"], [0, 0], code)

    def test_single_candidate_states_name_their_suspect(self) -> None:
        # Uttar Pradesh has one Scheduled Caste seat too many and exactly one
        # seat claimed by a single source, which names the suspect outright.
        up = self.recon.get("UP")
        if up is None or not up["verdict"].startswith("no_combination"):
            self.skipTest("UP resolved")
        self.assertEqual(up["shortfall_sc_st"], [-1, 0])
        self.assertEqual(len(up["seats_claimed_by_only_one_source"]), 1)
