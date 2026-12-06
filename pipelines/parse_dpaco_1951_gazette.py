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

  20 September and 2 November 1951, the instruments that ALTERED the tables
  before the election was held: nine amendment orders made by the President
  under section 12 of the Representation of the People Act, 1950 (No. 146,
  S.R.O. 1418 to 1426) and eleven corrigenda signed by a Joint Secretary
  (No. 169, S.R.O. 1691 to 1701). Both issues are read, order by order, and
  neither is applied; see AMENDING_ISSUES and WHAT THE AMENDMENTS REACH.

WHAT THE AMENDMENTS REACH, which is the difference between this register and
the constituencies as they stood on polling day. Both amending issues have
been read and neither is applied, so this is the orders AS FIRST MADE - but
reading them settles which published table each instrument can reach, and it
is almost none of them. An order cannot be amended before it is made, and no
instrument in either issue names Coorg, Vindhya Pradesh or Ajmer, whose
orders were made on 15 and 18 November 1951, after both issues. West Bengal's
amendment, S.R.O. 1425, reaches only Table B - it substitutes "Chhatri and
Pathra" for "Chhatri, Dumuria and Chunpara" in the extents of Gopiballavpur
and Jhargram, both assembly constituencies - and the West Bengal table
published here is Table A. ONE instrument reaches ONE published table: S.R.O.
1701 corrects one word of one extent in the Himachal Pradesh order, "at page
1052, against the Sandhol constituency, for 'Dhar' in line 1 of column 2,
read 'Pihr'". The page of that order carrying Sandhol prints the folio 1052
and its extent begins "Pandol, Dhar, Chaimtra", so the instrument and the
table agree about where the word is. That row carries the correction rather
than having it applied, because silently correcting one state's text would
make the edition inconsistent with its own description of itself; and the
word is looked for and counted, because a correction naming a word no longer
in the row would be a false instruction. It must be applied as a NAME and
not as a word: the same extent holds Gadi-Dhar, Dharta and Dharampur.

Eight of the eleven corrigenda correct an order "as modified by Parliament",
which is a stage of these orders' history this archive does not record at
all. The September record here was short before this reading: it had six
orders where there are nine, and left out three of the states whose orders it
amends - Madhya Pradesh, Punjab and Hyderabad.

WHAT THIS READS AND WHAT IT REFUSES. Twenty-nine tables are measured and FIVE
are published, each accounting for its referee's seats exactly: Ajmer's
assembly order (24 constituencies, 30 seats), Coorg's (18 and 24), Himachal
Pradesh's (28 and 36), Vindhya Pradesh's (48 and 60), and West Bengal's
parliamentary order (26 and 34), whose names are the worst of any table
published here and whose cut into 26 constituencies has no referee - the
seats register carries no constituency breakdown for any state. Every other
table is withheld, and the reasons divide into three kinds, all of them
stated per table in docs/dpaco_1951_gazette_parse_report.json.

  Most are short of their own seats, for two reasons that compound. Pages are
  refused: the gate asks that EVERY page of a table be read on a grid its own
  content confirms, and 47 of 242 are not. And within the pages that are
  read, individual seat figures are missing from the scan - 377 entries of
  2,244. Uttar Pradesh's assembly table reads 337 of its 430 seats, Bihar's
  289 of 330, Bombay's 269 of 315. Not one table anywhere, published or
  withheld, reads MORE seats than its referee allows, nor more reserved seats
  than the referee allows either: this reading loses seats, it does not
  invent them. The obstacle in these tables is the refused pages, which carry
  away whole entries, and not the missing figures: across all 29 tables the
  seat total pinned a missing figure by arithmetic alone in exactly one case,
  West Bengal's, and the page itself had already supplied it. See
  numeral_type.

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

HOW MANY COLUMNS THE TABLE HAS is decided before anything is measured, and
getting it wrong is worse than failing to measure. Four columns - name,
extent, total seats, Scheduled Castes reserved - or five where the order
reserves for the Scheduled Tribes as well. Two witnesses answer and five wins
if EITHER says so, because each can only fail by missing a column that is
there: the order's own recital, and a Scheduled Tribes heading printed over a
count column on any page of the table. The recital alone was not enough.
Bihar's assembly order prints it as "SshedoW Tribe-j" and Hyderabad's as
"Scheduled Tribal", so both were read on four columns when they have five,
and every Scheduled Tribe figure was read as a Caste reservation: Bihar's
table gave 59 Caste seats against the 44 Bihar is independently known to have
reserved. Coorg was the third, and it RECONCILED anyway at 24 seats of 24,
because the figures in its Tribe column are three - being right about the
seats is not being right about the table. See tribe_column_printed.

HOW A TABLE IS VERIFIED. Nine checks, and the one that does the work comes
from outside the document: the seats read must equal the seats the state is
independently known to have had, from
schema/v0/first_general_election_seats_1951.json, which is the Election
Commission's own statistical report and owes nothing to this read. Then: the
constituencies must account for the seats; every entry must have a name, an
extent and a seat count; the order in the issue must be the order the issue
was fetched for, proved by its own title naming the state with a printed
identifier agreeing as well; no constituency may hold more than three seats
nor reserve more than it holds; the Scheduled Caste seats must not be MORE
than the state is known to have reserved, where the referee reconciled that
column, which is the check that caught the missing fifth column; and every
table page must have been read on a grid its own content confirms.

HOW A PAGE IS MEASURED, which is where the work went. Each boundary is taken
from the witness that can see it, because no one of the three sees them all.
Of 252 table pages, 193 are measured: 111 by the white bands, 52 by the
printed column numbers, 30 by the printed rules.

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

