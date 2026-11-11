# EvalForge first working slice implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Deliver a runnable local application with 10 original cases, two labeled fixture configurations, blind reviews, durable evidence, and an owner report.

**Architecture:** FastAPI serves a React build and a JSON API. SQLAlchemy stores the demo experiment, stable randomized assignments, and draft/submitted reviews in SQLite. Owner and reviewer capabilities are distinct; review payloads omit identity and owner reports reveal configuration results only after explicit finalization. Review revisions are reserved for a later milestone.

**Tech Stack:** Python 3.13, FastAPI, SQLAlchemy, Pydantic, pytest, React, TypeScript, Vite, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-11-evalforge-design.md`, approved 11 November 2026.

## Global Constraints

- The first working slice contains 10 original cases and two clearly labeled fixture configurations.
- Rubric dimensions: correctness, instruction following, clarity, helpfulness, tone; ratings 1–5 or not assessable.
- Outcomes: A, B, tie, insufficient evidence. Evidence and rationale required on submission.
- Persist randomized mapping and submitted records across restart.
- Keep credentials and runtime data out of Git; no co-author trailers.
- This milestone does not implement the worker, live models, full 50-case dataset, 10 executable tasks, portable import, hosted accounts, or publication.

## Review Focus

- A reviewer capability must not grant owner/report/export access; task 1 tests unauthorized paths.
- Empty and Unicode evidence must be validated against actual response text; task 1 tests invalid spans and non-BMP text.
- Repeated submission and browser refresh must not duplicate reviews or reshuffle candidates; task 1 tests persistence and idempotency.
- Finalization must not reveal identities while drafts remain unless the owner explicitly abandons them; task 1 tests both finalization paths.
- Network validation errors must preserve the user's draft in the UI; task 2 uses an end-to-end invalid-submit recovery test.

## File structure

- `backend/evalforge/main.py`: app factory, route registration, static frontend serving.
- `backend/evalforge/database.py`: SQLAlchemy schema and transaction setup.
- `backend/evalforge/schemas.py`: request validation and rubric data contracts.
- `backend/evalforge/service.py`: assignments, evidence checks, review state, report/export.
- `backend/evalforge/security.py`: scoped sessions, owner capability, origin/host checks.
- `backend/evalforge/seed.py`, `backend/evalforge/data/cases.json`: original demo content and immutable snapshot creation.
- `backend/evalforge/__main__.py`: loopback CLI startup and local owner key provisioning.
- `backend/tests/test_workflow.py`: API and persistence behaviors on temporary SQLite databases.
- `frontend/src/api.ts`, `types.ts`: shared API response and request contracts.
- `frontend/src/App.tsx`, `Review.tsx`, `Report.tsx`, `styles.css`: owner dashboard, review form, report and responsive presentation.
- `frontend/tests/workflow.spec.ts`: browser tests against the real backend.
- `scripts/dev.ps1`, `.github/workflows/ci.yml`, `README.md`: reproducible startup, CI, honest milestone documentation.

### Task 1: Persistent blind-review API

**Files:** all backend files above, `pyproject.toml`, `.gitignore`, `.env.example`.

**Interfaces:** `create_app(database_url: str, owner_key: str) -> FastAPI`; `GET /api/health`; `POST /api/session {key}` sets HttpOnly scoped session cookie; owner `GET /api/workspace` returns experiment metadata/counts plus a reviewer access key; reviewer `GET /api/assignments` and `GET /api/assignments/{id}` return blind case/response/rubric data only. `PUT /api/assignments/{id}/draft` saves a partial form. `POST /api/assignments/{id}/submit` accepts `{outcome, ratings:{A:{dimension:score|null},B:{...}}, evidence:[{side,kind,quote,start,end,note}], rationale, request_id}`. Owner `POST /api/finalize {abandon_pending}` gates reveal; `GET /api/report` and `GET /api/export` return aggregate and underlying records. Only the same idempotency request may repeat a submission; different requests to submitted assignments return conflict in this slice. Revisions are reserved for milestone 2, visibly unavailable rather than falsely claimed.

- [x] Write `test_workflow.py` against a minimally routable app. Tests assert: unauthenticated requests fail; reviewer cannot access owner endpoints; ten blind stable assignments exist; invalid evidence and incomplete ratings fail without persistence; a valid review survives app restart; duplicate submission returns the same review and total remains one; modified duplicate request conflicts; drafts survive refresh; pending finalization conflicts; explicit abandonment finalizes; finalized assignments cannot submit; report denominator is the submitted count and insufficient/ties do not become wins; exports contain actual evidence and fixture provenance. Use literal expected counts and an emoji case for code-point offsets.
- [x] Run `.venv/Scripts/python -m pytest backend/tests -q`; expect the new workflow assertions to fail because the endpoints are missing.
- [x] Implement the contracts using database transactions and explicit blind response projection. Seed once, retain case/rubric hashes, scope session credentials, validate Origin and Host, and cap evidence/form input. Empty reports return null rates. Keep configuration identity out of reviewer payloads.
- [x] Run the backend suite; expect all tests passing. Commit as `feat: add persistent blind review API`.

### Task 2: Review workbench and report UI

**Files:** frontend files above, `package.json`, Vite/TypeScript/Playwright configuration.

**Interfaces:** Consume task 1 endpoints through `api<T>(path, init?)`. `Review` accepts an assignment, submits 1–5/NA ratings, overall choice, typed evidence, and rationale; quote selection converts UTF-16 to Unicode code-point indices. `Report` consumes backend counts rather than recalculating statistics. Owner sessions can obtain a review link, then switch role; login restores the role determined by the backend.

- [x] Write browser tests that log in with a test owner key, obtain the separate reviewer key, enter review mode, submit a tie with evidence, reload, and verify saved status. A second test submits invalid/empty evidence, corrects the form, then succeeds without losing prior input. A third verifies review authorization and identity hiding.
- [x] Run the browser tests against a minimal React root and test backend; expect missing-flow assertions to fail.
- [x] Implement a polished responsive workbench: navy sidebar, off-white canvas, teal accent, experiment status, review queue, two response cards, anchored rubric guidance, evidence editor, autosaved drafts, submission feedback, and accessible labels/focus. Clearly label all demo responses as authored sample data. Do not add decorative charts or fabricated metrics.
- [x] Run `npm run build` and `npm run test:e2e`; expect typecheck/build and the real browser flow to pass. Commit as `feat: build blind review workbench`.

### Task 3: Delivery and independent review

**Files:** startup script, CI workflow, README, progress document.

**Interfaces:** `python -m evalforge` runs a loopback server on port 8000 and prints the local owner key once on startup; environment variables customize data directory and owner key. Production mode serves the built frontend; development Vite proxies `/api`.

- [x] Document exact Windows setup, build, run and test commands, owner/reviewer key use, fixture provenance, and the limits of this milestone. Add an offline CI workflow for backend tests, frontend build and browser flow.
- [x] Run all backend tests, frontend build and browser tests, then manually inspect desktop and narrow layouts using the supported browser tools. Confirm a fresh local start and persistent review storage.
- [x] Commit the verified delivery, update progress and plan checkboxes, and dispatch one fresh whole-branch reviewer. Fix material findings with regression tests and a passing suite. Keep the branch pushed, with no deployment until the first version's later milestones are complete.

## Execution decision

Implement directly in this chat with one independent whole-branch review. The owner explicitly approved the design and asked to start building; ordinary implementation and isolation choices proceed under that authorization. This plan covers milestone 1 only. Later plans retain the full approved release scope.
