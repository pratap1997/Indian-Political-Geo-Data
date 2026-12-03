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
    load_ac_index,
    parse_ac,
    reference_date,
)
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
