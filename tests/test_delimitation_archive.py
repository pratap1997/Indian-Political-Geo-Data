"""Tests for the ECI delimitation archive: its inventory and the 1961 parse.

Two different risks are guarded here.

The first is that the archive's catalogue is wrong about four of its documents,
and it is the only published index of the material, so its errors propagate into
every citation. The inventory records what each file actually is, and the tests
below keep the corrections pinned to the evidence that settles them. If someone
later "tidies" the inventory back towards the catalogue's titles, these fail.

The second is the 1961 parse, which is PARTIAL on purpose. This volume is a
compilation of fifteen states' orders typeset by fifteen offices, and no single
set of rules reads them all. The parse therefore gates each state on its own
coherence and withholds the ones that fail, because pooling them would report
about 4,500 assembly seats where there were roughly 3,100. The danger is a
future change that relaxes a bar to raise the headline number, so the bars and
the withholding are tested directly, and so is the register's duty to say that a
state's absence does not mean it had no seats.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import yaml

from pipelines.delimitation_common import SPLIT_RANGE, read_rows, widest_gap
from pipelines.inventory_delimitation_orders import CLAIMS, VERIFIED
from pipelines.parse_dpaco_1961 import (
    APPENDIX_ALONE,
    ENTRY,
    ENTRY_DOTLESS_CELL,
    NAME_CELL_CHARS,
    PART_B,
    MAX_REPAIRED_SHARE,
    MIN_EXTENT_RECOVERY,
    VILLAGE_LIST_SHARE,
    Row,
    gate,
    state_on_page,
)
from pipelines.parse_dpaco_1961 import (  # the shared reader, as this parser sees it
    read_rows as read_rows_1961,
    is_village_list_page,
)

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "sources" / "in" / "sources.yaml"
INVENTORY = ROOT / "schema" / "v0" / "delimitation_document_inventory.json"
AC_1961 = ROOT / "schema" / "v0" / "ac_1961_order_register.json"
PC_1961 = ROOT / "schema" / "v0" / "pc_1961_order_register.json"
REPORT_1961 = ROOT / "docs" / "dpaco_1961_parse_report.json"


def load(path: Path) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def sources() -> dict[str, dict]:
    data = yaml.safe_load(SOURCES.read_text(encoding="utf-8"))
    return {e["source_id"]: e for e in data["sources"]}


class TestTheCatalogueIsNotTrusted(unittest.TestCase):
    def test_every_claimed_document_has_a_verified_identification(self) -> None:
        for claim in CLAIMS:
            with self.subTest(slug=claim.slug):
                self.assertIn(claim.slug, VERIFIED)
                self.assertTrue(VERIFIED[claim.slug]["evidence"].strip())

    def test_the_four_known_catalogue_errors_stay_recorded(self) -> None:
        """Each of these was confirmed by opening the file."""
        wrong = {s for s, v in VERIFIED.items() if v["eci_metadata_wrong"]}
        self.assertEqual(
            wrong,
            {"dpaco_assam_1951", "delimitation_orders_1956_part_ii",
             "dpaco_1956_a", "dpaco_1956_b"},
        )

    def test_neither_1951_volume_is_treated_as_the_assam_order(self) -> None:
        """Both open with Assam and both are all-India. Reading the second as
        the Assam order would throw away twenty states."""
        for slug in ("dpaco_1951", "dpaco_assam_1951"):
            with self.subTest(slug=slug):
                self.assertIn("all-India", VERIFIED[slug]["coverage"])

    def test_the_two_1951_volumes_are_distinguished_by_checkable_evidence(self) -> None:
        """The later volume is identified by including Andhra, which was not a
        State until 1953. That is a claim about the file, so the inventory
        checks it rather than asserting it in prose."""
        self.assertEqual(VERIFIED["dpaco_1951"]["evidence_absent"], "ANDHRA")
        self.assertEqual(
            VERIFIED["dpaco_assam_1951"]["evidence_present_anywhere"], "ANDHRA")

    def test_the_1973_gazette_is_not_dated_1956(self) -> None:
        entry = VERIFIED["delimitation_orders_1956_part_ii"]
        self.assertEqual(entry["document_date"], "1973-05-31")
        self.assertIn("1973", entry["title"])
        self.assertIn("third", entry["delimitation"])

    def test_the_narrative_chapter_is_not_called_an_order(self) -> None:
        entry = VERIFIED["delimitation_of_constituencies"]
        self.assertFalse(entry["is_an_order"])
        self.assertEqual(entry["coverage"], "none")

    def test_every_identification_is_confirmed_against_the_file(self) -> None:
        inventory = load(INVENTORY)
        if inventory is None:
            self.skipTest("inventory not built locally")
        for doc in inventory["documents"]:
            with self.subTest(slug=doc["slug"]):
                self.assertTrue(
                    doc["identification_evidence_found"],
                    f"{doc['slug']}: the evidence string is not in the file, so "
                    "the identification is unproven",
                )
                self.assertTrue(doc["distinguishing_evidence_holds"], doc["slug"])

    def test_every_document_carries_a_checksum_and_a_text_layer(self) -> None:
        inventory = load(INVENTORY)
        if inventory is None:
            self.skipTest("inventory not built locally")
        for doc in inventory["documents"]:
            with self.subTest(slug=doc["slug"]):
                self.assertEqual(len(doc["sha256"]), 64)
                self.assertTrue(doc["has_text_layer"])

    def test_the_archive_is_registered_as_a_source(self) -> None:
        entry = sources().get("eci-delimitation-archive")
        self.assertIsNotNone(entry, "the archive category is not in sources.yaml")
        self.assertEqual(entry["licence_category"], "public_domain")
        self.assertIn("31 May 1973", entry["notes"])


class TestThe1961SourceRecord(unittest.TestCase):
    def test_it_is_graded_c_and_says_it_is_a_scan(self) -> None:
        entry = sources()["eci-dpaco-1961"]
        self.assertEqual(entry["expected_grade"], "C")
        self.assertEqual(entry["edition"], "1961")
        self.assertIn("TWO-COLUMN TABLE", entry["notes"])

    def test_it_records_that_the_scan_is_misbound(self) -> None:
        """Page 54 is a Madhya Pradesh leaf inside Assam's pages. A later reader
        who assumes a state's pages are contiguous needs to know."""
        self.assertIn("MISBOUND", sources()["eci-dpaco-1961"]["notes"])

    def test_it_records_that_the_parse_is_partial(self) -> None:
        notes = sources()["eci-dpaco-1961"]["notes"]
        self.assertIn("PARSED ONLY IN PART", notes)
        self.assertIn("NOT A STATE WITH NO SEATS", notes)


