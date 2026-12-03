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
