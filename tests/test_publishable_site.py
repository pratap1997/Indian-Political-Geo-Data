"""Tests for the filter that decides what may be published.

Publishing is the one irreversible thing this archive does. A parquet with
the wrong licence sits on a disk; a site with the wrong licence is on the
internet. So these tests are about refusal: that the six district years with
no redistribution right are named and excluded, that every credit traces to a
source that grants one, and that the index served to the page lists only the
years that are actually there.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import yaml

from pipelines.build_publishable_site import (
    NotPublishable,
    build,
    credits_for,
)

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
VIEWER = ROOT / "viewer"


def sources() -> dict:
    out = {}
    for path in sorted((ROOT / "sources").glob("*/sources.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for src in data.get("sources", []):
            out[src["source_id"]] = src
    return out


class TestItRefusesWhatItMayNotPublish(unittest.TestCase):
    def test_a_source_without_a_redistribution_right_is_refused(self):
        restricted = [
            sid for sid, src in sources().items() if not src.get("redistributable")
        ]
        self.assertTrue(restricted, "the archive should hold restricted sources")
        for sid in restricted[:5]:
            with self.subTest(source=sid):
                with self.assertRaises(NotPublishable):
                    credits_for({sid})

    def test_an_unknown_source_is_refused_rather_than_skipped(self):
        with self.assertRaises(NotPublishable):
            credits_for({"not-a-source-in-this-archive"})

    def test_every_credit_is_redistributable(self):
        known = sources()
        for credit in credits_for({"datameet-maps-in-ac-2008"}):
            for sid in credit["source_ids"]:
                self.assertTrue(known[sid]["redistributable"])


@unittest.skipUnless((VIEWER / "seats" / "index.json").exists(),
                     "run python -m pipelines.build_viewer_data --epochs")
class TestTheBuiltSite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = build()

    def test_the_site_is_gitignored(self):
        self.assertIn("site/", (ROOT / ".gitignore").read_text(encoding="utf-8"))

    def test_no_restricted_district_year_is_published(self):
        """1941-1991 are digitised from an atlas and may not be redistributed."""
        for year in (1941, 1951, 1961, 1971, 1981, 1991):
            with self.subTest(year=year):
                self.assertFalse((SITE / "districts" / f"{year}.json").exists())

    def test_a_refusal_is_recorded_by_name_not_silently_dropped(self):
        index = VIEWER / "districts" / "index.json"
        if not index.exists():
            self.skipTest("no district years built")
        restricted = [
            y for y, e in json.loads(index.read_text(encoding="utf-8")).items()
            if e.get("restricted")
        ]
        if not restricted:
            self.skipTest("this checkout has no restricted years built")
        refused = {r["file"] for r in self.manifest["refused"]}
        for year in restricted:
            with self.subTest(year=year):
                self.assertIn(f"districts/{year}.json", refused)

    def test_the_district_index_lists_only_what_is_served(self):
        served = SITE / "districts" / "index.json"
        if not served.exists():
            self.skipTest("no district years built")
        for year in json.loads(served.read_text(encoding="utf-8")):
            with self.subTest(year=year):
                self.assertTrue((SITE / "districts" / f"{year}.json").exists())

    def test_the_page_and_its_data_are_all_there(self):
        for name in ("index.html", "india.json", "seats/index.json", "ATTRIBUTION.md"):
            with self.subTest(file=name):
                self.assertTrue((SITE / name).exists())

    def test_attribution_names_every_publisher_once(self):
        credits = self.manifest["attribution_is_a_condition"]
        publishers = [c["publisher"] for c in credits]
        self.assertEqual(len(publishers), len(set(publishers)))
        self.assertTrue(any("DataMeet" in p for p in publishers))

    def test_the_attribution_page_says_what_is_deliberately_absent(self):
        text = (SITE / "ATTRIBUTION.md").read_text(encoding="utf-8")
        self.assertIn("Administrative Atlas of India", text)
        self.assertIn("research-use", text)


if __name__ == "__main__":
    unittest.main()
