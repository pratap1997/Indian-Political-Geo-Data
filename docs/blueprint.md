# India Political Geography Commons: Vision and Blueprint

*3 December 2026*

## Vision

**Every Indian political boundary, for any date, with its source.** The India
Political Geography Commons (IPGC) is an open, versioned record of how India's
states, districts, villages, constituencies and polling places have changed.

Today this record is scattered across portals, gazettes, scanned orders and
community repositories. Files rarely say which date they describe, how they were
made, or whether you may reuse them.

The project should let anyone answer three questions:

1. **What was here on a given date?** The state, district, AC and PC covering a
   village or point.
2. **What changed?** Which units split, merged, moved or were renamed, and under
   which law.
3. **Can I trust and reuse it?** The source, method, accuracy grade and licence
   of every shape.

### Principles

- **Time is part of the data.** No boundary exists without a validity period.
- **Source before shape.** Nothing is published without a recorded document or
  dataset behind it.
- **Honest uncertainty.** Estimates are labelled as estimates, and gaps are shown.
- **Open by licence.** Public access to a file does not by itself permit
  redistribution.
- **Reproducible.** Every release can be rebuilt from archived inputs and code.
- **No personal data.** Elector names and details never enter the project.

## What exists and where we differ

Much of the current geometry is already collected, so the project's value is in
history, lineage and verification.

| Initiative | What it offers | How we use it |
| --- | --- | --- |
| India Geodata | Administrative, village, AC and PC layers in several formats; mixed licences | Input and contribution partner |
| DataMeet | Community constituency and administrative maps; CC BY 4.0 unless stated | Input, to be audited |
| DataMeet villages | Village boundaries for some states; ODbL | Separate share-alike layer |
| Survey of India | Village vector downloads listed for 27 states and UTs | Primary source, once reuse terms are confirmed |
| Boundaries | Pre-2008 assembly maps, published state by state | Cross-check and possible partner; confirm its terms |
| ramSeraph / indian_admin_boundaries | State to village boundaries mapped to LGD codes, AC/PC constituencies, and 1941-2001 historical state/district snapshots plus 1951-2024 district time series; CC0 1.0 | Still the leading input for pre-2008 district lineage. But its AC release was audited on 3 December 2026 and rejected as a gap fill: same upstream Bharatmaps service, identical missing seats, and a State_LGD column with conflicting values per state |
| shijithpk / 2024_maps_supplement | 2024 Lok Sabha seats, plus J&K 2022 and Assam 2023 post-delimitation seats and Sikkim assembly; Unlicense | Fills the editions DataMeet lacks. Georeferenced by hand, author warns borders are off: grade C, never grade A |
| saketlab / bharatviz | Choropleth visualisation tool; state and district geometry with no stated data licence or upstream source | Indexed only. Keys on names with no code column, the failure this project's registry prevents |
| joyboseroy / india-electoral-data-commons | MIT-licensed tooling for booth-level Form 20 analysis: swing, turnout anomaly, NOTA, vote-share distortion, and a Form 20 PDF extractor. Example data is synthetic; a few Delhi PDFs. No geometry at all | Not a data source despite the name. Its `extract_form20_pdf.py` is the interesting part: this project ingests already-extracted CSVs, so a PDF extractor could reach the states and years that were never extracted. MIT, so the code is reusable |

**Our difference:** one identity system across time, a legal event record,
crosswalks between editions, a visible quality grade and a public gap tracker.

**Not goals for version 1:** election analytics, a general-purpose map service,
or official boundary determination. Results can join later through stable IDs.

## Scope and data model

The model separates a unit's identity from its shape at a particular time.

| Layer group | Units | Geometry |
| --- | --- | --- |
| Administrative | State/UT, district, subdistrict, block, village, town, ward | Polygons |
| Electoral | PC, AC, with reservation status | Polygons |
| Polling | Polling stations; roll parts and sections | Points; text, plus labelled estimates |
| Legal | Acts, orders, notifications | Documents linked to changes |

### Core tables

