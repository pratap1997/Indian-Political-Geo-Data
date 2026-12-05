"""Tests for the viewer's per-year district files.

These files are built, not committed, so every test here has to pass on a
checkout where none of them exist. What matters most is the licence: six of
the eight years come from a source that grants no redistribution right, and
the viewer is the one place in this project where that data would be served to
someone else. A change that quietly publishes them is the failure to catch.

The second concern is honesty in the interface. Only 2011 is matched to the
2008 order's seats, so the year files must say which years are linked - a
viewer that cannot tell "matched and found nothing" from "never matched" shows
every 2001 district as unlinked, which reads as a failed join.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipelines.build_viewer_data import (
    DISTRICT_DIR,
    DISTRICT_SOURCE,
    DISTRICT_YEARS,
    HISTORICAL_SOURCE,
)

ROOT = Path(__file__).resolve().parent.parent
VIEWER = ROOT / "viewer" / "index.html"
INDEX = DISTRICT_DIR / "index.json"

# The years whose data may not be redistributed, derived the same way the
# builder derives it rather than restated, so the two cannot drift apart.
RESTRICTED_YEARS = tuple(y for y in DISTRICT_YEARS if y not in DISTRICT_SOURCE)


def year_payload(year: int) -> dict | None:
    path = DISTRICT_DIR / f"{year}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


class TestLicence(unittest.TestCase):
    def test_the_historical_years_are_marked_restricted(self) -> None:
        self.assertEqual(HISTORICAL_SOURCE[2], True)
        self.assertEqual(RESTRICTED_YEARS, (1941, 1951, 1961, 1971, 1981, 1991))

    def test_the_committed_years_are_not_restricted(self) -> None:
        for year, (_, _, restricted) in DISTRICT_SOURCE.items():
            with self.subTest(year=year):
                self.assertFalse(restricted)

    def test_the_viewer_district_directory_is_gitignored(self) -> None:
        ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("viewer/districts/", ignore)

    def test_built_files_carry_their_licence_and_publisher(self) -> None:
        checked = 0
        for year in DISTRICT_YEARS:
            payload = year_payload(year)
            if payload is None:
                continue
            checked += 1
            with self.subTest(year=year):
                self.assertTrue(payload["publisher"])
                self.assertTrue(payload["licence"])
                self.assertEqual(payload["restricted"], year in RESTRICTED_YEARS)
                if payload["restricted"]:
                    self.assertIn("India State Stories", payload["publisher"])
        if not checked:
            self.skipTest("no district year files built locally")

    def test_restricted_years_state_their_accuracy_caveat(self) -> None:
        checked = 0
        for year in RESTRICTED_YEARS:
            payload = year_payload(year)
            if payload is None:
                continue
            checked += 1
            with self.subTest(year=year):
                self.assertIn("km", payload["caveat"])
                self.assertIn("point-in-polygon", payload["caveat"])
        if not checked:
            self.skipTest("no historical year files built locally")


class TestSeatLinking(unittest.TestCase):
    def test_only_the_latest_year_is_linked_to_the_order(self) -> None:
        checked = 0
        for year in DISTRICT_YEARS:
            payload = year_payload(year)
            if payload is None:
                continue
            checked += 1
            with self.subTest(year=year):
                self.assertEqual(
                    payload["linked"],
                    year == 2011,
                    f"{year}: only 2011 is matched to the 2008 order",
                )
        if not checked:
            self.skipTest("no district year files built locally")

    def test_unlinked_years_carry_no_seat_counts(self) -> None:
        checked = 0
        for year in DISTRICT_YEARS:
            payload = year_payload(year)
            if payload is None or payload["linked"]:
                continue
            checked += 1
            with self.subTest(year=year):
                self.assertFalse(
                    any("a" in f for f in payload["features"]),
                    f"{year} is not linked, so no feature may carry a seat count",
                )
        if not checked:
            self.skipTest("no unlinked year files built locally")


class TestPayloadShape(unittest.TestCase):
    def test_unassigned_areas_are_flagged_and_counted_apart(self) -> None:
        checked = 0
        for year in DISTRICT_YEARS:
            payload = year_payload(year)
            if payload is None:
                continue
            checked += 1
            spare = [f for f in payload["features"] if f.get("u")]
            named = [f for f in payload["features"] if not f.get("u")]
            with self.subTest(year=year):
                self.assertEqual(len(spare), payload["unassigned"])
                self.assertEqual(len(named), payload["districts"])
        if not checked:
            self.skipTest("no district year files built locally")

    def test_historical_parent_only_on_historical_years(self) -> None:
        """2001 and 2011 would only repeat the modern state's own name."""
        for year, restricted in ((2011, False), (1941, True)):
            payload = year_payload(year)
            if payload is None:
                continue
            has_parent = any("h" in f for f in payload["features"])
            with self.subTest(year=year):
                self.assertEqual(has_parent, restricted)

    def test_every_feature_has_geometry_and_a_key(self) -> None:
        checked = 0
        for year in DISTRICT_YEARS:
            payload = year_payload(year)
            if payload is None:
                continue
            checked += 1
            keys = set()
            for f in payload["features"]:
                self.assertTrue(f["g"], f"{year}: a feature has no rings")
                self.assertTrue(f["m"], f"{year}: a feature has no name")
                keys.add((f["s"], f["n"]))
            with self.subTest(year=year):
                self.assertEqual(
                    len(keys),
                    len(payload["features"]),
                    f"{year}: two features share a key, so selection would be ambiguous",
                )
        if not checked:
            self.skipTest("no district year files built locally")

    def test_index_agrees_with_the_year_files(self) -> None:
        if not INDEX.exists():
            self.skipTest("no district index built locally")
        index = json.loads(INDEX.read_text(encoding="utf-8"))
        for year_text, entry in index.items():
            payload = year_payload(int(year_text))
            self.assertIsNotNone(payload, f"index lists {year_text} but no file exists")
            with self.subTest(year=year_text):
                self.assertEqual(entry["districts"], payload["districts"])
                self.assertEqual(entry["unassigned"], payload["unassigned"])
                self.assertEqual(entry["restricted"], payload["restricted"])


class TestViewerPage(unittest.TestCase):
    """The page must degrade to its old behaviour when no year files are served."""

    def setUp(self) -> None:
        self.html = VIEWER.read_text(encoding="utf-8")

    def test_the_slider_is_hidden_without_an_index(self) -> None:
        self.assertIn('yearsEl.classList.remove("on")', self.html)

    def test_the_page_falls_back_to_the_bundled_districts(self) -> None:
        """india.json carries 2011; without year files that is what is drawn."""
        self.assertIn("return p ? p.features : DATA.district;", self.html)

    def test_unassigned_areas_are_not_selectable(self) -> None:
        """They are territory, not districts, and must not be clickable."""
        self.assertIn('<path class="spare"', self.html)
        self.assertIn("if (f.u) {", self.html)

    def test_restricted_years_are_credited_on_screen(self) -> None:
        self.assertIn("Attribution is a condition of use", self.html)

    def test_the_page_does_not_hardcode_a_seat_link_for_every_year(self) -> None:
        self.assertIn("p.linked", self.html)


if __name__ == "__main__":
    unittest.main()
