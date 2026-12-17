import { useState } from "react";
import {
  ChartNoAxesColumn,
  ClipboardCheck,
  FlaskConical,
  Terminal,
} from "lucide-react";
import casesJson from "../../backend/evalforge/data/release-cases.json?raw";
import "./demo.css";

type Fixture = {
  id: string;
  title: string;
  category: string;
  prompt: string;
  context: string;
  reference: string;
  responses: Record<"fixture-precise" | "fixture-flawed", string>;
};
type Task = { title: string; family: string; category: string };
type Preference = "Response A" | "Response B" | "Tie" | "Insufficient evidence";
type Revision = { preference: Preference; rationale: string; reason: string };
type View = "review" | "grader" | "tasks";

const cases: Fixture[] = JSON.parse(casesJson);
const categories = [...new Set(cases.map((item) => item.category))];
const preferences: Preference[] = [
  "Response A",
  "Response B",
  "Tie",
  "Insufficient evidence",
];
const tabs = [
  { id: "review", label: "Blind review", icon: ClipboardCheck },
  { id: "grader", label: "Grader comparisons", icon: ChartNoAxesColumn },
  { id: "tasks", label: "Task catalog", icon: Terminal },
] as const;

const packages = import.meta.glob<Task>("../../benchmarks/tasks/*/task.json", {
  eager: true,
  import: "default",
});
const instructions = import.meta.glob<string>(
  "../../benchmarks/tasks/*/instruction.md",
  { eager: true, query: "?raw", import: "default" },
);
const tasks = Object.entries(packages).map(([path, task]) => ({
  ...task,
  id: path.split("/").at(-2)!,
  instruction: instructions[path.replace("task.json", "instruction.md")],
}));

// Match exact-output-v1 on the authored fixtures. Open-ended cases remain ungraded.
function compareFixture(item: Fixture, position: number) {
  const ordered = [
    item.responses["fixture-precise"],
    item.responses["fixture-flawed"],
  ];
  const responses = position % 2 ? ordered.reverse() : ordered;
  const expected = item.reference
    .split("\n", 1)[0]
    .match(/^Exact output: (.+)$/)?.[1]
    .trim();
  if (!expected) return { responses, grade: null };
  const checks = responses.map((response) => response.trim() === expected);
  const preferred: Preference =
    checks[0] === checks[1] ? "Tie" : checks[0] ? "Response A" : "Response B";
  return { responses, grade: { expected, checks, preferred } };
}
const fixtures = cases.map(compareFixture);

