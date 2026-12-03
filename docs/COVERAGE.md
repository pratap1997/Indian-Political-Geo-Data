# Coverage & Gap Tracker

Generated from `boundaries/*/manifest.yaml` and `sources/*/sources.yaml`.

## Boundary Layers

| State | Layer ID | Type | Edition | Valid From | Valid To | Expected Count | Status | Source |
| --- | --- | --- | --- | --- | --- | ---: | --- | --- |
| IN | `in-ac-2008` | `ac` | 2008 | 2008-05-19 | present | 4182 | `verified` | `datameet-maps-in-ac-2008` |
| IN | `in-pc-2008` | `pc` | 2008 | 2008-05-19 | present | 543 | `verified` | `datameet-maps-in-pc-2019` |
| IN | `in-district-2001` | `district` | 2001 | 2001-03-01 | 2011-03-01 | 594 | `verified` | `datameet-districts-in-2001` |
| IN | `in-district-2011` | `district` | 2011 | 2011-03-01 | present | 641 | `verified` | `datameet-districts-in-2011` |
| UK | `uk-ac-2008` | `ac` | 2008 | 2008-05-19 | present | 70 | `verified` | `datameet-maps-uk-2008` |
| UK | `uk-pc-2008` | `pc` | 2008 | 2008-05-19 | present | 5 | `verified` | `datameet-maps-uk-2008` |
| UK | `uk-district-2001` | `district` | 2001 | 2001-03-01 | 2011-03-01 | 13 | `verified` | `datameet-districts-uk-2001` |
| UK | `uk-district-2011` | `district` | 2011 | 2011-03-01 | present | 13 | `verified` | `datameet-districts-uk-2011` |
| UP | `up-ac-2008` | `ac` | 2008 | 2008-05-19 | present | 403 | `verified` | `datameet-maps-up-2008` |
| UP | `up-pc-2008` | `pc` | 2008 | 2008-05-19 | present | 80 | `verified` | `datameet-maps-up-2008` |
| UP | `up-district-2001` | `district` | 2001 | 2001-03-01 | 2011-03-01 | 70 | `verified` | `datameet-districts-up-2001` |
| UP | `up-district-2011` | `district` | 2011 | 2011-03-01 | present | 71 | `verified` | `datameet-districts-up-2011` |
| UP | `up-ac-1976-undivided` | `ac` | 1976 | 1976-12-01 | 2000-11-09 | 425 | `missing_geometry` | `boundaries-in-up-1976` |
| UP | `up-ac-2000-post-split` | `ac` | 2000 | 2000-11-09 | 2008-05-19 | 403 | `missing_geometry` | `boundaries-in-up-1976` |

## Source Audit & Gaps

| State | Source ID | Licence | Category | Redistributable | Status | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| IN | `datameet-maps-in-ac-2008` | CC BY 4.0 | `open_permissive` | True | `verified` |  |
| IN | `datameet-maps-in-pc-2019` | CC BY 4.0 | `open_permissive` | True | `verified` |  |
| IN | `datameet-districts-in-2001` | CC BY 4.0 | `open_permissive` | True | `verified` |  |
| IN | `datameet-districts-in-2011` | CC BY 4.0 | `open_permissive` | True | `verified` |  |
| IN | `datameet-villages-odbl-9states` | ODbL-1.0 | `share_alike_odbl` | True | `pending_ingest` | Covers br, ga, gj, ka, kl, mh, or, rj, sk only; publish as separate ODbL layer. |
| UK | `datameet-maps-uk-2008` | CC BY 4.0 | `open_permissive` | True | `pending_audit` | Audit against ECI Delimitation Order 2008 seat count (70 ACs, 5 PCs). |
| UK | `datameet-districts-uk-2001` | CC BY 4.0 | `open_permissive` | True | `verified` |  |
| UK | `datameet-districts-uk-2011` | CC BY 4.0 | `open_permissive` | True | `verified` |  |
| UK | `soi-village-db-uk` | Unconfirmed (SoI portal terms) | `restricted_or_unclear` | False | `pending_licence_review` |  |
| UK | `up-reorg-act-2000` | Government Act (legal reference) | `public_domain` | True | `pending_ingest` | Transfers 13 hill districts from UP to form Uttaranchal (later Uttarakhand); splits UP 425 ACs -> 403 UP + 22 UK (later 70 in interim/2008). |
| UK | `india-geodata-uk-historical-gaps` | Research-only / undocumented ECI archive terms | `non_commercial` | False | `gap_documented` | Almora and Nainital have stats only; Tehri Garhwal and Garhwal remain incomplete. Hardwar 2004 reviewed separately. |
| UP | `datameet-maps-up-2008` | CC BY 4.0 | `open_permissive` | True | `pending_audit` | Audit against ECI Delimitation Order 2008 seat count (403 ACs, 80 PCs). |
| UP | `datameet-villages-up` | ODbL-1.0 | `share_alike_odbl` | True | `gap_not_in_repo` | Audited 2026-12-03 — repo currently covers br, ga, gj, ka, kl, mh, or, rj, sk only; UP is absent. |
| UP | `datameet-districts-up-2001` | CC BY 4.0 | `open_permissive` | True | `verified` |  |
| UP | `datameet-districts-up-2011` | CC BY 4.0 | `open_permissive` | True | `verified` |  |
| UP | `india-geodata-up` | Mixed (per-dataset) | `restricted_or_unclear` | False | `pending_licence_review` | Confirm per-dataset upstream licence before mirroring any geometry. |
| UP | `soi-village-db-up` | Unconfirmed (SoI portal terms) | `restricted_or_unclear` | False | `pending_licence_review` | Primary authoritative source once reuse/redistribution terms are confirmed. |
| UP | `boundaries-in-up-1976` | Unconfirmed | `restricted_or_unclear` | False | `pending_licence_review` | Cross-check 1976 pre-split (425 ACs) and post-2000 split (403 ACs) counts. |
| UP | `susewind-2014-up` | CC BY-NC-SA | `non_commercial` | False | `indexed_only` | Non-commercial share-alike; index and link only, never merge into open core. |
| UP | `eci-delimitation-1976` | Government Order (legal reference) | `public_domain` | True | `pending_ingest` |  |
| UP | `eci-delimitation-2008` | Government Order (legal reference) | `public_domain` | True | `pending_ingest` |  |
| UP | `india-geodata-pc-pre2000` | Research-only upstream (Sukhtankar & Patnam corrected ACs) | `non_commercial` | False | `indexed_only` | Covers 80 UP PCs (1977-1999); pre-2000 hill PCs 1-4 and 85 are missing. Do not merge into CC BY 4.0 core. |

