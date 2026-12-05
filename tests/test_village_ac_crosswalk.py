"""Tests for the village-to-constituency crosswalk.

The crosswalk is an estimate built from two layers that were drawn
independently, so these tests check the properties that must hold regardless
of how well those layers agree: shares are bounded, exactly one seat is
dominant per village, known defects are propagated rather than hidden, and the
grade cannot quietly improve.
"""

from __future__ import annotations

import collections
import json
import unittest
from pathlib import Path

import pyarrow.parquet as pq

from pipelines.build_village_ac_crosswalk import (
    GRADE,
    METHOD,
    MIN_SHARE,
    PREDECESSOR_AC_STATE,
    absorbing_seats,
    stable_uuid,
)

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "docs" / "village_ac_crosswalk_report.json"


def crosswalks() -> list[Path]:
    return sorted((ROOT / "boundaries").glob("*/*_crosswalk_village_ac_2008.parquet"))


def sample_table():
    """A small state, so the invariants are checked without reading 42 MB."""
    for code in ("dl", "ga", "sk", "py"):
        p = ROOT / "boundaries" / code / f"{code}_crosswalk_village_ac_2008.parquet"
        if p.exists():
            return pq.read_table(p).to_pylist()
    return None


class TestShares(unittest.TestCase):
    def setUp(self) -> None:
        self.rows = sample_table()
        if self.rows is None:
            self.skipTest("no crosswalk built")

    def test_shares_are_bounded(self) -> None:
        for r in self.rows:
            self.assertGreaterEqual(r["area_share"], MIN_SHARE)
            self.assertLessEqual(r["area_share"], 1.0)

    def test_shares_never_exceed_one_per_village(self) -> None:
        # Each share is rounded to six decimals independently, so a village
        # split several ways can sum a few units in the last place above 1.
        # Measured across all 653,036 villages the worst overshoot is 2e-6, on
        # 0.13% of them. The tolerance is set to the precision the data
        # actually carries rather than forcing the sum to exactly 1, which
        # would be fake precision; anything larger is a real defect.
        tolerance = 1e-5
        total: dict[str, float] = collections.defaultdict(float)
        for r in self.rows:
            total[r["from_version"]] += r["area_share"]
        for vid, got in total.items():
            self.assertLessEqual(got, 1.0 + tolerance, vid)

    def test_exactly_one_dominant_seat_per_village(self) -> None:
        # Consumers that want a single answer take the dominant row, so there
        # must be exactly one - never none, never two.
        per: dict[str, int] = collections.defaultdict(int)
        seen: set[str] = set()
        for r in self.rows:
            seen.add(r["from_version"])
            per[r["from_version"]] += int(r["is_dominant"])
        for vid in seen:
            self.assertEqual(per[vid], 1, vid)

    def test_dominant_row_has_the_largest_share(self) -> None:
        by: dict[str, list] = collections.defaultdict(list)
        for r in self.rows:
            by[r["from_version"]].append(r)
        for rows in by.values():
            dominant = next(r for r in rows if r["is_dominant"])
            self.assertEqual(dominant["area_share"], max(r["area_share"] for r in rows))

    def test_matched_share_is_consistent(self) -> None:
        by: dict[str, list] = collections.defaultdict(list)
        for r in self.rows:
            by[r["from_version"]].append(r)
        for rows in by.values():
            total = round(min(sum(r["area_share"] for r in rows), 1.0), 6)
            self.assertAlmostEqual(rows[0]["village_matched_share"], total, places=5)


