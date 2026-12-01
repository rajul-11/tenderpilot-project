import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import Banner from "../components/Banner";
import StatusChip from "../components/StatusChip";
import {
  getChecklist,
  patchChecklistItem,
  uploadChecklistFile,
} from "../api";

const key = (it) => it.id ?? it.document;

export default function Checklist() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(null);

  useEffect(() => {
    getChecklist(id)
      .then((d) => {
        setItems(d.items);
        setLoading(false);
      })
      .catch((e) => {
        setError(e.message);
        setLoading(false);
      });
  }, [id]);

  const applyLocal = (k, changes) =>
    setItems((prev) =>
      prev.map((it) => (key(it) === k ? { ...it, ...changes } : it))
    );

  const update = async (item, changes) => {
    setBusy(key(item));
    setError(null);
    try {
      const res = await patchChecklistItem(id, item.id, changes);
      if (res && res.items) setItems(res.items);
      else applyLocal(key(item), changes);
    } catch (e) {
      setError(e.message);
    }
    setBusy(null);
  };

  const upload = async (item, file) => {
    if (!file) return;
    setBusy(key(item));
    setError(null);
    try {
      const res = await uploadChecklistFile(id, item.id, file);
      if (res && res.items) setItems(res.items);
      else
        applyLocal(key(item), {
          status: "uploaded",
          file_name: file.name,
          note: "Uploaded. Please review the file yourself.",
        });
    } catch (e) {
      setError(e.message);
    }
    setBusy(null);
  };

  if (loading) {
    return (
      <section className="upload">
        <div className="spinner"></div>
        <h2>Loading checklist...</h2>
      </section>
    );
  }

  const count = (s) => items.filter((i) => i.status === s).length;
  const percent = items.length
    ? Math.round((count("uploaded") / items.length) * 100)
    : 0;

  return (
    <>
      <Banner />
      <section className="checklist">
        <h2>Document checklist</h2>

        <div className="summary-row">
          <div className="summary-box">
            <strong>{items.length}</strong>Total
          </div>
          <div className="summary-box">
            <strong>{count("uploaded")}</strong>Uploaded
          </div>
          <div className="summary-box">
            <strong>{count("missing")}</strong>Missing
          </div>
          <div className="summary-box">
            <strong>{count("needs_review")}</strong>Needs review
          </div>
        </div>

        <div className="progress">
          <div style={{ width: `${percent}%` }}></div>
        </div>

        {error && <p className="error-text">{error}</p>}

        <div className="check-list">
          {items.map((it) => (
            <div className="check-item" key={key(it)}>
              <div>
                <strong>{it.document}</strong>
                {it.file_name && (
                  <p className="note">File: {it.file_name}</p>
                )}
                {it.note && <p className="note">{it.note}</p>}
              </div>

              <div className="check-actions">
                <StatusChip value={it.status} />
                <select
                  value={it.status}
                  disabled={busy === key(it)}
                  onChange={(e) => update(it, { status: e.target.value })}
                >
                  <option value="missing">Missing</option>
                  <option value="needs_review">Needs review</option>
                  <option value="uploaded">Uploaded</option>
                </select>
                <label className="upload-btn">
                  Upload file
                  <input
                    type="file"
                    accept=".pdf,.png,.jpg,.jpeg"
                    style={{ display: "none" }}
                    onChange={(e) => upload(it, e.target.files[0])}
                  />
                </label>
              </div>
            </div>
          ))}
        </div>

        <button className="link" onClick={() => navigate(`/results/${id}`)}>
          Back to results
        </button>
      </section>
    </>
  );
}