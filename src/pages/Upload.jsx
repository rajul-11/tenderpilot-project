import { useState, useRef } from "react";
import { useNavigate } from "react-router-dom";

export default function Upload() {
  const [file, setFile] = useState(null);
  const [text, setText] = useState("");
  const [showText, setShowText] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [loading, setLoading] = useState(false);
  const inputRef = useRef(null);
  const navigate = useNavigate();

  const canAnalyze = file || text.trim().length > 0;

  const handleDrop = (e) => {
    e.preventDefault();
    setDragging(false);
    const dropped = e.dataTransfer.files[0];
    if (dropped) setFile(dropped);
  };

  const handleAnalyze = () => {
    setLoading(true);
    setTimeout(() => navigate("/results/1"), 2500);
  };

  if (loading) {
    return (
      <section className="upload">
        <div className="spinner"></div>
        <h2>Analyzing your tender...</h2>
        <p className="muted">Reading requirements, deadlines and risks</p>
      </section>
    );
  }

  return (
    <section className="upload">
      <h2>Upload your tender</h2>
      <p className="muted">We'll explain it in plain language.</p>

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

      <button className="link" onClick={() => setShowText(!showText)}>
        {showText ? "Hide text box" : "Paste text instead"}
      </button>

      {showText && (
        <textarea
          placeholder="Paste the tender text here..."
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
      )}

      <button
        className="btn btn-big"
        disabled={!canAnalyze}
        onClick={handleAnalyze}
      >
        Analyze
      </button>
    </section>
  );
}