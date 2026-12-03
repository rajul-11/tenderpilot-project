import { useState, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { loadDemo, uploadTender } from "../api";

export default function Upload() {
  const [file, setFile] = useState(null);
  const [dragging, setDragging] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const inputRef = useRef(null);
  const navigate = useNavigate();

  const handleDrop = (e) => {
    e.preventDefault();
    setDragging(false);
    const dropped = e.dataTransfer.files[0];
    if (dropped && dropped.type === "application/pdf") setFile(dropped);
  };

  const handleAnalyze = async () => {
    setLoading(true);
    setError(null);
    try {
      const { tender_id } = await uploadTender(file);
      navigate(`/results/${tender_id}`);
    } catch (e) {
      setError(e.message);
      setLoading(false);
    }
  };

  const handleDemo = async () => {
    setLoading(true);
    setError(null);
    try {
      const { tender_id } = await loadDemo();
      navigate(`/results/${tender_id}?demo=1`);
    } catch (e) {
      setError(e.message);
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <section className="upload">
        <div className="spinner"></div>
        <h2>Uploading your tender...</h2>
        <p className="muted">Waking the server, this can take up to a minute...</p>
      </section>
    );
  }

  return (
    <section className="upload">
      <h2>Upload your tender</h2>
      <p className="muted">PDF files only.</p>

      <div
        className={`dropbox ${dragging ? "dragging" : ""}`}
        onClick={() => inputRef.current.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
      >
        {file ? (
          <p>
            <strong>{file.name}</strong>
            <br />
            Click to change file
          </p>
        ) : (
          <p>
            <strong>Drop your tender PDF here</strong>
            <br />
            or click to choose a file
          </p>
        )}
        <input
          ref={inputRef}
          type="file"
          accept=".pdf"
          style={{ display: "none" }}
          onChange={(e) => setFile(e.target.files[0])}
        />
      </div>

      {error && <p className="error-text">{error}</p>}

      <button className="btn btn-big" disabled={!file} onClick={handleAnalyze}>
        Analyze
      </button>

      <p className="muted" style={{ margin: "24px 0 8px" }}>
        No tender handy?
      </p>
      <button className="link" onClick={handleDemo}>
        Try demo tender
      </button>
    </section>
  );
}