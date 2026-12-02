import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import Banner from "../components/Banner";
import { getProposal } from "../api";

export default function Proposal() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [sections, setSections] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    getProposal(id)
      .then((d) => {
        setSections(
          d.sections.map((s) => ({ ...s, confirmed: !s.needs_confirmation }))
        );
        setLoading(false);
      })
      .catch((e) => {
        setError(e.message);
        setLoading(false);
      });
  }, [id]);

  const change = (i, changes) =>
    setSections((prev) =>
      prev.map((s, idx) => (idx === i ? { ...s, ...changes } : s))
    );

  const pending = sections.filter((s) => !s.confirmed).length;

  const fullText = () =>
    sections.map((s) => `${s.heading}\n\n${s.body}`).join("\n\n----\n\n");

  const copyAll = async () => {
    await navigator.clipboard.writeText(fullText());
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const download = () => {
    const blob = new Blob([fullText()], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "proposal-draft.txt";
    a.click();
    URL.revokeObjectURL(url);
  };

  if (loading) {
    return (
      <section className="upload">
        <div className="spinner"></div>
        <h2>Loading proposal draft...</h2>
      </section>
    );
  }

  if (error) {
    return (
      <section className="upload">
        <h2>Something went wrong</h2>
        <p className="muted">{error}</p>
        <button className="btn" onClick={() => navigate(`/results/${id}`)}>
          Back to results
        </button>
      </section>
    );
  }

  return (
    <>
      <Banner />
      <section className="proposal">
        <h2>Proposal draft</h2>
        <p className="muted">
          Edit any section. Your edits stay on this page, so copy or download
          the draft before you leave.
        </p>

        <div className={pending > 0 ? "status-bar warn" : "status-bar ok"}>
          {pending > 0
            ? `${pending} section${pending > 1 ? "s" : ""} need your confirmation before you use this draft.`
            : "All sections have been checked."}
        </div>

        {sections.map((s, i) => (
          <div
            className={`section-card ${!s.confirmed ? "needs" : ""}`}
            key={s.heading}
          >
            <div className="section-head">
              <h3>{s.heading}</h3>
              {!s.confirmed && (
                <span className="marker">Needs your confirmation</span>
              )}
            </div>

            <textarea
              value={s.body}
              rows={Math.max(4, s.body.split("\n").length + 1)}
              onChange={(e) => change(i, { body: e.target.value })}
            />

            {s.needs_confirmation && (
              <label className="confirm">
                <input
                  type="checkbox"
                  checked={s.confirmed}
                  onChange={(e) => change(i, { confirmed: e.target.checked })}
                />
                I have checked this section
              </label>
            )}
          </div>
        ))}

        <div className="actions">
          <button className="btn" onClick={copyAll}>
            {copied ? "Copied!" : "Copy all"}
          </button>
          <button className="btn" onClick={download}>
            Download as text
          </button>
        </div>

        <button className="link" onClick={() => navigate(`/results/${id}`)}>
          Back to results
        </button>
      </section>
    </>
  );
}