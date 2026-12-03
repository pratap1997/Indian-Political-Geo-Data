# Data Pipeline

Every dataset passes through eight stages:

1. **Ingest** — Fetch or register raw files in `sources/<state>/sources.yaml` with SHA-256 checksums and licence metadata.
2. **Georeference** — For scanned maps, record ground-control-point RMSE and digitise to WGS 84 (`EPSG:4326`).
3. **Normalise** — Map attributes to `schema/v0` (`entity`, `boundary_version`, `change_event`), preserving English and local-script names. Resolve every upstream state name to a canonical `state_code` through `pipelines/states.py` and `schema/v0/states.json`; never write an upstream name into a code column.
4. **Validate** — Run `validation/validate.py` plus spatial checks (validity, non-empty, seat counts, overlap/gap tolerances).
5. **Link lineage** — Connect predecessor and successor `boundary_version` IDs via `change_event` records.
6. **Build crosswalks** — Compute `area_share` (in an equal-area projection) and `population_share` across editions.
7. **Export** — Write master GeoParquet files, plus Shapefile/GeoJSON/PMTiles derivatives.
8. **Publish** — Tag semantic version, publish release notes, and archive immutable inputs.

## Running

Pipeline modules import each other, so run them as modules from the repository root:

```bash
python -m pipelines.ingest_datameet     # UP & UK pilot layers
python -m pipelines.ingest_national     # all-India AC, PC, district layers
python -m pipelines.build_crosswalk     # equal-area crosswalks
python -m pipelines.export_formats      # Shapefile / GeoJSON exports
python -m pipelines.coverage_report     # regenerate docs/COVERAGE.md
python validation/validate.py           # validation gates
```

`ingest_national` also writes `boundaries/in/state_conflicts.json`, listing rows whose
state resolved to a registry entry that disagrees with the layer's validity date or
upstream code. The coverage dashboard renders it under "Flagged Conflicts".

Geometry repair (`shapely.make_valid`) depends on the installed GEOS build, so repaired
geometries are only byte-reproducible against a pinned GEOS. The layers in this repo were
last built with shapely 2.2.0 / GEOS 3.14.1.

## AC edition handling

The DataMeet AC shapefile stores one feature per polygon *part*. `ingest_national`
dissolves parts per `(state_code, seat_no, name_en)` and routes features with
`AC_NO 0` and a blank name to `in-ac-2008-unassigned` (`unit_type:
unassigned_area`, grade C) rather than dropping them. Per-state seat counts are
then gated against `schema/v0/ac_2008_expected.json`: a layer may fall short of
the legal order, which the coverage dashboard reports as a gap, but it may never
exceed it, hold two rows for one seat, or carry `seat_no 0`.

The pilot ingest (`ingest_datameet`) does not dissolve, because UP and Uttarakhand
have no multi-part seats. The validation gates run against every AC layer, so a
future pilot state that does have them will fail rather than pass silently.

## Polling station register (Form 20)

```bash
python -m pipelines.ingest_form20 <extract.csv> [...]
```

Form 20 is the Returning Officer's final result sheet, tabulated by polling
station serial number. It therefore yields a dated station roster per AC - which
is what `polling_station` and `polling_part` need - but it publishes **no
coordinates**, so stations are registered with a null point, graded C when they
link to an AC boundary and D when they do not. `ingest_polling.py` remains the
path for station points once a point source exists.

Two guards matter here:

- **No personal data.** Every extract's header is checked against the forbidden
  elector-level columns and the ingest refuses the file outright if any appear.
- **No redistribution.** Form 20 licence terms are unconfirmed, so the register is
  written to `data/polling/`, which is gitignored. Only aggregate counts go into
  `docs/polling_inventory.json`, and a validation gate fails if that path stops
  being ignored or if the inventory starts carrying record-level fields.

The extracts are heterogeneous - across 277 files and 27 states the AC number
appears as `ac_no`, `constituency_no`, or embedded in the name as `"010 -
Chotila"` while `ac_no` holds a row index. Column aliases are resolved
explicitly, the number inside the name wins over the bare column, and rows that
cannot be resolved are skipped and counted rather than guessed at.

### Editions: why most rosters cannot be linked

A Form 20 roster names its constituency by *number*, and a number only identifies
a seat within one delimitation edition. `schema/v0/ac_renumbering.json` records
when numbering changed, and `linkable()` refuses a link outside the 2008 window
for that state:

| Case | `link_status` | Effect |
| --- | --- | --- |
| Poll before 19 May 2008 | `pre_2008_edition` | 1976-order numbering; no geometry in this repo |
| Andhra Pradesh from 2014 | `renumbered_2014` | 294 seats became 175 + 119, renumbered |
| Telangana, Ladakh | `renumbered_2014` / `renumbered_2019` | no 2008-edition numbering of their own |
| Jammu and Kashmir from 2022 | `renumbered_2022` | 83 to 90 seats, renumbered |
| Assam from 2023 | `renumbered_2023` | boundaries and numbering redrawn |

An unlinkable station is still registered, with `ac_version_id` null, grade D and
the reason in `link_status`. It is never attached to a seat that merely shares a
number: Gujarat's 2002 and 2007 polls alone account for over 31,000 stations that
would otherwise have been linked to 2008 geometry and answered confidently wrong.
The dates in that file are marked `unverified` and must be confirmed against each
order, because a wrong date here silently mislinks a whole election.

### Resolving a seat when the extract gives only a name

126 extracts carry a constituency name and no usable number. Those rows are
resolved against the AC layer by folded name (reservation suffix and punctuation
dropped), under three restrictions:

- **Only assembly-name fields** are consulted: `ac_name`,
  `assembly_constituency_name`, `constituency_name`, `district_or_constituency`.
  `district_or_pc_name` and `pc_name` are excluded, because matching a
  parliamentary name against the assembly index would invent a link - Haryana's
  Lok Sabha extracts carry `AMBALA(SC)` in that field, and Ambala is also an
  assembly seat.
- **Only inside the 2008 window.** A name can belong to a differently numbered
  seat in another edition, so a pre-2008 roster is never resolved by name.
- **Only when unambiguous.** A name matching two seats in the state is skipped and
  counted, never guessed.

Each extract reports `ac_no_source`, so a reader can tell a number that was
published from one this pipeline inferred. Where a resolved name is also a
parliamentary constituency name in that state, the station carries
`name_also_matches_pc` as a caution.
