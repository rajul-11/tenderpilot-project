export default function Logo({ size = "2.5rem" }) {
  return (
    <span
      style={{
        fontWeight: 700,
        fontSize: size,
        display: "inline-flex",
        alignItems: "center",
        gap: "0.4em",
      }}
    >
      <img
        src="/favicon.svg"
        alt=""
        style={{ height: "1.1em", width: "auto", display: "block" }}
      />
      <span>
        <span style={{ color: "#ffffff" }}>Tender</span>
        <span style={{ color: "var(--teal)" }}>Pilot</span>
      </span>
    </span>
  );
}
