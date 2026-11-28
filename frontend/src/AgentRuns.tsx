import { useEffect, useRef, useState } from "react";
import {
  ArrowDownToLine,
  FileUp,
  Plus,
  RefreshCw,
  ShieldCheck,
  Terminal,
} from "lucide-react";
import { api, errorMessage, json } from "./api";
import type { AgentRun, AgentSummary, TaskPackage } from "./agentTypes";
import type { ModelInventory } from "./runTypes";

const closed = new Set([
  "succeeded",
  "model_failed",
  "infrastructure_error",
  "cancelled",
  "interrupted",
]);
export function AgentRuns() {
  const [catalog, setCatalog] = useState<TaskPackage[]>([]);
  const [capability, setCapability] = useState<{
    available: boolean;
    message: string;
  } | null>(null);
  const [inventory, setInventory] = useState<ModelInventory | null>(null);
  const [history, setHistory] = useState<AgentSummary[]>([]);
  const [selected, setSelected] = useState("");
  const [run, setRun] = useState<AgentRun | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [title, setTitle] = useState(
    "Terminal + browser · controlled comparison",
  );
  const [taskIds, setTaskIds] = useState(["paid-orders", "create-contact"]);
  const [source, setSource] = useState<"scripted" | "ollama">("scripted");
  const [configs, setConfigs] = useState([
    {
      name: "Configuration 01",
      model: "reference",
      instructions: "",
      temperature: "0.2",
      seed: "42",
    },
    {
      name: "Configuration 02",
      model: "incorrect",
      instructions: "",
      temperature: "0.2",
      seed: "42",
    },
  ]);
  const [limits, setLimits] = useState({
    repetitions: "1",
    max_attempts: "40",
    max_steps: "20",
    tool_timeout_seconds: "15",
    agent_timeout_seconds: "120",
    max_elapsed_seconds: "3600",
    max_output_tokens: "1024",
  });
  const [confirmed, setConfirmed] = useState(false);
  const creation = useRef({ fingerprint: "", id: "" });
  const fileInput = useRef<HTMLInputElement>(null);
  const localModels = inventory?.models.filter((m) => m.local) || [];

  async function refresh() {
    const [tasks, available, models, records] = await Promise.all([
      api<{ items: TaskPackage[] }>("/tasks"),
      api<{ available: boolean; message: string }>("/agent-capabilities"),
      api<ModelInventory>("/providers/ollama"),
      api<{ items: AgentSummary[] }>("/agent-runs"),
    ]);
    setCatalog(tasks.items);
    setCapability(available);
    setInventory(models);
    setHistory(records.items.reverse());
  }
  useEffect(() => {
    void refresh().catch((e) => setError(errorMessage(e)));
  }, []);
  useEffect(() => {
    if (!selected) return;
    let active = true;
    const update = async () => {
      try {
        const record = await api<AgentRun>(`/agent-runs/${selected}`);
        if (active) setRun(record);
      } catch (e) {
        if (active) setError(errorMessage(e));
      }
    };
    void update();
    const timer = window.setInterval(update, 2500);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [selected]);

  async function act(operation: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await operation();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  function show(record: AgentRun) {
    setRun(record);
    setSelected(record.id);
  }
  async function create() {
    if (!taskIds.length) throw new Error("Select at least one task.");
    const body = {
      title,
      task_ids: taskIds,
      repetitions: Number(limits.repetitions),
      confirm_live: confirmed,
      configurations: configs.map((c, i) => ({
        ...c,
        id: `config-${i + 1}`,
        provider: source,
        model_digest:
          source === "ollama"
            ? localModels.find((m) => m.name === c.model)?.digest
            : null,
        temperature: Number(c.temperature),
        seed: Number(c.seed),
        think: false,
        max_output_tokens: Number(limits.max_output_tokens),
      })),
      limits: Object.fromEntries(
        Object.entries(limits)
          .filter(([k]) => !["repetitions", "max_output_tokens"].includes(k))
          .map(([k, v]) => [k, Number(v)]),
      ),
    };
    const fingerprint = JSON.stringify(body);
    if (creation.current.fingerprint !== fingerprint)
      creation.current = { fingerprint, id: crypto.randomUUID() };
    show(
      await api<AgentRun>(
        "/agent-runs",
        json("POST", { ...body, request_id: creation.current.id }),
      ),
    );
    creation.current = { fingerprint: "", id: "" };
    await refresh();
  }
  async function mutate(path: string) {
    if (!run) return;
    show(
      await api<AgentRun>(`/agent-runs/${run.id}/${path}`, json("POST", {})),
    );
    await refresh();
  }
  async function download(path: string, name: string) {
    const response = await fetch(`/api${path}`, { credentials: "same-origin" });
    if (!response.ok) {
      const body = await response.json();
      throw new Error(body.detail || "Evidence download failed.");
    }
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  async function importFile(file: File) {
    if (file.size > 32 * 1024 * 1024)
      throw new Error("Evidence bundles must be at most 32 MiB.");
    show(
      await api<AgentRun>(
        "/agent-import",
        json("POST", JSON.parse(await file.text())),
      ),
    );
    await refresh();
  }
  const active = run?.trials.some((t) => !closed.has(t.status));

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">ACTION → OBSERVATION → VERIFIED OUTCOME</div>
          <h1>Isolated task runs</h1>
          <p>
            Compare agents on original tasks. Inspect what changed and how it
            was verified.
          </p>
        </div>
        <span className="badge outlined">
          <ShieldCheck size={14} /> Controlled environments
        </span>
      </div>
      {error && (
        <div className="error-banner" role="alert">
          {error}
        </div>
      )}
      <div className="run-steps">
        <span>01 · Choose tasks</span>
        <span>02 · Set limits</span>
        <span>03 · Run a worker</span>
        <span>04 · Inspect evidence</span>
      </div>
      <div className="run-layout">
        <aside className="panel run-history">
          <div className="section-label">TASK HISTORY</div>
          <button
            className="button secondary"
            disabled={busy}
            onClick={() => {
              setSelected("");
              setRun(null);
              creation.current = { fingerprint: "", id: "" };
            }}
          >
            <Plus size={15} /> New task run
          </button>
          <button
            className="button secondary"
            disabled={busy}
            onClick={() => fileInput.current?.click()}
          >
            <FileUp size={15} /> Import evidence
          </button>
          <input
            ref={fileInput}
            hidden
            type="file"
            accept="application/json,.json"
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (file) void act(() => importFile(file));
            }}
          />
          {history.map((item) => (
            <button
              key={item.id}
              className={`run-history-item ${selected === item.id ? "selected" : ""}`}
              onClick={() => {
                setRun(null);
                setSelected(item.id);
              }}
            >
              <strong>{item.title}</strong>
              <small>
                {item.status} ·{" "}
                {item.imported
                  ? "Imported archive"
                  : item.provenance === "scripted"
                    ? "Scripted validation"
                    : "Local Ollama"}
              </small>
            </button>
          ))}
          {!history.length && (
            <p className="footnote">Your saved task runs will appear here.</p>
          )}
        </aside>
        <div className="run-main">
          <section className="panel task-runtime">
            <Terminal size={20} />
            <div>
              <strong>
                {capability
                  ? capability.available
                    ? "Runtime prerequisites available"
                    : "Runtime setup required"
                  : "Checking runtime"}
              </strong>
              <p>
                {capability?.message || "Checking the execution environment."}
              </p>
              <p className="footnote">
                Queueing saves a plan. A separately started Linux worker
                executes it. Each attempt uses a fresh container with no
                external network.
              </p>
            </div>
            <button
              className="icon-button"
              aria-label="Refresh runtime"
              onClick={() => void act(refresh)}
              disabled={busy}
            >
              <RefreshCw size={16} />
            </button>
          </section>
          {!selected ? (
            <form
              className="panel run-create"
              onSubmit={(e) => {
                e.preventDefault();
                void act(create);
              }}
            >
              <div>
                <div className="eyebrow">NEW COMPARISON</div>
                <h2>Choose the work. Bound the run.</h2>
              </div>
              <label>
                Task run title
                <input
                  required
                  maxLength={120}
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                />
              </label>
              <fieldset className="task-catalog">
                <legend>
                  Original task packages · {catalog.length} available
                </legend>
                {catalog.map((task) => (
                  <label className="task-choice" key={task.id}>
                    <input
                      type="checkbox"
                      checked={taskIds.includes(task.id)}
                      onChange={(e) =>
                        setTaskIds((ids) =>
                          e.target.checked
                            ? [...ids, task.id]
                            : ids.filter((id) => id !== task.id),
                        )
                      }
                    />
                    <span>
                      <strong>{task.title}</strong>
                      <small>
                        {task.family} · {task.category}
                      </small>
                    </span>
                  </label>
                ))}
              </fieldset>
              <label>
                Agent source
                <select
                  value={source}
                  onChange={(e) => {
                    const next = e.target.value as typeof source;
                    setSource(next);
                    setConfirmed(false);
                    setConfigs(
                      configs.map((c, i) => ({
                        ...c,
                        model:
                          next === "scripted"
                            ? i
                              ? "incorrect"
                              : "reference"
                            : localModels[0]?.name || "",
                      })),
                    );
                  }}
                >
                  <option value="scripted">Scripted validation profiles</option>
                  <option value="ollama">Local Ollama models</option>
                </select>
              </label>
              <p className="footnote">
                {source === "scripted"
                  ? "Authored action sequences validate the task harness. Their scores are not model performance measurements."
                  : "Local model calls use the installed model digest. No cloud fallback. Live performance has not been validated in development."}
              </p>
              {source === "ollama" && !localModels.length && (
                <div className="notice">
                  {inventory?.message} Install local models in the worker
                  environment before queueing a live run.
                </div>
              )}
              <div className="run-form-grid configuration-inputs">
                {configs.map((c, index) => (
                  <fieldset key={index}>
                    <legend>Configuration {index + 1}</legend>
                    <label>
                      Name
                      <input
                        required
                        maxLength={120}
                        value={c.name}
                        onChange={(e) =>
                          setConfigs(
                            configs.map((old, i) =>
                              i === index
                                ? { ...old, name: e.target.value }
                                : old,
                            ),
                          )
                        }
                      />
                    </label>
                    <label>
                      {source === "scripted" ? "Profile" : "Installed model"}
                      <select
                        required
                        value={c.model}
                        onChange={(e) =>
                          setConfigs(
                            configs.map((old, i) =>
                              i === index
                                ? { ...old, model: e.target.value }
                                : old,
                            ),
                          )
                        }
                      >
                        {source === "scripted" ? (
                          <>
                            <option value="reference">
                              Reference solution
                            </option>
                            <option value="alternative">
                              Alternative correct solution
                            </option>
                            <option value="incorrect">
                              Plausible incorrect solution
                            </option>
                          </>
                        ) : (
                          <>
                            <option value="">Select a local model</option>
                            {localModels.map((m) => (
                              <option key={m.digest} value={m.name}>
                                {m.name}
                              </option>
                            ))}
                          </>
                        )}
                      </select>
                    </label>
                    {source === "ollama" && (
                      <>
                        <label>
                          Instructions
                          <textarea
                            rows={3}
                            maxLength={12000}
                            value={c.instructions}
                            onChange={(e) =>
                              setConfigs(
                                configs.map((old, i) =>
                                  i === index
                                    ? { ...old, instructions: e.target.value }
                                    : old,
                                ),
                              )
                            }
                          />
                        </label>
                        <div className="run-form-grid">
                          <label>
                            Temperature
                            <input
                              type="number"
                              min="0"
                              max="2"
                              step="0.1"
                              required
                              value={c.temperature}
                              onChange={(e) =>
                                setConfigs(
                                  configs.map((old, i) =>
                                    i === index
                                      ? { ...old, temperature: e.target.value }
                                      : old,
                                  ),
                                )
                              }
                            />
                          </label>
                          <label>
                            Seed
                            <input
                              type="number"
                              min="0"
                              max="2147483647"
                              required
                              value={c.seed}
                              onChange={(e) =>
                                setConfigs(
                                  configs.map((old, i) =>
                                    i === index
                                      ? { ...old, seed: e.target.value }
                                      : old,
                                  ),
                                )
                              }
                            />
                          </label>
                        </div>
                      </>
                    )}
                  </fieldset>
                ))}
              </div>
              <details>
                <summary>Execution limits</summary>
                <div className="run-form-grid task-limits">
                  {(
                    [
                      ["repetitions", "Repetitions", 1, 3],
                      ["max_attempts", "Total attempt budget", 1, 120],
                      ["max_steps", "Actions per attempt", 1, 40],
                      [
                        "tool_timeout_seconds",
                        "Seconds per action or model call",
                        5,
                        30,
                      ],
                      [
                        "agent_timeout_seconds",
                        "Agent seconds per attempt",
                        15,
                        300,
                      ],
                      ["max_elapsed_seconds", "Run elapsed seconds", 30, 7200],
                      [
                        "max_output_tokens",
                        "Output tokens per model call",
                        16,
                        4096,
                      ],
                    ] as const
                  ).map(([key, label, min, max]) => (
                    <label key={key}>
                      {label}
                      <input
                        type="number"
                        required
                        min={min}
                        max={max}
                        value={limits[key]}
                        onChange={(e) =>
                          setLimits({ ...limits, [key]: e.target.value })
                        }
                      />
                    </label>
                  ))}
                </div>
              </details>
              <div className="worker-guide">
                <Terminal size={18} />
                <div>
                  Start the worker in your configured Linux environment.
                  <code>
                    python -m evalforge.agent_worker --drain
                    {source === "ollama" ? " --allow-live" : ""}
                  </code>
                </div>
              </div>
              {source === "ollama" && (
                <label className="check-label">
                  <input
                    required
                    type="checkbox"
                    checked={confirmed}
                    onChange={(e) => setConfirmed(e.target.checked)}
                  />{" "}
                  I confirm these local models and execution limits.
                </label>
              )}
              <div className="run-actions">
                <button
                  className="button primary"
                  disabled={
                    busy ||
                    !catalog.length ||
                    (source === "ollama" && !localModels.length)
                  }
                >
                  Queue task run
                </button>
                <span className="footnote">
                  {taskIds.length * 2 * Number(limits.repetitions)} scheduled
                  attempts · 1 CPU · 2 GiB · one active attempt
                </span>
              </div>
            </form>
          ) : run ? (
            <section className="panel run-detail">
              <div>
                <div className="eyebrow">
                  {run.imported
                    ? "IMPORTED ARCHIVE · SOURCE NOT INDEPENDENTLY VERIFIED"
                    : run.provenance === "scripted"
                      ? "SCRIPTED VALIDATION · NOT MODEL PERFORMANCE"
                      : "LOCAL OLLAMA RUN"}
                </div>
                <h2>{run.title}</h2>
                <p className="footnote">
                  {new Date(run.created_at).toLocaleString()} · {run.status}
                </p>
              </div>
              <div className="task-score">
                <strong>
                  {run.metrics.passed} / {run.metrics.valid_verifications}{" "}
                  verified attempts passed
                </strong>
                <span>
                  {run.metrics.failed} verified failures ·{" "}
                  {run.metrics.invalid_or_pending} pending or invalid outcomes
                </span>
                <small>
                  {run.metrics.attempts} attempts across{" "}
                  {run.metrics.scheduled_slots} scheduled slots. Retries remain
                  separate attempts in these counts.
                </small>
              </div>
              <div className="run-actions">
                <button
                  className="button secondary"
                  disabled={busy || active}
                  onClick={() =>
                    void act(() =>
                      download(
                        `/agent-runs/${run.id}/export`,
                        `evalforge-tasks-${run.id}.json`,
                      ),
                    )
                  }
                >
                  <ArrowDownToLine size={15} /> Export evidence
                </button>
                {!run.imported && active && (
                  <button
                    className="button secondary"
                    disabled={busy}
                    onClick={() => void act(() => mutate("cancel"))}
                  >
                    Cancel remaining attempts
                  </button>
                )}
              </div>
              <details>
                <summary>Immutable inputs and environment</summary>
                <p className="footnote task-hash">
                  Snapshot {run.snapshot_hash}
                </p>
                <pre className="task-json">
                  {JSON.stringify(run.snapshot, null, 2)}
                </pre>
              </details>
              {run.trials.map((trial) => {
                const task = run.snapshot.tasks.find(
                  (t) => t.id === trial.task_id,
                );
                const config = run.snapshot.configurations.find(
                  (c) => c.id === trial.config_id,
                );
                const latest = !run.trials.some(
                  (t) =>
                    t.task_id === trial.task_id &&
                    t.config_id === trial.config_id &&
                    t.repetition === trial.repetition &&
                    t.attempt > trial.attempt,
                );
                return (
                  <article className="task-attempt" key={trial.id}>
                    <div className="task-attempt-heading">
                      <div>
                        <h3>{task?.title || trial.task_id}</h3>
                        <p>
                          {config?.name} · repetition {trial.repetition} ·
                          attempt {trial.attempt}
                        </p>
                      </div>
                      <span className={`run-status ${trial.status}`}>
                        {trial.status}
                      </span>
                    </div>
                    <p>
                      {trial.data.verification
                        ? trial.data.verification.passed
                          ? "Verified pass"
                          : "Verified failure"
                        : "No valid verifier outcome"}
                      {trial.data.error_category
                        ? ` · ${trial.data.error_category.replaceAll("_", " ")}`
                        : ""}
                      {trial.data.cancel_requested && trial.status === "running"
                        ? " · cancellation requested"
                        : ""}
                    </p>
                    {trial.data.verification && (
                      <ul className="task-checks">
                        {Object.entries(trial.data.verification.checks).map(
                          ([name, passed]) => (
                            <li key={name}>
                              {passed ? "✓" : "×"} {name.replaceAll("_", " ")}
                            </li>
                          ),
                        )}
                      </ul>
                    )}
                    <div className="footnote">
                      {trial.data.elapsed_ms === null
                        ? "Duration unavailable"
                        : `${(trial.data.elapsed_ms / 1000).toFixed(1)} seconds`}{" "}
                      ·{" "}
                      {trial.data.usage
                        ? `${trial.data.usage.total_tokens} reported tokens`
                        : "Token usage unavailable"}{" "}
                      · Cost unavailable
                      {trial.data.possibly_incurred_usage
                        ? " · usage may have occurred before interruption"
                        : ""}
                    </div>
                    {trial.data.previous_attempt_id && (
                      <p className="footnote task-hash">
                        Retries attempt {trial.data.previous_attempt_id}
                      </p>
                    )}
                    <details>
                      <summary>
                        Observable actions · {trial.data.trace.length} steps
                      </summary>
                      {trial.data.trace.length ? (
                        trial.data.trace.map((step) => (
                          <div className="task-step" key={step.step}>
                            <strong>
                              Step {step.step} · {step.action.type}
                            </strong>
                            <pre>{JSON.stringify(step.action, null, 2)}</pre>
                            <pre>{step.observation.text}</pre>
                            <small>
                              Exit {step.observation.exit_code}
                              {step.observation.truncated
                                ? " · output truncated"
                                : ""}
                            </small>
                          </div>
                        ))
                      ) : (
                        <p className="footnote">
                          No observable actions were recorded.
                        </p>
                      )}
                    </details>
                    <details>
                      <summary>Runtime and artifact evidence</summary>
                      <pre className="task-json">
                        {JSON.stringify(trial.data.runtime, null, 2)}
                      </pre>
                      {trial.data.artifacts.map((artifact) => (
                        <div className="task-artifact" key={artifact.name}>
                          <strong>{artifact.name}</strong>
                          <small>
                            {artifact.size.toLocaleString()} bytes · SHA-256{" "}
                            {artifact.sha256}
                          </small>
                          {artifact.available ? (
                            <button
                              className="button secondary"
                              disabled={busy}
                              onClick={() =>
                                void act(() =>
                                  download(
                                    `/agent-runs/${run.id}/artifacts/${trial.id}/${artifact.name}`,
                                    artifact.name,
                                  ),
                                )
                              }
                            >
                              Download {artifact.name}
                            </button>
                          ) : (
                            <span className="footnote">
                              File unavailable · hash retained; bundles omit
                              file contents.
                            </span>
                          )}
                        </div>
                      ))}
                    </details>
                    {!run.imported && latest && closed.has(trial.status) && (
                      <button
                        className="button secondary"
                        disabled={busy}
                        onClick={() =>
                          void act(() => mutate(`retry/${trial.id}`))
                        }
                      >
                        Retry this attempt
                      </button>
                    )}
                  </article>
                );
              })}
            </section>
          ) : (
            <section className="panel run-detail">
              Loading recorded evidence…
            </section>
          )}
        </div>
      </div>
    </>
  );
}
