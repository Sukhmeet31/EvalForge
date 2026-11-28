# EvalForge progress

## Current stage

Milestone 3 adds isolated terminal and browser runs. The public fixture demo was published on 28 November 2026 and verified from a fresh browser session on desktop and mobile. The complete v0.1 release is still in development. [Open the demo](https://evalforge-workbench.tigersheroff6.chatgpt.site/)

## Confirmed decisions

- Build EvalForge from the supplied brief; other projects in that file are outside scope.
- The owner selected FastAPI and React and approved the detailed design on 11 November 2026.
- Keep the owner informed through milestones; publish after the first version is finished and verified.
- Do not add an assistant as a co-author. Git commits use the owner's verified GitHub identity and noreply address.
- Repository: https://github.com/Sukhmeet31/EvalForge (private during development).
- The owner authorized reproducible model runs and selected local Ollama models as the first provider.

## Completed

- Analyzed the brief, researched evaluation tools, created the repository, and linked the checkout.
- Wrote and independently reviewed the design, including measurement rules, execution boundaries, release targets and acceptance checks.
- Created the milestone plan and a managed worktree on `codex/first-working-slice`.
- Implemented the local pilot with 10 original cases, two fixture configurations, scoped sessions, persistent anonymous mappings, rubric reviews, validated evidence, drafts, finalization and export.
- Passed 16 backend tests and five browser workflow tests; built the production frontend. Browser coverage includes reviewer-link initialization, partial/legacy draft recovery, and preserving form input after an actual API validation rejection.
- Inspected desktop and 390-pixel review layouts, with no page-width overflow at that mobile viewport.
- Added setup instructions, locally bundled fonts/license notices, and a GitHub Actions verification workflow.
- Added immutable dataset/rubric versions, experiment/configuration snapshots and durable attempts with explicit budgets.
- Added a separate fixture/local-Ollama worker, atomic claims, heartbeats, expired-lease recovery, cancellation and linked explicit retries.
- Added model digest checks and local-only inventory filtering; Ollama cloud/remote entries are excluded.
- Added experiment-scoped reviewer capabilities, matched case/repetition pairs, missing-pair counts and sealed execution before review.
- Added versioned conversation evidence export/import with schema/hash/reference/evidence validation, namespace isolation and disabled execution for imported archives.
- Added the responsive Model runs workbench, creation form, history, attempt inspection, version publisher and import/export controls.
- Reproduced and fixed simultaneous first-start schema creation and hidden mobile navigation, with regression tests.
- Fixed all three material final-review findings: cancellation stays attached to an in-flight attempt even when a sibling is retried; malformed imports fail before persistence; explicitly starting a new experiment creates a new run even with unchanged settings.
- Final verification: 64 backend tests and 9 browser tests passed, production build passed, and desktop/390-pixel layouts were visually inspected. All three review fixes have regressions observed failing before their fixes and passing afterward.

## Milestone 1 review and execution decisions

- Executed the approved milestone directly with one independent whole-branch review. This kept the work in this chat; the tradeoff is fewer independent review checkpoints than a review after every task.
- Used a managed worktree and the `codex/first-working-slice` branch to isolate implementation. The tradeoff is a separate checkout to integrate later; it remains available for continued development.
- Fixed reviewer-link initialization replaying during React StrictMode, plus typed draft validation and recovery from partial or legacy malformed drafts. The new regressions failed before their corresponding fixes and passed afterward.
- Treated missing server-rejection browser coverage as a material verification gap and added a real API rejection/retry path. Existing form preservation behavior passed that check.
- Retained the explicitly approved milestone boundary: provider calls, workers, the full 50 cases/10 tasks, PostgreSQL, revisions/import, hosted reviewers, and publication remain later work. The cost is that this pilot cannot yet measure live models or run agent tasks.
- Corrected the plan's introductory architecture wording to match its detailed contract: this slice stores submitted reviews without revision editing and does not claim a versioned API route.
- No material review findings remain unresolved, and no minor findings were deferred. Automated test submissions are not human study results.

## Milestone boundaries

This milestone includes the local Ollama adapter, but no real generation smoke run has been performed. Ollama was reachable and only a cloud model was installed; it was excluded, and no models were downloaded. The separate conversation worker is implemented. Agent-task sandboxes, 50 cases, 10 validated tasks, PostgreSQL, review revisions, hosted reviewers and publication remain later work. Authored fixtures and automated test submissions are not empirical human/model evaluation data.

The local owner workspace and a public fixture demonstration remain the v0.1 delivery model. Controlled hosted studies come later. The first provider is local Ollama; model installation/selection for a real smoke run and publication destination remain operational inputs.

## Milestone 2 execution decisions

- Continued directly from the already approved full design and explicit milestone authorization without another design/plan approval gate. Tradeoff: the owner might prefer a different execution method; one independent whole-branch review provided the final check.
- Reused the managed worktree on `codex/reproducible-model-runs`; later integration includes both completed milestones.
- Used an additive, transactional SQLite migration that retains the old assignment table and copies evidence once into scoped records. PostgreSQL/Alembic support remains unclaimed and requires later work.
- Replaced the proposed OpenAI adapter with the owner's selected local Ollama adapter. Other providers require separate later adapters.
- Imported open collections become read-only closed archives because their exported mappings have been revealed; pending drafts are preserved as abandoned rather than misrepresented as blind new work.
- Retained the approved milestone scope after final review: agent execution, automated graders, expansion to 50 cases/10 tasks, review revisions, hosted authentication, PostgreSQL and publication remain later milestones. Cost: this conversation workbench is not yet the complete v0.1 release.
- Retained per-attempt latency and usage in the workbench; aggregate latency distributions in finalized reports remain later analysis work. Cost: users must inspect or export attempts for aggregate performance analysis.
- Did not claim empirical local-model validation: only a cloud Ollama entry was installed, so no generation or model download was performed. Cost: actual installed-model compatibility and performance still need a smoke run.

The independent reviewer reported three Important findings and no Critical or Minor findings. One fix pass addressed all three with regression tests; no findings were deferred. The feature branch is `codex/reproducible-model-runs`, based on the verified first slice. Keep the managed worktree for the next milestone; integration and public deployment remain pending.

## Milestone 3

- Added six terminal and four browser packages with reference, alternative, and plausible incorrect profiles, backed by final-state verifiers.
- Added a pinned Harbor runner, offline Docker environments, an owner task history, observable traces, hash-checked artifact downloads, and portable evidence imports.
- Validated all 30 profile outcomes in Linux CI. Additional checks cover persistence, cancellation, process and output limits, and infrastructure failures. CI retains machine-readable evidence.
- Reviewed the branch independently and addressed malformed actions, stale runtime source, evidence limits, Docker lease recovery, and usage capture on failed model actions. Runtime source and the selected container image are recorded. Rebuild the prepared images after runtime code changes.
- The workbench runs on Windows and Linux. Task execution requires Linux with Docker. The public demo runs in the browser using authored fixtures, and practice reviews are session-local. Local Ollama configuration is supported. No live model task run was performed.

## Next

1. Validate a real installed local Ollama model when available; do not mistake offline fixture verification for a live study.
2. Complete the 50-case dataset, reviewer/grader analysis, and review revisions.
3. Validate and tag the full v0.1 release.
