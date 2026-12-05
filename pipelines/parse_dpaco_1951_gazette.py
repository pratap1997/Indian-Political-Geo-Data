"""Read the 1951 delimitation orders from the Gazette issues they appeared in.

WHY THIS EXISTS. pipelines/parse_dpaco_1951.py surveyed the Election
Commission's bound compilation of these orders and refused to publish anything
from it: the scan loses column 3 - the total number of seats - on about two
rows in five, and in an order with no serial numbers that column is also the
only thing marking where one constituency ends and the next begins. What that
survey did produce is the structure: twenty-five orders under four delimiting
powers, with the page range of each. This reads the same orders from the
Gazette of India Extraordinary instead, one order on a few pages rather than
twenty-five on six hundred.

WHERE THE ORDERS ARE, which is the durable result of this work and took the
longest to establish. archive.org holds 316 items identified in.gazette.e.1951.N
for the 1951 Extraordinary Gazette, and N IS NOT THE GAZETTE'S OWN ISSUE
NUMBER: Ajmer's order is in Gazette No. 182 and lives in item 231, while item
182 is a different issue dated 7 December. The real number is the fourth field
of the PDF filename inside the item - E-2436-1951-0182-112430.pdf is No. 182.
Nor is the gazette's number unique: it restarts, so No. 72 is both 15 May and
29 September. The S.R.O. number is the only unique handle, and the issue is
found by date and then proved by what it prints.

Reading the text layer of all 316 issues locates every one of these orders:

  15 to 18 May 1951, the ORIGINAL orders under sections 6 and 9 of the
  Representation of the People Act, 1950, one state to an issue, both houses
  in each - Gazette No. 71 to 80 carrying S.R.O. 696 to 705 consecutively
  (Assam, Bihar, Orissa, West Bengal, Hyderabad, Madhya Bharat, Patiala and
  East Punjab States Union, Rajasthan, Saurashtra, Travancore-Cochin), and
  then Gazette No. 81 and 83 to 88. Those last six are NOT separately
  numbered: they are lettered subdivisions of one S.R.O. 706 - 706A Bombay,
  706B Madhya Pradesh, 706C Madras, 706D Mysore, 706E Punjab, 706F Uttar
  Pradesh - while S.R.O. 706 itself, in No. 81, is the Delimitation of
  Parliamentary Constituencies (Part C States) Order, which delimits the
  House of the People seats of all nine Part C states in a single table and
  is absent from the compilation entirely.

  6 September, 15 November, 18 November and 19 November 1951, the Part C
  assembly orders under section 4(2) of the Government of Part C States Act,
  1951: Himachal Pradesh (No. 133), then Bhopal, Coorg and Vindhya Pradesh
  together in No. 176 with the Council of States orders for Kutch, Manipur
  and Tripura (S.R.O. 1750 to 1755), then Ajmer (No. 182, S.R.O. 1787) and
  Delhi (No. 184, S.R.O. 1790).

  20 September and 2 November 1951, the AMENDING orders, S.R.O. 1418 to 1423
  and 1691 to 1696, which altered the tables before the election was held.
  Those two issues are held and are not applied; see AMENDMENTS.

WHAT THIS READS AND WHAT IT REFUSES. Twenty-nine tables are measured and TWO
are published. Ajmer's assembly order, 24 constituencies holding 30 seats
against the 30 Ajmer is independently known to have had. And West Bengal's
parliamentary order, 26 constituencies holding 34 seats against its known 34,
whose names are the worst of any table published here and whose cut into 26
constituencies has no referee - the seats register carries no constituency
breakdown for any state. Every other table is withheld, and the reasons
divide into three kinds, all of them stated per table in
docs/dpaco_1951_gazette_parse_report.json.

  Most are short of their own seats, for two reasons that compound. Pages are
  refused: the gate asks that EVERY page of a table be read on a grid its own
  content confirms, and 123 of 260 are not. And within the pages that are
  read, individual seat figures are missing from the scan - 308 entries of
  1,579. Uttar Pradesh's assembly table reads 274 of its 430 seats, Bombay's
  193 of 315, Assam's 56 of 108. The obstacle in these tables is the refused
  pages, which carry away whole entries, and not the missing figures: across
  all 29 tables the seat total pinned a missing figure by arithmetic alone in
  exactly one case, West Bengal's, and the page itself had already supplied
  it. See numeral_type.

  Five issues - Madras, Patiala and East Punjab States Union, Rajasthan,
  Saurashtra and Travancore-Cochin - lost the word TABLE from every page, and
  those orders cover both houses. Nothing in the document then says where the
  parliamentary table ends and the assembly table begins, so both are refused
  as a pair rather than guessed at. Guessing would put parliamentary
  constituencies into the assembly register.

  Some have no referee at all. The seats register verified the House of the
  People column for the nine Part A states only, so the seven Part B states'
  parliamentary tables and the Part C states' joint parliamentary table are
  read and withheld however well they read, there being nothing outside those
  documents to check them against. The three Council of States orders are
  identified and not read: that house has no referee here.

HOW A TABLE IS VERIFIED. Eight checks, and the one that does the work comes
from outside the document: the seats read must equal the seats the state is
independently known to have had, from
schema/v0/first_general_election_seats_1951.json, which is the Election
Commission's own statistical report and owes nothing to this read. Then: the
constituencies must account for the seats; every entry must have a name, an
extent and a seat count; the order in the issue must be the order the issue
was fetched for, proved by its own title naming the state with a printed
identifier agreeing as well; no constituency may hold more than three seats
nor reserve more than it holds; and every table page must have been read on a
grid its own content confirms.

HOW A PAGE IS MEASURED, which is where the work went. Each boundary is taken
from the witness that can see it, because no one of the three sees them all.
Of 260 table pages, 137 are measured: 74 by the white bands, 40 by the printed
column numbers, 23 by the printed rules.

  THE WHITE BANDS, the full-height gaps between words, give the truest
  boundaries and are tried first, including for the wide and unequal name and
  extent columns. But a band exists only where NO row bridges the gap, so a
  dense page closes it and a reservation column that is empty on the page
  leaves nothing to measure at all.

  THE COLUMN NUMBERS the table prints beneath its headings survive on most
  pages and speak for empty columns too, but they are CENTRES, not
  boundaries: midway between Ajmer's "1" at x=121 and its "2" at x=277 is
  x=199, inside the extent text. So each table's geometry - where each
  boundary falls between its two numbers - is learnt from its own pages where
  the bands place every boundary, and carried to the rest by the numbers.

  THE PRINTED RULES, read off the page image. These are ruled tables: a
  vertical line stands between every pair of columns, and it is printed
  whether or not either column has anything in it, which is precisely what
  the other two fail at. The pages hold no vector drawings - one 1-bit bitmap
  each at about 300 dpi - so a rule is found as a thin column of ink with
  white on both sides, the comparison with its neighbours being what
  separates it from the inside of a block of text. Finding the right NUMBER
  of dark columns is easy and is not enough: on a page of dense extent prose
  a text block stands out as sharply as a rule, and taking the strongest few
  put a boundary at x=304 on an Uttar Pradesh page whose real rules are at
  355 and 386. So the candidates must hang together as a grid - the count
  rules standing at the table's own pitch, each rule falling between the two
  column numbers it is supposed to divide - and a page gridded this way is
  still put to the content witness, which refuses some of them.

A fourth method was tried and taken out: carrying the learnt boundaries to a
page that printed no numbers at all, registered on the left edge of its text.
It recovered pages, the content witness accepted them, and nothing could show
it had placed them correctly. Boundaries inferred from other pages are not a
measurement of this one.

A LOST SEAT FIGURE IS VISIBLE AND NOT FOLDED AWAY. A name too long for its
column continues on the next row, and such a continuation must be folded back
into the entry above or "Ajmer-VI (Dhai-Din-Ka-" and "Jhopra)" become two
constituencies. But a row carrying a whole new name and no seat count is a
constituency whose figure the scan lost, and folding that makes two
constituencies one. West Bengal's parliamentary table found this: it read 33
seats against the 34 it is known to have had with every page confirmed, and
the fold had produced one entry named "Xalna - Katwa . . . Navadwip" -
Kalna-Katwa and Nabadwip, joined because the figure reader had refused
Nabadwip's count. Whether a row continues the name above it is therefore
decided on evidence in
the names: a hyphen at the break, a bracket left open, or a lower-case start.
Asking instead whether the row had an extent of its own does not work, because
a long name and a long extent wrap onto the SAME row; that version made 25 of
Ajmer's 24. Kept apart, such an entry has no seat count and the gate refuses
the table. 308 of the 1,579 entries read are in that condition, and the count
is reported per table rather than buried.

Being refused is not the same as being gone, and West Bengal proved that too.
Its missing figure WAS printed; the cell holds "1 |", the figure and the
printed column rule, and the figure reader would not read a cell with a rule
in it. See numeral_type. Where a figure is truly absent from the film the
entry still stands with no count, which is the point: a refused figure is
visible and a wrong one is not.

TWO ARTEFACTS OF THIS PRINTING. Names are sometimes letter-spaced, so Kekri
arrives as the five words "K e k r i" and has to be rejoined; and a
constituency's figures sometimes sit on the text row above its name, so an
entry is assembled from a block of rows rather than from one row.

THE COLUMN COUNT IS READ OFF THE ORDER, NOT ASSUMED. Ajmer's recital speaks of
"the number of seats, if any, reserved for the Scheduled Castes" and says
nothing of the Scheduled Tribes, and its table accordingly has four columns
rather than five. Getting this from the recital matters because a four-column
table read as five puts the Scheduled Caste figures in the Scheduled Tribe
column, and the result would be wrong about reservation while remaining
perfectly well-formed.
"""

from __future__ import annotations

import hashlib
import json
import re
import statistics
import sys
from pathlib import Path
from typing import Any

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipelines"))

import delimitation_common as C  # noqa: E402

SOURCE_ID = "in-gazette-extraordinary-1951-delimitation"
GRADE = "B"
EDITION = "1951"
RAW = ROOT / "data" / "raw" / "gazette_1951"
REFEREE = ROOT / "schema" / "v0" / "first_general_election_seats_1951.json"

REPORT = ROOT / "docs" / "dpaco_1951_gazette_parse_report.json"

# The issues read so far. One entry per state order, keyed by the state name
# the seats register uses. `archive_item` and `archive_file` are enough to
# fetch it again; `gazette_number` and `sro` are what the document says about
# itself and are checked against its own first page.
def _ab(state: str, code: str | None, item: int, archive_file: str,
        number: int, date: str, sro: str, sha: str,
        title_state: str | None = None) -> dict[str, Any]:
    """A Part A or Part B state's issue: one order, both houses."""
    name = title_state or state.title()
    return {
        "local": f"{state.lower().replace(' ', '_').replace('-', '_')}"
                 f"_1951_{item}.pdf",
        "archive_item": f"in.gazette.e.1951.{item}",
        "archive_file": archive_file,
        "sha256": sha,
        "gazette_number": number,
        "gazette_date": date,
        "orders": [{
            "state": state, "state_code": code, "house": house, "sro": sro,
            "title_state": name,
            "order_title": f"Delimitation of Parliamentary and Assembly "
                           f"Constituencies ({name}) Order, 1951",
            "made_under": "sections 6 and 9 of the Representation of the "
                          "People Act, 1950",
        } for house in ("pc", "ac")],
    }


