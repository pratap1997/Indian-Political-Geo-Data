# Licensing & Legal Guardrails

- **Code & Schemas:** MIT License (or Apache 2.0).
- **Original Project Data:** CC BY 4.0, only where all upstream inputs permit it.
- **Share-Alike Inputs (ODbL, e.g. DataMeet villages):** Published as separate layers under their own terms; never merged into the CC BY 4.0 core.
- **Non-Commercial or Unclear Inputs (e.g. Susewind 2014 CC BY-NC-SA, unconfirmed Survey of India terms):** Recorded and linked in `sources/<state>/sources.yaml` with `redistributable: false`; never mirrored or merged into open core downloads.
- **National Borders:** Follow Survey of India depictions and adhere to the 2021 geospatial guidelines.
- **No Personal Data:** Elector names, ages, addresses, and photos never enter the repository.

## Acknowledgements owed when this archive quotes a source

Some inputs are not redistributable but may be quoted, and their terms ask for
a named acknowledgement when they are. Those obligations survive into anything
published here that reports their figures — the register, the coverage tables,
the audit reports — even though the geometry itself is never published.

| Source | Owed wherever its figures are quoted |
| --- | --- |
| `eci-gis-ac-pre2008`, and `sukhtankar-patnam-pre2008-ac`/`-pc`, which carry its geometry at one remove | "Election Commission of India Website http://eci.nic.in", and Sandip Sukhtankar and Manasa Patnam |
| `nwic-soi-village-boundaries`, `nwic-soi-district-boundaries` | National Water Informatics Centre and Survey of India |
| `ramseraph-historical-districts` | India State Stories |
| `boundaries-in-pre2008-georeferenced` | Deepesh Gulgulia |

The Election Commission's own policy is the narrowest of these: it asserts
copyright and permits its information to be **quoted** with that
acknowledgement. It does not grant reproduction, which is why the pre-2008
assembly geometry is rebuilt locally and never committed, however widely it
circulates elsewhere. See `docs/open_pre2008_assembly_geometry_audit.json`.
