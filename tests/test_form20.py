"""Tests for the Form 20 polling station and part register.

These use synthetic fixtures written by the test, so they run without the local
Form 20 corpus and in CI.
"""

from __future__ import annotations

import csv
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from pipelines.ingest_form20 import (
    Form20Error,
    assert_no_pii,
    ingest_extract,
    linkable,
    load_ac_index,
    load_name_index,
    load_renumbering,
    normalise_seat_name,
    parse_ac,
    reference_date,
)
from pipelines.states import registry_codes
from validation.validate import validate_polling_inventory

ROOT = Path(__file__).resolve().parent.parent

HEADER = ["state", "election_type", "year", "ac_no", "ac_name", "polling_station_no"]


def write_csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


class TestFieldParsing(unittest.TestCase):
    def test_number_embedded_in_the_name_wins_over_a_row_index(self) -> None:
        # Real case: ac_no is a row index while the name carries the seat number.
        self.assertEqual(parse_ac({"ac_no": "2", "ac_name": "010 - Chotila"}), (10, "Chotila"))
        self.assertEqual(parse_ac({"ac_no": "2", "ac_name": "10-Chotila"}), (10, "Chotila"))

    def test_plain_columns_are_used_when_the_name_has_no_number(self) -> None:
        self.assertEqual(parse_ac({"ac_no": "61", "ac_name": "Palasa"}), (61, "Palasa"))

    def test_alias_columns_are_resolved(self) -> None:
        self.assertEqual(
            parse_ac({"constituency_no": "7", "assembly_constituency_name": "Nikol"}),
            (7, "Nikol"),
        )

    def test_unparseable_ac_returns_none_rather_than_guessing(self) -> None:
        self.assertEqual(parse_ac({"ac_no": "", "ac_name": ""}), (None, None))
        self.assertEqual(parse_ac({"ac_no": "N/A", "ac_name": ""}), (None, None))

    def test_reference_date_requires_a_plausible_year(self) -> None:
        self.assertEqual(reference_date({"year": "2021"}), date(2021, 1, 1))
        self.assertIsNone(reference_date({"year": "unknown"}))
        self.assertIsNone(reference_date({"year": "1066"}))