| Table | Holds | Key fields |
| --- | --- | --- |
| `entity` | Logical unit | `entity_id`, `type`, official codes |
| `boundary_version` | Shape for a period | `version_id`, `entity_id`, `name`, `parent_id`, `valid_from`, `valid_to`, `geometry`, `method`, `grade`, `source_id` |
| `change_event` | Split, merge, transfer, rename, redraw | `event_id`, `type`, `order_date`, `effective_date`, `source_id` |
| `lineage` | Predecessor to successor | `from_version`, `to_version`, `event_id` |
| `crosswalk` | Overlap between editions or layers | `from_version`, `to_version`, `area_share`, `population_share`, `method` |
| `source` | Provenance | `publisher`, `url`, `retrieved_at`, `checksum`, `licence` |
| `polling_station` | Station for an election or roll date | `station_no`, AC version, point, `reference_date` |
| `polling_part` | Roll part and its sections | `part_no`, `station_id`, section names |
| `quality_report` | Validation result | `version_id`, checks, reviewer |

### Rules that prevent later rework

- IDs are permanent and carry no meaning that could change. Official codes (LGD,
  Census, ECI) are stored as attributes.
- A constituency under a new delimitation order is a **new entity**, even if it
  keeps a name or number. Lineage links the two.
- `valid_from` is inclusive and `valid_to` exclusive. Order date, effective date
  and census reference year are stored separately.
- Names are stored in English and local scripts, with historical spellings as
  aliases.
- Administrative and electoral hierarchies stay separate. Crosswalks connect them.

### Timeline to cover

- **Constituency orders** (verify each against the ECI archive): 1951, 1953–55,
  1956, 1961, 1964, 1967, 1976, 2008, J&K 2022, Assam 2023, plus state-specific
  exercises.
- **State reorganisations**, from 1956 onwards, including 1960, 1966, 2000, 2014
  and 2019.
- **Next edition:** Parliament passed the delimitation package on 3 December 2026.
  New boundaries still have to be drawn, so the model must accept draft and final
  editions.

## Final architecture

The architecture is **static-first**: no always-on database or server is needed
until an API is justified.

```text
sources (portals, gazettes, scans, community repos)
    |
    v
archived inputs (content-addressed, checksummed)  <-- sources/<state>/sources.yaml
    |
    v
pipelines (ingest -> georeference -> normalise -> lineage -> crosswalk -> export)
    |
    +--> PostGIS (rebuilt on demand, for spatial checks only)
    |
    v
GeoParquet master layers (boundaries/<state>/)
    |
    +--> Shapefile / GeoJSON exports (data/exports/)
    +--> PMTiles on object storage (web explorer)
    +--> coverage dashboard (docs/COVERAGE.md)
```

### Decisions

| Choice | Decision | Reason |
| --- | --- | --- |
| Source of truth | Git plus content-addressed files | Changes can be reviewed, reverted and forked |
| PostGIS | Rebuilt during processing | Strong spatial checks without hosting cost |
| Master format | GeoParquet | Compact and typed; Shapefile is export only |
| Coordinates | Store in WGS 84 (EPSG:4326); compute areas in an equal-area projection | Avoids distorted area shares |
| Web delivery | PMTiles on object storage | Map tiles without a tile server |

### Repository layout

```text
ipgc/
  schema/            table definitions, controlled vocabularies
  sources/<state>/   one manifest per source (URL, checksum, licence)
  events/<state>/    reorganisation and delimitation events (YAML)
  boundaries/        manifests pointing to geometry files
  pipelines/         ingest, georeference, normalise, build, export
  validation/        automated checks and expected counts
  web/               explorer and download site
  docs/              methods, grades, contribution guide
```

## Data pipeline

Every dataset takes the same eight stages, whether it arrives as a shapefile or a
scanned map.

```text
1 acquire    download and checksum the input; record publisher, URL, retrieved_at
2 archive    store immutably; never edit an input in place
3 extract    import vector, or georeference and digitise a scan
4 normalise  names, reservation flags, official codes, CRS, geometry repair
5 date       attach valid_from / valid_to and the governing event
6 link       lineage to predecessor versions; crosswalks between editions
7 validate   geometry, counts, parents, overlaps, provenance, licence
8 publish    GeoParquet master, exports, tiles, coverage dashboard
```

### Extraction route by input

| Input | Method | Typical grade |
| --- | --- | --- |
| Official vector file | Import and check | A |
| Official map scan | Georeference, record control-point error, digitise | B |
| Legal schedule listing villages or areas | Dissolve matching units from the right period | B or C |
| Station points or secondary geometry | Spatial estimate, labelled as derived | C |
| Unclear origin or period | Hold for verification | D |

### Validation gates

- No invalid or empty geometries.
- Seat counts match the legal order; for Uttar Pradesh under 2008, 403 ACs and
  80 PCs.
