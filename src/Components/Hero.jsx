import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { loadDemo } from "../api";

export default function Hero() {
  const navigate = useNavigate();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const tryDemo = async () => {
    setLoading(true);
    setError(null);
    try {
      const { tender_id } = await loadDemo();
      navigate(`/results/${tender_id}?demo=1`);
    } catch (e) {
      setError("Could not reach the server. Is the backend running?");
      setLoading(false);
    }
  };

  return (
    <section className="hero">
      <h1>
        Win more tenders,
        <br />
        without the expert fees.
      </h1>
      <p>
        Upload any tender and TenderPilot explains it in plain language:
        what it needs, where you may fall short, and what to submit.
      </p>
      <div className="hero-buttons">
        <button className="btn btn-big" onClick={tryDemo} disabled={loading}>
          {loading ? "Loading..." : "Try demo tender"}
        </button>
        <button
          className="btn btn-big btn-outline"
          onClick={() => navigate("/upload")}
        >
          Upload your own tender
        </button>
      </div>
      {loading && (
        <p className="hero-wait">
          Waking the server, this can take up to a minute...
        </p>
      )}
      {error && <p className="hero-error">{error}</p>}
    </section>
  );
}