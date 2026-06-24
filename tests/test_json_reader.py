from __future__ import annotations

import json
from pathlib import Path

import pytest

from evaluator.contracts.labels import EntityType
from evaluator.contracts.records import ResearcherDetail, StartupDetail
from evaluator.sources import (
    BundleLoadError,
    iter_bundle,
    load_entity_json,
    load_manifest,
)
from evaluator.sources.json_reader import iter_bundle_with_diagnostics
from evaluator.sources.postgres_reader import PostgresEntityReader

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "data" / "solvay5-611371b7"
BRAATZ = BUNDLE / "researchers" / "Richard_D._Braatz.json"
RECURRENT = BUNDLE / "startups" / "Recurrent.json"


def test_load_manifest_real() -> None:
    m = load_manifest(BUNDLE / "manifest.json")
    assert m.query_id == "611371b7-d10b-4026-82ce-51b00465765b"
    assert "Second life EV battery" in m.topic_area
    assert m.client_name == "Sumitomo Electric Industries"
    assert len(m.files) == 18


def test_load_researcher_dossier() -> None:
    e = load_entity_json(BRAATZ, topic_area="t", client_name="c")
    assert e.entity_type is EntityType.RESEARCHER
    assert e.name == "Richard D. Braatz"
    assert e.query_id and e.query_id.startswith("611371b7")
    assert e.topic_area == "t"
    assert e.client_name == "c"
    # Claims layer pulled from top-level fields, never trusted as truth.
    assert e.claims.relevance_score == "Medium-High"
    assert e.claims.credibility_score == "High"
    # Detail is the evidence layer.
    d = e.detail
    assert isinstance(d, ResearcherDetail)
    assert d.researcher_name == "Richard D. Braatz"
    assert d.h_index is not None
    assert isinstance(d.papers, list) and len(d.papers) > 0
    # Papers come through as raw dicts (the field list is meant to come from
    # the xlsx, not from a strict sub-model).
    assert d.papers[0]["title"]


def test_load_startup_dossier() -> None:
    e = load_entity_json(RECURRENT)
    assert e.entity_type is EntityType.STARTUP
    # Top-level `name` is the canonical short name from upstream.
    assert e.name == "Recurrent"
    d = e.detail
    assert isinstance(d, StartupDetail)
    # `detail.startup_name` may include parenthetical legal-entity disambiguation
    # — that's an embedded claim to be verified later.
    assert d.startup_name is not None and d.startup_name.startswith("Recurrent")
    assert isinstance(d.founders, list) and d.founders
    assert isinstance(d.investors, list) and d.investors
    # Real data: investors come as list[str].
    assert isinstance(d.investors[0], str)


def test_iter_bundle_real() -> None:
    entities = list(iter_bundle(BUNDLE))
    # The bundle declares 18 files; all are present.
    assert len(entities) == 18
    types = {e.entity_type for e in entities}
    assert types == {EntityType.RESEARCHER, EntityType.STARTUP}
    # Topic area / client_name stamped from manifest on every entity.
    topics = {e.topic_area for e in entities}
    clients = {e.client_name for e in entities}
    assert topics == {"Second life EV battery startups in the US"}
    assert clients == {"Sumitomo Electric Industries"}


def test_iter_bundle_with_diagnostics_all_present() -> None:
    found, missing = iter_bundle_with_diagnostics(BUNDLE)
    assert len(found) == 18
    assert missing == []


def test_iter_bundle_missing_manifest(tmp_path: Path) -> None:
    with pytest.raises(BundleLoadError):
        list(iter_bundle(tmp_path))


def test_iter_bundle_skips_missing_files(tmp_path: Path) -> None:
    # Manifest references files that don't exist on disk.
    manifest = {
        "query_id": "q",
        "topic_area": "t",
        "files": [
            {"file": "researchers/missing.json", "name": "missing", "type": "researcher"}
        ],
    }
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    found, missing = iter_bundle_with_diagnostics(tmp_path)
    assert found == []
    assert missing == ["researchers/missing.json"]


def test_unknown_entity_type_raises(tmp_path: Path) -> None:
    p = tmp_path / "x.json"
    p.write_text(json.dumps({"entity_type": "alien", "name": "x"}), encoding="utf-8")
    with pytest.raises(BundleLoadError):
        load_entity_json(p)


def test_missing_entity_type_raises(tmp_path: Path) -> None:
    p = tmp_path / "x.json"
    p.write_text(json.dumps({"name": "x"}), encoding="utf-8")
    with pytest.raises(BundleLoadError):
        load_entity_json(p)


def test_postgres_reader_stub_raises() -> None:
    r = PostgresEntityReader("postgresql://nowhere")
    assert r.dsn.startswith("postgresql://")
    with pytest.raises(NotImplementedError):
        r.fetch_entity("anything")
    with pytest.raises(NotImplementedError):
        list(r.iter_entities("q"))
