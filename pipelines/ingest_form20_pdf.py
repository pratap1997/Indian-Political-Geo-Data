"""Digitise Form 20 result sheets straight from the published PDFs.

`ingest_form20.py` registers stations from CSV extracts someone else produced.
This pipeline goes back to the source documents and recovers what those extracts
leave out: **which candidate got how many votes at each polling station**, plus
the party column where the sheet prints one.

A candidate is a person standing for public election, so their name and vote
count are public record, not personal data. Electors are a different matter
entirely and no elector-level field may ever enter this repository; the header
of every page is checked against the forbidden-column list before anything is
written.

Why this can be trusted
-----------------------
Form 20 validates itself. On every row:

    sum(candidate votes) == valid votes
    valid + rejected + NOTA == total

and the page total reconciles the rows beneath it. So a row read out of a scan
is not taken on faith: it is either arithmetically consistent, or it is flagged.
Flagged rows are kept - a failure is evidence about the sheet or the extraction,
not an absence of data - but they are graded D and counted separately, so a
consumer can take the clean set alone. That property, not the choice of OCR
engine, is what makes digitising scans acceptable for an archive.

Licensing: Form 20 sheets come from state Chief Electoral Officers whose reuse
terms are unconfirmed (source `local-eci-scraper-form20`, `redistributable:
false`), so the extracted tables are written to the gitignored `data/polling/`
and only aggregate counts are committed.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Iterable

import pyarrow as pa
import pyarrow.parquet as pq

from pipelines.form20_ocr import (
    Form20ExtractError,
    Layout,
    Page,
    RapidOCRRecognizer,
    Recognizer,
    TesseractRecognizer,
    default_recognizer,
    interpret_header,
    iter_pages,
    normalise_digits,
    tidy,
)
from pipelines.ingest_form20 import (
    OUT_DIR,
    Form20Error,
    linkable,
    load_ac_index,
    load_renumbering,
    stable_id,
)
from pipelines.form20_candidates import (
    CANDIDATE_SOURCE_ID,
    load_candidates,
    resolve as resolve_candidates,
)
from pipelines.ingest_polling import FORBIDDEN_PII_COLUMNS
from pipelines.states import UnknownStateError, resolve_state

ROOT = Path(__file__).resolve().parent.parent
INVENTORY_PATH = ROOT / "docs" / "form20_pdf_inventory.json"
SOURCE_ID = "local-eci-scraper-form20"

# andhra_pradesh/assembly_2014/2014/ac_120_ichchapuram_339fd375.pdf
# tamil_nadu/assembly/2006/100_edapadi_0cad0cb5.pdf
_FILE_AC = re.compile(r"^(?:ac[_-])?0*(\d{1,3})[_-]([a-z0-9]+(?:[_-][a-z0-9]+)*?)(?:[_-][0-9a-f]{6,})?$", re.I)
_YEAR = re.compile(r"(19\d{2}|20\d{2})")
_INT = re.compile(r"^\d{1,7}$")
_TITLE_AC = re.compile(r"\bno\.?\s*0*(\d{1,3})\s+([A-Z][A-Za-z .'\-]{2,40})", re.I)

ELECTION_WORDS = {
    "assembly": "assembly",
    "vidhansabha": "assembly",
    "ac": "assembly",
    "loksabha": "loksabha",
    "parliament": "loksabha",
    "parliamentary": "loksabha",
    "pc": "loksabha",
    "ls": "loksabha",
    "bye": "bye_election",
    "byeelection": "bye_election",
}


class Form20PdfError(RuntimeError):
    """Raised when a document cannot be digitised without guessing."""


@dataclass
class DocMeta:
    """What the file path and page title say about the document."""

    ac_no: int | None = None
    ac_name: str | None = None
    year: int | None = None
    election: str = "unknown"
    source_of_ac_no: str = "none"


@dataclass
class PageResult:
    page_no: int
    method: str
    engine: str
    rotation: int
    candidates: list[str] = field(default_factory=list)
    stations: int = 0
    checksum_ok: int = 0
    checksum_fail: int = 0
    note: str = ""


def parse_path(path: Path, root: Path | None = None) -> DocMeta:
    """Read what the corpus's directory layout encodes about a document."""
    meta = DocMeta()
    parts = [p.lower() for p in path.parts]

    m = _FILE_AC.match(path.stem)
    if m:
        meta.ac_no = int(m.group(1))
        name = m.group(2).replace("_", " ").replace("-", " ").strip()
        # Several states repeat the seat number inside the stem
        # ("001_1_Kangra"), and some append the reservation ("rosera_en").
        name = re.sub(r"^\d+\s+", "", name)
        name = re.sub(r"\s+(en|hi|sc|st)$", "", name, flags=re.I).strip()
        meta.ac_name = name or None
        meta.source_of_ac_no = "filename"

    years = [int(y) for seg in parts for y in _YEAR.findall(seg)]
    if years:
        meta.year = max(years) if len(set(years)) == 1 else years[-1]

    for seg in reversed(parts):
        key = re.sub(r"[^a-z]", "", seg)
        for word, value in ELECTION_WORDS.items():
            if key.startswith(word):
                meta.election = value
                break
        if meta.election != "unknown":
            break
    return meta


