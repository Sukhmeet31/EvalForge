import { useEffect, useRef, useState } from "react";
import {
  ArrowDownToLine,
  ArrowRight,
  Beaker,
  CheckCircle2,
  Clock3,
  Database,
  FileUp,
  Layers3,
  Play,
  Plus,
  RefreshCw,
  Square,
  Terminal,
} from "lucide-react";
import { api, errorMessage, json } from "./api";
import type {
  CatalogEntry,
  ExperimentRun,
  ModelInventory,
  RunSummary,
} from "./runTypes";

type Props = {
  onReview: (key: string) => Promise<void>;
  onWorkspace: (id: string) => void;
};
const initialConfigs = [
  {
    id: "config-one",
    name: "Configuration 01",
    model: "precise",
    instructions: "Answer carefully using only the supplied information.",
    temperature: "0.2",
    seed: "42",
  },
  {
    id: "config-two",
    name: "Configuration 02",
    model: "flawed",
    instructions: "Give a concise and useful answer.",
    temperature: "0.7",
    seed: "42",
  },
];

export function Runs({ onReview, onWorkspace }: Props) {
  const [catalog, setCatalog] = useState<CatalogEntry[]>([]);
  const [inventory, setInventory] = useState<ModelInventory | null>(null);
  const [items, setItems] = useState<RunSummary[]>([]);
  const [selected, setSelected] = useState("");
  const [run, setRun] = useState<ExperimentRun | null>(null);
  const [creating, setCreating] = useState(true);
  const [title, setTitle] = useState("Everyday reasoning · comparison");
  const [source, setSource] = useState<"fixture" | "ollama">("ollama");
  const [datasetId, setDatasetId] = useState("");
  const [rubricId, setRubricId] = useState("");
  const [count, setCount] = useState("2");
  const [repetitions, setRepetitions] = useState("1");
  const [configs, setConfigs] = useState(initialConfigs);
  const [maxAttempts, setMaxAttempts] = useState("20");
  const [tokens, setTokens] = useState("512");
  const [timeout, setTimeoutSeconds] = useState("60");
  const [elapsed, setElapsed] = useState("600");
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [versionId, setVersionId] = useState("");
  const [versionText, setVersionText] = useState("");
  const creationRequest = useRef({ fingerprint: "", id: "" });
  const fileInput = useRef<HTMLInputElement>(null);
  const dataset = catalog.find((entry) => entry.id === datasetId);
  const localModels = inventory?.models.filter((model) => model.local) || [];

  async function refresh() {
    const [versions, experiments, available] = await Promise.all([
      api<{ items: CatalogEntry[] }>("/catalog"),
      api<{ items: RunSummary[] }>("/experiments"),
      api<ModelInventory>("/providers/ollama"),
    ]);
    setCatalog(versions.items);
    setItems(experiments.items);
    setInventory(available);
    setDatasetId(
      (current) =>
        current ||
        versions.items.find(
          (entry) =>
            entry.kind === "dataset" && entry.data.name === "EvalForge 50",
        )?.id ||
        versions.items.find((entry) => entry.kind === "dataset")?.id ||
        "",
    );
    setRubricId(
      (current) =>
        current ||
        versions.items.find((entry) => entry.kind === "rubric")?.id ||
        "",
    );
  }
  useEffect(() => {
    void refresh().catch((err) => setError(errorMessage(err)));
  }, []);
  useEffect(() => {
    if (!selected) return;
    let active = true;
    const load = async () => {
      try {
        const value = await api<ExperimentRun>(`/experiments/${selected}`);
        if (active) setRun(value);
      } catch (err) {
        if (active) setError(errorMessage(err));
      }
    };
    void load();
    const timer = window.setInterval(() => void load(), 2000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [selected]);

  async function action(path: string) {
    if (!run) return;
    setBusy(true);
    setError("");
    try {
      await api(`/experiments/${run.id}/${path}`, { method: "POST" });
      setRun(await api<ExperimentRun>(`/experiments/${run.id}`));
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }
  async function create(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const configured = configs.map((config, index) => {
        const model =
          source === "fixture"
            ? index === 0
              ? "precise"
              : "flawed"
            : config.model;
        return {
          ...config,
          model,
          provider: source,
          model_digest:
            source === "ollama"
              ? localModels.find((entry) => entry.name === model)?.digest
              : null,
          temperature:
            config.temperature === "" ? null : Number(config.temperature),
          seed: Number(config.seed),
          think: false,
        };
      });
      const body = {
        title,
        dataset_id: datasetId,
        rubric_id: rubricId,
        case_ids:
          dataset?.data.cases
            ?.slice(0, Number(count))
            .map((entry) => entry.id) || [],
        configurations: configured,
        repetitions: Number(repetitions),
        confirm_live: source === "ollama" && confirmed,
        limits: {
          max_attempts: Number(maxAttempts),
          max_output_tokens: Number(tokens),
          request_timeout_seconds: Number(timeout),
          max_elapsed_seconds: Number(elapsed),
        },
      };
      const fingerprint = JSON.stringify(body);
      if (creationRequest.current.fingerprint !== fingerprint)
        creationRequest.current = { fingerprint, id: crypto.randomUUID() };
      const created = await api<ExperimentRun>(
        "/experiments",
        json("POST", { ...body, request_id: creationRequest.current.id }),
      );
      setRun(created);
      setSelected(created.id);
      setCreating(false);
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }
  async function importFile(file?: File) {
    if (!file) return;
    setBusy(true);
    setError("");
    try {
      if (file.size > 32 * 1024 * 1024)
        throw new Error("Choose a JSON evidence bundle smaller than 32 MiB.");
      const imported = await api<ExperimentRun>(
        "/import",
        json("POST", JSON.parse(await file.text())),
      );
      setRun(imported);
      setSelected(imported.id);
      setCreating(false);
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  }
  function editConfig(index: number, field: string, value: string) {
    setConfigs((old) =>
      old.map((config, position) =>
        position === index ? { ...config, [field]: value } : config,
      ),
    );
  }
  const waiting =
    !!run &&
    run.trials.some((trial) => ["queued", "running"].includes(trial.status));
  return (
    <div className="runs-page">
      <div className="page-heading">
        <div>
          <div className="eyebrow">EXPERIMENTS / LOCAL EXECUTION</div>
          <h1>Reproducible model runs</h1>
          <p>Freeze the inputs. Record every attempt. Review the evidence.</p>
        </div>
        <button
          className="button primary"
          onClick={() => {
            creationRequest.current = { fingerprint: "", id: "" };
            setCreating(true);
            setError("");
          }}
        >
          <Plus size={16} /> New experiment
        </button>
      </div>
      <div className="run-steps">
        <span>
          <Layers3 size={17} /> 01 · Snapshot inputs
        </span>
        <span>
          <Play size={17} /> 02 · Run with limits
        </span>
        <span>
          <CheckCircle2 size={17} /> 03 · Review matched pairs
        </span>
      </div>
      {error && (
        <div className="error-message" role="alert">
          {error}
        </div>
      )}
      <div className="run-layout">
        <aside className="panel run-history">
          <div className="section-label">
            <Database size={16} /> EXPERIMENT HISTORY
          </div>
          {items.length === 0 && (
            <p className="muted">Your first run starts here.</p>
          )}
          {items.map((item) => (
            <button
              key={item.id}
              className={`run-history-item ${item.id === selected && !creating ? "selected" : ""}`}
              onClick={() => {
                setSelected(item.id);
                setRun(null);
                setCreating(false);
                setError("");
              }}
            >
              <strong>{item.title}</strong>
              <small>
                {item.status} · {new Date(item.created_at).toLocaleDateString()}
              </small>
            </button>
          ))}
          <label className="button secondary import-button">
            <FileUp size={16} /> Import evidence bundle
            <input
              ref={fileInput}
              type="file"
              accept="application/json,.json"
              aria-label="Import evidence bundle"
              disabled={busy}
              onChange={(event) => void importFile(event.target.files?.[0])}
            />
          </label>
          <p className="footnote">
            Imported records are read-only archives. Import never starts a model
            run.
          </p>
        </aside>
        <div className="run-main">
          {creating ? (
            <form
              className="panel run-create"
              onSubmit={(event) => void create(event)}
            >
              <div className="panel-heading">
                <div>
                  <div className="eyebrow">A NEW COMPARISON</div>
                  <h2>Define the experiment</h2>
                </div>
                <Beaker className="teal" size={24} />
              </div>
              <label>
                Experiment title
                <input
                  required
                  maxLength={150}
                  value={title}
                  onChange={(event) => setTitle(event.target.value)}
                />
              </label>
              <div className="run-form-grid">
                <label>
                  Dataset version
                  <select
                    value={datasetId}
                    onChange={(event) => setDatasetId(event.target.value)}
                  >
                    {catalog
                      .filter((entry) => entry.kind === "dataset")
                      .map((entry) => (
                        <option key={entry.id} value={entry.id}>
                          {entry.data.name} · v{entry.data.version} ·{" "}
                          {entry.hash.slice(0, 6)}
                        </option>
                      ))}
                  </select>
                </label>
                <label>
                  Rubric version
                  <select
                    value={rubricId}
                    onChange={(event) => setRubricId(event.target.value)}
                  >
                    {catalog
                      .filter((entry) => entry.kind === "rubric")
                      .map((entry) => (
                        <option key={entry.id} value={entry.id}>
                          Rubric v{entry.data.version} ·{" "}
                          {entry.hash.slice(0, 6)}
                        </option>
                      ))}
                  </select>
                </label>
                <label>
                  Cases to include
                  <input
                    type="number"
                    min="1"
                    max={dataset?.data.cases?.length || 50}
                    required
                    value={count}
                    onChange={(event) => setCount(event.target.value)}
                  />
                </label>
                <label>
                  Repetitions per case
                  <input
                    type="number"
                    min="1"
                    max="3"
                    required
                    value={repetitions}
                    onChange={(event) => setRepetitions(event.target.value)}
                  />
                </label>
              </div>
              <p className="footnote">
                Uses the first {count} cases in this immutable dataset version,
                paired across both configurations.
              </p>
              <label>
                Execution source
                <select
                  value={source}
                  onChange={(event) => {
                    const value = event.target.value as "ollama" | "fixture";
                    setSource(value);
                    setConfigs((old) =>
                      old.map((config, index) => ({
                        ...config,
                        model:
                          value === "ollama"
                            ? localModels[0]?.name || ""
                            : index === 0
                              ? "precise"
                              : "flawed",
                      })),
                    );
                  }}
                >
                  <option value="ollama">Local Ollama models</option>
                  <option value="fixture">Offline authored fixtures</option>
                </select>
              </label>
              {source === "ollama" ? (
                <div className="notice">
                  <Terminal size={19} />
                  <div>
                    <strong>
                      Only installed local models are eligible. Cloud models are
                      excluded.
                    </strong>
                    <p>{inventory?.message || "Checking local Ollama…"}</p>
                    <button
                      type="button"
                      className="text-button teal"
                      onClick={() =>
                        void refresh().catch((err) =>
                          setError(errorMessage(err)),
                        )
                      }
                    >
                      <RefreshCw size={13} /> Refresh model inventory
                    </button>
                  </div>
                </div>
              ) : (
                <div className="notice">
                  <Beaker size={19} />
                  <div>
                    <strong>Authored fixtures · no model measurements</strong>
                    <p>
                      Replays the original sample responses. Instructions and
                      sampling settings are recorded but do not change these
                      authored outputs.
                    </p>
                  </div>
                </div>
              )}
              <div className="run-form-grid configuration-inputs">
                {configs.map((config, index) => (
                  <fieldset key={config.id}>
                    <legend>
                      Configuration {String(index + 1).padStart(2, "0")}
                    </legend>
                    <label>
                      Configuration {index + 1} name
                      <input
                        value={config.name}
                        required
                        maxLength={150}
                        onChange={(event) =>
                          editConfig(index, "name", event.target.value)
                        }
                      />
                    </label>
                    {source === "ollama" ? (
                      <label>
                        Configuration {index + 1} model
                        <select
                          required
                          value={config.model}
                          onChange={(event) =>
                            editConfig(index, "model", event.target.value)
                          }
                        >
                          <option value="">Select an installed model</option>
                          {localModels.map((model) => (
                            <option
                              key={model.digest + model.name}
                              value={model.name}
                            >
                              {model.name}
                            </option>
                          ))}
                        </select>
                      </label>
                    ) : (
                      <p className="footnote">
                        {index === 0 ? "Precise" : "Flawed"} authored fixture
                      </p>
                    )}
                    <label>
                      Configuration {index + 1} instructions
                      <textarea
                        rows={3}
                        maxLength={4000}
                        value={config.instructions}
                        onChange={(event) =>
                          editConfig(index, "instructions", event.target.value)
                        }
                      />
                    </label>
                    <div className="run-form-grid">
                      <label>
                        Configuration {index + 1} temperature
                        <input
                          type="number"
                          min="0"
                          max="2"
                          step="0.1"
                          value={config.temperature}
                          onChange={(event) =>
                            editConfig(index, "temperature", event.target.value)
                          }
                        />
                      </label>
                      <label>
                        Configuration {index + 1} seed
                        <input
                          required
                          type="number"
                          min="0"
                          max="2147483647"
                          value={config.seed}
                          onChange={(event) =>
                            editConfig(index, "seed", event.target.value)
                          }
                        />
                      </label>
                    </div>
                  </fieldset>
                ))}
              </div>
              <div className="section-label">
                <Clock3 size={16} /> EXECUTION LIMITS · ONE ATTEMPT AT A TIME
              </div>
              <div className="run-form-grid">
                <label>
                  Maximum attempts
                  <input
                    required
                    type="number"
                    min="1"
                    max="400"
                    value={maxAttempts}
                    onChange={(event) => setMaxAttempts(event.target.value)}
                  />
                </label>
                <label>
                  Output tokens per attempt
                  <input
                    required
                    type="number"
                    min="16"
                    max="4096"
                    value={tokens}
                    onChange={(event) => setTokens(event.target.value)}
                  />
                </label>
                <label>
                  Request timeout (seconds)
                  <input
                    required
                    type="number"
                    min="1"
                    max="60"
                    value={timeout}
                    onChange={(event) => setTimeoutSeconds(event.target.value)}
                  />
                </label>
                <label>
                  Experiment time limit (seconds)
                  <input
                    required
                    type="number"
                    min="1"
                    max="3600"
                    value={elapsed}
                    onChange={(event) => setElapsed(event.target.value)}
                  />
                </label>
              </div>
              <p className="footnote">
                {Number(count) * 2 * Number(repetitions)} initial attempts.
                Retries consume the same attempt budget. The elapsed-time budget
                starts when the worker claims the first attempt. Ollama context:
                32,768 tokens; thinking output disabled.
              </p>
              {source === "ollama" && (
                <label className="check-label">
                  <input
                    type="checkbox"
                    checked={confirmed}
                    onChange={(event) => setConfirmed(event.target.checked)}
                    required
                  />{" "}
                  I confirm these local models and execution limits.
                </label>
              )}
              <div className="run-actions">
                <button
                  className="button primary"
                  disabled={
                    busy ||
                    !datasetId ||
                    (source === "ollama" && localModels.length === 0)
                  }
                >
                  Create experiment <ArrowRight size={16} />
                </button>
                <span className="footnote">
                  Inputs are frozen at creation. Changes belong in a new
                  experiment.
                </span>
              </div>
            </form>
          ) : run ? (
            <>
              <section className="panel run-detail">
                <div className="panel-heading">
                  <div>
                    <div className="eyebrow">
                      EXPERIMENT / {run.status.toUpperCase()}
                    </div>
                    <h2>{run.title}</h2>
                  </div>
                  <span className="badge neutral">
                    {run.trials.length} attempts
                  </span>
                </div>
                <div className="notice">
                  <Beaker size={18} />
                  <div>
                    <strong>
                      {run.imported
                        ? "Imported archive · execution disabled"
                        : run.provenance === "authored_fixtures"
                          ? "Authored fixtures · no model measurements"
                          : "Local Ollama model outputs"}
                    </strong>
                    <p>
                      {run.imported
                        ? "Source records are preserved. Import does not verify the source’s claimed provenance."
                        : "Original attempts stay in the record, including failures and explicit retries."}
                    </p>
                  </div>
                </div>
                <div className="run-counts">
                  {Object.entries(run.counts).map(([status, value]) => (
                    <span className={`run-status ${status}`} key={status}>
                      {value} {status.replaceAll("_", " ")}
                    </span>
                  ))}
                </div>
                {run.status === "preparing" && (
                  <div className="worker-guide">
                    <Terminal size={17} />
                    <div>
                      <strong>Run the worker in a second terminal</strong>
                      <code>
                        .\.venv\Scripts\python -m evalforge.worker
                        {run.provenance === "live_provider"
                          ? " --allow-live"
                          : ""}
                      </code>
                      <p>
                        Use the same repository and data directory as the
                        server. This page updates every two seconds.
                      </p>
                    </div>
                  </div>
                )}
                {run.pair_count !== undefined && (
                  <div className="run-counts">
                    <strong>{run.pair_count} matched pairs</strong>
                    <span>
                      {run.missing_pairs} missing pairs · excluded from
                      preference rates
                    </span>
                  </div>
                )}
                <div className="run-actions">
                  {run.status === "preparing" && !run.imported && (
                    <>
                      <button
                        className="button primary"
                        disabled={busy || waiting}
                        onClick={() => void action("open-review")}
                      >
                        Open blind collection <ArrowRight size={16} />
                      </button>
                      <button
                        className="button secondary"
                        disabled={busy || !waiting}
                        onClick={() => void action("cancel")}
                      >
                        <Square size={14} /> Cancel remaining work
                      </button>
                    </>
                  )}
                  {run.status === "open" && !run.imported && (
                    <button
                      className="button primary"
                      disabled={busy || !run.pair_count}
                      onClick={() => void onReview(run.reviewer_key)}
                    >
                      Review these responses <ArrowRight size={16} />
                    </button>
                  )}
                  {["open", "finalized"].includes(run.status) && (
                    <>
                      <button
                        className="button secondary"
                        onClick={() => onWorkspace(run.id)}
                      >
                        View review workspace
                      </button>
                      <a
                        className="button secondary"
                        href={`/api/experiments/${run.id}/export`}
                        download
                      >
                        <ArrowDownToLine size={16} /> Export run record
                      </a>
                    </>
                  )}
                </div>
              </section>
              <section className="panel attempt-panel">
                <div className="panel-heading">
                  <div>
                    <div className="eyebrow">DURABLE HISTORY</div>
                    <h2>Every attempt, accounted for</h2>
                  </div>
                </div>
                <div className="attempt-list">
                  {run.trials.map((trial) => (
                    <details key={trial.id} className="attempt">
                      <summary>
                        <span>
                          <strong>
                            {run.snapshot.cases.find(
                              (entry) => entry.id === trial.case_id,
                            )?.title || trial.case_id}
                          </strong>
                          <small>
                            {
                              run.snapshot.configurations.find(
                                (entry) => entry.id === trial.config_id,
                              )?.name
                            }{" "}
                            · repetition {trial.repetition} · attempt{" "}
                            {trial.attempt}
                          </small>
                        </span>
                        <span className={`run-status ${trial.status}`}>
                          {trial.status.replaceAll("_", " ")}
                        </span>
                      </summary>
                      <div className="attempt-body">
                        <div className="run-counts">
                          <span>
                            Call time:{" "}
                            {trial.data.latency_ms === undefined
                              ? "unavailable"
                              : `${Math.round(trial.data.latency_ms)} ms`}
                          </span>
                          <span>
                            Tokens:{" "}
                            {trial.data.usage?.total_tokens ?? "unavailable"}
                          </span>
                          <span>Cost: unavailable</span>
                        </div>
                        {trial.data.error_message && (
                          <p className="error-message">
                            {trial.data.error_message}
                          </p>
                        )}
                        {trial.data.possibly_incurred_usage && (
                          <p className="footnote">
                            Generation may have started even if no complete
                            response was recorded.
                          </p>
                        )}
                        {trial.data.output && (
                          <pre className="response-record">
                            {trial.data.output}
                          </pre>
                        )}
                        {run.status === "preparing" &&
                          !run.imported &&
                          [
                            "model_failed",
                            "infrastructure_error",
                            "interrupted",
                            "cancelled",
                          ].includes(trial.status) &&
                          !run.trials.some(
                            (item) =>
                              item.data.previous_attempt_id === trial.id,
                          ) && (
                            <button
                              className="button secondary"
                              disabled={busy}
                              onClick={() => void action(`retry/${trial.id}`)}
                            >
                              <RefreshCw size={14} /> Retry as a new attempt
                            </button>
                          )}
                      </div>
                    </details>
                  ))}
                </div>
              </section>
              <details className="panel snapshot-panel">
                <summary>Inspect immutable inputs and runtime</summary>
                <p className="footnote">
                  Saved settings support audit and replay. Identical text is not
                  guaranteed across model/runtime versions.
                </p>
                <pre>{JSON.stringify(run.snapshot, null, 2)}</pre>
              </details>
            </>
          ) : (
            <div className="panel loading">Loading experiment…</div>
          )}
          <details className="panel version-editor">
            <summary>Inspect or publish a dataset / rubric version</summary>
            <p>
              Publishing creates a new immutable version. Existing experiments
              retain their original inputs.
            </p>
            <label>
              Version to inspect
              <select
                value={versionId}
                onChange={(event) => {
                  setVersionId(event.target.value);
                  setVersionText(
                    JSON.stringify(
                      catalog.find((entry) => entry.id === event.target.value)
                        ?.data || {},
                      null,
                      2,
                    ),
                  );
                }}
              >
                <option value="">Choose a version</option>
                {catalog.map((entry) => (
                  <option key={entry.id} value={entry.id}>
                    {entry.kind} · {entry.data.version} ·{" "}
                    {entry.hash.slice(0, 8)}
                  </option>
                ))}
              </select>
            </label>
            {versionId && (
              <>
                <label>
                  Version JSON
                  <textarea
                    rows={12}
                    value={versionText}
                    onChange={(event) => setVersionText(event.target.value)}
                    spellCheck={false}
                  />
                </label>
                <button
                  className="button secondary"
                  type="button"
                  disabled={busy}
                  onClick={async () => {
                    setBusy(true);
                    setError("");
                    try {
                      const result = await api<CatalogEntry>(
                        "/catalog",
                        json("POST", {
                          kind: catalog.find((entry) => entry.id === versionId)
                            ?.kind,
                          data: JSON.parse(versionText),
                        }),
                      );
                      await refresh();
                      setVersionId(result.id);
                    } catch (err) {
                      setError(errorMessage(err));
                    } finally {
                      setBusy(false);
                    }
                  }}
                >
                  Publish immutable version
                </button>
              </>
            )}
          </details>
        </div>
      </div>
    </div>
  );
}