export default function PublicDemo() {
  const [view, setView] = useState<View>("review");
  const [index, setIndex] = useState(0);
  const [preference, setPreference] = useState<Preference | "">("");
  const [rationale, setRationale] = useState("");
  const [reason, setReason] = useState("");
  const [editing, setEditing] = useState(false);
  const [history, setHistory] = useState<Record<string, Revision[]>>({});
  const [taskId, setTaskId] = useState("paid-orders");
  const current = cases[index];
  const task = tasks.find((item) => item.id === taskId)!;
  const { responses, grade } = fixtures[index];
  const revisions = history[current.id] ?? [];
  const latest = revisions.at(-1);
  const gradedCount = fixtures.filter((fixture) => fixture.grade).length;
  const comparisons = cases.flatMap((item, position) => {
    const latestPreference = history[item.id]?.at(-1)?.preference;
    const expectedPreference = fixtures[position].grade?.preferred;
    return latestPreference &&
      latestPreference !== "Insufficient evidence" &&
      expectedPreference
      ? [latestPreference === expectedPreference]
      : [];
  });
  const canSubmit =
    preference && rationale.trim() && (!latest || reason.trim());

  function selectCase(position: number) {
    setIndex(position);
    setPreference("");
    setRationale("");
    setReason("");
    setEditing(false);
  }

  function revise() {
    if (!latest) return;
    setPreference(latest.preference);
    setRationale(latest.rationale);
    setReason("");
    setEditing(true);
  }

  return (
    <main className="demo-shell">
      <header className="demo-header">
        <strong>
          <FlaskConical size={22} /> EvalForge
        </strong>
        <span>Public demo</span>
      </header>
      <div className="page-heading">
        <div>
          <h1>Evaluation workbench</h1>
          <p>
            Explore 50 cases, revise a practice review, and compare it with an
            automated grader.
          </p>
        </div>
      </div>
      <nav className="run-actions" aria-label="Demo sections">
        {tabs.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            className={`button ${view === id ? "primary" : "secondary"}`}
            aria-pressed={view === id}
            onClick={() => setView(id)}
          >
            <Icon size={16} /> {label}
          </button>
        ))}
      </nav>
      {view !== "tasks" && (
        <section className="panel demo-panel">
          <div className="demo-picker">
            <label>
              Sample case
              <select
                value={index}
                onChange={(event) => selectCase(Number(event.target.value))}
              >
                {categories.map((category) => (
                  <optgroup key={category} label={category}>
                    {cases.map((item, position) =>
                      item.category === category ? (
                        <option key={item.id} value={position}>
                          {item.title}
                        </option>
                      ) : null,
                    )}
                  </optgroup>
                ))}
              </select>
            </label>
            <span className="footnote">
              Case {index + 1} of {cases.length}
            </span>
          </div>
          <p className="footnote">
            Responses are authored fixtures. Practice reviews stay in this tab
            until you reload.
          </p>
          <div>
            <p className="demo-category">{current.category}</p>
            <h2>{current.title}</h2>
            <p>{current.prompt}</p>
            <p>{current.context}</p>
          </div>
          <div className="demo-comparison">
            {responses.map((response, position) => (
              <article key={position}>
                <h3>Response {position === 0 ? "A" : "B"}</h3>
                <p>{response}</p>
              </article>
            ))}
          </div>

          {view === "review" &&
            (latest && !editing ? (
              <div className="task-score">
                <strong role="status">
                  {revisions.length === 1
                    ? "Practice review complete"
                    : "Practice revision saved"}
                </strong>
                <span>{latest.preference}</span>
                <p>{latest.rationale}</p>
                <div className="run-actions">
                  <button className="button secondary" onClick={revise}>
                    Revise practice review
                  </button>
                  <button
                    className="button secondary"
                    onClick={() => setView("grader")}
                  >
                    Compare with grader
                  </button>
                </div>
              </div>
            ) : (
              <form
                className="demo-panel"
                onSubmit={(event) => {
                  event.preventDefault();
                  if (!canSubmit || !preference) return;
                  const record = {
                    preference,
                    rationale: rationale.trim(),
                    reason: reason.trim(),
                  };
                  setHistory((previous) => ({
                    ...previous,
                    [current.id]: [...(previous[current.id] ?? []), record],
                  }));
                  setEditing(false);
                }}
              >
                <label>
                  Preference
                  <select
                    required
                    value={preference}
                    onChange={(event) =>
                      setPreference(event.target.value as Preference | "")
                    }
                  >
                    <option value="">Choose a preference</option>
                    {preferences.map((value) => (
                      <option key={value}>{value}</option>
                    ))}
                  </select>
                </label>
                <label>
                  Evidence and rationale
                  <textarea
                    required
                    maxLength={2000}
                    rows={3}
                    value={rationale}
                    onChange={(event) => setRationale(event.target.value)}
                    placeholder="Explain which part of the response supports your judgment."
                  />
                </label>
                {editing && (
                  <label>
                    Reason for revision
                    <input
                      required
                      maxLength={1000}
                      value={reason}
                      onChange={(event) => setReason(event.target.value)}
                    />
                  </label>
                )}
                <div className="run-actions">
                  <button className="button primary" disabled={!canSubmit}>
                    {editing ? "Save revision" : "Submit practice review"}
                  </button>
                  {editing && (
                    <button
                      type="button"
                      className="button secondary"
                      onClick={() => setEditing(false)}
                    >
                      Cancel
                    </button>
                  )}
                </div>
              </form>
            ))}

          {view === "grader" && (
            <div className="demo-panel">
              <div className="task-score">
                <strong>
                  {gradedCount} of {cases.length} cases have an exact-output
                  rule
                </strong>
                <span>
                  {comparisons.length > 0
                    ? `Agreement in ${comparisons.filter(Boolean).length} of ${comparisons.length} comparable practice reviews`
                    : "Submit a practice review on a graded case to compare judgments."}
                </span>
              </div>
              <div>
                <h3>Reviewer and grader</h3>
                <p>
                  Your latest practice preference:{" "}
                  {latest?.preference ?? "Unreviewed"}
                </p>
                {latest && <p>{latest.rationale}</p>}
                {grade ? (
                  <>
                    <p>
                      Grader preference: <strong>{grade.preferred}</strong>
                    </p>
                    <p>
                      Expected output: <code>{grade.expected}</code>
                    </p>
                    <p>
                      A {grade.checks[0] ? "passed" : "failed"} · B{" "}
                      {grade.checks[1] ? "passed" : "failed"}
                    </p>
                    {latest &&
                      latest.preference !== "Insufficient evidence" && (
                        <p>
                          {latest.preference === grade.preferred
                            ? "Your preference agrees with the grader."
                            : "Your preference differs from the grader."}
                        </p>
                      )}
                    <p className="footnote">
                      The exact-output grader checks the specified text. It has
                      no rubric for tone or helpfulness.
                    </p>
                  </>
                ) : (
                  <>
                    <p>
                      No automated grade is available for this open-ended case.
                    </p>
                    <p>{current.reference}</p>
                  </>
                )}
              </div>
            </div>
          )}

          {latest && (
            <details className="demo-history" open={revisions.length > 1}>
              <summary>Revision history ({revisions.length})</summary>
              <ol>
                {revisions.map((revision, position) => (
                  <li key={position}>
                    <strong>
                      Revision {position + 1} · {revision.preference}
                    </strong>
                    <p>{revision.rationale}</p>
                    {revision.reason && (
                      <p>Reason for revision: {revision.reason}</p>
                    )}
                  </li>
                ))}
              </ol>
            </details>
          )}
        </section>
      )}

      {view === "tasks" && (
        <section className="panel demo-panel">
          <label>
            Original task
            <select
              value={taskId}
              onChange={(event) => setTaskId(event.target.value)}
            >
              {tasks.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.title}
                </option>
              ))}
            </select>
          </label>
          <div>
            <p className="demo-category">
              {task.family} · {task.category}
            </p>
            <h2>{task.title}</h2>
            <p>{task.instruction}</p>
          </div>
          <p>
            Run tasks from the local owner workspace. Each attempt gets a fresh
            Linux container with no external network.
          </p>
          <div className="task-score">
            <strong>How a verifier grades an outcome</strong>
            <p>
              For paid orders, the verifier reads the saved summary, checks the
              total and order IDs, and confirms that the input file is intact.
            </p>
            <p>
              A summary containing only paid orders passes. A summary that also
              counts a pending order fails.
            </p>
          </div>
        </section>
      )}
    </main>
  );
}