def _ac(state: str, code: str | None, sro: str | None,
        title_state: str) -> dict[str, Any]:
    """A Part C state's assembly order."""
    return {
        "state": state, "state_code": code, "house": "ac", "sro": sro,
        "title_state": title_state,
        "order_title": f"Delimitation of Assembly Constituencies "
                       f"({title_state}) Order, 1951",
        "made_under": "section 4(2) of the Government of Part C States Act, "
                      "1951",
    }


ISSUES: list[dict[str, Any]] = [
    # The sixteen Part A and Part B states, 15 and 18 May 1951, one order per
    # issue and one issue per state, made under sections 6 and 9 of the
    # Representation of the People Act, 1950 and so covering both houses: a
    # lettered Table A for the House of the People and Table B for the
    # Legislative Assembly.
    _ab("ASSAM", "AS", 183, "E-2323-1951-0071-108361.pdf", 71, "1951-05-15",
        "696",
        "a102225df61e4855810d6fcc2e453cf8f2fccd5c7d4f873c0aa69b5cf494c1d7"),
    _ab("BIHAR", "BR", 184, "E-2323-1951-0072-108362.pdf", 72, "1951-05-15",
        "697",
        "e4bfd1064356541a846e9d453b2c79cf8847718344799d6f9cd9a5040bdc8373"),
    _ab("ORISSA", "OR", 185, "E-2323-1951-0073-108363.pdf", 73, "1951-05-15",
        "698",
        "fc0c3ee34245363ebff62df0c1739299a3c695d1b23702cf46d2b7044ee85453"),
    _ab("WEST BENGAL", "WB", 186, "E-2323-1951-0074-108364.pdf", 74,
        "1951-05-15", "699",
        "26772b9ab40b3a9af209a9b82475cf6a5a2240effb64d1b872bfd98755ce9642"),
    _ab("HYDERABAD", None, 187, "E-2323-1951-0075-108365.pdf", 75,
        "1951-05-15", "700",
        "ead88f4ce649a886817c704fc7e4ce7cb600702f8d672c13f160fb09fd9ac570"),
    _ab("MADHYA BHARAT", None, 188, "E-2323-1951-0076-108366.pdf", 76,
        "1951-05-15", "701",
        "a19a3c197585a96f15b6fc0b2793a39122b818b291ef016a927d03ac0b434535"),
    _ab("PEPSU", None, 189, "E-2323-1951-0077-108367.pdf", 77, "1951-05-15",
        "702",
        "911bf98578ace28c1cf66ac883bc54f8b5628a9a1ba50a0c44230762d4ebaa89",
        title_state="Patiala and East Punjab States Union"),
    _ab("RAJASTHAN", "RJ", 190, "E-2323-1951-0078-108368.pdf", 78,
        "1951-05-15", "703",
        "a0e84fb77c49b69d229d1eb3ba4345987a695cd2a55dd01a10ac7bffb29dfb9a"),
    _ab("SAURASHTRA", None, 191, "E-2323-1951-0079-108369.pdf", 79,
        "1951-05-15", "704",
        "0d396575457bc14a49b7caec87d53323cc71e72eadfa6f534bb05d834c683951"),
    _ab("TRAVANCORE-COCHIN", None, 192, "E-2323-1951-0080-108370.pdf", 80,
        "1951-05-15", "705",
        "81075e4e6d4b4e56dbaec118341625f9c1d0d33fc1aada829fe5e7cf250326da"),
    _ab("BOMBAY", "MH", 194, "E-2323-1951-0083-108373.pdf", 83, "1951-05-18",
        "706A",
        "4f8afa751a010de73f63001a6356afd5a2a26fc6e97089f75125f25c58604f80"),
    _ab("MADHYA PRADESH", "MP", 195, "E-2323-1951-0084-108374.pdf", 84,
        "1951-05-18", "706B",
        "ffe276d082050e4e6f7b4f8e37b11590612f10f6f7281bb7a757106c14a19493"),
    _ab("MADRAS", "TN", 196, "E-2323-1951-0085-108375.pdf", 85, "1951-05-15",
        "706C",
        "ded5774acc5fe9c66528cee139a68c3d274ef8571417a258adfb1d8c55490749"),
    _ab("MYSORE", "KA", 197, "E-2323-1951-0086-108376.pdf", 86, "1951-05-18",
        "706D",
        "3a91ff5872d3b7390e53080dddd4f6a971e71d772f426bff37b226b778d153d7"),
    _ab("PUNJAB", "PB", 198, "E-2323-1951-0087-108377.pdf", 87, "1951-05-18",
        "706E",
        "1ee8b75bb59f2e78c16d2694c814b27df35052aa6f633eead6dfb736876c28cc"),
    _ab("UTTAR PRADESH", "UP", 199, "E-2323-1951-0088-108378.pdf", 88,
        "1951-05-18", "706F",
        "b8561e1079b7b97061fe42bb95f2f824d4597b30e80e57cb668250f62cb4222f"),
    # The Part C states. Having no representation in a state upper house and
    # being delimited under a different power, they come separately: one
    # parliamentary order for all nine of them together under section 6 of
    # the 1950 Act, and an assembly order each under section 4(2) of the
    # Government of Part C States Act, 1951 for the six that had an assembly.
    {
        "local": "part_c_states_1951_193.pdf",
        "archive_item": "in.gazette.e.1951.193",
        "archive_file": "E-2323-1951-0081-108371.pdf",
        "sha256": "aaf8634f55c96adf246d17b5ec44ebbef8f56485ba0ab25990dd4c315b5dca76",
        "gazette_number": 81,
        "gazette_date": "1951-05-15",
        "orders": [{
            "state": "PART C STATES", "state_code": None, "house": "pc",
            "sro": "706", "title_state": "Part C States",
            "order_title": "Delimitation of Parliamentary Constituencies "
                           "(Part C States) Order, 1951",
            "made_under": "section 6 of the Representation of the People "
                          "Act, 1950",
            "many_states_in_one_table": True,
        }],
    },
    {
        "local": "himachal_pradesh_1951_252.pdf",
        "archive_item": "in.gazette.e.1951.252",
        "archive_file": "E-2436-1951-0133-112381.pdf",
        "sha256": "ee4fc0dbb2f4918df2da11d69536e4c7cd42fda092e6529c092b2b22428f131f",
        "gazette_number": 133,
        "gazette_date": "1951-09-06",
        "orders": [_ac("HIMACHAL PRADESH", "HP", None,
                       "Himachal Pradesh")],
    },
    {
        "local": "part_c_november_1951_240.pdf",
        "archive_item": "in.gazette.e.1951.240",
        "archive_file": "E-2436-1951-0176-112424.pdf",
        "sha256": "ab90fa31756a3476dbc4cbbb1d25bfa31804361c76fc1cc84dcaceae8fd83c04",
        "gazette_number": 176,
        "gazette_date": "1951-11-15",
        # Six orders in one issue, S.R.O. 1750 to 1755. Three are assembly
        # orders and are read. The other three - Kutch, Manipur and Tripura -
        # are Delimitation of Council of States Constituencies Orders under
        # section 27C of the 1950 Act: those three states had no Legislative
        # Assembly at all, and the Council of States is a house this archive
        # holds no referee for, so they are identified and not read.
        "orders": [_ac("BHOPAL", None, "1750", "Bhopal"),
                   _ac("COORG", None, "1751", "Coorg"),
                   _ac("VINDHYA PRADESH", None, "1755", "Vindhya Pradesh")],
        "also_in_this_issue": [
            "Delimitation of Council of States Constituencies (Kutch) "
            "Order, 1951, S.R.O. 1752",
            "Delimitation of Council of States Constituencies (Manipur) "
            "Order, 1951, S.R.O. 1753",
            "Delimitation of Council of States Constituencies (Tripura) "
            "Order, 1951, S.R.O. 1754",
        ],
    },
    {
        "local": "ajmer_1951_sro1787_gazette_182.pdf",
        "archive_item": "in.gazette.e.1951.231",
        "archive_file": "E-2436-1951-0182-112430.pdf",
        "sha256": "d9ff05706e93217ffe590cd13fffcd0e022b813249638a7c06daaaa8991f3e29",
        "gazette_number": 182,
        "gazette_date": "1951-11-18",
        "orders": [_ac("AJMER", None, "1787", "Ajmer")],
    },
    {
        "local": "delhi_1951_233.pdf",
        "archive_item": "in.gazette.e.1951.233",
        "archive_file": "E-2436-1951-0184-112432.pdf",
        "sha256": "cc6e84d93644b588f8fee31f6fc918dbd42f6f6a8b468c9d2840c4b1d1320ddd",
        "gazette_number": 184,
        "gazette_date": "1951-11-19",
        "orders": [_ac("DELHI", "DL", "1790", "Delhi")],
    },
]

# The amendment issues. These alter the orders above rather than making them,
# and they are NOT applied: they are recorded so that the gap between this
# register and the election as actually held is visible rather than silent.
AMENDMENTS = [
    {"gazette_number": 146, "gazette_date": "1951-09-20",
     "archive_item": "in.gazette.e.1951.257", "sro_range": "1418 to 1423",
     "states": ["Assam", "Bihar", "Bombay", "Madras", "West Bengal",
                "Uttar Pradesh"]},
    {"gazette_number": 169, "gazette_date": "1951-11-02",
     "archive_item": "in.gazette.e.1951.229", "sro_range": "1691 to 1696",
     "states": ["Assam", "Bombay", "Himachal Pradesh", "Madhya Pradesh",
                "Madras", "Mysore", "Orissa", "Punjab", "Rajasthan",
                "Travancore-Cochin", "Uttar Pradesh"]},
]

# Whether the order reserves seats for the Scheduled Tribes as well as the
# Scheduled Castes, which is what decides the table's column count.
# What the issue must say about itself, so a wrong issue cannot be read as a
# right one.
#
# The S.R.O. number, with the letter some of them carry. The six orders of 18
# May 1951 are not separately numbered: they are lettered subdivisions of one
# S.R.O. 706 - 706A Bombay, 706B Madhya Pradesh, 706C Madras, 706D Mysore,
# 706E Punjab, 706F Uttar Pradesh - and dropping the letter would make six
# different orders indistinguishable from each other and from the Part C
# parliamentary order, which is S.R.O. 706 itself.
SRO_LINE = re.compile(r"[S8]\.?\s?[RB]\.?\s?[O0Q]\.?\s*,?\s*"
                      r"(\d{3,5}\s?[A-F]?)(?![0-9])")
# The number in the masthead. The closing bracket is often lost and the N is
# sometimes read as an H, so neither is required; what anchors it instead is
# the place of publication that follows it on the same line.
GAZETTE_NUMBER = re.compile(r"\b[NH][o0]\.?\s*(\d{2,4})\s*\]?\s*"
                            r"(?=NEW\s+DELHI)", re.I)
# The order's own title, which is how an issue proves it holds the order it
# was fetched for. This is the check that does not depend on a number
# surviving the scan, and it is the primary one: a wrong issue carries a
# different state's title.
ORDER_TITLE = re.compile(
    r"DELIMITATI[O0]N?\b.{0,16}?\b(?:O[FP]\s+)?"
    r"(PARLIAMENTARY\s+AND\s+ASSEMBLY|COUNCIL\s+O[FP]\s+STATES"
    r"|ASSEMBLY|PARLIAMENTARY)\s+C[O0]NSTITUENC\w{0,3}\s*"
    r"[\(\[]?\s*([A-Z][A-Za-z&.\-\s]{2,34}?)\s*[\)\]]?\s*[,.]?\s*"
    r"[O0]RDER", re.I | re.S)