def meta_from_title(title: str, meta: DocMeta) -> DocMeta:
    """Fill gaps from the sheet's own heading, which names its constituency."""
    if not title:
        return meta
    low = title.lower()
    if meta.election == "unknown":
        if "house of the people" in low or "parliamentary" in low:
            meta.election = "loksabha"
        elif "legislative assembly" in low or "assembly constituency" in low:
            meta.election = "assembly"
    if meta.ac_no is None:
        m = _TITLE_AC.search(title)
        if m:
            meta.ac_no = int(m.group(1))
            meta.ac_name = tidy(m.group(2))
            meta.source_of_ac_no = "page_title"
    if meta.year is None:
        years = _YEAR.findall(title)
        if years:
            meta.year = int(years[-1])
    return meta


def assert_no_pii_header(layout: Layout, label: str) -> None:
    """Refuse a sheet whose columns name electors rather than candidates."""
    folded = {
        re.sub(r"[^a-z]", "_", text.lower()).strip("_")
        for text in layout.header_texts.values()
        if text
    }
    found = sorted(FORBIDDEN_PII_COLUMNS & folded)
    if found:
        raise Form20PdfError(
            f"{label}: refusing to ingest, elector-level columns present: {found}"
        )


def _int_or_none(value: str) -> int | None:
    t = tidy(normalise_digits(value)).replace(",", "").replace(" ", "")
    return int(t) if _INT.fullmatch(t) else None


def station_label(value: str) -> str | None:
    """A station's printed serial. Kept as text: some sheets use 12A, 12(A)."""
    t = tidy(normalise_digits(value))
    if not t:
        return None
    t = t.replace(" ", "")
    return t if re.fullmatch(r"\d{1,4}[A-Za-z()\-]{0,4}", t) else None


@dataclass
class Row:
    station_no: str
    station_name: str | None
    votes: list[int | None]
    valid: int | None
    rejected: int | None
    nota: int | None
    total: int | None
    tendered: int | None
    test: int | None
    checksum_ok: bool
    checksum_rule: str


def check_row(votes: list[int | None], valid: int | None, rejected: int | None,
              nota: int | None, total: int | None) -> tuple[bool, str]:
    """Apply the sheet's own arithmetic. Returns (passed, which rule was used).

    Two conventions are in use. Most sheets keep NOTA outside the valid total, so
    valid + rejected + NOTA == total. Some fold NOTA into the valid votes, giving
    valid + rejected == total with NOTA already counted among the candidates. Both
    are accepted and which one held is recorded, because a state that switches
    convention between years is a thing worth being able to see.
    """
    if any(v is None for v in votes) or valid is None or total is None:
        return False, "incomplete"
    cast = sum(v for v in votes if v is not None)
    rej = rejected or 0
    not_a = nota or 0
    if cast == valid and valid + rej + not_a == total:
        return True, "nota_outside_valid"
    if cast == valid and valid + rej == total:
        return True, "nota_inside_valid"
    if cast + not_a == valid and valid + rej == total:
        return True, "nota_is_a_column"
    return False, "mismatch"


