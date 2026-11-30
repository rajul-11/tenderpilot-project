export default function Logo({size = "2.5rem"}) {
  return (
    <span style={{ fontWeight: 700, fontSize: size }}>
      <span style={{ color: "var(--navy)" }}>Tender</span>
      <span style={{ color: "var(--teal)" }}>Pilot</span>
    </span>
  );
}