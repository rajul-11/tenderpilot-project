import { useNavigate } from "react-router-dom";
export default function Hero() {
  const navigate = useNavigate();
  return (
    <section className="hero">
      <h1>
        Win more tenders,
        <br />
        without the expert fees.
      </h1>
      <p>
        Upload any tender and TenderPilot explains it in plain language:
        what it needs, if you qualify, and what to submit.
      </p>
      <button className="btn btn-big" onClick={() => navigate("/upload")}>
        Try it
      </button>
    </section>
  );
}