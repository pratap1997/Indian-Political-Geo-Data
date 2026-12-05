"""Tests for digitising Form 20 PDFs.

These run against synthetic grids rather than real pages, so they are
deterministic and need no OCR engine installed. The grids are modelled on the
two real layouts in the corpus: a Himachal Pradesh parliamentary sheet whose
header smears under text extraction, and an Andhra Pradesh assembly sheet that
prints a party code above each candidate.
"""

from __future__ import annotations

import unittest
from datetime import date

from pipelines.form20_candidates import (
    KnownCandidate,
    name_tokens,
    resolve,
    token_score,
)
from pipelines.form20_ocr import (
    Page,
    cluster,
    infer_layout_by_arithmetic,
    interpret_header,
    normalise_digits,
    split_party,
    tokens,
)
from pipelines.ingest_form20_pdf import (
    DocMeta,
    check_row,
    meta_from_title,
    parse_path,
    rows_from_page,
    station_label,
)
from pathlib import Path


def hp_grid() -> list[list[str]]:
    """A parliamentary sheet: serial, segment name, 3 candidates, 5 tail columns.

    The header is deliberately scrambled the way the real text layer scrambles
    it - "Total Votes Valid of" rather than "Total of Valid Votes" - because
    that is the case the matcher has to survive.
    """
    return [
        ["", "", "", "FINAL RESULT SHEET", "", "", "", "", ""],
        [
            "No.", "Segments Assembly", "ANAND su ADM", "BHARDWAJ DR RAJEEV",
            "CHAUDHARY REKHA", "Total Votes Valid of", "Rejected No. Votes Of",
            "NOTA", "Total",
        ],
        ["1", "CHURAH", "22796", "34139", "165", "57100", "0", "416", "57516"],
        ["3", "CHAMBA", "19499", "39103", "198", "58800", "0", "387", "59187"],
        ["4", "DALHOUSIE", "18408", "32700", "156", "51264", "0", "354", "51618"],
    ]


def ap_grid() -> list[list[str]]:
    """An assembly sheet: party row above names, no station-name column."""
    return [
        ["PS No", "INC", "TDP", "BSP", "Total valid votes", "No. of rejected votes",
         "NOTA", "Total"],
        ["1", "2", "271", "7", "280", "0", "3", "283"],
        ["2", "23", "538", "12", "573", "0", "9", "582"],
        ["3", "15", "310", "8", "333", "1", "6", "340"],
        ["4", "9", "290", "6", "305", "0", "5", "310"],
    ]


def unlabelled_grid() -> list[list[str]]:
    """The scan case: the vertical tail labels did not survive recognition."""
    return [
        ["", "", "", "", "", "", "", ""],
        ["1", "2", "271", "7", "280", "0", "3", "283"],
        ["2", "23", "538", "12", "573", "0", "9", "582"],
        ["3", "15", "310", "8", "333", "1", "6", "340"],
        ["4", "9", "290", "6", "305", "0", "5", "310"],
        ["5", "11", "150", "4", "165", "0", "2", "167"],
    ]


class TestHeader(unittest.TestCase):
    def test_scrambled_header_still_resolves(self) -> None:
        layout = interpret_header(hp_grid())
        self.assertIsNotNone(layout)
        assert layout is not None
        self.assertEqual(layout.tail_cols["valid_votes"], 5)
        self.assertEqual(layout.tail_cols["rejected_votes"], 6)
        self.assertEqual(layout.tail_cols["nota_votes"], 7)
        self.assertEqual(layout.tail_cols["total_votes"], 8)

    def test_station_name_column_found_not_eaten_as_candidate(self) -> None:
        layout = interpret_header(hp_grid())
        assert layout is not None
        self.assertEqual(layout.station_col, 0)
        self.assertEqual(layout.station_name_col, 1)
        self.assertEqual([c.column for c in layout.candidates], [2, 3, 4])

    def test_numeric_first_candidate_is_not_mistaken_for_a_name(self) -> None:
        # Andhra Pradesh has no station-name column; column 1 is a candidate
        # whose votes are numbers. Treating it as a name would delete a
        # candidate from every row on the sheet.
        layout = interpret_header(ap_grid())
        assert layout is not None
        self.assertIsNone(layout.station_name_col)
        self.assertEqual(len(layout.candidates), 3)

    def test_party_is_split_from_the_name(self) -> None:
        self.assertEqual(split_party("INC Agarwal Naresh"), ("INC", "Agarwal Naresh"))
        self.assertEqual(split_party("Agarwal Naresh"), ("", "Agarwal Naresh"))

    def test_caption_lines_do_not_pollute_candidate_names(self) -> None:
        grid = hp_grid()
        layout = interpret_header(grid)
        assert layout is not None
        for cand in layout.candidates:
            self.assertNotIn("FINAL", cand.name_raw)
            self.assertNotIn("RESULT", cand.name_raw)

    def test_header_without_tail_labels_returns_none_or_infers(self) -> None:
        # A grid with neither readable labels nor consistent arithmetic must not
        # produce a layout.
        broken = [["", "", "", ""], ["1", "x", "y", "z"], ["2", "p", "q", "r"]]
        self.assertIsNone(interpret_header(broken))


