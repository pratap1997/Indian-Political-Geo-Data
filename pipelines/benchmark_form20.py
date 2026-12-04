"""Compare OCR engines on the same Form 20 pages, scored on arithmetic.

The usual way to benchmark OCR is character accuracy against a hand-keyed
ground truth, which costs days of transcription and still only covers the pages
somebody transcribed. Form 20 makes that unnecessary. Every row carries its own
proof:

    sum(candidate votes) == valid votes
    valid + rejected + NOTA == total

So the share of rows an engine gets arithmetically consistent *is* its accuracy
on the only thing that matters here - whole numbers in the right cells - and it
can be measured on any page, unsupervised, at any scale. A character-level score
would be worse as well as dearer: an engine that reads 98% of characters but
drops a column scores well on characters and is useless for vote data.

What this measures, per engine and per page:

  rows            how many station rows were recovered at all
  checksum_pass   the share of those rows that reconcile
  cells_empty     cells the engine returned nothing for, which is the failure
                  mode that matters most - a dropped zero is invisible
  seconds         wall clock, which decides whether 24,463 documents is an
                  afternoon or a fortnight

Run it over a stratified sample - the pasted advice to assemble ~100 verified
pages is right, and this gives the same answer without the verification - then
read the per-state table before committing to an engine. The likely outcome is
not one winner but a split: a digit-restricted engine for the numeric block, a
general one for the name columns.

Usage:
    python -m pipelines.benchmark_form20 <pdf-or-dir> [...] \
        --engines tesseract rapidocr --pages 2 --out docs/ocr_benchmark.json
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from pipelines.form20_ocr import (
    RapidOCRRecognizer,
    Recognizer,
    TesseractRecognizer,
    interpret_header,
    iter_pages,
)
from pipelines.ingest_form20_pdf import ROOT, rows_from_page

ENGINES = ("tesseract", "rapidocr")


def build(name: str, tmpdir: Path) -> Recognizer | None:
    if name == "tesseract":
        rec = TesseractRecognizer(tmpdir=tmpdir)
        return rec if rec.available else None
    if name == "rapidocr":
        rec = RapidOCRRecognizer()
        return rec if rec.available else None
    return None


def score_document(
    pdf: Path, recognizer: Recognizer | None, max_pages: int | None
) -> dict[str, Any]:
    started = time.time()
    pages = iter_pages(pdf, recognizer=recognizer, max_pages=max_pages)
    rows_total = checksum_ok = cells_empty = cells_total = 0
    pages_with_layout = 0
    rotations: set[int] = set()

    for page in pages:
        rotations.add(page.rotation_applied)
        grid = page.grid()
        cells_total += page.n_rows * page.n_cols
        cells_empty += page.n_rows * page.n_cols - len(page.cells)
        layout = interpret_header(grid)
        if layout is None:
            continue
        pages_with_layout += 1
        rows, _ = rows_from_page(page, layout)
        rows_total += len(rows)
        checksum_ok += sum(1 for r in rows if r.checksum_ok)

    elapsed = time.time() - started
    return {
        "file": pdf.name,
        "pages": len(pages),
        "pages_text_layer": sum(1 for p in pages if p.method == "text"),
        "pages_ocr": sum(1 for p in pages if p.method == "ocr"),
        "pages_with_layout": pages_with_layout,
        "rotations": sorted(r for r in rotations if r),
        "rows": rows_total,
        "checksum_ok": checksum_ok,
        "checksum_pass_pct": round(100.0 * checksum_ok / rows_total, 1) if rows_total else 0.0,
        "cells_empty_pct": round(100.0 * cells_empty / cells_total, 1) if cells_total else 0.0,
        "seconds": round(elapsed, 2),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--engines", nargs="+", default=list(ENGINES), choices=list(ENGINES))
    ap.add_argument("--pages", type=int, default=2, help="pages per document")
    ap.add_argument("--limit", type=int, default=10, help="documents per run")
    ap.add_argument("--out", default="docs/ocr_benchmark.json")
    args = ap.parse_args(argv)

    targets: list[Path] = []
    for raw in args.paths:
        p = Path(raw)
        if not p.exists():
            print(f"missing: {p}")
            return 1
        targets.extend(sorted(p.rglob("*.pdf")) if p.is_dir() else [p])
    targets = targets[: args.limit]
    if not targets:
        print("no PDFs found")
        return 1

    tmpdir = ROOT / "data" / "polling" / "_tmp"
    results: dict[str, Any] = {
        "reference": (
            "OCR engines compared on identical Form 20 pages, scored by the share "
            "of station rows whose printed arithmetic reconciles. No hand-keyed "
            "ground truth is needed: the sheet validates itself."
        ),
        "documents": len(targets),
        "pages_per_document": args.pages,
        "engines": {},
    }

    for name in args.engines:
        rec = build(name, tmpdir)
        if rec is None:
            results["engines"][name] = {"available": False}
            print(f"{name}: not installed, skipped")
            continue
        per_doc = [score_document(p, rec, args.pages) for p in targets]
        rows = sum(d["rows"] for d in per_doc)
        ok = sum(d["checksum_ok"] for d in per_doc)
        secs = sum(d["seconds"] for d in per_doc)
        results["engines"][name] = {
            "available": True,
            "rows": rows,
            "checksum_ok": ok,
            "checksum_pass_pct": round(100.0 * ok / rows, 1) if rows else 0.0,
            "seconds": round(secs, 1),
            "seconds_per_page": round(secs / max(sum(d["pages"] for d in per_doc), 1), 2),
            "documents": per_doc,
        }
        print(
            f"{name:10s} rows={rows:6d} checksum_ok={ok:6d} "
            f"({results['engines'][name]['checksum_pass_pct']}%)  {secs:.1f}s"
        )

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