def rows_from_page(page: Page, layout: Layout) -> tuple[list[Row], Counter[str]]:
    """Turn a recovered grid into validated station rows."""
    grid = page.grid()
    skipped: Counter[str] = Counter()
    out: list[Row] = []
    tail = layout.tail_cols
    for r in range(layout.header_rows, len(grid)):
        row = grid[r]
        if layout.station_col >= len(row):
            continue
        label = station_label(row[layout.station_col])
        if label is None:
            skipped["no_station_no"] += 1
            continue
        name = None
        if layout.station_name_col is not None and layout.station_name_col < len(row):
            name = tidy(row[layout.station_name_col]) or None
        votes = [
            _int_or_none(row[c.column]) if c.column < len(row) else None
            for c in layout.candidates
        ]
        def col(name: str) -> int | None:
            idx = tail.get(name)
            return _int_or_none(row[idx]) if idx is not None and idx < len(row) else None

        valid, rejected = col("valid_votes"), col("rejected_votes")
        nota, total = col("nota_votes"), col("total_votes")
        ok, rule = check_row(votes, valid, rejected, nota, total)
        out.append(
            Row(
                station_no=label, station_name=name, votes=votes,
                valid=valid, rejected=rejected,
                nota=nota, total=total, tendered=col("tendered_votes"),
                test=col("test_votes"), checksum_ok=ok, checksum_rule=rule,
            )
        )
    return out, skipped


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


def _table(rows: list[dict[str, Any]], spec: dict[str, Any]) -> pa.Table:
    return pa.table({k: pa.array([r.get(k) for r in rows], t) for k, t in spec.items()})


STATION_SPEC = {
    "station_id": pa.string(), "ac_version_id": pa.string(), "state_code": pa.string(),
    "ac_no": pa.int32(), "ac_name": pa.string(), "station_no": pa.string(),
    "station_name": pa.string(), "point": pa.binary(), "reference_date": pa.date32(),
    "election": pa.string(), "grade": pa.string(), "link_status": pa.string(),
    "page_no": pa.int32(), "extraction_method": pa.string(), "ocr_engine": pa.string(),
    "source_pdf": pa.string(), "source_id": pa.string(),
}
RESULT_SPEC = {
    "result_id": pa.string(), "station_id": pa.string(), "candidate_slot": pa.int32(),
    "candidate_name_raw": pa.string(), "party_raw": pa.string(),
    "candidate_name_resolved": pa.string(), "party_resolved": pa.string(),
    "name_match_score": pa.float32(), "name_match_method": pa.string(),
    "name_source_id": pa.string(), "votes": pa.int32(),
    "extraction_method": pa.string(), "grade": pa.string(), "source_id": pa.string(),
}
TALLY_SPEC = {
    "tally_id": pa.string(), "station_id": pa.string(), "valid_votes": pa.int32(),
    "rejected_votes": pa.int32(), "nota_votes": pa.int32(), "total_votes": pa.int32(),
    "tendered_votes": pa.int32(), "test_votes": pa.int32(), "checksum_ok": pa.bool_(),
    "checksum_rule": pa.string(), "extraction_method": pa.string(),
    "grade": pa.string(), "source_id": pa.string(),
}


def write_tables(stem: str, stations: list[dict], results: list[dict],
                 tallies: list[dict]) -> list[Path]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, rows, spec in (
        ("polling_station", stations, STATION_SPEC),
        ("booth_result", results, RESULT_SPEC),
        ("booth_tally", tallies, TALLY_SPEC),
    ):
        if not rows:
            continue
        path = OUT_DIR / f"{stem}_{name}.parquet"
        pq.write_table(_table(rows, spec), path, compression="zstd")
        written.append(path)
    return written


# ---------------------------------------------------------------------------
# Per-document ingest
# ---------------------------------------------------------------------------


