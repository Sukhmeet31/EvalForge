# EvalForge

A local workbench for blind response comparison and evidence-backed evaluation.

EvalForge includes the 50-case conversation dataset, ten isolated task packages, reproducible comparisons, blind review revisions, and automated grading for exact-output cases. The original ten-case sample pilot remains available.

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

To back up the pilot, stop the server and copy the complete data directory. Restore that directory and use its owner key. Model-experiment exports support portable re-import as described below. Submitted review revisions remain deferred; this milestone rejects edits instead of overwriting submitted evidence.

## Verify

```powershell
.\.venv\Scripts\python -m pytest -q
npm run build
npx playwright install chromium
npm run test:e2e
```

Browser tests start isolated servers on ports 8001 and 5174 and a separate fixture-only worker, with temporary databases and a test-only access key. Keep those ports free. Backend tests cover authorization, identity hiding, stable assignments, invalid/Unicode evidence, restart persistence, idempotency, finalization, and empty-result reporting. Browser tests exercise the complete review and export flow against the actual API.

GitHub Actions runs these checks on Linux. Initial local verification is on Windows; CI status is the evidence for Linux execution.

## Reproducible model runs

Choose **Model runs** after signing in as owner. Each experiment freezes a dataset version, rubric version, two configurations, instructions, seed, sampling parameters, repetitions, limits and application/runtime information. Publishing edited dataset/rubric JSON creates a new content-hashed version; existing experiments retain their inputs.

![Model runs workbench](docs/images/model-runs.jpg)

The first live adapter supports **installed local Ollama GGUF models**, as selected by the owner. It connects only to `http://127.0.0.1:11434`, disables proxies/redirects, checks the selected model digest before generation and rejects cloud/remote entries. It does not install Ollama, pull models, or silently fall back to fixtures. Start Ollama and install a local model separately, then refresh the model inventory. Both configurations may use the same model with different instructions or parameters.

Ollama's [generate endpoint](https://docs.ollama.com/api/generate) supplies response text, completion state and optional token/duration measurements; its [model inventory](https://docs.ollama.com/api/tags) supplies digests. This adapter requests non-streaming generation, a 32,768-token context, a bounded `num_predict`, and no thinking output. Reference answers stay in the owner record and never enter generation requests.

Run one worker from a second terminal in the same repository, using the **same `EVALFORGE_DATA_DIR`** as the server:

```powershell
# Offline authored fixtures only:
.\.venv\Scripts\python -m evalforge.worker

# Alternatively, allow actual local Ollama generation:
.\.venv\Scripts\python -m evalforge.worker --allow-live
```

`--once` processes at most one eligible attempt; `--drain` exits when no eligible work remains. The UI polls saved status every two seconds. An absent worker, unavailable model, changed digest, or missing live opt-in leaves local jobs queued. Fixture execution accepts only unchanged original case prompts/context and labels the outputs as authored.

A completed response is not a correctness grade. Empty, invalid or truncated responses are excluded from reviewable successes. A matched comparison requires successful outputs for the **same case and repetition** from both configurations. After all attempts finish or are cancelled, **Open blind collection** seals execution and creates stable A/B assignments. Missing pairs remain counted; finalization reveals identities in the report.

Reproducibility means preserved inputs, hashes, model digests, runtime and attempt lineage. Stochastic output and runtime-dependent behavior are not guaranteed to repeat byte-for-byte. Optional token counts are recorded as reported by Ollama. Cost is unknown (`null`), not an invented zero or electricity estimate.

### Limits and recovery

- One active attempt per database; 1–50 cases, two configurations, 1–3 repetitions.
- Maximum 400 attempts including retries; output cap 16–4096 tokens; request deadline 1–60 seconds; experiment elapsed limit 1–3600 seconds from first claim.
- A live call runs in a child process with a wall-clock timeout. The worker renews its durable lease; expired running leases become **interrupted**. There are no automatic retries.
- Explicit retry preserves the prior record and consumes remaining budgets. Blind collection seals execution.
- Cancellation stops queued work. An in-flight call may finish or reach its deadline; retained output is marked cancelled and excluded from comparisons. Closing the connection cannot guarantee immediate termination inside the Ollama daemon.
- Safe failure categories and possible-generation flags are retained; raw exceptions are not stored in run errors.

