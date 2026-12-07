"""Tests for the audit that says why there is no constituency map before 2008.

The audit's whole value is the direction of its error. A micro-unit word it
fails to recognise makes a constituency look reachable when it is not, so the
tests that matter here are the ones holding the loose vocabulary against the
damaged spellings the scans actually carry. Two of them are regression tests for
real misreadings this audit made before the vocabulary was widened: "Polioe
Stations" counted a West Bengal parliamentary seat as drawable from whole
districts, and the 2008 order's own "4. Premnagar" style hid 180 parliamentary
seats that are plainly lists of assembly constituencies.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipelines.audit_extent_resolvability import (
    AC_REFERENCE,
    DISTRICT_EDITIONS,
    MICRO,
    build,
    classify,
    composed_of_acs,
    finest_tier,
    nearest_district_layer,
    unit_tiers,
)

ROOT = Path(__file__).resolve().parents[1]


class TestTheTiersAreReadOffTheExtent(unittest.TestCase):
    def test_a_bare_whole_tahsil_is_a_sub_district(self):
        self.assertEqual(unit_tiers("Nuzvid taluk."), ["subdistrict"])

    def test_the_finest_tier_decides(self):
        tiers = unit_tiers("Ichapuram taluk; and Kolluru and Kanchili firkas "
                           "in Sompeta taluk.")
        self.assertIn("subdistrict", tiers)
        self.assertIn("micro", tiers)
        self.assertEqual(finest_tier(tiers), "micro")

    def test_an_empty_extent_is_not_reachable(self):
        verdict = classify("", "ac", "1976")
        self.assertEqual(verdict["verdict"], "no_extent_text")
        self.assertFalse(verdict["reachable"])

    def test_an_extent_with_no_recognised_unit_is_not_reachable(self):
        verdict = classify("Some prose the scanner destroyed", "ac", "1976")
        self.assertEqual(verdict["verdict"], "unclassified")
        self.assertFalse(verdict["reachable"])


class TestTheMicroUnitVocabularyToleratesTheOcr(unittest.TestCase):
    """Every one of these is a real string from the scans."""

    def test_the_abbreviations_the_orders_use(self):
        for text in ("L. Cs. 21-Rethuwa, 22-Ranipur in Handia tahsil",
                     "P.Cs. 32 to 35 in Hindoria RIC in Damoh tahsil",
                     "G. Ps. Bithwar, Ruppur in Bhabhua police station",
                     "Nadaun K.C. (excluding P.Cs. 9-Jangal-II)",
                     "Kanth T.A. and Amroha pargana",
                     "Patharia RIC, P.Cs. 26, 28 to 31",
                     "Mah pargana in Handia tahsil"):
            with self.subTest(text=text):
                self.assertTrue(MICRO.search(text), text)

    def test_police_station_survives_losing_the_word_police(self):
        # "Polioe Stations" counted a 1951 parliamentary seat as whole-district.
        for text in ("Qazole and Bumangola Polioe Stations of Malda District",
                     "Soro police station in Balasore subdivision",
                     "Bansihari police station (excluding Sirsi gram)"):
            with self.subTest(text=text):
                self.assertTrue(MICRO.search(text), text)

    def test_the_damaged_spellings_of_division_and_municipality(self):
        for text in ("Hadar Sub-diviaion of Midnapore District",
                     "Tamluk Hub-diviuion",
                     "Dharmavaram municipnlity",
                     "Visakhapatnam municipality"):
            with self.subTest(text=text):
                self.assertTrue(MICRO.search(text), text)

    def test_a_whole_tahsil_is_not_swept_up_as_a_micro_unit(self):
        for text in ("Nuzvid taluk.", "Ausa tahsil.", "Niwari tahsil."):
            with self.subTest(text=text):
                self.assertIsNone(MICRO.search(text), text)

    def test_naming_a_micro_unit_is_never_reachable(self):
        verdict = classify("Khandaghosh police station and Uchalan gram",
                           "ac", "1976")
        self.assertEqual(verdict["verdict"], "needs_revenue_micro_units")
        self.assertFalse(verdict["reachable"])


class TestAParliamentaryExtentIsAListOfAssemblyConstituencies(
        unittest.TestCase):
    def test_the_three_styles_the_orders_print(self):
        for text in ("(63) Narasapur, (64) Palacole, (65) Achanta",
                     "1-Sirpur, 5-Asifabad (ST), 6-Khanapur (ST)",
                     "4. Premnagar, 5. Bhatgaon, 6. Pratappur (ST)",
                     "160 Sarvagnanagar, 161 C.V. Raman Nagar, 162 Shivaji"):
            with self.subTest(text=text):
                self.assertTrue(composed_of_acs(text), text)

    def test_one_reference_alone_is_not_a_list(self):
        self.assertFalse(composed_of_acs("Ward 6 in Hyderabad division"))

    def test_a_bare_number_style_needs_three_before_it_counts(self):
        self.assertFalse(composed_of_acs("Wards 6 and 8 in Hyderabad"))

    def test_it_is_reachable_only_when_that_editions_assembly_map_is_held(self):
        text = "1-Sirpur, 5-Asifabad (ST), 6-Khanapur (ST)"
        self.assertTrue(classify(text, "pc", "2008")["reachable"])
        self.assertFalse(classify(text, "pc", "1976")["reachable"])

    def test_the_composition_is_exact_when_it_is_reachable(self):
        verdict = classify("1-Sirpur, 5-Asifabad, 6-Khanapur", "pc", "2008")
        self.assertEqual(verdict["verdict"], "composed_of_acs")
        self.assertTrue(verdict["exact"])

    def test_an_assembly_extent_is_never_read_as_a_composition(self):
        verdict = classify("4. Premnagar, 5. Bhatgaon", "ac", "2008")
        self.assertNotEqual(verdict["verdict"], "composed_of_acs")


class TestWholeDistrictsAndWholeStates(unittest.TestCase):
    def test_a_district_list_at_the_orders_own_vintage_is_exact(self):
        verdict = classify("Districts of Darjeeling, Jalpaiguri and "
                           "Cooch-Behar.", "pc", "1951")
        self.assertEqual(verdict["verdict"], "whole_districts_only")
        self.assertTrue(verdict["exact"])
        self.assertEqual(verdict["drawn_from"], "in-district-1951")

    def test_a_district_list_off_vintage_is_reachable_but_not_exact(self):
        verdict = classify("Bankura District", "ac", "1976")
        self.assertTrue(verdict["reachable"])
        self.assertFalse(verdict["exact"])
        self.assertEqual(verdict["drawn_from"], "in-district-1971")
        self.assertIn("districts split between censuses", verdict["caveat"])

    def test_the_nearest_layer_never_post_dates_the_order(self):
        for edition, expected in (("1951", "1951"), ("1961", "1961"),
                                  ("1967", "1961"), ("1976", "1971"),
                                  ("2008", "2001")):
            with self.subTest(edition=edition):
                self.assertEqual(nearest_district_layer(edition), expected)
                self.assertIn(expected, DISTRICT_EDITIONS)

    def test_a_whole_state_seat_is_exact(self):
        verdict = classify("The entire area of the State of Mizoram",
                           "pc", "1976")
        self.assertEqual(verdict["verdict"], "the_whole_state")
        self.assertTrue(verdict["exact"])


class TestASubDistrictDissolveIsNeverCalledExact(unittest.TestCase):
    def test_it_is_reachable_but_flagged_an_anachronism(self):
        verdict = classify("Nuzvid taluk.", "ac", "1976")
        self.assertEqual(verdict["verdict"], "whole_subdistricts_only")
        self.assertTrue(verdict["reachable"])
        self.assertFalse(verdict["exact"])
        self.assertIn("2011 footprints", verdict["caveat"])

    def test_no_assembly_edition_reaches_anything_exactly(self):
        report = build()
        for edition, houses in report["editions"].items():
            if "ac" not in houses:
                continue
            with self.subTest(edition=edition):
                self.assertEqual(houses["ac"]["reachable_exactly"], 0,
                                 "an assembly map would be an approximation "
                                 "in every edition")


class TestTheFindingHolds(unittest.TestCase):
    """The numbers the report's prose asserts, checked against the report."""

    @classmethod
    def setUpClass(cls):
        cls.report = build()

    def test_every_edition_and_house_was_read(self):
        self.assertEqual(sorted(self.report["editions"]),
                         ["1951", "1961", "1967", "1976", "2008"])
        for edition, houses in self.report["editions"].items():
            with self.subTest(edition=edition):
                self.assertEqual(sorted(houses), ["ac", "pc"])

    def test_the_count_of_constituencies_read(self):
        self.assertEqual(self.report["constituencies_read"], 14634)

    def test_most_assembly_constituencies_need_revenue_micro_units(self):
        shares = {}
        for edition, houses in self.report["editions"].items():
            audited = houses["ac"]
            micro = audited["verdicts"].get("needs_revenue_micro_units", 0)
            shares[edition] = micro / audited["constituencies"]
        self.assertGreaterEqual(min(shares.values()), 0.70, shares)
        self.assertLessEqual(max(shares.values()), 0.92, shares)

    def test_the_prose_range_matches_the_measured_range(self):
        shares = []
        for houses in self.report["editions"].values():
            audited = houses["ac"]
            micro = audited["verdicts"].get("needs_revenue_micro_units", 0)
            shares.append(round(100 * micro / audited["constituencies"]))
        self.assertIn("Between 71 and 91 per cent",
                      self.report["the_finding"])
        self.assertEqual((min(shares), max(shares)), (71, 91), shares)

    def test_no_assembly_edition_is_mostly_reachable(self):
        for edition, houses in self.report["editions"].items():
            audited = houses["ac"]
            with self.subTest(edition=edition):
                self.assertLess(audited["share_reachable_at_best"], 0.30)

    def test_the_parliamentary_editions_before_2008_reach_nothing(self):
        for edition in ("1961", "1967", "1976"):
            audited = self.report["editions"][edition]["pc"]
            with self.subTest(edition=edition):
                self.assertEqual(audited["reachable_exactly"], 0)
                self.assertGreater(
                    audited["verdicts"].get("composed_of_acs", 0),
                    0.95 * audited["constituencies"],
                    "a parliamentary extent is a list of assembly seats")

    def test_the_counts_narrow_in_the_order_the_report_claims(self):
        self.assertGreaterEqual(self.report["reachable_at_best"],
                                self.report["drawable_as_described"])
        self.assertGreaterEqual(self.report["reachable_at_best"],
                                self.report["reachable_exactly"])

    def test_the_report_on_disk_matches_a_fresh_run(self):
        path = ROOT / "docs" / "extent_resolvability_report.json"
        self.assertTrue(path.exists(), "run pipelines/audit_extent_resolvability.py")
        on_disk = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(on_disk["constituencies_read"],
                         self.report["constituencies_read"])
        self.assertEqual(on_disk["reachable_at_best"],
                         self.report["reachable_at_best"])


if __name__ == "__main__":
    unittest.main()
