# EvalForge progress

## Current stage

Milestone 1 implemented and independently reviewed, 11 November 2026. Both material findings were reproduced and fixed with regression tests. The complete first release is still in development.

## Confirmed decisions

- Build EvalForge from the supplied brief; other projects in that file are outside scope.
- The owner selected FastAPI and React and approved the detailed design on 11 November 2026.
- Keep the owner informed through milestones; publish after the first version is finished and verified.
- Do not add an assistant as a co-author. Git commits use the owner's verified GitHub identity and noreply address.
- Repository: https://github.com/Sukhmeet31/EvalForge (private during development).

## Completed

- Analyzed the brief, researched evaluation tools, created the repository, and linked the checkout.
- Wrote and independently reviewed the design, including measurement rules, execution boundaries, release targets and acceptance checks.
- Created the milestone plan and a managed worktree on `codex/first-working-slice`.
- Implemented the local pilot with 10 original cases, two fixture configurations, scoped sessions, persistent anonymous mappings, rubric reviews, validated evidence, drafts, finalization and export.
- Passed 16 backend tests and five browser workflow tests; built the production frontend. Browser coverage includes reviewer-link initialization, partial/legacy draft recovery, and preserving form input after an actual API validation rejection.
- Inspected desktop and 390-pixel review layouts, with no page-width overflow at that mobile viewport.
- Added setup instructions, locally bundled fonts/license notices, and a GitHub Actions verification workflow.

## Review and execution decisions

- Executed the approved milestone directly with one independent whole-branch review. This kept the work in this chat; the tradeoff is fewer independent review checkpoints than a review after every task.
- Used a managed worktree and the `codex/first-working-slice` branch to isolate implementation. The tradeoff is a separate checkout to integrate later; it remains available for continued development.
- Fixed reviewer-link initialization replaying during React StrictMode, plus typed draft validation and recovery from partial or legacy malformed drafts. The new regressions failed before their corresponding fixes and passed afterward.
- Treated missing server-rejection browser coverage as a material verification gap and added a real API rejection/retry path. Existing form preservation behavior passed that check.
- Retained the explicitly approved milestone boundary: provider calls, workers, the full 50 cases/10 tasks, PostgreSQL, revisions/import, hosted reviewers, and publication remain later work. The cost is that this pilot cannot yet measure live models or run agent tasks.
- Corrected the plan's introductory architecture wording to match its detailed contract: this slice stores submitted reviews without revision editing and does not claim a versioned API route.
- No material review findings remain unresolved, and no minor findings were deferred. Automated test submissions are not human study results.

## Milestone boundaries

This offline slice does not yet include live models, an agent worker, 50 cases, 10 validated tasks, PostgreSQL, review revisions, portable import, hosted reviewers, or publication. Authored fixtures and automated test submissions are not empirical human/model evaluation data.

The local owner workspace and a public fixture demonstration remain the v0.1 delivery model. Controlled hosted studies come later. Provider choices, paid-run budgets, and publication destination will be settled at the relevant milestone.

## Next

1. Add reproducible model experiments with immutable configuration snapshots and an explicit run budget.
2. Add isolated execution and original verified terminal/browser tasks.
3. Expand to the approved release target, validate it, and publish.
