from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from ..contracts.labels import EntityType


@dataclass(frozen=True)
class ScalarMap:
    """One-shot mapping: `detail.<detail_key>` -> `flat_field`."""

    detail_key: str
    flat_field: str


@dataclass(frozen=True)
class SplitMap:
    """A scalar string (delimited) or a list value -> numbered flat fields.

    If `pattern` contains `{i}` the mapping fans out into
    `pattern.format(i=1..max_items)`. If it lacks `{i}` the whole value is
    written under `pattern` as-is (used for single-target rationales like
    startup `relevance_rationale`).
    """

    detail_key: str
    pattern: str
    max_items: int = 1
    start: int = 1
    delimiter: str | None = ";"


@dataclass(frozen=True)
class ArrayAttribute:
    """One per-item flat field within an `ArrayMap`."""

    item_key: str  # dict key on the array element; "_self" -> the element itself
    flat_pattern: str  # must contain "{i}"


@dataclass(frozen=True)
class ArrayMap:
    """`detail.<detail_key>` is a list of dicts; emit numbered flat fields
    per attribute (e.g. papers[0].title -> recent_relevant_paper_1).
    """

    detail_key: str
    max_items: int
    attributes: tuple[ArrayAttribute, ...]
    start: int = 1


@dataclass(frozen=True)
class FieldMap:
    entity_type: EntityType
    scalar: tuple[ScalarMap, ...] = ()
    split: tuple[SplitMap, ...] = ()
    array: tuple[ArrayMap, ...] = ()


def _list_of_dicts(name: str, raw: object) -> list[dict]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError(f"fieldmap: `{name}` must be a list")
    out: list[dict] = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"fieldmap: `{name}[{i}]` must be a mapping")
        out.append(item)
    return out


def load_field_map(path: str | Path, entity_type: EntityType) -> FieldMap:
    """Load a fieldmap YAML.

    Expected shape:

        scalar:
          <detail_key>: <flat_field>
        split:
          - detail_key: research_topics
            pattern: research_topics_{i}
            max: 10
            delimiter: ";"
        array:
          - detail_key: papers
            max: 4
            attributes:
              title: recent_relevant_paper_{i}
              year: paper_year_{i}
              ...
    """

    p = Path(path)
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"{p}: top-level YAML must be a mapping")

    scalar_raw = raw.get("scalar", {}) or {}
    if not isinstance(scalar_raw, dict):
        raise ValueError(f"{p}: `scalar` must be a mapping")
    scalar = tuple(
        ScalarMap(detail_key=str(k), flat_field=str(v)) for k, v in scalar_raw.items()
    )

    split = tuple(
        SplitMap(
            detail_key=str(d["detail_key"]),
            pattern=str(d["pattern"]),
            max_items=int(d.get("max", 1)),
            start=int(d.get("start", 1)),
            delimiter=d["delimiter"] if "delimiter" in d else ";",
        )
        for d in _list_of_dicts("split", raw.get("split"))
    )

    arrays: list[ArrayMap] = []
    for d in _list_of_dicts("array", raw.get("array")):
        attrs_raw = d.get("attributes") or {}
        if not isinstance(attrs_raw, dict):
            raise ValueError(f"{p}: `array.attributes` must be a mapping")
        attributes = tuple(
            ArrayAttribute(item_key=str(k), flat_pattern=str(v))
            for k, v in attrs_raw.items()
        )
        arrays.append(
            ArrayMap(
                detail_key=str(d["detail_key"]),
                max_items=int(d["max"]),
                attributes=attributes,
                start=int(d.get("start", 1)),
            )
        )

    return FieldMap(
        entity_type=entity_type,
        scalar=scalar,
        split=split,
        array=tuple(arrays),
    )