def ingest_pdf(
    pdf: Path,
    state_code: str,
    ac_index: dict[tuple[str, int], dict[str, str]],
    renumbering: dict[str, Any],
    recognizer: Recognizer | None,
    max_pages: int | None = None,
    candidates_csv: Path | None = None,
) -> tuple[list[dict], list[dict], list[dict], dict[str, Any]]:
    """Digitise one Form 20 document into station, result and tally rows."""
    meta = parse_path(pdf)
    pages = iter_pages(pdf, recognizer=recognizer, max_pages=max_pages)

    stations: list[dict] = []
    results: list[dict] = []
    tallies: list[dict] = []
    page_reports: list[PageResult] = []
    skipped: Counter[str] = Counter()
    seen: set[str] = set()

    for page in pages:
        if page.title_text:
            meta = meta_from_title(page.title_text, meta)
        layout = interpret_header(page.grid())
        report = PageResult(page.page_no, page.method, page.engine, page.rotation_applied)
        if layout is None:
            report.note = ";".join(page.notes) or "no_layout"
            page_reports.append(report)
            skipped["page_without_layout"] += 1
            continue
        assert_no_pii_header(layout, f"{pdf.name} p{page.page_no}")
        report.candidates = [c.name_raw for c in layout.candidates]

        rows, page_skipped = rows_from_page(page, layout)
        skipped.update(page_skipped)

        if meta.year is None:
            skipped["no_year"] += 1
            page_reports.append(report)
            continue
        ref = date(meta.year, 1, 1)
        may_link, reason = linkable(state_code, ref, renumbering)
        linked = (
            ac_index.get((state_code, meta.ac_no))
            if may_link and meta.ac_no is not None
            else None
        )
        link_status = reason if not may_link else ("linked" if linked else "no_geometry_for_seat")

        for row in rows:
            sid = stable_id(
                state_code, "ac", meta.ac_no, meta.election, meta.year,
                "pdfstation", row.station_no,
            )
            if sid in seen:
                skipped["duplicate_station"] += 1
                continue
            seen.add(sid)
            grade = "C" if row.checksum_ok else "D"
            stations.append({
                "station_id": sid,
                "ac_version_id": linked["version_id"] if linked else None,
                "state_code": state_code, "ac_no": meta.ac_no,
                "ac_name": linked["name_en"] if linked else meta.ac_name,
                "station_no": row.station_no, "station_name": row.station_name,
                "point": None,
                "reference_date": ref, "election": meta.election, "grade": grade,
                "link_status": link_status, "page_no": page.page_no,
                "extraction_method": page.method, "ocr_engine": page.engine,
                "source_pdf": pdf.name, "source_id": SOURCE_ID,
            })
            for cand, votes in zip(layout.candidates, row.votes):
                if votes is None:
                    continue
                results.append({
                    "result_id": stable_id(sid, "cand", cand.slot),
                    "station_id": sid, "candidate_slot": cand.slot,
                    "candidate_name_raw": cand.name_raw, "party_raw": cand.party_raw,
                    "candidate_name_resolved": None, "party_resolved": None,
                    "name_match_score": None, "name_match_method": "unresolved",
                    "name_source_id": None,
                    "votes": votes, "extraction_method": page.method,
                    "grade": grade, "source_id": SOURCE_ID,
                })
            tallies.append({
                "tally_id": stable_id(sid, "tally"), "station_id": sid,
                "valid_votes": row.valid, "rejected_votes": row.rejected,
                "nota_votes": row.nota, "total_votes": row.total,
                "tendered_votes": row.tendered, "test_votes": row.test,
                "checksum_ok": row.checksum_ok, "checksum_rule": row.checksum_rule,
                "extraction_method": page.method, "grade": grade,
                "source_id": SOURCE_ID,
            })
            report.stations += 1
            report.checksum_ok += int(row.checksum_ok)
            report.checksum_fail += int(not row.checksum_ok)
        page_reports.append(report)

    resolution_note = apply_candidate_names(
        results, state_code, meta, candidates_csv
    )

    report = {
        "file": pdf.name,
        "relative_path": str(pdf).replace("\\", "/").split("/form20/")[-1],
        "state_code": state_code,
        "ac_no": meta.ac_no,
        "ac_no_source": meta.source_of_ac_no,
        "election": meta.election,
        "year": meta.year,
        "pages": len(pages),
        "pages_text_layer": sum(1 for p in pages if p.method == "text"),
        "pages_ocr": sum(1 for p in pages if p.method == "ocr"),
        "rotations_applied": sorted({p.rotation_applied for p in pages if p.rotation_applied}),
        "engines": sorted({p.engine for p in pages if p.engine}),
        "stations": len(stations),
        "candidate_columns": max((len(p.candidates) for p in page_reports), default=0),
        "candidate_names_raw": next(
            (p.candidates for p in page_reports if p.candidates), []
        ),
        "result_rows": len(results),
        "checksum_ok": sum(1 for t in tallies if t["checksum_ok"]),
        "checksum_failed": sum(1 for t in tallies if not t["checksum_ok"]),
        "checksum_rules": dict(Counter(t["checksum_rule"] for t in tallies)),
        "skipped": dict(skipped),
        "page_notes": [p.note for p in page_reports if p.note],
        "candidate_resolution": resolution_note,
        "source_id": SOURCE_ID,
    }
    return stations, results, tallies, report