WHERE THE TABLE BEGINS AND ENDS, which is what took the refusals from 123 of
260 pages to 59 of 252. A refused page is not a lost figure but a lost page,
and a table with one page refused is withheld entire, so this was the whole of
what stood between four published tables and the rest. None of it is
recognition: it is all a matter of not reading, as table, things that are not
the table.

  THE HEADINGS ABOVE IT are set stacked over the count columns - "Total
  number of seats", "Scheduled Castes reserved" - so left in they are read as
  data, their words make a count column look non-numeric, and the grid itself
  is measured against type that is not the table's. Three witnesses say where
  the data starts and the LOWEST wins, because each can be too high and none
  can be too low: the rule under the running head, the headings read off the
  page's own words, and the printed column-number row. See start_of_data.

  THE SIGN-OFF BELOW IT is set across the count columns too: the file
  reference, the President's name over "President", the Secretary's over
  "Secretary", then the printer's imprint. Seven pages were refused for
  signing off. The cut is measured on the page AS IT COMES and applied to the
  filtered reading as well, because the filter throws the signature away as a
  glyph that cannot be a numeral and the sign-off then becomes invisible. See
  closes_the_order and table_bottom.

  PAGES THAT ARE NOT THIS TABLE'S. The range runs to the next thing
  recognised in the issue, so an unrecognised next thing over-runs it. A
  TRAILING leaf with no text and no ink is a blank verso and no longer blocks
  its table; a blank INSIDE a range still does, because that would be a
  dropped leaf and data lost in silence. A trailing page on which a different
  order begins - Coorg's range took in the first page of the Kutch Council of
  States order - belongs to that order. See blank and opens_another_order.

  AND WHAT THE WITNESS IS SHOWN. The witness answers whether the grid is
  right, which is a question about WORDS in a count column, not about dirt;
  so it sees the page raw, and the figures are read from the filtered page. A
  count column too sparse to judge abstains rather than refusing, unless
  every column is that sparse, in which case the page is judged on them
  anyway: being too sparse to judge is not the same as being wrong, but it
  cannot become a way of passing on no evidence either. See witness.

  AND PAGES THAT ARE NOT TABLE AT ALL. Madhya Bharat's order is followed by
  an APPENDIX listing the villages of each tehsil its extents refer to by
  item number, and ten of the eighteen pages given to that table are the
  appendix: running village lists set the full width of the page with no
  columns in them. A page leaves the range only on POSITIVE evidence of what
  it is - the appendix heading in capitals at the top of the page with the
  first item beneath it - and never for being unmeasurable, which would be
  circular. The cost is worth stating: that appendix is part of the order,
  and the extents of Madhya Bharat's table and Bhopal's refer to it, so those
  extents are incomplete here. See opens_an_appendix.

  Of the 47 refusals that remain, 25 yielded no grid at all from any of the
  three witnesses, which is the grid finder's limit and a separate problem.
  Uttar Pradesh's parliamentary table shows that it is not a small one: five
  of its seven pages print no column numbers at all, its white bands place
  two of the three boundaries needed, and the rules found in the image stand
  at a spacing of about 27.8 points while the bands on its measurable pages
  put the count columns 21 apart. Two witnesses that disagree do not make a
  measurement. The other 22 were read on a grid their content then vetoed,
  which is the gate working: on several the boundaries had shifted far enough
  left that place names were landing in a count column.

A FIGURE NO CONSTITUENCY COULD HOLD IS NOT A FIGURE. Two-member
constituencies were ordinary in 1951 and three-member ones existed, but four
was not possible, so a count cell reading 8 or 9 is not a seat count however
cleanly it measures as a numeral. Hyderabad's assembly table had four such
cells, putting 35 seats into it that the Gazette does not print and carrying
it to 176 against the 175 Hyderabad is known to have had - the only over-read
this reading has ever produced, and it lasted one run. Forty-five such cells
are refused across the edition and counted in the report. An entry reading
"Makhtal, 9 seats" states something about the Gazette that is false; an entry
with no figure states what is true. See seat_figure.

A GROUPING HEADING IS NOT A CONSTITUENCY. Several tables set a district
heading over the constituencies of each district, and where it is in capitals
it was already recognised; Himachal Pradesh sets its in ordinary case -
"Mandi District", "Chamba District" - and those four headings were being read
as constituencies with a name, no extent and no seat count. Himachal accounted
for all 36 of its seats across what it called 32 constituencies, four of which
were its district headings; it has 28, and it publishes. The row decides and
not the word: eight constituencies here are NAMED after a district or a taluka
and each has an extent and a seat count, so none is touched. No row is dropped
for merely having no extent, because a constituency whose extent the scan lost
must stay visible as damage. See grouping_heading.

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

# The two issues that alter the orders above rather than making them, read
# order by order so that the gap between this register and the election as
# actually held is a list and not a gesture. The earlier version of this
# table recorded both issues by a range of S.R.O. numbers and a list of
# states, and both ranges were short: September runs to 1426 and carries
# nine orders, not six, and November runs to 1701 and carries eleven. Three
# states the September issue amends - Madhya Pradesh, Punjab and Hyderabad -
# were missing from the record altogether.
#
# "tables" is which of an order's tables the instrument reaches into, as the
# instrument itself says: "A" for Table A, the House of the People, "B" for
# Table B, the Legislative Assembly. A Part C assembly order has no lettered
# tables, and for those it is "the whole order". This matters because it is
# what decides whether a table PUBLISHED here is affected: West Bengal's
# amendment reaches only Table B, and the West Bengal table published here
# is Table A.
AMENDING_ISSUES: list[dict[str, Any]] = [
    {
        "gazette_number": 146,
        "gazette_date": "1951-09-20",
        "archive_item": "in.gazette.e.1951.257",
        "local": "amend_sep_1951_257.pdf",
        "what_these_are": (
            "Amendment orders made by the President under section 12 of the "
            "Representation of the People Act, 1950, each signed RAJENDRA "
            "PRASAD, President. They substitute entries in the tables: the "
            "West Bengal order, for instance, substitutes \"Chhatri and "
            "Pathra\" for \"Chhatri, Dumuria and Chunpara\" in the extents "
            "of Gopiballavpur and Jhargram."),
        "orders": [
            {"sro": "1418", "state": "Assam", "tables": ["B"]},
            {"sro": "1419", "state": "Bihar", "tables": ["B"]},
            {"sro": "1420", "state": "Bombay", "tables": ["A", "B"]},
            {"sro": "1421", "state": "Madhya Pradesh", "tables": ["A", "B"]},
            {"sro": "1422", "state": "Madras", "tables": ["A", "B"]},
            {"sro": "1423", "state": "Punjab", "tables": ["A", "B"]},
            {"sro": "1424", "state": "Uttar Pradesh", "tables": ["A", "B"]},
            {"sro": "1425", "state": "West Bengal", "tables": ["B"]},
            {"sro": "1426", "state": "Hyderabad", "tables": ["B"]},
        ],
    },
    {
        "gazette_number": 169,
        "gazette_date": "1951-11-02",
        "archive_item": "in.gazette.e.1951.229",
        "local": "amend_nov_1951_229.pdf",
        "what_these_are": (
            "Corrigenda, not orders, signed S. N. MUKERJEE, Joint Secretary, "
            "and set as tables of page number, constituency, column and "
            "correction. Several are dated 10 October and published in this "
            "issue of 2 November. Eight of the eleven correct an order "
            "\"as modified by Parliament\", which is a stage of these "
            "orders' history this archive does not otherwise record."),
        "orders": [
            {"sro": "1691", "state": "Bombay", "tables": ["B"]},
            {"sro": "1692", "state": "Assam", "tables": ["A", "B"]},
            {"sro": "1693", "state": "Madhya Pradesh", "tables": ["A", "B"]},
            {"sro": "1694", "state": "Madras", "tables": ["A", "B"]},
            {"sro": "1695", "state": "Orissa", "tables": ["B"]},
            {"sro": "1696", "state": "Punjab", "tables": ["B"]},
            {"sro": "1697", "state": "Uttar Pradesh", "tables": ["A", "B"]},
            {"sro": "1698", "state": "Mysore", "tables": ["A", "B"]},
            {"sro": "1699", "state": "Rajasthan", "tables": ["A", "B"]},
            {"sro": "1700", "state": "Travancore-Cochin", "tables": ["A"]},
            {"sro": "1701", "state": "Himachal Pradesh",
             "tables": ["the whole order"]},
        ],
    },
]

# Which of an order's lettered tables each house is.
TABLE_OF_HOUSE = {"pc": "A", "ac": "B"}


