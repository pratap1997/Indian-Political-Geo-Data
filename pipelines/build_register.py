"""Generate the archive's register: one sheet per house, edition and state.

A sheet is the unit a reader actually wants: "the assembly constituencies of
Bihar under the 1976 order". The register answers, for every sheet the archive
knows to exist, which of two very different things it holds -- the order's
TEXT (seat numbers, names, reservations, extents) and the constituencies'
GEOMETRY -- and where it holds neither, why not, in words taken from a file
that measured it rather than from an author's opinion.

Nothing here is written by hand. Every cell is read from a manifest, a source
register, an order register or a pipeline's own report, and every reason
carries the file it came from so a reader can go and disagree with it.

Writes docs/register.json (what a map page would consume) and
docs/REGISTER.md (the same thing, readable in the repository).
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = ROOT / "schema" / "v0"
DOCS = ROOT / "docs"

# Only the two elected houses are sheets. Districts, villages and unassigned
# area are reference layers, not constituency sheets, and the coverage
# dashboard already reports them.
HOUSES = {"ac": "Legislative Assembly", "pc": "House of the People"}

# A layer's edition string is not always a delimitation epoch. in-ac-pre2008
# is a third-party composite of "whatever was in force immediately before the
# 2008 order", which is the 1976 map as later amended state by state, so it
# belongs on the 1976 sheets carrying that caveat rather than inventing an
# epoch of its own.
EDITION_OF_LAYER_EDITION = {"pre-2008": "1976"}
VINTAGE_CAVEAT = {"pre-2008": "the_vintage_is_not_one_date"}

# Commencement dates, where this archive has them: these are read off the
# layers that carry them, never guessed. An edition with no layer has no date
# here, and the register says so rather than printing a plausible one.
EDITION_ORDER = ["1951", "1953", "1961", "1967", "1976", "2000", "2008", "2022", "2024"]

# Statuses a sheet can take, worst last. The order matters: a sheet's status
# is the best thing it holds.
STATUS_RANK = [
    "nothing",
    "declared_gap",
    "text_only",
    "draft_geometry",
    "restricted_geometry",
    "open_geometry",
]

OPEN_CATEGORIES = {"public_domain", "cc0", "cc_by", "cc_by_sa", "odbl", "government_open"}


# --------------------------------------------------------------------------
# sources
# --------------------------------------------------------------------------
def load_sources() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for path in sorted((ROOT / "sources").glob("*/sources.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for src in data.get("sources", []):
            out[src["source_id"]] = src
    return out


# --------------------------------------------------------------------------
# the text side: order registers
# --------------------------------------------------------------------------
def register_rows(doc: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Return (state_key, row) pairs from either register shape.

    The older registers are a flat `rows` list carrying a state on each row;
    the newer ones are a `register` dict keyed by state. Both are read rather
    than one being normalised away, because the shape records how the order
    itself was organised.
    """
    pairs: list[tuple[str, dict[str, Any]]] = []
    block = doc.get("register")
    if isinstance(block, dict):
        for state_key, rows in block.items():
            for row in rows or []:
                pairs.append((state_key, row))
        return pairs
    for row in doc.get("rows") or []:
        key = row.get("state_code") or row.get("state_name") or "?"
        pairs.append((str(key), row))
    return pairs


def read_text_registers() -> list[dict[str, Any]]:
    """One entry per order register file, with its per-state seat counts."""
    found: list[dict[str, Any]] = []
    for path in sorted(SCHEMA.glob("*_register.json")):
        stem = path.stem  # e.g. ac_1976_order_register
        parts = stem.split("_")
        if len(parts) < 4 or parts[0] not in HOUSES:
            continue
        house, edition, variant = parts[0], parts[1], parts[2]
        doc = json.loads(path.read_text(encoding="utf-8"))
        per_state: dict[str, int] = defaultdict(int)
        for state_key, _row in register_rows(doc):
            per_state[state_key] += 1
        found.append(
            {
                "house": house,
                "edition": edition,
                "variant": variant,
                "file": f"schema/v0/{path.name}",
                "source_id": doc.get("source_id"),
                "grade": doc.get("grade") or doc.get("quality_grade"),
                "coverage_note": doc.get("coverage"),
                "geometry_note": doc.get("geometry"),
                "per_state": dict(per_state),
                "constituencies": sum(per_state.values()),
            }
        )
    return found


