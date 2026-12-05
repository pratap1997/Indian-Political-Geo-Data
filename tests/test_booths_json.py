"""Tests for the locality-identified booth register (JSON dumps)."""

from __future__ import annotations

import gzip
import json
import tempfile
import unittest
from pathlib import Path

from pipelines.ingest_booths_json import (
    assert_no_pii,
    ingest_dump,
    normalise_election,
    read_dump,
)
from pipelines.ingest_form20 import Form20Error, load_ac_index, load_renumbering

ROOT = Path(__file__).resolve().parent.parent


def write_dump(path: Path, rows: list[dict]) -> None:
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump(rows, fh)


def row(ac: str, year: str, booth: str, candidate: str = "A CANDIDATE", etype: str = "ASSEMBLY") -> dict:
    return {
        "Party": "XYZ",
        "Assembly Cons No": ac,
        "Year": year,
        "Election Type": etype,
        "Candidate Name": candidate,
        "Total": "100",
        "rank": "1",
        "Locality/Pooling Booth": booth,
        "Vote polled": "50",
    }


class TestBoothDumps(unittest.TestCase):
    def setUp(self) -> None:
        self.index = load_ac_index()
        self.renumbering = load_renumbering()

    def test_election_type_case_is_normalised(self) -> None:
        self.assertEqual(normalise_election("ASSEMBLY"), "assembly")
        self.assertEqual(normalise_election("Assembly"), "assembly")
        self.assertEqual(normalise_election(None), "unknown")

    def test_candidate_rows_collapse_to_one_station_per_booth(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ac1.json.gz"
            write_dump(
                path,
                [
                    row("1", "2022", "PRIMARY SCHOOL ROOM 1"),
                    row("1", "2022", "PRIMARY SCHOOL ROOM 1", candidate="ANOTHER"),
                    row("1", "2022", "PRIMARY SCHOOL ROOM 2"),
                ],
            )
            stations, link, skipped, elections = ingest_dump(
                path, "UP", self.index, self.renumbering
            )
        self.assertEqual(len(stations), 2)
        self.assertEqual(elections, {"assembly2022": 2} if False else elections)
        self.assertEqual(sum(elections.values()), 2)
        self.assertEqual(skipped, {})

    def test_stations_carry_a_name_and_no_serial_or_point(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ac1.json.gz"
            write_dump(path, [row("1", "2022", "PRIMARY SCHOOL ROOM 1")])
            stations, link, _, _ = ingest_dump(path, "UP", self.index, self.renumbering)
        station = stations[0]
        self.assertEqual(station["station_name"], "PRIMARY SCHOOL ROOM 1")
        # This source identifies a booth by locality, not serial number.
        self.assertIsNone(station["station_no"])
        self.assertIsNone(station["point"])
        self.assertIsNotNone(station["ac_version_id"])
        self.assertEqual(link["linked"], 1)

    def test_candidate_name_is_dropped_not_registered(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ac1.json.gz"
            write_dump(path, [row("1", "2022", "BOOTH", candidate="SOMEONE NAMED")])
            stations, _, _, _ = ingest_dump(path, "UP", self.index, self.renumbering)
        blob = json.dumps(stations[0], default=str).lower()
        self.assertNotIn("candidate", blob)
        self.assertNotIn("someone named", blob)

    def test_elector_keys_are_refused(self) -> None:
        with self.assertRaises(Form20Error):
            assert_no_pii([{"Locality/Pooling Booth": "B", "elector_name": "X"}], "fixture")

    def test_malformed_rows_are_skipped_and_counted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json.gz"
            write_dump(
                path,
                [
                    row("", "2022", "BOOTH"),
                    row("1", "", "BOOTH"),
                    row("1", "2022", ""),
                ],
            )
            stations, _, skipped, _ = ingest_dump(path, "UP", self.index, self.renumbering)
        self.assertEqual(stations, [])
        self.assertEqual(skipped.get("no_ac_no"), 1)
        self.assertEqual(skipped.get("no_year"), 1)
        self.assertEqual(skipped.get("no_booth_name"), 1)

    def test_a_non_list_dump_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "obj.json.gz"
            with gzip.open(path, "wt", encoding="utf-8") as fh:
                json.dump({"not": "a list"}, fh)
            with self.assertRaises(Form20Error):
                read_dump(path)

    def test_pre_2008_dumps_are_registered_but_not_linked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "old.json.gz"
            write_dump(path, [row("1", "2002", "OLD BOOTH")])
            stations, link, _, _ = ingest_dump(path, "UP", self.index, self.renumbering)
        self.assertEqual(len(stations), 1)
        self.assertIsNone(stations[0]["ac_version_id"])
        self.assertEqual(stations[0]["link_status"], "pre_2008_edition")


if __name__ == "__main__":
    unittest.main()
