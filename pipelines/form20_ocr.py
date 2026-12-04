"""Read a Form 20 result sheet out of a PDF, whether it is text or a scan.

Form 20 is a wide table: one row per polling station, one column per candidate,
then a fixed tail of valid / rejected / NOTA / total / tendered / test votes. The
job here is purely to recover that table. Nothing in this module knows about the
repository's schema, state codes or geometry - `ingest_form20_pdf.py` does that -
so the extraction can be tested against a page on its own.

Measured over a 78-file sample drawn across all 31 state directories of the local
corpus (24,463 PDFs, 42 GB):

    50%  carry a text layer      -> read directly, no OCR, exact
    47%  are page images         -> OCR
    40%  are rotated 90 or 270   -> orientation must be recovered first

So the three things that decide accuracy here are, in order: routing text pages
away from OCR entirely, getting the page the right way up, and cutting the table
on its printed ruling. The choice of OCR engine matters less than any of them,
which is why the engine is an injected dependency rather than a hard import.

Why cell-wise rather than page-level OCR
----------------------------------------
Running a page-level OCR over one of these sheets silently drops whole columns:
the text *detector* ignores isolated single digits sitting in a wide cell, so the
rejected, NOTA and tendered columns - almost always "0" - never appear, with no
error raised and no low confidence to filter on. Measured on a Himachal 2022
sheet, page-level detection returned four of the nine numbers in a row, and every
one of those four was correct. Cutting on the ruling instead makes a missing cell
impossible: every cell is visited, and empty is a measured result.

This holds only because Form 20 is fully ruled. For an unruled document - a
gazette notification, a delimitation schedule set in prose - a learned table
model is the right tool and this module is the wrong one.

Engines
-------
`Recognizer` is a small protocol. Two implementations ship here:

  TesseractRecognizer  - restricts the charset to digits for numeric columns.
                         The restriction is the point: a general model carries a
                         charset far wider than the page needs, so speckle is
                         free to become a character. A digit whitelist makes that
                         structurally impossible rather than merely unlikely.
  RapidOCRRecognizer   - ONNX PP-OCR weights, batched. Carries a general charset,
                         so it reads names well and needs post-filtering on
                         numeric cells.

Both are optional at import time. With neither installed, text-layer pages still
extract and image pages report `ocr_unavailable`, so the pipeline degrades to
"did less" rather than failing. `pipelines/benchmark_form20.py` runs them against
each other on the same pages.
"""

from __future__ import annotations

import re
import shutil
import statistics
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, Sequence

RENDER_DPI = 300

# The fixed columns that follow the candidates on every Form 20, matched on the
# *tokens* of the header rather than on a joined string.
#
# Token matching is not fastidiousness. These headers are typeset in narrow
# stacked cells and come out of both routes with their words interleaved: the
# Himachal 2024 sheet's "Total of Valid Votes" extracts as "Total Votes Valid
# of", and "Tendered" loses its capital to a replacement character. A column is
# therefore identified by the distinctive word it contains, not by its phrasing.
#
# Order matters and is the discriminator: a valid-votes header usually also
# contains the word "total", so the specific names are claimed before the bare
# "total" column is.
TAIL_TOKENS: tuple[tuple[str, frozenset[str]], ...] = (
    ("rejected_votes", frozenset({"rejected", "ejected"})),
    ("nota_votes", frozenset({"nota", "noneoftheabove"})),
    ("tendered_votes", frozenset({"tendered", "endered"})),
    ("test_votes", frozenset({"test"})),
    ("valid_votes", frozenset({"valid"})),
    ("total_votes", frozenset({"total"})),
)

STATION_TOKENS = frozenset(
    {"psno", "ps", "station", "stations", "segment", "segments", "serial", "sl", "slno"}
)

# Party abbreviations seen in the header band of several states' sheets (Andhra
# Pradesh prints party above the candidate's name). Used only to split a header
# cell into party and name; an unmatched token stays part of the name.
PARTY_TOKEN = re.compile(r"^[A-Z][A-Z&.\-]{1,11}$")

_WS = re.compile(r"\s+")
_NON_ALNUM = re.compile(r"[^a-z0-9]+")
_DIGITS = re.compile(r"\d+")


class Form20ExtractError(RuntimeError):
    """Raised when a page cannot be read without guessing at its structure."""


def fold(text: str) -> str:
    """Fold header text for matching: lowercase, letters and digits only."""
    return _NON_ALNUM.sub("", str(text or "").lower())