# A table's heading, matched loosely, because very little of it survives
# intact. What the scans actually give includes "TABLE A . - *-PAKLIAMENTAIiY
# CONSTITUENCIES." (Punjab), "TABLE A-PARLIMENTABY CONSTITUENCIES" (Uttar
# Pradesh) and, where an order has only one table, a bare "TABLE" with the
# column headings straight after it and no word "constituencies" at all
# (Bhopal, Coorg). So the letter is optional, the house word is captured
# loosely and read by distance rather than matched, and the heading may end
# either at the word constituencies or at the start of the column headings.
TABLE_HEAD = re.compile(
    r"\bTAB[LI1]E\b[^A-Za-z0-9]{0,8}"
    r"(?:([AB])(?![A-Za-z])[^A-Za-z0-9]{0,10})?"
    r"([A-Za-z]{4,18})?[^A-Za-z0-9]{0,10}"
    r"(?=\bC[O0]NSTITU|\bNam\w{0,2}\b)", re.I | re.S)
# Which house each table letter belongs to, fixed by the orders themselves
# rather than inferred from the order the tables appear in.
HOUSE_OF_LETTER = {"A": "pc", "B": "ac"}
HOUSE_OF_WORD = {"PARLIAMENTARY": "pc", "ASSEMBLY": "ac"}
# How far a scanned house word may be from the real one and still be it.
HOUSE_WORD_SLACK = {"PARLIAMENTARY": 4, "ASSEMBLY": 3}


def house_of_word(word: str | None) -> str | None:
    """Which house a scanned heading word names, by distance not by match."""
    seen = normalise(word or "")
    if not seen:
        return None
    for real, slack in HOUSE_WORD_SLACK.items():
        if distance(seen, real) <= slack:
            return HOUSE_OF_WORD[real]
    return None

TRIBES = re.compile(r"Scheduled\s+Tribes", re.I | re.S)
# Where the table stops.
APPENDIX = re.compile(r"^[^a-z]*\bAPPENDIX\b", re.M)
# The column headings, which mark a table page.
NAME_HEAD = re.compile(r"\bName\s*[.,']{0,2}\s*of\s+C[o0]nstitu", re.I | re.S)

# How far across the page the count columns begin, as a share of the width.
# These are narrow gazette pages and all the count columns sit in the last
# fifth of the measure.
COUNT_BAND = 0.78
# A seat or reservation figure, with the letters this OCR puts in place of
# digits. X for ten is not a possibility here, but a capital I or X standing
# for 1 is: Kekri's reserved seat prints as "X".
FIGURE = re.compile(r"^[\[\(]?\s*([0-9IilOXx]{1,2})\s*[.,;:\]\)]?$")
# A cell that is present and empty: the table prints a pair of dots where a
# constituency reserves nothing.
EMPTY = re.compile(r"^[.•*·—\-‘’'^\s<>]{1,8}$")
# The most seats any constituency of this era held.
MAX_SEATS = 3
# A name cell that is no name: the printed column-number row falls inside the
# name column, and so does a folio.
NOT_A_NAME = re.compile(r"^[0-9IilO\s.,;:()\[\]\-]*$")


def digits(token: str) -> int | None:
    """A figure, or None. An explicitly empty cell is nought."""
    text = token.strip()
    if not text:
        return None
    if EMPTY.match(text):
        return 0
    match = FIGURE.match(text)
    if match is None:
        return None
    value = match.group(1)
    for bad, good in (("I", "1"), ("i", "1"), ("l", "1"), ("O", "0"),
                      ("X", "1"), ("x", "1")):
        value = value.replace(bad, good)
    if not value.isdigit():
        return None
    return int(value)


def join_name(cell: str) -> str:
    """A name cell's words, with letter-spacing undone.

    This printing letter-spaces some names, so Kekri arrives as the five
    words "K e k r i". A run of two or more single-character words is joined
    up; anything longer is left alone, because a genuine one-letter word in
    an Indian constituency name of this period does not occur but an initial
    might, and joining only runs of two or more leaves those untouched.
    """
    words = cell.split()
    out: list[str] = []
    run: list[str] = []
    for word in words:
        if len(word) == 1 and word.isalpha():
            run.append(word)
            continue
        if len(run) >= 2:
            out.append("".join(run))
        elif run:
            out.extend(run)
        run = []
        out.append(word)
    if len(run) >= 2:
        out.append("".join(run))
    elif run:
        out.extend(run)
    return clean_name(" ".join(out))


# A hyphen at a line break, which is a hyphen followed by a space and then a
# lower-case letter. Joining those is mechanical and is what this archive
# already does to the prose of the other editions; it is not a correction of
# the name. "Ajmer-VI (Dhai-Din-Ka- Jhopra)" is one word broken over a line.
LINE_BREAK_HYPHEN = re.compile(r"-\s+(?=[a-z])")
# Leader dots and scanner dirt at either end of a cell. Trailing rubbish is
# stripped because it is demonstrably not part of the name - the table sets
# leader dots between a short name and its extent - while anything inside the
# name is left exactly as the scan gave it and flagged instead.
EDGE_RUBBISH = re.compile(r"^[^0-9A-Za-z(]+|[^0-9A-Za-z)]+$")


def clean_name(text: str) -> str:
    """A name with its line breaks joined and its edges cleared of dirt."""
    joined = LINE_BREAK_HYPHEN.sub("-", " ".join(text.split()))
    return C.tidy_name(EDGE_RUBBISH.sub("", joined))


def stitch(left: str, right: str) -> str:
    """Two fragments of one cell that were printed on different rows.

    A fragment ending in a hyphen was broken at a line end, so the halves
    join with nothing between them; otherwise they join with a space. Whether
    the hyphen itself survives is decided the way the rest of this archive
    decides it, by the case of what follows: a lower-case continuation means
    the hyphen only marked the break and goes ("Munici-" + "pality"), while a
    capital means the word was hyphenated anyway and the printing broke it at
    its own hyphen ("Dhai-Din-Ka-" + "Jhopra)", "BEAWAR SUB-" + "DIVISION").

    Deciding this on the row break rather than on the text is the point.
    Stripping the trailing hyphen as dirt before the halves were joined is how
    this printed "Dhai-Din-Ka Jhopra" for one revision, and keeping it
    unconditionally is how it printed "Munioi-pality" for the next.
    """
    left, right = left.strip(), right.strip()
    if not left:
        return right
    if not right:
        return left
    if left.endswith("-"):
        if right[:1].islower():
            return left[:-1] + right
        return left + right
    return left + " " + right


def normalise(name: str) -> str:
    """A name reduced to its letters, upper case.

    Everything that is not a letter goes, so that the title's "Patiala and
    East Punjab States Union" and a scan that prints it with stray commas or
    broken spacing compare equal, and so that P.E.P.S.U. and PEPSU do.
    """
    return "".join(ch for ch in name.upper() if ch.isalpha())


def distance(left: str, right: str) -> int:
    """Levenshtein distance, for comparing a scanned name with a known one."""
    if left == right:
        return 0
    previous = list(range(len(right) + 1))
    for i, a in enumerate(left, start=1):
        current = [i]
        for j, b in enumerate(right, start=1):
            current.append(min(previous[j] + 1, current[j - 1] + 1,
                               previous[j - 1] + (a != b)))
        previous = current
    return previous[-1]


def page_texts(doc: Any) -> list[str]:
    return [page.get_text() for page in doc]


def sections(doc: Any, issue: dict[str, Any]) -> list[dict[str, Any]]:
    """The tables in this issue, each with the order and house it belongs to.

    An issue may carry one order or six. A table belongs to the order whose
    TITLE last appeared before it, which is how the six orders of 15 November
    are told apart: each prints its own title and then its own table, and
    three of those tables are headed nothing but "TABLE", so position in the
    issue is the only thing that says which order a table belongs to.

    A table runs from the page its heading is printed on to the page before
    the next heading, the next order's title, or an appendix - and every page
    between those is part of it, whether or not the repeated column headings
    survived the scan there. Relying on those headings to find the
    continuation pages does not work: Assam's fourth assembly page reads
    "T^ame of Constituency" and its eighth "Nome of Oonstitunuoy", and a page
    dropped from the middle of a table is a hole in the register rather than
    a visible refusal.

    An order whose table carries no legible heading takes every page from its
    title to the appendix - but only where the order has a single table. In
    five of these issues the word TABLE does not survive anywhere at all, and
    those orders cover both houses, so there is nothing in the document to
    say where the parliamentary table ends and the assembly table begins.
    Those are refused as a pair rather than guessed at, and the refusal is
    reported.
    """
    texts = page_texts(doc)
    wanted = issue["orders"]
    titles = {normalise(order["title_state"]): order for order in wanted}
    marks: list[dict[str, Any]] = []
    for number, text in enumerate(texts):
        if APPENDIX.search(text):
            marks.append({"kind": "appendix", "page": number})
        for letter, word in TABLE_HEAD.findall(text):
            marks.append({"kind": "table", "page": number,
                          "letter": (letter or "").upper(),
                          "house": (HOUSE_OF_LETTER.get((letter or "").upper())
                                    or house_of_word(word))})
        for houses, state in ORDER_TITLE.findall(text):
            seen = normalise(state)
            order = next((o for name, o in titles.items()
                          if distance(name, seen) <= 2), None)
            marks.append({"kind": "title", "page": number, "order": order,
                          "state": " ".join(state.split()).upper()})
    stops = sorted({m["page"] for m in marks
                    if m["kind"] in ("table", "appendix")}
                   | {m["page"] for m in marks
                      if m["kind"] == "title" and m["order"] is not None})
    # Which order is in force at each page, from the titles seen so far.
    in_force: dict[int, dict[str, Any] | None] = {}
    current = wanted[0] if len(wanted) == 1 else None
    for number in range(len(texts)):
        for mark in marks:
            if (mark["kind"] == "title" and mark["page"] == number
                    and mark["order"] is not None):
                current = mark["order"]
        in_force[number] = current
    out: list[dict[str, Any]] = []
    taken: set[tuple[str, str]] = set()
    for mark in marks:
        if mark["kind"] != "table":
            continue
        order = in_force.get(mark["page"])
        if order is None:
            continue
        house = mark["house"]
        if house is None:
            # A heading with neither a letter nor a legible house word. An
            # order covering one house has only one table for it to be, and
            # an order covering two does not, so it is left alone.
            siblings = [o for o in wanted if o["state"] == order["state"]]
            if len(siblings) != 1:
                continue
            house = order["house"]
        if house != order["house"]:
            match = next((o for o in wanted if o["state"] == order["state"]
                          and o["house"] == house), None)
            if match is None:
                continue
            order = match
        key = (order["state"], house)
        if key in taken:
            continue
        taken.add(key)
        later = [s for s in stops if s > mark["page"]]
        last = (min(later) - 1) if later else len(texts) - 1
        out.append({"order": order, "house": house,
                    "first_page": mark["page"],
                    "last_page": max(last, mark["page"]),
                    "found_by": "its own table heading"})
    for order in wanted:
        if (order["state"], order["house"]) in taken:
            continue
        if len([o for o in wanted if o["state"] == order["state"]]) != 1:
            continue
        pages = [m["page"] for m in marks
                 if m["kind"] == "title" and m["order"] is order]
        appendix = [m["page"] for m in marks if m["kind"] == "appendix"]
        first = (min(pages) + 1) if pages else 1
        last = (min(a for a in appendix if a > first) - 1
                if any(a > first for a in appendix) else len(texts) - 1)
        if last >= first:
            out.append({"order": order, "house": order["house"],
                        "first_page": first, "last_page": last,
                        "found_by": "no legible table heading: every page "
                                    "from the order to the appendix"})
    return sorted(out, key=lambda section: section["first_page"])



