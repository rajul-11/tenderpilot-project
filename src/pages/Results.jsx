import { useEffect, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import Banner from "../Components/Banner";
import StatusChip from "../Components/StatusChip";
import EvidencePanel from "../Components/EvidencePanel";
import { getAnalysis, getMatch, getChecklist, getTasks, ensureProfile, patchTask} from "../api";
import Stepper from "../Components/Stepper";

const money = (n) =>
  n == null ? "-" : "Rs " + Number(n).toLocaleString("en-IN");

const fmtDate = (d) =>
  d
    ? new Date(d).toLocaleDateString("en-IN", {
        day: "numeric",
        month: "short",
        year: "numeric",
      })
    : "-";

function Requirement({ r, showRisk, onSelect }) {
  const chip = showRisk ? r.risk : r.status;
  const note = showRisk ? r.risk_reason : r.assessment_note;

  return (
    <li className="req">
      <div className="req-top">
        <span>{r.description}</span>
        <StatusChip value={chip} />
      </div>
      {note && <p className="note">{note}</p>}
      {r.tender_value && r.profile_value && r.category !== "deadline" && (
        <div className="radar">
          <span>
            Tender needs: <strong>{r.tender_value}</strong>
          </span>
          <span>
            You have: <strong>{r.profile_value}</strong>
          </span>
        </div>
      )}
      <button className="link small" onClick={() => onSelect(r)}>
        View evidence (page {r.evidence_page})
      </button>
    </li>
  );
}

export default function Results() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [state, setState] = useState({ loading: true, error: null, data: null });
  const [taskError, setTaskError] = useState(null);
  const [selected, setSelected] = useState(null);

  const [params] = useSearchParams();
  const demo = params.get("demo") === "1";

  useEffect(() => {
        async function load() {
        try {
          const cacheKey = `tp-analysis-${id}`;
        let cached = null;
        try {
          cached = JSON.parse(sessionStorage.getItem(cacheKey));
          } catch {
          cached = null;
          }

          let tender, reqs;
          if (cached) {
            tender = cached.tender;
            reqs = cached.reqs;
          } else {
            const analysis = await getAnalysis(id, demo);
            await ensureProfile();
            const match = await getMatch(id);
            tender = analysis.result;
            reqs = match.requirements;
            try {
              sessionStorage.setItem(cacheKey, JSON.stringify({ tender, reqs }));
            } catch {
            /* storage full or blocked: ignore */
            }
          }

          const checklist = await getChecklist(id);
          const tasks = await getTasks(id);

          setState({
            loading: false,
            error: null,
            data: { tender, reqs, items: checklist.items, tasks: tasks.tasks },
          });
        } catch (e) {
          setState({ loading: false, error: e.message, data: null });
        }
      }
        
    load();
  }, [id, demo]);
  const toggleTask = async (task) => {
    const next = task.status === "done" ? "todo" : "done";
    setTaskError(null);
    try {
      await patchTask(id, task.id, { status: next });
      setState((s) => ({
        ...s,
        data: {
          ...s.data,
          tasks: s.data.tasks.map((t) =>
            t.id === task.id ? { ...t, status: next } : t
          ),
        },
      }));
    } catch (e) {
      setTaskError("Could not update the task. Please try again.");
    }
  };

  if (state.loading) {
    return (
      <section className="upload">
        <div className="spinner"></div>
        <h2>Analyzing your tender...</h2>
        <p className="muted">This can take up to a minute if the server was asleep  .</p>
        <Stepper />
      </section>
    );
  }

  if (state.error) {
    return (
      <section className="upload">
        <h2>Something went wrong</h2>
        <p className="muted">{state.error}</p>
        <button className="btn" onClick={() => navigate("/upload")}>
          Back to upload
        </button>
      </section>
    );
  }

  const { tender, reqs, items, tasks } = state.data;
  const byCat = (cats) => reqs.filter((r) => cats.includes(r.category));
  const risks = reqs
    .filter((r) => r.risk === "high" || r.risk === "watch")
    .sort((a, b) => (a.risk === "high" ? 0 : 1) - (b.risk === "high" ? 0 : 1));
  return (
    <>
      <Banner />
      <section className="results">
        <h2>{tender.title}</h2>

        <div className="grid">
          <div className="card-box wide">
            <h3>Tender summary</h3>
            <ul>
              <li>
                <span>Reference</span>
                <strong>{tender.tender_ref || "-"}</strong>
              </li>
              <li>
                <span>Bid deadline</span>
                <strong>{fmtDate(tender.deadline)}</strong>
              </li>
              <li>
                <span>Estimated value</span>
                <strong>{money(tender.estimated_value)}</strong>
              </li>
              <li>
                <span>EMD amount</span>
                <strong>{money(tender.emd_amount)}</strong>
              </li>
            </ul>
          </div>

          <div className="card-box">
            <h3>Eligibility</h3>
            <ul>
              {byCat(["eligibility", "turnover", "experience", "emd"]).map(
                (r) => (
                  <Requirement key={r.id} r={r} onSelect={setSelected} />
                )
              )}
            </ul>
          </div>

          <div className="card-box">
            <h3>Risks and red flags</h3>
            {risks.length === 0 ? (
              <p className="muted">No red flags found in this tender.</p>
            ) : (
              <ul>
                {risks.map((r) => (
                  <Requirement key={r.id} r={r} showRisk onSelect={setSelected} />
                ))}
              </ul>
            )}
        </div>

          <div className="card-box">
            <h3>Documents required</h3>
            <ul>
              {items.map((it) => (
                <li key={it.id ?? it.document}>
                  <span>{it.document}</span>
                  <StatusChip value={it.status} />
                </li>
              ))}
            </ul>
            <button
              className="link small"
              onClick={() => navigate(`/checklist/${id}`)}
            >
              Manage checklist
            </button>
          </div>

          <div className="card-box">
            <h3>Deadlines and plan</h3>
            <ul>
              {tasks.map((t) => (
                <li key={t.id ?? t.title} className={t.status === "done" ? "task done" : "task"}>
                  <span>
                    {t.title}
                    <br />
                    <small className="muted">Due {fmtDate(t.due_date)}</small>
                  </span>
                  <div className="task-actions">
                    <StatusChip value={t.priority} />
                    <button className="link small" onClick={() => toggleTask(t)}>
                      {t.status === "done" ? "Undo" : "Done"}
                    </button>
                  </div>
                </li>
              ))}
            </ul>
            {taskError && <p className="error-text">{taskError}</p>}
          </div>
        </div>
      <div className="actions">
        <button className="btn" onClick={() => navigate(`/proposal/${id}`)}>
          Open proposal draft
        </button>
      </div>
        <button className="link" onClick={() => navigate("/upload")}>
          Analyze another tender
        </button>
      </section>

      <EvidencePanel
        req={selected}
        id={id}
        onClose={() => setSelected(null)}
      />
    </>
  );
}