class TestPiiGuard(unittest.TestCase):
    def test_elector_columns_are_refused(self) -> None:
        with self.assertRaises(Form20Error):
            assert_no_pii(["station_no", "elector_name"], "fixture")
        with self.assertRaises(Form20Error):
            assert_no_pii(["EPIC_NO"], "fixture")

    def test_clean_columns_pass(self) -> None:
        assert_no_pii(HEADER, "fixture")

    def test_ingest_refuses_an_extract_with_pii(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.csv"
            write_csv(path, HEADER + ["elector_name"], [["Kerala", "assembly", "2021", "1", "Kasaragod", "1", "Someone"]])
            with self.assertRaises(Form20Error):
                ingest_extract(path, {})


class TestIngest(unittest.TestCase):
    def setUp(self) -> None:
        self.index = load_ac_index()

    def test_stations_link_to_ac_geometry_and_parts_mirror_them(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "kl.csv"
            write_csv(
                path,
                HEADER,
                [
                    ["Kerala", "assembly", "2021", "1", "Kasaragod", "1"],
                    ["Kerala", "assembly", "2021", "1", "Kasaragod", "2"],
                ],
            )
            result = ingest_extract(path, self.index)
        self.assertEqual(len(result["stations"]), 2)
        self.assertEqual(len(result["parts"]), 2)
        self.assertTrue(all(s["ac_version_id"] for s in result["stations"]))
        self.assertEqual([s["grade"] for s in result["stations"]], ["C", "C"])
        self.assertEqual(result["report"]["stations_without_geometry_link"], 0)
        # Form 20 publishes no coordinates, so a station carries no point.
        self.assertTrue(all(s["point"] is None for s in result["stations"]))
        self.assertEqual(
            [p["part_no"] for p in result["parts"]],
            [s["station_no"] for s in result["stations"]],
        )

    def test_repeated_candidate_rows_collapse_to_one_station(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "dup.csv"
            write_csv(
                path,
                HEADER,
                [["Kerala", "assembly", "2021", "1", "Kasaragod", "1"]] * 5,
            )
            result = ingest_extract(path, self.index)
        self.assertEqual(len(result["stations"]), 1)

    def test_seats_without_geometry_are_graded_d_and_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "gj.csv"
            write_csv(
                path,
                HEADER,
                [
                    ["Gujarat", "general_assembly", "2022", "45", "Naranpura", "1"],
                    ["Gujarat", "general_assembly", "2022", "44", "Ellisbridge", "1"],
                ],
            )
            result = ingest_extract(path, self.index)
        by_ac = {s["ac_no"]: s for s in result["stations"]}
        # 45 is one of the 20 Gujarat seats with no geometry; 44 brackets the gap.
        self.assertIsNone(by_ac[45]["ac_version_id"])
        self.assertEqual(by_ac[45]["grade"], "D")
        self.assertIsNotNone(by_ac[44]["ac_version_id"])
        self.assertEqual(by_ac[44]["grade"], "C")
        self.assertEqual(result["report"]["acs_unmatched_to_geometry"], [45])

    def test_unresolvable_rows_are_skipped_and_counted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "messy.csv"
            write_csv(
                path,
                HEADER,
                [
                    ["Kerala", "assembly", "2021", "", "", "1"],
                    ["Atlantis", "assembly", "2021", "1", "Nowhere", "1"],
                    ["Kerala", "assembly", "", "1", "Kasaragod", "2"],
                    ["Kerala", "assembly", "2021", "1", "Kasaragod", ""],
                ],
            )
            result = ingest_extract(path, self.index)
        self.assertEqual(result["stations"], [])
        skipped = result["report"]["skipped"]
        self.assertEqual(skipped.get("no_ac_no"), 1)
        self.assertEqual(skipped.get("unresolved_state"), 1)
        self.assertEqual(skipped.get("no_year"), 1)
        self.assertEqual(skipped.get("no_station_no"), 1)


class TestEditionGuard(unittest.TestCase):
    """A seat number only identifies a seat within one delimitation edition."""

    def setUp(self) -> None:
        self.spec = load_renumbering()

    def test_pre_2008_rosters_are_never_linked(self) -> None:
        ok, reason = linkable("GJ", date(2002, 1, 1), self.spec)
        self.assertFalse(ok)
        self.assertEqual(reason, "pre_2008_edition")
        # The day the 2008 order took effect is inside the window. That date
        # was corrected from 2008-05-19 to 2008-02-19 once the order was
        # verified: the earlier value transposed 19/02.
        self.assertTrue(linkable("GJ", date(2008, 2, 19), self.spec)[0])
        self.assertFalse(linkable("GJ", date(2008, 2, 18), self.spec)[0])

    def test_states_renumbered_after_2008_stop_being_linkable(self) -> None:
        self.assertTrue(linkable("AP", date(2009, 1, 1), self.spec)[0])
        self.assertFalse(linkable("AP", date(2024, 1, 1), self.spec)[0])
        self.assertEqual(linkable("AP", date(2024, 1, 1), self.spec)[1], "renumbered_2014")
        self.assertFalse(linkable("JK", date(2024, 1, 1), self.spec)[0])
        self.assertTrue(linkable("JK", date(2014, 1, 1), self.spec)[0])
        self.assertFalse(linkable("AS", date(2026, 1, 1), self.spec)[0])
        self.assertTrue(linkable("AS", date(2021, 1, 1), self.spec)[0])

    def test_states_with_no_2008_numbering_are_never_linkable(self) -> None:
        for code in ("TG", "LA"):
            ok, reason = linkable(code, date(2021, 1, 1), self.spec)
            self.assertFalse(ok, code)
            self.assertTrue(reason.startswith("renumbered_"), reason)

    def test_unaffected_states_link_normally(self) -> None:
        for code in ("KL", "UP", "MP", "GJ", "WB"):
            self.assertTrue(linkable(code, date(2021, 1, 1), self.spec)[0], code)

    def test_every_renumbered_state_is_a_registry_code(self) -> None:
        for entry in self.spec["renumbered_after_2008"]:
            self.assertIn(entry["state_code"], registry_codes())
            self.assertTrue(entry["reason"].strip())

    def test_spec_is_verified_and_says_how(self) -> None:
        # Wrong dates here attach rosters to the wrong edition. The file was
        # carried at "unverified" until each date had been checked against its
        # instrument; now it must say which rest on a primary source and which
        # on secondary ones, rather than claiming a uniform authority.
        self.assertEqual(self.spec["status"], "verified")
        for entry in self.spec["renumbered_after_2008"]:
            self.assertIn(entry["evidence"], ("primary", "secondary"))
            self.assertTrue(entry["verification_note"].strip())

    def test_order_and_effective_dates_are_distinguished(self) -> None:
        # Jammu and Kashmir's order was signed on 5 May 2022 and took effect on
        # 20 May. Linkage turns on the latter, and using the former was the bug
        # this distinction exists to prevent.
        jk = next(
            e for e in self.spec["renumbered_after_2008"] if e["state_code"] == "JK"
        )
        self.assertEqual(jk["order_date"], "2022-05-05")
        self.assertEqual(jk["effective_date"], "2022-05-20")
        self.assertTrue(linkable("JK", date(2022, 5, 19), self.spec)[0])
        self.assertFalse(linkable("JK", date(2022, 5, 20), self.spec)[0])

    def test_a_pre_2008_extract_is_registered_but_unlinked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "gj2002.csv"
            write_csv(
                path,
                HEADER,
                [["Gujarat", "general_assembly", "2002", "1", "Abdasa", "1"]],
            )
            result = ingest_extract(path, load_ac_index())
        station = result["stations"][0]
        self.assertIsNone(station["ac_version_id"])
        self.assertEqual(station["grade"], "D")
        self.assertEqual(station["link_status"], "pre_2008_edition")
        self.assertEqual(result["report"]["link_status"], {"pre_2008_edition": 1})
        # It is kept, not dropped: the roster is real even without geometry.
        self.assertEqual(result["report"]["stations_registered"], 1)


class TestNameResolution(unittest.TestCase):
    """Some extracts carry a constituency name and no number."""

    def setUp(self) -> None:
        self.index = load_ac_index()
        self.names, self.pc_names = load_name_index()

    def test_folding_drops_reservation_and_punctuation(self) -> None:
        self.assertEqual(normalise_seat_name("Jamalpur-Khadiya (SC)"), "jamalpur khadiya")
        self.assertEqual(normalise_seat_name("AMBALA(SC)"), "ambala")

    def test_a_name_only_row_resolves_to_its_seat(self) -> None:
        # Goa's extracts carry constituency_name with no number.
        seats = self.names[("GA", "bicholim")]
        self.assertEqual(len(seats), 1)
        header = ["state", "election_type", "year", "constituency_name", "polling_station_no"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "goa.csv"
            write_csv(path, header, [["Goa", "assembly", "2012", "Bicholim", "1"]])
            result = ingest_extract(path, self.index)
        self.assertEqual(len(result["stations"]), 1)
        station = result["stations"][0]
        self.assertEqual(station["ac_no"], seats[0])
        self.assertIsNotNone(station["ac_version_id"])
        self.assertEqual(result["report"]["ac_no_source"], {"name_lookup": 1})

    def test_pc_name_fields_are_never_used_for_lookup(self) -> None:
        # district_or_pc_name holds a PARLIAMENTARY name; using it would invent
        # an assembly link. The row must be skipped instead.
        header = ["state", "election_category", "year", "district_or_pc_name", "polling_station_no"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "hr.csv"
            write_csv(path, header, [["Haryana", "loksabha", "2019", "AMBALA(SC)", "1"]])
            result = ingest_extract(path, self.index)
        self.assertEqual(result["stations"], [])
        self.assertEqual(result["report"]["skipped"].get("no_ac_no"), 1)

    def test_ambiguous_names_are_refused(self) -> None:
        spec = load_renumbering()
        ambiguous = next(
            (
                (st, nm)
                for (st, nm), seats in self.names.items()
                if len(seats) > 1 and linkable(st, date(2021, 1, 1), spec)[0]
            ),
            None,
        )
        if ambiguous is None:
            self.skipTest("no duplicate seat name within a state")
        state, name = ambiguous
        header = ["state", "election_type", "year", "ac_name", "polling_station_no"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "amb.csv"
            write_csv(path, header, [[state, "assembly", "2021", name, "1"]])
            result = ingest_extract(path, self.index)
        self.assertEqual(result["stations"], [])
        self.assertEqual(result["report"]["skipped"].get("name_ambiguous"), 1)

    def test_name_lookup_does_not_cross_editions(self) -> None:
        # A name may belong to a differently numbered seat in another edition, so
        # a pre-2008 roster is not resolved by name at all.
        header = ["state", "election_type", "year", "constituency_name", "polling_station_no"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "goa2002.csv"
            write_csv(path, header, [["Goa", "assembly", "2002", "Bicholim", "1"]])
            result = ingest_extract(path, self.index)
        self.assertEqual(result["stations"], [])
        self.assertEqual(result["report"]["skipped"].get("no_ac_no_outside_edition"), 1)

    def test_names_shared_with_a_pc_are_flagged(self) -> None:
        spec = load_renumbering()
        shared = None
        for (st, nm), seats in self.names.items():
            if (
                len(seats) == 1
                and nm in self.pc_names.get(st, set())
                and linkable(st, date(2021, 1, 1), spec)[0]
            ):
                shared = (st, nm)
                break
        if shared is None:
            self.skipTest("no AC name that is also a PC name")
        state, name = shared
        header = ["state", "election_type", "year", "ac_name", "polling_station_no"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "shared.csv"
            write_csv(path, header, [[state, "assembly", "2021", name, "1"]])
            result = ingest_extract(path, self.index)
        self.assertTrue(result["stations"][0]["name_also_matches_pc"])


class TestInventoryGate(unittest.TestCase):
    def test_committed_inventory_passes_its_gate(self) -> None:
        errors: list[str] = []
        validate_polling_inventory(errors)
        self.assertEqual(errors, [])

    def test_inventory_holds_counts_not_records(self) -> None:
        inv = json.loads((ROOT / "docs" / "polling_inventory.json").read_text(encoding="utf-8"))
        self.assertIs(inv["redistributable"], False)
        for entry in inv["extracts"]:
            self.assertNotIn("station_id", entry)
            self.assertIsInstance(entry["stations_registered"], int)

    def test_register_output_is_gitignored(self) -> None:
        ignored = [
            line.strip()
            for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        ]
        self.assertIn("data/polling/", ignored)


if __name__ == "__main__":
    unittest.main()