def apply_candidate_names(
    results: list[dict], state_code: str, meta: DocMeta, candidates_csv: Path | None
) -> dict[str, Any]:
    """Name each candidate column against a published list, where one is found.

    Done once per document rather than per page, because the strongest signal is
    a column's total across the whole sheet compared with the candidate's
    published total. A single page holds too small a slice to rank on.
    """
    if candidates_csv is None or not results:
        return {"attempted": False, "reason": "no_candidate_list_supplied"}

    sums: dict[int, int] = {}
    headers: dict[int, str] = {}
    for r in results:
        sums[r["candidate_slot"]] = sums.get(r["candidate_slot"], 0) + (r["votes"] or 0)
        headers.setdefault(r["candidate_slot"], r["candidate_name_raw"])

    # The published list names states in full ("Himachal Pradesh"), not by the
    # registry's two-letter code, so translate before matching.
    try:
        state_name = resolve_state(state_code).name_en
    except UnknownStateError:
        state_name = state_code
    known = load_candidates(
        candidates_csv, state_name, meta.ac_no, meta.ac_name, meta.year
    )
    if not known:
        return {"attempted": True, "resolved": 0, "reason": "constituency_not_in_list"}

    resolutions = resolve_candidates(sorted(headers.items()), sums, known)
    by_slot = {r.slot: r for r in resolutions}
    for r in results:
        res = by_slot.get(r["candidate_slot"])
        if res is None or res.name_resolved is None:
            continue
        r["candidate_name_resolved"] = res.name_resolved
        r["party_resolved"] = res.party_resolved
        r["name_match_score"] = res.score
        r["name_match_method"] = res.method
        r["name_source_id"] = CANDIDATE_SOURCE_ID
    resolved = sum(1 for x in resolutions if x.name_resolved)
    return {
        "attempted": True,
        "candidate_columns": len(resolutions),
        "resolved": resolved,
        "unresolved": len(resolutions) - resolved,
        "declined_reasons": sorted({x.note for x in resolutions if x.note}),
        "name_source_id": CANDIDATE_SOURCE_ID,
        "name_licence_note": (
            "Resolved names come from a Wikipedia-derived table and are "
            "share-alike; they must not be written into the CC BY 4.0 core."
        ),
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_recognizer(name: str, tmpdir: Path) -> Recognizer | None:
    if name == "tesseract":
        rec = TesseractRecognizer(tmpdir=tmpdir)
        return rec if rec.available else None
    if name == "rapidocr":
        rec = RapidOCRRecognizer()
        return rec if rec.available else None
    return default_recognizer(tmpdir=tmpdir)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Digitise Form 20 PDFs into station, candidate-vote and tally tables."
    )
    ap.add_argument("state", help="any registry name or alias, e.g. 'Andhra Pradesh' or AP")
    ap.add_argument("paths", nargs="+", help="PDF files or directories to walk")
    ap.add_argument("--engine", default="auto", choices=["auto", "tesseract", "rapidocr"])
    ap.add_argument("--limit", type=int, default=None, help="stop after N documents")
    ap.add_argument("--max-pages", type=int, default=None, help="pages per document")
    ap.add_argument("--stem", default=None, help="output filename stem")
    ap.add_argument(
        "--candidates",
        default=None,
        help="CSV of published candidate results, used to name the vote columns "
             "(state_or_ut, pc_no, pc_name, election_year, party, candidate, votes)",
    )
    args = ap.parse_args(argv)

    try:
        state_code = resolve_state(args.state).state_code
    except UnknownStateError as exc:
        print(f"unknown state: {exc}")
        return 1

    targets: list[Path] = []
    for raw in args.paths:
        p = Path(raw)
        if not p.exists():
            print(f"missing: {p}")
            return 1
        targets.extend(sorted(p.rglob("*.pdf")) if p.is_dir() else [p])
    if args.limit:
        targets = targets[: args.limit]
    if not targets:
        print("no PDFs found")
        return 1

    tmpdir = ROOT / "data" / "polling" / "_tmp"
    recognizer = build_recognizer(args.engine, tmpdir)
    if recognizer is None:
        print(
            "No OCR engine available - text-layer pages will still be read, image "
            "pages will be reported as ocr_unavailable.\n"
            "  Install one with:  winget install --id UB-Mannheim.TesseractOCR"
        )

    candidates_csv = Path(args.candidates) if args.candidates else None
    if candidates_csv is not None and not candidates_csv.exists():
        print(f"missing candidate list: {candidates_csv}")
        return 1

    ac_index = load_ac_index()
    renumbering = load_renumbering()
    all_stations: list[dict] = []
    all_results: list[dict] = []
    all_tallies: list[dict] = []
    reports: list[dict] = []
    failures: list[dict] = []

    started = time.time()
    for i, pdf in enumerate(targets, 1):
        try:
            s, r, t, rep = ingest_pdf(
                pdf, state_code, ac_index, renumbering, recognizer,
                args.max_pages, candidates_csv,
            )
        except (Form20PdfError, Form20Error) as exc:
            failures.append({"file": pdf.name, "error": f"{type(exc).__name__}: {exc}"})
            continue
        except Exception as exc:  # noqa: BLE001 - one bad document must not stop the run
            failures.append({"file": pdf.name, "error": f"{type(exc).__name__}: {exc}"})
            continue
        all_stations += s
        all_results += r
        all_tallies += t
        reports.append(rep)
        print(
            f"[{i}/{len(targets)}] {pdf.name}: {rep['stations']} stations, "
            f"{rep['result_rows']} candidate votes, "
            f"checksum {rep['checksum_ok']}/{rep['checksum_ok'] + rep['checksum_failed']}"
        )

    stem = args.stem or f"{state_code.lower()}_form20_pdf"
    written = write_tables(stem, all_stations, all_results, all_tallies)

    ok = sum(r["checksum_ok"] for r in reports)
    failed = sum(r["checksum_failed"] for r in reports)
    inv: dict[str, Any] = {}
    if INVENTORY_PATH.exists():
        inv = json.loads(INVENTORY_PATH.read_text(encoding="utf-8"))
    docs = [d for d in inv.get("documents", []) if d.get("file") not in {r["file"] for r in reports}]
    docs += reports
    docs.sort(key=lambda d: (d.get("state_code") or "", d.get("file") or ""))
    inv["reference"] = (
        "Counts from digitising Form 20 PDFs. The extracted tables are not "
        "redistributable and live in the gitignored data/polling directory; only "
        "these aggregates are committed."
    )
    inv["redistributable"] = False
    inv["source_id"] = SOURCE_ID
    inv["documents"] = docs
    inv["failures"] = (inv.get("failures") or []) + failures
    inv["totals"] = {
        "documents": len(docs),
        "stations": sum(d.get("stations", 0) for d in docs),
        "result_rows": sum(d.get("result_rows", 0) for d in docs),
        "checksum_ok": sum(d.get("checksum_ok", 0) for d in docs),
        "checksum_failed": sum(d.get("checksum_failed", 0) for d in docs),
        "failures": len(inv["failures"]),
    }
    INVENTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    INVENTORY_PATH.write_text(json.dumps(inv, indent=2) + "\n", encoding="utf-8")

    elapsed = time.time() - started
    total = ok + failed
    pct = (100.0 * ok / total) if total else 0.0
    print(
        f"\n{len(reports)} document(s) in {elapsed:.1f}s: {len(all_stations)} stations, "
        f"{len(all_results)} candidate-vote rows"
    )
    print(f"checksum passed: {ok}/{total} ({pct:.1f}%)   failures: {len(failures)}")
    for p in written:
        print(f"  wrote {p.relative_to(ROOT)}")
    print(f"  wrote {INVENTORY_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