class TestThe1961RegisterDoesNotOverclaim(unittest.TestCase):
    def test_the_registers_lead_with_their_partial_coverage(self) -> None:
        for path in (AC_1961, PC_1961):
            register = load(path)
            if register is None:
                self.skipTest(f"{path.name} not built locally")
            with self.subTest(register=path.name):
                self.assertIn("PARTIAL", register["coverage"])
                self.assertIn("WITHHELD", register["coverage"])

    def test_an_absent_state_is_not_presented_as_a_state_with_no_seats(self) -> None:
        register = load(AC_1961)
        if register is None:
            self.skipTest("register not built locally")
        self.assertIn("NOT a state with no seats", register["coverage"])

    def test_the_register_is_graded_c_with_the_floor_caveat(self) -> None:
        register = load(AC_1961)
        if register is None:
            self.skipTest("register not built locally")
        self.assertEqual(register["grade"], "C")
        self.assertIn("FLOOR, NOT THE DAMAGE RATE", register["note"])

    def test_it_claims_no_geometry(self) -> None:
        register = load(AC_1961)
        if register is None:
            self.skipTest("register not built locally")
        self.assertIn("None", register["geometry"])

    def test_only_states_that_passed_the_gate_are_published(self) -> None:
        report = load(REPORT_1961)
        register = load(AC_1961)
        if report is None or register is None:
            self.skipTest("1961 outputs not built locally")
        for code, parts in report["per_state_checks"].items():
            check = parts.get("ac")
            if not check:
                continue
            with self.subTest(state=code):
                self.assertEqual(
                    check["published"],
                    code in register["register"],
                    f"{code}: the register and the gate disagree about publication",
                )

    def test_every_withheld_part_says_why(self) -> None:
        report = load(REPORT_1961)
        if report is None:
            self.skipTest("report not built locally")
        for item in report["summary"]["withheld"]:
            with self.subTest(state=item["state"], part=item["part"]):
                self.assertTrue(item["reasons"])
                self.assertTrue(all(r.strip() for r in item["reasons"]))

    def test_a_published_state_declares_how_much_of_it_is_there(self) -> None:
        """Passing the bars is not the same as being whole. Andhra Pradesh's
        part numbers to 300 and only 265 of those numbers were read, so the
        register has to say so where a reader will see it."""
        for path in (AC_1961, PC_1961):
            register = load(path)
            if register is None:
                self.skipTest(f"{path.name} not built locally")
            with self.subTest(register=path.name):
                self.assertEqual(
                    set(register["completeness"]), set(register["register"]),
                    "every published state needs a completeness entry",
                )
                for code, entry in register["completeness"].items():
                    self.assertEqual(entry["seats_published"],
                                     len(register["register"][code]), code)
                    if entry["serials_not_recovered"]:
                        self.assertFalse(entry["complete"], code)

    def test_the_register_warns_that_a_published_state_may_be_partial(self) -> None:
        register = load(AC_1961)
        if register is None:
            self.skipTest("register not built locally")
        self.assertIn("necessarily a complete one", register["coverage"])

    def test_no_state_is_published_from_two_rival_runs_of_pages(self) -> None:
        """The running head is typeset 'GUJARAT' on one run of pages and
        'Gujarat' on another. Taking the case as given split Gujarat's assembly
        part in two and published the 19-seat fragment under GJ as though it
        were the state. The label is now case-folded, and if two runs ever
        resolve to one state and part again the state is withheld rather than
        picked between."""
        report = load(REPORT_1961)
        if report is None:
            self.skipTest("report not built locally")
        collisions = [p for p in (report["structure_problems"] or [])
                      if "both resolved to" in p.get("problem", "")]
        self.assertEqual(collisions, [], "a state resolved from two rival runs")

    def test_the_running_head_is_read_case_insensitively(self) -> None:
        upper = state_on_page("GUJARAT" + chr(10))
        mixed = state_on_page("Gujarat" + chr(10))
        self.assertIsNotNone(mixed)
        self.assertEqual(upper, mixed)

    def test_no_published_state_has_phantom_rows(self) -> None:
        report = load(REPORT_1961)
        if report is None:
            self.skipTest("report not built locally")
        for code, parts in report["per_state_checks"].items():
            for part, check in parts.items():
                if part not in ("ac", "pc") or not check.get("published"):
                    continue
                with self.subTest(state=code, part=part):
                    self.assertLessEqual(check["seats"], check["highest"])


