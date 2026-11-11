# Reproducible model runs implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Create immutable conversation experiments, execute bounded attempts in a separate worker, review matched outputs blindly, and round-trip portable records.

**Architecture:** Extend the local SQLite workspace with immutable dataset/rubric versions, experiment snapshots, durable trial attempts and scoped review sessions. A separate single-concurrency worker claims trials with a renewable lease. The React owner workspace creates experiments and polls their recorded status; completed pairs feed the existing review workflow.

**Tech Stack:** Existing Python/FastAPI/SQLAlchemy and React/TypeScript. Standard-library loopback HTTP transport for the first provider adapter; pytest and Playwright for offline verification.

**Spec:** `docs/superpowers/specs/2026-11-11-evalforge-design.md`, approved 11 November 2026. User explicitly authorized milestone 2 on that date. This plan refines the already approved architecture; no additional design approval is needed for ordinary implementation choices.

## Global Constraints

- Preserve existing pilot records and fixed blind mappings through migration.
- Immutable inputs include cases/references, rubric, two configurations, prompt instructions, adapter version, repetitions, limits, application revision and runtime.
- Provider failures never become fixtures. Offline fixture execution is explicitly selected and labeled.
- No paid runs during implementation. Live execution requires an installed local model, explicit live-run confirmation, and a worker launched with live access enabled.
- Limits: 1–50 cases, 1–3 repetitions, two configurations, 1–400 total attempts including retries, 16–4096 output tokens per attempt, 1–60 seconds per request, 1–3600 seconds per experiment, concurrency one. Input text is bounded. Unknown usage/cost stays null.
- Trial states: queued, running, succeeded, model_failed, infrastructure_error, cancelled, interrupted. Explicit retry creates a linked record; no automatic retry.
- Reviewer credentials are scoped to one experiment. Owner records, model identifiers, configuration IDs and usage are excluded from blind payloads.
- JSON import is records-only, bounded, namespaced, validated and never queues work. Imported evidence retains source provenance without claiming local live validation.
- Keep current ten original cases; dataset expansion, agent sandboxes, automated graders, hosted accounts and deployment remain later milestones.
- No assistant co-author trailers.

## Review Focus

1. Old database migration and multiple experiments must not lose or mix reviews (Task 1/3).
2. Concurrent workers, expired leases and retries must not silently duplicate paid calls (Task 2).
3. Empty, refused, incomplete or malformed provider output must not become a reviewable success; secrets must not enter errors/export (Task 2).
4. Missing one candidate or mismatched repetitions must never form a comparison; scoped credentials must not cross experiments (Task 3).
5. Imports with modified hashes, dangling references, invalid evidence or active jobs must fail atomically or be safely inert (Task 3).

### Task 1: Immutable catalog and durable experiments

**Files:** `backend/evalforge/database.py`, `run_schemas.py`, `catalog.py`, `runs.py`, `main.py`; `backend/tests/test_runs.py`.

**Interfaces:** `create_experiment(engine, body: ExperimentCreate) -> dict`; `get_experiment(engine, id) -> dict`; catalog entries `{id, kind, hash, data}` for dataset/rubric. Owner `/api/catalog`, `/api/experiments`, `/api/experiments/{id}`. Creation is idempotent by request ID and payload hash. New assignment table includes experiment ID and scoped ordinal; legacy rows copy once with a migration marker.

- [x] Write API tests: catalog seeded without answer leakage into provider inputs; new versions preserve old content; distinct configurations and bounded limits; duplicate creation returns same ID, conflicting request returns 409; two cases × two configurations × two repetitions makes eight queued trials; snapshots survive restart; reviewer cannot access runs; old-schema migration preserves original review JSON.
- [x] Run `.venv/Scripts/python -m pytest backend/tests/test_runs.py -q`; expect missing endpoints to fail.
- [x] Implement typed immutable inputs, additive migration, seeded input-only dataset/rubric, recorded environment and trial rows. Existing pilot endpoints remain compatible.
- [x] Run all backend tests; expect all passing. Commit `feat: persist versioned model experiments`.

### Task 2: Bounded provider execution and recovery

**Files:** `providers.py`, `worker.py`, `runs.py`, `run_schemas.py`; `backend/tests/test_worker.py`, `backend/tests/test_providers.py`.