def tidy(text: str) -> str:
    """Collapse whitespace in a value read off the page."""
    return _WS.sub(" ", str(text or "")).strip()


# Recognizers trained on CJK corpora emit full-width digits and CJK punctuation
# where a Latin numeral stands. Folding them back is lossless - these characters
# never legitimately appear on an Indian Form 20 - and it is not a substitute for
# a digit-restricted engine, which prevents the confusion arising at all.
_FULLWIDTH = str.maketrans("０１２３４５６７８９", "0123456789")


def normalise_digits(text: str) -> str:
    """Fold full-width numerals to ASCII."""
    return str(text or "").translate(_FULLWIDTH)


# Words that mark a line as the form's own boilerplate rather than a column
# header. Kept deliberately narrow: "assembly" and "votes" are excluded because
# they appear in genuine headers ("Assembly Segments", "Total of valid votes").
BOILERPLATE_TOKENS = frozenset(
    {
        "election", "final", "result", "sheet", "rule", "see", "form",
        "annexure", "chapter", "para", "electors", "recording", "notified",
        "encore", "audit",
    }
)

# Some state CEOs typeset the candidate column headers rotated, and the PDF text
# layer then stores those strings back to front: Tamil Nadu's 2021 sheets give
# "tnednepednI" for "Independent" and ".C.IHTAWSARAS" for "SARASWATHI.C.". The
# reversal is per-string, so it can be undone - but only on evidence, never on a
# guess, because reversing a correctly-ordered name would corrupt it.
_LEADING_INITIAL = re.compile(r"^\.[A-Za-z]\.")
_REVERSAL_EVIDENCE = (
    "independent", "party", "congress", "kazhagam", "munnetra", "makkal",
    "bharatiya", "janata", "dravida", "samaj", "katchi", "nota",
)


def repair_reversed(text: str) -> str:
    """Undo per-word character reversal where the text itself proves it happened.

    A word is only flipped when its reverse matches a known term and the word as
    written does not. That keeps the repair evidence-driven: an ordinary name
    passes through untouched, because nothing about it looks reversed.
    """
    words = str(text or "").split()
    if not words:
        return text

    def reversed_looking(word: str) -> bool:
        low, rev = word.lower(), word[::-1].lower()
        if any(e in rev for e in _REVERSAL_EVIDENCE) and not any(
            e in low for e in _REVERSAL_EVIDENCE
        ):
            return True
        # A leading dotted initial - ".C.IHTAWSARAS" - is a trailing initial
        # written backwards. Names are not punctuated that way forwards.
        return bool(_LEADING_INITIAL.match(word))

    # One decision for the whole cell: these strings come from a single text
    # operator, so either all of it was emitted backwards or none of it was.
    if any(reversed_looking(w) for w in words):
        return " ".join(w[::-1] for w in reversed(words))
    return text


def tokens(text: str) -> set[str]:
    """Lowercase alphabetic words of a header cell, for token matching."""
    return {t for t in re.split(r"[^a-z]+", str(text or "").lower()) if t}


# ---------------------------------------------------------------------------
# Recognizers
# ---------------------------------------------------------------------------


class Recognizer(Protocol):
    """Reads a batch of cropped cell images into strings."""

    name: str

    def read(self, crops: Sequence[Any], digits_only: Sequence[bool]) -> list[str]:
        ...


class TesseractRecognizer:
    """Tesseract, with the charset restricted to digits on numeric columns."""

    name = "tesseract"

    def __init__(self, lang: str = "eng", tmpdir: Path | None = None) -> None:
        self.lang = lang
        self.exe = shutil.which("tesseract")
        self.tmpdir = tmpdir

    @property
    def available(self) -> bool:
        return self.exe is not None

    def read(self, crops: Sequence[Any], digits_only: Sequence[bool]) -> list[str]:
        import cv2

        if self.exe is None:
            raise Form20ExtractError("tesseract is not installed")
        tmp = self.tmpdir or Path(".")
        tmp.mkdir(parents=True, exist_ok=True)
        out: list[str] = []
        for i, (crop, digits) in enumerate(zip(crops, digits_only)):
            path = tmp / f"_cell_{i}.png"
            cv2.imwrite(str(path), crop)
            cmd = [self.exe, str(path), "stdout", "--psm", "7", "-l", self.lang]
            if digits:
                cmd += ["-c", "tessedit_char_whitelist=0123456789"]
            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=30,
                    encoding="utf-8",
                    errors="replace",
                )
                out.append(tidy(normalise_digits(proc.stdout)))
            finally:
                path.unlink(missing_ok=True)
        return out