No installed local model was available for a real generation smoke test during this milestone. The discovered model was a cloud entry and was excluded. Offline tests verify software behavior, not live model performance.

### Portable records

After execution closes, **Export run record** saves schema `evalforge-conversations-2`: snapshots, attempts, response hashes/text, mappings, drafts and submitted evidence. **Import evidence bundle** validates schemas, hashes, lineage, references and evidence before atomically restoring namespaced records. Identical re-imports are idempotent; conflicting content for the same source ID is rejected.

Imports are inert archives and never queue execution. An imported open collection is closed locally, with pending reviews preserved as abandoned drafts; revealed mappings cannot become blind again. Imported provenance is a source claim, not independently verified local execution. Import is limited to 32 MiB. This format contains no binary artifacts or sandbox image backup. The original pilot keeps its legacy export; only model-experiment exports use this import format.

## Isolated task runs

Open **Task runs** to compare two configurations across six terminal tasks and four tasks on the bundled Contacts app. Start with the reference and plausible incorrect scripted profiles. The scored result comes from the saved outcome and verifier checks. Each attempt keeps its actions, observations, runtime information, and available artifacts.

Run the local API and worker on the same Linux machine with Docker and Compose. Use the same data directory for both processes.

```sh
python -m venv .venv
.venv/bin/python -m pip install -r requirements-agent.lock
.venv/bin/python -m pip install --no-deps -e .
.venv/bin/python -m evalforge.agent_runner --prepare
.venv/bin/python -m evalforge.agent_worker --drain
```

Each attempt runs with no external network, a read-only root filesystem, 1 CPU, 2 GiB memory and 256 PIDs. The worker only accepts repository task packages. Windows supports the workbench. Execution requires Linux. Add `--allow-live` for explicitly confirmed runs using an installed local Ollama model. Live Ollama task execution has yet to be validated.

Run `EVALFORGE_SANDBOX_TESTS=1 .venv/bin/python -m pytest tests/sandbox` after preparing the images to reproduce the Linux container checks. GitHub Actions retains validation evidence for each matrix run. Portable task evidence imports as an inert archive with artifact metadata.

## Public demo

[Open the live EvalForge demo](https://evalforge-workbench.tigersheroff6.chatgpt.site/)

The demo build uses all 50 authored release cases and the ten-task catalog. Visitors can submit and revise practice reviews, inspect earlier revisions, and compare their latest preference with the exact-output grader where a rule applies. Practice records stay in the current browser tab until reload. The static build has no owner API or task execution controls. Build it with `npx vite build --mode demo --outDir ../demo-dist`.

## Release workbench

Choose **EvalForge 50** under **Model runs** for the five-category release dataset. Both built-in response profiles are authored. Exact-output cases carry a versioned deterministic check. Finalized reports show agreement only where the grader and a reviewer both produced a usable judgment, with the scores and evidence shown together.

Reviewers can revise a submitted comparison and record why it changed. Finalized scores use the latest blind revision once. Post-reveal corrections remain in the history and leave those scores unchanged. Portable conversation exports preserve revisions and grader records, and older archives can still be imported.

The [Render Blueprint](render.yaml) deploys the authenticated React and FastAPI workbench on the free tier with an authored conversation fixture worker. SQLite uses temporary storage. Export records before a restart or redeploy. Isolated tasks and live Ollama run in the local workspace. Keep the owner key in the Render service environment. Visitors can use the public ChatGPT Sites demo without a key.

- [Approved design and analysis](docs/superpowers/specs/2026-11-11-evalforge-design.md)
- [Milestone implementation plan](docs/superpowers/plans/2026-11-11-first-working-slice.md)
- [Reproducible model runs plan](docs/superpowers/plans/2026-11-11-reproducible-model-runs.md)
- [Isolated task runs plan](docs/superpowers/plans/2026-11-12-isolated-agent-tasks.md)
- [Progress and decisions](docs/PROGRESS.md)

Third-party UI/font license texts are included in `frontend/public/licenses/` and copied into the frontend build.