class TestTheGateCannotBeQuietlyLoosened(unittest.TestCase):
    """The bars are what keep an unreadable state out of the register."""

    def test_the_bars_stay_strict(self) -> None:
        self.assertLessEqual(MAX_REPAIRED_SHARE, 0.30)
        self.assertGreaterEqual(MIN_EXTENT_RECOVERY, 0.85)

    def test_phantom_rows_are_refused(self) -> None:
        rows = [{"serial_ocr_repaired": False, "extent": "x"} for _ in range(10)]
        reasons = gate(rows, {"seats": 10, "highest": 4}, "ac")
        self.assertTrue(any("phantom" in r for r in reasons))

    def test_a_state_whose_serials_were_mostly_guessed_is_refused(self) -> None:
        rows = [{"serial_ocr_repaired": True, "extent": "x"} for _ in range(10)]
        reasons = gate(rows, {"seats": 10, "highest": 10}, "ac")
        self.assertTrue(any("inferred from document order" in r for r in reasons))

    def test_a_state_whose_columns_did_not_pair_up_is_refused(self) -> None:
        rows = [{"serial_ocr_repaired": False, "extent": ""} for _ in range(10)]
        reasons = gate(rows, {"seats": 10, "highest": 10}, "ac")
        self.assertTrue(any("kept an extent" in r for r in reasons))

    def test_an_empty_state_is_refused(self) -> None:
        self.assertTrue(gate([], {"seats": 0, "highest": 0}, "ac"))

    def test_a_sound_state_passes(self) -> None:
        rows = [{"serial_ocr_repaired": False, "extent": "Some taluk."} for _ in range(10)]
        self.assertEqual(gate(rows, {"seats": 10, "highest": 10}, "ac"), [])


