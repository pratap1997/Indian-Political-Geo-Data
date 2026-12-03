"""State/UT code registry: resolve upstream state-name spellings to canonical IPGC codes.

Upstream inputs spell state names inconsistently ("UTTARKHAND", "ORISSA",
"DELHI  & NCR", "Arunanchal Pradesh"). Writing those strings into `state_code`
makes layers unjoinable and violates the rule that identifiers carry no meaning
that can change. Every ingest path must resolve names through this module.
"""

from __future__ import annotations

import functools
import json
import re
from datetime import date
from pathlib import Path
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parent.parent
REGISTRY_PATH = ROOT / "schema" / "v0" / "states.json"

# Census/LGD state code recorded for the area beyond the Line of Control in the
# DataMeet Census district shapefiles. It is not a state code.
BEYOND_LOC_CODE = "99"

_WS = re.compile(r"\s+")
_PUNCT = re.compile(r"[.\-_]")


class UnknownStateError(KeyError):
    """Raised when an upstream state name matches no registry alias."""


class ResolvedState(NamedTuple):
    """A resolved state/UT, with a flag for date and code disagreements."""

    state_code: str
    name_en: str
    date_conflict: bool
    code_conflict: bool
    upstream_name: str

    @property
    def has_conflict(self) -> bool:
        return self.date_conflict or self.code_conflict


def normalise_name(raw: str) -> str:
    """Uppercase, collapse whitespace, and unify '&'/'AND' for alias lookup."""
    name = _PUNCT.sub(" ", str(raw or ""))
    name = _WS.sub(" ", name).strip().upper()
    return name.replace(" & ", " AND ")


def _parse_date(value: Any) -> date | None:
    return date.fromisoformat(value) if value else None


@functools.lru_cache(maxsize=1)
def load_registry() -> dict[str, Any]:
    """Load and validate schema/v0/states.json."""
    data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    seen: set[str] = set()
    alias_owner: dict[str, str] = {}
    for entry in data["states"]:
        code = entry["state_code"]
        if code in seen:
            raise ValueError(f"states.json: duplicate state_code '{code}'")
        seen.add(code)
        for alias in entry["aliases"]:
            key = normalise_name(alias)
            if key in alias_owner and alias_owner[key] != code:
                raise ValueError(
                    f"states.json: alias '{alias}' claimed by both "
                    f"{alias_owner[key]} and {code}"
                )
            alias_owner[key] = code
    return data


@functools.lru_cache(maxsize=1)
def _alias_index() -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for entry in load_registry()["states"]:
        index[normalise_name(entry["name_en"])] = entry
        index[entry["state_code"]] = entry
        for alias in entry["aliases"]:
            index[normalise_name(alias)] = entry
    return index


@functools.lru_cache(maxsize=1)
def registry_codes() -> frozenset[str]:
    """Return the set of canonical state/UT codes."""
    return frozenset(e["state_code"] for e in load_registry()["states"])


def registry_entry(state_code: str) -> dict[str, Any]:
    """Return the registry entry for a canonical code."""
    for entry in load_registry()["states"]:
        if entry["state_code"] == state_code:
            return entry
    raise UnknownStateError(f"unknown state_code '{state_code}'")


def is_valid_on(entry: dict[str, Any], on_date: date | None) -> bool:
    """Whether a registry entry is in force on a date (valid_to is exclusive)."""
    if on_date is None:
        return True
    v_from = _parse_date(entry.get("valid_from"))
    v_to = _parse_date(entry.get("valid_to"))
    if v_from is not None and on_date < v_from:
        return False
    if v_to is not None and on_date >= v_to:
        return False
    return True


def resolve_state(
    upstream_name: str,
    census_code: str | None = None,
    on_date: date | None = None,
) -> ResolvedState:
    """Resolve an upstream state name to a canonical code.

    Raises UnknownStateError when the name matches no alias — never silently
    passes an unrecognised name through as a code.

    `date_conflict` is set when the resolved unit was not in force on `on_date`,
    and `code_conflict` when `census_code` disagrees with the registry. Both are
    reported, never auto-corrected: a conflict means the layer's edition or
    validity dates are wrong, which is a data problem, not a naming problem.
    """
    key = normalise_name(upstream_name)
    entry = _alias_index().get(key)
    if entry is None:
        raise UnknownStateError(
            f"no registry alias for upstream state name {upstream_name!r} "
            f"(normalised {key!r}); add it to schema/v0/states.json"
        )

    code_conflict = False
    if census_code:
        upstream = str(census_code).strip().lstrip("0") or "0"
        if upstream != BEYOND_LOC_CODE:
            known = entry["codes"].get("census_2011")
            known_norm = (known or "").lstrip("0")
            if known_norm and upstream != known_norm:
                code_conflict = True

    return ResolvedState(
        state_code=entry["state_code"],
        name_en=entry["name_en"],
        date_conflict=not is_valid_on(entry, on_date),
        code_conflict=code_conflict,
        upstream_name=str(upstream_name).strip(),
    )


def resolve_state_code(
    upstream_name: str,
    census_code: str | None = None,
    on_date: date | None = None,
) -> str:
    """Convenience wrapper returning only the canonical code."""
    return resolve_state(upstream_name, census_code, on_date).state_code


def state_attributes(resolved: ResolvedState, census_code: str | None = None) -> dict[str, Any]:
    """Build the official_codes fragment recording how a state was resolved."""
    entry = registry_entry(resolved.state_code)
    attrs: dict[str, Any] = {
        "state_name_en": resolved.name_en,
        "upstream_st_name": resolved.upstream_name,
        "census_2011_state": entry["codes"].get("census_2011"),
        "iso_3166_2": entry["codes"].get("iso_3166_2"),
    }
    if census_code is not None:
        attrs["upstream_st_code"] = str(census_code).strip()
    if resolved.date_conflict:
        attrs["state_date_conflict"] = True
    if resolved.code_conflict:
        attrs["state_code_conflict"] = True
    if str(census_code or "").strip().lstrip("0") == BEYOND_LOC_CODE:
        attrs["beyond_line_of_control"] = True
    return attrs
