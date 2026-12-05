"""Tests for the Survey of India village ingest.

The layers are checked against their manifests by validation/validate.py. What
is tested here is the handling that would be easy to get silently wrong: the
reprojection, the LGD codes, and the identity rule that keeps two same-named
villages apart.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import pyarrow.parquet as pq

from pipelines.ingest_nwic_villages import (
    GRADE,
    SOURCE_CRS,
    SOURCE_ID,
    TARGET_CRS,
    clean_props,
    slug,
    stable_uuid,
    text,
)

ROOT = Path(__file__).resolve().parent.parent
LAYERS = {
    "ap": ROOT / "boundaries" / "ap" / "ap_village_soi.parquet",
    "uk": ROOT / "boundaries" / "uk" / "uk_village_soi.parquet",
    "up": ROOT / "boundaries" / "up" / "up_village_soi.parquet",
}
# Generous envelopes: the test is that reprojection happened and landed in the
# right country, not a boundary survey.
BOUNDS = {
    "ap": (76.0, 85.5, 12.0, 20.0),
    "uk": (77.0, 81.5, 28.0, 31.8),
    "up": (76.5, 85.0, 23.0, 31.0),
}


def _table(code: str):
    path = LAYERS[code]
    return pq.read_table(path) if path.exists() else None


class TestReprojection(unittest.TestCase):
    def test_source_and_target_crs_are_declared(self) -> None:
        # The source ships a projected CRS. Ingesting it unreprojected would put
        # every village some hundreds of kilometres into the sea, so the two are
        # named explicitly rather than assumed.
        self.assertEqual(SOURCE_CRS, "EPSG:7755")
        self.assertEqual(TARGET_CRS, "EPSG:4326")

    def test_coordinates_are_degrees_in_the_right_place(self) -> None:
        from shapely import from_wkb

        for code, (w, e, s, n) in BOUNDS.items():
            t = _table(code)
            if t is None:
                self.skipTest(f"{code} village layer not built")
            geoms = [from_wkb(x) for x in t["geometry"].to_pylist()[:500]]
            for g in geoms:
                minx, miny, maxx, maxy = g.bounds
                self.assertTrue(w <= minx <= e and w <= maxx <= e, f"{code} lon {g.bounds}")
                self.assertTrue(s <= miny <= n and s <= maxy <= n, f"{code} lat {g.bounds}")

    def test_geoparquet_metadata_present(self) -> None:
        for code in LAYERS:
            t = _table(code)
            if t is None:
                continue
            self.assertIn(b"geo", t.schema.metadata or {})


class TestCodes(unittest.TestCase):
    def test_every_village_carries_an_lgd_code(self) -> None:
        for code in LAYERS:
            t = _table(code)
            if t is None:
                continue
            missing = sum(
                1 for raw in t["official_codes"].to_pylist()
                if not json.loads(raw).get("lgd_village_code")
            )
            self.assertEqual(missing, 0, f"{code}: {missing} villages without an LGD code")

    def test_code_scheme_is_declared_unverified(self) -> None:
        # The scheme was inferred by comparing against our census-coded layer,
        # not confirmed with the Ministry, and the column says so.
        t = _table("ap")
        if t is None:
            self.skipTest("ap layer not built")
        self.assertEqual(
            json.loads(t["official_codes"].to_pylist()[0])["code_scheme"],
            "lgd_unverified",
        )

    def test_producer_recorded_on_every_row(self) -> None:
        t = _table("ap")
        if t is None:
            self.skipTest("ap layer not built")
        agencies = {
            json.loads(raw)["src_agency"] for raw in t["official_codes"].to_pylist()
        }
        self.assertEqual(agencies, {"Survey of India (SOI)"})


class TestIdentity(unittest.TestCase):
    def test_ids_are_unique(self) -> None:
        for code in LAYERS:
            t = _table(code)
            if t is None:
                continue
            ids = t["entity_id"].to_pylist()
            self.assertEqual(len(ids), len(set(ids)), f"{code}: duplicate entity_id")

    def test_ids_are_deterministic(self) -> None:
        self.assertEqual(stable_uuid("UP:village:lgd:1"), stable_uuid("UP:village:lgd:1"))
        self.assertNotEqual(stable_uuid("UP:village:lgd:1"), stable_uuid("UP:village:lgd:2"))


class TestProvenance(unittest.TestCase):
    def test_grade_and_source_fixed(self) -> None:
        # Authority of the producer is not evidence about this particular file:
        # vintage is unpublished, so the layers stay at C.
        self.assertEqual(GRADE, "C")
        for code in LAYERS:
            t = _table(code)
            if t is None:
                continue
            self.assertEqual(set(t["grade"].to_pylist()), {"C"})
            self.assertEqual(set(t["source_id"].to_pylist()), {SOURCE_ID})
            self.assertEqual(set(t["unit_type"].to_pylist()), {"village"})


class TestPropertyHandling(unittest.TestCase):
    def test_keys_with_embedded_newlines_are_normalised(self) -> None:
        # The source really does ship keys like "total_households\n".
        self.assertEqual(
            clean_props({"total_households\n": 5, "Village": "x"}),
            {"total_households": 5, "village": "x"},
        )

    def test_blank_strings_become_none(self) -> None:
        self.assertIsNone(text(" "))
        self.assertIsNone(text(None))
        self.assertEqual(text(" Guntur "), "Guntur")

    def test_slug(self) -> None:
        self.assertEqual(slug("Cheruvu Mundara Khandriga"), "cheruvu-mundara-khandriga")
        self.assertEqual(slug(""), "unnamed")


if __name__ == "__main__":
    unittest.main()


class TestUntrackedLayerContract(unittest.TestCase):
    """A layer kept out of git must carry everything needed to rebuild it.

    The village layers are too large to commit - Uttar Pradesh alone is 92 MB
    against GitHub's 100 MB limit - so they are rebuilt from the published
    source. That is only acceptable if the manifest says exactly how, and
    against what. These tests are the contract.
    """

    def manifests(self):
        import yaml

        for path in sorted((ROOT / "boundaries").glob("*/manifest.yaml")):
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            for layer in data.get("layers", []):
                yield path, layer

    def test_village_layers_are_untracked(self) -> None:
        found = 0
        for _, layer in self.manifests():
            if layer.get("unit_type") == "village":
                found += 1
                self.assertIs(layer.get("tracked"), False, layer["layer_id"])
        self.assertGreaterEqual(found, 3)

    def test_untracked_layers_declare_how_to_rebuild(self) -> None:
        for path, layer in self.manifests():
            if layer.get("tracked", True):
                continue
            lid = layer["layer_id"]
            self.assertTrue(layer.get("rebuild"), f"{lid}: no rebuild command")
            self.assertTrue(layer.get("source_sha256"), f"{lid}: no source_sha256")
            self.assertTrue(layer.get("source_archive"), f"{lid}: no source_archive")
            self.assertTrue(layer.get("build_sha256"), f"{lid}: no build_sha256")

    def test_untracked_layers_are_gitignored(self) -> None:
        ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("boundaries/*/*_village_soi.parquet", ignore)

    def test_rebuild_command_names_the_right_pipeline(self) -> None:
        """Every untracked layer's rebuild command must name a real pipeline.

        Villages were once the only layers rebuilt on demand, so this checked
        for ingest_nwic_villages by name. The historical district snapshots are
        now untracked too - for licence rather than size - so the check is on
        the property that matters: the command names a module that exists, and
        a village layer names the village pipeline.
        """
        import re

        for _, layer in self.manifests():
            if layer.get("tracked", True):
                continue
            lid = layer["layer_id"]
            command = layer["rebuild"]
            match = re.search(r"-m\s+(pipelines\.[a-z0-9_]+)", command)
            self.assertIsNotNone(match, f"{lid}: rebuild names no pipeline module")
            module = match.group(1)
            self.assertTrue(
                (ROOT / f"{module.replace('.', '/')}.py").exists(),
                f"{lid}: rebuild names {module}, which does not exist",
            )
            if layer.get("unit_type") == "village":
                self.assertEqual(module, "pipelines.ingest_nwic_villages", lid)
