"""spatial.json v2 persistence and session binding."""
from psyforge.spatial_io.io import (
    SPATIAL_FILENAME,
    SpatialIOError,
    dump_document,
    hash_session_bytes,
    hash_session_file,
    iter_runs_with_spatial,
    load_document,
    parse_document,
    save_document,
    validate_against_session,
)
from psyforge.spatial_io.models import (
    SpatialAction,
    SpatialBranches,
    SpatialDocument,
    SpatialObject,
    SpatialResult,
    SpatialSnapshot,
    expected_actor_for_tick,
)

__all__ = [
    "SPATIAL_FILENAME",
    "SpatialAction",
    "SpatialBranches",
    "SpatialDocument",
    "SpatialIOError",
    "SpatialObject",
    "SpatialResult",
    "SpatialSnapshot",
    "dump_document",
    "expected_actor_for_tick",
    "hash_session_bytes",
    "hash_session_file",
    "iter_runs_with_spatial",
    "load_document",
    "parse_document",
    "save_document",
    "validate_against_session",
]