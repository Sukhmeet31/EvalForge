import { ArrowDownToLine, CheckCircle2, Info } from "lucide-react";
import { dimensions, type ReportData } from "./types";
import { useState } from "react";

export function Report({ data }: { data: ReportData }) {
  const [category, setCategory] = useState("");
  const [onlyDisagreements, setOnlyDisagreements] = useState(false);
  const categories = [
    ...new Set(data.grading.items.map((item) => item.category)),
  ].sort();
  const visibleGrades = data.grading.items.filter(
    (item) =>
      (item.human || item.automated) &&
      (!category || item.category === category) &&
      (!onlyDisagreements || item.agreement === false),
  );
  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">EXPERIMENT / FINALIZED</div>
          <h1>Results with context</h1>
          <p>Every judgment has a denominator. Every result has a source.</p>
        </div>
        <a
          className="button secondary"
          href={`/api/export?experiment_id=${encodeURIComponent(data.experiment_id)}`}
          download
        >
          <ArrowDownToLine size={17} /> Export evidence
        </a>
      </div>
      <div className="notice">
        <Info size={18} />
        <div>
          <strong>
            {data.imported
              ? "Imported evidence archive"
              : data.provenance === "authored_fixtures"
                ? "Demonstration results"
                : "Local model comparison"}
          </strong>
          <p>
            {data.provenance === "authored_fixtures"
              ? "These are judgments of authored sample responses. They do not measure live model performance."
              : "These judgments apply to the recorded local model outputs, cases, and settings."}{" "}
            {data.missing_pairs} of {data.scheduled_pairs} scheduled pairs were
            unavailable and excluded from preference rates.
          </p>
        </div>
      </div>
      <section className="panel">
        <h2>Reviewer and automated grading</h2>
        <p>
          <strong>
            {data.grading.agreements} agreements and{" "}
            {data.grading.disagreements} disagreements
          </strong>{" "}
          across {data.grading.overlap} comparisons with both judgments.
        </p>
        <p className="footnote">
          {data.grading.graded} graded · {data.grading.ungraded} without an
          exact-output rule · {data.grading.version}. The grader checks the
          specified output. Human reviews cover the full rubric.
        </p>
        <div className="run-actions">
          <label>
            Category{" "}
            <select
              value={category}
              onChange={(event) => setCategory(event.target.value)}
            >
              <option value="">All categories</option>
              {categories.map((name) => (
                <option key={name}>{name}</option>
              ))}
            </select>
          </label>
          <label>
            <input
              type="checkbox"
              checked={onlyDisagreements}
              onChange={(event) => setOnlyDisagreements(event.target.checked)}
            />{" "}
            Disagreements only
          </label>
          <a
            className="button secondary"
            href={`/api/report.csv?experiment_id=${encodeURIComponent(data.experiment_id)}`}
            download
          >
            Export grading CSV
          </a>
        </div>
        {!visibleGrades.length && <p>No judgments match these filters.</p>}
        {visibleGrades.map((item) => (
          <details key={item.id} className="notice">
            <summary>
              {item.title} · Repetition {item.repetition} · Reviewer{" "}
              {item.human ?? "unavailable"} · Grader{" "}
              {item.automated ?? "unavailable"}
            </summary>
            {item.rationale && <p>Reviewer rationale: {item.rationale}</p>}
            {item.expected !== null && (
              <div>
                <p>
                  Expected output: <code>{item.expected}</code>
                </p>
                <p>
                  A {item.checks?.A ? "passed" : "failed"} · B{" "}
                  {item.checks?.B ? "passed" : "failed"}
                </p>
                <p>A: {item.outputs?.A}</p>
                <p>B: {item.outputs?.B}</p>
              </div>
            )}
            <ul>
              {item.evidence.map((entry, index) => (
                <li key={index}>
                  {entry.side}: {entry.quote ? `“${entry.quote}” ` : ""}
                  {entry.note}
                </li>
              ))}
            </ul>
          </details>
        ))}
      </section>
      <div className="stat-grid">
        <div className="stat">
          <span>Submitted reviews</span>
          <strong data-testid="report-submitted">{data.submitted}</strong>
          <small>of {data.total} assigned comparisons</small>
        </div>
        <div className="stat">
          <span>Explicitly unreviewed</span>
          <strong data-testid="report-abandoned">{data.abandoned}</strong>
          <small>Excluded from preference rates</small>
        </div>
        <div className="stat">
          <span>Decisive judgments</span>
          <strong>{data.decisive_reviews}</strong>
          <small>
            {data.outcomes.tie} ties · {data.outcomes.insufficient_evidence}{" "}
            insufficient
          </small>
        </div>
      </div>
      <section className="panel">
        <div className="panel-heading">
          <div>
            <span className="eyebrow">PREFERENCE / IDENTITIES REVEALED</span>
            <h2>What the reviews support</h2>
          </div>
          <CheckCircle2 size={22} className="teal" />
        </div>
        <div className="configuration-grid">
          {data.configurations.map((config) => (
            <div className="configuration" key={config.id}>
              <span className="eyebrow">{config.id}</span>
              <h3>{config.name}</h3>
              <p>{config.source}</p>
              <div className="win-value">
                {config.win_share === null
                  ? "—"
                  : `${Math.round(config.win_share * 100)}%`}
                <span>decisive win share</span>
              </div>
              <small>
                {config.wins} wins / {data.decisive_reviews} decisive reviews
              </small>
            </div>
          ))}
        </div>
        <p className="footnote">
          Ties and insufficient-evidence judgments are reported separately. A
          dash means there is no valid denominator.
        </p>
      </section>
      <section className="panel">
        <div className="panel-heading">
          <div>
            <span className="eyebrow">RUBRIC / DESCRIPTIVE SCORES</span>
            <h2>Dimension by dimension</h2>
          </div>
        </div>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Dimension</th>
                {data.configurations.map((config) => (
                  <th key={config.id}>{config.name}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {dimensions.map((dimension) => (
                <tr key={dimension}>
                  <th>{dimension.replaceAll("_", " ")}</th>
                  {data.configurations.map((config) => (
                    <td key={config.id}>
                      {config.ratings[dimension].mean?.toFixed(1) ?? "—"}{" "}
                      <small> / 5 · n={config.ratings[dimension].count}</small>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <div className="two-columns">
        <section className="panel">
          <h3>What is not measured yet</h3>
          <ul className="plain-list">
            <li>Reviewer agreement — one declared local reviewer</li>
            <li>
              Attempt latency and token usage are shown in model runs when
              available; cost remains unknown.
            </li>
            <li>Agent task outcomes are available in Task runs.</li>
            <li>Statistical significance — no inferential claims</li>
          </ul>
        </section>
        <section className="panel">
          <h3>Reproducibility record</h3>
          <dl className="metadata">
            <div>
              <dt>Dataset</dt>
              <dd>{data.dataset_version}</dd>
            </div>
            <div>
              <dt>Rubric</dt>
              <dd>v{data.rubric_version}</dd>
            </div>
            <div>
              <dt>Closed</dt>
              <dd>{new Date(data.finalized_at).toLocaleString()}</dd>
            </div>
          </dl>
          <p className="footnote">
            Full version hashes, response text, mappings, and submitted evidence
            are included in the JSON export.
          </p>
        </section>
      </div>
    </>
  );
}
