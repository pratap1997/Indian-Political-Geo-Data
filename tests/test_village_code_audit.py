"""Tests for the village code audit, and the field it renamed.

A field called lgd_something invites a national join. One of these was not a
national code and had been called one on 644,504 rows. The rename is only
half the fix: without a measurement that can be re-run, the next person has
no way to know which of the remaining fields they can safely join on.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "docs" / "village_code_audit.json"
PIPELINE = ROOT / "pipelines" / "ingest_nwic_villages.py"


class TestTheMisnamedFieldIsGone(unittest.TestCase):
    def test_the_pipeline_no_longer_emits_lgd_block_code(self):
        source = PIPELINE.read_text(encoding="utf-8")
        self.assertNotIn('"lgd_block_code"', source)
        self.assertIn('"block_code_within_state"', source)

    def test_the_reason_is_recorded_where_the_field_is_written(self):
        source = PIPELINE.read_text(encoding="utf-8")
        self.assertIn("1,101 distinct values", source)
        self.assertIn("silently merges blocks", source)

    def test_no_other_pipeline_still_writes_it(self):
        for path in (ROOT / "pipelines").glob("*.py"):
            with self.subTest(pipeline=path.name):
                self.assertNotIn('"lgd_block_code"', path.read_text(encoding="utf-8"))


@unittest.skipUnless(AUDIT.exists(),
                     "run python -m pipelines.ingest_nwic_villages --audit-codes")
class TestTheAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads(AUDIT.read_text(encoding="utf-8"))
        cls.fields = cls.audit["fields"]

    def test_it_says_why_a_bad_join_is_invisible(self):
        self.assertIn("silently merges", self.audit["why_this_matters"])

    def test_the_district_code_is_national(self):
        block = self.fields["lgd_district_code"]
        self.assertTrue(block["national"])
        self.assertEqual(block["codes_in_more_than_one_state"], 0)

    def test_the_fields_that_collide_are_reported_as_colliding(self):
        """village and subdistrict codes are nearly but not entirely unique."""
        for field in ("lgd_village_code", "lgd_subdistrict_code"):
            with self.subTest(field=field):
                block = self.fields[field]
                self.assertGreater(block["codes_in_more_than_one_state"], 0)
                self.assertFalse(block["national"])
                self.assertTrue(block["example_collisions"])

    def test_an_empty_field_is_not_called_national(self):
        """The audit's first version called a field with no values national."""
        for field, block in self.fields.items():
            with self.subTest(field=field):
                if block["no_values_found"]:
                    self.assertFalse(block["national"])

    def test_every_field_was_actually_measured(self):
        for field, block in self.fields.items():
            with self.subTest(field=field):
                self.assertFalse(
                    block["no_values_found"],
                    f"{field} has no values: rebuild the village layers",
                )


if __name__ == "__main__":
    unittest.main()
