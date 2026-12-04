"""Tests for the 2024 seat-map ingest.

The layers themselves are checked by validation/validate.py against the
manifests. What is tested here is the judgement the ingest encodes: that the
no-seat features are separated from the constituencies, that the grade and
method cannot drift upward, and that the unverified names stay out.
"""

from __future__ import annotations

import json
import unittest
from datetime import date
from pathlib import Path

import pyarrow.parquet as pq

from pipelines.ingest_shijithpk_2024 import (
    GRADE,
    JK_DELIM,
    METHOD,
    PC_2024_VALID_FROM,
    SOURCE_ID,
    SupplementError,
    finalise,
    skipped_files,
    slug,
)

ROOT = Path(__file__).resolve().parent.parent
PC = ROOT / "boundaries" / "in" / "in_pc_2024.parquet"
PC_UN = ROOT / "boundaries" / "in" / "in_pc_2024_unassigned.parquet"
JK = ROOT / "boundaries" / "jk" / "jk_ac_2022.parquet"
JK_UN = ROOT / "boundaries" / "jk" / "jk_ac_2022_unassigned.parquet"


def _table(path: Path):
    return pq.read_table(path) if path.exists() else None


class TestLayersExist(unittest.TestCase):
    def test_all_four_layers_written(self) -> None:
        for p in (PC, PC_UN, JK, JK_UN):
            self.assertTrue(p.exists(), f"missing {p}")

    def test_counts(self) -> None:
        self.assertEqual(_table(PC).num_rows, 543)
        self.assertEqual(_table(PC_UN).num_rows, 2)
        self.assertEqual(_table(JK).num_rows, 90)
        self.assertEqual(_table(JK_UN).num_rows, 1)


class TestEditionIsGenuinelyNew(unittest.TestCase):
    def test_jk_and_ladakh_reflect_the_2019_reorganisation(self) -> None:
        # This is the whole reason the layer earns its place: the 2008 edition
        # has J&K 6 and Ladakh 0, because Ladakh was then inside J&K.
        t = _table(PC)
        states = t["state_code"].to_pylist()
        self.assertEqual(states.count("JK"), 5)
        self.assertEqual(states.count("LA"), 1)

    def test_old_edition_still_differs(self) -> None:
        old = _table(ROOT / "boundaries" / "in" / "in_pc_2008.parquet")
        if old is None:
            self.skipTest("in-pc-2008 not present")
        states = old["state_code"].to_pylist()
        self.assertEqual(states.count("JK"), 6)
        self.assertEqual(states.count("LA"), 0)


class TestNoSeatAreasSeparated(unittest.TestCase):
    def test_constituency_layers_hold_only_constituencies(self) -> None:
        self.assertEqual(set(_table(PC)["unit_type"].to_pylist()), {"pc"})
        self.assertEqual(set(_table(JK)["unit_type"].to_pylist()), {"ac"})

    def test_unassigned_layers_are_unassigned(self) -> None:
        for p in (PC_UN, JK_UN):
            self.assertEqual(set(_table(p)["unit_type"].to_pylist()), {"unassigned_area"})
            self.assertEqual(set(_table(p)["reservation"].to_pylist()), {"NA"})

    def test_no_seat_features_carry_a_reason(self) -> None:
        for p in (PC_UN, JK_UN):
            for raw in _table(p)["official_codes"].to_pylist():
                self.assertIn("no_seat_reason", json.loads(raw))

    def test_jk_has_no_seat_9999(self) -> None:
        self.assertNotIn(9999, _table(JK)["seat_no"].to_pylist())


class TestProvenanceCannotDrift(unittest.TestCase):
    def test_grade_and_method_are_fixed(self) -> None:
        # The author says the files may not be research quality and that the
        # international borders will be off. Nothing from this source may be
        # graded as an official vector.
        self.assertEqual(GRADE, "C")
        self.assertEqual(METHOD, "georeferenced_map")
        for p in (PC, PC_UN, JK, JK_UN):
            t = _table(p)
            self.assertEqual(set(t["grade"].to_pylist()), {"C"})
            self.assertEqual(set(t["method"].to_pylist()), {"georeferenced_map"})
            self.assertEqual(set(t["source_id"].to_pylist()), {SOURCE_ID})
            self.assertEqual(set(t["licence"].to_pylist()), {"Unlicense"})

    def test_unverified_names_are_not_ingested(self) -> None:
        # The Hindi and Urdu names upstream were produced by a language model.
        self.assertEqual(set(_table(JK)["name_local"].to_pylist()), {None})

    def test_pc_reservation_is_flagged_as_unknown(self) -> None:
        # The source does not publish PC reservation, so GEN is a default and
        # must be declared as one rather than read as a finding.
        for raw in _table(PC)["official_codes"].to_pylist():
            self.assertIs(json.loads(raw)["reservation_known"], False)


class TestDates(unittest.TestCase):
    def test_valid_from_matches_the_governing_order(self) -> None:
        self.assertEqual(PC_2024_VALID_FROM, date(2023, 8, 11))
        # The effective date, not the date the order was signed.
        self.assertEqual(JK_DELIM, date(2022, 5, 20))
        self.assertEqual(set(_table(JK)["valid_from"].to_pylist()), {JK_DELIM})
        self.assertEqual(set(_table(PC)["valid_from"].to_pylist()), {PC_2024_VALID_FROM})


class TestJkReservation(unittest.TestCase):
    def test_split_matches_the_2022_order(self) -> None:
        res = _table(JK)["reservation"].to_pylist()
        self.assertEqual(res.count("ST"), 9)
        self.assertEqual(res.count("SC"), 7)
        self.assertEqual(res.count("GEN"), 74)


class TestSikkimCorrection(unittest.TestCase):
    def test_bhutia_lepcha_seats_are_reserved(self) -> None:
        t = _table(ROOT / "boundaries" / "in" / "in_ac_2008.parquet")
        if t is None:
            self.skipTest("in-ac-2008 not present")
        pairs = list(zip(t["state_code"].to_pylist(), t["reservation"].to_pylist()))
        sk = [r for s, r in pairs if s == "SK"]
        self.assertEqual(sk.count("BL"), 12)

    def test_bl_is_in_the_vocabulary(self) -> None:
        vocab = json.loads(
            (ROOT / "schema" / "v0" / "vocabularies.json").read_text(encoding="utf-8")
        )
        self.assertIn("BL", vocab["reservation_types"])


class TestIngestHelpers(unittest.TestCase):
    def test_duplicate_entity_keys_are_refused(self) -> None:
        rows = [{"official_codes": {}, "state_code": "X", "seat_no": 1, "name_en": "a"}] * 2
        with self.assertRaises(SupplementError):
            finalise(rows, ["same", "same"])

    def test_slug_is_order_independent(self) -> None:
        self.assertEqual(slug("Bhiwani-Mahendragarh"), "bhiwani-mahendragarh")
        self.assertEqual(slug(""), "unnamed")

    def test_every_skipped_file_states_a_reason(self) -> None:
        skipped = skipped_files()
        self.assertGreaterEqual(len(skipped), 4)
        for entry in skipped:
            self.assertTrue(entry["reason"].strip())


if __name__ == "__main__":
    unittest.main()