class TestVillageListDetection(unittest.TestCase):
    """The biggest single source of error in reading this volume.

    It cannot be settled by looking for a heading, because each state's office
    chose its own word or no word at all. What separates the two kinds of page
    is shape: a constituency's extent is a paragraph, a village is a bare name.
    """

    def test_a_village_list_page_is_recognised(self) -> None:
        rows = [Row(float(i), f"{i}. Kurmavaram", "") for i in range(1, 10)]
        self.assertTrue(is_village_list_page(rows))

    def test_a_constituency_page_is_not(self) -> None:
        rows = [
            Row(float(i), f"{i}. Ichapuram",
                "Ichapuram taluk; and Kolluru firka and the villages in "
                "Kanchili firka specified in item (1) of the Appendix.")
            for i in range(1, 10)
        ]
        self.assertFalse(is_village_list_page(rows))

    def test_a_short_page_is_not_judged_at_all(self) -> None:
        """Too few numbered rows to tell, so it is left to the other rules."""
        rows = [Row(1.0, "1. Something", "")]
        self.assertFalse(is_village_list_page(rows))

    def test_the_share_threshold_stays_a_majority(self) -> None:
        self.assertGreaterEqual(VILLAGE_LIST_SHARE, 0.5)

    def test_the_entry_pattern_does_not_fire_on_an_extent_reference(self) -> None:
        self.assertIsNone(ENTRY.match("142-Kuppam, 143-Punganur"))
        self.assertIsNotNone(ENTRY.match("11. Salur"))


class TestEveryDelimitationIsAccountedFor(unittest.TestCase):
    """The point of the exercise: the legal text of each delimitation is held."""

    def test_the_archive_covers_every_delimitation(self) -> None:
        delimitations = {v["delimitation"].split(" (")[0] for v in VERIFIED.values()}
        for era in ("first", "second", "third"):
            with self.subTest(delimitation=era):
                self.assertTrue(
                    any(d.startswith(era) for d in delimitations),
                    f"no document in the archive covers the {era} delimitation",
                )

    def test_the_parsed_editions_are_registered_sources(self) -> None:
        registered = sources()
        for source_id in ("eci-dpaco-1976", "eci-dpaco-1961",
                          "eci-delimitation-orders-1967",
                          "eci-delimitation-order-2008"):
            with self.subTest(source=source_id):
                self.assertIn(source_id, registered)
                self.assertEqual(registered[source_id]["licence_category"],
                                 "public_domain")


if __name__ == "__main__":
    unittest.main()


