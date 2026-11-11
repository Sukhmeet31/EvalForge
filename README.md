# EvalForge

A local workbench for blind response comparison and evidence-backed evaluation.

**Milestone 1:** a working FastAPI + React pilot with 10 original conversation cases, two authored sample configurations, five rubric dimensions, persistent drafts/reviews, and an evidence report. This is the first working slice of the approved project, not the complete v0.1 release.

![EvalForge workbench](docs/images/workbench.jpg)

## What works

- Separate owner and reviewer sessions, with configuration identities excluded from reviewer APIs.
- Persisted randomized A/B placement that stays fixed across refresh and restart.
- Ratings for correctness, instruction following, clarity, helpfulness, and tone; ties and insufficient evidence are explicit choices.
- Passage evidence validated against Unicode code-point offsets, or a typed omission with an explanation.
- Autosaved drafts, explicit submission, and duplicate-request protection.
- Finalization requiring explicit abandonment of remaining comparisons before identity reveal.
- A report with visible denominators, missing reviews, descriptive scores, and JSON evidence export.

All supplied responses are **authored fixtures**, not live model output. Automated tests use temporary databases. No benchmark results, human-agreement statistics, model latency, or model costs are invented.

## Run on Windows

Tested locally with Python 3.13.17, Node 26.13.0, and Windows PowerShell. From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.lock
.\.venv\Scripts\python -m pip install --no-deps -e .
npm ci
npm run build
.\.venv\Scripts\python -m evalforge
```

Open the local URL printed by the server. The default is `http://127.0.0.1:8000`. The terminal also prints the owner access key; paste it into the sign-in form. The application binds to loopback only.

If port 8000 is occupied, set `$env:EVALFORGE_PORT = '8010'` before starting.

After setup, `./scripts/dev.ps1 -Port 8010` rebuilds the frontend and starts the application. It does not change the machine's execution policy. If your shell does not allow local scripts, use the commands above.

For frontend development, run the backend on port 8000 and `npm run dev` in another terminal. Vite proxies `/api` while preserving the browser origin. Fonts are bundled locally; the running application does not depend on Google Fonts or a model provider.

## Review the pilot

1. Sign in with the owner key and choose **Start blind review**. This replaces the owner session with a restricted reviewer session.
2. Select a case, read both responses, rate each dimension, add evidence, and explain your preference. Choose N/A where a dimension cannot be assessed.
3. Select text in a response or paste an exact quote to add passage evidence. For an omission, explain what is missing and which instruction requires it.
4. Submit the review. Drafts save automatically; wait for **All changes saved**, or select **Save draft**, before closing the browser.
5. Choose **Owner sign-in** and use the owner key again. Finalize after reviewing the cases, or explicitly abandon the remaining comparisons.
6. Inspect the report and download the JSON export. Identity reveal is irreversible for this pilot; additional blind studies need a fresh experiment/data directory.

The reviewer link works only on the same machine in this local milestone. It grants access to the pilot's review assignments and should be treated as a private capability. The local reviewer profile is a declared identity, not an authenticated remote account.

## Data and recovery

The default `.data/` directory stores SQLite records and the generated owner key. It is excluded from Git. Keep it to preserve your work. Restarting preserves reviews and A/B mappings but starts new sessions, so sign in again.

`EVALFORGE_DATA_DIR` selects a separate directory; use a new empty directory for a new independent pilot without deleting prior work. `EVALFORGE_OWNER_KEY` optionally supplies your own random key of at least 32 characters. Environment variables are read from the process; `.env` files are not loaded automatically.

To back up the pilot, stop the server and copy the complete data directory. Restore that directory and use its owner key. The JSON export contains case snapshots, mappings, ratings and evidence, but portable re-import is a later milestone. Submitted review revisions are also deferred; this slice rejects edits instead of overwriting submitted evidence.

## Verify

```powershell
.\.venv\Scripts\python -m pytest -q
npm run build
npx playwright install chromium
npm run test:e2e
```

Browser tests start isolated servers on ports 8001 and 5174, with temporary databases and a test-only access key. Keep those ports free. Backend tests cover authorization, identity hiding, stable assignments, invalid/Unicode evidence, restart persistence, idempotency, finalization, and empty-result reporting. Browser tests exercise the complete review and export flow against the actual API.

GitHub Actions runs these checks on Linux. Initial local verification is on Windows; CI status is the evidence for Linux execution.

## Planned next

The approved v0.1 target remains **50 conversation cases, 10 terminal/browser tasks, and two configurable model variants**. Later milestones add live provider adapters, immutable dataset/rubric management, an isolated task worker, tested Harbor packages, controlled browser tasks, reviewer/grader analysis, portable import, and publication.

This milestone has no live model calls, agent executor, PostgreSQL support, hosted accounts, public execution, or deployed website. The owner API is not intended for public-network exposure.

- [Approved design and analysis](docs/superpowers/specs/2026-11-11-evalforge-design.md)
- [Milestone implementation plan](docs/superpowers/plans/2026-11-11-first-working-slice.md)
- [Progress and decisions](docs/PROGRESS.md)

Third-party UI/font license texts are included in `frontend/public/licenses/` and copied into the frontend build.
