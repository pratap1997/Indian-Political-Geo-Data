"""Tests for the register.

The register's only claim is that nothing in it was written by hand, so the
tests hold three things: that every sheet's status follows from what the
archive actually holds, that every reason for a gap names the file it was
measured in, and that the register does not quietly improve the record --
by promoting a declared gap into a feature count, by setting a 1976 seat
total beside a post-2000 one without saying they are not comparable, or by
dropping an edition whose registers publish nothing.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipelines.build_register import STATUS_RANK, build

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "docs" / "register.json"
PAGE = ROOT / "docs" / "REGISTER.md"


class TestItIsGenerated(unittest.TestCase):
    def test_the_published_files_exist(self):
        self.assertTrue(REGISTER.exists(), "run pipelines/build_register.py")
        self.assertTrue(PAGE.exists(), "run pipelines/build_register.py")

    def test_the_page_says_it_is_generated(self):
        self.assertIn("Do not edit by hand", PAGE.read_text(encoding="utf-8"))

    def test_every_untracked_layer_has_a_fallback_or_the_register_shifts(self):
        """The guard this file should have had two commits earlier.

        A layer that is gitignored is absent in CI. Without an entry in
        COUNTS_WHEN_THE_LAYER_IS_ABSENT its counts collapse into one row
        under the manifest's own state code, the register grows a sheet, and
        the comparison below fails for a reason that has nothing to do with
        the change being tested. It has happened twice: once for
        in-ac-pre2008 and again for in-pc-pre2008-derived.
        """
        import yaml as _yaml

        from pipelines.build_register import COUNTS_WHEN_THE_LAYER_IS_ABSENT

        for mpath in sorted((ROOT / "boundaries").glob("*/manifest.yaml")):
            data = _yaml.safe_load(mpath.read_text(encoding="utf-8")) or {}
            for layer in data.get("layers", []):
                if layer.get("tracked", True) or not layer.get("file"):
                    continue
                if layer.get("unit_type") not in ("ac", "pc"):
                    continue   # only constituency layers become register sheets
                national = data.get("state_code") == "IN"
                if not national:
                    continue   # a state layer already collapses to its own state
                with self.subTest(layer=layer["layer_id"]):
                    self.assertIn(
                        layer["layer_id"], COUNTS_WHEN_THE_LAYER_IS_ABSENT,
                        f"{layer['layer_id']} is untracked and national: without a "
                        f"fallback the register differs between a clean checkout "
                        f"and a built one",
                    )

    def test_it_does_not_depend_on_layers_a_clean_checkout_lacks(self):
        """The published register must not change shape with what is on disk.

        in-ac-pre2008 is gitignored. When it is absent the per-state counts
        come from a committed report instead, and they have to be the same
        counts: a first version of this generator fell back to one lump under
        the manifest's own code, which collapsed 27 states' sheets into one
        row and made docs/register.json unreproducible in CI.
        """
        from pipelines.build_register import (
            COUNTS_WHEN_THE_LAYER_IS_ABSENT,
            per_state_from_report,
        )
        import pyarrow.parquet as pq
        import yaml as _yaml

        checked = 0
        for layer_id in COUNTS_WHEN_THE_LAYER_IS_ABSENT:
            from_report = per_state_from_report(layer_id)
            self.assertTrue(from_report, f"no fallback counts for {layer_id}")
            path = None
            for mpath in (ROOT / "boundaries").glob("*/manifest.yaml"):
                data = _yaml.safe_load(mpath.read_text(encoding="utf-8")) or {}
                for layer in data.get("layers", []):
                    if layer["layer_id"] == layer_id and layer.get("file"):
                        path = ROOT / layer["file"]
            if path is None or not path.exists():
                continue   # a clean checkout: nothing to compare against
            table = pq.read_table(path, columns=["state_code"])
            actual: dict[str, int] = {}
            for code in table["state_code"].to_pylist():
                key = (code or "UNKNOWN").strip().upper()
                actual[key] = actual.get(key, 0) + 1
            with self.subTest(layer=layer_id):
                self.assertEqual(from_report, actual)
            checked += 1
        if not checked:
            self.skipTest("no restricted layers built in this checkout")

    def test_the_published_file_matches_a_fresh_build(self):
        fresh = build()
        stored = json.loads(REGISTER.read_text(encoding="utf-8"))
        self.assertEqual(
            stored["sheets"], fresh["sheets"], "docs/register.json is stale; re-run the pipeline"
        )
        self.assertEqual(stored["totals"], fresh["totals"])


class TestEverySheetIsWellFormed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = build()
        cls.sheets = cls.report["register"]

    def test_every_status_is_one_of_the_declared_ones(self):
        for sheet in self.sheets:
            with self.subTest(sheet=sheet["state_key"]):
                self.assertIn(sheet["status"], STATUS_RANK)
                self.assertIn(sheet["status"], self.report["status_meanings"])

    def test_a_sheet_is_never_both_empty_and_counted(self):
        for sheet in self.sheets:
            if sheet["status"] == "nothing":
                self.assertFalse(sheet["text"])
                self.assertFalse(sheet["geometry"])

    def test_text_only_means_text_and_no_geometry(self):
        for sheet in self.sheets:
            if sheet["status"] == "text_only":
                with self.subTest(sheet=(sheet["edition"], sheet["state_key"])):
                    self.assertTrue(sheet["text"])
                    self.assertFalse(sheet["geometry"])

    def test_restricted_geometry_is_never_committed(self):
        for sheet in self.sheets:
            for layer in sheet["geometry"]:
                if layer["sheet_status"] == "restricted_geometry":
                    with self.subTest(layer=layer["layer_id"]):
                        self.assertFalse(layer["redistributable"])
                        self.assertFalse(layer["committed"])
                        self.assertTrue(
                            layer["rebuild"],
                            "a layer that is not committed must say how to rebuild it",
                        )

    def test_the_totals_add_up(self):
        self.assertEqual(sum(self.report["totals"].values()), self.report["sheets"])


class TestNoReasonIsWrittenByHand(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sheets = build()["register"]

    def test_every_reason_cites_a_file_that_exists(self):
        seen = 0
        for sheet in self.sheets:
            for why in sheet["why_no_geometry"]:
                seen += 1
                with self.subTest(reason=why["reason"]):
                    self.assertTrue(why["evidence"])
                    source = why["from"]
                    if source.endswith(".json"):
                        self.assertTrue((ROOT / source).exists(), source)
        self.assertGreater(seen, 50, "the register should be explaining many gaps")

    def test_every_cross_check_cites_a_file_that_exists(self):
        for sheet in self.sheets:
            for check in sheet["cross_checks"]:
                with self.subTest(sheet=sheet["state_key"]):
                    self.assertTrue((ROOT / check["from"]).exists(), check["from"])


class TestItDoesNotImproveTheRecord(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = build()
        cls.sheets = cls.report["register"]

    def by_key(self, house, edition, state):
        for sheet in self.sheets:
            if (sheet["house"], sheet["edition"], sheet["state_key"]) == (house, edition, state):
                return sheet
        self.fail(f"no sheet for {house} {edition} {state}")

    def test_a_declared_gap_reports_no_features(self):
        """up-ac-1976-undivided asserts 425 missing seats, and holds none."""
        for sheet in self.sheets:
            for layer in sheet["geometry"]:
                if layer["sheet_status"] == "declared_gap":
                    with self.subTest(layer=layer["layer_id"]):
                        self.assertIsNone(layer["features"])
                        self.assertIsNotNone(layer["seats_the_gap_covers"])

    def test_the_2000_reorganisations_are_marked_not_comparable(self):
        """A 1976 total beside a post-2000 one needs the law that split them."""
        for code in ("BR", "MP", "UP"):
            sheet = self.by_key("ac", "1976", code)
            reasons = " ".join(w["reason"] + w["evidence"] for w in sheet["why_no_geometry"])
            with self.subTest(code=code):
                self.assertIn("not comparable", reasons)
                self.assertIn("2000", reasons)

    def test_a_state_the_order_never_named_is_flagged(self):
        """Chhattisgarh has geometry on the 1976 sheet and no 1976 existence."""
        sheet = self.by_key("ac", "1976", "CT")
        self.assertTrue(sheet["geometry"])
        self.assertFalse(sheet["text"])
        self.assertIn("names no such state", sheet["polity_is_an_anachronism"]["reason"])

    def test_the_2008_shortfall_surfaces_without_being_told(self):
        """Gujarat's 20 missing seats fall out of the register's own comparison."""
        sheet = self.by_key("ac", "2008", "GJ")
        self.assertEqual(sheet["counts_differ"]["delta"], -20)
        self.assertIn("GJ | `open_geometry` short 20", PAGE.read_text(encoding="utf-8"))

    def test_a_georeference_refusal_stays_on_the_edition_it_measured(self):
        """It is evidence about the pre-2008 plates, not about 1961."""
        for edition in ("1951", "1961", "1967", "2008"):
            for code in ("GJ", "KA", "MH", "DL", "JK"):
                for house in ("ac", "pc"):
                    match = [
                        s
                        for s in self.sheets
                        if (s["house"], s["edition"], s["state_key"]) == (house, edition, code)
                    ]
                    for sheet in match:
                        joined = " ".join(w["reason"] for w in sheet["why_no_geometry"])
                        with self.subTest(edition=edition, code=code, house=house):
                            self.assertNotIn("georeferenced cross-check refused", joined)

    def test_an_edition_that_publishes_nothing_still_appears(self):
        """1951's Order and all of 1953 were read, measured and withheld."""
        withheld = self.report["registers_that_publish_nothing"]
        editions = {w["edition"] for w in withheld}
        self.assertIn("1953", editions)
        self.assertIn("1951", editions)
        page = PAGE.read_text(encoding="utf-8")
        self.assertIn("## 1953", page)
        for entry in withheld:
            with self.subTest(file=entry["file"]):
                self.assertIn(entry["file"], page)


if __name__ == "__main__":
    unittest.main()
