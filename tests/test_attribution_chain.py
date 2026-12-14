"""Tests that the acknowledgements this archive owes are recorded.

Some sources here are not redistributable but may be quoted, and their terms
ask to be named when they are. That obligation is easy to lose: the geometry
is never published, so nothing obvious fails if the credit goes missing,
while the register and the coverage tables quote those sources' figures on
every build.
"""

from __future__ import annotations

import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
LICENSING = ROOT / "docs" / "LICENSING.md"


def sources() -> dict:
    data = yaml.safe_load(
        (ROOT / "sources" / "in" / "sources.yaml").read_text(encoding="utf-8"))
    return {s["source_id"]: s for s in data["sources"]}


class TestThePre2008ChainNamesItsOrigin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = sources()

    def test_both_layers_cite_the_commission_upstream(self):
        for sid in ("sukhtankar-patnam-pre2008-ac", "sukhtankar-patnam-pre2008-pc"):
            entry = self.sources[sid]
            with self.subTest(source=sid):
                self.assertEqual(entry["upstream_source_id"], "eci-gis-ac-pre2008")
                self.assertEqual(entry["upstream_publisher"],
                                 "Election Commission of India")

    def test_the_attribution_names_both_the_authors_and_the_commission(self):
        for sid in ("sukhtankar-patnam-pre2008-ac", "sukhtankar-patnam-pre2008-pc"):
            owed = self.sources[sid]["attribution_required"]
            with self.subTest(source=sid):
                self.assertIn("Sukhtankar", owed)
                self.assertIn("Election Commission of India", owed)
                self.assertIn("eci.nic.in", owed)

    def test_the_upstream_claim_is_evidenced_not_asserted(self):
        evidence = self.sources["sukhtankar-patnam-pre2008-ac"]["upstream_evidence"]
        self.assertIn("403 of 403", evidence)
        self.assertIn("not assumed", evidence)

    def test_citing_the_commission_did_not_make_anything_publishable(self):
        """The point of the citation is credit, not permission."""
        for sid in ("sukhtankar-patnam-pre2008-ac", "sukhtankar-patnam-pre2008-pc",
                    "eci-gis-ac-pre2008"):
            with self.subTest(source=sid):
                self.assertFalse(self.sources[sid]["redistributable"])

    def test_the_upstream_source_itself_is_registered(self):
        self.assertIn("eci-gis-ac-pre2008", self.sources)


class TestTheLicensingDocCarriesTheObligations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = LICENSING.read_text(encoding="utf-8")

    def test_it_lists_the_commission(self):
        self.assertIn("Election Commission of India Website http://eci.nic.in",
                      self.text)

    def test_it_says_the_obligation_survives_into_quoted_figures(self):
        self.assertIn("quoted", self.text)
        self.assertIn("register", self.text)

    def test_it_names_the_other_credited_publishers(self):
        for who in ("Survey of India", "India State Stories", "Deepesh Gulgulia"):
            with self.subTest(who=who):
                self.assertIn(who, self.text)

    def test_it_distinguishes_quotation_from_reproduction(self):
        self.assertIn("does not grant reproduction", self.text)

    def test_every_source_it_credits_is_a_real_source_id(self):
        known = set(sources())
        for sid in ("eci-gis-ac-pre2008", "nwic-soi-village-boundaries",
                    "nwic-soi-district-boundaries", "ramseraph-historical-districts",
                    "boundaries-in-pre2008-georeferenced"):
            with self.subTest(source=sid):
                self.assertIn(sid, known)
                self.assertIn(sid, self.text)


if __name__ == "__main__":
    unittest.main()
