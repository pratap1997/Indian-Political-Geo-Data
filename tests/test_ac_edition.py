"""Tests for the 2008 AC edition: dissolved multi-part seats and the legal-count gate."""

from __future__ import annotations

import json
import unittest
from collections import Counter
from pathlib import Path

import pyarrow.parquet as pq

from validation.validate import validate_ac_edition, validate_manifest_counts

ROOT = Path(__file__).resolve().parent.parent
AC = ROOT / "boundaries" / "in" / "in_ac_2008.parquet"
UNASSIGNED = ROOT / "boundaries" / "in" / "in_ac_2008_unassigned.parquet"
EXPECTED = json.loads(
    (ROOT / "schema" / "v0" / "ac_2008_expected.json").read_text(encoding="utf-8")
)


class TestAcEdition(unittest.TestCase):
    def test_one_row_per_seat(self) -> None:
        table = pq.read_table(AC, columns=["state_code", "seat_no"])
        pairs = Counter(zip(table["state_code"].to_pylist(), table["seat_no"].to_pylist()))
        self.assertEqual([p for p, n in pairs.items() if n > 1], [])

    def test_multi_part_seats_were_dissolved_not_dropped(self) -> None:
        table = pq.read_table(AC, columns=["official_codes"])
        parts = [json.loads(c).get("source_parts", 1) for c in table["official_codes"].to_pylist()]
        # 45 seats arrived as 2-3 separate polygon features in the source.
        self.assertEqual(sum(1 for p in parts if p > 1), 45)
        self.assertEqual(sum(parts), 4148)  # 4095 seats from 4148 constituency features

    def test_no_state_exceeds_its_legal_seat_count(self) -> None:
        table = pq.read_table(AC, columns=["state_code"])
        for code, count in Counter(table["state_code"].to_pylist()).items():
            self.assertIn(code, EXPECTED["states"], code)
            self.assertLessEqual(count, EXPECTED["states"][code], code)

    def test_known_shortfall_is_exactly_gujarat_mp_sikkim(self) -> None:
        table = pq.read_table(AC, columns=["state_code"])
        present = Counter(table["state_code"].to_pylist())
        short = {
            code: present.get(code, 0) - exp
            for code, exp in EXPECTED["states"].items()
            if present.get(code, 0) != exp
        }
        self.assertEqual(short, {"GJ": -20, "MP": -4, "SK": -1})
        self.assertEqual(sum(present.values()), 4095)
        self.assertEqual(EXPECTED["total"] - sum(present.values()), 25)

    def test_non_constituency_areas_are_kept_in_their_own_layer(self) -> None:
        table = pq.read_table(UNASSIGNED)
        self.assertEqual(table.num_rows, 34)
        self.assertEqual(set(table["unit_type"].to_pylist()), {"unassigned_area"})
        self.assertEqual(set(table["grade"].to_pylist()), {"C"})
        self.assertTrue(all(s is None for s in table["seat_no"].to_pylist()))
        # The two largest are the Jammu and Kashmir areas beyond the Line of Control.
        jk = [s for s in table["state_code"].to_pylist() if s == "JK"]
        self.assertEqual(len(jk), 2)

    def test_ac_seats_never_carry_seat_no_zero(self) -> None:
        table = pq.read_table(AC, columns=["seat_no"])
        self.assertTrue(all(s for s in table["seat_no"].to_pylist()))

    def test_legal_reference_is_marked_unverified(self) -> None:
        # The ECI order itself is still pending_ingest, so the reference table
        # must not claim to be authoritative.
        self.assertEqual(EXPECTED["status"], "unverified")
        self.assertEqual(EXPECTED["source_id"], "eci-delimitation-2008")

    def test_gates_pass_on_the_committed_layers(self) -> None:
        errors: list[str] = []
        validate_ac_edition(errors)
        validate_manifest_counts(errors)
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
