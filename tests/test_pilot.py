"""Automated tests for IPGC validation, equal-area crosswalks, and polling ingestion."""

from __future__ import annotations

import tempfile
import unittest
from datetime import date
from pathlib import Path

import pyarrow.parquet as pq

from pipelines.ingest_polling import ingest_polling_csv, match_stations_to_ac
from validation.validate import main as validate_main

ROOT = Path(__file__).resolve().parent.parent


class TestPilot(unittest.TestCase):
    def test_validation_passes(self) -> None:
        self.assertEqual(validate_main(), 0)

    def test_district_crosswalk_captures_etah_split(self) -> None:
        cw_path = ROOT / "boundaries" / "up" / "up_crosswalk_dist_2001_2011.parquet"
        rows = pq.read_table(cw_path).to_pylist()
        etah_targets = {r["to_name"]: r["area_share"] for r in rows if r["from_name"] == "Etah"}
        self.assertIn("Etah", etah_targets)
        self.assertIn("Kansiram Nagar", etah_targets)
        self.assertGreater(etah_targets["Kansiram Nagar"], 0.25)

    def test_polling_station_spatial_match_and_pii_guard(self) -> None:
        ac_path = ROOT / "boundaries" / "up" / "up_ac_2008.parquet"
        stations = [
            {"station_no": "1", "station_name": "Lucknow Central School", "lat": "26.8467", "lon": "80.9462"},
            {"station_no": "2", "station_name": "Out of State Booth", "lat": "19.0760", "lon": "72.8777"},
        ]
        matched, unmatched = match_stations_to_ac(
            stations, ac_path, source_id="eci-delimitation-2008", reference_date=date(2024, 1, 1)
        )
        self.assertEqual(len(matched), 1)
        self.assertEqual(len(unmatched), 1)
        self.assertEqual(unmatched[0]["station_no"], "2")

        with tempfile.TemporaryDirectory() as tmp:
            bad_csv = Path(tmp) / "bad.csv"
            bad_csv.write_text("station_no,station_name,lat,lon,elector_name\n1,Test,26.8,80.9,John\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                ingest_polling_csv(
                    bad_csv,
                    ac_path,
                    Path(tmp) / "out.parquet",
                    source_id="eci-delimitation-2008",
                    reference_date=date(2024, 1, 1),
                )


if __name__ == "__main__":
    unittest.main()