def column_count(doc: Any, section: dict[str, Any]) -> int:
    """Four columns, or five where the order reserves for the Tribes too."""
    first = max(0, section["first_page"] - 2)
    opening = "".join(doc[page].get_text()
                      for page in range(first, section["first_page"] + 1))
    return 5 if TRIBES.search(opening) else 4


def identify(doc: Any, issue: dict[str, Any], order: dict[str, Any],
             section: dict[str, Any] | None = None) -> dict[str, Any]:
    """What the document says about itself, against what it was fetched as.

    Three things are looked for and they are not of equal weight. The order's
    own TITLE must name the state expected: that is the check, because a wrong
    issue carries a different state's order and no amount of OCR damage turns
    Bihar into Bombay. The masthead number and the S.R.O. number are
    corroboration, and they are reported whether or not they survived the
    scan, because a number the scan lost is not evidence of anything either
    way and pretending otherwise would be the same mistake as treating a
    blank cell as a nought.
    """
    # The masthead is on the issue's first page; the order's own title is
    # wherever in the issue that order begins, which for the fourth order of
    # a six-order issue is not near the front. The 15 November issue carries
    # Coorg's title on its eighth page, and reading only the first few pages
    # of the issue could not find it.
    looked = [0]
    if section is not None:
        looked += [n for n in range(max(0, section["first_page"] - 4),
                                    section["first_page"] + 2)
                   if n < len(doc)]
    else:
        looked += [n for n in range(1, min(6, len(doc)))]
    head = "".join(doc[page].get_text() for page in sorted(set(looked)))
    sro = SRO_LINE.findall(head)
    number = GAZETTE_NUMBER.search(head)
    titles = {" ".join(state.split()).upper()
              for _, state in ORDER_TITLE.findall(head)}
    expected = order["title_state"].upper()
    printed = [" ".join(value.split()).upper() for value in sro]
    return {
        "order_title_states_printed": sorted(titles),
        "order_title_state_expected": expected,
        "title_names_expected_state": any(
            distance(normalise(seen), normalise(expected)) <= 2
            for seen in titles),
        "sro_printed": printed[:8],
        "sro_expected": order["sro"],
        "sro_agrees": order["sro"] is not None
        and order["sro"].upper() in printed,
        "gazette_number_printed": int(number.group(1)) if number else None,
        "gazette_number_expected": issue["gazette_number"],
        "gazette_number_agrees": (bool(number)
                                  and int(number.group(1))
                                  == issue["gazette_number"]),
    }



ALPHANUMERIC = re.compile(r"[0-9A-Za-z]")
# A printed column number, and the fewest of them a row must hold before that
# row is taken for the column-number row rather than for data.
COLUMN_NUMBER = re.compile(r"^[\[\(]?[0-9IilO]{1,2}[.,;:\]\)]?$")
MIN_COLUMN_NUMBERS = 2
# The narrowest white band that may be taken for a column boundary.
MIN_BAND = 3.0
# The fewest cells a count column needs before its content is judged. One -
# that is, every column with anything in it is judged, and none abstains.
# Three was tried, the thought being that a single speck of dirt in an empty
# reservation column should not veto a page whose other columns are plainly
# right. It admitted pages, and what those pages did was not uniform:
# Assam's assembly table went from 42 seats to 53 and Bombay's from 174 to
# 185, while Delhi fell from 22 constituencies to 6. Delhi is the
# informative one. Reading MORE pages made it read FEWER constituencies,
# which means the admitted pages were gridded wrongly and their rows, having
# no seat count where one was expected, were folded into the entries above
# them as wrapped names. So the lesson is not about the threshold. It is that
# the content witness is not strong enough to police a grid it did not
# measure, and the strict form is kept because a page refused costs coverage
# while a page wrongly admitted costs correctness.
MIN_CELLS_TO_JUDGE = 1


# How far down the page the stacked column headings and the column-number row
# may reach, as a share of the height. The headings of these tables run to
# four lines - "Total number of seats", "Seats reserved for Scheduled Castes",
# "Scheduled Tribes" - so the number row beneath them can sit a long way
# down, while anything in the lower half of the page is data or dirt.
HEADING_REGION = 0.40


def _candidate_rows(page: Any) -> list[list[Any]]:
    """Rows in the heading region holding only numbers and punctuation."""
    limit = float(page.rect.height) * HEADING_REGION
    rows: dict[int, list[Any]] = {}
    for word in page.get_text("words"):
        if word[1] < limit:
            rows.setdefault(int(word[1] / C.ROW_HEIGHT), []).append(word)
    out: list[list[Any]] = []
    for key in sorted(rows):
        tokens = sorted(rows[key], key=lambda word: word[0])
        texts = [word[4].strip() for word in tokens]
        numbers = [t for t in texts if COLUMN_NUMBER.match(t)]
        plain = [t for t in texts if not ALPHANUMERIC.search(t)]
        if (len(numbers) >= MIN_COLUMN_NUMBERS
                and len(numbers) + len(plain) == len(texts)):
            out.append(tokens)
    return out


def _anchors_in(tokens: list[Any], columns: int) -> dict[int, float]:
    """Read one candidate row as column numbers, keeping what is consistent.

    A number is taken as column k only if it reads as k and lies to the right
    of every number already accepted. Requiring both means a misread digit is
    skipped rather than allowed to put a column in the wrong place: Assam's
    second assembly page prints 1, 2, 3, 4 and then a 9 where the 5 should
    be, and the 9 is dropped because 9 is not 5 - not because it looks wrong.
    """
    out: dict[int, float] = {}
    for word in tokens:
        text = word[4].strip()
        if not COLUMN_NUMBER.match(text):
            continue
        value = digits(text)
        if value is None:
            continue
        index = value - 1
        centre = (word[0] + word[2]) / 2
        if not 0 <= index < columns or index in out:
            continue
        if out and (index <= max(out) or centre <= max(out.values())):
            continue
        out[index] = centre
    return out


def number_row(page: Any, columns: int = 5) -> list[Any] | None:
    """The row of column numbers the table prints beneath its headings.

    This is the table saying where its own columns are, and it is the only
    witness that speaks for a column which is EMPTY on the page in hand. That
    is why it is needed: the white bands of `white_bands` are measured between
    words, so a reservation column with nothing in it leaves no band to find.

    It is looked for by scanning the whole heading region, not by walking down
    from the first row below the headings and stopping at the first row that
    is not numbers. Stopping was one bug: delimitation_common's header_bottom
    clears the running head and the rule but leaves the stacked column
    headings, so the first row below it holds the word "Scheduled" and the
    scan gave up before reaching the numbers, on seven of Assam's ten
    assembly pages.

    Taking the FIRST qualifying row was the other bug, and a quieter one. The
    second Ajmer page carries a stray pair of ones at y=160, six points above
    its real number row, both of them over in the count band; read as column
    numbers they give a single anchor in the wrong place, the page could not
    be measured, and Ajmer silently halved. So every candidate is read and
    the one that behaves most like a row of column numbers is taken: the most
    anchors that ascend in step with their own values, and on a tie the one
    spanning the most of the page, since the real row runs from the name
    column to the last count column while a stray sits in one place.
    """
    best: tuple[int, float] | None = None
    chosen: list[Any] | None = None
    for tokens in _candidate_rows(page):
        anchors = _anchors_in(tokens, columns)
        if not anchors:
            continue
        span = max(anchors.values()) - min(anchors.values())
        score = (len(anchors), span)
        if best is None or score > best:
            best, chosen = score, tokens
    return chosen


def start_of_data(page: Any) -> float:
    """The y below which this page's constituencies start.

    Below the stacked column headings, and then below the printed
    column-number row as well, which matters more than it sounds. On the
    second Ajmer page the printed "3" sits at x=376 while that column's
    figures sit at x=387, so leaving the number row in the measurement moves
    the column's left edge eleven points to the left, closes the white band
    between the extent and the figures to under two points, and the boundary
    is then not found at all.
    """
    limit = float(page.rect.height) * HEADING_REGION
    start_y = C._header_bottom(page)
    if start_y > limit:
        # delimitation_common's header_bottom looks for the rule under the
        # running head and on these scans sometimes finds something near the
        # foot instead - y=601 on a 660-point page, which leaves nine words
        # of the table to read. A header cannot be most of the page, so a
        # figure past the heading region is not a header and is discarded.
        start_y = 0.0
    row = number_row(page)
    if row is not None:
        start_y = max(start_y, max(word[3] for word in row))
    return start_y


def anchors_of(page: Any, columns: int) -> dict[int, float]:
    """This page's printed column numbers, as column index to x centre."""
    row = number_row(page, columns)
    return _anchors_in(row, columns) if row else {}