class TestArithmeticInference(unittest.TestCase):
    def test_columns_recovered_without_any_header(self) -> None:
        layout = infer_layout_by_arithmetic(unlabelled_grid(), 1, 0, None)
        self.assertIsNotNone(layout)
        assert layout is not None
        self.assertEqual(layout.tail_cols["valid_votes"], 4)
        self.assertEqual(layout.tail_cols["total_votes"], 7)
        self.assertEqual(len(layout.candidates), 3)
        self.assertIn("arithmetic", layout.note)

    def test_refuses_when_the_arithmetic_does_not_hold(self) -> None:
        # Corrupt the numbers the way a bad OCR read would. No split reconciles,
        # so the inference must decline rather than pick the least-bad one.
        grid = [
            ["", "", "", "", "", "", "", ""],
            ["1", "2", "271", "7", "999", "0", "3", "111"],
            ["2", "23", "538", "12", "4", "0", "9", "7"],
            ["3", "15", "310", "8", "22", "1", "6", "90"],
            ["4", "9", "290", "6", "5", "0", "5", "31"],
        ]
        self.assertIsNone(infer_layout_by_arithmetic(grid, 1, 0, None))


class TestChecksum(unittest.TestCase):
    def test_nota_outside_valid(self) -> None:
        ok, rule = check_row([69, 381, 5], 455, 0, 1, 456)
        self.assertTrue(ok)
        self.assertEqual(rule, "nota_outside_valid")

    def test_nota_inside_valid(self) -> None:
        # NOTA must be non-zero, or the two conventions agree and the test
        # would not distinguish them.
        ok, rule = check_row([69, 381, 5], 455, 1, 5, 456)
        self.assertTrue(ok)
        self.assertEqual(rule, "nota_inside_valid")

    def test_mismatch_is_caught(self) -> None:
        ok, rule = check_row([69, 381, 6], 455, 0, 1, 456)
        self.assertFalse(ok)
        self.assertEqual(rule, "mismatch")

    def test_missing_cell_is_incomplete_not_a_pass(self) -> None:
        ok, rule = check_row([69, None, 5], 455, 0, 1, 456)
        self.assertFalse(ok)
        self.assertEqual(rule, "incomplete")

    def test_a_dropped_column_cannot_pass_silently(self) -> None:
        # The failure mode that disqualifies page-level OCR: a whole column
        # vanishes. The checksum must notice.
        ok, _ = check_row([69, 381], 455, 0, 1, 456)
        self.assertFalse(ok)


class TestRows(unittest.TestCase):
    def _page(self, grid: list[list[str]]) -> Page:
        from pipelines.form20_ocr import Cell

        cells = [
            Cell(r, c, v)
            for r, row in enumerate(grid)
            for c, v in enumerate(row)
            if v
        ]
        return Page(1, "text", len(grid), max(len(r) for r in grid), cells)

    def test_rows_extracted_with_names_and_votes(self) -> None:
        grid = hp_grid()
        layout = interpret_header(grid)
        assert layout is not None
        rows, skipped = rows_from_page(self._page(grid), layout)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0].station_no, "1")
        self.assertEqual(rows[0].station_name, "CHURAH")
        self.assertEqual(rows[0].votes, [22796, 34139, 165])
        self.assertTrue(all(r.checksum_ok for r in rows))
        self.assertEqual(skipped.get("no_station_no", 0), 0)

    def test_station_label_accepts_suffixes_rejects_text(self) -> None:
        self.assertEqual(station_label("12"), "12")
        self.assertEqual(station_label("12A"), "12A")
        self.assertIsNone(station_label("CHURAH"))
        self.assertIsNone(station_label(""))

    def test_fullwidth_digits_are_folded(self) -> None:
        self.assertEqual(normalise_digits("５４２"), "542")
        self.assertEqual(station_label("１２"), "12")