# Every correction one of the instruments above makes to a table PUBLISHED
# here, written out in full. There is exactly one, and that is the result of
# this reading rather than an assumption: of the five tables published, three
# are orders of 15 and 18 November 1951 and so POST-DATE both amending
# issues, which cannot amend an order that does not yet exist; West Bengal's
# is Table A and its amendment reaches only Table B; and Himachal Pradesh's
# is reached by this one corrigendum.
#
# It is recorded and NOT applied, because this edition is the orders as first
# made and silently correcting one state's text would make the edition
# inconsistent with its own description. The row carries the correction so
# that anyone who wants the text as it stood on polling day can apply it, and
# `the_order_says` is the instrument's own sentence.
RECORDED_CORRECTIONS: list[dict[str, Any]] = [
    {
        "sro": "1701",
        "gazette": ("Gazette of India Extraordinary No. 169, Part II "
                    "Section 3, 1951-11-02, S.R.O. 1701"),
        "state_name": "Himachal Pradesh",
        "house_key": "ac",
        "constituency": "Sandhol",
        "column": "extent",
        "as_printed": "Dhar",
        "read_instead": "Pihr",
        "the_order_says": (
            "At page 1052, against the Sandhol constituency, for \"Dhar\" in "
            "line 1 of column 2, read \"Pihr\"."),
        "the_table_agrees": (
            "The page of the Himachal Pradesh order carrying Sandhol prints "
            "the folio 1052, which is the page the corrigendum names, and "
            "Sandhol's extent begins \"Pandol, Dhar, Chaimtra\" - the "
            "word is in the first line of column 2, where the corrigendum "
            "says it is."),
        "how_to_apply_it": (
            "As a whole word and not a substring: this extent also holds "
            "Gadi-Dhar, Dharta and Dharampur, and none of those is what the "
            "corrigendum corrects."),
    },
]


def amending_instruments(state: str, house: str,
                         made: str) -> list[dict[str, Any]]:
    """Every amending instrument that reaches this table, and why.

    An order cannot be amended before it is made, so an instrument published
    before the order is not an amendment of it however well the state matches
    - which is the whole answer for three of the five tables published here.
    """
    out: list[dict[str, Any]] = []
    for issue in AMENDING_ISSUES:
        for order in issue["orders"]:
            if normalise(order["state"]) != normalise(state):
                continue
            reaches = (TABLE_OF_HOUSE[house] in order["tables"]
                       or "the whole order" in order["tables"])
            out.append({
                "sro": order["sro"],
                "gazette_number": issue["gazette_number"],
                "gazette_date": issue["gazette_date"],
                "reaches_this_table": bool(reaches)
                and issue["gazette_date"] > made,
                "tables_it_reaches": order["tables"],
                "why_not": (
                    None if bool(reaches) and issue["gazette_date"] > made
                    else f"published {issue['gazette_date']}, before this "
                         f"order was made on {made}"
                    if issue["gazette_date"] <= made
                    else f"reaches only Table "
                         f"{' and '.join(order['tables'])}, and this table "
                         f"is Table {TABLE_OF_HOUSE[house]}"),
            })
    return out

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



# "Scheduled Tribes" as the column heading over a reservation column, in the
# spellings this scan leaves: Tribes, Tribee, Tribse, Tribcaj, Tribf, TribeJ.
# Loose enough to be unsafe on its own, which is why it counts only where the
# word stands; see tribe_column_printed.
TRIBE_HEADING = re.compile(r"^t[rn][il1][bh][a-z]{0,3}$", re.I)


def tribe_column_printed(doc: Any, pages: range | list[int]) -> bool:
    """Do these pages print a Scheduled Tribes heading over a count column?

    Asked because the recital is not always legible and three tables were
    read a column short. The recital is the order's own sentence about what
    it reserves, and where the scan keeps it, it is the best witness there
    is. But Bihar's assembly order prints it as "SshedoW Tribe-j" and
    Hyderabad's as "Scheduled Tribal", so a search for "Scheduled Tribes"
    found neither, and both tables - 330 seats and 175 - were read on four
    columns when they have five. The last boundary then falls to the right of
    the Scheduled Castes column instead of between Castes and Tribes, and
    every Tribe figure is read as a Castes reservation. Coorg was the third,
    and it reconciled anyway because its Tribe column is empty: being right
    about the seats is not being right about the table.

    Two positions are required and that is what makes the loose spelling
    safe. The word must stand in the TOP of the page, where column headings
    are, and in the COUNT BAND, the last fifth of the measure, where a
    reservation column is. A footnote legend about tribes sits at the left
    margin and a constituency named for a tribe sits in the name column, so
    neither qualifies. Across the 29 tables this agrees with the recital on
    all 26 the recital settles, and the three it disagrees with are the three
    that print the heading.
    """
    for number in pages:
        page = doc[number]
        top = float(page.rect.height) * HEADING_REGION
        left = float(page.rect.width) * COUNT_BAND
        for word in page.get_text("words"):
            if word[1] >= top or word[0] < left:
                continue
            letters = "".join(ch for ch in word[4] if ch.isalpha())
            if TRIBE_HEADING.match(letters):
                return True
    return False


def column_count(doc: Any, section: dict[str, Any]) -> int:
    """Four columns, or five where the order reserves for the Tribes too.

    Two witnesses, and five columns if EITHER says so, because each can only
    fail by missing a column that is there: the recital says nothing of the
    Tribes when the scan has damaged it, and the heading is not printed on
    every page.
    """
    first = max(0, section["first_page"] - 2)
    opening = "".join(doc[page].get_text()
                      for page in range(first, section["first_page"] + 1))
    if TRIBES.search(opening):
        return 5
    pages = range(section["first_page"], section["last_page"] + 1)
    return 5 if tribe_column_printed(doc, pages) else 4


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
# A count column with fewer cells than this on the page cannot witness
# anything, so it abstains: a single speck of dirt in an otherwise empty
# Scheduled Tribe column would otherwise be a share of nought and would veto
# a page whose other columns are plainly right. That happens, and it is the
# commonest single reason a measured page is refused.
#
# The number was 1 for a while, and the reason is worth keeping. Three was
# tried once before and gave up more than it gained - Delhi fell from 22
# constituencies to 6 - because a page refused for having no judgeable
# column at all is refused on the same threshold, and Delhi's pages are
# small. Worse, the pages three DID admit were gridded wrongly, and their
# rows, having no seat count where one was expected, were folded into the
# entries above them as wrapped names; so reading more pages made Delhi read
# fewer constituencies.
#
# Both halves of that have since changed. A row with a new name and no count
# is no longer folded away but kept as a constituency whose figure is
# missing, so a wrongly gridded page now shows up as damage rather than
# shrinking the table. And a word in a count column now vetoes a page
# outright, which catches a wrong grid directly instead of hoping a share
# will. So the threshold is three again, with the part that cost Delhi
# separated out: being too sparse to judge is not the same as being wrong,
# and a page every one of whose count columns is that sparse is judged on
# them anyway rather than refused for it.
MIN_CELLS_TO_JUDGE = 3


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


# The words these tables set in their column headings, which are the words
# that must not be mistaken for a constituency's name, extent or seat count.
# Only words long enough to be recognised through the damage are listed: the
# scan turns "Scheduled" into "Sclwdulwi", "Sohedobd", "Sebedutea" and
# "BchatoW", and a four-letter word cannot be told from a village at that
# rate of damage.
HEADING_WORDS = ("scheduled", "castes", "tribes", "reserved", "constituency",
                 "constituencies", "extent", "number", "total", "seats",
                 "serial")