# --------------------------------------------------------------------------
# the geometry side: boundary manifests
# --------------------------------------------------------------------------
# Where to find a layer's per-state counts when the layer itself is not on
# disk. These reports are committed, so the register comes out the same in a
# clean checkout as it does on a machine that has built the restricted layers.
# Without this the counts fell back to one lump under the manifest's own state
# code, which quietly turned 27 states' worth of sheets into a single "IN" row
# and made the published register unreproducible -- the archive's own rule,
# broken by the file that is supposed to describe it.
COUNTS_WHEN_THE_LAYER_IS_ABSENT: dict[str, tuple[str, list[str], str, str]] = {
    "in-ac-pre2008": (
        "pre2008_ac_ingest_report.json",
        ["agreement_with_the_2008_register", "per_state"],
        "comparable",
        "",
    ),
    "in-pc-pre2008": ("pre2008_pc_ingest_report.json", ["seats_per_state"], "", ""),
    "in-ac-pre2008-boundariesin": (
        "boundaries_in_georeference_report.json",
        ["per_state"],
        "seats_drawn",
        "",
    ),
    # The derived report carries every state the dissolve TOUCHED, including
    # the sixteen it only used as a check and never wrote. Those must not
    # appear as holdings, so a state is skipped where already_held is true.
    "in-pc-pre2008-derived": (
        "pc_pre2008_derived_report.json",
        ["per_state"],
        "derived",
        "already_held",
    ),
}


def per_state_from_report(layer_id: str) -> dict[str, int] | None:
    spec = COUNTS_WHEN_THE_LAYER_IS_ABSENT.get(layer_id)
    if not spec:
        return None
    name, path, field, skip_if = spec
    report_path = DOCS / name
    if not report_path.exists():
        return None
    block: Any = json.loads(report_path.read_text(encoding="utf-8"))
    for step in path:
        block = (block or {}).get(step)
        if block is None:
            return None
    out: dict[str, int] = {}
    for code, value in block.items():
        if skip_if and isinstance(value, dict) and value.get(skip_if):
            continue
        count = value.get(field) if field else value
        if isinstance(count, int) and count > 0:
            out[code] = count
    return out or None


def layer_state_counts(layer: dict[str, Any], manifest_state: str) -> dict[str, int] | None:
    """Per-state feature counts, read from the layer if it is on disk.

    An untracked layer may legitimately be absent from a fresh clone, and a
    layer whose status is missing_geometry names no file at all, so neither is
    an error: the register reports the count the manifest expects and records
    that nothing was read.
    """
    if not layer.get("file"):
        return None
    path = ROOT / layer["file"]
    if not path.exists():
        return per_state_from_report(layer["layer_id"])
    import pyarrow.parquet as pq

    names = set(pq.read_schema(path).names)
    if "state_code" not in names:
        return {manifest_state: pq.read_metadata(path).num_rows}
    table = pq.read_table(path, columns=["state_code"])
    counts: dict[str, int] = defaultdict(int)
    for code in table["state_code"].to_pylist():
        counts[(code or "UNKNOWN").strip().upper()] += 1
    return dict(counts)


