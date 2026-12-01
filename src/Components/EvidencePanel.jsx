import { pdfUrl, USE_MOCK } from "../api";
import StatusChip from "./StatusChip";

export default function EvidencePanel({ req, id, onClose }) {
  if (!req) return null;

  return (
    <aside className="evidence-panel">
      <div className="panel-head">
        <h3>Evidence</h3>
        <button className="link small" onClick={onClose}>
          Close
        </button>
      </div>

      <p>
        <strong>{req.description}</strong>
      </p>
      <StatusChip value={req.status} />
      <p className="muted">Page {req.evidence_page} of the tender PDF</p>
      <p className="evidence">{req.evidence_text}</p>

      {USE_MOCK ? (
        <p className="muted">
          The PDF preview appears here once we connect to the live server.
        </p>
      ) : (
        <iframe
          key={req.id}
          title="Tender PDF"
          src={pdfUrl(id, req.evidence_page)}
          className="pdf-frame"
        />
      )}
    </aside>
  );
}