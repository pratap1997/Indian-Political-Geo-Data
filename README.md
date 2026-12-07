# India Political Geography Commons (IPGC)

An open, versioned record of India's states, districts, villages, constituencies (PC/AC), and polling places — with legal events, crosswalks, quality grades, and explicit licensing.

## Repository Layout

```text
schema/v0/          PostGIS DDL, table specs, controlled vocabularies, state/UT code registry
sources/<state>/    Source manifests (URL, checksum, licence, redistributability)
events/<state>/     Reorganisation and delimitation events (YAML)
boundaries/<state>/ Layer manifests and expected seat-count gates
pipelines/          8-stage ingest, normalise, lineage, crosswalk, export docs/code
validation/         Automated manifest & spatial validation gates
docs/               Blueprint, licensing policy, and contributor guides
```

## Pilot: Uttar Pradesh & Uttarakhand

Phase 0–3 proves the schema end-to-end on Uttar Pradesh and Uttarakhand:
- **2008 Delimitation:** UP (403 ACs, 80 PCs) and Uttarakhand (70 ACs, 5 PCs)
- **2000 Reorganisation:** UP Reorganisation Act, 2000 (13 districts transferred; 425 -> 403 ACs)
- **1976 Delimitation:** Pre-split UP (425 ACs, 85 PCs)
- **2026+ Delimitation:** Draft-ready schema support

## Identifiers

`state_code` is a canonical code from [`schema/v0/states.json`](schema/v0/states.json) —
never an upstream state name. Upstream inputs spell states inconsistently
("UTTARKHAND", "ORISSA", "Delhi  & NCR", "Arunanchal Pradesh"), so all ingest paths
resolve names through `pipelines/states.py`, which raises rather than guessing. Codes
follow the familiar LGD/vehicle-registration style (`UK` = Uttarakhand), not
ISO 3166-2:IN; the ISO code is carried as an attribute. A validation gate rejects any
`state_code` outside the registry.

## Quick Start

Run the validation gates:

```bash
python validation/validate.py
```

See [docs/blueprint.md](docs/blueprint.md) for the full architecture and [docs/LICENSING.md](docs/LICENSING.md) for data-licensing rules.

[docs/REGISTER.md](docs/REGISTER.md) is where to look first: one sheet per house,
delimitation edition and state, saying what the archive holds of it and, where it
holds nothing, why not. Every reason there names the report it was measured in.
Rebuild it with `python -m pipelines.build_register`.

The atlas in `viewer/` draws it. Its axis runs over delimitation editions, not
only census years: at 2008 the assembly map is complete, at 1976 three states
of thirty-one are drawn and the other twenty-eight are listed with the measured
reason each cannot be. What may be drawn is decided by the register, so no
layer this archive may not redistribute can reach the page. Build its data with
`python -m pipelines.build_viewer_data --epochs --districts` and serve `viewer/`.
