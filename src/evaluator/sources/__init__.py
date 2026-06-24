"""Source adapters — emit `NormalizedEntity` regardless of where the dossier
came from (JSON file bundle, Postgres). The Postgres path is stubbed until
the upstream schema is finalized (SPEC §4.1).
"""

from .json_reader import (
    BundleLoadError,
    iter_bundle,
    load_entity_json,
    load_manifest,
)
from .postgres_reader import PostgresEntityReader

__all__ = [
    "BundleLoadError",
    "PostgresEntityReader",
    "iter_bundle",
    "load_entity_json",
    "load_manifest",
]
