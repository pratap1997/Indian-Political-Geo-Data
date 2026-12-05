"""Tests for the central reorganisation Acts recorded in events/in/events.yaml.

validation/validate.py already checks the shape of every events file: that the
event_type is in the vocabulary, the source_id is known, effective_date exists
and order_date does not follow it. What is tested here is what that cannot see.

The recurring error in this material is confusing an Act's appointed day with
the date it was passed or assented to. Secondary sources do it constantly, and
a wrong appointed day would put a district in the wrong state for up to several
months, which is exactly the kind of quiet error a date-indexed archive exists
to prevent. So the dates that were confirmed against an Act's own text or its
commencement notification are pinned here, and every event is required to say
which of its dates were not confirmed rather than presenting a guess as settled.
"""

from __future__ import annotations

import unittest
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
EVENTS = ROOT / "events" / "in" / "events.yaml"
SOURCE_ID = "india-code-reorganisation-acts"

# Appointed days confirmed against the Act's own definitions section or its
# commencement notification. These are not to be edited without rechecking the
# Act itself - a secondary source is not sufficient to change one.
CONFIRMED_APPOINTED_DAYS = {
    "in-reorg-states-1956": date(1956, 11, 1),
    "in-reorg-bombay-1960": date(1960, 5, 1),
    "in-reorg-punjab-1966": date(1966, 11, 1),
    "in-reorg-himachal-1971": date(1971, 1, 25),
    "in-reorg-north-eastern-areas-1971": date(1972, 1, 21),
    "in-reorg-madhya-pradesh-2000": date(2000, 11, 1),
    "in-reorg-andhra-pradesh-2014": date(2014, 6, 2),
}

# Dates this project could not confirm. Each must say so in its evidence, so a
# reader is never left to assume a date is settled when it is not.
UNCONFIRMED = {
    "in-reorg-andhra-state-1953",
    "in-reorg-nagaland-1962",
    "in-reorg-sikkim-1975",
    "in-reorg-mizoram-1987",
    "in-reorg-arunachal-1987",
    "in-reorg-bihar-2000",
    "in-reorg-dnh-dd-merger-2020",
}


def load() -> list[dict]:
    data = yaml.safe_load(EVENTS.read_text(encoding="utf-8"))
    return data["events"]


def by_id() -> dict[str, dict]:
    return {e["event_id"]: e for e in load()}


class TestFileShape(unittest.TestCase):
    def test_scope_is_national(self) -> None:
        data = yaml.safe_load(EVENTS.read_text(encoding="utf-8"))
        self.assertEqual(data["state_code"], "IN")

    def test_every_event_cites_the_statute_source(self) -> None:
        for e in load():
            self.assertEqual(e["source_id"], SOURCE_ID, e["event_id"])

    def test_no_event_is_a_draft(self) -> None:
        for e in load():
            self.assertFalse(e["is_draft"], e["event_id"])

    def test_event_ids_are_unique(self) -> None:
        ids = [e["event_id"] for e in load()]
        self.assertEqual(len(ids), len(set(ids)))


