import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
} from "react";
import {
  Check,
  CheckCircle2,
  CircleHelp,
  FileText,
  Quote,
  Save,
  Trash2,
} from "lucide-react";
import { api, errorMessage, json } from "./api";
import {
  dimensions,
  type Assignment,
  type Evidence,
  type ReviewForm,
  type Side,
} from "./types";

export type ReviewHandle = { flush: () => Promise<void> };
const blank = (): ReviewForm => ({
  outcome: "",
  ratings: {
    A: Object.fromEntries(
      dimensions.map((key) => [key, ""]),
    ) as ReviewForm["ratings"]["A"],
    B: Object.fromEntries(
      dimensions.map((key) => [key, ""]),
    ) as ReviewForm["ratings"]["B"],
  },
  evidence: [],
  rationale: "",
  request_id: crypto.randomUUID(),
});

function restoreForm(value: unknown): { form: ReviewForm; recovered: boolean } {
  const form = blank();
  let recovered = false;
  const record = (input: unknown): input is Record<string, unknown> =>
    typeof input === "object" && input !== null && !Array.isArray(input);
  if (value == null) return { form, recovered };
  if (!record(value)) return { form, recovered: true };
  if (value.outcome !== undefined) {
    if (
      ["A", "B", "tie", "insufficient_evidence", ""].includes(
        value.outcome as string,
      )
    )
      form.outcome = value.outcome as ReviewForm["outcome"];
    else recovered = true;
  }
  if (value.rationale !== undefined) {
    if (typeof value.rationale === "string" && value.rationale.length <= 5000)
      form.rationale = value.rationale;
    else recovered = true;
  }
  if (
    typeof value.request_id === "string" &&
    value.request_id.length >= 8 &&
    value.request_id.length <= 100
  )
    form.request_id = value.request_id;
  if (value.ratings !== undefined) {
    if (!record(value.ratings)) recovered = true;
    else
      for (const side of ["A", "B"] as Side[]) {
        const ratings = value.ratings[side];
        if (ratings === undefined) continue;
        if (!record(ratings)) {
          recovered = true;
          continue;
        }
        for (const dimension of dimensions) {
          const score = ratings[dimension];
          if (score === undefined) continue;
          if (
            score === null ||
            score === "" ||
            (typeof score === "number" &&
              Number.isInteger(score) &&
              score >= 1 &&
              score <= 5)
          )
            form.ratings[side][dimension] = score;
          else recovered = true;
        }
      }
  }
  if (value.evidence !== undefined) {
    if (!Array.isArray(value.evidence)) recovered = true;
    else
      for (const item of value.evidence) {
        if (
          !record(item) ||
          !["A", "B"].includes(item.side as string) ||
          typeof item.note !== "string" ||
          !item.note.trim() ||
          item.note.length > 5000 ||
          form.evidence.length >= 20
        ) {
          recovered = true;
          continue;
        }
        if (item.kind === "omission") {
          form.evidence.push({
            side: item.side as Side,
            kind: "omission",
            note: item.note,
          });
        } else if (
          item.kind === "passage" &&
          typeof item.quote === "string" &&
          item.quote.length > 0 &&
          item.quote.length <= 10000 &&
          typeof item.start === "number" &&
          Number.isInteger(item.start) &&
          item.start >= 0 &&
          typeof item.end === "number" &&
          Number.isInteger(item.end) &&
          item.end > item.start
        ) {
          form.evidence.push({
            side: item.side as Side,
            kind: "passage",
            note: item.note,
            quote: item.quote,
            start: item.start,
            end: item.end,
          });
        } else recovered = true;
      }
  }
  return { form, recovered };
}

export const Review = forwardRef<
  ReviewHandle,
  { item: Assignment; onSubmitted: () => Promise<void> }
