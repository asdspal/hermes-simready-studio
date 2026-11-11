-- hermes-simready-studio — profile and scene store
-- sha256 of source stage-2 DDL: cada5102b53a775ab47ddf60a42e13caaa3d77c6c3a7a628974425641ea66f17
-- Vendored verbatim from 2_system_design/schema.sql (binding DDL).
PRAGMA foreign_keys = ON;
-- Schema version for forward migrations (SRD §4.6). The plugin refuses to write
-- to a database whose user_version is newer than the code's.
PRAGMA user_version = 1;

-- ---------------------------------------------------------------------------
-- asset_profile — one row per (asset, package revision)
-- ---------------------------------------------------------------------------
-- The key is (asset_id, package_hash), not asset_id: content_hash from the
-- package manifest makes a republished asset a new row rather than a silent
-- overwrite (R-017). Every physics column is nullable because a field the
-- publisher did not author must stay null, never become a default (R-074).
CREATE TABLE IF NOT EXISTS asset_profile (
    asset_id            TEXT    NOT NULL
                                    CHECK (length(asset_id) BETWEEN 1 AND 128
                                       AND asset_id NOT GLOB '*[^A-Za-z0-9_.-]*'),
    package_hash        TEXT    NOT NULL
                                    CHECK (length(package_hash) = 64
                                       AND package_hash NOT GLOB '*[^0-9a-f]*'),
    package_id          TEXT    NOT NULL,
    license             TEXT    NOT NULL,
    mass_kg             REAL    CHECK (mass_kg IS NULL OR mass_kg >= 0),
    mass_measure        TEXT    NOT NULL DEFAULT 'none'
                                    CHECK (mass_measure IN ('ascii_payload','usd_core','none')),
    com_x               REAL,
    com_y               REAL,
    com_z               REAL,
    bbox_x              REAL    CHECK (bbox_x IS NULL OR bbox_x > 0),
    bbox_y              REAL    CHECK (bbox_y IS NULL OR bbox_y > 0),
    bbox_z              REAL    CHECK (bbox_z IS NULL OR bbox_z > 0),
    bbox_min_z          REAL,
    bbox_source         TEXT    NOT NULL DEFAULT 'not_requested'
                                    CHECK (bbox_source IN ('usd_core','not_requested','unavailable')),
    static_friction     REAL    CHECK (static_friction IS NULL
                                   OR (static_friction >= 0 AND static_friction <= 2)),
    dynamic_friction    REAL    CHECK (dynamic_friction IS NULL
                                   OR (dynamic_friction >= 0 AND dynamic_friction <= 2)),
    restitution         REAL    CHECK (restitution IS NULL
                                   OR (restitution >= 0 AND restitution <= 1)),
    density             REAL    CHECK (density IS NULL OR density > 0),
    joint_count         INTEGER NOT NULL DEFAULT 0 CHECK (joint_count >= 0),
    has_grasp           INTEGER NOT NULL DEFAULT 0 CHECK (has_grasp IN (0,1)),
    bytes_fetched       INTEGER NOT NULL DEFAULT 0 CHECK (bytes_fetched >= 0),
    files_fetched       INTEGER NOT NULL DEFAULT 0 CHECK (files_fetched BETWEEN 0 AND 4096),
    fetched_at          TEXT    NOT NULL
                                    CHECK (fetched_at GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T*'),
    -- A row may not claim a usd_core bbox without the numbers it implies (R-015),
    -- and may not claim numbers without the source that produced them.
    CHECK (bbox_source <> 'usd_core'
           OR (bbox_x IS NOT NULL AND bbox_y IS NOT NULL AND bbox_z IS NOT NULL
               AND bbox_min_z IS NOT NULL)),
    PRIMARY KEY (asset_id, package_hash)
);

-- TTL sweep: the first cache access of a session deletes rows older than the
-- 30-day soft TTL's hard cutoff (R-017). Query:
--   DELETE FROM asset_profile WHERE fetched_at < :cutoff;
CREATE INDEX IF NOT EXISTS idx_asset_profile_fetched_at
    ON asset_profile (fetched_at);

-- Mass filter for simready_search (R-021). Partial, because a row with a null
-- mass can never satisfy a mass predicate and should not sit in the index.
-- Query:
--   SELECT asset_id, mass_kg FROM asset_profile
--    WHERE mass_kg BETWEEN :min AND :max ORDER BY mass_kg;
CREATE INDEX IF NOT EXISTS idx_asset_profile_mass
    ON asset_profile (mass_kg) WHERE mass_kg IS NOT NULL;

-- ---------------------------------------------------------------------------
-- scene — one row per compose
-- ---------------------------------------------------------------------------
-- scene_id is "<scene_name>@<sha256 of the canonical request>", so the same
-- request lands on the same primary key and compose can return the stored scene
-- instead of rewriting it (R-037). status carries the only three verdicts the
-- solver may return, and a conflict can never be stored as ok (R-032).
CREATE TABLE IF NOT EXISTS scene (
    scene_id            TEXT    PRIMARY KEY
                                    CHECK (length(scene_id) BETWEEN 3 AND 160
                                       AND scene_id NOT GLOB '*[^A-Za-z0-9_.@-]*'),
    scene_name          TEXT    NOT NULL
                                    CHECK (length(scene_name) BETWEEN 1 AND 64
                                       AND scene_name NOT GLOB '*[^A-Za-z0-9_.-]*'),
    status              TEXT    NOT NULL CHECK (status IN ('ok','conflict','unverified')),
    support_asset_id    TEXT    CHECK (support_asset_id IS NULL
                                       OR support_asset_id NOT GLOB '*[^A-Za-z0-9_.-]*'),
    total_mass_kg       REAL    NOT NULL DEFAULT 0 CHECK (total_mass_kg >= 0),
    payload_verdict     TEXT    NOT NULL DEFAULT 'not_declared'
                                    CHECK (payload_verdict IN ('ok','exceeded','not_declared')),
    request_sha256      TEXT    NOT NULL
                                    CHECK (length(request_sha256) = 64
                                       AND request_sha256 NOT GLOB '*[^0-9a-f]*'),
    usda_path           TEXT    NOT NULL,
    attribution_path    TEXT    NOT NULL,
    created_at          TEXT    NOT NULL
                                    CHECK (created_at GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T*'),
    -- A payload verdict of ok or exceeded requires a declared limit; the solver
    -- has no way to know one without it (R-034).
    CHECK (payload_verdict = 'not_declared' OR support_asset_id IS NOT NULL)
);

-- History head: the route falls back to the store when latest_scene.json is
-- missing or unparseable, and compose reports the previous scene. The index
-- carries scene_id as a tiebreak so the ORDER BY needs no temporary b-tree.
-- Query:
--   SELECT * FROM scene ORDER BY created_at DESC, scene_id DESC LIMIT 1;
CREATE INDEX IF NOT EXISTS idx_scene_created_at
    ON scene (created_at DESC, scene_id DESC);

-- ---------------------------------------------------------------------------
-- scene_placement — one row per placed prim
-- ---------------------------------------------------------------------------
-- The composite foreign key is deliberate: an asset is only meaningful together
-- with the package revision its numbers were measured from (R-017), so a
-- placement can never point at "some" crate row.
CREATE TABLE IF NOT EXISTS scene_placement (
    scene_id            TEXT    NOT NULL,
    prim_name           TEXT    NOT NULL
                                    CHECK (length(prim_name) BETWEEN 1 AND 64
                                       AND prim_name NOT GLOB '*[^A-Za-z0-9_.-]*'),
    asset_id            TEXT    NOT NULL,
    package_hash        TEXT    NOT NULL,
    tx                  REAL    NOT NULL,
    ty                  REAL    NOT NULL,
    tz                  REAL    NOT NULL,
    rot_z               REAL    NOT NULL DEFAULT 0.0
                                    CHECK (rot_z >= -6.2832 AND rot_z <= 6.2832),
    mass_kg             REAL    CHECK (mass_kg IS NULL OR mass_kg >= 0),
    bbox_x              REAL    CHECK (bbox_x IS NULL OR bbox_x > 0),
    bbox_y              REAL    CHECK (bbox_y IS NULL OR bbox_y > 0),
    bbox_z              REAL    CHECK (bbox_z IS NULL OR bbox_z > 0),
    bbox_min_z          REAL,
    com_inside_support  INTEGER CHECK (com_inside_support IN (0,1)),
    PRIMARY KEY (scene_id, prim_name),
    FOREIGN KEY (scene_id) REFERENCES scene (scene_id) ON DELETE CASCADE,
    FOREIGN KEY (asset_id, package_hash)
        REFERENCES asset_profile (asset_id, package_hash) ON DELETE RESTRICT
);

-- No extra index on scene_placement: the primary key covers the only read
-- ("all placements of one scene", ORDER BY prim_name) and the table is bounded
-- by 24 rows per scene (D-10). Adding asset_id without a query would be cargo cult.
