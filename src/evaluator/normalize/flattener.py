from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from ..contracts.records import NormalizedEntity
from .fieldmap import FieldMap


def _detail_value(entity: NormalizedEntity, key: str) -> Any:
    """Pull `key` from the typed detail. We can't rely on attribute access
    alone because the SPEC declares the field list as permissive — values
    we haven't named land in `model_extra`.
    """

    detail = entity.detail
    # Try declared field first
    if hasattr(detail, key):
        v = getattr(detail, key)
        if v is not None:
            return v
    extra = detail.model_extra or {}
    return extra.get(key)


def _coerce_items(value: Any, delimiter: str | None) -> list[Any]:
    """Turn the raw detail value into a list of items.

    Rules:
      - list -> iterate as-is (preserves dict elements for nested rendering
        upstream, but for the split path we expect scalar items)
      - str + delimiter -> split, trim, drop empties
      - str + no delimiter -> single item
      - anything else -> single item
    """
    if value is None:
        return []
    if isinstance(value, list):
        return [v for v in value if v not in (None, "")]
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return []
        if delimiter:
            parts = [p.strip() for p in s.split(delimiter)]
            return [p for p in parts if p]
        return [s]
    return [value]


def flatten(entity: NormalizedEntity, field_map: FieldMap) -> dict[str, Any]:
    """Apply `field_map` to `entity.detail` and return a flat dict keyed by
    the rubric field names (SPEC §4.3).

    The result includes only fields whose source value is non-None / non-empty;
    absence is intentional — completeness (SPEC §6) computes off this.
    """

    if entity.entity_type is not field_map.entity_type:
        raise ValueError(
            f"flatten: entity_type={entity.entity_type.value} but "
            f"field_map.entity_type={field_map.entity_type.value}"
        )

    flat: dict[str, Any] = {}

    # 1. Scalar
    for sm in field_map.scalar:
        v = _detail_value(entity, sm.detail_key)
        if v is None:
            continue
        if isinstance(v, str) and not v.strip():
            continue
        flat[sm.flat_field] = v

    # 2. Split (string with delimiter, or list of scalars)
    for sp in field_map.split:
        raw = _detail_value(entity, sp.detail_key)
        if raw is None:
            continue

        # Single-target form (no {i}) — pass the raw value through.
        if "{i}" not in sp.pattern:
            if isinstance(raw, str) and not raw.strip():
                continue
            flat[sp.pattern] = raw
            continue

        items = _coerce_items(raw, sp.delimiter)
        for n, item in enumerate(items[: sp.max_items], start=sp.start):
            flat[sp.pattern.format(i=n)] = item

    # 3. Array (list of dicts -> per-attribute flat fields)
    for am in field_map.array:
        raw = _detail_value(entity, am.detail_key)
        if not isinstance(raw, list) or not raw:
            continue

        for n, item in enumerate(raw[: am.max_items], start=am.start):
            # Accept dicts (the production shape) AND BaseModel instances
            # (handy for tests that construct typed sub-records).
            if isinstance(item, BaseModel):
                item_dict: dict | None = item.model_dump()
            elif isinstance(item, dict):
                item_dict = item
            else:
                item_dict = None

            for attr in am.attributes:
                if attr.item_key == "_self":
                    val = item
                elif item_dict is not None:
                    val = item_dict.get(attr.item_key)
                else:
                    val = None
                if val is None:
                    continue
                if isinstance(val, str) and not val.strip():
                    continue
                flat[attr.flat_pattern.format(i=n)] = val

    return flat