def pitch_of(doc: Any, pages: list[int], columns: int) -> float | None:
    """How far apart this table's count columns are, in points.

    Measured over the whole table rather than page by page, because a page may
    print only one of its count-column numbers legibly and one number gives no
    spacing. The count columns are narrow and set to a common measure - a seat
    count is one or two digits - so the spacing is a property of the table,
    while the page's offset is a property of the scanning and is taken from
    that page's own numbers.
    """
    seen: list[float] = []
    for number in pages:
        anchors = anchors_of(doc[number], columns)
        counts = sorted(index for index in anchors if index >= 2)
        for left, right in zip(counts, counts[1:]):
            if right - left == 1:
                seen.append(anchors[right] - anchors[left])
    if not seen:
        return None
    seen.sort()
    return seen[len(seen) // 2]


def white_bands(words: list[Any]) -> list[tuple[float, float]]:
    """The vertical white bands of a page: where no word lies at all.

    This replaces ranking the gaps between word STARTS, which does not work
    on these pages and fails in a way worth recording. The name column is
    wide and sparsely filled, so it contains large internal gaps: on the
    first Ajmer page the widest gap between word starts is the 28 points
    between "Ajmer-I" and "(South West)", which beats the 12 points between
    the names and the extents. Ranked by width, the name/extent boundary came
    out at x=83, in the middle of the first word of every name.

    A column boundary cannot cut through a word, and that is the whole fix:
    measuring the white space between word BOXES rather than between their
    starts, the "gap" at 83 does not exist, because the word beginning at 69
    runs through it. Words with no letter or digit in them are left out, since
    a stray mark or a dot leader cannot define a column and one of them -
    a single bullet at x=395 on the second page - otherwise bridged two count
    columns into one.
    """
    spans = sorted((word[0], word[2]) for word in words
                   if ALPHANUMERIC.search(word[4]))
    out: list[tuple[float, float]] = []
    current: list[float] | None = None
    for left, right in spans:
        if current is None:
            current = [left, right]
            continue
        if left <= current[1]:
            current[1] = max(current[1], right)
            continue
        out.append((current[1], left))
        current = [left, right]
    return [(a, b) for a, b in out if b - a >= MIN_BAND]


class Geometry:
    """What a table's own good pages teach about where its columns sit.

    The problem this solves is that neither witness to a column boundary
    works on every page, and the reasons are different.

    The white bands - the full-height gaps between words - give the true
    boundaries, including for the wide and unequal name and extent columns
    whose printed numbers say nothing about where they divide. But a band
    exists only where NO row bridges the gap, so on a dense page a single
    long extent closes it, and on a page where a reservation column is empty
    there is no gap to find at all. Over this set of orders the bands alone
    place every boundary on about a third of the pages.

    The printed column numbers survive on most pages and speak for empty
    columns too, but they are centres, not boundaries: midway between the "1"
    and the "2" of Ajmer's table is x=199, well inside the extent text.

    So the geometry of the table is learnt from the pages where the bands DO
    place every boundary, and expressed in terms the numbers can carry to the
    other pages: where each boundary falls between its two column numbers, as
    a fraction of the distance between them, and where each column's number
    sits relative to the first count column, as a fraction of the page width.
    The first is a property of the printing and is constant down the table;
    the second lets a page that lost the numbers for its name and extent
    columns still be read, because it has not lost the geometry, only the
    print of it. The page's own offset and the scanner's own scale stay with
    the page, which is where they belong.
    """

    def __init__(self, columns: int, pitch: float | None) -> None:
        self.columns = columns
        self.pitch = pitch
        self._ratios: dict[int, list[float]] = {}
        self._offsets: dict[int, list[float]] = {}
        self._margins: dict[int, list[float]] = {}

    def learn(self, page: Any, anchors: dict[int, float],
              boundaries: list[float], left_edge: float | None = None) -> None:
        """Record what one page where the bands worked says about the table."""
        width = float(page.rect.width)
        if left_edge is not None:
            for index, boundary in enumerate(boundaries):
                self._margins.setdefault(index, []).append(
                    boundary - left_edge)
        if 2 in anchors and width:
            for index, centre in anchors.items():
                self._offsets.setdefault(index, []).append(
                    (centre - anchors[2]) / width)
        for index in range(self.columns - 1):
            if index not in anchors or index + 1 not in anchors:
                continue
            span = anchors[index + 1] - anchors[index]
            if span <= 0:
                continue
            place = (boundaries[index] - anchors[index]) / span
            if 0.0 < place < 1.0:
                self._ratios.setdefault(index, []).append(place)

    @staticmethod
    def _median(values: list[float]) -> float:
        values = sorted(values)
        return values[len(values) // 2]

    def ratio(self, index: int) -> float:
        """Where the boundary sits between two column numbers.

        Halfway, for the count columns, because they are of equal width and
        their numbers are centred in them - and that is the default for any
        boundary the good pages never taught, which keeps a table with no
        good page at all from being read on a guess about its wide columns:
        such a table has no learnt ratio for boundary 0 or 1 and `place` then
        declines to measure it.
        """
        if index in self._ratios:
            return self._median(self._ratios[index])
        return 0.5

    def learnt(self, index: int) -> bool:
        return index in self._ratios

    def centres(self, page: Any, anchors: dict[int, float]) -> dict[int, float]:
        """This page's column centres, with the ones it lost filled in."""
        out = dict(anchors)
        width = float(page.rect.width)
        counts = sorted(index for index in out if index >= 2)
        if counts and self.pitch:
            for index in range(2, self.columns):
                if index in out:
                    continue
                nearest = min(counts, key=lambda k: abs(k - index))
                out[index] = out[nearest] + (index - nearest) * self.pitch
        if 2 in out and width:
            for index in range(self.columns):
                if index in out or index not in self._offsets:
                    continue
                out[index] = out[2] + self._median(self._offsets[index]) * width
        return out

    # A third way of placing the boundaries was tried and taken out. For a
    # page that printed no column numbers at all - about a third of them, the
    # number row being the topmost line of the table and the first thing a
    # tight crop takes - this table's measured boundaries were carried over
    # and registered on the left edge of the page's own text. It is left out
    # for a reason of principle rather than a measurement: boundaries
    # inferred from other pages are not a measurement of this one, and the
    # content witness has been shown unable to tell the difference, so such a
    # page could be read wrongly without anything noticing. Those pages are
    # refused instead, and the count of them is in the report.

    def place(self, page: Any, anchors: dict[int, float]) -> list[float] | None:
        """This page's boundaries, or nothing if it cannot be measured."""
        centres = self.centres(page, anchors)
        if any(index not in centres for index in range(self.columns)):
            return None
        ordered = [centres[index] for index in range(self.columns)]
        if any(a >= b for a, b in zip(ordered, ordered[1:])):
            return None
        for index in (0, 1):
            if index < self.columns - 1 and not self.learnt(index):
                return None
        out = []
        for index in range(self.columns - 1):
            span = ordered[index + 1] - ordered[index]
            out.append(ordered[index] + self.ratio(index) * span)
        if any(a >= b for a, b in zip(out, out[1:])):
            return None
        return out


# Reading the printed column RULES off the page image. These are ruled
# tables: a vertical line is printed between every pair of columns, and it is
# there whether or not either column has anything in it on that page, which
# is precisely what the white bands and the printed column numbers each fail
# at. The pages carry no vector drawings - each is a single 1-bit bitmap at
# about 300 dpi - so the rules have to be found in the image.
RULE_DPI = 150
# A rule is a thin dark column with white either side of it. Comparing a
# column against its neighbours a few points away is what separates it from
# the inside of a block of text, which is just as dark but whose neighbours
# are dark too.
RULE_NEAR, RULE_FAR = 3, 9
# How much ink a rule must carry down the band, as a share of its height, and
# how far it must stand out from the white beside it. The printed rules are
# broken and the scans are slightly skewed, so a rule rarely survives as more
# than a third of an unbroken line; what it does keep is its total.
RULE_MIN_INK = 0.18
RULE_MIN_CONTRAST = 0.06
# How far a rule may sit from where the pitch says it should and still be it.
RULE_PITCH_SLACK = 5.0


def ink_profile(page: Any, start_y: float) -> tuple[Any, float] | None:
    """How much ink stands in each column of the table's own band."""
    try:
        import numpy
    except ImportError:  # pragma: no cover - numpy is a hard dependency here
        return None
    top = start_y if start_y else float(page.rect.height) * HEADING_REGION
    bottom = float(page.rect.height) * C.FOOT_MARGIN
    scale = RULE_DPI / 72.0
    pixmap = page.get_pixmap(dpi=RULE_DPI, colorspace=pymupdf.csGRAY)
    rows = numpy.frombuffer(pixmap.samples, dtype=numpy.uint8)
    rows = rows.reshape(pixmap.height, pixmap.width)
    first = max(0, int(top * scale))
    last = min(pixmap.height, int(bottom * scale))
    if last - first < 40:
        return None
    band = rows[first:last, :] < 128
    return band.sum(axis=0) / (last - first), scale


def rule_candidates(page: Any, start_y: float) -> list[tuple[float, float]]:
    """Every column that looks like a printed rule, as (x in points, ink)."""
    import numpy

    found = ink_profile(page, start_y)
    if found is None:
        return []
    ink, scale = found
    width = len(ink)
    padded = numpy.pad(ink, RULE_FAR, mode="edge")
    out: list[tuple[float, float]] = []
    for x in range(width):
        here = float(padded[x + RULE_FAR])
        if here < RULE_MIN_INK:
            continue
        left = padded[x:x + RULE_FAR - RULE_NEAR]
        right = padded[x + RULE_FAR + RULE_NEAR + 1:x + 2 * RULE_FAR + 1]
        beside = max(float(left.max(initial=0.0)), float(right.max(initial=0.0)))
        if here - beside < RULE_MIN_CONTRAST:
            continue
        out.append((x / scale, here))
    merged: list[tuple[float, float]] = []
    for x, strength in out:
        if merged and x - merged[-1][0] < 2.0:
            if strength > merged[-1][1]:
                merged[-1] = (x, strength)
            continue
        merged.append((x, strength))
    return merged


def ruled_grid(page: Any, columns: int, pitch: float | None,
               anchors: dict[int, float], start_y: float) -> list[float] | None:
    """Boundaries from the printed rules, where the rules account for them all.

    Finding the right NUMBER of strong columns is easy and is not enough: on
    pages of dense extent prose a block of text can stand out as sharply as a
    rule, and taking the strongest few then puts a boundary at x=304 on a page
    whose real rules are at 355 and 386. So the candidates are required to
    hang together as a grid rather than merely to be dark.

    The count columns are regularly spaced, so once one rule is found among
    them the rest must stand at the table's own pitch, and a candidate that
    does not is rejected rather than accepted for want of a better. Where this
    page also printed its column numbers, each rule must fall between the two
    numbers it is supposed to divide - the same test the white bands are put
    to in `banded_grid`, and for the same reason.
    """
    if pitch is None:
        return None
    candidates = rule_candidates(page, start_y)
    if len(candidates) < columns - 1:
        return None
    xs = [x for x, _ in candidates]
    wanted = columns - 2
    best: list[float] | None = None
    best_ink = -1.0
    strength = dict(candidates)
    for start in xs:
        run = [start]
        for step in range(1, wanted):
            target = start + step * pitch
            near = [x for x in xs if abs(x - target) <= RULE_PITCH_SLACK]
            if not near:
                break
            run.append(min(near, key=lambda x: abs(x - target)))
        if len(run) != wanted:
            continue
        left = [x for x in xs if x < run[0] - pitch]
        if not left:
            continue
        name_rule = max(left, key=lambda x: strength[x])
        grid_now = [name_rule] + run
        if len(grid_now) != columns - 1:
            continue
        if any(a >= b for a, b in zip(grid_now, grid_now[1:])):
            continue
        bad = False
        for index, boundary in enumerate(grid_now):
            if index in anchors and boundary <= anchors[index]:
                bad = True
            if index + 1 in anchors and boundary >= anchors[index + 1]:
                bad = True
        if bad:
            continue
        total = sum(strength[x] for x in grid_now)
        if total > best_ink:
            best, best_ink = grid_now, total
    return best


def banded_grid(page: Any, columns: int, bands: list[tuple[float, float]],
                anchors: dict[int, float]) -> list[float] | None:
    """Boundaries from the widest white bands, where there are enough.

    Each boundary is checked to lie between the two column numbers it should
    divide, where both of those survived on this page. That check is what
    makes these pages safe to learn from: a page whose widest bands happen to
    be three gaps inside the extent prose would otherwise teach the table a
    geometry that is simply wrong.
    """
    if len(bands) < columns - 1:
        return None
    widest = sorted(bands, key=lambda band: band[1] - band[0],
                    reverse=True)[:columns - 1]
    out = sorted((a + b) / 2 for a, b in widest)
    if any(a >= b for a, b in zip(out, out[1:])):
        return None
    for index in range(columns - 1):
        if index in anchors and out[index] <= anchors[index]:
            return None
        if index + 1 in anchors and out[index] >= anchors[index + 1]:
            return None
    return out


def learn_geometry(doc: Any, pages: list[int], columns: int,
                   pitch: float | None) -> Geometry:
    """Measure the table on every page the white bands can measure."""
    geometry = Geometry(columns, pitch)
    for number in pages:
        page = doc[number]
        anchors = anchors_of(page, columns)
        start_y = start_of_data(page)
        words = [w for w in page.get_text("words") if w[1] > start_y]
        usable = C._measurable(words,
                               foot=float(page.rect.height) * C.FOOT_MARGIN)
        if not usable:
            continue
        found = banded_grid(page, columns, white_bands(usable), anchors)
        if found is None:
            continue
        geometry.learn(page, anchors, found, min(w[0] for w in usable))
    return geometry


def grid(page: Any, columns: int,
         geometry: Geometry) -> tuple[list[float], float, str] | None:
    """This page's column boundaries, and the y its data starts below.

    The boundaries are the middles of the widest white bands, one per
    boundary the table needs. Taking the widest rather than all of them
    matters because a page may show a further band - a short extent column on
    a page of brief entries leaves white space that is not a boundary - and
    the content witness in `witness` then has to agree that each column holds
    what that column of the table holds.
    """
    start_y = start_of_data(page)
    words = [w for w in page.get_text("words") if w[1] > start_y]
    usable = C._measurable(words,
                           foot=float(page.rect.height) * C.FOOT_MARGIN)
    if not usable:
        return None
    anchors = anchors_of(page, columns)
    banded = banded_grid(page, columns, white_bands(usable), anchors)
    if banded is not None:
        return banded, start_y, "the widest white bands between words"
    placed = geometry.place(page, anchors)
    if placed is not None:
        return (placed, start_y,
                "the printed column numbers, placed by the geometry this "
                "table's measurable pages show")
    ruled = ruled_grid(page, columns, geometry.pitch, anchors, start_y)
    if ruled is not None:
        return ruled, start_y, "the column rules printed on the page itself"
    return None


# How far apart two words may be vertically and still be on one row. The text
# lines of these tables are about ten points apart, so five separates them
# cleanly while holding together a line whose words sit a point or two out.
ROW_TOLERANCE = 5.0


def read_rows(page: Any, boundaries: list[float], start_y: float,
              measure: tuple[float, float] | None = None) -> list[C.Cells]:
    """A page's rows, split into cells, grouped by how close together they are.

    This does what delimitation_common.read_cells does but groups the words
    into rows by proximity rather than by dropping each into a fixed-height
    bucket, and the difference is not cosmetic. Nayanagar's seat figure is
    printed at y=497 and its name at y=498. Those are plainly one row, but
    they fall either side of a bucket edge, so the figure was attributed to
    the row above and the name - now figureless - was taken for the wrapped
    tail of Masuda's. Two constituencies became one, Ajmer read 29 seats
    instead of 30, and the referee caught it.
    """
    words = [w for w in page.get_text("words") if w[1] > start_y]
    if not words:
        return []
    out: list[C.Cells] = []
    current: list[Any] = []
    anchor = None
    for word in sorted(words, key=lambda w: (w[1], w[0])):
        if anchor is None or word[1] - anchor <= ROW_TOLERANCE:
            if anchor is None:
                anchor = word[1]
            current.append(word)
            continue
        out.append(_as_cells(current, boundaries, measure))
        current = [word]
        anchor = word[1]
    if current:
        out.append(_as_cells(current, boundaries, measure))
    return [row for row in out if any(cell.strip() for cell in row.cells)]


# A glyph admitted to a count column has to measure like one of this table's
# own seat figures. These are the fractions of the table's numeral width and
# height a glyph may be and still be taken for a numeral.
NUMERAL_WIDTH = (0.60, 1.45)
NUMERAL_HEIGHT = (0.75, 1.30)

# With fewer figures than this there is nothing to learn the measure from,
# and the count columns are read exactly as they come.
MIN_NUMERALS = 5

# Marks this printing sets against a figure, which are not part of it: the
# leader dots that run from a name across to its count, and the specks and
# rule fragments the film leaves behind.
EDGE_MARKS = ".,;:'\"^*<>_|-—•·‘’()[]{}"


def numeral_type(doc: Any, grids: dict[int, Any],
                 columns: int) -> tuple[float, float] | None:
    """How wide and how tall a seat figure is, in this table's own type.

    Measured from the figures the reader already takes without argument: a
    lone numeral standing by itself in a count column. The measure is wanted
    because the scan puts things in these columns that are not figures at
    all, and they are not rare. The printed rule dividing two count columns
    comes through as a stroke a point and three quarters wide and the full
    height of the line, which reads as "1"; a horizontal border comes
    through as a "1" nearly eight points wide and under three tall; a leader
    dot arrives as a bullet. Beside a real figure each of these makes a cell
    like "1 |" that the figure reader then refuses outright, so the
    constituency loses a count it was printed with. A glyph that does not
    measure like a numeral in this type is not one.

    The median of each dimension is taken rather than the range, because the
    stray marks are in the sample as well - West Bengal has a blob fifteen
    points by thirty-seven that reads as "1" - and the median does not care.
    """
    widths: list[float] = []
    heights: list[float] = []
    for number, found in grids.items():
        if found is None:
            continue
        boundaries, start_y = found[0], found[1]
        for word in doc[number].get_text("words"):
            if word[1] <= start_y:
                continue
            index = sum(1 for boundary in boundaries if word[0] >= boundary)
            if not 2 <= index < columns:
                continue
            if word[4].strip() in ("1", "2", "3"):
                widths.append(word[2] - word[0])
                heights.append(word[3] - word[1])
    if len(widths) < MIN_NUMERALS:
        return None
    return statistics.median(widths), statistics.median(heights)


def _numeral(word: Any, measure: tuple[float, float]) -> str | None:
    """The figure this word carries, or nothing, if it is not one.

    Width is allowed for every character the token holds, not every
    character left after the marks are taken off, because the box measures
    what was set and the marks were set too. Ajmer-V's count arrives as the
    single token "1." - the figure with its leader dot inside the same box,
    seven and two thirds points wide against a numeral's five - and
    measuring that against the width of one numeral threw away a figure
    that was plainly printed.
    """
    raw = word[4].strip()
    text = raw.strip(EDGE_MARKS)
    if not text:
        return None
    width, height = word[2] - word[0], word[3] - word[1]
    span = max(1, len(raw))
    if not (NUMERAL_WIDTH[0] * measure[0] <= width
            <= NUMERAL_WIDTH[1] * measure[0] * span):
        return None
    if not NUMERAL_HEIGHT[0] * measure[1] <= height <= (
            NUMERAL_HEIGHT[1] * measure[1]):
        return None
    return text


def _as_cells(words: list[Any], boundaries: list[float],
              measure: tuple[float, float] | None = None) -> C.Cells:
    cells = [""] * (len(boundaries) + 1)
    for word in sorted(words, key=lambda w: w[0]):
        index = sum(1 for boundary in boundaries if word[0] >= boundary)
        text = word[4]
        if measure is not None and index >= 2:
            kept = _numeral(word, measure)
            if kept is None:
                continue
            text = kept
        cells[index] = (cells[index] + " " + text).strip()
    return C.Cells(min(word[1] for word in words), tuple(cells))


def witness(rows: list[Any], columns: int) -> dict[str, Any]:
    """Does each measured column hold what that column of the table holds?

    Column 0 names a constituency, so it is mostly letters; column 1 states
    its extent, so it is long; every column after that holds a seat count, so
    it is a digit or two or nothing. A column that is empty on a page
    abstains. This is the same test the rest of this archive applies, less the
    serial column these tables do not have, and it exists because a grid one
    column out reads the Scheduled Caste figure as the Scheduled Tribe one and
    produces an answer that is wrong about reservation and perfectly
    well-formed.
    """
    if not rows:
        return {"confirmed": False, "why": "no rows"}
    names = [row.cells[0] for row in rows if row.cells[0].strip()]
    lettered = sum(1 for cell in names
                   if sum(ch.isalpha() for ch in cell) > sum(
                       ch.isdigit() for ch in cell))
    extents = [row.cells[1] for row in rows if row.cells[1].strip()]
    mean = (sum(len(cell) for cell in extents) / len(extents)
            if extents else None)
    shares: list[float | None] = []
    counts: list[int] = []
    for index in range(2, columns):
        cells = [row.cells[index].strip() for row in rows
                 if row.cells[index].strip()]
        counts.append(len(cells))
        # A column with one or two cells on this page cannot witness
        # anything: a single speck of dirt in it would be a share of nought
        # and would veto a page whose other columns are plainly right. Three
        # is the fewest that can show a pattern rather than an accident, and
        # the cell counts are reported so that an abstention is visible
        # rather than silent.
        shares.append(None if len(cells) < MIN_CELLS_TO_JUDGE else
                      sum(1 for cell in cells if digits(cell) is not None)
                      / len(cells))
    judged = [share for share in shares if share is not None]
    return {
        "confirmed": bool(names) and lettered / len(names) >= 0.8
        and mean is not None and mean >= 9.0
        and bool(judged) and all(share >= 0.7 for share in judged),
        "name_cells_mostly_letters": (round(lettered / len(names), 3)
                                      if names else None),
        "extent_mean_characters": None if mean is None else round(mean, 1),
        "count_column_numeric_shares": [None if s is None else round(s, 3)
                                        for s in shares],
        "count_column_cells": counts,
    }


# What the name cell of a wrapped name looks like. A name too long for its
# column is continued on the next row, and the continuation leaves evidence:
# the first half ends at a hyphen, or opens a bracket it has not closed, or
# the second half begins in lower case. Absent all three, a capitalised name
# on a row of its own is a name, not the tail of one.
def continues(first: str, second: str) -> bool:
    """Is the second name cell the tail of the first rather than a new name?

    The first version of this asked whether the row had an extent of its own,
    on the reasoning that an extent belongs to the row its name began on.
    That is wrong, and Ajmer proved it: a long name and a long extent wrap
    onto the SAME row, so "Jhopra)" - the tail of "Ajmer-VI
    (Dhai-Din-Ka-" - arrives with extent text beside it and was split off as
    a constituency of its own, making 25 of Ajmer's 24. The evidence has to
    come from the names.
    """
    first, second = first.strip(), second.strip()
    if not first or not second:
        return True
    if first.endswith("-"):
        return True
    if first.count("(") > first.count(")"):
        return True
    letters = [ch for ch in second if ch.isalpha()]
    return bool(letters) and letters[0].islower()


def blocks(rows: list[Any], columns: int) -> list[dict[str, Any]]:
    """The rows cut into constituencies.

    A block opens at a row whose name cell holds something that could be a
    name, and runs to the row before the next such. Its figures are gathered
    from anywhere inside it, because this printing sometimes sets a
    constituency's seat count on the text row above its name rather than
    beside it.

    Two kinds of row open nothing. A heading - "AJMER CITY", "BEAWAR
    SUB-DIVISION" - is in capitals with no extent and no figures, and names
    the division the constituencies beneath it sit in; it is carried as
    context rather than dropped. And a row whose name cell is only digits and
    punctuation is the printed column-number row or a folio.

    A block with no seat count is merged into the one before it, because that
    is what a wrapped name looks like. A block with no seat count and nothing
    before it is reported, not merged, so that it is visible rather than lost.
    """
    opened: list[dict[str, Any]] = []
    district = None
    # True when the last row was not a heading, so the next heading starts a
    # new division rather than continuing the previous one.
    heading_broken = True
    for row in rows:
        name = row.cells[0].strip()
        extent = row.cells[1].strip()
        figures = [digits(cell) for cell in row.cells[2:columns]]
        has_figure = any(value is not None and value > 0 for value in figures)
        if name and not extent and not has_figure and not name.islower():
            letters = [ch for ch in name if ch.isalpha()]
            if letters and not any(ch.islower() for ch in letters):
                # A heading may be set over two or three lines - "BEAWAR
                # SUB-" then "DIVISION", "AJMER AND KEKRI" then
                # "SUB-DIVISIONS." - so consecutive heading rows accumulate
                # into one division name instead of each replacing the last,
                # which left six constituencies filed under "DIVISION".
                piece = join_name(name)
                district = (piece if heading_broken
                            else (district + " " + piece).strip()
                            if district and not heading_broken else piece)
                heading_broken = False
                continue
        heading_broken = True
        if name and NOT_A_NAME.match(name):
            continue
        if name and not NOT_A_NAME.match(name):
            opened.append({"district": district, "name_cell": name,
                           "extent_cell": extent, "figures": [figures],
                           "y": row.y})
            continue
        if opened:
            opened[-1]["extent_cell"] = stitch(
                opened[-1]["extent_cell"], extent)
            opened[-1]["figures"].append(figures)
    out: list[dict[str, Any]] = []
    for block in opened:
        gathered: list[int | None] = []
        for index in range(columns - 2):
            found = None
            for figures in block["figures"]:
                if index < len(figures) and figures[index] is not None:
                    found = figures[index]
                    break
            gathered.append(found)
        name = join_name(block["name_cell"])
        entry = {"district": block["district"],
                 "name": name,
                 "name_ocr_suspect": C.ocr_suspect(name),
                 "extent": " ".join(block["extent_cell"].split()),
                 "seats": gathered[0] if gathered else None,
                 "seats_reserved_sc": gathered[1] if len(gathered) > 1 else None,
                 "seats_reserved_st": gathered[2] if len(gathered) > 2 else None}
        if entry["seats"] in (None, 0) and out:
            previous = out[-1]
            if not continues(previous["name_cell"], block["name_cell"]):
                # Not a wrapped name: a constituency of its own whose seat
                # figure the scan lost.
                #
                # This was found on West Bengal's parliamentary table, which
                # read 33 seats against the 34 it is known to have had with
                # every page confirmed. Folding gave one entry named
                # "Xalna - Katwa . . . Navadwip": Kalna-Katwa and Nabadwip,
                # two constituencies made one because Nabadwip had no count.
                # Kept apart, the entry stood with no seat count and the gate
                # refused the table, which made the damage visible instead of
                # publishing a plausible wrong register - and visible, it
                # turned out to be reparable: the count was printed, and the
                # figure reader had refused the cell because the printed
                # column rule was sitting in it. See numeral_type.
                entry["name_cell"] = block["name_cell"]
                entry["extent_cell"] = block["extent_cell"]
                entry["seats_figure_missing"] = True
                out.append(entry)
                continue
            # A wrapped name. Fold it into the entry above, joining on the
            # raw cells rather than the cleaned names, so a line-break hyphen
            # is still there to be joined on.
            previous["name_cell"] = stitch(previous["name_cell"],
                                           block["name_cell"])
            previous["extent_cell"] = stitch(previous["extent_cell"],
                                             block["extent_cell"])
            continue
        entry["name_cell"] = block["name_cell"]
        entry["extent_cell"] = block["extent_cell"]
        out.append(entry)
    for entry in out:
        entry["name"] = join_name(entry.pop("name_cell"))
        entry["name_ocr_suspect"] = C.ocr_suspect(entry["name"])
        entry["extent"] = " ".join(
            LINE_BREAK_HYPHEN.sub("-", entry.pop("extent_cell")).split())
    return out


HOUSE_NAME = {"ac": "Legislative Assembly", "pc": "House of the People"}


def referee(state: str, house: str) -> dict[str, Any] | None:
    """The seats this state is independently known to have had, or nothing.

    From schema/v0/first_general_election_seats_1951.json, which comes from
    the Election Commission's own statistical report. That register publishes
    only what it could check against a printed subtotal, so what comes back
    here is sometimes nothing: assembly seats are known for all twenty-two
    states that had an assembly, because that whole column reconciles to the
    3,283 printed for the Union, while House of the People seats are known
    only for the nine Part A states. A table with no referee is read and
    withheld, not published on the strength of its own arithmetic.
    """
    if not REFEREE.exists():
        return None
    rows = json.loads(REFEREE.read_text(encoding="utf-8"))["rows"]
    for row in rows:
        if (row["house"] == HOUSE_NAME[house]
                and normalise(row["state_name"]) == normalise(state)):
            return row
    return None


def judge(entries: list[dict[str, Any]], known: dict[str, Any] | None,
          identity: dict[str, Any], pages_read: list[int],
          pages_refused: list[int]) -> dict[str, Any]:
    """Whether this table may be published, and on what evidence."""
    seats = sum(entry["seats"] or 0 for entry in entries)
    by_size = {size: sum(1 for entry in entries if entry["seats"] == size)
               for size in (1, 2, 3)}
    accounted = by_size[1] + 2 * by_size[2] + 3 * by_size[3]
    complete = [entry for entry in entries
                if entry["name"] and entry["extent"] and entry["seats"]]
    corroborated = [identity["sro_agrees"], identity["gazette_number_agrees"]]
    checks = {
        "the order in this issue is the order it was fetched as":
            identity["title_names_expected_state"],
        "a printed identifier of the issue agrees as well":
            any(corroborated),
        "every entry has a name, an extent and a seat count":
            len(complete) == len(entries) and bool(entries),
        "the constituencies account for the seats": accounted == seats,
        "the seats are the seats this state is known to have had":
            known is not None and known.get("seats") == seats,
        "no constituency holds more than three seats":
            all(0 < (entry["seats"] or 0) <= MAX_SEATS for entry in entries),
        "no constituency reserves more seats than it holds":
            all((entry["seats_reserved_sc"] or 0)
                + (entry["seats_reserved_st"] or 0) <= (entry["seats"] or 0)
                for entry in entries),
        "every table page was read on a grid its own content confirms":
            bool(pages_read) and not pages_refused,
    }
    return {
        "published": all(checks.values()),
        "checks": checks,
        "constituencies": len(entries),
        "seats": seats,
        "seats_expected": None if known is None else known.get("seats"),
        "single_member": by_size[1], "double_member": by_size[2],
        "triple_member": by_size[3],
        "seats_reserved_sc": sum(entry["seats_reserved_sc"] or 0
                                 for entry in entries),
        "seats_reserved_st": sum(entry["seats_reserved_st"] or 0
                                 for entry in entries),
        "seats_reserved_sc_expected": (None if known is None
                                       else known.get("seats_reserved_sc")),
        "constituencies_single_expected": (
            None if known is None else known.get("constituencies_single")),
        "entries_whose_seat_figure_the_scan_lost": sum(
            1 for entry in entries if entry.get("seats_figure_missing")),
        "entries_missing_something": [
            entry["name"] for entry in entries if entry not in complete],
    }


def read_table(doc: Any, section: dict[str, Any],
               issue: dict[str, Any]) -> dict[str, Any]:
    """One table of one order: measured, read, and judged."""
    order = section["order"]
    columns = column_count(doc, section)
    pages = list(range(section["first_page"], section["last_page"] + 1))
    identity = identify(doc, issue, order, section)
    pitch = pitch_of(doc, pages, columns)
    geometry = learn_geometry(doc, pages, columns, pitch)
    rows: list[Any] = []
    measured: list[int] = []
    refused: list[int] = []
    witnesses: dict[str, Any] = {}
    grids = {number: grid(doc[number], columns, geometry) for number in pages}
    measure = numeral_type(doc, grids, columns)
    for number in pages:
        found = grids[number]
        if found is None:
            refused.append(number)
            witnesses[str(number)] = {"confirmed": False,
                                      "why": "no grid measured"}
            continue
        # The page is read twice, and the two readings answer different
        # questions. The witness is asked whether this grid is the right
        # grid, and it has to be asked of the page exactly as it comes: if
        # it were shown the filtered reading, a count column that is really
        # extent text would arrive empty rather than full of words, and an
        # empty column abstains where a wrong one vetoes. Filtering the
        # page before the witness sees it would therefore let through
        # misaligned grids that are caught today. The second reading, with
        # the numeral measure applied, is the one the figures are taken
        # from.
        seen = witness(read_rows(doc[number], found[0], found[1]), columns)
        here = read_rows(doc[number], found[0], found[1], measure)
        seen["grid_from"] = found[2]
        seen["boundaries"] = [round(x, 1) for x in found[0]]
        witnesses[str(number)] = seen
        if not seen["confirmed"]:
            refused.append(number)
            continue
        measured.append(number)
        rows.extend(here)
    entries = blocks(rows, columns)
    known = (None if order.get("many_states_in_one_table")
             else referee(order["state"], order["house"]))
    verdict = judge(entries, known, identity, measured, refused)
    if order.get("many_states_in_one_table"):
        verdict["published"] = False
        verdict["checks"]["the seats are the seats this state is known to "
                          "have had"] = False
        verdict["why_no_referee"] = (
            "This order delimits the parliamentary constituencies of all nine "
            "Part C states in one table, and the seats register holds no "
            "per-state figure for them: the House of the People column was "
            "verified for the nine Part A states only. There is therefore "
            "nothing outside this document to check the read against, and a "
            "table that only checks itself is not published here.")
    return {
        "state_name": order["state"].title(),
        "state_code": order["state_code"],
        "house": HOUSE_NAME[order["house"]],
        "house_key": order["house"],
        "order_title": order["order_title"],
        "made_under": order["made_under"],
        "sro": order["sro"],
        "gazette": f"Gazette of India Extraordinary No. "
                   f"{issue['gazette_number']}, Part II Section 3, "
                   f"{issue['gazette_date']}"
                   + (f", S.R.O. {order['sro']}" if order["sro"] else ""),
        "archive_item": issue["archive_item"],
        "archive_file": issue["archive_file"],
        "columns": columns,
        "columns_decided_by": (
            "the order's own recital: it reserves seats for the Scheduled "
            + ("Castes and the Scheduled Tribes, so the table has five "
               "columns." if columns == 5 else
               "Castes only and says nothing of the Tribes, so the table has "
               "four columns and there is no Scheduled Tribe column to "
               "read.")),
        "table_found_by": section["found_by"],
        "count_column_pitch": None if pitch is None else round(pitch, 1),
        "seat_figure_measures": (
            None if measure is None
            else {"width": round(measure[0], 2),
                  "height": round(measure[1], 2),
                  "learnt_from": "the figures standing alone in this table's "
                                 "own count columns",
                  "used_for": "refusing a glyph in a count column that does "
                              "not measure like a figure in this type - a "
                              "printed rule, a leader dot, a speck"}),
        "table_pages": pages,
        "table_pages_measured": measured,
        "table_pages_refused": refused,
        "page_witnesses": witnesses,
        "identity": identity,
        "verdict": verdict,
        "entries": entries,
    }


def read_issue(issue: dict[str, Any]) -> dict[str, Any]:
    path = RAW / issue["local"]
    if not path.exists():
        return {"local": issue["local"], "error": f"missing {path.name}"}
    checksum = hashlib.sha256(path.read_bytes()).hexdigest()
    doc = pymupdf.open(path)
    found = sections(doc, issue)
    tables = [read_table(doc, section, issue) for section in found]
    expected = {(order["state"], order["house"]) for order in issue["orders"]}
    read = {(table["state_name"].upper(), table["house_key"])
            for table in tables}
    return {
        "local": issue["local"],
        "archive_item": issue["archive_item"],
        "archive_file": issue["archive_file"],
        "gazette_number": issue["gazette_number"],
        "gazette_date": issue["gazette_date"],
        "pages": len(doc),
        "checksum_sha256": checksum,
        "checksum_agrees": checksum == issue["sha256"],
        "orders_expected": sorted(f"{s} ({h})" for s, h in expected),
        "orders_whose_table_was_not_found": sorted(
            f"{s} ({h})" for s, h in expected - read),
        "also_in_this_issue": issue.get("also_in_this_issue", []),
        "tables": tables,
    }


def build() -> dict[str, Any]:
    issues = [read_issue(issue) for issue in ISSUES]
    tables = [table for issue in issues for table in issue.get("tables", [])]
    for issue in issues:
        for table in issue.get("tables", []):
            if not issue["checksum_agrees"]:
                table["verdict"]["published"] = False
                table["verdict"]["checks"][
                    "the file is the one whose checksum was recorded"] = False
    published = [t for t in tables if t["verdict"]["published"]]
    return {
        "source_id": SOURCE_ID,
        "edition": EDITION,
        "issues_read": len(issues),
        "tables_read": len(tables),
        "tables_published": len(published),
        "published": sorted(f"{t['state_name']} ({t['house_key']})"
                            for t in published),
        "withheld": sorted(f"{t['state_name']} ({t['house_key']})"
                           for t in tables if not t["verdict"]["published"]),
        "amendments_not_applied": AMENDMENTS,
        "a_refused_figure_is_not_a_lost_one": {
            "what_happened": (
                "West Bengal's parliamentary table read 33 seats against the "
                "34 it is known to have had, with every page confirmed, and "
                "one constituency - Nabadwip - had no count. That was "
                "recorded here as a figure the filming had lost. It was not. "
                "The cell holds \"1 |\": the figure, and the printed rule "
                "dividing the seats column from the next, which the scan put "
                "into the cell as a character. The figure reader refused the "
                "whole cell because it could not read it as a number."),
            "what_is_done_about_it": (
                "A glyph is admitted to a count column only if it measures "
                "like one of that table's own seat figures, the measure "
                "being the median width and height of the figures already "
                "standing alone in those columns. See numeral_type. Each "
                "page is read twice - once as it comes, for the content "
                "witness that decides whether the grid is right, and once "
                "with the measure applied, for the figures - so the measure "
                "cannot change which pages are believed."),
            "what_it_cost_and_gained": (
                "62 glyphs that had been read as figures are now refused, 44 "
                "of them the characters l, i, I and X which the figure "
                "reader normalises to 1 and which measure a quarter the "
                "width or two and a half times the height of a numeral. "
                "Entries showing a lost figure rose from 285 to 308 and one "
                "table became publishable, which is the right direction on "
                "both counts: a refused figure is visible and a wrong one is "
                "not. Refused pages stood at 123 of 260 before the measure "
                "and 123 of 260 after."),
            "what_was_tried_and_not_used": (
                "Recognising the digits off the page image. 1,312 seat "
                "numerals were cropped from these scans and labelled from "
                "the text layer where it had read them, and a "
                "nearest-neighbour classifier over them was cross-validated "
                "by holding out one document at a time. It was right 97.8% "
                "of the time, which is not good enough to put a seat count "
                "in a register - 2% of 1,579 entries is thirty wrong "
                "figures - and a confidence margin did not separate the "
                "errors out. Arithmetic was measured too: a table short by S "
                "seats across m figureless entries constrains them to sum to "
                "S, which pins the figure where m is 1. Across all 29 tables "
                "that held for exactly one, West Bengal, and the page had "
                "already supplied it. The obstacle in the other 27 is the "
                "123 refused pages, which carry away whole entries rather "
                "than single figures."),
        },
        "issues": issues,
    }


AC_OUT = ROOT / "schema" / "v0" / "ac_1951_gazette_register.json"
PC_OUT = ROOT / "schema" / "v0" / "pc_1951_gazette_register.json"


def _rows(built: dict[str, Any], house: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for issue in built["issues"]:
        for table in issue.get("tables", []):
            if table["house_key"] != house:
                continue
            if not table["verdict"]["published"]:
                continue
            for order, entry in enumerate(table["entries"], start=1):
                rows.append({
                    "edition": EDITION,
                    "house": table["house"],
                    "state_name": table["state_name"],
                    "state_code": table["state_code"],
                    "position_in_order": order,
                    "district_or_division": entry["district"],
                    "constituency_name": entry["name"],
                    "constituency_name_ocr_suspect": entry["name_ocr_suspect"],
                    "extent": entry["extent"],
                    "seats": entry["seats"],
                    "seats_reserved_sc": entry["seats_reserved_sc"],
                    "seats_reserved_st": entry["seats_reserved_st"],
                    "legal_order": table["order_title"],
                    "made_under": table["made_under"],
                    "gazette": table["gazette"],
                })
    return rows


def _register(built: dict[str, Any], house: str) -> dict[str, Any]:
    rows = _rows(built, house)
    tables = [t for issue in built["issues"]
              for t in issue.get("tables", []) if t["house_key"] == house]
    published = sorted(t["state_name"] for t in tables
                       if t["verdict"]["published"])
    return {
        "register": f"{house}_1951_gazette",
        "edition": EDITION,
        "house": HOUSE_NAME[house],
        "source_id": SOURCE_ID,
        "quality_grade": GRADE,
        "licence_category": "public_domain",
        "what_this_is": (
            "Constituencies of the 1951 delimitation, read from the Gazette "
            "of India Extraordinary issues the Presidential orders were "
            "published in rather than from the Election Commission's bound "
            "compilation. The compilation's scan loses the seat-count column "
            "on enough rows that nothing from it could be published; see "
            "docs/dpaco_1951_parse_report.json. The Gazette scans are a "
            "different OCR pass over the same printing and the column "
            "survives them."),
        "how_a_state_is_verified": (
            "Eight checks, all of which must hold, and the one that decides "
            "most of them comes from outside the document: the seats read "
            "must equal the seats the state is independently known to have "
            "had, from schema/v0/first_general_election_seats_1951.json, "
            "which is the Election Commission's own statistical report and "
            "owes nothing to this read. The constituencies must account for "
            "the seats, one from a single member, two from a double, three "
            "from a triple. Every entry must have a name, an extent and a "
            "seat count. The order printed in the issue must be the order "
            "the issue was fetched for, proved by its own title naming the "
            "state, with the masthead number or the S.R.O. number agreeing "
            "as well. No constituency may hold more than three seats nor "
            "reserve more seats than it holds. And every page of the table "
            "must have been read on a grid its own content confirms. A state "
            "failing any of them is absent from this register rather than "
            "partly in it."),
        "what_is_not_here_and_why": (
            "A table with no referee is not published, however well it reads. "
            "The seats register verified the House of the People column for "
            "the nine Part A states only, so the seven Part B states' "
            "parliamentary tables and the Part C states' single joint "
            "parliamentary table are read and withheld: there is nothing "
            "outside those documents to check them against, and a table that "
            "only checks itself is not evidence. The three Council of States "
            "orders of 15 November 1951 - Kutch, Manipur and Tripura, which "
            "had no Legislative Assembly - are identified and not read at "
            "all, that house having no referee here."),
        "the_amendments_are_not_applied": (
            "These orders were amended before the election was held, by "
            "S.R.O. 1418 to 1423 of 20 September 1951 and S.R.O. 1691 to "
            "1696 of 2 November 1951, and the amending issues are held but "
            "not applied. So this register is the orders AS FIRST MADE. That "
            "the seat totals still agree with the Election Commission's "
            "figures for the election as held means the amendments moved "
            "boundaries without moving seats between states, which is "
            "evidence about the amendments and not a reason to think them "
            "absent. Anything that needs the constituencies as they stood on "
            "polling day needs those two issues read first."),
        "a_null_reservation_is_not_a_nought": (
            "A nought in a reservation column means the table printed its "
            "nil marker - these tables print a pair of dots - and a null "
            "means the cell came back blank, so nothing is claimed for it. "
            "The distinction is kept rather than flattened, which means the "
            "total of a reservation column is a lower bound. Unlike the "
            "seats, the reservation figures have no verified referee: the "
            "Election Commission's Table 10 agrees with what is read here "
            "for the states where both exist, but that column was never "
            "reconciled to its own printed total, so it corroborates and "
            "does not verify."),
        "names_are_not_corrected": (
            "Names are given as the scan yields them. Line-break hyphens are "
            "joined and leader dots and dirt are stripped from the ends of a "
            "cell, both mechanical; nothing inside a name is altered. Where "
            "a name carries the fingerprints of OCR damage it is flagged by "
            "constituency_name_ocr_suspect rather than guessed at. That flag "
            "is a floor and not the damage rate. It sees a digit or a glyph "
            "no name is set in, a name that begins in lower case because its "
            "first letter is gone, and a capital standing inside a word "
            "where a letter was misread. It cannot see a letter swapped for "
            "another of the same case, and the West Bengal parliamentary "
            "table published here shows what that costs: Ghatal is flagged, "
            "because it arrives as hatal, and Howrah is flagged, because it "
            "arrives as HowTah, but Bankura read as Bankuia, Berhampore as "
            "Berhumpors and Barrackpore as Bfuraekpore are not flagged at "
            "all. Five of its twenty-six names carry the flag and more than "
            "five are damaged. Assembly side, Ajmer-III still prints as "
            "Ajmer-m and Nayanagar as Nnyanagar, both unflagged. Read the "
            "extent, which is long enough to survive the film, before "
            "trusting a name in this register."),
        "position_is_not_a_serial": (
            "These orders carry no serial numbers. position_in_order is where "
            "the entry falls in the order as printed, which is useful for "
            "citation and is not a number the document assigns. Nothing in "
            "this archive should treat it as one."),
        "seats_are_not_constituencies": (
            "Two-member constituencies were lawful until the Two-Member "
            "Constituencies (Abolition) Act, 1961, so a state's seats and "
            "its constituencies are different numbers. Ajmer's 30 seats sit "
            "in 24 constituencies, 18 single-member and 6 double-member. The "
            "seats column holds the seats of that constituency and is never "
            "assumed to be one."),
        "states_published": published,
        "states_read": sorted({t["state_name"] for t in tables}),
        "verdicts": {t["state_name"]: t["verdict"] for t in tables},
        "rows": rows,
    }


def write_outputs(built: dict[str, Any]) -> None:
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(built, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    AC_OUT.write_text(json.dumps(_register(built, "ac"), indent=2,
                                 ensure_ascii=False) + "\n",
                      encoding="utf-8")
    PC_OUT.write_text(json.dumps(_register(built, "pc"), indent=2,
                                 ensure_ascii=False) + "\n",
                      encoding="utf-8")


def main() -> int:
    built = build()
    write_outputs(built)
    for issue in built["issues"]:
        if "error" in issue:
            print(f"{issue['local']}: {issue['error']}")
            continue
        if issue["orders_whose_table_was_not_found"]:
            print(f"  ! no table found for "
                  f"{', '.join(issue['orders_whose_table_was_not_found'])}")
        for table in issue["tables"]:
            verdict = table["verdict"]
            print(f"{table['state_name']:<20} {table['house_key']} "
                  f"pp.{table['table_pages'][0]}-{table['table_pages'][-1]}  "
                  f"{verdict['constituencies']:>4} constituencies, "
                  f"{verdict['seats']:>4} seats "
                  f"(expected {verdict['seats_expected']}), "
                  f"{verdict['single_member']}+{verdict['double_member']}x2"
                  f"+{verdict['triple_member']}x3, "
                  f"{verdict['seats_reserved_sc']} SC, "
                  f"{verdict['seats_reserved_st']} ST "
                  f"-> {'PUBLISHED' if verdict['published'] else 'withheld'}")
            for check, passed in verdict["checks"].items():
                if not passed:
                    print(f"      failed: {check}")
    print(f"\n{built['tables_published']} of {built['tables_read']} tables "
          f"published from {built['issues_read']} issues")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
