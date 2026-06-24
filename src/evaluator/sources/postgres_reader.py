from __future__ import annotations

from collections.abc import Iterator

from ..contracts.records import NormalizedEntity


class PostgresEntityReader:
    """Stub Postgres dossier reader (SPEC §4.1).

    The interface is shaped so callers can pin against it now — once the
    upstream pipeline's table schema lands, the implementation drops in
    behind `fetch_entity` / `iter_entities` without touching anything else.

    Every method raises `NotImplementedError` so a misconfigured caller fails
    loud rather than silently returning empty results.
    """

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @property
    def dsn(self) -> str:
        return self._dsn

    def fetch_entity(self, entity_id: str) -> NormalizedEntity:
        raise NotImplementedError(
            "PostgresEntityReader.fetch_entity is not implemented yet — "
            "upstream pgsql schema TBD (SPEC §4.1). Use the JSON reader."
        )

    def iter_entities(self, query_id: str) -> Iterator[NormalizedEntity]:
        raise NotImplementedError(
            "PostgresEntityReader.iter_entities is not implemented yet — "
            "upstream pgsql schema TBD (SPEC §4.1). Use the JSON reader."
        )
