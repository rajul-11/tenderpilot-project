const MAP = {
  likely_meets: ["Likely meets", "green"],
  needs_verification: ["Needs verification", "amber"],
  potential_gap: ["Potential gap", "red"],
  not_assessed: ["Not assessed", "grey"],
  uploaded: ["Uploaded", "green"],
  missing: ["Missing", "red"],
  needs_review: ["Needs review", "amber"],
  high: ["High", "red"],
  medium: ["Medium", "amber"],
  low: ["Low", "green"],
  watch: ["Watch", "amber"],
};

export default function StatusChip({ value }) {
  const [label, color] = MAP[value] || [value, "grey"];
  return <span className={`tag ${color}`}>{label}</span>;
}