"""Tests for the AC 2008 gap register and the annotations it drives."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
GAPS = json.loads((ROOT / "schema" / "v0" / "ac_2008_gaps.json").read_text(encoding="utf-8"))
AC = pq.read_table(ROOT / "boundaries" / "in" / "in_ac_2008.parquet").to_pylist()
UNASSIGNED = pq.read_table(
    ROOT / "boundaries" / "in" / "in_ac_2008_unassigned.parquet"
).to_pylist()


def codes(row: dict) -> dict:
    return json.loads(row["official_codes"])


class TestGapRegister(unittest.TestCase):
    def test_register_accounts_for_every_missing_seat(self) -> None:
        declared = sum(len(g["seats"]) for g in GAPS["gaps"])
        self.assertEqual(declared, 24)
        by_state = {"GJ": 0, "MP": 0}
        for gap in GAPS["gaps"]:
            by_state[gap["state_code"]] += len(gap["seats"])
        self.assertEqual(by_state, {"GJ": 20, "MP": 4})

    def test_declared_seats_really_are_absent_from_the_layer(self) -> None:
        present = {(r["state_code"], r["seat_no"]) for r in AC}
        for gap in GAPS["gaps"]:
            for seat in gap["seats"]:
                self.assertNotIn((gap["state_code"], seat), present)

    def test_every_declared_seat_has_a_name_and_a_failure_mode(self) -> None:
        for gap in GAPS["gaps"]:
            self.assertIn(gap["failure_mode"], GAPS["failure_modes"])
            for seat in gap["seats"]:
                self.assertTrue(gap["seat_names"][str(seat)].strip())

    def test_names_now_come_from_the_order_itself(self) -> None:
        # These names were read off Wikipedia list pages until the 2008 order
        # was parsed. The order is a government order and therefore public
        # domain, so the share-alike problem that kept these names out of the
        # CC BY 4.0 core is gone, and the authority is the law rather than an
        # encyclopaedia.
        self.assertEqual(GAPS["names_status"], "verified")
        self.assertEqual(GAPS["names_source"], "eci-delimitation-order-2008")
        self.assertEqual(GAPS["previous_names_source"], "wikipedia-ac-lists")

    def test_absent_seats_are_still_absent_from_the_layer(self) -> None:
        # Naming a seat is not the same as having its geometry. The 24 seats
        # remain missing from in-ac-2008 and this file still describes a gap.
        gap_names = {
            name.lower()
            for gap in GAPS["gaps"]
            for name in gap["seat_names"].values()
        }
        layer_names = {(r["name_en"] or "").lower() for r in AC}
        self.assertEqual(gap_names & layer_names, set())


class TestGapAttributes(unittest.TestCase):
    def test_every_absent_seat_has_reservation_and_pc(self) -> None:
        for gap in GAPS["gaps"]:
            for seat in gap["seats"]:
                key = str(seat)
                self.assertIn(gap["reservation"][key], ("GEN", "SC", "ST", "BL"))
                self.assertTrue(gap["pc_assignment"][key].strip())

    def test_reservation_matches_the_two_known_sc_seats(self) -> None:
        ahmedabad = next(g for g in GAPS["gaps"] if g["seats"][0] == 45)
        sc = {k for k, v in ahmedabad["reservation"].items() if v == "SC"}
        self.assertEqual(sc, {"54", "56"})

    def test_the_order_settles_the_disputed_spellings(self) -> None:
        # Seat 164 was "Udhana" from Wikipedia and "Udhna" in the order, and
        # the variant was recorded here precisely because neither source could
        # settle it. The order can, and does.
        surat = next(g for g in GAPS["gaps"] if g["seats"][0] == 160)
        self.assertEqual(surat["seat_names"]["164"], "Udhna")
        self.assertEqual(surat["name_variants"]["164"], "Udhna")
        ahmedabad = next(g for g in GAPS["gaps"] if g["seats"][0] == 45)
        self.assertEqual(ahmedabad["seat_names"]["52"], "Jamalpur-Khadia")

    def test_attributes_source_is_a_registered_source(self) -> None:
        import yaml

        registered = set()
        for path in (ROOT / "sources").glob("*/sources.yaml"):
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            registered.update(s["source_id"] for s in data.get("sources", []))
        self.assertIn(GAPS["attributes_source"], registered)
        self.assertIn(GAPS["names_source"], registered)


class TestGapAnnotations(unittest.TestCase):
    def test_attributes_lost_envelopes_are_annotated(self) -> None:
        annotated = [r for r in UNASSIGNED if "contains_absent_acs" in codes(r)]
        # One Ahmedabad feature, two Surat features.
        self.assertEqual(len(annotated), 3)
        districts = {codes(r)["dist_name"] for r in annotated}
        self.assertEqual(districts, {"AHMADABAD", "SURAT"})
        covered = set()
        for row in annotated:
            covered.update(codes(row)["contains_absent_acs"])
        self.assertEqual(covered, set(range(45, 57)) | set(range(160, 168)))

    def test_absorbing_seats_carry_an_edition_warning(self) -> None:
        warned = {
            (r["state_code"], r["seat_no"]) for r in AC if "edition_warning" in codes(r)
        }
        self.assertEqual(warned, {("MP", n) for n in (203, 204, 209, 210, 211)})
        for row in AC:
            if "edition_warning" in codes(row):
                self.assertEqual(codes(row)["absent_seats_nearby"], [205, 206, 207, 208])

    def test_gujarat_seats_are_not_falsely_marked_absorbed(self) -> None:
        # Gujarat's territory is set aside as unassigned, so no Gujarat seat
        # should claim to absorb an absent seat.
        gj_warned = [r for r in AC if r["state_code"] == "GJ" and "edition_warning" in codes(r)]
        self.assertEqual(gj_warned, [])


if __name__ == "__main__":
    unittest.main()


class TestWardExtents(unittest.TestCase):
    """The order defines each absent seat by municipal ward, and those lists
    are the specification for rebuilding it once 2008-era wards are found."""

    def gaps(self):
        return GAPS["gaps"]

    def test_every_absent_seat_has_its_wards(self) -> None:
        for gap in self.gaps():
            for seat in gap["seats"]:
                self.assertIn(str(seat), gap["municipal_wards"], f"{gap['state_code']} {seat}")
                self.assertTrue(gap["legal_extent"][str(seat)].strip())

    def test_ward_lists_do_not_overlap_within_a_city(self) -> None:
        # A ward belongs to one constituency. An overlap would mean the lists
        # were misread - which is how a stray list marker was caught being
        # read as ward 1 of Asarwa.
        for gap in self.gaps():
            seen: dict[int, str] = {}
            for seat, wards in gap["municipal_wards"].items():
                for w in wards:
                    self.assertNotIn(w, seen, f"{gap['state_code']} ward {w} in {seen.get(w)} and {seat}")
                    seen[w] = seat

    def test_ward_numbers_are_plausible(self) -> None:
        for gap in self.gaps():
            for wards in gap["municipal_wards"].values():
                for w in wards:
                    self.assertGreater(w, 0)
                    self.assertLessEqual(w, 200)

    def test_the_failed_reconstruction_is_recorded_with_its_evidence(self) -> None:
        # A negative result is only useful if it says what was tried and what
        # would change the answer.
        r = GAPS["reconstruction_attempt"]
        self.assertIn("not_possible", r["verdict"])
        self.assertIn("Naranpura", r["why_it_fails"])
        self.assertTrue(r["what_would_unblock_it"].strip())
        self.assertGreaterEqual(len(r["ward_layers_checked"]), 3)