- Every unit has a parent valid for the same period.
- Overlaps and gaps above a set tolerance are fixed or documented.
- Every record has a source, licence, validity period and grade.

### Confirming a source is independent

A second dataset is only a cross-check if it does not share the first one's
upstream. Both DataMeet's AC shapefile and ramSeraph's CC0 LGD assembly release
draw on the same government service (`BharatMapService/AC_PC/MapServer`), so their
gaps are identical and neither verifies the other. Before accepting a source as a
fill or a check, compare the actual missing keys, not the row counts: identical
gaps mean a shared upstream.

### Reconstruction caution

Using present village shapes to rebuild an old seat is only valid after tracing
village changes in between. Where an order splits a village or city ward, record
the split and its uncertainty.

## Contribution and release workflow

Contributors never edit a published release; they propose a change that is
checked and reviewed.

```text
contributor finds a source or error
    -> opens a proposal (source manifest, event, or geometry + method notes)
    -> automated validation gates run in CI
    -> state reviewer checks names, boundaries and legal references
    -> maintainer merges and tags a release
    -> old releases stay downloadable
```

| Role | Responsibility |
| --- | --- |
| Contributor | Finds sources, digitises, reports errors |
| State reviewer | Checks local names, boundaries and legal references |
| Maintainer | Owns schema, pipeline, licences and releases |

**Releases:** use semantic versions (major for schema breaks, minor for new
coverage, patch for corrections). Aim for monthly releases once the pilot is
stable. Old releases stay downloadable so research can be reproduced.

**Disputes:** when sources disagree, keep both records, mark one preferred and
state why.

## Quality, licensing and legal

Trust comes from a visible grade and a clear licence on every dataset.

| Grade | Meaning |
| --- | --- |
| A | Authoritative digital geometry with a documented reference date |
| B | Reconstructed from official maps or schedules and independently checked |
| C | Derived or approximate |
| D | Unverified; excluded from the default download |

A grade applies per record, not per layer. `in-ac-2008` is graded B but carries an
`edition_warning` on five Madhya Pradesh rows whose geometry is known to be too
large; `in-ac-2008-unassigned` is graded C, and two of its features are annotated
as envelopes holding 20 Gujarat seats whose attributes were lost upstream. A layer
that is mostly sound can still be wrong in a named place, and saying where is more
useful than a single grade.

A grade describes provenance and checking, not legal authority. No file from the
project is an official boundary determination.

### Licensing

- **Code:** MIT or Apache 2.0.
- **Original project data:** CC BY 4.0, only where all inputs permit it.
- **Share-alike inputs (ODbL):** publish as separate layers under their own terms.
- **Non-commercial or unclear inputs:** record and link them, but do not
  redistribute.
- **Survey of India:** the download page lists files, but no reuse terms were
  seen on it. Confirm them before mirroring.

See [LICENSING.md](LICENSING.md) for the enforced policy.

### Legal guardrails

- Follow official depiction of India's external boundaries and review the
  geospatial guidelines before launch.
- Publish station locations and part-level descriptions only. Never store elector
  names, ages, addresses or photos.
- Show draft delimitation maps as drafts, never as current boundaries.
- Get legal advice on licensing before the first public release.

## Roadmap, risks and next steps

Prove the whole system on Uttar Pradesh and Uttarakhand before going national;
the pair tests delimitation and a state split together.

Durations are planning estimates for a small part-time team and should be revised
after phase 0.

| Phase | Estimate | Deliverable | Exit test |
| --- | --- | --- | --- |
| 0 Audit and schema | 3 weeks | Source register, licence review, schema v0 | Every pilot layer has a known source or a logged gap |
| 1 Current pilot | 5 weeks | Districts, villages, 2008 AC and PC | Validation gates pass; first release |
| 2 Historical pilot | 8 weeks | 1976 AC and PC, 2000 split, crosswalks | A village can be traced across both |
| 3 Polling pilot | 6 weeks | Station points and part descriptions for one roll date | Matched to ACs; unmatched stations listed - **met for Kerala 2021 and Gujarat 2022, without points** |
| 4 National current | After pilot | AC, PC and districts for all states and UTs | Public coverage dashboard |
| 5 History and API | Ongoing | Earlier editions, contributor network, API | Date queries work for covered states |

### Main risks

