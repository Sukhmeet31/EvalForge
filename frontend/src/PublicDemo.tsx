import { useState } from "react";
import { ClipboardCheck, FlaskConical, Terminal } from "lucide-react";
import casesJson from "../../backend/evalforge/data/cases.json?raw";
import "./demo.css";

type Fixture = { id: string; title: string; prompt: string; context: string; reference: string; responses: Record<string, string> };
type Task = { title: string; family: string; category: string };
const cases: Fixture[] = JSON.parse(casesJson);
const packages = import.meta.glob<Task>("../../benchmarks/tasks/*/task.json", { eager: true, import: "default" });
const instructions = import.meta.glob<string>("../../benchmarks/tasks/*/instruction.md", { eager: true, query: "?raw", import: "default" });
const tasks = Object.entries(packages).map(([path, task]) => ({
  ...task, id: path.split("/").at(-2)!, instruction: instructions[path.replace("task.json", "instruction.md")],
}));

export default function PublicDemo() {
  const [view, setView] = useState<"review" | "tasks">("review");
  const [index, setIndex] = useState(0);
  const [preference, setPreference] = useState("");
  const [rationale, setRationale] = useState("");
  const [submitted, setSubmitted] = useState(false);
  const [taskId, setTaskId] = useState("paid-orders");
  const current = cases[index];
  const task = tasks.find(item => item.id === taskId)!;
  const responses = Object.values(current.responses);
  if (index % 2 === 1) responses.reverse();

  return <main className="demo-shell">
    <header className="demo-header"><strong><FlaskConical size={22} /> EvalForge</strong><span>Public demo</span></header>
    <div className="page-heading"><div><h1>Evaluation workbench</h1><p>Review two sample responses side by side or explore tasks with verifiable outcomes.</p></div></div>
    <nav className="run-actions" aria-label="Demo sections">
      <button type="button" className={`button ${view === "review" ? "primary" : "secondary"}`} aria-pressed={view === "review"} onClick={() => setView("review")}><ClipboardCheck size={16} /> Blind review</button>
      <button type="button" className={`button ${view === "tasks" ? "primary" : "secondary"}`} aria-pressed={view === "tasks"} onClick={() => setView("tasks")}><Terminal size={16} /> Task catalog</button>
    </nav>
    {view === "review" ? <section className="panel demo-panel">
      <label>Sample case<select value={index} onChange={event => { setIndex(Number(event.target.value)); setPreference(""); setRationale(""); setSubmitted(false); }}>
        {cases.map((item, position) => <option key={item.id} value={position}>{item.title}</option>)}
      </select></label>
      <p className="footnote">These are authored sample responses. Your review ends when you leave or reload this page.</p>
      <div><h2>{current.title}</h2><p>{current.prompt}</p><p>{current.context}</p></div>
      <div className="demo-comparison">{responses.map((response, position) => <article key={position}><h3>Response {position === 0 ? "A" : "B"}</h3><p>{response}</p></article>)}</div>
      {submitted ? <div className="task-score" role="status"><strong>Practice review complete</strong><span>Preference: {preference}</span><span>{rationale}</span><p>{current.reference}</p><button className="button secondary" onClick={() => setSubmitted(false)}>Edit practice review</button></div>
      : <form className="demo-panel" onSubmit={event => { event.preventDefault(); if (rationale.trim()) setSubmitted(true); }}>
        <label>Preference<select required value={preference} onChange={event => setPreference(event.target.value)}><option value="">Choose a preference</option><option>Response A</option><option>Response B</option><option>Tie</option><option>Insufficient evidence</option></select></label>
        <label>Evidence and rationale<textarea required maxLength={2000} rows={3} value={rationale} onChange={event => setRationale(event.target.value)} placeholder="Explain which part of the response supports your judgment." /></label>
        <div><button className="button primary" disabled={!preference || !rationale.trim()}>Submit practice review</button></div>
      </form>}
    </section> : <section className="panel demo-panel">
      <label>Original task<select value={taskId} onChange={event => setTaskId(event.target.value)}>{tasks.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>
      <div><p className="footnote">{task.family} · {task.category}</p><h2>{task.title}</h2><p>{task.instruction}</p></div>
      <p>Run tasks from the local owner workspace. Each attempt gets a fresh Linux container with no external network.</p>
      <div className="task-score"><strong>How a verifier grades an outcome</strong><p>For paid orders, the verifier reads the saved summary, checks the total and order IDs, and confirms that the input file is intact.</p><p>A summary containing only paid orders passes. A summary that also counts a pending order fails.</p></div>
    </section>}
  </main>;
}
