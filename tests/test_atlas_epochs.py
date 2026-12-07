"""Tests for the atlas's per-edition constituency files.

These files are the only part of the archive that is built to be SERVED. A
page is published; a parquet is not. So the first test here is the licence
one: nothing that may not be redistributed can reach viewer/seats, whatever
else goes wrong. After that the tests hold the things that make the page
honest rather than merely pretty -- that an edition says which states it
cannot draw and why, that a state drawn short says so, and that two readings
of one seat are never stacked into a single map.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEATS = ROOT / "viewer" / "seats"
INDEX = SEATS / "index.json"
REGISTER = ROOT / "docs" / "register.json"


def editions() -> list[dict]:
    return [
        json.loads(p.read_text(encoding="utf-8"))
        for p in sorted(SEATS.glob("*.json"))
        if p.name != "index.json"
    ]


class TestTheBuiltFilesAreNotCommitted(unittest.TestCase):
    def test_the_seat_files_are_gitignored(self):
        self.assertIn("viewer/seats/", (ROOT / ".gitignore").read_text(encoding="utf-8"))


@unittest.skipUnless(INDEX.exists(),
                     "run python -m pipelines.build_viewer_data --epochs")
class TestNothingRestrictedIsServed(unittest.TestCase):
    """The page is published. Everything in it must be redistributable."""

    @classmethod
    def setUpClass(cls):
        cls.editions = editions()
        cls.register = json.loads(REGISTER.read_text(encoding="utf-8"))

    def test_every_edition_declares_itself_redistributable(self):
        for ed in self.editions:
            with self.subTest(edition=(ed["house"], ed["edition"])):
                self.assertTrue(ed["every_layer_here_is_redistributable"])

    def test_every_drawn_layer_is_open_in_the_register(self):
        open_layers = {
            g["layer_id"]
            for sheet in self.register["register"]
            for g in sheet["geometry"]
            if g["sheet_status"] == "open_geometry"
        }
        for ed in self.editions:
            for licence in ed["licences"]:
                with self.subTest(layer=licence["layer_id"]):
                    self.assertIn(licence["layer_id"], open_layers)

    def test_no_restricted_layer_id_appears_anywhere_in_a_served_file(self):
        restricted = {
            g["layer_id"]
            for sheet in self.register["register"]
            for g in sheet["geometry"]
            if g["sheet_status"] in ("restricted_geometry", "draft_geometry")
        }
        self.assertTrue(restricted, "the register should know of restricted layers")
        for path in sorted(SEATS.glob("*.json")):
            if path.name == "index.json":
                continue
            payload = json.loads(path.read_text(encoding="utf-8"))
            served = json.dumps(
                {k: v for k, v in payload.items() if k not in ("not_drawn",)}
            )
            for layer_id in restricted:
                with self.subTest(file=path.name, layer=layer_id):
                    self.assertNotIn(layer_id, served)


@unittest.skipUnless(INDEX.exists(),
                     "run python -m pipelines.build_viewer_data --epochs")
class TestAnEditionSaysWhatItCannotDraw(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = json.loads(INDEX.read_text(encoding="utf-8"))
        cls.editions = {(e["house"], e["edition"]): e for e in editions()}

    def test_the_index_carries_the_metadata_but_not_the_geometry(self):
        for key, entry in self.index.items():
            with self.subTest(key=key):
                self.assertNotIn("features", entry)
                self.assertIn("not_drawn", entry)
                self.assertIn("licences", entry)

    def test_1976_draws_three_states_and_explains_the_rest(self):
        ed = self.editions[("ac", "1976")]
        self.assertEqual(sorted(ed["drawn"]["states"]), ["AS", "MN", "NL"])
        self.assertGreaterEqual(len(ed["not_drawn"]), 20)
        for absent in ed["not_drawn"]:
            with self.subTest(state=absent["state"]):
                self.assertTrue(
                    absent["why"] or absent["held_but_not_publishable"],
                    "a state left blank must carry either a reason or a layer "
                    "it cannot publish",
                )

    def test_every_reason_names_a_report_that_exists(self):
        for ed in self.editions.values():
            for absent in ed["not_drawn"]:
                for why in absent["why"]:
                    if why["from"].endswith(".json"):
                        with self.subTest(state=absent["state"]):
                            self.assertTrue((ROOT / why["from"]).exists(), why["from"])

    def test_a_state_held_but_unpublishable_gives_a_rebuild_command(self):
        seen = 0
        for ed in self.editions.values():
            for absent in ed["not_drawn"]:
                for held in absent["held_but_not_publishable"]:
                    seen += 1
                    with self.subTest(layer=held["layer_id"]):
                        self.assertTrue(held["rebuild"])
                        self.assertTrue(held["licence"])
        self.assertGreater(seen, 0)

    def test_gujarat_is_marked_short_at_2008_rather_than_drawn_as_whole(self):
        ed = self.editions[("ac", "2008")]
        short = {s["state"]: s for s in ed["drawn_but_incomplete"]}
        self.assertIn("GJ", short)
        self.assertEqual(short["GJ"]["missing"], 20)
        self.assertEqual(short["GJ"]["seats_named_by_the_order"], 182)


@unittest.skipUnless(INDEX.exists(),
                     "run python -m pipelines.build_viewer_data --epochs")
class TestTheGeometryIsWellFormed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.editions = {(e["house"], e["edition"]): e for e in editions()}

    def test_no_seat_is_drawn_twice(self):
        """Two witnesses of one seat must never be stacked into one map."""
        for key, ed in self.editions.items():
            seen = set()
            for f in ed["features"]:
                pair = (f["s"], f["n"])
                with self.subTest(edition=key, seat=pair):
                    self.assertNotIn(pair, seen)
                seen.add(pair)

    def test_the_second_witness_is_named_and_not_drawn(self):
        ed = self.editions[("ac", "2008")]
        spare = {a["state"]: a for a in ed["also_held"]}
        self.assertIn("UP", spare)
        self.assertIn("UK", spare)
        drawn_ids = {lic["layer_id"] for lic in ed["licences"]}
        for state, entry in spare.items():
            with self.subTest(state=state):
                self.assertNotIn(entry["layer_id"], drawn_ids)

    def test_the_counts_match_the_features(self):
        for key, ed in self.editions.items():
            with self.subTest(edition=key):
                self.assertEqual(ed["drawn"]["seats"], len(ed["features"]))
                self.assertEqual(
                    sorted({f["s"] for f in ed["features"]}),
                    sorted(ed["drawn"]["states"]),
                )

    def test_every_feature_has_a_ring_with_a_number_and_a_name(self):
        for key, ed in self.editions.items():
            for f in ed["features"]:
                with self.subTest(edition=key, seat=f.get("n")):
                    self.assertIsInstance(f["n"], int)
                    self.assertTrue(f["m"])
                    self.assertTrue(f["g"] and all(len(r) >= 6 for r in f["g"]))


class TestDegenerateGeometryIsDroppedNotCrashed(unittest.TestCase):
    """Two 2024 parliamentary seats are stored as GeometryCollections."""

    def test_polygons_in_keeps_the_polygon_and_drops_the_lines(self):
        from shapely.geometry import GeometryCollection, LineString, Polygon

        from pipelines.build_viewer_data import polygons_in

        square = Polygon([(0, 0), (0, 1), (1, 1), (1, 0)])
        mixed = GeometryCollection([square, LineString([(2, 2), (3, 3)])])
        self.assertEqual(len(polygons_in(mixed)), 1)
        self.assertEqual(polygons_in(LineString([(0, 0), (1, 1)])), [])
        self.assertEqual(polygons_in(square), [square])


if __name__ == "__main__":
    unittest.main()