class RapidOCRRecognizer:
    """PP-OCR weights over ONNX Runtime, batched through the recognizer only.

    Numeric cells are post-filtered to digits. That is strictly weaker than a
    charset restriction - the model may still emit a digit where there is none -
    so the arithmetic check downstream is doing more work for this engine than
    for Tesseract. The benchmark is what settles which to trust per state.
    """

    name = "rapidocr"

    def __init__(self) -> None:
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError:
            self._ocr = None
        else:
            self._ocr = RapidOCR()

    @property
    def available(self) -> bool:
        return self._ocr is not None

    def read(self, crops: Sequence[Any], digits_only: Sequence[bool]) -> list[str]:
        if self._ocr is None:
            raise Form20ExtractError("rapidocr-onnxruntime is not installed")
        if not crops:
            return []
        rec, _ = self._ocr.text_recognizer(list(crops))
        out: list[str] = []
        for (text, _score), digits in zip(rec, digits_only):
            t = tidy(normalise_digits(text))
            if digits:
                t = re.sub(r"\D", "", t)
            out.append(t)
        return out


def default_recognizer(tmpdir: Path | None = None) -> Recognizer | None:
    """Prefer Tesseract for its digit whitelist; fall back to RapidOCR."""
    tess = TesseractRecognizer(tmpdir=tmpdir)
    if tess.available:
        return tess
    rapid = RapidOCRRecognizer()
    if rapid.available:
        return rapid
    return None


# ---------------------------------------------------------------------------
# Data carriers
# ---------------------------------------------------------------------------


@dataclass
class Cell:
    row: int
    col: int
    text: str


@dataclass
class Page:
    """One page of a Form 20, reduced to a grid plus how it was read."""

    page_no: int
    method: str  # "text" | "ocr"
    n_rows: int
    n_cols: int
    cells: list[Cell] = field(default_factory=list)
    title_text: str = ""
    rotation_applied: int = 0
    engine: str = ""
    notes: list[str] = field(default_factory=list)

    def grid(self) -> list[list[str]]:
        g = [["" for _ in range(self.n_cols)] for _ in range(self.n_rows)]
        for c in self.cells:
            if 0 <= c.row < self.n_rows and 0 <= c.col < self.n_cols:
                g[c.row][c.col] = c.text
        return g


@dataclass
class Candidate:
    slot: int
    column: int
    name_raw: str
    party_raw: str = ""


@dataclass
class Layout:
    """Which column holds what, once the header has been read."""

    station_col: int
    candidates: list[Candidate]
    tail_cols: dict[str, int]
    header_texts: dict[int, str]
    header_rows: int
    confident: bool
    station_name_col: int | None = None
    note: str = ""


# ---------------------------------------------------------------------------
# Shared geometry helpers
# ---------------------------------------------------------------------------