class TestDates(unittest.TestCase):
    def test_confirmed_appointed_days(self) -> None:
        events = by_id()
        for eid, expected in CONFIRMED_APPOINTED_DAYS.items():
            with self.subTest(event=eid):
                self.assertIn(eid, events)
                self.assertEqual(
                    date.fromisoformat(events[eid]["effective_date"]),
                    expected,
                    f"{eid}: appointed day changed; recheck the Act, not a summary of it",
                )

    def test_assent_precedes_the_appointed_day(self) -> None:
        """The usual error is recording the assent date as the effective one."""
        for e in load():
            if not e.get("order_date"):
                continue
            with self.subTest(event=e["event_id"]):
                self.assertLess(
                    date.fromisoformat(e["order_date"]),
                    date.fromisoformat(e["effective_date"]),
                    f"{e['event_id']}: an Act cannot take effect before it is passed",
                )

    def test_the_himachal_act_is_of_1970_though_it_took_effect_in_1971(self) -> None:
        """A trap worth pinning: the Act is 53 of 1970, in force 25 January 1971."""
        e = by_id()["in-reorg-himachal-1971"]
        self.assertIn("53 of 1970", e["legal_order"])
        self.assertEqual(e["effective_date"], "1971-01-25")

    def test_the_three_reorganisations_of_2000_are_in_order(self) -> None:
        """Chhattisgarh, then Uttaranchal, then Jharkhand."""
        mp = by_id()["in-reorg-madhya-pradesh-2000"]
        bihar = by_id()["in-reorg-bihar-2000"]
        up = yaml.safe_load(
            (ROOT / "events" / "up" / "events.yaml").read_text(encoding="utf-8")
        )["events"]
        uk = next(e for e in up if e["event_id"] == "up-reorg-2000-uk-split")
        days = [
            date.fromisoformat(mp["effective_date"]),
            date.fromisoformat(uk["effective_date"]),
            date.fromisoformat(bihar["effective_date"]),
        ]
        self.assertEqual(days, sorted(days))
        self.assertEqual(days[0], date(2000, 11, 1))
        self.assertEqual(days[1], date(2000, 11, 9))


class TestEvidence(unittest.TestCase):
    def test_every_event_records_its_evidence(self) -> None:
        for e in load():
            with self.subTest(event=e["event_id"]):
                self.assertTrue(
                    str(e.get("evidence", "")).strip(),
                    f"{e['event_id']}: no evidence recorded for its dates",
                )

    def test_unconfirmed_events_say_so(self) -> None:
        events = by_id()
        for eid in UNCONFIRMED:
            with self.subTest(event=eid):
                evidence = events[eid]["evidence"]
                self.assertTrue(
                    "NOT CONFIRMED" in evidence or "DATES DISAGREE" in evidence,
                    f"{eid}: an unconfirmed date must be marked as such",
                )

    def test_confirmed_events_do_not_claim_uncertainty(self) -> None:
        events = by_id()
        for eid in CONFIRMED_APPOINTED_DAYS:
            with self.subTest(event=eid):
                self.assertNotIn("NOT CONFIRMED", events[eid]["evidence"])


class TestNoDoubleRecording(unittest.TestCase):
    """An Act belongs in exactly one file, or a date can be corrected in one place
    and left wrong in the other."""

    def test_the_state_level_acts_are_not_repeated_here(self) -> None:
        titles = " ".join(e["title"] for e in load()).lower()
        self.assertNotIn("uttar pradesh reorganisation", titles)
        self.assertNotIn("jammu and kashmir reorganisation", titles)

    def test_event_ids_do_not_collide_with_any_state_file(self) -> None:
        seen: set[str] = set()
        for path in sorted((ROOT / "events").glob("*/events.yaml")):
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            for e in data.get("events", []):
                eid = e["event_id"]
                self.assertNotIn(eid, seen, f"{eid} appears in more than one events file")
                seen.add(eid)


class TestAttributionIsNotFaked(unittest.TestCase):
    """District events must not be silently attached to these Acts.

    The district evolution tables normalise their state column to the modern
    state, so matching an event to an Act on state and year is unsafe. The
    pipeline must keep saying so, and must keep leaving legal_order unrecorded.
    """

    def test_the_pipeline_still_records_district_events_as_unrecorded(self) -> None:
        src = (ROOT / "pipelines" / "ingest_historical_districts.py").read_text(
            encoding="utf-8"
        )
        self.assertIn('"legal_order": "unrecorded"', src)

    def test_the_events_file_explains_why_it_does_not_link_them(self) -> None:
        text = EVENTS.read_text(encoding="utf-8")
        self.assertIn("modern state", text)
        self.assertIn("unrecorded", text)


if __name__ == "__main__":
    unittest.main()
