# Data Pipeline

Every dataset passes through eight stages:

1. **Ingest** — Fetch or register raw files in `sources/<state>/sources.yaml` with SHA-256 checksums and licence metadata.
2. **Georeference** — For scanned maps, record ground-control-point RMSE and digitise to WGS 84 (`EPSG:4326`).
3. **Normalise** — Map attributes to `schema/v0` (`entity`, `boundary_version`, `change_event`), preserving English and local-script names.
4. **Validate** — Run `validation/validate.py` plus spatial checks (validity, non-empty, seat counts, overlap/gap tolerances).
5. **Link lineage** — Connect predecessor and successor `boundary_version` IDs via `change_event` records.
6. **Build crosswalks** — Compute `area_share` (in an equal-area projection) and `population_share` across editions.
7. **Export** — Write master GeoParquet files, plus Shapefile/GeoJSON/PMTiles derivatives.
8. **Publish** — Tag semantic version, publish release notes, and archive immutable inputs.