>(({ item, onSubmitted }, ref) => {
  const [restored] = useState(() => restoreForm(item.review || item.draft));
  const [form, setForm] = useState<ReviewForm>(restored.form);
  const [error, setError] = useState(
    restored.recovered
      ? "Some saved draft fields could not be restored. Review the form before submitting."
      : "",
  );
  const [busy, setBusy] = useState(false);
  const [revising, setRevising] = useState(false);
  const [correctionReason, setCorrectionReason] = useState("");
  const revisionRequest = useRef("");
  const [saved, setSaved] = useState("All changes saved");
  const [side, setSide] = useState<Side>("A");
  const [kind, setKind] = useState<"passage" | "omission">("passage");
  const [quote, setQuote] = useState("");
  const [note, setNote] = useState("");
  const [selectionSpan, setSelectionSpan] = useState<{
    start: number;
    end: number;
  } | null>(null);
  const current = useRef(form);
  const lastSaved = useRef(JSON.stringify(form));
  const saveChain = useRef<Promise<void>>(Promise.resolve());
  const closed =
    !revising &&
    (item.status !== "pending" || item.experiment_status !== "open");
  const closedRef = useRef(closed);
  current.current = form;
  closedRef.current = closed;

  const flush = useCallback(async () => {
    const execute = async () => {
      if (closedRef.current || item.status !== "pending") return;
      const snapshot = current.current;
      const serialized = JSON.stringify(snapshot);
      if (serialized === lastSaved.current) return;
      setSaved("Saving draft…");
      try {
        await api(
          `/assignments/${item.id}/draft`,
          json("PUT", { data: snapshot }),
        );
        lastSaved.current = serialized;
        setSaved(
          JSON.stringify(current.current) === serialized
            ? "All changes saved"
            : "Unsaved changes",
        );
      } catch (err) {
        setSaved("Draft not saved");
        throw err;
      }
    };
    saveChain.current = saveChain.current.catch(() => {}).then(execute);
    return saveChain.current;
  }, [item.id, item.status]);
  useImperativeHandle(ref, () => ({ flush }), [flush]);

  useEffect(() => {
    if (closed || JSON.stringify(form) === lastSaved.current) return;
    setSaved("Unsaved changes");
    const timer = window.setTimeout(() => {
      void flush().catch((err) => setError(errorMessage(err)));
    }, 600);
    return () => window.clearTimeout(timer);
  }, [form, flush, closed]);

  useEffect(() => {
    const guard = (event: BeforeUnloadEvent) => {
      if (
        !closedRef.current &&
        JSON.stringify(current.current) !== lastSaved.current
      ) {
        event.preventDefault();
        event.returnValue = "";
      }
    };
    window.addEventListener("beforeunload", guard);
    return () => window.removeEventListener("beforeunload", guard);
  }, []);

  function capture(side: Side, element: HTMLParagraphElement) {
    if (closed) return;
    const selection = window.getSelection();
    if (!selection?.rangeCount || selection.isCollapsed) return;
    const range = selection.getRangeAt(0);
    if (!element.contains(range.commonAncestorContainer)) return;
    const prefix = range.cloneRange();
    prefix.selectNodeContents(element);
    prefix.setEnd(range.startContainer, range.startOffset);
    const start = Array.from(prefix.toString()).length;
    const selected = selection.toString();
    setSide(side);
    setKind("passage");
    setQuote(selected);
    setSelectionSpan({ start, end: start + Array.from(selected).length });
  }

  function addEvidence() {
    setError("");
    if (!note.trim()) {
      setError("Add an explanation for this evidence.");
      return;
    }
    let evidence: Evidence = { side, kind, note: note.trim() };
    if (kind === "passage") {
      const index = item.responses[side].indexOf(quote);
      if (!quote || index < 0) {
        setError(
          "The evidence quote must exactly match text in the selected response.",
        );
        return;
      }
      const start =
        selectionSpan?.start ??
        Array.from(item.responses[side].slice(0, index)).length;
      evidence = {
        ...evidence,
        quote,
        start,
        end: selectionSpan?.end ?? start + Array.from(quote).length,
      };
    }
    setForm({ ...form, evidence: [...form.evidence, evidence] });
    setQuote("");
    setNote("");
    setSelectionSpan(null);
  }

  async function submit() {
    setError("");
    if (!form.evidence.length) {
      setError("Add at least one piece of evidence before submitting.");
      return;
    }
    if (!form.outcome) {
      setError(
        "Choose an overall preference, a tie, or insufficient evidence.",
      );
      return;
    }
    if (
      dimensions.some(
        (key) => form.ratings.A[key] === "" || form.ratings.B[key] === "",
      )
    ) {
      setError("Rate every dimension for both responses, or choose N/A.");
      return;
    }
    if (!form.rationale.trim()) {
      setError("Explain your overall judgment.");
      return;
    }
    if (revising && !correctionReason.trim()) {
      setError("Explain why you are revising the review.");
      return;
    }
    setBusy(true);
    try {
      await flush();
      if (revising) {
        await api(
          `/assignments/${item.id}/revisions`,
          json("POST", {
            expected_revision: item.revision,
            reason: correctionReason,
            review: { ...form, request_id: revisionRequest.current },
          }),
        );
        setRevising(false);
      } else {
        await api(`/assignments/${item.id}/submit`, json("POST", form));
      }
      closedRef.current = true;
      await onSubmitted();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="review-detail">
      <div className="case-heading">
        <div>
          <div className="eyebrow">
            CASE {String(item.ordinal).padStart(2, "0")}{" "}
            <span> / {item.category}</span>
          </div>
          <h2>{item.title}</h2>
        </div>
        <span className="badge neutral">Rubric v{item.rubric.version}</span>
      </div>
      {item.status === "submitted" && !revising && (
        <div className="success-message" role="status">
          <CheckCircle2 size={18} /> <span>Review submitted</span>
          <small>Saved {new Date(item.submitted_at!).toLocaleString()}</small>
        </div>
      )}
      {item.status === "submitted" &&
        !item.read_only &&
        !revising &&
        item.revision < 10 && (
          <button
            className="button secondary"
            onClick={() => {
              revisionRequest.current = crypto.randomUUID();
              setCorrectionReason("");
              setRevising(true);
            }}
          >
            Revise review
          </button>
        )}
      {revising && (
        <div className="notice">
          {item.experiment_status === "finalized" &&
            "This post-reveal correction is recorded separately from the blind result. "}
          Revision edits are saved when submitted.{" "}
          <button
            className="text-button"
            disabled={busy}
            onClick={() => {
              setForm(restoreForm(item.review).form);
              setRevising(false);
              setError("");
            }}
          >
            Cancel revision
          </button>
        </div>
      )}
      {!!item.revision_history?.length && (
        <details className="notice">
          <summary>
            Review history ({item.revision_history.length} prior)
          </summary>
          {item.revision_history.map((entry, index) => (
            <div key={index}>
              <strong>
                Revision {index + 1} · {entry.review.outcome}
                {entry.unblinded ? " · Post-reveal" : ""}
              </strong>
              <p>{new Date(entry.submitted_at).toLocaleString()}</p>
              <p>{entry.review.rationale}</p>
              <p>Reason for correction: {entry.correction_reason}</p>
              <ul>
                {entry.review.evidence.map((evidence, position) => (
                  <li key={position}>
                    {evidence.side}:{" "}
                    {evidence.quote ? `“${evidence.quote}” ` : ""}
                    {evidence.note}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </details>
      )}
      {item.status === "abandoned" && (
        <div className="notice">
          This comparison was explicitly left unreviewed when the experiment
          closed.
        </div>
      )}
      <section className="prompt-card">
        <div className="section-label">
          <FileText size={15} /> THE CONVERSATION
        </div>
        <p>{item.prompt}</p>
        <div className="context-box">
          <strong>Provided context</strong>
          <p>{item.context}</p>
        </div>
      </section>
      <div className="section-heading">
        <h3>Compare the responses</h3>
        <span>
          <Quote size={14} /> Select a passage to cite it
        </span>
      </div>
      <div className="response-grid">
        {(["A", "B"] as Side[]).map((responseSide) => (
          <article className="response-card" key={responseSide}>
            <header>
              <div>
                <span className={`letter ${responseSide.toLowerCase()}`}>
                  {responseSide}
                </span>
                <strong>Response {responseSide}</strong>
              </div>
              <span className="muted">Identity hidden</span>
            </header>
            <p
              className="response-text"
              data-testid={`response-${responseSide}`}
              onMouseUp={(event) => capture(responseSide, event.currentTarget)}
            >
              {item.responses[responseSide]}
            </p>
          </article>
        ))}
      </div>
      <fieldset disabled={closed || busy} className="review-fields">
        <section className="panel rubric-panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">01 / SCORE</span>
              <h3>Evaluate each dimension</h3>
            </div>
            <span className="muted">1 low · 5 high · N/A unassessable</span>
          </div>
          <div className="rubric-table">
            <div className="rubric-row rubric-head">
              <span>Dimension & guidance</span>
              <span>Response A</span>
              <span>Response B</span>
            </div>
            {dimensions.map((dimension) => (
              <div className="rubric-row" key={dimension}>
                <div>
                  <strong>{item.rubric.dimensions[dimension].label}</strong>
                  <p>{item.rubric.dimensions[dimension].description}</p>
                  <details>
                    <summary>Rating anchors</summary>
                    <div className="anchors">
                      {Object.entries(
                        item.rubric.dimensions[dimension].anchors,
                      ).map(([score, description]) => (
                        <div key={score}>
                          <b>{score}</b> {description}
                        </div>
                      ))}
                    </div>
                  </details>
                </div>
                {(["A", "B"] as Side[]).map((responseSide) => (
                  <select
                    key={responseSide}
                    aria-label={`${responseSide} ${item.rubric.dimensions[dimension].label}`}
                    value={
                      form.ratings[responseSide][dimension] === null
                        ? "na"
                        : form.ratings[responseSide][dimension]
                    }
                    onChange={(event) =>
                      setForm({
                        ...form,
                        ratings: {
                          ...form.ratings,
                          [responseSide]: {
                            ...form.ratings[responseSide],
                            [dimension]:
                              event.target.value === "na"
                                ? null
                                : event.target.value === ""
                                  ? ""
                                  : Number(event.target.value),
                          },
                        },
                      })
                    }
                  >
                    <option value="">Select</option>
                    {[1, 2, 3, 4, 5].map((score) => (
                      <option value={score} key={score}>
                        {score}
                      </option>
                    ))}
                    <option value="na">N/A</option>
                  </select>
                ))}
              </div>
            ))}
          </div>
        </section>
        <section className="panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">02 / SUPPORT</span>
              <h3>Make the evidence visible</h3>
            </div>
            <span className="badge neutral">{form.evidence.length} cited</span>
          </div>
          <p className="muted">
            Cite a passage, or identify an omitted requirement. Explain how it
            supports your judgment.
          </p>
          <div className="evidence-list">
            {form.evidence.map((evidence, index) => (
              <div className="evidence-item" key={index}>
                <div>
                  <span className="badge neutral">
                    {evidence.side} · {evidence.kind}
                  </span>
                  {evidence.quote && <blockquote>{evidence.quote}</blockquote>}
                  <p>{evidence.note}</p>
                </div>
                <button
                  className="icon-button"
                  aria-label={`Remove evidence ${index + 1}`}
                  onClick={() =>
                    setForm({
                      ...form,
                      evidence: form.evidence.filter((_, i) => i !== index),
                    })
                  }
                >
                  <Trash2 size={16} />
                </button>
              </div>
            ))}
          </div>
          {!closed && (
            <>
              <div className="field-row">
                <label>
                  Response
                  <select
                    aria-label="Evidence response"
                    value={side}
                    onChange={(event) => {
                      setSide(event.target.value as Side);
                      setSelectionSpan(null);
                    }}
                  >
                    <option>A</option>
                    <option>B</option>
                  </select>
                </label>
                <label>
                  Evidence type
                  <select
                    value={kind}
                    onChange={(event) =>
                      setKind(event.target.value as "passage" | "omission")
                    }
                  >
                    <option value="passage">Passage</option>
                    <option value="omission">Omission</option>
                  </select>
                </label>
              </div>
              {kind === "passage" && (
                <label>
                  Exact quote
                  <textarea
                    value={quote}
                    onChange={(event) => {
                      setQuote(event.target.value);
                      setSelectionSpan(null);
                    }}
                    placeholder="Select text above or paste an exact quote…"
                    rows={2}
                  />
                </label>
              )}
              <label>
                Evidence explanation
                <textarea
                  value={note}
                  onChange={(event) => setNote(event.target.value)}
                  placeholder={
                    kind === "omission"
                      ? "What is missing, and which instruction requires it?"
                      : "What does this passage show?"
                  }
                  rows={2}
                />
              </label>
              <button className="button secondary small" onClick={addEvidence}>
                <Quote size={15} /> Add evidence
              </button>
            </>
          )}
        </section>
        <section className="panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">03 / DECIDE</span>
              <h3>Your overall judgment</h3>
            </div>
            <CircleHelp size={18} className="muted" />
          </div>
          <div className="verdict-options">
            {(
              [
                { value: "A", label: "Prefer A" },
                { value: "B", label: "Prefer B" },
                { value: "tie", label: "Tie" },
                {
                  value: "insufficient_evidence",
                  label: "Insufficient evidence",
                },
              ] as const
            ).map((choice) => (
              <label
                key={choice.value}
                className={form.outcome === choice.value ? "selected" : ""}
              >
                <input
                  type="radio"
                  name="outcome"
                  value={choice.value}
                  checked={form.outcome === choice.value}
                  onChange={() => setForm({ ...form, outcome: choice.value })}
                />
                {choice.label}
              </label>
            ))}
          </div>
          <label>
            Overall rationale
            <textarea
              value={form.rationale}
              onChange={(event) =>
                setForm({ ...form, rationale: event.target.value })
              }
              placeholder="Explain the tradeoff. Connect your choice to the evidence."
              rows={3}
            />
          </label>
        </section>
      </fieldset>
      {error && (
        <div className="error-message" role="alert">
          {error}
        </div>
      )}
      {!closed && (
        <div className="submission-bar">
          {revising && (
            <label>
              Reason for revision{" "}
              <input
                maxLength={1000}
                value={correctionReason}
                onChange={(event) => setCorrectionReason(event.target.value)}
              />
            </label>
          )}
          <span className="save-state" role="status">
            <Check size={15} />
            {revising ? "Revision in progress" : saved}
          </span>
          <div>
            {!revising && (
              <button
                className="button secondary"
                disabled={busy}
                onClick={() =>
                  void flush().catch((err) => setError(errorMessage(err)))
                }
              >
                <Save size={15} /> Save draft
              </button>
            )}
            <button
              className="button primary"
              disabled={busy}
              onClick={() => void submit()}
            >
              {busy
                ? "Submitting…"
                : revising
                  ? "Submit revision"
                  : "Submit review"}
              <Check size={16} />
            </button>
          </div>
        </div>
      )}
    </div>
  );
});
