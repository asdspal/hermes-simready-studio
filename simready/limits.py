"""Byte/depth/timeout caps shared by every network consumer (R-082, R-083).

One editable constant per cap; tests import them rather than restating a number.
"""

JSON_MAX_BYTES = 1 * 1024 * 1024  # 1 MiB per remote JSON document
GEOMETRY_MAX_BYTES = 100 * 1024 * 1024  # 100 MB of geometry for one asset
SCENE_GEOMETRY_MAX_BYTES = 300 * 1024 * 1024  # 300 MB for a whole scene
JSON_MAX_DEPTH = 32
JSON_MAX_KEYS = 10_000
FETCH_TIMEOUT_S = 15.0
