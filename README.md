# Entity Verification Evaluator

An independent QA layer for AI-generated entity dossiers (researchers + startups). Verifies whether upstream-pipeline claims are actually true, on-topic, and well-grounded, then either auto-approves a field or routes it to a human reviewer.

Built phase-by-phase from `CLAUDE.md` (the SPEC). 467 tests, two skipped (opt-in live LLM smoke tests).

---

## What it does

Given a dossier (one JSON per entity, plus a bundle manifest), the system:

1. **Parses two layers.** The *claims layer* is the upstream pipeline's self-assessment (relevance/credibility/completeness scores). The *evidence layer* (`detail`) is the harvested facts. Claims are never trusted; evidence is what gets independently re-verified.
2. **Compiles a rubric from the xlsx templates.** Field list, requiredness, format, and objectivity are read from `templates/Expert_Template_2026-04-30.xlsx` and `templates/0_Startup_Template.xlsx`. Field overrides live in `configs/objectivity_*.yaml`.
3. **Flattens the nested dossier onto rubric field names** using `configs/fieldmap_*.yaml`.
4. **Runs format validation + completeness** before anything else (cheap, deterministic). The completeness step compares to the upstream's claimed score and flags drift > 10%.
5. **Verifies objective fields** by fetching from canonical sources (Crossref, OpenAlex, PatentsView, Tavily/Exa search, URL liveness) and comparing claim to evidence using tolerance bands (`exact` / `numeric_pct` / `order_of_magnitude` / `fuzzy_text`). **Fetch failures yield `UNVERIFIED`, never `FALSE`.**
6. **Disambiguates identity + cross-checks for fabricated evidence.** Multiple "Yang Li" candidates? Ambiguous → human. DOI resolves to a different paper than claimed? `NO_MATCH`.
7. **Verifies subjective fields** (`relevance_score`, `credibility_score`, etc.) with a grounded LLM judge — given only the verified evidence, the mid-tier LLM outputs `well_grounded` / `partially_grounded` / `unsupported` plus its own `assessed_score`. Never `TRUE`/`FALSE`.
8. **Persists every prediction + every human correction** to a SQL feedback store. A calibration job computes ECE (expected calibration error) per (entity-type, field-kind) and gates threshold drops — only well-calibrated cells get to auto-approve more.
9. **Writes outputs.** Per-entity JSON, an xlsx filled into the matching template's review columns, and a run summary listing completeness mismatches + auto-approved vs. routed-to-human counts.

Orchestrated as a Temporal workflow (`VerifyEntityWorkflow`) — each per-field check is a retryable activity. `route_to_human` is a durable signal-wait, so a parked field can sit for days until a reviewer's verdict arrives.

---

## Setup

```bash
uv sync --dev
cp .env.example .env  # fill in API keys you actually need
```

Required-for-real-runs env vars (all `EVAL_`-prefixed):

| Variable | Used by | Notes |
|---|---|---|
| `EVAL_GEMINI_API_KEY` | LARGE tier (disambiguation, fabricated-evidence) | needed to construct the LLM registry |
| `EVAL_TAVILY_API_KEY` | search provider | one of tavily / exa / both |
| `EVAL_EXA_API_KEY` | search provider | |
| `EVAL_SERPAPI_API_KEY` | **patent verification (global — USPTO + EPO + WIPO + JPO + CNIPA)** | 250 free searches/month; patent records are cached 30 days |
| `EVAL_PATENTSVIEW_API_KEY` | optional US-only patent fallback | not used by default — SerpAPI Google Patents covers US too |
| `EVAL_CONTACT_EMAIL` | Crossref + OpenAlex polite mode | recommended (else throttled) |
| `EVAL_OLLAMA_BASE_URL` | small + mid tier | defaults to `http://localhost:11434/v1` |
| `EVAL_POSTGRES_DSN` | feedback store | falls back to `sqlite:///feedback.db` in the working dir |
| `EVAL_SMTP_HOST` + `EVAL_SMTP_USER` + `EVAL_SMTP_PASSWORD` + `EVAL_SMTP_TO` | email notifications (run summary, errors, KeyboardInterrupt) | disabled if blank; `EVAL_SMTP_TO` accepts a **comma-separated** list of recipients |
| `EVAL_LOG_DIR` | log output (text + JSON-line) | defaults to `logs/` |