# How far a heading word may be from the word it is meant to be, as a share
# of that word's length. A quarter lets "Sclwdulwi" reach "scheduled" and
# does not let an ordinary place name reach any of them.
HEADING_SLACK = 0.25


def heading_word(token: str) -> str | None:
    """The column heading this token is a damaged copy of, or nothing."""
    word = "".join(ch for ch in token if ch.isalpha()).lower()
    if len(word) < 5:
        return None
    for known in HEADING_WORDS:
        if abs(len(word) - len(known)) > 2:
            continue
        if distance(word, known) <= max(1, int(len(known) * HEADING_SLACK)):
            return known
    return None


def heading_bottom(page: Any) -> float:
    """The y below the stacked column headings, read off this page's words.

    This is needed because the other two ways of finding the top of the data
    both fail on a good number of pages. delimitation_common's header_bottom
    finds the rule under the running head, which sits ABOVE the column
    headings, so it leaves them in. And the printed column-number row, which
    does sit below them, is simply not there on many pages - of the pages
    refused before this was added, every one carrying heading words in a
    count column had no number row at all.

    Left in, those headings are read as data. "Total number of seats" and
    "Scheduled Castes reserved" are set stacked over their columns, so their
    words land in the count columns, and the content witness then sees a
    count column holding words and refuses the page - correctly, on what it
    was shown. Worse, the heading words are in the white-band and column-rule
    measurements too, so the grid itself is measured against type that is not
    the table's.

    The headings are found rather than assumed: a word in the top of the page
    that is a damaged copy of one of this printing's own heading words. The
    region is bounded so that a constituency called something like "Extent"
    far down the page cannot cut the table in half.
    """
    limit = float(page.rect.height) * HEADING_REGION
    bottom = 0.0
    for word in page.get_text("words"):
        if word[1] >= limit:
            continue
        if heading_word(word[4]) is not None:
            bottom = max(bottom, word[3])
    return bottom


