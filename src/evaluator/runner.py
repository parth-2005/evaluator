"""End-to-end orchestration — the function the CLI calls.

Loads rubrics + fieldmaps once, iterates entities from a bundle (or a single
dossier path), and for each entity runs:
  Phase 3 (rubric)  -> already loaded
  Phase 4 (flatten) -> dict[str, Any]
  Phase 5 (format check + completeness)
  Phase 6 (objective probes) — skipped under --dry-run
  Phase 7 (subjective grounded judge on canonical score fields) — skipped under --dry-run
  Phase 8 (escalation decision per result)
  Phase 9 (render JSON report + xlsx output)

Every stage persists to the feedback store. Per-entity exceptions are
caught and logged; the run continues with the next entity so one bad
record doesn't kill the batch.
"""

from __future__ import annotations

import json
import logging
import traceback
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Iterable

from .contracts.labels import EntityType, FormatLabel
from .contracts.records import NormalizedEntity
from .engines import (
    FetcherSet,
    list_probes,
    verify_objective_field,
    verify_subjective_field,
)
from .feedback import (
    FeedbackStore,
    ThresholdTable,
    decide_escalation,
)
from .format import check_format, compute_completeness
from .llm.client import LLMTier
from .normalize import flatten, load_field_map
from .output import EntityReport, RunSummary, fill_template_xlsx, render_entity_report, render_run_summary
from .rubric import compile_rubric, load_objectivity_overrides
from .settings import Settings
from .sources import iter_bundle, load_entity_json

log = logging.getLogger("evaluator.runner")


# Subjective fields we judge per entity. Kept small + canonical — these are
# the score fields the SPEC §3 calls out. Rationale fields feed the grounded
# judge as evidence, not as separate predictions.
_SUBJECTIVE_FIELDS: dict[EntityType, tuple[str, ...]] = {
    EntityType.RESEARCHER: (
        "relevance_score",
        "credibility_score",
        "commercialization_experience_score",
    ),
    EntityType.STARTUP: (
        "relevance_score",
        "credibility_score",
    ),
}


@dataclass(frozen=True)
class RunnerInputs:
    out_dir: Path
    run_id: str
    dry_run: bool = False
    entity_type: EntityType | None = None
    limit: int | None = None
    bundle_dir: Path | None = None
    dossier_path: Path | None = None


@dataclass
class RunnerOutputs:
    run_id: str
    reports: list[EntityReport] = field(default_factory=list)
    summary: RunSummary | None = None
    failed_entities: list[str] = field(default_factory=list)
    skipped_entities: list[str] = field(default_factory=list)
    out_files: list[Path] = field(default_factory=list)


# --- helpers --------------------------------------------------------------


def _build_arg_context(
    entity: NormalizedEntity, flat: dict, field_name: str
) -> dict:
    """Build the per-probe `arg_context` dict.

    The probe table's `args_builder` callbacks expect specific keys (`name`,
    `affiliation`, `title`, `year`, `website`, `patent_number`); we populate
    them by pulling the right flat fields here. Keeps the awkward mapping
    in one place so probes stay declarative.
    """
    ctx: dict = {"name": entity.name}
    if entity.entity_type is EntityType.RESEARCHER:
        ctx["affiliation"] = flat.get("university_organization_name")
    else:
        ctx["affiliation"] = flat.get("geography")

    if field_name in ("h_index", "total_citations"):
        pass  # uses name + affiliation only
    elif field_name in ("recent_relevant_paper_1", "paper_year_1"):
        ctx["title"] = flat.get("recent_relevant_paper_1")
        ctx["year"] = flat.get("paper_year_1")
    elif field_name == "recent_ip__title_1":
        ctx["title"] = flat.get("recent_ip__title_1")
    elif field_name == "website":
        ctx["website"] = flat.get("website")
    elif field_name == "patent_1_title":
        ctx["title"] = flat.get("patent_1_title")
    elif field_name == "patent_1_number":
        ctx["patent_number"] = flat.get("patent_1_number")
    return ctx


def _safe_filename(s: str) -> str:
    return "".join(c if c.isalnum() or c in "._- " else "_" for c in s).strip()


def _iter_entities(inputs: RunnerInputs) -> Iterable[NormalizedEntity]:
    if inputs.bundle_dir is not None:
        yield from iter_bundle(inputs.bundle_dir)
    elif inputs.dossier_path is not None:
        yield load_entity_json(inputs.dossier_path)
    else:
        raise ValueError("RunnerInputs needs either bundle_dir or dossier_path")


# --- per-entity verification ----------------------------------------------


