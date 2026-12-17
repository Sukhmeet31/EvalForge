import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  Beaker,
  BookOpen,
  Check,
  CheckCircle2,
  ChevronRight,
  Circle,
  ClipboardCheck,
  Copy,
  Database,
  FileChartColumn,
  FlaskConical,
  GitCompareArrows,
  KeyRound,
  LayoutDashboard,
  LockKeyhole,
  LogOut,
  ShieldCheck,
} from "lucide-react";
import { api, ApiError, errorMessage, json } from "./api";
import { Review, type ReviewHandle } from "./Review";
import { Report } from "./Report";
import { Runs } from "./Runs";
import { AgentRuns } from "./AgentRuns";
import type {
  Assignment,
  QueueItem,
  ReportData,
  Role,
  Workspace,
} from "./types";

export default function App() {
  const [role, setRole] = useState<Role | null>(null);
  const [ownerView, setOwnerView] = useState<"workspace" | "runs" | "tasks">(
    "workspace",
  );
  const [activeExperiment, setActiveExperiment] = useState("pilot-01");
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [report, setReport] = useState<ReportData | null>(null);
  const [items, setItems] = useState<QueueItem[]>([]);
  const [selected, setSelected] = useState("");
  const [assignment, setAssignment] = useState<Assignment | null>(null);
  const [finalizing, setFinalizing] = useState(false);
  const [abandon, setAbandon] = useState(false);
  const [copied, setCopied] = useState(false);
  const [temporaryStorage, setTemporaryStorage] = useState(false);
  const reviewRef = useRef<ReviewHandle>(null);
  const bootstrap = useRef<Promise<{ role: Role }> | null>(null);
  const hosted = location.hostname.endsWith(".onrender.com");

  useEffect(() => {
    void api<{ temporary_storage: boolean }>("/health")
      .then(({ temporary_storage }) => setTemporaryStorage(temporary_storage))
      .catch(() => {});
  }, []);

  useEffect(() => {
    let active = true;
    // Reuse the same authentication result when StrictMode replays effects.
    if (!bootstrap.current) {
      bootstrap.current = (async () => {
        const hashKey = location.hash.startsWith("#review=")
          ? decodeURIComponent(location.hash.slice(8))
          : null;
        if (hashKey) history.replaceState(null, "", location.pathname);
        return hashKey
          ? api<{ role: Role }>("/session", json("POST", { key: hashKey }))
          : api<{ role: Role }>("/session");
      })();
    }
    void bootstrap.current
      .then((data) => {
        if (active) setRole(data.role);
      })
      .catch((err) => {
        if (active && (!(err instanceof ApiError) || err.status !== 401))
          setError(errorMessage(err));
      })
      .finally(() => {
        if (active) setReady(true);
      });
    return () => {
      active = false;
    };
  }, []);

  async function loadWorkspace() {
    const data = await api<Workspace>(
      `/workspace?experiment_id=${encodeURIComponent(activeExperiment)}`,
    );
    setWorkspace(data);
    if (data.status === "finalized")
      setReport(
        await api<ReportData>(
          `/report?experiment_id=${encodeURIComponent(activeExperiment)}`,
        ),
      );
  }

  async function loadQueue() {
    const data = await api<{ items: QueueItem[] }>("/assignments");
    setItems(data.items);
    const remembered = sessionStorage.getItem("evalforge-comparison");
    setSelected((current) =>
      data.items.some((item) => item.id === current)
        ? current
        : data.items.find((item) => item.id === remembered)?.id ||
          data.items[0]?.id ||
          "",
    );
  }

  useEffect(() => {
    setError("");
    setAssignment(null);
    setWorkspace(null);
    setReport(null);
    if (role === "owner")
      void loadWorkspace().catch((err) => setError(errorMessage(err)));
    if (role === "reviewer")
      void loadQueue().catch((err) => setError(errorMessage(err)));
  }, [role, activeExperiment]);

  useEffect(() => {
    if (!selected || role !== "reviewer") return;
    let active = true;
    setAssignment(null);
    sessionStorage.setItem("evalforge-comparison", selected);
    void api<Assignment>(`/assignments/${selected}`)
      .then((data) => {
        if (active) setAssignment(data);
      })
      .catch((err) => {
        if (active) setError(errorMessage(err));
      });
    return () => {
      active = false;
    };
  }, [selected, role]);

  async function signIn(accessKey: string) {
    setBusy(true);
    setError("");
    try {
      const data = await api<{ role: Role }>(
        "/session",
        json("POST", { key: accessKey }),
      );
      setRole(data.role);
      setKey("");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    try {
      await reviewRef.current?.flush();
      await api("/session", { method: "DELETE" });
      setRole(null);
      setSelected("");
      setWorkspace(null);
      setReport(null);
      setError("");
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function choose(id: string) {
    try {
      await reviewRef.current?.flush();
      setSelected(id);
      setError("");
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function onSubmitted() {
    await loadQueue();
    setAssignment(await api<Assignment>(`/assignments/${selected}`));
  }

  async function finalize() {
    setBusy(true);
    setError("");
    try {
      await api(
        `/finalize?experiment_id=${encodeURIComponent(activeExperiment)}`,
        json("POST", { abandon_pending: abandon }),
      );
      setFinalizing(false);
      await loadWorkspace();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function copyReviewLink() {
    if (!workspace) return;
    try {
      await navigator.clipboard.writeText(
        `${location.origin}/#review=${encodeURIComponent(workspace.reviewer_key)}`,
      );
      setCopied(true);
    } catch {
      setError(
        "Clipboard access is unavailable. Use Start blind review on this device.",
      );
    }
  }

  const completed = items.filter((item) => item.status === "submitted").length;
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="/" aria-label="EvalForge home">
          <span className="brand-mark">
            <FlaskConical size={23} />
          </span>
          <span>
            evalforge<span className="brand-dot">.</span>
          </span>
        </a>
        <div className="workspace-tag">
          <span className="workspace-initial">S</span>
          <div>
            Personal workspace<small>LOCAL DEVELOPMENT</small>
          </div>
          <LockKeyhole size={13} />
        </div>
        <div className="nav-label">EVALUATION</div>
        <nav aria-label="Workspace navigation">
          <button
            className={`nav-item ${role !== "reviewer" && ownerView === "workspace" ? "active" : ""}`}
            aria-label="Overview"
            disabled={role === "reviewer"}
            onClick={() => {
              setActiveExperiment("pilot-01");
              setOwnerView("workspace");
            }}
          >
            <LayoutDashboard size={18} />
            <span>Overview</span>
            {role !== "reviewer" && ownerView === "workspace" && (
              <span className="nav-dot" />
            )}
          </button>
          {role === "owner" && (
            <button
              className={`nav-item ${ownerView === "runs" ? "active" : ""}`}
              aria-label="Model runs"
              onClick={() => setOwnerView("runs")}
            >
              <Beaker size={18} />
              <span>Model runs</span>
              {ownerView === "runs" && <span className="nav-dot" />}
            </button>
          )}
          {role === "owner" && (
            <button
              className={`nav-item ${ownerView === "tasks" ? "active" : ""}`}
              aria-label="Task runs"
              onClick={() => setOwnerView("tasks")}
            >
              <ShieldCheck size={18} />
              <span>Task runs</span>
              {ownerView === "tasks" && <span className="nav-dot" />}
            </button>
          )}
          <div className={`nav-item ${role === "reviewer" ? "active" : ""}`}>
            <GitCompareArrows size={18} />
            <span>Blind review</span>
            {role === "reviewer" && (
              <span className="nav-count">{items.length - completed}</span>
            )}
          </div>
          <div className="nav-item">
            <FileChartColumn size={18} />
            <span>Evidence report</span>
            {report && <Check size={14} />}
          </div>
        </nav>
        <div className="sidebar-note">
          <ShieldCheck size={22} />
          <h3>Evidence over impressions.</h3>
          <p>
            Blind comparisons. Explicit criteria. Judgments you can inspect.
          </p>
        </div>
        <div className="sidebar-bottom">
          <span className="connection-dot" />
          <div>
            Local workspace<small>Milestone 02 · reproducible runs</small>
          </div>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div className="breadcrumb">
            Workspace <ChevronRight size={13} />
            <span>
              {role === "reviewer"
                ? "Blind review"
                : ownerView === "runs"
                  ? "Model runs"
                  : ownerView === "tasks"
                    ? "Task runs"
                    : report
                      ? "Report"
                      : "Overview"}
            </span>
          </div>
          <div className="topbar-right">
            <span className="local-pill">
              <span />{" "}
              {location.hostname.endsWith(".onrender.com")
                ? "Hosted workspace"
                : "Local workspace"}
            </span>
            {role && (
              <button className="text-button" onClick={() => void signOut()}>
                <LogOut size={15} />
                <span>
                  {role === "reviewer" ? "Owner sign-in" : "Sign out"}
                </span>
              </button>
            )}
          </div>
        </header>
        <main
          className={`main-content ${role === "reviewer" ? "review-page" : ""}`}
        >
          {temporaryStorage && (
            <div className="notice" role="status">
              This free workspace uses temporary storage. Export experiments and
              reviews before a restart or redeploy clears them.
            </div>
          )}
          {!ready ? (
            <div className="loading" role="status">
              Opening your workspace…
            </div>
          ) : !role ? (
            <div className="welcome-layout">
              <div className="welcome-copy">
                <div className="eyebrow">THE EVALUATION WORKBENCH</div>
                <h1>
                  Good judgments.
                  <br />
                  <span>Visible evidence.</span>
                </h1>
                <p>
                  A focused workspace for comparing model responses, applying a
                  rubric, and understanding why one answer works better.
                </p>
                <div className="welcome-features">
                  <span>
                    <GitCompareArrows size={17} /> Blind by design
                  </span>
                  <span>
                    <ClipboardCheck size={17} /> Evidence-backed
                  </span>
                  <span>
                    <Database size={17} />{" "}
                    {temporaryStorage
                      ? "Temporary storage"
                      : hosted
                        ? "Workspace storage"
                        : "Saved locally"}
                  </span>
                </div>
                <div className="welcome-footnote">
                  <Beaker size={19} />
                  <p>
                    {hosted
                      ? "Compare authored responses on 50 original cases. Isolated task execution and local Ollama are available from the local workspace."
                      : "Start with ten pilot cases, or create an experiment from 50 original cases with authored responses or local Ollama."}
                  </p>
                </div>
              </div>
              <section className="login-card">
                <span className="login-icon">
                  <KeyRound size={24} />
                </span>
                <h2>Open your workspace</h2>
                <p>
                  {hosted
                    ? "Use the owner key from the Render environment or a reviewer key shared by the owner."
                    : "Use the owner key printed by the local server, or a reviewer key shared by the owner."}
                </p>
                <form
                  onSubmit={(event) => {
                    event.preventDefault();
                    void signIn(key);
                  }}
                >
                  <label>
                    Access key
                    <input
                      type="password"
                      value={key}
                      onChange={(event) => setKey(event.target.value)}
                      autoComplete="off"
                      placeholder="Paste your access key"
                      required
                    />
                  </label>
                  <button className="button primary" disabled={busy}>
                    {busy ? "Opening…" : "Open workspace"}
                    <ArrowRight size={17} />
                  </button>
                </form>
                <div className="login-privacy">
                  <LockKeyhole size={14} />{" "}
                  {hosted
                    ? "Access is limited to workspace members with a key."
                    : "Your reviews stay in this local workspace."}
                </div>
                {hosted && (
                  <p>
                    <a href="https://evalforge-workbench.tigersheroff6.chatgpt.site/">
                      Try the public demo without a key
                    </a>
                  </p>
                )}
              </section>
            </div>
          ) : role === "owner" ? (
            ownerView === "tasks" ? (
              <AgentRuns />
            ) : ownerView === "runs" ? (
              <Runs
                onReview={signIn}
                onWorkspace={(id) => {
                  setActiveExperiment(id);
                  setOwnerView("workspace");
                }}
              />
            ) : report ? (
              <Report data={report} />
            ) : workspace ? (
              <>
                <div className="page-heading">
                  <div>
                    <div className="eyebrow">YOUR EVALUATION WORKSPACE</div>
                    <h1>Make every judgment count.</h1>
                    <p>
                      Compare carefully. Capture the evidence. Keep the context.
                    </p>
                  </div>
                  <span className="badge outlined">
                    <Beaker size={14} />{" "}
                    {activeExperiment === "pilot-01"
                      ? "Sample pilot"
                      : "Experiment review"}
                  </span>
                </div>
                <div className="stat-grid">
                  <div className="stat">
                    <span>Assigned comparisons</span>
                    <strong>
                      {workspace.total}
                      <small>cases</small>
                    </strong>
                    <div className="stat-foot">
                      <Database size={14} /> {workspace.dataset_version}
                    </div>
                  </div>
                  <div className="stat">
                    <span>Reviews submitted</span>
                    <strong data-testid="submitted-count">
                      {workspace.submitted}
                    </strong>
                    <div className="stat-foot">
                      <ClipboardCheck size={14} /> {workspace.pending} ready for
                      review
                    </div>
                  </div>
                  <div className="stat">
                    <span>Rubric dimensions</span>
                    <strong>
                      5<small>criteria</small>
                    </strong>
                    <div className="stat-foot">
                      <BookOpen size={14} /> Version {workspace.rubric_version}
                    </div>
                  </div>
                </div>
                <div className="overview-grid">
                  <section className="experiment-card">
                    <div className="experiment-top">
                      <span className="eyebrow">
                        ACTIVE EXPERIMENT / BLIND COLLECTION
                      </span>
                      <span className="badge green">
                        <span className="status-dot" /> Open for review
                      </span>
                    </div>
                    <h2>Everyday reasoning</h2>
                    <p>
                      Small tasks. Meaningful differences.
                      <br />
                      {workspace.total} matched comparisons with a fixed rubric.
                    </p>
                    <div className="experiment-tags">
                      <span>Blind pairwise</span>
                      <span>2 configurations</span>
                      <span>Rubric v{workspace.rubric_version}</span>
                    </div>
                    <div className="progress-heading">
                      <span>Review progress</span>
                      <strong>
                        {workspace.submitted} / {workspace.total}
                      </strong>
                    </div>
                    <progress
                      value={workspace.submitted}
                      max={workspace.total || 1}
                    />
                    <div className="experiment-actions">
                      <button
                        className="button primary"
                        disabled={busy || workspace.total === 0}
                        onClick={() => void signIn(workspace.reviewer_key)}
                      >
                        Start blind review
                        <ArrowRight size={17} />
                      </button>
                      <button
                        className="button secondary"
                        onClick={() => void copyReviewLink()}
                      >
                        <Copy size={16} />
                        {copied ? "Link copied" : "Copy reviewer link"}
                      </button>
                    </div>
                    <div className="sample-note">
                      <Beaker size={16} />
                      <span>
                        <strong>
                          {workspace.provenance === "authored_fixtures"
                            ? "Authored sample data."
                            : "Local model responses."}
                        </strong>{" "}
                        {workspace.provenance === "authored_fixtures"
                          ? "No live model measurements."
                          : "Review the response against the supplied evidence."}
                      </span>
                    </div>
                  </section>
                  <section className="panel protocol-card">
                    <div className="section-label">
                      <ShieldCheck size={17} /> THE REVIEW PROTOCOL
                    </div>
                    <h3>
                      A clear path from
                      <br />
                      response to evidence.
                    </h3>
                    <ol className="protocol-list">
                      <li>
                        <span>01</span>
                        <div>
                          <strong>Compare without identities</strong>
                          <p>
                            A/B positions are randomized once and stay fixed for
                            your review.
                          </p>
                        </div>
                      </li>
                      <li>
                        <span>02</span>
                        <div>
                          <strong>Ground your judgment</strong>
                          <p>
                            Rate five dimensions. Cite a passage or identify a
                            specific omission.
                          </p>
                        </div>
                      </li>
                      <li>
                        <span>03</span>
                        <div>
                          <strong>Close, then reveal</strong>
                          <p>
                            Finalize the experiment to inspect identities,
                            counts, and evidence.
                          </p>
                        </div>
                      </li>
                    </ol>
                  </section>
                </div>
                <div className="two-columns">
                  <section className="panel scope-card">
                    <div className="section-label">
                      <Database size={16} /> COMPARISON COVERAGE
                    </div>
                    <h3>Everyday evaluation, deliberately small.</h3>
                    <p>
                      Instruction following, reasoning, evidence grounding,
                      ambiguity, conversation constraints, and Unicode text
                      handling.
                    </p>
                    <span className="badge neutral">
                      {workspace.total} pairs · {workspace.missing_pairs || 0}{" "}
                      missing pairs
                    </span>
                  </section>
                  <section className="panel close-card">
                    <div className="section-label">
                      <FileChartColumn size={16} /> READY TO INSPECT RESULTS?
                    </div>
                    <h3>Close collection before revealing identities.</h3>
                    <p>
                      Unreviewed comparisons remain visible in the report. They
                      never count as wins or failures.
                    </p>
                    <button
                      className="text-button teal"
                      onClick={() => {
                        setFinalizing(true);
                        setAbandon(false);
                      }}
                    >
                      Finalize experiment <ArrowRight size={15} />
                    </button>
                  </section>
                </div>
              </>
            ) : (
              <div className="loading" role="status">
                Loading the experiment…
              </div>
            )
          ) : (
            <>
              <div className="page-heading">
                <div>
                  <div className="eyebrow">
                    BLIND COLLECTION / PAIRWISE EVALUATION
                  </div>
                  <h1>Blind review</h1>
                  <p>
                    Read both responses. Let the evidence guide your judgment.
                  </p>
                </div>
                <span className="badge outlined">
                  <Beaker size={14} />{" "}
                  {assignment?.provenance === "live_provider"
                    ? "Model-generated responses"
                    : "Authored sample data"}
                </span>
              </div>
              <div className="review-layout">
                <aside className="queue-panel">
                  <div className="queue-heading">
                    <span>REVIEW QUEUE</span>
                    <strong>
                      {completed}/{items.length}
                    </strong>
                  </div>
                  <progress value={completed} max={items.length || 1} />
                  <div className="queue-items">
                    {items.map((item) => (
                      <button
                        key={item.id}
                        className={`queue-item ${item.id === selected ? "selected" : ""}`}
                        onClick={() => void choose(item.id)}
                        aria-current={item.id === selected ? "step" : undefined}
                      >
                        <span className="queue-number">
                          {String(item.ordinal).padStart(2, "0")}
                        </span>
                        <span>
                          <strong>{item.title}</strong>
                          <small>{item.category}</small>
                        </span>
                        {item.status === "submitted" ? (
                          <CheckCircle2 size={15} className="teal" />
                        ) : item.status === "abandoned" ? (
                          <span className="muted">—</span>
                        ) : (
                          <Circle size={12} />
                        )}
                      </button>
                    ))}
                  </div>
                  <div className="queue-note">
                    <LockKeyhole size={14} /> Identities stay hidden throughout
                    review.
                  </div>
                </aside>
                {assignment ? (
                  <Review
                    ref={reviewRef}
                    key={assignment.id}
                    item={assignment}
                    onSubmitted={onSubmitted}
                  />
                ) : (
                  <div className="loading" role="status">
                    {items.length
                      ? "Loading comparison…"
                      : "No matched response pairs are available in this collection."}
                  </div>
                )}
              </div>
            </>
          )}
          {error && (
            <div className="error-message app-error" role="alert">
              {error}
            </div>
          )}
          <footer className="page-footer">
            <span>EvalForge · Evidence-backed evaluation</span>
            <span>Local workspace / v0.1-dev</span>
          </footer>
        </main>
      </div>
      {finalizing && workspace && (
        <div className="modal-backdrop">
          <section
            className="modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="finalize-title"
          >
            <div className="eyebrow">CLOSE BLIND COLLECTION</div>
            <h2 id="finalize-title">Finalize this experiment?</h2>
            <p>
              This closes further reviews and reveals configuration identities
              in the owner report. The existing evidence remains saved.
            </p>
            {workspace.pending > 0 && (
              <label className="check-label">
                <input
                  type="checkbox"
                  checked={abandon}
                  onChange={(event) => setAbandon(event.target.checked)}
                />
                Abandon the remaining {workspace.pending} comparisons
              </label>
            )}
            <p className="footnote">
              Finalization is irreversible. Create another model experiment for
              a new blind collection.
            </p>
            <div className="modal-actions">
              <button
                className="button secondary"
                disabled={busy}
                onClick={() => setFinalizing(false)}
              >
                Keep reviewing
              </button>
              <button
                className="button primary"
                disabled={busy || (workspace.pending > 0 && !abandon)}
                onClick={() => void finalize()}
              >
                Finalize and reveal
              </button>
            </div>
            {error && (
              <div role="alert" className="error-message">
                {error}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
