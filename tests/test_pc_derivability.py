"""Tests for why the pre-2008 parliamentary map stops at sixteen states.

The absence of a parliamentary layer for seven states looks like a missing
file, because a parliamentary seat of this era IS a list of assembly seats
and the assembly layer covers thirty states. It is not a missing file. These
tests hold the measurement that says so, and the shape of the claim: that the
sixteen states present are exactly the ones whose assembly numbering survived.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "pc_1976_derivability.json"
REGISTER = ROOT / "docs" / "register.json"


@unittest.skipUnless(REPORT.exists(), "run pipelines/audit_pc_derivability.py")
class TestTheMeasurement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(REPORT.read_text(encoding="utf-8"))
        cls.states = cls.report["states"]

    def test_it_covers_every_state_the_order_names(self):
        self.assertEqual(self.report["states_in_the_order"], len(self.states))
        self.assertEqual(self.report["states_in_the_layer"], 16)
        self.assertEqual(self.report["states_absent"], 7)

    def test_the_absent_states_are_the_ones_expected(self):
        absent = sorted(s for s, b in self.states.items()
                        if not b["in_the_geometry_layer"])
        self.assertEqual(absent, ["AR", "BR", "DL", "GDD", "JK", "MP", "UP"])

    def test_every_absent_state_names_its_obstacle(self):
        for state, block in self.states.items():
            if block["in_the_geometry_layer"]:
                continue
            with self.subTest(state=state):
                self.assertTrue(block["obstacle"])
                self.assertTrue(block["why"])

    def test_jammu_kashmir_cites_no_assembly_seats_at_all(self):
        """It delimits under its own Act, so there is nothing to dissolve."""
        self.assertEqual(self.states["JK"]["obstacle"], "no_assembly_seats_cited")
        self.assertEqual(self.states["JK"]["assembly_numbers_cited"], 0)

    def test_uttar_pradesh_keeps_none_of_its_1976_numbering(self):
        block = self.states["UP"]
        self.assertEqual(block["assembly_seats_keeping_number_and_name"], 0)
        self.assertEqual(block["obstacle"], "assembly_numbering_does_not_survive")

    def test_the_states_in_the_layer_are_the_ones_whose_numbering_held(self):
        """The claim the whole report rests on, checked rather than asserted."""
        for state, block in self.states.items():
            if not block["in_the_geometry_layer"]:
                continue
            total = block["assembly_seats_in_the_1976_order"]
            if not total:
                continue
            share = block["assembly_seats_keeping_number_and_name"] / total
            with self.subTest(state=state):
                self.assertGreater(
                    share, 0.5,
                    f"{state} is in the layer but keeps only {share:.0%} of its "
                    f"1976 assembly numbering, which would undermine the finding",
                )

    def test_it_states_what_building_anyway_would_cost(self):
        self.assertIn("worse than a gap", self.report["why_it_does_not"])
        self.assertIn("research-use", self.report["the_finding"])


@unittest.skipUnless(REGISTER.exists(), "run pipelines/build_register.py")
class TestTheRegisterCarriesIt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sheets = json.loads(REGISTER.read_text(encoding="utf-8"))["register"]

    def sheet(self, house, edition, state):
        for s in self.sheets:
            if (s["house"], s["edition"], s["state_key"]) == (house, edition, state):
                return s
        self.fail(f"no sheet for {house} {edition} {state}")

    def test_every_sheet_with_no_geometry_at_all_explains_itself(self):
        """Only the sheets that are still empty.

        This asserted all seven of the states missing from in-pc-pre2008,
        which was right when none of them had anything. Five now do: Uttar
        Pradesh, Bihar and Madhya Pradesh were partly dissolved, Jammu and
        Kashmir was built from its districts, and Arunachal Pradesh was
        carried back whole on deferred-delimitation evidence. An explanation
        of an absence does not belong on a sheet that is no longer absent --
        those sheets show their shortfall instead. Delhi and Goa, Daman and
        Diu are the two still empty.
        """
        for state in ("DL", "GDD"):
            sheet = self.sheet("pc", "1976", state)
            joined = " ".join(w["reason"] for w in sheet["why_no_geometry"])
            with self.subTest(state=state):
                self.assertFalse(sheet["geometry"])
                self.assertIn("cannot be dissolved from the assembly map", joined)

    def test_the_sheets_that_gained_geometry_show_a_shortfall_instead(self):
        for state in ("UP", "BR", "MP", "JK", "AR"):
            sheet = self.sheet("pc", "1976", state)
            joined = " ".join(w["reason"] for w in sheet["why_no_geometry"])
            with self.subTest(state=state):
                self.assertTrue(sheet["geometry"])
                self.assertNotIn("there is nothing to dissolve", joined)

    def test_the_reason_cites_the_report_it_was_measured_in(self):
        sheet = self.sheet("pc", "1976", "DL")
        sources = {w["from"] for w in sheet["why_no_geometry"]}
        self.assertIn("docs/pc_1976_derivability.json", sources)

    def test_a_plate_refusal_never_reaches_a_parliamentary_sheet(self):
        """The georeferenced plates are an assembly map; J&K's PC sheet had one."""
        for state in ("DL", "GJ", "JK", "KA", "MH"):
            sheet = self.sheet("pc", "1976", state) if any(
                s["state_key"] == state and s["house"] == "pc" and s["edition"] == "1976"
                for s in self.sheets
            ) else None
            if sheet is None:
                continue
            joined = " ".join(w["reason"] for w in sheet["why_no_geometry"])
            with self.subTest(state=state):
                self.assertNotIn("georeferenced cross-check refused", joined)

    def test_the_assembly_sheets_still_carry_their_refusals(self):
        """Narrowing the leak must not have removed the evidence entirely."""
        found = 0
        for sheet in self.sheets:
            if sheet["house"] != "ac" or sheet["edition"] != "1976":
                continue
            if any("georeferenced cross-check refused" in w["reason"]
                   for w in sheet["why_no_geometry"]):
                found += 1
        self.assertEqual(found, 5)


if __name__ == "__main__":
    unittest.main()