Phase 1 contracts / Phase 3 rubric / Phase 4 normalizer / Phase 5 format engine all run without any external keys.

---

## Run the evaluator

The CLI is `evaluator` (installed as a console script via `pyproject.toml`'s `[project.scripts]`). For each run it:

- Writes per-entity JSON + xlsx reports to `--out-dir` (default `out/`).
- Writes a `_run_summary_<run_id>.json` next to them.
- Writes both a human-readable `.log` and a machine-readable `.jsonl` to `EVAL_LOG_DIR` (default `logs/`).
- Persists every stage to the feedback store (format checks, completeness, objective results, subjective results, escalations, per-entity errors, run summary) — keyed by `run_id`.
- Emails the run summary to every address in `EVAL_SMTP_TO` on completion (unless `--quiet`), AND emails details on any uncaught exception or `KeyboardInterrupt`. Multiple recipients via comma: `EVAL_SMTP_TO=alice@x.com, bob@x.com, ops@x.com`.

```bash
# Smoke test — no network, no LLM. Runs Phases 3, 4, 5 only.
uv run evaluator --bundle data/solvay5-611371b7 --dry-run --limit 3

# Full real run on a whole bundle
uv run evaluator --bundle data/solvay5-611371b7

# Only researchers, only the first 5
uv run evaluator --bundle data/solvay5-611371b7 --entity-type researcher --limit 5

# A single dossier
uv run evaluator --dossier data/solvay5-611371b7/researchers/Richard_D._Braatz.json

# Pin a stable run id (useful for audits / re-running against the same DB row)
uv run evaluator --bundle data/... --run-id daily-2026-06-24

# Equivalent module-style invocation
uv run python -m evaluator --bundle data/...
```

**Flags**

| Flag | What it does |
|---|---|
| `--bundle <dir>` | A bundle dir with `manifest.json` + `researchers/` + `startups/`. |
| `--dossier <file>` | A single dossier JSON. Mutually exclusive with `--bundle`. |
| `--out-dir <dir>` | Where reports + run summary land. Default `out/`. |
| `--entity-type {researcher,startup}` | Filter — verify only one type. |
| `--limit N` | Cap entity count. Great for smoke tests. |
| `--dry-run` | No fetchers, no LLM. Only format + completeness. Free + fast. |
| `--run-id <str>` | Override the autogenerated id (`cli-YYYYMMDD-HHMMSS`). |
| `--quiet` | Skip the success email. Failures still email. |
| `--no-console-log` | Don't echo log lines to stdout. Files still written. |
| `--log-level` | Override `EVAL_LOG_LEVEL` for this run (e.g. `DEBUG`). |

**Exit codes** — `0` clean, `1` initialization failure, `2` one or more entities failed verification, `130` `KeyboardInterrupt`.

**Logs**: the JSON-line file (`logs/evaluator-YYYYMMDD-HHMMSS-<runid>.jsonl`) carries one structured record per event. Each contains `extra=` kwargs from the runner (`entity_name`, `field`, `label`, `confidence`, `tolerance`, etc.) so you can slice with `jq`:

```bash
# All TRUE objective results across all runs
cat logs/*.jsonl | jq 'select(.msg=="objective verified" and .label=="TRUE")'

# Completeness mismatches
cat logs/*.jsonl | jq 'select(.msg=="completeness" and .mismatch==true)'
```

**Database**: `sqlite:///feedback.db` (or `EVAL_POSTGRES_DSN`) has every intermediate stage tagged by `(run_id, kind)`. Queryable via the `intermediate_logs`, `field_results`, and `verification_runs` tables. `kind` is one of: `format_check`, `completeness`, `escalation`, `entity_error`, `run_summary`.

---

## Run the tests

```bash
# Full suite (no network required — fetchers + LLM mocked via httpx.MockTransport / FakeLLMClient)
uv run pytest

# Single file
uv run pytest tests/test_disambiguation.py

# Opt-in live LLM smoke tests (need a running Ollama + a Gemini key)
$env:EVAL_RUN_LIVE_OLLAMA = "1"
$env:EVAL_RUN_LIVE_GEMINI = "1"
uv run pytest tests/test_llm_live.py
```

---

## Programmatic end-to-end recipe

For embedding into your own scripts (the CLI above just wraps this). Production runs should prefer the CLI — it already wires logging + the feedback store + email notifications.

```python
from pathlib import Path
from evaluator.contracts.labels import EntityType
from evaluator.rubric import compile_rubric, load_objectivity_overrides
from evaluator.normalize import flatten, load_field_map
from evaluator.sources import iter_bundle
from evaluator.format import compute_completeness
from evaluator.engines import (
    FetcherSet, list_probes, verify_objective_field, verify_subjective_field,
)
from evaluator.fetchers import (
    CrossrefFetcher, OpenAlexFetcher, SerpApiPatentsFetcher, LivenessChecker,
    build_search_provider,
)
from evaluator.feedback import FeedbackStore, ThresholdTable, decide_escalation
from evaluator.output import render_entity_report, fill_template_xlsx, render_run_summary
from evaluator.llm.registry import build_llm_registry
from evaluator.llm.client import LLMTier
from evaluator.settings import get_settings

ROOT = Path(".")
settings = get_settings()

# 1. Load rubric + fieldmap (once per type)
rubric = compile_rubric(
    template_path=ROOT / "templates/Expert_Template_2026-04-30.xlsx",
    entity_type=EntityType.RESEARCHER,
    overrides=load_objectivity_overrides(ROOT / "configs/objectivity_researcher.yaml"),
)
field_map = load_field_map(
    ROOT / "configs/fieldmap_researcher.yaml", EntityType.RESEARCHER
)

# 2. Wire fetchers + LLM
fetchers = FetcherSet(
    openalex=OpenAlexFetcher(contact_email=settings.contact_email),
    crossref=CrossrefFetcher(contact_email=settings.contact_email),
    serpapi_patents=SerpApiPatentsFetcher(
        api_key=settings.serpapi_api_key.get_secret_value()
    ),  # global patent coverage via Google Patents (US + EP + WO + CN + JP + KR)
    search=build_search_provider(settings),
    liveness=LivenessChecker(),
)
llm_registry = build_llm_registry(settings)
store = FeedbackStore(settings.postgres_dsn or "sqlite:///feedback.db")
thresholds = ThresholdTable()
thresholds.load_from_store(store)

# 3. For each entity in a bundle, flatten -> verify each field -> persist -> emit
reports = []
for entity in iter_bundle(ROOT / "data/solvay5-611371b7"):
    if entity.entity_type is not EntityType.RESEARCHER:
        continue
    flat = flatten(entity, field_map)
    completeness = compute_completeness(
        flat, rubric.entries, claimed=entity.claims.completeness_score
    )
    run_id = store.record_run(
        entity_type=entity.entity_type.value,
        entity_id=entity.entity_id,
        query_id=entity.query_id,
        topic_area=entity.topic_area,
    )

    obj_results = []
    for probe in list_probes(EntityType.RESEARCHER):
        r = verify_objective_field(
            probe=probe,
            claim_value=flat.get(probe.field_name),
            arg_context={
                "name": entity.name,
                "affiliation": flat.get("university_organization_name"),
                "title": flat.get("recent_relevant_paper_1"),
                "year": flat.get("paper_year_1"),
                "website": flat.get("website"),
            },
            fetchers=fetchers,
        )
        obj_results.append(r)
        store.record_objective_result(run_id=run_id, entity_type="researcher", result=r)

    # Subjective (one example — relevance_score against verified objective evidence)
    sub_results = [verify_subjective_field(
        field_name="relevance_score",
        entity_type=EntityType.RESEARCHER,
        entity_name=entity.name,
        claimed_score=flat.get("relevance_score"),
        claimed_rationale=None,
        topic_area=entity.topic_area,
        objective_results=obj_results,
        llm_client=llm_registry.get(LLMTier.MID),
    )]
    for s in sub_results:
        store.record_subjective_result(run_id=run_id, entity_type="researcher", result=s)

    escalations = [
        decide_escalation(entity_type=EntityType.RESEARCHER, result=r, thresholds=thresholds)
        for r in obj_results + sub_results
    ]

    reports.append(render_entity_report(
        entity_type=EntityType.RESEARCHER,
        name=entity.name,
        entity_id=entity.entity_id,
        query_id=entity.query_id,
        topic_area=entity.topic_area,
        objective_results=obj_results,
        subjective_results=sub_results,
        escalations=escalations,
        completeness=completeness,
    ))

    fill_template_xlsx(
        template_path=ROOT / "templates/Expert_Template_2026-04-30.xlsx",
        out_path=ROOT / f"out/{entity.name.replace(' ', '_')}.xlsx",
        entity_type=EntityType.RESEARCHER,
        objective_results={r.field_name: r for r in obj_results},
        subjective_results={r.field_name: r for r in sub_results},
    )

summary = render_run_summary(reports)
print(summary.to_dict())
```

For a fully durable + parallel run, wrap the per-entity loop in `VerifyEntityWorkflow` and start a Temporal worker registering `fetch_and_label_objective_field` + `label_subjective_field` (see `tests/test_workflow_activities.py::test_workflow_end_to_end_objective_only` for the test pattern).

---

## Repo map

```
src/evaluator/
  contracts/   pydantic models + label enums (the contract)
  llm/         LLMClient Protocol + Ollama/Gemini/Fake
  rubric/      compile_rubric — xlsx -> RubricEntry list
  sources/     JSON dossier reader (+ Postgres stub)
  normalize/   nested detail -> flat field-name dict, declarative YAML
  format/      validators (year/url/score-enum/etc.) + completeness
  fetchers/    Crossref / OpenAlex / SerpAPI Google Patents (global) /
               PatentsView (US-only fallback) / Tavily / Exa / liveness
               + tenacity backoff + in-memory cache
  engines/     tolerance comparators, objective engine, subjective engine,
               disambiguation, fabricated-evidence
  feedback/    SQLAlchemy store, thresholds, escalation, ECE calibration,
               gold-set seed from filled xlsx review columns
  workflows/   Temporal workflow + activities (route_to_human via signal)
  output/      JSON report + xlsx writer + run summary
  notify/      SMTP notifier + email templates + reporting_context
  observability/ logging setup (text + JSON-line, both rotating)
  runner.py    end-to-end orchestration (the function the CLI calls)
  cli.py       argparse CLI (installed as `evaluator` console script)

configs/       objectivity + fieldmap YAML (per entity type)
templates/     the source-of-truth xlsx templates (researcher + startup)
data/          sample dossier bundles (manifest.json + researchers/ + startups/)
tests/         467 tests covering every phase
```

The SPEC the system was built from is in [`CLAUDE.md`](./CLAUDE.md). Treat §15 ("Non-negotiables") as hard constraints if you extend this.

---

## Key design rules (kept honest by tests)

- **Fetch first, label second.** No labelling from model memory.
- **Absence is never `FALSE`.** Missing/failed fetches → `UNVERIFIED` + low confidence + route_to_human.
- **Constrained decoding everywhere.** Every label-producing LLM call uses a pydantic schema with `additionalProperties: false`.
- **Counts get tolerance bands.** Citation counts use `numeric_pct` or `order_of_magnitude`; titles use `fuzzy_text`; DOIs/patent numbers/years/domains use `exact`.
- **Calibration gates auto-approval.** Default thresholds route everything to human; only a cell with a low ECE on held-out human labels gets its threshold lowered.
- **Field list comes from the xlsx**, not code. Adding a field is a template + fieldmap edit, not a Python change.
