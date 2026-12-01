import { useEffect, useState } from "react";

const STEPS = [
  "Reading the tender",
  "Finding the requirements",
  "Checking against your business profile",
  "Building your checklist and plan",
];

export default function Stepper() {
  const [active, setActive] = useState(0);

  useEffect(() => {
    const t = setInterval(
      () => setActive((a) => Math.min(a + 1, STEPS.length - 1)),
      6000
    );
    return () => clearInterval(t);
  }, []);

  return (
    <ol className="stepper">
      {STEPS.map((s, i) => (
        <li
          key={s}
          className={i < active ? "done" : i === active ? "active" : ""}
        >
          {s}
        </li>
      ))}
    </ol>
  );
}