def start_of_data(page: Any) -> float:
    """The y below which this page's constituencies start.

    Below the stacked column headings, and then below the printed
    column-number row as well, which matters more than it sounds. On the
    second Ajmer page the printed "3" sits at x=376 while that column's
    figures sit at x=387, so leaving the number row in the measurement moves
    the column's left edge eleven points to the left, closes the white band
    between the extent and the figures to under two points, and the boundary
    is then not found at all.

    Three witnesses to the same line, and the lowest wins, because each of
    them can be too high and none can be too low: the rule under the running
    head, the headings themselves, and the column-number row.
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
    start_y = max(start_y, heading_bottom(page))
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


# How an order signs off, which is how a table ends. After the last
# constituency comes the order's own file reference in square brackets, then
# the President's name over the word "President", the Secretary's over
# "Secretary", and at the foot the printer's imprint. None of it is table,
# and all of it is set across the count columns, where it reads as words in
# a column that should hold figures.
SIGNATURE_WORDS = ("president", "secretary", "commissioner", "chairman")

# More slack than the headings get, because these words are damaged worse:
# "President" arrives as "Preaiiant" and "Secretary" as "Stcretmry", three
# and two letters out of nine.
#
# Slack that wide is only safe because of the standing-alone rule below. The
# first version of this also looked for the printer's imprint - "printed",
# "published", "manager" - anywhere in a row, and cut eight tables short:
# "Manawar", "Manajur" and "Panagar" are each two letters from "manager",
# and Mana- is a common opening for a place name here. A word that wide a
# net catches has to be standing by itself to count.
SIGNATURE_SLACK = 0.35

# The order's closing file reference - "[No. F. 85(26)/51-C]" - with the F
# read as P as often as not, and the whole thing the first thing below the
# last constituency on all three pages where this was found.
# The file reference an order is issued under, as the Gazette sets it
# at the foot of the order: "[No. F. 85(26)/51-C]", and on the Coorg
# page "[No. P, 85 (20) 5I-UJ".
FILE_REFERENCE = re.compile(r"\[\s*N[o0O]\s*[.,]?\s*[FPE]", re.I)


def closes_the_order(row: Any) -> bool:
    """Is this row the document saying the table is over?

    Wanted because these rows are set across the count columns. Coorg's
    assembly table ends at y=369 on its last page and then prints
    "[No. P, 85 (20) 5I-UJ" at 397, "HAJE^DKA PEAHAD," at 473 over
    "Preaiiant," at 487, and "K. V. K. BUJMDABAM," at 552 over "Stcretmry."
    at 566 - the President and the Secretary of the Election Commission,
    signing the order. The content witness, looking at the count columns,
    saw words where figures belong and refused a page whose table had in
    fact been read cleanly. Seven pages were refused for signing off.

    Both marks have to be STANDING ALONE, and that is what keeps this from
    cutting tables in half. A signature is set on a line of its own, so the
    row holds that one word and nothing else; a constituency row always has
    a name or an extent beside whatever else is on it. The order's file
    reference likewise sits on a line with no name against it.
    """
    filled = [cell.strip() for cell in row.cells if cell.strip()]
    if not filled:
        return False
    if not row.cells[0].strip() and FILE_REFERENCE.search(" ".join(filled)):
        return True
    if len(filled) != 1:
        return False
    if len(filled[0].split()) != 1:
        return False
    word = "".join(ch for ch in filled[0] if ch.isalpha()).lower()
    if len(word) < 7:
        return False
    if any(ch.isdigit() for ch in filled[0]):
        return False
    for known in SIGNATURE_WORDS:
        if abs(len(word) - len(known)) > 2:
            continue
        if distance(word, known) <= max(1, int(len(known) * SIGNATURE_SLACK)):
            return True
    return False


def read_rows(page: Any, boundaries: list[float], start_y: float,
              measure: tuple[float, float] | None = None,
              stop: float | None = None) -> list[C.Cells]:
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
    out = _grouped(page, boundaries, start_y, measure)
    if stop is None:
        stop = table_bottom(page, boundaries, start_y)
    if stop is None:
        return out
    return [row for row in out if row.y < stop]


def _grouped(page: Any, boundaries: list[float], start_y: float,
             measure: tuple[float, float] | None) -> list[C.Cells]:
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


def table_bottom(page: Any, boundaries: list[float],
                 start_y: float) -> float | None:
    """The y at which this page's table stops, if the order closes on it.

    Always measured on the page as it comes, never on the numeral-filtered
    reading, and the reason is a bug this had. A signature is set across the
    count columns - Vindhya Pradesh prints "President." in the seats column
    - so the filtered reading throws the word away as a speck, the row is
    then empty, and the signature the table ends at is invisible. The
    printer's imprint below it ("PRINTED IN INDIA BY" over "THE MANAGER
    GOVT. OF INDIA") was read as two more constituencies, and a table that
    had reconciled at 60 seats of 60 stopped publishing. Where a page stops
    being a table is a fact about the page, not about which reading of it
    you happen to be taking.
    """
    for row in _grouped(page, boundaries, start_y, None):
        if closes_the_order(row):
            return row.y
    return None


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

# What is left of a token, after the marks, if it is to be a figure at all.
# The same characters the figure reader is willing to read as digits, which
# is what this is filtering for.
FIGURE_CHARACTERS = re.compile(r"[0-9IilOXx]{1,2}")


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
    if not FIGURE_CHARACTERS.fullmatch(text):
        # Measuring like a numeral is not enough to be one. Mysore prints a
        # glyph in the seats column of Kolar Gold Field that is four and a
        # half points by twelve and six - the measure of a figure in that
        # table exactly - and reads as "S". Admitting it put a letter in a
        # count column, where it cannot become a figure but can and did
        # make the column look non-numeric to the content witness, which
        # then refused a page for a speck it had itself let through.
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


def count_column_words(rows: list[Any], columns: int) -> list[str]:
    """Words sitting in a count column, which is what a wrong grid looks like.

    A seat count column holds a figure, a nil marker, or nothing. It never
    holds a word. So a word found in one is the signature of the failure
    this witness exists to catch: a grid placed one column out, reading
    extent prose where the figures should be. The pages this catches are
    city constituencies described by streets - "along the north side of
    Road upto the junction with Street" - whose extent is wide enough to
    cross a boundary that has been put in the wrong place.

    Heading words are not counted. "Total number of seats" and "Scheduled
    Castes reserved" are set stacked OVER these columns, so their words are
    in them by design rather than by error, and start_of_data cuts them off
    before this is reached; this is a second line of defence for a page
    where it did not.
    """
    found: list[str] = []
    for row in rows:
        for index in range(2, columns):
            for token in re.split(r"[\s.,;:()\[\]]+", row.cells[index]):
                if sum(ch.isalpha() for ch in token) < 4:
                    continue
                if heading_word(token) is not None:
                    continue
                found.append(token)
    return found


def witness(rows: list[Any], columns: int,
            figures: list[Any] | None = None) -> dict[str, Any]:
    """Does each measured column hold what that column of the table holds?

    Column 0 names a constituency, so it is mostly letters; column 1 states
    its extent, so it is long; every column after that holds a seat count, so
    it is a digit or two or nothing. A column that is empty on a page
    abstains. This is the same test the rest of this archive applies, less the
    serial column these tables do not have, and it exists because a grid one
    column out reads the Scheduled Caste figure as the Scheduled Tribe one and
    produces an answer that is wrong about reservation and perfectly
    well-formed.

    The count columns are judged on TWO readings of the page, and which
    reading answers which question is the whole of it.

    The veto is read off the page as it comes: a word in a count column
    refuses the page, full stop. That has to be the raw reading, because a
    word is exactly what the numeral measure throws away - filter first and
    a column that has landed on extent prose arrives EMPTY, an empty column
    abstains rather than vetoing, and the wrong grid is confirmed.

    The positive evidence is read off the filtered page, when one is given:
    of what measures like a figure in this table's own type, nearly all must
    parse as one. Judging that on the raw reading punished pages for dirt -
    a speck, a rule fragment, a leader dot - which says nothing about
    whether the grid is right, and refused 31 pages whose count columns hold
    no word at all. Because the word veto above runs on the raw reading and
    cannot be dodged, dropping dirt here gives nothing away.

    Both cell counts are reported, raw and judged, so that a column judged on
    three surviving cells out of twenty is visible rather than silent.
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
    intruders = count_column_words(rows, columns)
    judging = rows if figures is None else figures
    full: list[float | None] = []
    shares: list[float | None] = []
    counts: list[int] = []
    judged_cells: list[int] = []
    for index in range(2, columns):
        counts.append(sum(1 for row in rows if row.cells[index].strip()))
        cells = [row.cells[index].strip() for row in judging
                 if row.cells[index].strip()]
        judged_cells.append(len(cells))
        figures = sum(1 for cell in cells if digits(cell) is not None)
        full.append(None if not cells else figures / len(cells))
        # A column with too few cells on this page cannot witness anything,
        # and the count is reported so that an abstention is visible rather
        # than silent.
        shares.append(None if len(cells) < MIN_CELLS_TO_JUDGE else
                      figures / len(cells))
    judged = [share for share in shares if share is not None]
    if not judged:
        # Every count column on this page is too sparse to judge. Refusing
        # the page for that would be refusing it for having little in its
        # reservation columns, which is a fact about the constituencies and
        # not about the grid, so the sparse columns are asked after all.
        shares = full
        judged = [share for share in shares if share is not None]
    return {
        "confirmed": bool(names) and lettered / len(names) >= 0.8
        and mean is not None and mean >= 9.0
        and not intruders
        and bool(judged) and all(share >= 0.7 for share in judged),
        "name_cells_mostly_letters": (round(lettered / len(names), 3)
                                      if names else None),
        "extent_mean_characters": None if mean is None else round(mean, 1),
        "words_in_a_count_column": len(intruders),
        "words_in_a_count_column_seen": sorted(set(intruders))[:8],
        "count_column_numeric_shares": [None if s is None else round(s, 3)
                                        for s in shares],
        "count_column_cells": counts,
        "count_column_cells_judged": judged_cells,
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


# The words these tables group their constituencies under. A row whose name
# ENDS in one of these, with no extent and no seat count, is the printer's
# heading for a group of constituencies and not a constituency.
GROUPING_WORDS = ("district", "districts", "division", "divisions",
                  "subdivision", "subdivisions", "tehsil", "tehsils",
                  "taluka", "talukas", "thana", "thanas")


def grouping_heading(name: str) -> bool:
    """Is this name a heading for a group of constituencies?

    The capitals test above catches the headings this printing sets in
    capitals. Several tables set them in ordinary case instead - Himachal
    Pradesh prints "Mandi District" and "Chamba District" over the
    constituencies of each district - and those were being read as
    constituencies with a name, no extent and no seat count, which is three
    of the gate's checks failed by a row that is not a constituency at all.
    Himachal Pradesh accounted for all 36 of its seats across what it called
    32 constituencies, four of which were its four district headings.

    All three conditions are needed, and the two about the row matter more
    than the word. A constituency may perfectly well be NAMED after a
    district or a taluka, and eight here are - Bombay's "Thana", Madhya
    Bharat's "Ratlam Tehsil" - but each of those has an extent beside it and
    a seat count, so none is touched. Across the edition 48 rows meet all
    three conditions and every one of them is a heading.

    No row is dropped for merely having no extent. A constituency whose
    extent the scan lost must stay visible as damage: Bhopal's "Berasia" and
    "Am.ara.vad" have extents and no figures, and Bhopal is short exactly the
    two seats they would carry. That is the shape of the damage and it is not
    hidden.
    """
    words = [word for word in name.replace("-", " ").split() if word]
    if len(words) < 2:
        return False
    last = "".join(ch for ch in words[-1] if ch.isalpha()).lower()
    return last in GROUPING_WORDS


# The most seats a constituency could lawfully hold in 1951. Two-member
# constituencies were ordinary and three-member ones existed - North Bengal
# returned three - but four was not possible under the Representation of the
# People Act, 1950, and the gate checks for it.
MOST_SEATS_A_CONSTITUENCY_MAY_HOLD = 3


def seat_figure(cell: str) -> int | None:
    """The seat count this cell holds, or nothing where it cannot be one.

    A count column of these tables cannot lawfully hold a figure above three,
    for the total or for a reservation, so a cell reading 8 or 9 is not a
    seat count however cleanly it measures as a numeral. Hyderabad's assembly
    table has four such cells - a lone "9" at x=353 on page 4, an "8" at 380
    on page 9, two more 9s on page 10 - and they put 35 seats into the table
    that the Gazette does not print, which carried it past the 175 seats
    Hyderabad is known to have had.

    Refusing the figure rather than recording it is the same choice made for
    a glyph that does not measure like a numeral, and for the same reason: an
    entry reading "Makhtal, 9 seats" states something about the Gazette that
    is false, while an entry with no figure states what is true, that the
    scan gave something unreadable. The count of them is reported.

    This does not make the gate's three-seat check idle. That check is on the
    entry, after a block's figures have been gathered, and it still catches a
    cell whose digits have been stitched out of two columns.
    """
    value = digits(cell)
    if value is None or value > MOST_SEATS_A_CONSTITUENCY_MAY_HOLD:
        return None
    return value


def impossible_figures(rows: list[Any], columns: int) -> int:
    """How many count cells held a figure no constituency could hold."""
    found = 0
    for row in rows:
        for cell in row.cells[2:columns]:
            value = digits(cell)
            if value is not None and value > MOST_SEATS_A_CONSTITUENCY_MAY_HOLD:
                found += 1
    return found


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
        figures = [seat_figure(cell) for cell in row.cells[2:columns]]
        has_figure = any(value is not None and value > 0 for value in figures)
        # A heading's extent cell is empty, or holds a dash where the
        # printing has ruled the cell off. Bhopal sets "SEHORE DISTRICT"
        # over its constituencies with a dash beside it, and asking for an
        # empty cell made that heading a constituency of its own - one with
        # a name, no extent and no seats, which is three of the gate's
        # checks failed for a row that is not a constituency at all.
        bare = not extent or bool(EMPTY.match(extent))
        if name and bare and not has_figure and grouping_heading(name):
            # A district heading set in ordinary case - "Goalpara District",
            # "Mandi District". See grouping_heading.
            district = name if heading_broken else f"{district} {name}"
            heading_broken = False
            continue
        if name and bare and not has_figure and not name.islower():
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
          pages_refused: list[int],
          refused_figures: int = 0) -> dict[str, Any]:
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
        # The referee reconciled the Scheduled Caste column for fourteen of
        # the twenty-two assemblies, and where it has a figure the table may
        # not read PAST it. This is a one-sided check on purpose: a table
        # short of its reserved seats is short because the scan lost figures,
        # which is ordinary damage, while a table over them has read
        # something that is not a Caste reservation. It is here because it
        # catches the fault that cost three tables a column: Bihar's
        # assembly table read 59 Caste seats against the 44 Bihar is known
        # to have reserved, which was its Scheduled TRIBE column, there
        # being no fifth column to put it in.
        "the Scheduled Caste seats are not more than the state reserved":
            known is None or known.get("seats_reserved_sc") is None
            or (sum(entry["seats_reserved_sc"] or 0 for entry in entries)
                <= known["seats_reserved_sc"]),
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
        "count_cells_holding_a_figure_no_constituency_could_hold": refused_figures,
        "entries_missing_something": [
            entry["name"] for entry in entries if entry not in complete],
    }


