-- India Political Geography Commons (IPGC) — Schema v0 (PostGIS)
-- Coordinates: WGS 84 (EPSG:4326). Area computations must use an equal-area projection.
-- Validity intervals: valid_from is inclusive, valid_to is exclusive (NULL = open-ended).

CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE source (
    source_id       TEXT PRIMARY KEY,
    publisher       TEXT NOT NULL,
    title           TEXT NOT NULL,
    url             TEXT NOT NULL,
    retrieved_at    TIMESTAMPTZ,
    checksum_sha256 TEXT,
    licence         TEXT NOT NULL,
    licence_category TEXT NOT NULL CHECK (
        licence_category IN (
            'open_permissive', 'share_alike_odbl', 'non_commercial',
            'restricted_or_unclear', 'public_domain'
        )
    ),
    redistributable BOOLEAN NOT NULL DEFAULT FALSE,
    notes           TEXT
);

CREATE TABLE entity (
    entity_id       TEXT PRIMARY KEY, -- Permanent, meaningless ID (e.g., ULID/UUID)
    unit_type       TEXT NOT NULL CHECK (
        unit_type IN (
            'state', 'ut', 'district', 'subdistrict', 'block',
            'village', 'town', 'ward', 'pc', 'ac'
        )
    ),
    state_code      TEXT NOT NULL,    -- ISO/LGD state code
    official_codes  JSONB NOT NULL DEFAULT '{}'::jsonb, -- {"lgd": "...", "census_2011": "...", "eci_no": 12}
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE change_event (
    event_id              TEXT PRIMARY KEY,
    event_type            TEXT NOT NULL CHECK (
        event_type IN (
            'reorganisation', 'delimitation', 'split', 'merge',
            'transfer', 'rename', 'redraw', 'draft_delimitation'
        )
    ),
    title                 TEXT NOT NULL,
    legal_order           TEXT NOT NULL,
    order_date            DATE,
    effective_date        DATE NOT NULL,
    census_reference_year INTEGER,
    is_draft              BOOLEAN NOT NULL DEFAULT FALSE,
    source_id             TEXT NOT NULL REFERENCES source(source_id),
    notes                 TEXT
);

CREATE TABLE boundary_version (
    version_id      TEXT PRIMARY KEY,
    entity_id       TEXT NOT NULL REFERENCES entity(entity_id),
    parent_id       TEXT REFERENCES entity(entity_id),
    name_en         TEXT NOT NULL,
    name_local      TEXT,
    aliases         TEXT[] NOT NULL DEFAULT '{}',
    seat_no         INTEGER,          -- For AC/PC
    reservation     TEXT NOT NULL DEFAULT 'NA' CHECK (reservation IN ('GEN', 'SC', 'ST', 'NA')),
    valid_from      DATE NOT NULL,
    valid_to        DATE,             -- Exclusive; NULL means currently valid
    is_draft        BOOLEAN NOT NULL DEFAULT FALSE,
    geometry        geometry(MultiPolygon, 4326) NOT NULL,
    method          TEXT NOT NULL CHECK (
        method IN (
            'official_vector', 'georeferenced_map', 'schedule_dissolve',
            'spatial_estimate', 'unverified'
        )
    ),
    grade           CHAR(1) NOT NULL CHECK (grade IN ('A', 'B', 'C', 'D')),
    source_id       TEXT NOT NULL REFERENCES source(source_id),
    licence         TEXT NOT NULL,
    event_id        TEXT REFERENCES change_event(event_id),
    CHECK (valid_to IS NULL OR valid_from < valid_to),
    CHECK (ST_IsValid(geometry))
);

CREATE INDEX idx_boundary_version_geom ON boundary_version USING GIST (geometry);
CREATE INDEX idx_boundary_version_entity ON boundary_version (entity_id, valid_from, valid_to);

CREATE TABLE lineage (
    lineage_id      TEXT PRIMARY KEY,
    from_version    TEXT NOT NULL REFERENCES boundary_version(version_id),
    to_version      TEXT NOT NULL REFERENCES boundary_version(version_id),
    event_id        TEXT NOT NULL REFERENCES change_event(event_id),
    notes           TEXT
);

CREATE TABLE crosswalk (
    crosswalk_id     TEXT PRIMARY KEY,
    from_version     TEXT NOT NULL REFERENCES boundary_version(version_id),
    to_version       TEXT NOT NULL REFERENCES boundary_version(version_id),
    area_share       DOUBLE PRECISION CHECK (area_share >= 0.0 AND area_share <= 1.0),
    population_share DOUBLE PRECISION CHECK (population_share >= 0.0 AND population_share <= 1.0),
    method           TEXT NOT NULL CHECK (
        method IN ('area_weighted', 'population_weighted', 'schedule_exact', 'hybrid')
    ),
    source_id        TEXT REFERENCES source(source_id)
);

CREATE TABLE polling_station (
    station_id      TEXT PRIMARY KEY,
    ac_version_id   TEXT NOT NULL REFERENCES boundary_version(version_id),
    station_no      TEXT NOT NULL,
    station_name    TEXT NOT NULL,
    point           geometry(Point, 4326) NOT NULL,
    reference_date  DATE NOT NULL,
    method          TEXT NOT NULL,
    grade           CHAR(1) NOT NULL CHECK (grade IN ('A', 'B', 'C', 'D')),
    source_id       TEXT NOT NULL REFERENCES source(source_id),
    CHECK (ST_IsValid(point))
);

CREATE TABLE polling_part (
    part_id         TEXT PRIMARY KEY,
    station_id      TEXT NOT NULL REFERENCES polling_station(station_id),
    part_no         TEXT NOT NULL,
    section_names   TEXT[] NOT NULL DEFAULT '{}',
    reference_date  DATE NOT NULL,
    source_id       TEXT NOT NULL REFERENCES source(source_id)
);

CREATE TABLE quality_report (
    report_id       TEXT PRIMARY KEY,
    version_id      TEXT NOT NULL REFERENCES boundary_version(version_id),
    checked_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    passed          BOOLEAN NOT NULL,
    checks          JSONB NOT NULL,
    reviewer        TEXT
);
