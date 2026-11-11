# EvalForge first version design

Date: 11 November 2026

Status: proposed design awaiting owner approval. The custom FastAPI and React approach is approved; the detailed scope below is proposed. Nothing described as a release capability is implemented yet.

## Purpose and product analysis

EvalForge will make evaluation engineering visible through a working product: a reviewer can judge anonymized responses, explain the judgment with evidence, and compare it with executable checks and automated grading. An owner can inspect what happened during an agent attempt and reproduce the evaluation conditions.

The supplied brief positions this as portfolio evidence for evaluation, agent reliability, rubric design, and technical auditing. The primary initial user is the owner operating one evaluation workspace. Additional invited reviewers can contribute to a controlled study; public visitors receive a demonstration, not an unrestricted execution service.

The central product question is: **What supports this result, and could another evaluator reproduce or challenge it?** A table of scores alone does not answer it. Every result needs a task version, configuration, output, outcome, grader version, and supporting evidence.

The source file's 50 conversation cases, 10 agent tasks, and two configurations are useful release targets. They are not evidence of statistical power. The application must expose denominators, missingness, and the conditions of each experiment, and avoid universal leaderboard claims.

## Prior art and chosen approach

Existing tools cover substantial parts of the problem. Promptfoo offers deterministic and model-graded output checks; Langfuse includes experiments, annotations, and judge calibration. These make a generic evaluation dashboard a weak differentiator. EvalForge's proposed focus is the review protocol, passage-level evidence, reviewer disagreements, order effects, and the connection to verified agent outcomes. This positioning is a product judgment based on their documented capabilities. [Promptfoo assertions](https://www.promptfoo.dev/docs/configuration/expected-outputs/), [Langfuse evaluation](https://langfuse.com/docs/evaluation/overview).

| Approach | Benefit | Tradeoff | Decision |
| --- | --- | --- | --- |
| Custom FastAPI and React application with a bounded Harbor integration | Demonstrates Python, SQL, UI, evaluation protocol, and verifier design directly | More application code to maintain | Selected by the owner |
| Extend an existing evaluation platform | Earlier access to tracing and evaluation infrastructure | Less ownership of the central workflow and additional upstream constraints | Not selected |
| Multi-user hosted service from day one | Immediately supports external teams | Accounts, abuse prevention, billing, and operations expand the first release substantially | Deferred |

