export default function StatCard({
  label,
  value,
  note,
  tone = "forest",
  icon,
}: {
  label: string;
  value: string | number;
  note: string;
  tone?: "forest" | "amber" | "blue" | "sage";
  icon: string;
}) {
  return (
    <article className="surface-card stat-card">
      <div className="stat-topline">
        <span className="stat-label">{label}</span>
        <span className={`stat-icon stat-icon-${tone}`} aria-hidden="true">{icon}</span>
      </div>
      <p className="stat-value">{value.toLocaleString()}</p>
      <p className="stat-note">{note}</p>
    </article>
  );
}
