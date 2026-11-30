const steps = [
  { title: "1. Upload", text: "Add your tender PDF or paste the text." },
  { title: "2. Analyze", text: "Get a summary, deadlines, eligibility and risks." },
  { title: "3. Apply", text: "Follow the checklist and ask the expert questions." },
];

export default function HowItWorks() {
  return (
    <section className="how">
      <h2>How it works</h2>
      <div className="cards">
        {steps.map((s) => (
          <div className="card" key={s.title}>
            <h3>{s.title}</h3>
            <p>{s.text}</p>
          </div>
        ))}
      </div>
    </section>
  );
}