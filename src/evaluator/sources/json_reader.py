from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from pathlib import Path

from ..contracts.claims import ClaimsLayer
from ..contracts.labels import EntityType
from ..contracts.records import (
    Manifest,
    NormalizedEntity,
    ResearcherDetail,
    StartupDetail,
)


class BundleLoadError(RuntimeError):
    """Raised when a bundle directory is malformed (missing manifest, etc.)."""


# Keys that come from the claims layer (top-level on the dossier JSON). All
# others under top-level are descriptive duplicates we keep on `raw`.
_CLAIMS_KEYS = (
    "relevance_score",
    "credibility_score",
    "completeness_score",
    "confidence_level",
    "shortlisted",
    "model_relevance",
    "model_credibility",
    "strategic_fit_score",
    "integration_feasibility_score",
    "commercialization_experience_score",
    "criteria_score",
)


def load_manifest(path: str | Path) -> Manifest:
    """Read a bundle's `manifest.json` into a `Manifest`."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return Manifest.model_validate(raw)


def load_entity_json(
    path: str | Path,
    *,
    topic_area: str | None = None,
    client_name: str | None = None,
) -> NormalizedEntity:
    """Read a single dossier JSON file into a `NormalizedEntity`.

    The on-disk shape has a flat top level mirroring the original record,
    a `detail` block holding the evidence layer, and (often) an `entity_json`
    snapshot we don't use. We populate the claims layer from the top level
    and the typed detail from `detail`.

    `topic_area` / `client_name` are usually stamped from the bundle's
    manifest by `iter_bundle`; pass them explicitly when loading a lone file.
    """

    p = Path(path)
    raw = json.loads(p.read_text(encoding="utf-8"))

    if "entity_type" not in raw:
        raise BundleLoadError(f"{p}: missing top-level `entity_type`")
    try:
        entity_type = EntityType(raw["entity_type"])
    except ValueError as e:
        raise BundleLoadError(f"{p}: unknown entity_type={raw['entity_type']!r}") from e

    detail_raw = raw.get("detail") or {}
    # Some upstream claim-shaped fields (`completeness_score`,
    # `confidence_level`) live ONLY under `detail`, not at top level.
    # Top-level wins when both are present; otherwise fall back to detail.
    claims_data: dict = {}
    for k in _CLAIMS_KEYS:
        if k in raw:
            claims_data[k] = raw[k]
        elif k in detail_raw:
            claims_data[k] = detail_raw[k]
    claims = ClaimsLayer.model_validate(claims_data)

    common: dict[str, object] = {
        "entity_type": entity_type,
        "name": raw.get("name")
        or raw.get("researcher_name")
        or raw.get("startup_name")
        or p.stem.replace("_", " "),
        "entity_id": raw.get("id"),
        "query_id": raw.get("query_id"),
        "topic_area": topic_area,
        "client_name": client_name,
        "claims": claims,
        "raw": raw,
    }

    if entity_type is EntityType.RESEARCHER:
        return NormalizedEntity(
            **common,
            researcher_detail=ResearcherDetail.model_validate(detail_raw),
        )
    return NormalizedEntity(
        **common,
        startup_detail=StartupDetail.model_validate(detail_raw),
    )


def iter_bundle(bundle_dir: str | Path) -> Iterator[NormalizedEntity]:
    """Yield every entity declared by a bundle's `manifest.json`.

    Each yielded `NormalizedEntity` carries the manifest's `topic_area` and
    `client_name` so the per-field engines don't have to re-thread them in.

    Missing files declared in the manifest are skipped silently — the
    upstream pipeline occasionally references entries that didn't make it
    into the bundle. The skips are reported via the returned list when the
    caller uses `list(iter_bundle(...))`.
    """

    bd = Path(bundle_dir)
    manifest_path = bd / "manifest.json"
    if not manifest_path.exists():
        raise BundleLoadError(f"{bd}: missing manifest.json")

    manifest = load_manifest(manifest_path)

    for spec in manifest.files:
        rel = spec.get("file")
        if not rel:
            continue
        path = bd / rel
        if not path.exists():
            continue
        yield load_entity_json(
            path,
            topic_area=manifest.topic_area,
            client_name=manifest.client_name,
        )


def iter_bundle_with_diagnostics(
    bundle_dir: str | Path,
) -> tuple[list[NormalizedEntity], list[str]]:
    """Like `iter_bundle` but also returns the list of files that were
    declared in the manifest but missing on disk. Useful in tests."""

    bd = Path(bundle_dir)
    manifest_path = bd / "manifest.json"
    if not manifest_path.exists():
        raise BundleLoadError(f"{bd}: missing manifest.json")

    manifest = load_manifest(manifest_path)
    found: list[NormalizedEntity] = []
    missing: list[str] = []

    for spec in manifest.files:
        rel = spec.get("file")
        if not rel:
            continue
        path = bd / rel
        if not path.exists():
            missing.append(rel)
            continue
        found.append(
            load_entity_json(
                path,
                topic_area=manifest.topic_area,
                client_name=manifest.client_name,
            )
        )

    return found, missing
