"""Resolve the candidate behind each Form 20 column.

The vote numbers on a Form 20 are trustworthy: they are checksum-verified
against the sheet's own arithmetic. The candidate *names* are not. They are
typeset vertically in narrow stacked cells, and on a text-layer PDF the banner
running above them ("No of Valid Votes Cast in favour of") interleaves with the
names at the same vertical position, so a column header extracts as

    "No KUMA JEEVAN of Valid . R"

No amount of care with geometry recovers "Jeevan Kumar" from that reliably. So
the raw header is kept as evidence and the name is resolved separately, against
a published candidate list, using two independent signals:

  name tokens  - how much of a known candidate's name appears in the header,
                 scored on tokens so word order and interleaving do not matter
  vote rank    - a column's share of the total vote against the candidate's
                 published share, which is independent of how the name read

A column is only named when one candidate clearly wins on the combined score.
Nothing is force-matched: an unresolved column keeps its raw header, a null
resolved name, and says why. A wrong candidate attribution would be far worse
than an absent one, because it is not visible downstream.

The candidate list used here is Wikipedia-derived (source
`local-eci-scraper-pc-ac`, CC BY-SA), so a resolved name is share-alike and must
not be written into the open core. It is also incomplete - it carries the
leading candidates rather than every nomination - which is itself a reason the
resolver must be free to decline.
"""

from __future__ import annotations

import csv
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

CANDIDATE_SOURCE_ID = "local-eci-scraper-pc-ac"

# Honorifics and filler that carry no identifying signal.
STOPWORDS = frozenset(
    {
        "dr", "adv", "advocate", "shri", "smt", "mr", "mrs", "ms", "kumari",
        "md", "mohd", "sri", "er", "prof", "capt", "col", "late", "alias",
        "of", "the", "in", "no", "votes", "valid", "total", "cast", "favour",
        "rejected", "nota", "and", "s", "h", "a", "o", "r", "d", "g",
    }
)
_TOKEN = re.compile(r"[a-z]+")


@dataclass(frozen=True)
class KnownCandidate:
    name: str
    party: str
    votes: int


@dataclass
class Resolution:
    slot: int
    name_raw: str
    name_resolved: str | None
    party_resolved: str | None
    score: float
    method: str
    note: str = ""


def normalise(text: str) -> str:
    """Strip accents and lowercase, so 'Bhardwāj' and 'Bhardwaj' agree."""
    decomposed = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def name_tokens(text: str) -> set[str]:
    """Identifying word-parts of a name, with honorifics and filler removed."""
    return {
        t for t in _TOKEN.findall(normalise(text)) if len(t) >= 3 and t not in STOPWORDS
    }


def token_score(header: str, candidate: str) -> float:
    """Share of the candidate's name tokens that appear in the header.

    Scored against the *candidate's* tokens, not the header's: the header is
    polluted with banner words, so its own token count means little, while a
    candidate's name is short and every part of it should turn up somewhere.
    Partial words count at half weight, because a vertically typeset name often
    loses characters ("SING H", "KE SIN").
    """
    want = name_tokens(candidate)
    if not want:
        return 0.0
    have = name_tokens(header)
    if not have:
        return 0.0
    hit = 0.0
    for tok in want:
        if tok in have:
            hit += 1.0
        elif any(tok.startswith(h) or h.startswith(tok) for h in have if len(h) >= 3):
            hit += 0.5
    return hit / len(want)


def rank_score(column_votes: int, column_total: int, cand: KnownCandidate,
               known_total: int) -> float:
    """Agreement between a column's vote share and the candidate's published share.

    Shares are used rather than raw counts because a document may hold only part
    of a constituency - one page, or one of several parts - so the totals differ
    by a scale factor while the proportions do not.
    """
    if column_total <= 0 or known_total <= 0:
        return 0.0
    got = column_votes / column_total
    want = cand.votes / known_total
    return max(0.0, 1.0 - abs(got - want) / max(want, 0.02))