| Risk | Response |
| --- | --- |
| Source terms forbid redistribution | Licence review in phase 0; link instead of copy |
| Old maps are missing or unreadable | Show the gap; use schedule-based reconstruction with a lower grade |
| Booth history is unavailable | Start collecting dated snapshots now |
| One-person bottleneck | Written methods, automated checks, state reviewers |
| Hosting and effort outrun funding | Stay static-first; seek university and civic-tech partners |

### Success measures

- Share of units per edition at grade A or B.
- Share of records with complete source and licence (target 100%).
- External contributors, reuse and corrections resolved.

### Next steps

- [x] Confirm the project name, licence approach and pilot
- [x] Create the repository with the layout above
- [x] Build the source register for Uttar Pradesh and Uttarakhand
- [x] Normalise `state_code` to a state/UT code registry across all layers
- [ ] Confirm LGD and ECI state codes from a verified register (nulls in `schema/v0/states.json`)
- [x] Resolve the AC/PC edition problem: multi-part seats dissolved (4,095 seats from 4,148 constituency features), 34 non-constituency areas split into their own layer, PC state attribution dated, and counts gated against the 2008 order
- [x] Diagnose the 24 missing AC seats: Gujarat 20 are Ahmedabad and Surat city seats whose territory is present but unattributed; Madhya Pradesh 4 are Indore city seats whose territory is absorbed into neighbouring polygons
- [ ] Split the Ahmedabad (368 km2, 12 seats) and Surat (346 km2, 8 seats) envelopes using the 2008 order's ward-level schedule
- [ ] Correct the five Indore-area MP polygons, which currently return the wrong constituency for the four absent inner-city seats
- [ ] Audit ramSeraph/indian_facilities for the polling pilot, checking first that it carries no elector-level personal data
- [ ] Compare joyboseroy/india-electoral-data-commons' `extract_form20_pdf.py` with this project's ingest before writing a PDF extractor. It is MIT, so it can be reused rather than reimplemented; it would reach Uttar Pradesh's raw .xls years and the states whose PDFs were never extracted
- [x] Build the polling station and part register from Form 20 extracts: Kerala 2021 (39,600 stations, all 140 ACs, none unlinked) and Gujarat 2022 (50,976 stations, 182 ACs, 4,467 unlinked)
- [x] Register Uttar Pradesh's booths: 311,348 stations across all 403 ACs, 2014-2024, identified by locality name
- [ ] Find a station geometry source, so the register stops being geometry-free. Three leads, all blocked on licence rather than availability:
  - `rudkin-psleci-2017` claims 905,421 stations with latitude and longitude, scraped from the ECI's own psleci.nic.in in April 2017. National scale, but no licence, undocumented method and a 2017 vintage
  - `eci-psleci-portal`, the ECI portal itself, which would supersede any mirror. Recorded but not yet visited
  - KSRSAC's KGIS for Karnataka, which yields station catchment polygons; no download, no licence, a 403 on its REST directory and an elector-style name lookup. `vonter-india-polling-stations` is a July 2022 scrape of it, verified clean of elector data but equally unlicensed
- [ ] Villages remain a complete gap. DataMeet covers 8 states under ODbL (Rajasthan present in the repo but unlisted on the project page), census 2001 vintage, joinable on `CEN_2001` with a 2001-to-2011 code crosswalk and no LGD codes. Neither pilot state is covered
- [ ] Decide whether polling station CATCHMENT POLYGONS are a layer this schema should carry; `polling_station` currently models a point. Karnataka's are verified to exist as clean, elector-free polygons carrying station number, station name and AC link together - the one blocker is that neither the mirror nor KSRSAC states a licence
- [x] Extend the register across the corpus: 313 extracts, 3.05 million stations, 23 states, 2002-2026, no failures
- [ ] Recover the 239,364 rows still skipped: 172,302 name-only rows outside the 2008 window, 67,062 with no usable constituency field, and 137 extracts yielding nothing
- [ ] Confirm the renumbering dates in schema/v0/ac_renumbering.json against each order; a wrong date silently mislinks a whole election
- [ ] Replace the share-alike attribute tables with the ECI order, so reservation and PC assignment can enter the open core
- [ ] Ingest the ECI 2008 order itself, so `schema/v0/ac_2008_expected.json` stops being `unverified`
- [ ] Add the J&K 2022 and Assam 2023 AC/PC editions
- [ ] Ask India Geodata, Boundaries and ramSeraph about collaboration