# A page with less of its surface inked than this has nothing printed on it.
# The threshold barely matters: of the 260 table pages here, seven carry no
# text layer and measure 0.00000, and the least inky page that does carry one
# measures 0.0167. There is nothing in between to get wrong.
INK_WHEN_BLANK = 0.002
BLANK_DPI = 72


# How the Gazette opens an order: the ministry, the word NOTIFICATION, the
# date, and the S.R.O. number under which the order is made.
NOTIFICATION = re.compile(r"NOTIFICATION|MINISTRY\s+OF\s+LAW", re.I)


def opens_another_order(page: Any) -> bool:
    """Does a new order begin on this page?

    A table runs to the next thing in the issue, and when that next thing is
    not recognised the range over-runs into it. Coorg's assembly table is
    given pages 8 to 11; the order signs off on page 10, and page 11 reads
    "MINISTRY OF LAW / NOTIFICATION / New Delhi, the 15th November, 1951. /
    S.R.O. 1752 - The following Order made by the President is published for
    general information" and goes on to the Delimitation of Council of
    States Constituencies (Kutch) Order. That page is a different order's
    and Coorg's table was being refused for not being able to measure it.

    Both marks are required, the S.R.O. number and the notification heading,
    because either alone is too easily met. Across all 260 table pages
    exactly one page carries both, and it is this one.
    """
    text = page.get_text()
    return bool(SRO_LINE.search(text)) and bool(NOTIFICATION.search(text))


# The order's appendix heading, and the opening of its first item. Both are
# matched loosely because the scan damages them - "APPEJCDIX" for APPENDIX -
# and the loose matching is safe only because BOTH are required; see
# opens_an_appendix.
APPENDIX_HEADING = re.compile(r"^app?e[a-z]{0,3}d[a-z]{0,2}x$", re.I)
APPENDIX_ITEM = re.compile(r"\bvi[l1]{1,2}ages?\W{0,3}\s+of\s+\w", re.I)


def opens_an_appendix(page: Any) -> bool:
    """Does the order's appendix begin on this page?

    Madhya Bharat's assembly order is followed by an APPENDIX, and ten of
    the eighteen pages given to its table are that appendix: running lists
    of village names, set the full width of the page with no columns at all.
    They were ten refused table pages, and they are not table pages.

    This cannot be decided by the word alone. The extent column refers to
    the appendix constantly - "such of the villages of Beraaia Tehsil as are
    specified in item (2) of the Appendix" - so "Appendix" appears on nearly
    every table page of this order and of Bhopal's, and sometimes alone on a
    line, because the extent wraps. Nor can it be decided by the page being
    unmeasurable, which would be circular: a page that cannot be measured
    would then drop out of the range instead of refusing the table, and the
    gate would mean only that every page it managed to read was confirmed.

    So two positive marks are required, both on the page. The heading, which
    is set in CAPITALS and stands alone on its line in the top of the page,
    where no extent cell of this printing is ever set in capitals. And the
    opening of the appendix's first item beneath it - "Villages of Rajpur
    Tehail". Across all 252 table pages exactly one page carries both, and
    it is Madhya Bharat's page 10, where the heading stands at y=46 directly
    under the running head with the first item at y=64.

    What this costs is worth stating plainly: the appendix is part of the
    order, and the extents of this table and of Bhopal's REFER to it by item
    number. Those extents are therefore incomplete in the register, and the
    register says so.
    """
    heading = False
    limit = float(page.rect.height) * HEADING_REGION
    for word in page.get_text("words"):
        if word[1] >= limit:
            continue
        text = word[4].strip()
        if not text.isupper():
            continue
        if not APPENDIX_HEADING.match("".join(ch for ch in text
                                              if ch.isalpha())):
            continue
        row = [other for other in page.get_text("words")
               if abs(other[1] - word[1]) <= ROW_TOLERANCE
               and abs((other[0] + other[2]) / 2
                       - (word[0] + word[2]) / 2) < page.rect.width / 3]
        if len(row) == 1:
            heading = True
            break
    if not heading:
        return False
    return bool(APPENDIX_ITEM.search(page.get_text()))


