# Isolated terminal and browser tasks implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Launch controlled terminal/browser trials, retain observable evidence, and validate the ten original task verifiers against distinct correct and incorrect outcomes.

**Architecture:** Add an allowlisted task catalog and separate durable agent-run records to the existing owner workspace. A separate worker invokes pinned Harbor trials with an external EvalForge agent, a constrained Docker environment, and trusted outcome verification. Browser actions operate only on the bundled local application inside the container.

**Tech Stack:** Existing FastAPI/React/SQLite; Python 3.13 Linux worker, Harbor 0.25.0, Docker Compose, Playwright Python 1.64.1 in its matching Noble image.

**Spec:** `docs/superpowers/specs/2026-11-11-evalforge-design.md`, approved by the owner. The owner explicitly authorized this next milestone on 12 November 2026. Continue native execution and one final independent review under that approval.

## Global Constraints

- First validate one terminal and one browser task, then expand to six terminal/four browser tasks. Preserve conversation behavior and data.
- Only repository allowlisted packages execute. No uploaded code, personal directories, Docker socket, public sites, or cloud-model fallback enter task environments.
- Linux/Docker is the supported execution target. Windows currently has neither Docker nor WSL; show setup unavailable and validate real containers in Linux CI. No machine-wide runtime installation is implied.
- Each trial uses a fresh container, no external network, read-only base filesystem, dropped capabilities, no privilege escalation, bounded tmpfs, process count, CPU and memory. The agent executes as an unprivileged user; trusted setup/verifier operations use separate controlled code.
- Terminal execution uses Harbor 0.25.0 and a versioned custom external agent; browser execution uses explicit navigate/observe/click/fill actions against the bundled local target. No arbitrary JavaScript browser tool.
- Scripted reference, alternative and plausible-wrong profiles are explicitly labeled. Local Ollama uses the same action contracts, requires both owner and worker opt-in, preserves model digest, and is never described as live-validated without an actual run.
- Two configurations, 1–10 tasks, 1–3 repetitions, at most 120 attempts including retries; one active attempt per database across both workers. Per attempt: 1–40 actions, 16–4096 output tokens per model call, at most 163840 generated tokens, 5–30 seconds per tool/model call, 15–300 seconds agent time, and 600 seconds hard total time including setup/verification. Fixed 1 CPU, 2 GiB memory, 256 PIDs and bounded writable filesystems.
- Preserve immutable task/config/harness/runtime hashes, attempt lineage, timestamps, tool calls/observations, verifier version/outcome and artifact hashes. Cost remains null. Do not request or store hidden reasoning.
- Completed verifier failure is a valid completed trial with `passed=false`; provider/model errors, infrastructure errors, cancellation and interruption are distinct and excluded from valid-score denominators.
- Cancellation terminates only this attempt's containers/processes. Expired leases interrupt records and require explicit retry; no automatic reruns.
- Exports/imports are bounded inert records with namespaces and missing-artifact indicators, never executable jobs. Owner-only evidence routes use opaque IDs and fixed artifact names, with size/hash/path checks.
- No assistant co-author trailers. Preserve the private repository and feature branch; publication is a later milestone.

## Review Focus

1. Task edits or injected task paths must not run against stale snapshots or escape the allowlist (Task 1/3).
2. Shell output flooding, symlinks, absent output, malformed verifier output and background processes must not forge success or escape resource/artifact bounds (Task 2).
3. Browser redirects, popups, downloads and malformed actions must stay inside the bundled target and preserve validation behavior (Task 2/4).
4. Cancel/retry/lease races must not revive prior attempts, clean up another trial, or count invalid outcomes as passes (Task 3).
5. Import/export and evidence routes must reject inconsistent records, cross-workspace paths and oversized traces atomically (Task 3/5).

### Task 1: Original task packages and catalog

**Files:** `benchmarks/tasks/*`; `backend/evalforge/tasks.py`; `backend/tests/test_tasks.py`.

**Interfaces:** `list_tasks() -> list[dict]`, `get_task(id: str) -> dict`, `task_path(id: str) -> Path`. A content-hashed snapshot includes instruction, task category, verifier version, manifest and source provenance. Package files include Harbor `instruction.md`, `task.toml`, environment definitions, solution and tests, plus explicitly labeled scripted profiles.

- [ ] Write tests for two original packages, deterministic hashes, all required reference/alternative/wrong profiles, no solution leakage in public task instructions, path traversal rejection and outcome-based verification accepting two correct representations and rejecting plausible failures.
- [ ] Run focused tests; expect missing task module/behavior failures.
- [ ] Implement terminal file transformation and browser record creation packages, catalog validation and pure outcome verifiers.
- [ ] Run backend suite; expect all pass. Commit the catalog and first two packages.

### Task 2: Pinned Harbor integration and bounded action execution

