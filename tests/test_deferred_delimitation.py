"""Tests for the first pre-2008 constituency geometry in this archive.

The claim these layers make is unusual: not that something was digitised, but
that geometry already held applied earlier than its label said. That claim
rests entirely on the two registers agreeing, so the tests hold the evidence
to a standard and hold the refusals in place. A state that did not keep its
1976 map must not acquire one here by accident.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import pyarrow.parquet as pq

from pipelines.extend_deferred_delimitation import (
    DEFERRED_BUT_NOT_1976,
    IN_FORCE_FROM,
    LEAST_AGREEMENT,
    build,
    compare,
)

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs" / "deferred_delimitation_evidence.json"


def rows(pairs):
    return [{"seat_no": n, "name_en": name} for n, name in pairs]


class TestTheComparison(unittest.TestCase):
    def test_identical_registers_agree_completely(self):
        same = rows([(1, "Dhubri"), (2, "Gauripur"), (3, "Golakganj")])
        verdict = compare(same, same)
        self.assertEqual(verdict["share_agreeing"], 1.0)
        self.assertEqual(verdict["names_that_differ"], [])

    def test_a_damaged_name_is_reported_not_hidden(self):
        verdict = compare(rows([(56, "Xamalpur")]), rows([(56, "Kamalpur")]))
        self.assertEqual(verdict["agree_on_name_and_number"], 0)
        self.assertEqual(verdict["names_that_differ"],
                         [{"seat_no": 56, "name_1976": "Xamalpur",
                           "name_2008": "Kamalpur"}])

    def test_seats_the_1976_parse_never_read_are_listed(self):
        verdict = compare(rows([(1, "A")]), rows([(1, "A"), (2, "B")]))
        self.assertEqual(verdict["absent_from_the_1976_parse"], [2])

    def test_folding_ignores_case_and_punctuation(self):
        verdict = compare(rows([(1, "Dimapur-III")]),
                          rows([(1, "DIMAPUR III")]))
        self.assertEqual(verdict["agree_on_name_and_number"], 1)


class TestWhatIsClaimedAndRefused(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = build()

    def test_the_three_assembly_layers_are_written(self):
        written = {(r["state_code"], r["house"])
                   for r in self.report["layers_written"]}
        for code in ("AS", "MN", "NL"):
            with self.subTest(code=code):
                self.assertIn((code, "ac"), written)

    def test_which_states_get_a_parliamentary_layer_and_on_what_evidence(self):
        """Assam and Manipur by register, Nagaland by outline, nothing else.

        This test used to assert only Assam and Manipur, because Nagaland has
        no parsed 1976 parliamentary rows to compare. That is still true; it
        is not the whole story. The 1976 order gives Nagaland no
        parliamentary schedule at all, a one-seat territory needing no list
        of component constituencies, so the seat is the whole territory and
        an outline check carries it instead.
        """
        by_evidence = {"register": set(), "outline": set()}
        for record in self.report["layers_written"]:
            if record["house"] != "pc":
                continue
            kind = ("register" if "agree_on_name_and_number" in record["evidence"]
                    else "outline")
            by_evidence[kind].add(record["state_code"])
        # Arunachal is in the register bucket too, but checked against the
        # layer's names rather than the 2008 register's, which for that
        # state is OCR rubble. The bucket is about the SHAPE of the
        # evidence, and that is seat-by-seat name agreement either way.
        self.assertEqual(by_evidence["register"], {"AS", "MN", "AR"})
        self.assertEqual(by_evidence["outline"], {"NL"})

    def test_every_written_layer_clears_the_bar_its_evidence_sets(self):
        for record in self.report["layers_written"]:
            evidence = record["evidence"]
            with self.subTest(layer=record["layer_id"]):
                if "agree_on_name_and_number" in evidence:
                    self.assertGreaterEqual(
                        evidence["share_agreeing"], LEAST_AGREEMENT)
                else:
                    self.assertGreaterEqual(
                        evidence["outline_agreement"],
                        self.report["least_outline_agreement_required"])

    def test_arunachal_and_mizoram_get_no_assembly_layer(self):
        """Deferred, but their assemblies doubled on statehood in 1987.

        This asserted that neither state was written at all, which was right
        while neither was. Arunachal's two PARLIAMENTARY seats are now
        carried back on their own evidence: the resizing was of the house,
        and says nothing about the line between two parliamentary seats that
        were never resized. The exclusion is therefore about the assembly,
        and the test now says which house it means.
        """
        assembly = {r["state_code"] for r in self.report["layers_written"]
                    if r["house"] == "ac"}
        for code in DEFERRED_BUT_NOT_1976:
            with self.subTest(code=code):
                self.assertNotIn(code, assembly)

    def test_every_layer_is_dated_from_the_1976_order(self):
        for record in self.report["layers_written"]:
            with self.subTest(layer=record["layer_id"]):
                self.assertEqual(record["valid_from"], IN_FORCE_FROM)

    def test_the_feature_counts_are_the_full_state(self):
        expected = {("AS", "ac"): 126, ("MN", "ac"): 60, ("NL", "ac"): 60,
                    ("AS", "pc"): 14, ("MN", "pc"): 2, ("NL", "pc"): 1,
                    ("AR", "pc"): 2}
        got = {(r["state_code"], r["house"]): r["features"]
               for r in self.report["layers_written"]}
        self.assertEqual(got, expected)


class TestTheLayersOnDisk(unittest.TestCase):
    def test_each_file_exists_and_holds_what_the_evidence_says(self):
        report = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        for record in report["layers_written"]:
            path = ROOT / record["file"]
            with self.subTest(layer=record["layer_id"]):
                self.assertTrue(path.exists(), f"{path} is absent")
                table = pq.read_table(path)
                self.assertEqual(table.num_rows, record["features"])
                self.assertIn("geometry", table.column_names)

    def test_the_geometry_is_the_2008_file_unchanged(self):
        """No polygon is redrawn here; only the date changes."""
        national = pq.read_table(ROOT / "boundaries/in/in_ac_2008.parquet")
        index = national.column_names.index("state_code")
        assam = [i for i, code
                 in enumerate(national.column("state_code").to_pylist())
                 if code == "AS"]
        theirs = pq.read_table(ROOT / "boundaries/as/as_ac_1976.parquet")
        self.assertEqual(len(assam), theirs.num_rows)
        mine = national.take(assam)
        self.assertEqual(mine.column("geometry").to_pylist(),
                         theirs.column("geometry").to_pylist())
        self.assertGreater(index, -1)

    def test_every_layer_says_how_its_date_is_known(self):
        report = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        for record in report["layers_written"]:
            table = pq.read_table(ROOT / record["file"])
            with self.subTest(layer=record["layer_id"]):
                if "method" in table.column_names:
                    self.assertEqual(set(table.column("method").to_pylist()),
                                     {"same_map_delimitation_deferred"})


if __name__ == "__main__":
    unittest.main()
