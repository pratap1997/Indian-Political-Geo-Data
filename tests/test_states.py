"""Tests for the state/UT code registry and the upstream-name resolver."""

from __future__ import annotations

import json
import unittest
from datetime import date
from pathlib import Path

import pyarrow.parquet as pq

from pipelines.states import (
    UnknownStateError,
    load_registry,
    normalise_name,
    registry_codes,
    registry_entry,
    resolve_state,
    resolve_state_code,
)

ROOT = Path(__file__).resolve().parent.parent

# Every upstream spelling present in the four ingested DataMeet inputs.
UPSTREAM_SPELLINGS = {
    "UTTARKHAND": "UK",
    "Uttarakhand": "UK",
    "UTTARANCHAL": "UK",
    "ORISSA": "OR",
    "Odisha": "OR",
    "Arunanchal Pradesh": "AR",
    "ARUNACHAL PRADESH": "AR",
    "Delhi  & NCR": "DL",
    "NCT of Delhi": "DL",
    "DELHI": "DL",
    "Jammu and Kashmir": "JK",
    "JAMMU & KASHMIR": "JK",
    "Andaman & Nicobar Island": "AN",
    "Andaman & Nicobar": "AN",
    "Dadara & Nagar Havelli": "DN",
    "Dadra & Nagar Haveli": "DN",
    "Daman & Diu": "DD",
    "PUDUCHERRY": "PY",
    "Telangana": "TG",
    "Keralam": "KL",
    "KERALA": "KL",
}


class TestRegistry(unittest.TestCase):
    def test_registry_is_internally_consistent(self) -> None:
        # load_registry raises on duplicate codes or aliases claimed by two states.
        data = load_registry()
        self.assertEqual(len(data["states"]), len(registry_codes()))
        for entry in data["states"]:
            self.assertEqual(entry["state_code"], entry["state_code"].upper())
            self.assertIn(entry["unit_type"], ("state", "ut"))
            self.assertIn("codes", entry)

    def test_unverified_codes_are_null_not_invented(self) -> None:
        for entry in load_registry()["states"]:
            self.assertIsNone(entry["codes"]["lgd"], entry["state_code"])
            self.assertIsNone(entry["codes"]["eci"], entry["state_code"])

    def test_pilot_codes_match_repo_directories(self) -> None:
        for code in ("UP", "UK"):
            self.assertIn(code, registry_codes())
            self.assertTrue((ROOT / "boundaries" / code.lower()).is_dir())
        self.assertEqual(registry_entry("UK")["name_en"], "Uttarakhand")
        self.assertEqual(registry_entry("UK")["codes"]["iso_3166_2"], "IN-UT")


class TestResolver(unittest.TestCase):
    def test_every_upstream_spelling_resolves(self) -> None:
        for raw, expected in UPSTREAM_SPELLINGS.items():
            self.assertEqual(resolve_state_code(raw), expected, raw)

    def test_double_space_and_ampersand_normalise(self) -> None:
        self.assertEqual(normalise_name("Delhi  & NCR"), "DELHI AND NCR")
        self.assertEqual(normalise_name("Jammu & Kashmir"), normalise_name("Jammu and Kashmir"))

    def test_unknown_name_raises_rather_than_passing_through(self) -> None:
        with self.assertRaises(UnknownStateError):
            resolve_state_code("Bundelkhand")
        with self.assertRaises(UnknownStateError):
            resolve_state_code("")

    def test_telangana_before_formation_is_a_date_conflict(self) -> None:
        early = resolve_state("Telangana", "36", date(2008, 5, 19))
        self.assertEqual(early.state_code, "TG")
        self.assertTrue(early.date_conflict)
        later = resolve_state("Telangana", "36", date(2019, 5, 1))
        self.assertFalse(later.date_conflict)

    def test_post_bifurcation_ap_code_is_a_code_conflict(self) -> None:
        # The DataMeet PC file carries state code 37 for Andhra Pradesh; Census 2011 is 28.
        conflict = resolve_state("Andhra Pradesh", "37", date(2008, 5, 19))
        self.assertEqual(conflict.state_code, "AP")
        self.assertTrue(conflict.code_conflict)
        self.assertFalse(resolve_state("Andhra Pradesh", "28", date(2008, 5, 19)).code_conflict)

    def test_beyond_line_of_control_code_is_not_a_conflict(self) -> None:
        resolved = resolve_state("Jammu and Kashmir", "99", date(2001, 3, 1))
        self.assertEqual(resolved.state_code, "JK")
        self.assertFalse(resolved.code_conflict)

    def test_merged_uts_are_dated(self) -> None:
        self.assertFalse(resolve_state("Daman & Diu", None, date(2011, 3, 1)).date_conflict)
        self.assertTrue(resolve_state("Daman & Diu", None, date(2021, 1, 1)).date_conflict)


class TestIngestedLayers(unittest.TestCase):
    def test_no_layer_holds_a_state_name_in_state_code(self) -> None:
        known = registry_codes()
        layers = sorted((ROOT / "boundaries").glob("*/*.parquet"))
        self.assertTrue(layers, "no GeoParquet layers found")
        for path in layers:
            if "crosswalk" in path.name:
                continue
            table = pq.read_table(path, columns=["state_code"])
            bad = {c for c in table["state_code"].to_pylist() if c not in known}
            self.assertEqual(bad, set(), f"{path.name} holds non-registry state codes")

    def test_uttarakhand_is_one_code_across_ac_and_pc(self) -> None:
        ac = pq.read_table(ROOT / "boundaries" / "in" / "in_ac_2008.parquet", columns=["state_code"])
        pc = pq.read_table(ROOT / "boundaries" / "in" / "in_pc_2008.parquet", columns=["state_code"])
        ac_codes = ac["state_code"].to_pylist()
        pc_codes = pc["state_code"].to_pylist()
        # Previously "UTTARKHAND" in the AC file and "Uttarakhand" in the PC file.
        self.assertEqual(ac_codes.count("UK"), 70)
        self.assertEqual(pc_codes.count("UK"), 5)

    def test_national_ac_entity_ids_are_unique(self) -> None:
        table = pq.read_table(
            ROOT / "boundaries" / "in" / "in_ac_2008.parquet", columns=["entity_id"]
        )
        ids = table["entity_id"].to_pylist()
        self.assertEqual(len(ids), len(set(ids)))

    def test_conflicts_are_recorded_for_the_dashboard(self) -> None:
        path = ROOT / "boundaries" / "in" / "state_conflicts.json"
        self.assertTrue(path.exists(), "run python -m pipelines.ingest_national")
        conflicts = json.loads(path.read_text(encoding="utf-8"))
        flagged = {(c["state_code"], c["layer_id"]) for c in conflicts}
        # AP carries upstream state code 37 where Census 2011 says 28: a real
        # code-system variance, still worth flagging.
        self.assertIn(("AP", "in-pc-2008"), flagged)
        # Telangana is no longer a conflict: the PC layer resolves state as of its
        # 2019 attribution date, so TG is correct for that file.
        self.assertNotIn(("TG", "in-pc-2008"), flagged)

    def test_pc_rows_record_their_state_attribution_date(self) -> None:
        table = pq.read_table(
            ROOT / "boundaries" / "in" / "in_pc_2008.parquet", columns=["official_codes"]
        )
        codes = [json.loads(c) for c in table["official_codes"].to_pylist()]
        self.assertTrue(all(c.get("state_attribution_as_of") == "2019-01-01" for c in codes))


if __name__ == "__main__":
    unittest.main()