def cluster(values: Sequence[float], tolerance: float) -> list[list[int]]:
    """Group indices whose value sits within `tolerance` of the running group."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    groups: list[list[int]] = []
    current: list[int] = []
    anchor: float | None = None
    for i in order:
        v = values[i]
        if anchor is None or abs(v - anchor) <= tolerance:
            current.append(i)
            anchor = v if anchor is None else (anchor + v) / 2
        else:
            groups.append(current)
            current = [i]
            anchor = v
    if current:
        groups.append(current)
    return groups


def _column_edges(centres: Sequence[float]) -> list[float]:
    cs = sorted(centres)
    return [(a + b) / 2 for a, b in zip(cs, cs[1:])]


def _assign(value: float, edges: Sequence[float]) -> int:
    idx = 0
    for e in edges:
        if value > e:
            idx += 1
        else:
            break
    return idx


# ---------------------------------------------------------------------------
# Route 1: text layer
# ---------------------------------------------------------------------------


def extract_text_page(page: Any, page_no: int) -> Page:
    """Recover the table from a page that already carries its words.

    Column positions are learnt from the *data* rows, not the header. On these
    sheets the header is typeset in narrow stacked cells and extracts as a smear
    - "ANAND SU ADM" spread over three lines - while the numeric rows below are
    cleanly aligned. So the numbers define the columns, and header words are then
    dropped into whichever column they sit over.
    """
    words = [
        w
        for w in page.extract_words(use_text_flow=False, keep_blank_chars=False)
        if tidy(w.get("text", ""))
    ]
    if not words:
        return Page(page_no, "text", 0, 0, notes=["no_words"])

    heights = [w["bottom"] - w["top"] for w in words] or [10.0]
    line_tol = max(statistics.median(heights) * 0.6, 2.0)
    rows = cluster([(w["top"] + w["bottom"]) / 2 for w in words], line_tol)
    rows.sort(key=lambda idxs: min(words[i]["top"] for i in idxs))

    numeric_rows: list[int] = []
    for ri, idxs in enumerate(rows):
        texts = [tidy(words[i]["text"]) for i in idxs]
        if len(texts) < 4:
            continue
        numeric = sum(1 for t in texts if _DIGITS.fullmatch(t.replace(",", "")))
        if numeric >= max(3, int(0.6 * len(texts))):
            numeric_rows.append(ri)
    if not numeric_rows:
        return Page(page_no, "text", 0, 0, notes=["no_numeric_rows"])

    widths = [w["x1"] - w["x0"] for w in words] or [10.0]
    col_tol = max(statistics.median(widths) * 1.2, 4.0)
    centres_all = [
        (words[i]["x0"] + words[i]["x1"]) / 2 for ri in numeric_rows for i in rows[ri]
    ]
    col_groups = cluster(centres_all, col_tol)
    col_centres = sorted(
        statistics.median([centres_all[i] for i in g]) for g in col_groups if g
    )
    edges = _column_edges(col_centres)
    first_data = min(numeric_rows)

    cells: list[Cell] = []
    title_parts: list[str] = []
    out_row = 0
    for line_no, idxs in enumerate(rows):
        buckets: dict[int, list[tuple[float, str]]] = {}
        for i in idxs:
            w = words[i]
            col = _assign((w["x0"] + w["x1"]) / 2, edges)
            buckets.setdefault(col, []).append((w["x0"], tidy(w["text"])))
        # Above the table, a line touching at most two columns is a caption -
        # "FINAL RESULT SHEET", the rule reference - not part of the header.
        if line_no < first_data and len(buckets) <= 2:
            flat = sorted(x for vals in buckets.values() for x in vals)
            title_parts.append(" ".join(t for _, t in flat))
            continue
        for col, items in buckets.items():
            text = " ".join(t for _, t in sorted(items))
            if text:
                cells.append(Cell(out_row, col, text))
        out_row += 1

    return Page(
        page_no,
        "text",
        out_row,
        len(col_centres),
        cells,
        title_text=tidy(" ".join(title_parts)),
        engine="text_layer",
    )


# ---------------------------------------------------------------------------
# Route 2: ruled scan
# ---------------------------------------------------------------------------


def _binarise(img: Any) -> Any:
    import cv2

    grey = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    return cv2.adaptiveThreshold(
        ~grey, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 21, -5
    )


def _rule_masks(binary: Any) -> tuple[Any, Any]:
    import cv2

    h, w = binary.shape
    hk = cv2.getStructuringElement(cv2.MORPH_RECT, (max(w // 40, 2), 1))
    vk = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(h // 40, 2)))
    return cv2.dilate(cv2.erode(binary, hk), hk), cv2.dilate(cv2.erode(binary, vk), vk)


def _line_centres(mask: Any, axis: int) -> list[int]:
    proj = (mask > 0).sum(axis=axis)
    if proj.size == 0 or proj.max() == 0:
        return []
    on = proj > proj.max() * 0.4
    out: list[int] = []
    start: int | None = None
    for i, v in enumerate(on):
        if v and start is None:
            start = i
        elif not v and start is not None:
            out.append((start + i) // 2)
            start = None
    if start is not None:
        out.append((start + len(on)) // 2)
    return out


def detect_rules(binary: Any) -> tuple[list[int], list[int]]:
    """Find the printed ruling. Returns (horizontal_ys, vertical_xs)."""
    horiz, vert = _rule_masks(binary)
    return _line_centres(horiz, 1), _line_centres(vert, 0)


def rotation_candidates(img: Any) -> list[int]:
    """Order the four rotations by how much each looks like a station table.

    A Form 20 in reading orientation has one horizontal rule per station - tens
    of them - against one vertical rule per column, of which there are fewer. So
    the orientation with the greatest excess of horizontal over vertical ruling
    is tried first. Page /Rotate metadata is not trusted: in the Andhra Pradesh
    2014 sheets it reads 270 and the rendered raster is still on its side.
    """
    import cv2

    scores: list[tuple[float, int]] = []
    for angle in (0, 90, 180, 270):
        rot = rotate_image(img, angle)
        ys, xs = detect_rules(_binarise(rot))
        if len(ys) < 3 or len(xs) < 3:
            scores.append((-1e9, angle))
            continue
        scores.append((len(ys) - len(xs), angle))
    scores.sort(key=lambda s: -s[0])
    return [a for _, a in scores]


def rotate_image(img: Any, angle: int) -> Any:
    import cv2

    if angle % 360 == 0:
        return img
    if angle % 360 == 90:
        return cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
    if angle % 360 == 180:
        return cv2.rotate(img, cv2.ROTATE_180)
    return cv2.rotate(img, cv2.ROTATE_90_COUNTERCLOCKWISE)


def deskew(img: Any, max_angle: float = 3.0) -> tuple[Any, float]:
    """Straighten a slightly tilted scan using the dominant ruling direction."""
    import cv2
    import numpy as np

    binary = _binarise(img)
    lines = cv2.HoughLinesP(
        binary, 1, np.pi / 720, threshold=200,
        minLineLength=max(img.shape[1] // 4, 50), maxLineGap=20,
    )
    if lines is None or len(lines) == 0:
        return img, 0.0
    angles = []
    for x1, y1, x2, y2 in np.asarray(lines).reshape(-1, 4):
        if x2 == x1:
            continue
        a = np.degrees(np.arctan2(y2 - y1, x2 - x1))
        if abs(a) <= max_angle:
            angles.append(a)
    if not angles:
        return img, 0.0
    angle = float(np.median(angles))
    if abs(angle) < 0.15:
        return img, 0.0
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    out = cv2.warpAffine(
        img, m, (w, h), flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255),
    )
    return out, angle


def cut_cells(
    img: Any, numeric_from_col: int | None
) -> tuple[list[tuple[int, int]], list[Any], list[bool], int, int]:
    """Cut the page into cells along its ruling. Returns coords, crops, flags."""
    import cv2
    import numpy as np

    binary = _binarise(img)
    ys, xs = detect_rules(binary)
    if len(ys) < 3 or len(xs) < 3:
        return [], [], [], 0, 0

    horiz, vert = _rule_masks(binary)
    lines = cv2.dilate(cv2.bitwise_or(horiz, vert), np.ones((3, 3), np.uint8))
    grey = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img.copy()
    clean = grey.copy()
    clean[lines > 0] = 255

    inset = max(2, img.shape[1] // 400)
    coords: list[tuple[int, int]] = []
    crops: list[Any] = []
    flags: list[bool] = []
    for r in range(len(ys) - 1):
        for c in range(len(xs) - 1):
            y0, y1 = ys[r] + inset, ys[r + 1] - inset
            x0, x1 = xs[c] + inset, xs[c + 1] - inset
            if y1 - y0 < 8 or x1 - x0 < 8:
                continue
            crop = clean[y0:y1, x0:x1]
            if (crop < 140).mean() < 0.002:
                continue  # genuinely blank
            pad = cv2.copyMakeBorder(
                crop, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=255
            )
            coords.append((r, c))
            crops.append(cv2.cvtColor(pad, cv2.COLOR_GRAY2BGR))
            flags.append(numeric_from_col is not None and c >= numeric_from_col)
    return coords, crops, flags, len(ys) - 1, len(xs) - 1


def extract_ocr_page(
    img: Any,
    page_no: int,
    recognizer: Recognizer | None,
    try_rotations: bool = True,
) -> Page:
    """Recover the table from a page image by cutting on its printed ruling."""
    if recognizer is None:
        return Page(page_no, "ocr", 0, 0, notes=["ocr_unavailable"])

    angles = rotation_candidates(img) if try_rotations else [0]
    best: Page | None = None
    for angle in angles[:2]:
        rot = rotate_image(img, angle)
        rot, skew = deskew(rot)
        coords, crops, flags, n_rows, n_cols = cut_cells(rot, numeric_from_col=None)
        if not crops:
            continue
        texts = recognizer.read(crops, flags)
        cells = [Cell(r, c, t) for (r, c), t in zip(coords, texts) if t]
        page = Page(
            page_no, "ocr", n_rows, n_cols, cells,
            rotation_applied=angle, engine=recognizer.name,
            notes=([f"deskew_{skew:.2f}deg"] if skew else []),
        )
        if interpret_header(page.grid()) is not None:
            return page
        if best is None or len(page.cells) > len(best.cells):
            best = page
    if best is None:
        return Page(page_no, "ocr", 0, 0, notes=["no_ruling_detected"])
    best.notes.append("header_not_recognised")
    return best


# ---------------------------------------------------------------------------
# Header interpretation
# ---------------------------------------------------------------------------


def split_party(header: str) -> tuple[str, str]:
    """Separate a party abbreviation from a candidate name in one header cell.

    Andhra Pradesh prints the party code above the name ("INC" over "Agarwal
    Naresh (Lallu)"), so the joined header reads "INC Agarwal Naresh (Lallu)".
    Only a leading all-capitals token short enough to be an abbreviation is
    taken; anything else stays part of the name.
    """
    parts = tidy(header).split()
    if len(parts) >= 2 and PARTY_TOKEN.match(parts[0]) and not parts[0].isdigit():
        return parts[0], " ".join(parts[1:])
    return "", tidy(header)



def _tune_candidate_start(
    grid: list[list[str]], header_rows: int, proposed: int, first_tail: int,
    tail_cols: dict[str, int],
) -> int:
    """Choose where the candidate columns begin, by what reconciles the rows.

    Tries the proposed start and the next couple of columns, scoring each by how
    many data rows satisfy `sum(candidates) == valid`. The best score wins; ties
    keep the proposal, so this only ever moves the boundary on positive
    evidence. If no option reconciles anything - a badly OCRed page - the
    proposal stands and the rows are flagged downstream rather than silently
    reshaped until they agree.
    """
    body = [r for r in grid[header_rows:] if any(c.strip() for c in r)]
    valid_col = tail_cols.get("valid_votes")
    if valid_col is None or not body:
        return proposed

    def num(row: list[str], col: int) -> int | None:
        if col >= len(row):
            return None
        cell = row[col].strip().replace(",", "").replace(" ", "")
        return int(cell) if _DIGITS.fullmatch(cell) else None

    best_start, best_hits = proposed, -1
    for start in range(proposed, min(proposed + 3, first_tail)):
        hits = 0
        for row in body:
            votes = [num(row, c) for c in range(start, valid_col)]
            v = num(row, valid_col)
            if v is None or not votes or any(x is None for x in votes):
                continue
            if sum(votes) == v:
                hits += 1
        if hits > best_hits:
            best_start, best_hits = start, hits
    return best_start


def infer_layout_by_arithmetic(
    grid: list[list[str]], header_rows: int, station_col: int, name_col: int | None,
    min_pass: float = 0.6,
) -> Layout | None:
    """Find the tail columns from the sheet's arithmetic when the header fails.

    On a scan the tail labels are often set vertically in narrow cells and do not
    survive recognition, so there is nothing to match "Total of Valid Votes"
    against. But the columns still announce themselves: exactly one split of the
    row has the left-hand block summing to the column beside it, and that column
    plus the next two summing to the one after.

    This is inference from the data rather than a convention applied blind. The
    order of the tail - valid, rejected, NOTA, total - is fixed by the form, and
    a split is only accepted when it reconciles most of the rows on the page, so
    a wrong guess fails loudly instead of producing a plausible table.
    """
    body = [r for r in grid[header_rows:] if any(c.strip() for c in r)]
    if len(body) < 4:
        return None
    n_cols = max(len(r) for r in body)
    first_cand = (name_col if name_col is not None else station_col) + 1
    if first_cand >= n_cols - 3:
        return None

    def num(row: list[str], col: int) -> int | None:
        if col >= len(row):
            return None
        cell = row[col].strip().replace(",", "").replace(" ", "")
        return int(cell) if _DIGITS.fullmatch(cell) else None

    best: tuple[float, int] | None = None
    for valid_col in range(first_cand + 1, n_cols - 2):
        passed = usable = 0
        for row in body:
            votes = [num(row, c) for c in range(first_cand, valid_col)]
            v = num(row, valid_col)
            rej = num(row, valid_col + 1)
            nota = num(row, valid_col + 2)
            tot = num(row, valid_col + 3) if valid_col + 3 < n_cols else None
            if v is None or tot is None or any(x is None for x in votes) or not votes:
                continue
            usable += 1
            if sum(votes) == v and v + (rej or 0) + (nota or 0) == tot:
                passed += 1
        if usable >= 4 and passed / usable >= min_pass:
            score = passed / usable
            if best is None or score > best[0]:
                best = (score, valid_col)
    if best is None:
        return None

    _, valid_col = best
    tail_cols = {
        "valid_votes": valid_col,
        "rejected_votes": valid_col + 1,
        "nota_votes": valid_col + 2,
        "total_votes": valid_col + 3,
    }
    if valid_col + 4 < n_cols:
        tail_cols["tendered_votes"] = valid_col + 4
    if valid_col + 5 < n_cols:
        tail_cols["test_votes"] = valid_col + 5

    joined: dict[int, str] = {}
    for col in range(n_cols):
        parts = [grid[r][col] for r in range(header_rows) if col < len(grid[r])]
        joined[col] = tidy(" ".join(p for p in parts if p))

    candidates: list[Candidate] = []
    for slot, col in enumerate(range(first_cand, valid_col), start=1):
        party, name = split_party(joined.get(col, ""))
        candidates.append(Candidate(slot=slot, column=col, name_raw=name, party_raw=party))

    return Layout(
        station_col=station_col,
        candidates=candidates,
        tail_cols=tail_cols,
        header_texts=joined,
        header_rows=header_rows,
        confident=True,
        station_name_col=name_col,
        note=f"columns_inferred_from_arithmetic_pass_{best[0]:.2f}",
    )


def interpret_header(grid: list[list[str]], max_header_rows: int = 10) -> Layout | None:
    """Work out the column layout from the header band above the data rows.

    The tail columns are found by matching their printed labels; everything
    between the station column and the first tail column is a candidate. That
    ordering is fixed by the form, so the candidate count need not be known in
    advance and varies freely per constituency.
    """
    if not grid:
        return None
    n_cols = max((len(r) for r in grid), default=0)
    if n_cols < 5:
        return None

    # The header band ends at the first data row. A data row is mostly numbers,
    # but not entirely: the leftmost columns carry the station's serial and often
    # its name ("1", "CHURAH", 22796, 34139, ...), so a strict all-numeric test
    # would never match and the header would swallow the table.
    header_rows = 0
    for i, row in enumerate(grid):
        if i > max_header_rows:
            break
        filled = [c for c in row if c.strip()]
        numeric = [c for c in filled if _DIGITS.fullmatch(c.replace(",", ""))]
        if len(numeric) >= 4 and len(numeric) >= 0.6 * len(filled):
            header_rows = i
            break
    if header_rows == 0:
        return None

    # The header band serves two purposes that need different slices of it.
    #
    # Finding the tail columns wants every header row: Tamil Nadu stacks "Total
    # of / valid / votes" down three rows that are mostly empty, and dropping
    # sparse rows loses the labels entirely. Keyword matching runs right to left
    # and claims each name once, so stray caption words cannot steal a column.
    #
    # Naming the candidates wants the opposite: captions must be kept out, or a
    # candidate ends up called "(Chapter THE PEOPLE (To be BHARDWAJ DEV". So
    # those rows are filtered by density and by the form's own boilerplate.
    label_join: dict[int, str] = {}
    for col in range(n_cols):
        parts = [grid[r][col] for r in range(header_rows) if col < len(grid[r])]
        label_join[col] = tidy(" ".join(p for p in parts if p))

    threshold = max(3, int(0.35 * n_cols))
    name_rows = [
        r
        for r in range(header_rows)
        if sum(1 for c in grid[r] if c.strip()) >= threshold
        and not (tokens(" ".join(grid[r])) & BOILERPLATE_TOKENS)
    ]
    joined: dict[int, str] = {}
    for col in range(n_cols):
        parts = [grid[r][col] for r in name_rows if col < len(grid[r])]
        joined[col] = tidy(repair_reversed(" ".join(p for p in parts if p)))

    # Claim the tail columns right to left, most specific name first.
    tail_cols: dict[str, int] = {}
    for col in range(n_cols - 1, -1, -1):
        toks = tokens(label_join.get(col, ""))
        if not toks:
            continue
        for name, keys in TAIL_TOKENS:
            if name in tail_cols:
                continue
            if toks & keys:
                tail_cols[name] = col
                break
    if "valid_votes" not in tail_cols or "total_votes" not in tail_cols:
        # Labels unreadable - let the arithmetic locate the columns instead.
        sc, nc = _locate_station_columns(grid, header_rows, n_cols)
        return infer_layout_by_arithmetic(grid, header_rows, sc, nc)

    first_tail = min(tail_cols.values())
    if first_tail < 2:
        return None

    station_col, station_name_col = _locate_station_columns(
        grid, header_rows, first_tail
    )

    first_candidate = (station_name_col if station_name_col is not None else station_col) + 1
    # Where the candidates begin is not always one column past the station.
    # Tamil Nadu prints both a serial number and a polling station number, so
    # the naive start swallows a numeric column that is not a candidate and
    # every row then fails its checksum by exactly the station number. Rather
    # than special-case a state, let the sheet's arithmetic choose the start.
    first_candidate = _tune_candidate_start(
        grid, header_rows, first_candidate, first_tail, tail_cols
    )

    candidates: list[Candidate] = []
    for slot, col in enumerate(range(first_candidate, first_tail), start=1):
        party, name = split_party(joined.get(col, ""))
        candidates.append(Candidate(slot=slot, column=col, name_raw=name, party_raw=party))

    confident = bool(candidates) and len(tail_cols) >= 3
    return Layout(
        station_col=station_col,
        candidates=candidates,
        tail_cols=tail_cols,
        header_texts=joined,
        header_rows=header_rows,
        confident=confident,
        station_name_col=station_name_col,
        note="" if confident else "header_matched_partially",
    )


def _locate_station_columns(
    grid: list[list[str]], header_rows: int, first_tail: int
) -> tuple[int, int | None]:
    """Find the serial-number column, and the name column beside it if present.

    This is read off the data rows rather than the header, because the header is
    unreliable in both directions: it smears under extraction, and the word that
    looks like a station label often sits over the *name* column rather than the
    serial. The data does not lie - a serial column is small ascending integers,
    and a name column is text.

    Getting this wrong is costly in a specific way: if a candidate's vote column
    were mistaken for a station name, that candidate would silently vanish from
    every row. So a name column is only accepted when it is overwhelmingly
    non-numeric.
    """
    body = grid[header_rows:]
    if not body:
        return 0, None

    def profile(col: int) -> tuple[int, int]:
        filled = numeric = 0
        for row in body:
            if col >= len(row):
                continue
            cell = row[col].strip().replace(",", "")
            if not cell:
                continue
            filled += 1
            if _DIGITS.fullmatch(cell):
                numeric += 1
        return filled, numeric

    station_col = 0
    for col in range(min(first_tail, 4)):
        filled, numeric = profile(col)
        if filled >= 3 and numeric >= 0.7 * filled:
            station_col = col
            break

    name_col: int | None = None
    nxt = station_col + 1
    if nxt < first_tail:
        filled, numeric = profile(nxt)
        # Text in at least four fifths of its filled cells: a name, not a tally.
        if filled >= 3 and numeric <= 0.2 * filled:
            name_col = nxt
    return station_col, name_col


# ---------------------------------------------------------------------------
# Page loading
# ---------------------------------------------------------------------------


def page_has_text(page: Any, min_chars: int = 200) -> bool:
    return len((page.extract_text() or "").strip()) >= min_chars


def iter_pages(
    pdf_path: Path,
    recognizer: Recognizer | None = None,
    dpi: int = RENDER_DPI,
    max_pages: int | None = None,
) -> list[Page]:
    """Read every page of a Form 20 PDF by whichever route suits it."""
    import cv2
    import numpy as np
    import pdfplumber
    import pymupdf

    pages: list[Page] = []
    doc = pymupdf.open(pdf_path)
    try:
        with pdfplumber.open(pdf_path) as plumb:
            for i, pl_page in enumerate(plumb.pages):
                if max_pages is not None and i >= max_pages:
                    break
                if page_has_text(pl_page):
                    pages.append(extract_text_page(pl_page, i + 1))
                    continue
                pix = doc[i].get_pixmap(dpi=dpi)
                buf = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
                    pix.height, pix.width, pix.n
                )
                img = cv2.cvtColor(
                    buf, cv2.COLOR_RGBA2BGR if pix.n == 4 else cv2.COLOR_RGB2BGR
                )
                pages.append(extract_ocr_page(img, i + 1, recognizer))
    finally:
        doc.close()
    return pages