def read_geometry_layers(sources: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    layers: list[dict[str, Any]] = []
    for mpath in sorted((ROOT / "boundaries").glob("*/manifest.yaml")):
        data = yaml.safe_load(mpath.read_text(encoding="utf-8")) or {}
        manifest_state = data.get("state_code", "?")
        for layer in data.get("layers", []):
            if layer.get("unit_type") not in HOUSES:
                continue
            raw_edition = str(layer.get("edition", ""))
            source = sources.get(layer.get("source_id") or "", {})
            counts = layer_state_counts(layer, manifest_state)
            redistributable = bool(source.get("redistributable"))
            category = source.get("licence_category") or ""
            layers.append(
                {
                    "layer_id": layer["layer_id"],
                    "house": layer["unit_type"],
                    "edition": EDITION_OF_LAYER_EDITION.get(raw_edition, raw_edition),
                    "layer_edition": raw_edition,
                    "vintage_caveat": VINTAGE_CAVEAT.get(raw_edition),
                    "file": layer.get("file"),
                    "manifest": str(mpath.relative_to(ROOT)).replace("\\", "/"),
                    "manifest_state": manifest_state,
                    "valid_from": layer.get("valid_from"),
                    "valid_to": layer.get("valid_to"),
                    "status": layer.get("status"),
                    "expected_count": layer.get("expected_count"),
                    "tracked": layer.get("tracked", True),
                    "draft": bool(layer.get("draft")),
                    "rebuild": layer.get("rebuild"),
                    "source_id": layer.get("source_id"),
                    "licence": " ".join(str(source.get("licence", "")).split()),
                    "licence_category": category,
                    "redistributable": redistributable,
                    "per_state": counts,
                    # Deliberately not recorded: whether the count was read
                    # from the parquet or from a committed report is a fact
                    # about the machine that built this file, not about the
                    # archive, and putting it here made the published
                    # register differ between a clean checkout and a working
                    # one. The count itself is the same either way.
                }
            )
    return layers


def layer_status(layer: dict[str, Any]) -> str:
    if layer["status"] == "missing_geometry":
        return "declared_gap"
    if layer["status"] == "indexed_only" or layer.get("draft"):
        # A layer can be restricted AND draft. Reporting only the licence
        # would let a grade-D dissolve sit in the register looking like a
        # solid holding that merely cannot be published.
        return "draft_geometry"
    if layer["redistributable"] and layer["licence_category"] in OPEN_CATEGORIES:
        return "open_geometry"
    if layer["redistributable"]:
        return "open_geometry"
    return "restricted_geometry"


# --------------------------------------------------------------------------
# the reasons, each read from a file that measured something
# --------------------------------------------------------------------------
def load_report(name: str) -> dict[str, Any]:
    path = DOCS / name
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


class Reasons:
    """Why a sheet has no geometry, answered only from measured reports."""

    def __init__(self) -> None:
        self.extent = load_report("extent_resolvability_report.json")
        self.deferred = load_report("deferred_delimitation_evidence.json")
        self.georef = load_report("boundaries_in_georeference_report.json")
        self.ac_pre2008 = load_report("pre2008_ac_ingest_report.json")
        self.pc_pre2008 = load_report("pre2008_pc_ingest_report.json")
        self.pc_derivable = load_report("pc_1976_derivability.json")
        self.georef_refusals = {
            entry.get("state_code"): entry for entry in self.georef.get("skipped", [])
        }
        # Why a seat count under the 1976 order cannot be set beside a
        # post-2000 one. Already established and written down by the
        # crosscheck pipeline; read, not restated.
        from pipelines.crosscheck_boundaries_in import POST_2008_GROUPS

        code_of_slug = {
            slug: code for code, slugs in POST_2008_GROUPS.items() for slug in slugs
        }
        crosscheck = load_report("boundaries_in_crosscheck_report.json")
        not_comparable = (crosscheck.get("pre_2008") or {}).get("not_comparable") or {}
        self.not_comparable: dict[str, str] = {}
        for slug, why in not_comparable.items():
            code = code_of_slug.get(slug)
            if code:
                self.not_comparable[code] = why

    def numbering_not_comparable(self, edition: str, code: str) -> dict[str, Any] | None:
        """The 2000 reorganisations: a 1976 count and a modern one differ by law.

        Bihar's 1976 table numbers undivided Bihar; the layer holds the
        successor state. Printing that difference without this note would read
        as a defect in one of them.
        """
        if edition != "1976":
            return None
        why = self.not_comparable.get(code)
        if not why:
            return None
        return {
            "reason": "a 1976 seat count and a modern one are not comparable here",
            "evidence": " ".join(why.split()),
            "from": "docs/boundaries_in_crosscheck_report.json",
        }

    def micro_unit_wall(self, house: str, edition: str, state_key: str) -> dict[str, Any] | None:
        """How much of this sheet's extent text names units nothing open maps."""
        block = ((self.extent.get("editions") or {}).get(edition) or {}).get(house) or {}
        state = (block.get("states") or {}).get(state_key)
        if not state:
            return None
        verdicts = state.get("verdicts") or {}
        micro = verdicts.get("needs_revenue_micro_units", 0)
        total = state.get("constituencies", 0)
        if not micro or not total:
            return None
        return {
            "reason": "the extent text names units nothing open maps",
            "evidence": (
                f"{micro} of {total} extents in this sheet are defined down to revenue "
                f"micro-units; {state.get('reachable_at_best', 0)} are reachable at best "
                f"from geometry this archive holds"
            ),
            "what_it_would_take": (self.extent.get("what_reachable_would_cost") or {}).get("micro"),
            "from": "docs/extent_resolvability_report.json",
        }

    def parliamentary_not_derivable(
        self, house: str, edition: str, code: str
    ) -> dict[str, Any] | None:
        """Why a 1976 parliamentary sheet cannot be cut from the assembly one.

        A parliamentary seat of this era IS a list of assembly seats, so the
        absence of a parliamentary layer looks like a missing file and is not
        one. Without this, a reader is invited to hunt for a better source
        when the obstacle is that the assembly numbering no longer means what
        the order meant by it.
        """
        if house != "pc" or edition != "1976":
            return None
        state = ((self.pc_derivable.get("states") or {}).get(code))
        if not state or state.get("in_the_geometry_layer"):
            return None
        return {
            "reason": f"it cannot be dissolved from the assembly map: {state['obstacle']}",
            "evidence": (
                f"{state['why']}; {state['parliamentary_seats_fully_derivable']} of "
                f"{state['parliamentary_seats_in_the_order']} parliamentary seats "
                f"here have every component assembly seat verified"
            ),
            "why_a_dissolve_should_have_worked": self.pc_derivable.get(
                "why_a_dissolve_should_work"
            ),
            "from": "docs/pc_1976_derivability.json",
        }

    def deferred_but_not_1976(self, edition: str, code: str) -> dict[str, Any] | None:
        if edition != "1976":
            return None
        note = (self.deferred.get("deferred_but_not_the_1976_map") or {}).get(code)
        if not note:
            return None
        return {
            "reason": "delimitation was deferred here, but the 2008 geometry is not the 1976 map",
            "evidence": " ".join(note.split()),
            "from": "docs/deferred_delimitation_evidence.json",
        }

    def georeference_refused(
        self, house: str, edition: str, code: str
    ) -> dict[str, Any] | None:
        """Only the 1976 ASSEMBLY sheets: the plates are an assembly map.

        An earlier draft attached these refusals to every edition, so
        Gujarat's unfittable outline turned up as a reason the 1961
        constituencies cannot be drawn. Narrowing it to 1976 left the same
        fault one axis over: the refusals were still reaching parliamentary
        sheets, where nobody tried to fit a plate either. The refusal is
        evidence about one instrument, and that instrument draws assembly
        seats.
        """
        if house != "ac" or edition != "1976":
            return None
        entry = self.georef_refusals.get(code)
        if not entry:
            return None
        measured = (
            f"outline overlap {entry['outline_overlap']} against a bar of {entry['bar']}"
            if "outline_overlap" in entry
            else f"median seat radius {entry['median_seat_radius_km']} km against a bar of "
            f"{entry['bar_km']} km"
        )
        return {
            "reason": f"the georeferenced cross-check refused this state: {entry['why']}",
            "evidence": measured,
            "from": "docs/boundaries_in_georeference_report.json",
        }

    def third_party_agreement(self, house: str, edition: str, code: str) -> dict[str, Any] | None:
        """What the third-party pre-2008 layer scores against our own register."""
        if edition != "1976":
            return None
        report = self.ac_pre2008 if house == "ac" else self.pc_pre2008
        block = (report.get("agreement_with_the_1976_register") or {}).get("per_state") or {}
        state = block.get(code)
        if not state:
            return None
        return {
            "agrees_with_our_1976_register": state.get("share"),
            "comparable": state.get("comparable"),
            "agree_on_name_and_number": state.get("agree"),
            "from": (
                "docs/pre2008_ac_ingest_report.json"
                if house == "ac"
                else "docs/pre2008_pc_ingest_report.json"
            ),
        }

    def georeference_agreement(self, house: str, edition: str, code: str) -> dict[str, Any] | None:
        if edition != "1976" or house != "ac":
            return None
        state = (self.georef.get("per_state") or {}).get(code)
        if not state:
            return None
        return {
            "agrees_with_in_ac_pre2008": state.get("agreement_median"),
            "seats_drawn": state.get("seats_drawn"),
            "noise_floor": self.georef.get("the_noise_floor"),
            "from": "docs/boundaries_in_georeference_report.json",
        }


# --------------------------------------------------------------------------
# composing the sheets
# --------------------------------------------------------------------------
def best_status(statuses: list[str]) -> str:
    if not statuses:
        return "nothing"
    return max(statuses, key=STATUS_RANK.index)


def build() -> dict[str, Any]:
    sources = load_sources()
    registers = read_text_registers()
    layers = read_geometry_layers(sources)
    reasons = Reasons()

    # Which states does each (house, edition) touch? The union of what the
    # order register names and what a layer covers. The key is the state as
    # the order itself names it: 1951's polities are not 2008's, and forcing
    # them into today's codes would be a quiet rewrite of the record.
    sheets: dict[tuple[str, str, str], dict[str, Any]] = {}

    def sheet(house: str, edition: str, state_key: str) -> dict[str, Any]:
        key = (house, edition, state_key)
        if key not in sheets:
            sheets[key] = {
                "house": house,
                "house_name": HOUSES[house],
                "edition": edition,
                "state_key": state_key,
                "text": [],
                "geometry": [],
                "why_no_geometry": [],
                "cross_checks": [],
            }
        return sheets[key]

    for reg in registers:
        for state_key, count in reg["per_state"].items():
            entry = sheet(reg["house"], reg["edition"], state_key)
            entry["text"].append(
                {
                    "register": reg["file"],
                    "variant": reg["variant"],
                    "constituencies": count,
                    "grade": reg["grade"],
                    "source_id": reg["source_id"],
                }
            )

    for layer in layers:
        covered = layer["per_state"] or {layer["manifest_state"]: layer["expected_count"]}
        # A layer whose status is missing_geometry holds nothing. Its
        # expected_count is the size of the hole, not a feature count, and
        # reporting it as one would make the gap look like a holding.
        asserts_a_gap = layer["status"] == "missing_geometry"
        for state_key, count in covered.items():
            entry = sheet(layer["house"], layer["edition"], state_key)
            entry["geometry"].append(
                {
                    "layer_id": layer["layer_id"],
                    # The path is here so a consumer -- the atlas page's data
                    # builder is the first -- can find the layer without
                    # re-reading every manifest, and so that what it draws is
                    # exactly what the register says is drawable.
                    "file": layer["file"],
                    "features": None if asserts_a_gap else count,
                    "seats_the_gap_covers": count if asserts_a_gap else None,
                    "status": layer["status"],
                    "sheet_status": layer_status(layer),
                    "licence": layer["licence"],
                    "licence_category": layer["licence_category"],
                    "redistributable": layer["redistributable"],
                    "committed": bool(layer["tracked"]),
                    "rebuild": layer["rebuild"],
                    "valid_from": layer["valid_from"],
                    "valid_to": layer["valid_to"],
                    "vintage_caveat": (
                        None
                        if not layer["vintage_caveat"]
                        else {
                            "layer_edition": layer["layer_edition"],
                            "note": " ".join(
                                str(
                                    (
                                        reasons.ac_pre2008
                                        if layer["house"] == "ac"
                                        else reasons.pc_pre2008
                                    ).get(layer["vintage_caveat"], "")
                                ).split()
                            ),
                        }
                    ),
                    "manifest": layer["manifest"],
                }
            )

    # Which polities does each edition's own order name? A geometry layer
    # keyed to today's states lands on sheets for polities that did not exist
    # when the order was made, and that has to be said on the sheet.
    named_by_the_order: dict[tuple[str, str], set[str]] = defaultdict(set)
    for reg in registers:
        named_by_the_order[(reg["house"], reg["edition"])].update(reg["per_state"])

    # Now the reasons and cross-checks, sheet by sheet.
    for (house, edition, state_key), entry in sheets.items():
        statuses = [g["sheet_status"] for g in entry["geometry"]]
        entry["status"] = best_status(statuses) if statuses else (
            "text_only" if entry["text"] else "nothing"
        )

        for finder in (
            reasons.third_party_agreement(house, edition, state_key),
            reasons.georeference_agreement(house, edition, state_key),
        ):
            if finder:
                entry["cross_checks"].append(finder)

        # Does the geometry hold as many constituencies as the order names?
        # Neither side is authority over the other here: the order register is
        # read off a damaged scan and the layer may be an incomplete source,
        # so this is reported as a difference to be explained, not an error.
        order_states = named_by_the_order.get((house, edition)) or set()
        if order_states and state_key not in order_states and entry["geometry"]:
            entry["polity_is_an_anachronism"] = {
                "reason": "this edition's order names no such state",
                "evidence": (
                    f"{state_key} does not appear in this archive's {edition} {house} "
                    f"register; the geometry on this sheet is keyed to a later state "
                    f"structure and is placed here by edition, not by polity"
                ),
                "from": "schema/v0 order registers",
            }

        text_seats = max((t["constituencies"] for t in entry["text"]), default=None)
        held = [g["features"] for g in entry["geometry"] if isinstance(g["features"], int)]
        if text_seats and held and max(held) != text_seats:
            entry["counts_differ"] = {
                "named_by_the_order": text_seats,
                "held_as_geometry": max(held),
                "delta": max(held) - text_seats,
                "neither_side_is_authority": (
                    "the order register is read off a scan and the layer may be an "
                    "incomplete source; a difference is a question, not a verdict"
                ),
            }

        if entry["status"] in ("open_geometry",):
            continue
        for finder in (
            reasons.micro_unit_wall(house, edition, state_key),
            # Only where the sheet actually lacks geometry. Jammu and
            # Kashmir still cannot be dissolved from the assembly map and is
            # now drawn from its districts instead, so the explanation of an
            # absence would be describing one that is no longer there.
            reasons.parliamentary_not_derivable(house, edition, state_key)
            if not entry["geometry"]
            else None,
            reasons.deferred_but_not_1976(edition, state_key),
            # Only where there is a modern count on the sheet to mis-compare:
            # on a text-only sheet the note would float free of any number.
            reasons.numbering_not_comparable(edition, state_key)
            if entry["geometry"]
            else None,
            reasons.georeference_refused(house, edition, state_key),
        ):
            if finder:
                entry["why_no_geometry"].append(finder)

    ordered = sorted(
        sheets.values(),
        key=lambda s: (
            EDITION_ORDER.index(s["edition"]) if s["edition"] in EDITION_ORDER else 99,
            s["house"],
            s["state_key"],
        ),
    )

    # Registers that were parsed and publish nothing are part of the record.
    # 1953 and the 1951 Order itself are in this state: every table was read,
    # measured and withheld. Dropping them because they have no rows would
    # make the archive look as though it had never been to those editions.
    withheld = [
        {
            "house": reg["house"],
            "edition": reg["edition"],
            "variant": reg["variant"],
            "file": reg["file"],
            "grade": reg["grade"],
            "coverage": reg["coverage_note"],
        }
        for reg in registers
        if reg["constituencies"] == 0
    ]

    tally: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for entry in ordered:
        tally[f"{entry['edition']} {entry['house']}"][entry["status"]] += 1

    return {
        "reference": "The India Political Geography Commons register: every sheet, and what is held of it",
        "generated_by": "pipelines/build_register.py",
        "what_a_sheet_is": (
            "One house, one delimitation edition, one state as that edition's own order names "
            "it. A sheet can hold the order's text, the constituencies' geometry, both or "
            "neither, and these are different kinds of holding: a text register is the law, a "
            "geometry layer is a drawing of it."
        ),
        "why_the_states_are_not_today_s_states": (
            "Each sheet's state is the polity the order names, so 1976 carries GDD for Goa, "
            "Daman and Diu and 1951 carries Ajmer, Coorg and Vindhya Pradesh. Mapping them "
            "onto today's codes would silently rewrite what the order said."
        ),
        "no_reason_is_written_by_hand": (
            "Every entry in why_no_geometry names the report it was read from. If a reason is "
            "wrong, the measurement behind it is wrong, and it can be re-run."
        ),
        "status_meanings": {
            "open_geometry": "geometry held under a licence that lets this archive redistribute it",
            "restricted_geometry": "geometry held by permission; rebuilt locally, never committed",
            "draft_geometry": "geometry fitted out of a picture; a cross-check, not a map",
            "text_only": "the order's text is held; no geometry exists here",
            "declared_gap": "a manifest asserts this sheet and records that its geometry is missing",
            "nothing": "neither text nor geometry",
        },
        "sheets": len(ordered),
        "registers_that_publish_nothing": withheld,
        "by_edition_and_house": {k: dict(v) for k, v in tally.items()},
        "totals": {
            status: sum(1 for s in ordered if s["status"] == status) for status in STATUS_RANK
        },
        "register": ordered,
    }


# --------------------------------------------------------------------------
# the readable page
# --------------------------------------------------------------------------
def cell_text(entry: dict[str, Any]) -> str:
    if not entry["text"]:
        return "-"
    return "<br>".join(
        f"{t['constituencies']} ({t['variant']}, grade {t['grade'] or '?'})" for t in entry["text"]
    )


def cell_geometry(entry: dict[str, Any]) -> str:
    if not entry["geometry"]:
        return "-"
    out = []
    for g in entry["geometry"]:
        if g["sheet_status"] == "declared_gap":
            out.append(f"`{g['layer_id']}` *(gap of {g['seats_the_gap_covers']} seats)*")
            continue
        if g["sheet_status"] == "draft_geometry":
            mark = " *(draft)*"
        elif not g["committed"]:
            mark = " *(rebuilt)*"
        else:
            mark = ""
        out.append(f"`{g['layer_id']}` {g['features']}{mark}")
    return "<br>".join(out)


def cell_why(entry: dict[str, Any]) -> str:
    bits = [f"{w['reason']} - {w['evidence']}" for w in entry["why_no_geometry"]]
    for c in entry["cross_checks"]:
        if "agrees_with_our_1976_register" in c and c["agrees_with_our_1976_register"] is not None:
            bits.append(
                f"third-party layer agrees with our 1976 register on "
                f"{c['agree_on_name_and_number']}/{c['comparable']} seats "
                f"({c['agrees_with_our_1976_register']:.1%})"
            )
        if c.get("agrees_with_in_ac_pre2008") is not None:
            bits.append(
                f"georeferenced cross-check agrees with it at "
                f"{c['agrees_with_in_ac_pre2008']:.3f} IoU"
            )
    anachronism = entry.get("polity_is_an_anachronism")
    if anachronism:
        bits.insert(0, f"{anachronism['reason']} - {anachronism['evidence']}")
    differ = entry.get("counts_differ")
    if differ:
        bits.insert(
            0,
            f"the order names {differ['named_by_the_order']} seats here and the geometry "
            f"holds {differ['held_as_geometry']} ({differ['delta']:+d})",
        )
    return " / ".join(b.replace("|", "-") for b in bits) or ""


def to_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# The Register",
        "",
        f"Generated by `{report['generated_by']}`. Do not edit by hand.",
        "",
        f"**What a sheet is.** {report['what_a_sheet_is']}",
        "",
        f"**Why the states are not today's states.** {report['why_the_states_are_not_today_s_states']}",
        "",
        f"**No reason here is written by hand.** {report['no_reason_is_written_by_hand']}",
        "",
        f"{report['sheets']} sheets.",
        "",
        "| Status | Meaning | Sheets |",
        "| --- | --- | ---: |",
    ]
    for status in reversed(STATUS_RANK):
        lines.append(
            f"| `{status}` | {report['status_meanings'][status]} | "
            f"{report['totals'].get(status, 0)} |"
        )

    by_edition: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for entry in report["register"]:
        by_edition[entry["edition"]].append(entry)
    withheld_by_edition: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for reg in report["registers_that_publish_nothing"]:
        withheld_by_edition[reg["edition"]].append(reg)

    editions = set(by_edition) | set(withheld_by_edition)
    for edition in sorted(editions, key=lambda e: EDITION_ORDER.index(e) if e in EDITION_ORDER else 99):
        entries = by_edition.get(edition, [])
        lines.extend(["", f"## {edition}", ""])
        for reg in withheld_by_edition.get(edition, []):
            coverage = reg["coverage"]
            if isinstance(coverage, dict):
                coverage = " ".join(str(coverage.get("note", "")).split()) or json.dumps(coverage)
            lines.extend(
                [
                    f"**`{reg['file']}` publishes nothing.** "
                    f"{' '.join(str(coverage or '').split())}",
                    "",
                ]
            )
        for house, house_name in HOUSES.items():
            rows = [e for e in entries if e["house"] == house]
            if not rows:
                continue
            counts = defaultdict(int)
            for row in rows:
                counts[row["status"]] += 1
            summary = ", ".join(f"{n} `{s}`" for s, n in sorted(counts.items()))
            noun = "sheet" if len(rows) == 1 else "sheets"
            lines.extend(
                [
                    f"### {house_name} ({house}) - {len(rows)} {noun}: {summary}",
                    "",
                    "| State as the order names it | Status | Order text | Geometry | What is known about the gap |",
                    "| --- | --- | ---: | --- | --- |",
                ]
            )
            for row in sorted(rows, key=lambda r: r["state_key"]):
                status = f"`{row['status']}`"
                differ = row.get("counts_differ")
                # A sheet 20 seats short must not read the same as a complete
                # one, so the shortfall goes in the status cell, not only in
                # the notes a reader may not reach.
                if differ and differ["delta"] < 0 and not row.get("why_no_geometry"):
                    status += f" short {abs(differ['delta'])}"
                lines.append(
                    f"| {row['state_key']} | {status} | {cell_text(row)} | "
                    f"{cell_geometry(row)} | {cell_why(row)} |"
                )
            lines.append("")

    lines.extend(
        [
            "",
            "## Reading a gap",
            "",
            "A `text_only` sheet is not an oversight. The archive holds the order that created "
            "those constituencies and can quote any seat's extent verbatim; what it cannot do "
            "is draw them, because the extent names revenue circles, parganas, firkas and "
            "lekhpal circles that no open dataset maps. That measurement is in "
            "`docs/extent_resolvability_report.json`, and the per-sheet numbers above come "
            "from it.",
            "",
            "A `restricted_geometry` sheet is held but not redistributed. The layer is "
            "gitignored and rebuilt from the author's own file with the command in its "
            "manifest, and its digests are recorded so a rebuild can be checked.",
            "",
            "A `draft_geometry` sheet is a picture fitted back to coordinates. It exists to "
            "disagree with another layer, not to be drawn from.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    report = build()
    (DOCS / "register.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (DOCS / "REGISTER.md").write_text(to_markdown(report), encoding="utf-8")
    print(f"Wrote docs/register.json and docs/REGISTER.md - {report['sheets']} sheets")
    for status in reversed(STATUS_RANK):
        print(f"  {status:22} {report['totals'].get(status, 0)}")


if __name__ == "__main__":
    main()