**Interfaces:** `ProviderResult` contains text, status, reported model, response ID, usage and safe failure category. `execute(config, case, timeout_seconds) -> ProviderResult`. `work_once(engine, allow_live=False) -> bool` atomically claims one job, renews its lease, persists a result and never retries. CLI `python -m evalforge.worker [--once|--drain] [--allow-live]` uses `EVALFORGE_DATA_DIR`. Owner cancel and explicit retry endpoints.

- [x] Write failing tests for offline labeled execution, missing-model preflight, exact request projection (no reference answers), successful Ollama response parsing, incomplete/refused/malformed output, sanitized timeout/errors, one claim across workers, expired lease interruption, cancellation, linked retry, max attempts and experiment deadline.
- [x] Run the focused tests and confirm missing behavior fails.
- [x] Implement fixed-host loopback-only Ollama HTTP adapter (bounded output, no tools or automatic retries; cloud models rejected), plus explicit deterministic fixture adapter. Persist call timestamps, elapsed milliseconds, actual usage when available, null cost without pricing, possibly-incurred-usage flags. Live preflight occurs before claiming jobs. Cancellation stops future calls and marks in-flight results ineligible; a transmitted remote request cannot be recalled.
- [x] Run the complete backend suite; expect all passing. Commit `feat: execute bounded model attempts with recovery`.

### Task 3: Review isolation and portable evidence

**Files:** `service.py`, `security.py`, `main.py`, `runs.py`, `portable.py`; `backend/tests/test_experiment_reviews.py`, `backend/tests/test_portable.py`.

**Interfaces:** owner `POST /api/experiments/{id}/open-review`, scoped `GET /api/workspace?experiment_id=...`, report/export/finalize with the same query parameter; reviewer routes derive experiment from session. `export_bundle(engine, id) -> dict`, `import_bundle(engine, body) -> dict` under version `evalforge-conversations-2` with source namespace. Imports are locked records, not executable jobs.

- [x] Write failing tests for same-case/repetition pairing, missing responses, identity hiding and cross-experiment denial, review→finalize→export, complete import round trip, checksum corruption, invalid spans, dangling references, conflicting imports, no credentials and no execution after import.
- [x] Run focused tests; expect missing behavior to fail.
- [x] Extend existing review service with explicit experiment scope; seal attempts before review, generate stable mappings from the designated successful attempts, expose missing-pair counts. Implement bounded portable snapshots and strict reference/evidence validation, restoring namespaced IDs atomically with new access capabilities and no active work.
- [x] Run all backend tests; expect all passing. Commit `feat: review and restore reproducible experiment evidence`.

### Task 4: Model-run workbench and delivery

**Files:** `frontend/src/Runs.tsx`, `runTypes.ts`, `App.tsx`, `Report.tsx`, `types.ts`, `styles.css`; browser tests; README, progress, startup docs and CI.

**Interfaces:** owner navigation between the sample pilot and model experiments; create form with dataset/rubric versions, two configuration names/models/instructions, repetitions and budgets; explicit fixture/live choice; polling status, attempts, cancel/retry, open review, version JSON publishing and bundle import/export.

- [x] Write browser tests that create an offline experiment, run a separate worker, see four successful attempts, open blind review, submit evidence, finalize, export and restore. Test validation errors preserving creation input and reviewer isolation. Expect missing UI to fail.
- [x] Implement accessible responsive workbench, exact provenance labels, missing usage/cost display, worker startup guidance and safe text rendering. Maintain the existing pilot workflow.
- [x] Run backend tests, typecheck/build and browser tests; inspect desktop and narrow layouts, migration and restart behavior.
- [ ] Document run setup, local Ollama setup, explicit live opt-in, budgets, replay limitations, interruption/cancellation semantics, import limits, and no live validation performed. Update progress and checkboxes; commit and request one independent whole-branch review. Fix material findings with regression tests, push and verify CI.

## Builder decisions and handoff

Proceed directly in the existing isolated worktree, on `codex/reproducible-model-runs`, with one fresh final reviewer. The user asked to continue building under the approved design. Ollama is the owner-selected first provider; model identifiers remain user supplied. The offline adapter enables full verification without credentials. Reproducible means preserved inputs and lineage, not guaranteed identical stochastic output. SQLite migration is additive and tested; PostgreSQL/Alembic deployment work remains outside this local milestone.

Official API sources checked 11 November 2026: [Ollama generate](https://docs.ollama.com/api/generate), [model inventory](https://docs.ollama.com/api/tags).
