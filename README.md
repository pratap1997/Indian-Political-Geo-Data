# India Political Geography Commons (IPGC)

An open, versioned record of India's states, districts, villages, constituencies (PC/AC), and polling places — with legal events, crosswalks, quality grades, and explicit licensing.

## Repository Layout

```text
schema/v0/          PostGIS DDL, table specs, and controlled vocabularies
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

## Quick Start

Run the validation gates:

```bash
python validation/validate.py
```

See [docs/blueprint.md](docs/blueprint.md) for the full architecture and [docs/LICENSING.md](docs/LICENSING.md) for data-licensing rules.