def blank(page: Any) -> bool:
    """Is there nothing on this page at all?

    Both tests are needed and they answer different doubts. No text layer
    alone would also be true of a page the OCR simply failed on, where the
    constituencies are on the film and unread - and such a page must go on
    blocking its table, because data IS being lost. No ink says the leaf
    itself is empty.
    """
    if page.get_text().strip():
        return False
    try:
        import numpy
    except ImportError:  # pragma: no cover - numpy is a hard dependency here
        return False
    pixmap = page.get_pixmap(dpi=BLANK_DPI, colorspace=pymupdf.csGRAY)
    pixels = numpy.frombuffer(pixmap.samples, dtype=numpy.uint8)
    return float((pixels < 128).mean()) < INK_WHEN_BLANK


def read_table(doc: Any, section: dict[str, Any],
               issue: dict[str, Any]) -> dict[str, Any]:
    """One table of one order: measured, read, and judged."""
    order = section["order"]
    columns = column_count(doc, section)
    recital_tribes = bool(TRIBES.search("".join(
        doc[page].get_text()
        for page in range(max(0, section["first_page"] - 2),
                          section["first_page"] + 1))))
    pages = list(range(section["first_page"], section["last_page"] + 1))
    # A table runs to the next thing in the issue, so its last page is
    # sometimes the blank verso of the leaf the order ends on. Such a page
    # cannot be measured, and the gate asks that every page of a table be
    # measured, so a table otherwise read and verified was being withheld
    # for a page with nothing on it. Vindhya Pradesh's assembly table is
    # the case: 48 constituencies, each with a name, an extent and a count,
    # 60 seats against the 60 it is known to have had, and one failing
    # check - page 39, which holds no text and no ink.
    #
    # Only trailing blanks are trimmed. A blank leaf INSIDE a table's range
    # is a different thing entirely - the scan has dropped a page and the
    # constituencies on it are gone - so it stays, and it goes on refusing
    # the table. None of the seven blank pages here is of that kind.
    blanks: list[int] = []
    others: list[int] = []
    appendix: list[int] = []
    # The appendix runs from its heading to the end of the order, so the cut
    # is made at the heading rather than walked back from the end: the pages
    # after it carry no heading of their own, being the appendix's own
    # continuation.
    for index, number in enumerate(pages):
        if index and opens_an_appendix(doc[number]):
            appendix = pages[index:]
            pages = pages[:index]
            break
    while len(pages) > 1:
        if blank(doc[pages[-1]]):
            blanks.append(pages.pop())
        elif opens_another_order(doc[pages[-1]]):
            others.append(pages.pop())
        else:
            break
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
        stop = table_bottom(doc[number], found[0], found[1])
        here = read_rows(doc[number], found[0], found[1], measure, stop)
        seen = witness(read_rows(doc[number], found[0], found[1], None, stop),
                       columns, figures=here)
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
    verdict = judge(entries, known, identity, measured, refused,
                    impossible_figures(rows, columns))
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
            ("five columns: " + (
                "the order's recital reserves seats for the Scheduled Tribes "
                "as well as the Scheduled Castes."
                if recital_tribes else
                "the recital did not survive the scan legibly, but the table "
                "prints a Scheduled Tribes heading over a count column."))
            if columns == 5 else
            "four columns: neither the order's recital nor any page of the "
            "table mentions the Scheduled Tribes, so there is no Scheduled "
            "Tribe column to read."),
        "table_found_by": section["found_by"],
        "amending_instruments": amending_instruments(
            order["title_state"].title(), order["house"],
            issue["gazette_date"]),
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
        "blank_pages_not_part_of_the_table": sorted(blanks),
        "pages_where_another_order_begins": sorted(others),
        "pages_of_the_orders_appendix": sorted(appendix),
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
        "amending_issues_read_and_not_applied": AMENDING_ISSUES,
        "corrections_recorded_against_a_published_table":
            RECORDED_CORRECTIONS,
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
                "than single figures. See the next note."),
        },
        "a_page_refused_is_a_whole_table_lost": {
            "what_happened": (
                "123 of the 260 table pages could not be read on a grid "
                "their own content confirmed, and a table with one page "
                "refused is withheld entire. That, and not the figures, was "
                "what stood between this and the remaining tables: a "
                "refused page carries away every constituency on it."),
            "what_is_done_about_it": (
                "Six things, each measured on its own. The top of the data "
                "is read off the page's own heading words rather than only "
                "from the rule under the running head or the printed "
                "column-number row, both of which are missing on many "
                "pages (see heading_bottom and start_of_data). The content "
                "witness was split in two, so that the question \"is this "
                "the right grid?\" is asked of the page as it comes and "
                "the figures are read from the filtered page (see witness). "
                "A count column too sparse to judge now abstains instead of "
                "refusing, unless every column is that sparse, in which "
                "case the page is judged on them anyway. The order's own "
                "sign-off ends the table, so the file reference, the "
                "signatures and the printer's imprint are not read as "
                "constituencies (see closes_the_order and table_bottom). A "
                "trailing leaf with no text AND no ink is a blank verso and "
                "no longer blocks its table, while a blank inside a range "
                "still does, because that would be a dropped leaf (see "
                "blank). And a trailing page on which a different order "
                "begins belongs to that order, not to this table (see "
                "opens_another_order)."),
            "what_it_cost_and_gained": (
                "Refused pages fell from 123 of 260 to 59, pages read rose "
                "from 137 to 193, and entries read from 1,579 to 2,256. "
                "Published tables went from 1 to 4: Ajmer, Coorg and Vindhya "
                "Pradesh for the assembly, West Bengal for the House of the "
                "People. Every one of the four accounts for its referee's "
                "seats exactly, and at no step of this work did any table, "
                "published or withheld, read MORE seats than its referee "
                "allows - the reading loses seats, it does not invent "
                "them."),
            "what_is_still_refused": (
                "Of the 59 that remained at that point, 35 yielded no "
                "grid at all: neither "
                "the white bands between words, nor the printed column "
                "numbers, nor the rules printed on the page gave boundaries "
                "that could be checked. That is the grid finder's limit and "
                "a separate problem. The other 24 were read on a grid their "
                "content then vetoed, which is the gate working: on 10 of "
                "them the boundaries had shifted far enough left that place "
                "names were landing in a count column."),
        },
        "a_page_that_is_not_the_table_and_a_figure_that_is_not_a_count": {
            "what_happened": (
                "Of the 35 pages that yielded no grid at all, ten were not "
                "table pages. Madhya Bharat's assembly order is followed by "
                "an APPENDIX listing the villages of each tehsil, and ten of "
                "the eighteen pages given to its table are that appendix - "
                "running village lists set the full width of the page with "
                "no columns in them. Looking into the rest turned up two "
                "faults that had nothing to do with grids: three tables were "
                "being read a column short, and four count cells held "
                "figures no constituency could hold."),
            "the_appendix": (
                "A page leaves a table's range only on positive evidence of "
                "what it is, and never for being unmeasurable, which would "
                "be circular - the gate would then mean only that every page "
                "it managed to read was confirmed. Two marks are required: "
                "the appendix heading, in capitals and standing alone at the "
                "top of the page, and the opening of its first item beneath "
                "it. The word alone will not do, because the extent column "
                "cites the appendix by item number on nearly every page of "
                "this order and of Bhopal's. Across all 252 pages exactly "
                "one carries both marks. The cost: that appendix is part of "
                "the order and those two tables' extents refer to it, so "
                "their extents are incomplete here."),
            "the_fifth_column": (
                "Four columns, or five where the order reserves for the "
                "Scheduled Tribes as well. The recital is the order's own "
                "sentence about what it reserves and is the best witness "
                "there is, but Bihar's assembly order prints it as "
                "\"SshedoW Tribe-j\" and Hyderabad's as \"Scheduled "
                "Tribal\", so a search for \"Scheduled Tribes\" found "
                "neither and both were read on four columns. The last "
                "boundary then fell to the right of the Caste column instead "
                "of between Castes and Tribes, and every Tribe figure was "
                "read as a Caste reservation: Bihar's table gave 59 Caste "
                "seats against the 44 Bihar is independently known to have "
                "reserved. The table's own printed heading is now read as a "
                "second witness, loosely spelt but required to stand both in "
                "the top of the page and over a count column. It agrees with "
                "the recital on all 26 tables the recital settles and "
                "disagrees on the three that print the heading. Coorg was "
                "the third, and it reconciled at 24 seats of 24 either way, "
                "because the figures in its Tribe column are three: being "
                "right about the seats is not being right about the table. "
                "Its page 9 settles it - Srimangala reads 2, the printed nil "
                "marker, then 1, under printed column numbers running 1 to "
                "5. Coorg's reservations are 3 Caste and 3 Tribe, not 6 "
                "Caste, and that is a correction to a published table."),
            "a_figure_no_constituency_could_hold": (
                "Hyderabad's assembly table held four count cells reading 8 "
                "or 9 - a lone 9 at x=353 on page 4, an 8 at 380 on page 9, "
                "two more on page 10. They put 35 seats into the table that "
                "the Gazette does not print and carried it to 176 against "
                "the 175 Hyderabad is known to have had: the only over-read "
                "this reading has produced at any step, and it lasted one "
                "run. Four was not a lawful size, so such a cell is refused "
                "as a figure rather than recorded as one, which is the same "
                "choice made for a glyph that does not measure like a "
                "numeral and for the same reason. Forty-five cells across "
                "the edition are refused this way and counted per table. "
                "Hyderabad now reads 141 of 175 and is withheld for the 34 "
                "it is short."),
            "a_grouping_heading": (
                "Himachal Pradesh sets a district heading over the "
                "constituencies of each district in ordinary case - \"Mandi "
                "District\", \"Chamba District\" - where the capitals test "
                "already in place catches only the ones set in capitals. Its "
                "four headings were being read as constituencies with a "
                "name, no extent and no seat count, so a table that "
                "accounted for all 36 of its seats was withheld for three "
                "failed checks. It has 28 constituencies, not 32, and it "
                "publishes. The row decides and not the word: 48 rows across "
                "the edition have a grouping name with no extent and no "
                "figure and every one is a heading, while the eight "
                "constituencies NAMED after a district or taluka all have an "
                "extent and a seat count and are untouched."),
            "what_it_cost_and_gained": (
                "Refused pages 59 to 47, pages read 193 to 195, table pages "
                "252 to 242 as the appendix left the range. Published tables "
                "four to five, Himachal Pradesh joining Ajmer, Coorg, "
                "Vindhya Pradesh and West Bengal, each accounting for its "
                "referee's seats exactly. Bihar's assembly table rose from "
                "230 seats to 289 of 330 and its reservations from 59 Caste "
                "and 0 Tribe - impossible - to 38 and 24. A ninth check was "
                "added, that a table may not read PAST the reserved seats "
                "the state is known to have had, which is what caught the "
                "missing column; no table fails it now."),
            "what_is_still_refused": (
                "25 pages yield no grid from any of the three witnesses. "
                "Uttar Pradesh's parliamentary table shows that this is not "
                "a small problem: five of its seven pages print no column "
                "numbers at all, its white bands place two of the three "
                "boundaries needed, and the rules found in the image stand "
                "at a spacing of about 27.8 points while the bands on its "
                "measurable pages put the count columns 21 apart. Two "
                "witnesses that disagree do not make a measurement, and "
                "nothing here can say which is right. The other 22 refusals "
                "are pages read on a grid their own content vetoed."),
        },
        "issues": issues,
    }