def _verify_entity(
    *,
    entity: NormalizedEntity,
    rubric,
    field_map,
    inputs: RunnerInputs,
    settings: Settings,
    store: FeedbackStore,
    thresholds: ThresholdTable,
    fetchers: FetcherSet | None,
    llm_registry,
    out_files: list[Path],
) -> EntityReport:
    log.info(
        "verifying entity",
        extra={
            "run_id": inputs.run_id,
            "entity_name": entity.name,
            "entity_type": entity.entity_type.value,
            "entity_id": entity.entity_id,
        },
    )
    flat = flatten(entity, field_map)

    # 1. Format check on every required field — cheap, deterministic.
    format_valid = 0
    format_invalid = 0
    for entry in rubric.entries:
        if not entry.required:
            continue
        result = check_format(flat.get(entry.field_name), entry)
        store.record_format_check(
            run_id=inputs.run_id,
            entity_id=entity.entity_id,
            entity_name=entity.name,
            result=result,
        )
        if result.label is FormatLabel.VALID:
            format_valid += 1
        else:
            format_invalid += 1
    log.info(
        "format check complete",
        extra={
            "entity_name": entity.name,
            "valid": format_valid,
            "invalid": format_invalid,
        },
    )

    # 2. Completeness
    completeness = compute_completeness(
        flat, rubric.entries, claimed=entity.claims.completeness_score
    )
    store.record_completeness(
        run_id=inputs.run_id,
        entity_id=entity.entity_id,
        entity_name=entity.name,
        report=completeness,
    )
    log.info(
        "completeness",
        extra={
            "entity_name": entity.name,
            "computed": completeness.computed,
            "claimed": completeness.claimed,
            "mismatch": completeness.mismatch,
            "filled": completeness.required_filled,
            "total": completeness.required_total,
        },
    )

    # 3. Objective probes — skipped in dry-run or when fetchers unavailable
    obj_results = []
    if not inputs.dry_run and fetchers is not None:
        for probe in list_probes(entity.entity_type):
            claim_value = flat.get(probe.field_name)
            if claim_value is None:
                continue  # no claim to verify
            arg_ctx = _build_arg_context(entity, flat, probe.field_name)
            try:
                r = verify_objective_field(
                    probe=probe,
                    claim_value=claim_value,
                    arg_context=arg_ctx,
                    fetchers=fetchers,
                )
            except Exception:
                log.exception(
                    "objective probe failed",
                    extra={"entity_name": entity.name, "field": probe.field_name},
                )
                continue
            obj_results.append(r)
            store.record_objective_result(
                run_id=inputs.run_id,
                entity_type=entity.entity_type.value,
                result=r,
            )
            log.info(
                "objective verified",
                extra={
                    "entity_name": entity.name,
                    "field": probe.field_name,
                    "label": r.label.value,
                    "confidence": r.confidence.value,
                    "tolerance": r.tolerance_used.value,
                },
            )

    # 4. Subjective fields — skipped in dry-run or when no LLM available
    sub_results = []
    if not inputs.dry_run and llm_registry is not None:
        try:
            mid = llm_registry.get(LLMTier.MID)
        except Exception:
            mid = None
        if mid is not None:
            for sub_field in _SUBJECTIVE_FIELDS.get(entity.entity_type, ()):
                claimed_score = flat.get(sub_field)
                if claimed_score is None:
                    continue
                try:
                    r = verify_subjective_field(
                        field_name=sub_field,
                        entity_type=entity.entity_type,
                        entity_name=entity.name,
                        claimed_score=str(claimed_score),
                        claimed_rationale=None,
                        topic_area=entity.topic_area,
                        objective_results=obj_results,
                        llm_client=mid,
                    )
                except Exception:
                    log.exception(
                        "subjective verification failed",
                        extra={"entity_name": entity.name, "field": sub_field},
                    )
                    continue
                sub_results.append(r)
                store.record_subjective_result(
                    run_id=inputs.run_id,
                    entity_type=entity.entity_type.value,
                    result=r,
                )
                log.info(
                    "subjective verified",
                    extra={
                        "entity_name": entity.name,
                        "field": sub_field,
                        "groundedness": r.groundedness.value,
                        "confidence": r.confidence.value,
                    },
                )

    # 5. Escalation decisions on every result
    escalations = []
    for r in [*obj_results, *sub_results]:
        d = decide_escalation(
            entity_type=entity.entity_type, result=r, thresholds=thresholds
        )
        escalations.append(d)
        store.record_escalation(
            run_id=inputs.run_id,
            entity_id=entity.entity_id,
            entity_name=entity.name,
            decision=d,
        )

    # 6. Render + write JSON report + xlsx
    report = render_entity_report(
        entity_type=entity.entity_type,
        name=entity.name,
        entity_id=entity.entity_id,
        query_id=entity.query_id,
        topic_area=entity.topic_area,
        objective_results=obj_results,
        subjective_results=sub_results,
        escalations=escalations,
        completeness=completeness,
    )

    inputs.out_dir.mkdir(parents=True, exist_ok=True)
    safe = _safe_filename(entity.name)
    json_path = inputs.out_dir / f"{safe}.json"
    json_path.write_text(
        json.dumps(report.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    out_files.append(json_path)
    log.info("wrote json report", extra={"path": str(json_path)})

    template_name = (
        "Expert_Template_2026-04-30.xlsx"
        if entity.entity_type is EntityType.RESEARCHER
        else "0_Startup_Template.xlsx"
    )
    template_path = settings.templates_dir / template_name
    if template_path.exists():
        xlsx_path = inputs.out_dir / f"{safe}.xlsx"
        try:
            fill_template_xlsx(
                template_path=template_path,
                out_path=xlsx_path,
                entity_type=entity.entity_type,
                objective_results={r.field_name: r for r in obj_results},
                subjective_results={r.field_name: r for r in sub_results},
            )
            out_files.append(xlsx_path)
            log.info("wrote xlsx report", extra={"path": str(xlsx_path)})
        except Exception:
            log.exception("xlsx write failed", extra={"entity_name": entity.name})

    return report


# --- top-level runner ------------------------------------------------------


def run_evaluation(
    inputs: RunnerInputs,
    *,
    settings: Settings,
    store: FeedbackStore,
    fetchers: FetcherSet | None = None,
    llm_registry=None,
) -> RunnerOutputs:
    """End-to-end pipeline. The CLI calls this from inside a
    `reporting_context` so any uncaught exception is emailed.

    Caller is responsible for constructing `fetchers` and `llm_registry`
    (kept outside the runner so tests can pass fakes / dry-runs can pass
    None).
    """
    log.info(
        "starting evaluation",
        extra={
            "run_id": inputs.run_id,
            "dry_run": inputs.dry_run,
            "bundle_dir": str(inputs.bundle_dir) if inputs.bundle_dir else None,
            "dossier_path": str(inputs.dossier_path) if inputs.dossier_path else None,
            "limit": inputs.limit,
            "entity_type_filter": inputs.entity_type.value if inputs.entity_type else None,
        },
    )

    # Persist a run row for the entire batch.
    store.record_run(
        entity_type="batch",
        entity_id=None,
        query_id=None,
        topic_area=None,
        run_id=inputs.run_id,
    )

    # Load rubrics + fieldmaps for both types (cheap; only what's needed
    # gets touched per entity).
    rubrics = {
        EntityType.RESEARCHER: compile_rubric(
            template_path=settings.templates_dir / "Expert_Template_2026-04-30.xlsx",
            entity_type=EntityType.RESEARCHER,
            overrides=load_objectivity_overrides(
                settings.configs_dir / "objectivity_researcher.yaml"
            ),
        ),
        EntityType.STARTUP: compile_rubric(
            template_path=settings.templates_dir / "0_Startup_Template.xlsx",
            entity_type=EntityType.STARTUP,
            overrides=load_objectivity_overrides(
                settings.configs_dir / "objectivity_startup.yaml"
            ),
        ),
    }
    fieldmaps = {
        EntityType.RESEARCHER: load_field_map(
            settings.configs_dir / "fieldmap_researcher.yaml", EntityType.RESEARCHER
        ),
        EntityType.STARTUP: load_field_map(
            settings.configs_dir / "fieldmap_startup.yaml", EntityType.STARTUP
        ),
    }

    thresholds = ThresholdTable()
    try:
        thresholds.load_from_store(store)
    except Exception:
        log.exception("failed to load thresholds; using defaults")

    outputs = RunnerOutputs(run_id=inputs.run_id)

    processed = 0
    for entity in _iter_entities(inputs):
        if inputs.entity_type is not None and entity.entity_type is not inputs.entity_type:
            outputs.skipped_entities.append(entity.name)
            continue
        if inputs.limit is not None and processed >= inputs.limit:
            outputs.skipped_entities.append(entity.name)
            continue
        processed += 1

        try:
            report = _verify_entity(
                entity=entity,
                rubric=rubrics[entity.entity_type],
                field_map=fieldmaps[entity.entity_type],
                inputs=inputs,
                settings=settings,
                store=store,
                thresholds=thresholds,
                fetchers=fetchers,
                llm_registry=llm_registry,
                out_files=outputs.out_files,
            )
            outputs.reports.append(report)
        except Exception as e:
            tb = traceback.format_exc()
            log.exception(
                "entity verification failed",
                extra={"entity_name": entity.name, "run_id": inputs.run_id},
            )
            outputs.failed_entities.append(entity.name)
            store.record_entity_error(
                run_id=inputs.run_id,
                entity_id=entity.entity_id,
                entity_name=entity.name,
                error=e,
                traceback_str=tb,
            )

    summary = render_run_summary(outputs.reports)
    outputs.summary = summary
    store.record_run_summary(run_id=inputs.run_id, summary_dict=summary.to_dict())

    # Write run summary JSON too — caller-friendly for email attachment / later.
    summary_path = inputs.out_dir / f"_run_summary_{inputs.run_id}.json"
    inputs.out_dir.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(
        json.dumps(summary.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    outputs.out_files.append(summary_path)

    log.info(
        "evaluation complete",
        extra={
            "run_id": inputs.run_id,
            "entities_total": summary.total_entities,
            "auto_approved_total": summary.auto_approved_total,
            "routed_to_human_total": summary.routed_to_human_total,
            "failed_entities": len(outputs.failed_entities),
            "completeness_mismatches": len(summary.completeness_mismatches),
        },
    )
    return outputs
