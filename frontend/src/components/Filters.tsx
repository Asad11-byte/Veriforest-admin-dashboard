import type { RecordFilters } from "../lib/types";

const SPECIES_OPTIONS = [
  { value: "neem", label: "Neem" },
  { value: "shatoot", label: "Shatoot (Mulberry)" },
  { value: "mango", label: "Mango" },
  { value: "safaida", label: "Safaida" },
  { value: "ber", label: "Ber" },
  { value: "other", label: "Other" },
];

export default function Filters({
  filters,
  onChange,
}: {
  filters: RecordFilters;
  onChange: (f: RecordFilters) => void;
}) {
  return (
    <div className="surface-card filters-panel">
      <div className="filters-heading">
        <div>
          <h2 className="panel-title">Filter observations</h2>
          <p className="panel-subtitle">Narrow results by species, review status, confidence, or date.</p>
        </div>
        <button
          type="button"
          className="filter-reset"
          onClick={() => onChange({ page: 1, page_size: filters.page_size })}
        >
          Clear filters
        </button>
      </div>
      <div className="filters-controls">
      <div className="filter-control">
        <label className="filter-label" htmlFor="filter-species">Species</label>
        <select
          id="filter-species"
          value={filters.species ?? ""}
          onChange={(e) => onChange({ ...filters, species: e.target.value || undefined, page: 1 })}
          className="filter-input"
        >
          <option value="">All species</option>
          {SPECIES_OPTIONS.map((s) => (
            <option key={s.value} value={s.value}>
              {s.label}
            </option>
          ))}
        </select>
      </div>

      <div className="filter-control filter-flagged">
        <label className="filter-label" htmlFor="filter-flagged">Review status</label>
        <span className="filter-checkbox-label">
        <input
          id="filter-flagged"
          type="checkbox"
          checked={filters.flagged === true}
          onChange={(e) => onChange({ ...filters, flagged: e.target.checked || undefined, page: 1 })}
        />
        Flagged only
        </span>
      </div>

      <div className="filter-control confidence-control">
        <label className="filter-label" htmlFor="filter-confidence">
          Min confidence ({filters.min_confidence ?? 0}%)
        </label>
        <input
          id="filter-confidence"
          type="range"
          min={0}
          max={100}
          value={filters.min_confidence ?? 0}
          onChange={(e) =>
            onChange({ ...filters, min_confidence: Number(e.target.value) || undefined, page: 1 })
          }
          className="confidence-range"
        />
      </div>

      <div className="filter-control">
        <label className="filter-label" htmlFor="filter-date-from">From</label>
        <input
          id="filter-date-from"
          type="date"
          value={filters.date_from?.slice(0, 10) ?? ""}
          onChange={(e) => onChange({ ...filters, date_from: e.target.value || undefined, page: 1 })}
          className="filter-input"
        />
      </div>

      <div className="filter-control">
        <label className="filter-label" htmlFor="filter-date-to">To</label>
        <input
          id="filter-date-to"
          type="date"
          value={filters.date_to?.slice(0, 10) ?? ""}
          onChange={(e) => onChange({ ...filters, date_to: e.target.value || undefined, page: 1 })}
          className="filter-input"
        />
      </div>
      </div>
    </div>
  );
}