Harbor packages define an instruction, environment, reference solution, and verifier, with machine-readable reward output. Reusing that structure keeps terminal tasks portable. Exact compatibility will be tested against a pinned release rather than claimed from file names alone. [Harbor task format](https://docs.harborframework.com/tasks/overview).

The evaluation protocol follows the distinction between a task, an individual trial, its observed trajectory, and its actual final outcome. More than one grader can assess a trial; a model's claim of completion is not proof of the outcome. [Anthropic agent evaluation guidance](https://www.anthropic.com/research/demystifying-evals-for-ai-agents).

## Goals and boundaries

The first version should support the complete cycle: choose versioned cases, generate or import outputs, assign blind comparisons, submit rubric judgments with evidence, inspect agent verification, and export an honest report.

Success means a new user can run the documented demonstration, make a review, restart the application without losing it, inspect a verifier failure, and export the underlying records. The same mechanisms must support real model outputs once credentials are configured.

The first release excludes billing, public task uploads, arbitrary public code execution, organization administration, model training, a generalized agent framework, and live desktop control. Browser tasks run against an application supplied with the benchmark, not third-party accounts or websites.

Unacceptable outcomes include leaking model identities through review APIs, counting environment failure as model failure, accepting a verifier that only recognizes one implementation, silently replacing old rubrics, inventing human judgments, and publishing confidential employer material.

## Release scope and milestones

The following sequence is a product roadmap, not the implementation plan. Detailed implementation tasks follow design approval.

| Milestone | Deliverable | Evidence of completion |
| --- | --- | --- |
| 0. Foundation | Approved design, repository, implementation plan, data contracts | Reviewable documents and versioned plan |
| 1. First working slice | 10 original cases, two clearly labeled fixture configurations, blind review, stored evidence, simple report | Complete review flow survives restart; model identity absent from reviewer payloads |
| 2. Reproducible model experiments | Provider adapter, versioned datasets and rubrics, run records, import/export, bounded execution | Offline tests pass; real runs separately identified when available |
| 3. Agent evidence | First two validated tasks, then 10 total: six terminal and four browser tasks | Reference and alternative correct solutions pass; plausible wrong solutions fail; infrastructure faults classified separately |
| 4. First version, v0.1 | 50 conversation cases, 10 tasks, two configurable model variants, reviewer/grader analysis, documentation and CI | Acceptance criteria below pass, demonstration works, limitations reported |
| 5. Publication | Hosted demonstration, repository release materials, deployment and recovery instructions | Published build verified; audience and empirical claims match the actual artifacts |

Milestone 1 is an internal checkpoint, not a reduction of the release target. The application release can demonstrate all workflows with labeled fixtures. A real comparative study is a separate evidence artifact and cannot be represented as complete until live runs and authentic reviews exist.

## Main workflows

### Create an experiment

The owner selects immutable dataset and rubric versions, two named model configurations, a repetition count, and an explicit trial/token budget. The experiment records the application commit and execution environment. A configuration includes provider, model identifier, prompt template, generation parameters, and adapter version, but never the secret key.

Inputs are checked before execution. Invalid task definitions, unsupported providers, missing credentials, or unavailable worker capabilities produce actionable setup errors. No fixture fallback may occur silently when a real model call fails.

For conversation review, pair the two configurations on the same case version and repetition index. Select the explicitly designated completed attempt for each slot; a retry never silently replaces a reviewed output. If either output is missing or invalid, leave the pair unavailable and report it, rather than matching a different repetition. One normal assignment exists per reviewer and pair; order-swap study assignments are separate and labeled internally.

### Review a comparison

A reviewer receives a conversation and responses labeled A and B. The server assigns an opaque review identifier and persists a randomized A/B mapping for that assignment. Reloading does not reshuffle it. The blind endpoint excludes provider names, model IDs, raw configuration, pricing, token counts, run IDs that resolve to owner views, and identifying artifact paths.

The rubric includes correctness, instruction following, clarity, helpfulness, and tone. Each response receives a 1–5 rating per dimension or a not-assessable value. Rubric text defines anchors for 1, 3, and 5; rubric changes create a new version. Overall choice is A, B, tie, or insufficient evidence. Preference is not calculated automatically from an average of the dimensions.

Evidence must identify a response passage, or describe a specific omission and the instruction it violates. Store response identity internally, quoted text, code-point start/end offsets, and an evidence explanation; the API validates the span against immutable response text. The React client converts browser UTF-16 offsets before submission. Omission evidence uses a typed record without a fabricated span. Submission requires at least one evidence record and a rationale; insufficient-evidence reviews explain the missing information.

Drafts are editable. Submission is idempotent; a repeated request cannot duplicate a review. Corrections create a new revision with a reason and retain the prior submission. Finalized experiments permit identity reveal and analysis. The app cannot guarantee blindness if a response self-identifies or a reviewer recognizes it; reviewers can flag suspected identification, which is retained in analysis.

Finalization is an explicit owner action once all jobs have terminal states and each assignment is submitted or explicitly abandoned. Abandoned assignments remain visible as missing reviews. Finalization locks blind data collection and reveals identities only in owner analysis. Corrections after reveal are marked unblinded and excluded from blind-study aggregates. Starting more blind collection requires a new experiment; finalization is not silently reversed.

### Verify an agent task

The owner selects an allowlisted original task. A separate worker creates a fresh sandbox, runs the agent with a limited tool set, records observable tool calls and outputs, and runs the verifier against the resulting state. Hidden chain of thought is not requested or stored.

For v0.1, EvalForge must launch execution, not only import results. Terminal trials use the pinned Harbor runner and one supported agent integration selected and recorded during implementation. Browser trials use a small explicit Python action loop with navigation, observation, click, and fill tools restricted to the supplied local target. The model adapter and agent harness are separate versioned components. Offline scripted agents exercise the execution, tool, trace, and verifier paths for both task families, and are labeled scripted throughout. Live adapters use the same trial contracts; a credentialed smoke run is required before claiming that a particular provider/model combination has been live-validated. Imported trajectories remain a separate provenance category.

Terminal tasks use the Harbor directory structure. Browser tasks target a bundled local workflow application with Playwright-supported interactions and state assertions. The boundary supports importing externally produced Harbor results, but an imported result alone is not evidence that EvalForge executed or validated the task.

Each task includes a reference solution, a materially different correct solution or equivalent valid outcome, and at least one plausible incorrect solution. Verification must inspect results: file contents, database state, or a completed workflow. It must not accept an agent's prose as success. The agent cannot edit verifier code or read the reference solution; verification uses a clean trusted copy after execution.

### Investigate and report

The owner can filter by task category, rubric dimension, model configuration, reviewer, run status, and failure category. A disagreement view juxtaposes the human rationale, automated grade and explanation, and executable evidence. Automated judgments are explicitly opinions of a configured grader, not authoritative labels.

Reports expose task versions, trial counts, missing/invalid observations, per-task outcomes, and available latency/cost data. JSON export preserves the reproducibility record; CSV export offers analysis tables with spreadsheet-formula escaping. Exported data must be re-importable under a versioned schema, without executing embedded content.

The portable JSON export includes dataset/case/rubric/configuration snapshots, experiment and trial records, response text, review revisions, structured grades, and an artifact manifest. It must restore those records into an empty workspace with import provenance, without running jobs. Large binary artifacts and complete sandbox images are not embedded: the manifest records hashes, sizes, types, and whether content is absent. Missing artifacts stay unavailable rather than being silently fetched. A records-only export is not a complete environment backup. Reject conflicting existing IDs/content hashes and preserve source IDs in a namespace during import. Exports remove credentials and private access tokens.

## Architecture and environment

Proposed implementation choices, made by the builder unless the owner changes them:

- **Backend:** Python, FastAPI, Pydantic, SQLAlchemy, and Alembic migrations.
- **Frontend:** React and TypeScript with Vite; plain components and a small design system. A restrained research-workbench interface prioritizes the comparison and evidence panels.
- **Persistence:** SQLite for the single-process local demonstration; PostgreSQL for the hosted owner workspace and concurrent workers. PostgreSQL integration tests must pass before claiming support. Do not assume migrations or JSON behavior are identical across databases.
- **Worker:** a separate Python process with persisted job records; initially one worker, no distributed queue service. Browser clients poll run status. Long-running evaluations are not FastAPI background callbacks. FastAPI's documentation distinguishes heavier computation from simple in-process background work. [FastAPI background tasks](https://fastapi.tiangolo.com/tutorial/background-tasks/).
- **Agent execution:** pinned Harbor and container tooling on a Linux worker or verified WSL2 environment; Playwright for the bundled browser target. Validate the selected platform before documenting it as supported.
- **Tests:** pytest for domain/API/worker behavior, frontend component checks where useful, and Playwright for the end-to-end review workflow. GitHub Actions runs offline checks; secrets are unnecessary for normal CI.
- **Packaging:** a monorepo with backend, frontend, benchmark tasks, dataset fixtures, and documentation. Pin resolved dependencies and record the tested runtimes.

The current Windows machine has Python 3.13.17 and Node 26.13.0. Docker and PostgreSQL tools were not discovered on PATH. The initial review workflow therefore must not require Docker or live model APIs. Containerized agent execution is a later capability check, and a missing runtime must appear as unavailable rather than a successful simulation.

Static hosting or a Cloudflare Worker cannot by itself provide this proposed Python application plus Docker execution. Sites could host a static demo frontend; the FastAPI service, database, and isolated runner would still need suitable hosting. Choose the deployment provider at the publication milestone based on the verified build and the owner's budget. No paid services or accounts are required for design and local application development.

```mermaid
flowchart LR
    Reviewer[Reviewer browser] --> API[FastAPI review API]
    Owner[Owner browser or CLI] --> API
    API --> DB[(Versioned records and jobs)]
    Worker[Separate evaluation worker] --> DB
    Worker --> Provider[Configured model provider]
    Worker --> Sandbox[Isolated task environment]
    Sandbox --> Verifier[Trusted outcome verifier]
    Verifier --> Worker
    API --> Report[Evidence and report export]
```

## Data and API boundaries

| Record | Required information and invariant |
| --- | --- |
| Dataset / CaseVersion | Stable case identity, immutable content/version/hash, category, reference material and provenance |
| RubricVersion | Dimension anchors, instructions, content hash; used reviews retain their original version |
| ModelConfiguration | Provider/model identifier, parameters, prompt template hash and adapter version; secrets excluded |
| Experiment | Dataset/rubric/config snapshots, repetitions, limits, commit, environment, open/finalized state |
| Trial | Case, configuration, repetition, timestamps, state, attempt number, errors, usage, output/artifact hashes |
| ReviewAssignment | Opaque ID, reviewer identity, immutable candidate mapping, swap-pair link if applicable |
| ReviewRevision | Outcome, dimension ratings, evidence, rationale, flags, timestamp, superseded revision link |
| VerifierResult / JudgeResult | Trial, grader version/configuration, outcome, explanation, artifacts; distinct record types |
| Job / AuditEvent | Durable execution state, lease/heartbeat, idempotency key, actor/action and related record |

Owner routes manage datasets, experiments, runs, artifacts and reports. Reviewer routes expose only assigned blind comparisons and their own review drafts/submissions. Separate response schemas enforce the distinction. A public demonstration uses preapproved fixtures and cannot access owner data, provider credentials, or execution controls.

Local operation still separates capabilities: an owner session can manage experiments; a review session has an opaque assignment-scoped capability and cannot query owner routes. The local bootstrap credential is generated or configured outside Git and exchanged for a session; do not bundle a universal owner credential in the frontend. Reviewer profiles record the claimed person independently from access capabilities. Protect state-changing browser requests with origin/CSRF checks and restrict accepted hosts. The builder selects the smallest session implementation that satisfies these boundaries; this is not an invitation/account-management system.

For local-only development bind to loopback. Hosted owner and reviewer access requires authentication and server-side authorization before network exposure. The first hosted demonstration is read-only for shared persistent data; visitors may try a review in a session-local sandbox clearly marked unsaved. Multi-user account administration is deferred; real external reviewer studies require a controlled access mechanism before invitations.

The v0.1 release requires local owner operation and the public fixture demonstration, not hosted invitation management or a private hosted study service. Local reviews may be attributed to explicitly selected reviewer profiles; these are declared identities, not authenticated remote accounts. No inter-reviewer statistic is claimed unless different people actually reviewed overlapping items. Hosted private studies, invitations, and authentication are a later milestone and must pass their access-control tests before activation. This keeps public deployment possible without exposing the local owner API.

Imported JSON must conform to bounded schemas and reference valid case/configuration versions. Reject path traversal, oversized records, invalid evidence spans, unknown assignments, and references outside the workspace. Model output is untrusted text; render without executable HTML.

## Execution, recovery, and secrets

The trial lifecycle is queued, running, succeeded, model_failed, infrastructure_error, cancelled, or interrupted. Success means execution and grading completed; verifier pass/fail is a separate value, so a completed incorrect solution is not mislabeled as an infrastructure failure. Provider failures are distinguished from agent outcome failures.

The worker claims jobs atomically and writes heartbeats. On restart, expired running jobs become interrupted. Retrying creates a linked attempt and retains existing artifacts; it does not overwrite history or silently incur new provider charges. Cancellation stops future work and attempts to terminate the sandbox; interrupted output remains inspectable but is excluded from valid-score denominators.

Budgets include maximum trials, output tokens, concurrency, elapsed time, and optional estimated spending. Prices are supplied with an effective date; unknown cost is null, not zero. Provider usage and model-reported identity are stored when available. A timeout after transmission is recorded as possibly incurred usage; automatic retries must not promise exactly-once billing.

Keys come from environment variables or local ignored configuration, never from a browser bundle or committed file. Logs redact known credentials. Sandbox policy uses separate disposable work directories, resource limits, no personal home-directory mounts, no host Docker socket, and network restrictions appropriate to the task. Only vetted repository tasks run in v0.1. Containers are a practical boundary for these controlled tasks, not a promise of safe hostile-code hosting.

## Dataset and verifier design

The proposed 50 conversation cases are original and intentionally small: 10 instruction-following, 10 factual/reasoning, 10 evidence-grounding, 10 ambiguity/missing-information, and 10 multi-turn consistency cases. Clarity, helpfulness, and tone are rated across categories. Every case records provenance, expected qualities, known traps, and any reference answer/evidence. Synthetic demonstration responses must be labeled as authored fixtures rather than attributed to a live model.

The proposed six terminal tasks cover file transformation, JSON validation, SQL state updates, bug repair, structured log aggregation, and configuration repair. The four browser tasks cover creating a record, updating a record, filtered export, and a workflow with a deliberate validation error. Precise task instructions and success conditions are authored and tested during implementation; they are not copied from employer benchmarks.

Automated grading starts with deterministic checks where the task admits them. An optional model judge returns structured ratings and cited evidence using a versioned prompt. Human–judge disagreement analysis runs only where both genuine observations exist. A fixture disagreement demonstrates software behavior but is never counted as empirical reviewer calibration.

## Measurement protocol

- **Agent performance:** show pass/fail counts among valid completed verifications, alongside total scheduled trials and separate infrastructure, cancelled, and interrupted counts. Invalid runs never disappear silently.
- **Preference:** publish A/B/tie/insufficient counts mapped to configurations only after finalization. The primary descriptive unit is the latest eligible submitted review per reviewer/pair, excluding swap-study assignments and post-reveal revisions. Show unique cases, pairs, and reviewers alongside review counts, so repeated ratings cannot masquerade as independent cases. Report win share among decisive reviews and ties separately, with each denominator visible; do not silently award half a win for ties. Per-case and per-repetition breakdowns remain available; v0.1 does not claim inferential confidence intervals from these dependent ratings.
- **Reviewer agreement:** show counts and percentage agreement on overlapping items. Add categorical agreement statistics only when there are enough real overlapping reviews and explain undefined cases. Never infer inter-reviewer agreement from one person's work.
- **Position sensitivity:** use paired, independently assigned swapped presentations with no identity reveal between them; log order and assignment. Report paired consistency/change counts. Repeated exposure can cause memory effects and must be acknowledged.
- **Human versus automated judgment:** show the comparison table and evidence for items graded by both; preserve missing grades and invalid judge output.
- **Latency and cost:** distinguish model-call latency from total trial time. Display available distributions and missing usage counts; pricing metadata makes estimated cost auditable.
- **Repeated trials:** preserve individual attempts. A proposed real agent study uses three repetitions per task/configuration, yielding 60 scheduled trials for 10 tasks and two configurations. Report within-task variation and task-level aggregates; do not treat repeated trials as 60 independent tasks.

A baseline live conversation comparison would contain 100 responses: 50 cases times two configurations, before retries or repetitions. Begin with a small pilot before spending on that full study. Human review is performed by the owner or invited people, with identity and protocol recorded. Budget and provider selection are confirmed before paid experiments.

## Verification and release acceptance

Acceptance is behavioral, not a list of libraries installed:

1. From documented prerequisites, the offline demo starts and a complete review persists across restart.
2. Blind API and UI tests show no configuration identity or unauthorized access to owner-only data. Assignment mappings remain stable across refresh and cannot be forged on submission.
3. Evidence validation rejects incorrect spans; Unicode text, omission records, ties, insufficient evidence, duplicate submissions, and revision history work.
4. Dataset, rubric, prompt, grader, and configuration changes create new versions; old runs remain interpretable.
5. A provider failure cannot become a successful fixture response. Cancellation, worker interruption, and retry behavior preserve history.
6. EvalForge launches offline scripted trials through the terminal and browser execution paths. All 10 task verifiers accept reference and alternative correct outcomes and reject their chosen plausible failures in the supported sandbox environment. At least one controlled environment failure is classified correctly. Any missing live provider validation is stated explicitly.
7. A browser end-to-end test covers review, evidence, submission, owner inspection after finalization, and export; the UI is keyboard usable and responsive.
8. Metrics are verified against hand-calculated examples, including zero denominators, missing prices, absent second reviewers, and repeated trials.
9. The 50 cases validate; a portable JSON export restores the defined records into an empty workspace while showing omitted artifacts as unavailable; no confidential source content, credentials, or private traces enter release artifacts.
10. CI passes, the public demonstration contains only approved fixtures, the local owner workspace persists its records, and release notes state exactly which live model studies and human reviews actually occurred. A later hosted private workspace requires separate authentication, health, persistence, and recovery checks.

## Risks and builder decisions

The largest effort is constructing valid tasks and graders, followed by preserving blindness and correctly representing missing observations. Start with one whole workflow and two tasks to expose these risks before expanding the dataset.

SQLite is a convenience for the local demo, not the concurrency design for production. Harbor integration can drift; pin its version and retain compatibility fixtures. Hosted execution is operationally different from static UI deployment and must be validated separately. A single-owner portfolio scope contains these costs without disguising them.

The builder may choose component libraries, CSS details, module boundaries, request polling intervals, exact dependency versions after compatibility checks, and internal helper APIs. Changes to release scope, data privacy, public execution, paid services, or the measurement protocol require a documented decision with the owner.

Outstanding operational inputs are the live provider/model choices, any paid-run budget, the people contributing authentic reviews, and the final hosting account/budget. These do not block the offline application. They do block claims about real model performance, multi-reviewer agreement, or production deployment until resolved.