AC_OUT = ROOT / "schema" / "v0" / "ac_1951_gazette_register.json"
PC_OUT = ROOT / "schema" / "v0" / "pc_1951_gazette_register.json"


def corrections_for(state: str, house: str,
                    entry: dict[str, Any]) -> list[dict[str, Any]]:
    """Any later correction to this row, with the text it corrects checked.

    The check matters more than the record. A correction written down against
    a constituency name and a word is only usable if that word is still in
    that row, and this reading can change: if the Himachal Pradesh table were
    read differently tomorrow and Sandhol's extent no longer held "Dhar" as a
    word, a correction saying to replace it would be a false instruction.
    So the word is looked for, and where it is not found the record says so
    rather than pretending.
    """
    out: list[dict[str, Any]] = []
    for fix in RECORDED_CORRECTIONS:
        if fix["house_key"] != house:
            continue
        if normalise(fix["state_name"]) != normalise(state):
            continue
        if normalise(fix["constituency"]) != normalise(entry["name"] or ""):
            continue
        text = entry.get(fix["column"]) or ""
        edge = "[A-Za-z-]"
        word = ("(?<!" + edge + ")" + re.escape(fix["as_printed"])
                + "(?!" + edge + ")")
        found = re.findall(word, text)
        record = {key: value for key, value in fix.items()
                  if key not in ("state_name", "house_key", "constituency")}
        record["times_the_word_is_in_this_row_as_read"] = len(found)
        record["the_correction_is_unambiguous"] = len(found) == 1
        out.append(record)
    return out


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
                    # Empty for all but one row in this edition; see
                    # RECORDED_CORRECTIONS.
                    "corrections_published_later": corrections_for(
                        table["state_name"], house, entry),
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
        "the_amendments_are_read_and_not_applied": (
            "These orders were altered before the election was held, by nine "
            "amendment orders made by the President on 20 September 1951 "
            "(S.R.O. 1418 to 1426, Gazette No. 146) and eleven corrigenda "
            "published on 2 November 1951 (S.R.O. 1691 to 1701, Gazette No. "
            "169). Both issues have now been READ, order by order, and "
            "neither is applied, so this register is the orders AS FIRST "
            "MADE. What the reading settles is which published table each "
            "instrument can reach, and the answer is almost none of them. "
            "No instrument in either issue names Coorg, Vindhya Pradesh or "
            "Ajmer, and none could: those orders were made on 15 and 18 "
            "November 1951, after both issues were published, and an order "
            "cannot be amended before it is made. West Bengal's amendment, "
            "S.R.O. 1425, reaches only Table "
            "B, the Legislative Assembly, and the West Bengal table "
            "published here is Table A. One instrument reaches one published "
            "table: S.R.O. 1701 corrects one word of one extent in the "
            "Himachal Pradesh order, and that row carries the correction in "
            "its corrections_published_later field. Every instrument is "
            "listed per table in the parse report, with the reason where it "
            "does not reach. Eight of the corrigenda correct an order \"as "
            "modified by Parliament\", a stage of these orders' history this "
            "archive does not record at all."),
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