class TestMadrasWasRecoveredFromThe1961Order(unittest.TestCase):
    """Three patterns, not a loosened bar.

    Madras was the largest hole in the 1961 parse: its Part B heading was not
    recognised, so forty pages stayed labelled Part A and the state's whole
    assembly part read as nothing at all. These pin the three fixes, each
    against the page in the order that forced it, because each of them is the
    kind of narrow widening that is easy to widen further and should not be.
    """

    def test_the_part_b_heading_survives_what_the_scan_did_to_it(self) -> None:
        """Page 263 reads "Fart ... B- -Assembly Covshtu"."""
        self.assertIsNotNone(PART_B.search("B- -Assembly Covshtu"))
        self.assertIsNotNone(PART_B.search("Part B-Assembly Constituencies"))
        self.assertIsNotNone(PART_B.search("B\u2014Assembly Constituencies"))

    def test_it_does_not_match_prose_about_assembly_constituencies(self) -> None:
        self.assertIsNone(PART_B.search(
            "the delimitation of parliamentary and assembly constituencies"))

    def test_a_dotless_serial_is_read_in_the_name_cell(self) -> None:
        """Madras prints "9 Mylapore" where the others print "9. Mylapore"."""
        for cell, serial in (("9 Mylapore", 9), ("21 Sriperumbudur", 21)):
            with self.subTest(cell=cell):
                m = ENTRY_DOTLESS_CELL.match(cell)
                self.assertIsNotNone(m)
                self.assertEqual(int(m.group(1)), serial)

    def test_the_dotless_form_is_bounded_by_the_width_of_a_name_cell(self) -> None:
        """It is only ever tried on the name column, and only after the dotted
        form has failed. The length limit is what keeps it off a line of extent
        prose that has strayed left of the column boundary."""
        self.assertLessEqual(NAME_CELL_CHARS, 60)
        stray = ("9 Sriperumbudur taluk excluding Kunnathur and "
                 "Serpanancheri firkas")
        self.assertGreater(len(stray), NAME_CELL_CHARS)

    def test_an_appendix_running_head_with_its_page_number_is_recognised(self) -> None:
        """Madras sets "Appendix 21" in one cell. Missing it read six pages of
        village lists as constituencies: 845 entries for a 206-seat state."""
        for line in ("Appendix", "Appendix 21", "ANNEXURE 33", "Appendix."):
            with self.subTest(line=line):
                self.assertIsNotNone(APPENDIX_ALONE.match(line))

    def test_it_is_still_not_an_extent_mentioning_the_appendix(self) -> None:
        for line in ("of the Appendix, in Walajapet taluk.",
                     "the villages specified in item (5) of the Appendix"):
            with self.subTest(line=line):
                self.assertIsNone(APPENDIX_ALONE.match(line))

    def test_madras_is_published_and_its_highest_serial_is_right(self) -> None:
        """41 parliamentary seats and 206 assembly, which is what Madras had
        under this order. The parse reads 41 and 200 of them."""
        report = load(REPORT_1961)
        if report is None:
            self.skipTest("report not built locally")
        checks = report["per_state_checks"].get("TN")
        self.assertIsNotNone(checks, "Madras is not in the 1961 parse at all")
        self.assertTrue(checks["pc"]["published"])
        self.assertEqual(checks["pc"]["highest"], 41)
        self.assertTrue(checks["ac"]["published"])
        self.assertEqual(checks["ac"]["highest"], 206)


class TestTheSharedColumnReader(unittest.TestCase):
    """One reader for the table-set orders of both editions.

    It was written for the 1961 order, which is a table throughout, and is now
    used for the three orders inside the otherwise-prose 1967 volume that are
    also tables. The 1961 parse keeps its own per-page column boundary, which
    is what it was built and tested on; the 1967 parse passes the median of a
    run's pages. Both are this one function.
    """

    def test_the_1961_parser_uses_the_shared_reader(self) -> None:
        self.assertIs(read_rows_1961, read_rows)

    def test_a_boundary_outside_the_band_is_rejected(self) -> None:
        """A page of nothing but extent prose has no real column, and its
        widest gap means nothing."""
        self.assertLess(SPLIT_RANGE[0], SPLIT_RANGE[1])

        class FakePage:
            def get_text(self, _kind="words"):
                # A wide gap, but one that falls in the left margin: its middle
                # is at x=20, which no column boundary in these orders is.
                return [(5, 10, 10, 16, "a", 0, 0, 0),
                        (35, 10, 40, 16, "b", 0, 0, 0)]

        width, boundary = widest_gap(FakePage())
        self.assertEqual((width, boundary), (0.0, None),
                         "a gap whose middle is outside the band is not a column")