**Files:** `backend/evalforge/agent_actions.py`, `agent_runner.py`, `harbor_agent.py`, `harbor_environment.py`, `harbor_verifier.py`; `benchmarks/runtime/*`; `requirements-agent.in`, resolved runner lock; `backend/tests/test_agent_actions.py`; `tests/sandbox/*`.

**Interfaces:** `capabilities() -> dict`; `execute_attempt(claim, directory, cancelled) -> dict`; external Harbor agent takes an immutable claim; results contain terminal state, `verification`, bounded `trace`, usage and artifact manifest. Live calls reuse the existing local provider boundary. Task output is inspected by trusted code after action execution.

- [ ] Write failing tests for malformed/out-of-budget actions, loopback URL enforcement, reference exclusion, output truncation, bounded files/symlink rejection, image/runtime provenance and missing capability errors.
- [ ] Implement a static no-network Docker environment, external scripted/Ollama agent, browser action bridge and trusted verifier. Record only allowlisted evidence; keep adapter imports optional outside the Linux worker.
- [ ] Add Linux container tests that launch both tasks through Harbor: reference/alternative pass, plausible wrong fails, a controlled infrastructure failure is classified, and actual container network/mount/user/resource settings are asserted.
- [ ] Run unit suite and real sandbox CI; do not substitute mocks for container validation. Commit the verified integration.

### Task 3: Durable agent runs, recovery and portable evidence

**Files:** `backend/evalforge/agent_schemas.py`, `agent_runs.py`, `agent_worker.py`, `agent_portable.py`, `database.py`, `worker.py`, `main.py`; `backend/tests/test_agent_runs.py`, `test_agent_worker.py`, `test_agent_portable.py`.

**Interfaces:** owner `/api/tasks`, `/api/agent-capabilities`, `/api/agent-runs` list/create/detail, cancel, retry, export, artifact; `/api/agent-import`. `AgentRunCreate` freezes two configurations, task snapshots and budgets. `work_once(engine, allow_live=False) -> bool` claims one attempt, renews a lease and persists output without automatic retry.

- [ ] Write failing API/worker tests for immutable snapshots, idempotency, authorizations, one global claim, missing runtime leaving queued work, cancel/retry/expiry, unchanged conversation records, pass/fail denominators, artifact access and inert atomic import round trips with corruption rejection.
- [ ] Implement additive tables and scoped APIs, durable worker lifecycle, precise cleanup and validated portable records. Surface missing capability before any claim.
- [ ] Run complete backend tests and a persisted Linux worker trial; expect history/evidence survive restart. Commit.

### Task 4: Expand and validate the full ten-task set

**Files:** `benchmarks/tasks/*`, task/verifier tests and sandbox validation matrix.

**Interfaces:** same catalog/package/action contracts. Terminal: file transformation, JSON validation, SQL update, bug repair, log aggregation, configuration repair. Browser: create record, update record, filtered export, recover from a deliberate validation error.

- [ ] Add failing verifier tests for each new task's distinct correct alternatives, plausible errors and preservation of unrelated state.
- [ ] Author eight further original packages, their instructions, seeded inputs, scripted profiles and result verifiers.
- [ ] Validate all ten reference/alternative/wrong profiles in fresh real containers through the shipped runner, including persistence and at least one environment fault. Store machine-readable validation evidence in CI artifacts and document its provenance.
- [ ] Run full suites; commit validated expansion.

### Task 5: Task evidence workbench and delivery

**Files:** `frontend/src/AgentRuns.tsx`, `agentTypes.ts`, `App.tsx`, `styles.css`; browser tests; README, progress and CI.

**Interfaces:** owner task catalog, configuration/budget form, clear capability state, run/attempt history, cancellation/retry, verifier outcomes, observable trajectory, artifact availability and portable records. No model/provider identity is added to reviewer routes.

- [ ] Add browser tests for the task screen, capability guidance, create/cancel/history persistence, invalid form preservation, reviewer denial and evidence rendering from recorded results.
- [ ] Implement responsive controls and truthful labels; show completed verification denominators and separate infrastructure/missing outcomes. Add live Ollama selection without making any live call during development.
- [ ] Run backend, build, browser and sandbox suites; visually inspect desktop/mobile. Update setup, limits, supported-platform evidence, progress and remaining release work.
- [ ] Request one whole-branch independent review; fix material findings with regressions, push and verify final CI. Keep the branch and worktree for continuation.

## Planning sources and decisions

The approved design already selects Harbor and container isolation, so a host-shell fallback would change that design. Native Windows is a workbench platform; Linux CI establishes the execution evidence until a local Linux/Docker runtime is installed. Containers support these vetted tasks, not public hostile-code execution.

Pinned source inspected directly: Harbor 0.25.0 wheel. Official references checked 12 November 2026: [custom agents](https://docs.harborframework.com/agents/custom-agents), [task format](https://docs.harborframework.com/tasks/overview), [Docker limits](https://docs.docker.com/engine/containers/run/), [Playwright Docker images](https://playwright.dev/python/docs/docker). The browser image/package versions match; resolved image IDs and installed versions are retained in actual trial evidence.