## National State / UT Coverage (from GeoParquet)

| State / UT | AC (2008) | PC (2008) | Dist (2001) | Dist (2011) | DataMeet ODbL Villages |
| --- | ---: | ---: | ---: | ---: | --- |
| ANDAMAN & NICOBAR | 0 | 1 | 0 | 0 | gap |
| ANDAMAN & NICOBAR ISLAND | 0 | 0 | 2 | 3 | gap |
| ANDHRA PRADESH | 296 | 25 | 23 | 23 | gap |
| ARUNACHAL PRADESH | 61 | 2 | 0 | 0 | gap |
| ARUNANCHAL PRADESH | 0 | 0 | 13 | 16 | gap |
| ASSAM | 133 | 14 | 23 | 27 | gap |
| BIHAR | 243 | 40 | 37 | 38 | available (ODbL) |
| CHANDIGARH | 0 | 1 | 1 | 1 | gap |
| CHHATTISGARH | 90 | 11 | 16 | 18 | gap |
| DADARA & NAGAR HAVELLI | 0 | 0 | 1 | 1 | gap |
| DADRA & NAGAR HAVELI | 0 | 1 | 0 | 0 | gap |
| DAMAN & DIU | 0 | 1 | 2 | 2 | gap |
| DELHI | 70 | 7 | 0 | 0 | gap |
| DELHI  & NCR | 0 | 0 | 9 | 0 | gap |
| GOA | 41 | 2 | 2 | 2 | available (ODbL) |
| GUJARAT | 172 | 26 | 25 | 26 | available (ODbL) |
| HARYANA | 90 | 10 | 19 | 21 | gap |
| HIMACHAL PRADESH | 68 | 4 | 12 | 12 | gap |
| JAMMU & KASHMIR | 107 | 6 | 0 | 23 | gap |
| JAMMU AND KASHMIR | 0 | 0 | 15 | 0 | gap |
| JHARKHAND | 95 | 14 | 18 | 24 | gap |
| KARNATAKA | 225 | 28 | 27 | 30 | available (ODbL) |
| KERALA | 141 | 20 | 14 | 14 | available (ODbL) |
| LAKSHADWEEP | 0 | 1 | 1 | 1 | gap |
| MADHYA PRADESH | 226 | 29 | 45 | 50 | gap |
| MAHARASHTRA | 302 | 48 | 35 | 35 | available (ODbL) |
| MANIPUR | 68 | 2 | 9 | 9 | gap |
| MEGHALAYA | 60 | 2 | 7 | 7 | gap |
| MIZORAM | 40 | 1 | 8 | 8 | gap |
| NAGALAND | 60 | 1 | 8 | 11 | gap |
| NCT OF DELHI | 0 | 0 | 0 | 9 | gap |
| ODISHA | 0 | 0 | 0 | 30 | available (ODbL) |
| ORISSA | 147 | 21 | 30 | 0 | available (ODbL) |
| PUDUCHERRY | 30 | 1 | 4 | 4 | gap |
| PUNJAB | 117 | 13 | 17 | 20 | gap |
| RAJASTHAN | 201 | 25 | 32 | 33 | available (ODbL) |
| SIKKIM | 38 | 1 | 4 | 4 | available (ODbL) |
| TAMIL NADU | 234 | 39 | 30 | 32 | gap |
| TELANGANA | 0 | 17 | 0 | 0 | gap |
| TRIPURA | 60 | 2 | 4 | 4 | gap |
| UTTAR PRADESH | 403 | 80 | 70 | 71 | gap |
| UTTARAKHAND | 0 | 5 | 13 | 13 | gap |
| UTTARKHAND | 70 | 0 | 0 | 0 | gap |
| WEST BENGAL | 294 | 42 | 18 | 19 | gap |