class TestProvenance(unittest.TestCase):
    def setUp(self) -> None:
        self.rows = sample_table()
        if self.rows is None:
            self.skipTest("no crosswalk built")

    def test_grade_is_d_and_method_is_area_weighted(self) -> None:
        # An estimate across two independently drawn layers does not get to be
        # graded as anything better, however good the inputs look.
        self.assertEqual(GRADE, "D")
        self.assertEqual(METHOD, "area_weighted")
        self.assertEqual({r["grade"] for r in self.rows}, {"D"})
        self.assertEqual({r["method"] for r in self.rows}, {"area_weighted"})

    def test_both_inputs_are_named_in_source_id(self) -> None:
        for r in self.rows:
            self.assertIn("nwic-soi-village-boundaries", r["source_id"])
            self.assertIn("datameet-maps-in-ac-2008", r["source_id"])

    def test_ids_are_deterministic(self) -> None:
        self.assertEqual(stable_uuid("a/b"), stable_uuid("a/b"))
        self.assertNotEqual(stable_uuid("a/b"), stable_uuid("a/c"))


class TestKnownDefectsArePropagated(unittest.TestCase):
    def test_absorbing_seats_are_read_from_the_gaps_file(self) -> None:
        seats = absorbing_seats()
        # Madhya Pradesh's five Indore-area seats hold the territory of the
        # four absent inner-city seats, so a village there is attributed to a
        # seat that is positively wrong.
        self.assertIn("MP", seats)
        self.assertTrue(seats["MP"])

    def test_mp_rows_on_absorbing_seats_are_flagged(self) -> None:
        path = ROOT / "boundaries" / "mp" / "mp_crosswalk_village_ac_2008.parquet"
        if not path.exists():
            self.skipTest("MP crosswalk not built")
        table = pq.read_table(
            path, columns=["to_seat_no", "to_seat_absorbs_absent_seat"]
        ).to_pylist()
        suspect = absorbing_seats()["MP"]
        flagged = {r["to_seat_no"] for r in table if r["to_seat_absorbs_absent_seat"]}
        self.assertTrue(flagged)
        self.assertTrue(flagged <= suspect)
        # And every row on such a seat must carry the flag, not just some.
        for r in table:
            if r["to_seat_no"] in suspect:
                self.assertTrue(r["to_seat_absorbs_absent_seat"])


class TestPredecessorStates(unittest.TestCase):
    def test_telangana_is_mapped_to_andhra_pradesh_seats(self) -> None:
        # in-ac-2008 holds 294 seats under AP - undivided Andhra Pradesh - and
        # none under TG, because the 2008 order predates the 2014 bifurcation.
        # Leaving Telangana out of the crosswalk entirely would be the wrong
        # answer; attributing it to the predecessor's seats is the right one.
        self.assertIn("TG", PREDECESSOR_AC_STATE)
        self.assertEqual(PREDECESSOR_AC_STATE["TG"][0], "AP")

    def test_telangana_rows_say_whose_seat_it_is(self) -> None:
        path = ROOT / "boundaries" / "tg" / "tg_crosswalk_village_ac_2008.parquet"
        if not path.exists():
            self.skipTest("TG crosswalk not built")
        table = pq.read_table(
            path, columns=["state_code", "to_seat_state_code"]
        ).to_pylist()
        self.assertEqual({r["state_code"] for r in table}, {"TG"})
        self.assertEqual({r["to_seat_state_code"] for r in table}, {"AP"})


class TestReport(unittest.TestCase):
    def setUp(self) -> None:
        if not REPORT.exists():
            self.skipTest("no crosswalk report")
        self.report = json.loads(REPORT.read_text(encoding="utf-8"))

    def test_report_states_the_caveat(self) -> None:
        caveat = self.report.get("caveat", "")
        self.assertIn("Indore", caveat)
        self.assertIn("WRONG", caveat)

    def test_skipped_states_say_why(self) -> None:
        for state in self.report["states"]:
            if state.get("skipped"):
                self.assertTrue(state["skipped"].strip())
                self.assertEqual(state["links"], 0)

    def test_every_built_state_reports_its_disagreement_measure(self) -> None:
        for state in self.report["states"]:
            if state.get("skipped"):
                continue
            self.assertIn("median_second_share", state)
            self.assertIn("villages_unmatched", state)


if __name__ == "__main__":
    unittest.main()