class TestPaths(unittest.TestCase):
    def test_filename_variants(self) -> None:
        cases = {
            "ac_120_ichchapuram_339fd375.pdf": (120, "ichchapuram"),
            "100_edapadi_0cad0cb5.pdf": (100, "edapadi"),
            "001_1_Kangra.pdf": (1, "Kangra"),
            "ac_100_rosera_en_88df4982.pdf": (100, "rosera"),
        }
        for stem, (no, name) in cases.items():
            meta = parse_path(Path("x") / "assembly" / "2014" / stem)
            self.assertEqual(meta.ac_no, no, stem)
            assert meta.ac_name is not None
            self.assertEqual(meta.ac_name.lower(), name.lower(), stem)

    def test_year_and_election_from_path(self) -> None:
        meta = parse_path(Path("tamil_nadu/assembly/2006/100_edapadi_x.pdf"))
        self.assertEqual(meta.year, 2006)
        self.assertEqual(meta.election, "assembly")
        meta = parse_path(Path("himachal/loksabha/2004/10_arki_x.pdf"))
        self.assertEqual(meta.election, "loksabha")

    def test_title_fills_what_the_path_lacks(self) -> None:
        meta = meta_from_title(
            "ELECTION TO THE HOUSE OF THE PEOPLE FROM THE KANGRA PARLIAMENTARY "
            "CONSTITUENCY",
            DocMeta(),
        )
        self.assertEqual(meta.election, "loksabha")


class TestCandidateResolution(unittest.TestCase):
    def setUp(self) -> None:
        self.known = [
            KnownCandidate("Anand Sharma", "INC", 380898),
            KnownCandidate("Rajeev Bhardwaj", "BJP", 632793),
            KnownCandidate("Rekha Chaudhary", "BSP", 7753),
        ]

    def test_honorifics_are_not_identifying(self) -> None:
        self.assertNotIn("dr", name_tokens("DR RAJEEV BHARDWAJ"))
        self.assertIn("rajeev", name_tokens("DR RAJEEV BHARDWAJ"))

    def test_smeared_header_still_scores(self) -> None:
        self.assertGreater(token_score("DR RAJEEV", "Rajeev Bhardwaj"), 0.4)

    def test_resolves_the_clear_ones(self) -> None:
        headers = [(1, "su ANAND ADM A"), (2, "DR RAJEEV"), (3, "REKHA")]
        sums = {1: 374346, 2: 622482, 3: 7478}
        out = {r.slot: r.name_resolved for r in resolve(headers, sums, self.known)}
        self.assertEqual(out[1], "Anand Sharma")
        self.assertEqual(out[2], "Rajeev Bhardwaj")
        self.assertEqual(out[3], "Rekha Chaudhary")

    def test_rank_cannot_veto_a_good_name(self) -> None:
        # Only two of three candidates present, so vote shares are badly skewed.
        # The name match must still carry.
        out = resolve([(2, "DR RAJEEV")], {2: 622482}, self.known)
        self.assertEqual(out[0].name_resolved, "Rajeev Bhardwaj")

    def test_declines_an_unknown_candidate(self) -> None:
        # A column for someone absent from the published list must stay null,
        # never be forced onto the nearest available name.
        headers = [(1, "BHUVNESHACHAI KUMAR of"), (2, "DR RAJEEV")]
        sums = {1: 701, 2: 622482}
        out = {r.slot: r.name_resolved for r in resolve(headers, sums, self.known)}
        self.assertIsNone(out[1])
        self.assertEqual(out[2], "Rajeev Bhardwaj")

    def test_a_candidate_is_never_used_twice(self) -> None:
        headers = [(1, "RAJEEV"), (2, "RAJEEV")]
        sums = {1: 100, 2: 100}
        names = [r.name_resolved for r in resolve(headers, sums, self.known)]
        self.assertEqual(len([n for n in names if n == "Rajeev Bhardwaj"]), 1)

    def test_empty_candidate_list_resolves_nothing(self) -> None:
        out = resolve([(1, "DR RAJEEV")], {1: 10}, [])
        self.assertIsNone(out[0].name_resolved)
        self.assertEqual(out[0].note, "no_candidate_list")


class TestCluster(unittest.TestCase):
    def test_groups_nearby_values(self) -> None:
        groups = cluster([10.0, 10.5, 40.0, 41.0, 90.0], 2.0)
        self.assertEqual(len(groups), 3)

    def test_tokens_ignore_punctuation(self) -> None:
        self.assertEqual(tokens("Total of Valid Votes"), {"total", "of", "valid", "votes"})


if __name__ == "__main__":
    unittest.main()