def load_candidates(
    csv_path: Path, state: str, constituency_no: int | None,
    constituency_name: str | None, year: int | None,
) -> list[KnownCandidate]:
    """Read the published candidate list for one constituency and election."""
    if not csv_path.exists():
        return []
    want_name = normalise(constituency_name or "").strip()
    want_state = normalise(state or "").strip()
    out: list[KnownCandidate] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            if year is not None and (row.get("election_year") or "").strip() != str(year):
                continue
            row_state = normalise(row.get("state_or_ut", ""))
            if want_state and row_state and row_state != want_state:
                if row_state != "summary":
                    continue
            no_ok = (
                constituency_no is not None
                and (row.get("pc_no") or "").strip() == str(constituency_no)
            )
            name_ok = bool(want_name) and normalise(row.get("pc_name", "")).startswith(
                want_name[:6]
            )
            if not (no_ok or name_ok):
                continue
            try:
                votes = int((row.get("votes") or "0").replace(",", ""))
            except ValueError:
                continue
            out.append(
                KnownCandidate(
                    name=(row.get("candidate") or "").strip(),
                    party=(row.get("party") or "").strip(),
                    votes=votes,
                )
            )
    return out


def resolve(
    headers: list[tuple[int, str]],
    column_sums: dict[int, int],
    known: Iterable[KnownCandidate],
    min_score: float = 0.45,
    margin: float = 0.15,
    min_name_score: float = 0.25,
) -> list[Resolution]:
    """Name each column, or decline to.

    A match must clear `min_score` and beat the runner-up by `margin`; otherwise
    the column stays unresolved. Each candidate is used at most once, best match
    first, so two columns cannot both claim the same person.
    """
    pool = [k for k in known if k.name and k.name.lower() != "none of the above"]
    known_total = sum(k.votes for k in pool)
    column_total = sum(column_sums.get(slot, 0) for slot, _ in headers)

    scored: list[tuple[float, int, KnownCandidate, str]] = []
    for slot, header in headers:
        for cand in pool:
            ts = token_score(header, cand.name)
            rs = rank_score(column_sums.get(slot, 0), column_total, cand, known_total)
            # Vote share corroborates a name; it must never veto one. The
            # published list is routinely incomplete, so a column's share of the
            # votes we extracted can differ wildly from that candidate's share of
            # the full result through no fault of the match. Taking the better of
            # the two lets rank add confidence without being able to subtract it.
            combined = max(ts, 0.7 * ts + 0.3 * rs)
            method = "name_and_rank" if rs > 0 else "name_only"
            scored.append((combined, slot, cand, method))
    scored.sort(key=lambda s: -s[0])

    best_by_slot: dict[int, list[tuple[float, KnownCandidate, str]]] = {}
    for combined, slot, cand, method in scored:
        best_by_slot.setdefault(slot, []).append((combined, cand, method))

    taken: set[str] = set()
    out: list[Resolution] = []
    for slot, header in headers:
        options = [o for o in best_by_slot.get(slot, []) if o[1].name not in taken]
        if not options:
            out.append(Resolution(slot, header, None, None, 0.0, "none", "no_candidate_list"))
            continue
        top = options[0]
        runner = options[1][0] if len(options) > 1 else 0.0
        if token_score(header, top[1].name) < min_name_score:
            # Rank alone is not identification. Without the name agreeing to
            # some degree, a column is left unnamed.
            out.append(
                Resolution(slot, header, None, None, round(top[0], 3), "none", "name_too_weak")
            )
        elif top[0] < min_score:
            out.append(
                Resolution(slot, header, None, None, round(top[0], 3), "none", "below_threshold")
            )
        elif top[0] - runner < margin:
            out.append(
                Resolution(slot, header, None, None, round(top[0], 3), "none", "ambiguous")
            )
        else:
            taken.add(top[1].name)
            out.append(
                Resolution(
                    slot, header, top[1].name, top[1].party, round(top[0], 3), top[2]
                )
            )
    return out
