from __future__ import annotations

import pytest

from evaluator.format import FormatValidator, resolve_format_validator


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # YYYY
        ("YYYY", FormatValidator.YEAR_YYYY),
        ("yyyy", FormatValidator.YEAR_YYYY),
        # MM
        ("MM", FormatValidator.MONTH_MM),
        # URL
        ("URL", FormatValidator.URL),
        ("url", FormatValidator.URL),
        ("Full URL", FormatValidator.URL),
        # Score enum (the real templates use the long "Choose one: ..." form)
        (
            "Choose one: LOW, MEDIUM-LOW, MEDIUM, MEDIUM-HIGH, HIGH",
            FormatValidator.SCORE_ENUM,
        ),
        # Patent status — "Choose one: Pending, Published, Granted, Inactive"
        (
            "Choose one: Pending, Published, Granted, Inactive",
            FormatValidator.PATENT_STATUS_ENUM,
        ),
        # ... and the raw "pending, abandoned, granted, withdrawn, ceased, published," form
        (
            "pending, abandoned, granted, withdrawn, ceased, published,",
            FormatValidator.PATENT_STATUS_ENUM,
        ),
        # Funding stage
        ("Select one: Seed, Series A, Series B, etc.", FormatValidator.FUNDING_STAGE_ENUM),
        # Numeric / range
        ("numeric <XX> or range <XX-XX>", FormatValidator.NUMERIC_OR_RANGE),
        ('Integer (may include "~" or "+" to indicate estimates)', FormatValidator.NUMERIC_OR_RANGE),
        ("number (xxx.x)", FormatValidator.NUMERIC_OR_RANGE),
        # Lists
        ("comma separated list", FormatValidator.COMMA_LIST),
        ("Title (if more than one, separate by comma)", FormatValidator.COMMA_LIST),
        (
            "semi-colon separated list -  each item should be a full sentence",
            FormatValidator.SEMICOLON_LIST,
        ),
        # Person name
        ("First Last", FormatValidator.PERSON_NAME),
        # Catch-all non-empty text
        ("Limit to 150 characters", FormatValidator.NON_EMPTY_TEXT),
        ("200 char max", FormatValidator.NON_EMPTY_TEXT),
        ("Organization name (role)", FormatValidator.NON_EMPTY_TEXT),
        ("Paper Title", FormatValidator.NON_EMPTY_TEXT),
        ("Investor Name", FormatValidator.NON_EMPTY_TEXT),
        ("City, State, Country", FormatValidator.NON_EMPTY_TEXT),
        # Unknown — empty / None
        ("", FormatValidator.UNKNOWN),
        (None, FormatValidator.UNKNOWN),
    ],
)
def test_resolve_format_validator(raw, expected) -> None:
    assert resolve_format_validator(raw) is expected


def test_resolver_covers_every_real_template_value_format() -> None:
    """Every value_format string that appears in either real template
    resolves to something other than `UNKNOWN` (other than the literal None
    / blank cases). This is the smoke alarm for a template change adding a
    novel format string we haven't taught the resolver about."""
    from pathlib import Path

    from evaluator.contracts.labels import EntityType
    from evaluator.rubric import compile_rubric

    root = Path(__file__).resolve().parents[1]
    templates = [
        (EntityType.RESEARCHER, root / "templates" / "Expert_Template_2026-04-30.xlsx"),
        (EntityType.STARTUP, root / "templates" / "0_Startup_Template.xlsx"),
    ]
    unresolved: list[str] = []
    for et, xlsx in templates:
        for entry in compile_rubric(template_path=xlsx, entity_type=et).entries:
            vf = entry.value_format
            if not vf:
                continue
            if resolve_format_validator(vf) is FormatValidator.UNKNOWN:
                unresolved.append(vf)
    assert not unresolved, f"unresolved value_format strings: {unresolved}"
