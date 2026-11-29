import type { RecordFilters } from "../lib/types";

const SPECIES_OPTIONS = ["kikar", "mango", "sufaida", "other"];

export default function Filters({
  filters,
  onChange,
}: {
  filters: RecordFilters;
  onChange: (f: RecordFilters) => void;
}) {
  return (
    <div className="flex flex-wrap gap-3 items-end bg-white rounded-lg shadow p-4">
      <div>
        <label className="block text-xs font-medium text-gray-500 mb-1">Species</label>
        <select
          value={filters.species ?? ""}
          onChange={(e) => onChange({ ...filters, species: e.target.value || undefined, page: 1 })}
          className="border rounded px-2 py-1 text-sm"
        >
          <option value="">All</option>
          {SPECIES_OPTIONS.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      </div>

      <div>
        <label className="block text-xs font-medium text-gray-500 mb-1">Flagged only</label>
        <input
          type="checkbox"
          checked={filters.flagged === true}
          onChange={(e) => onChange({ ...filters, flagged: e.target.checked || undefined, page: 1 })}
          className="h-4 w-4"
        />
      </div>

      <div>
        <label className="block text-xs font-medium text-gray-500 mb-1">
          Min confidence ({filters.min_confidence ?? 0}%)
        </label>
        <input
          type="range"
          min={0}
          max={100}
          value={filters.min_confidence ?? 0}
          onChange={(e) =>
            onChange({ ...filters, min_confidence: Number(e.target.value) || undefined, page: 1 })
          }
          className="w-40"
        />
      </div>

      <div>
        <label className="block text-xs font-medium text-gray-500 mb-1">From</label>
        <input
          type="date"
          value={filters.date_from?.slice(0, 10) ?? ""}
          onChange={(e) => onChange({ ...filters, date_from: e.target.value || undefined, page: 1 })}
          className="border rounded px-2 py-1 text-sm"
        />
      </div>

      <div>
        <label className="block text-xs font-medium text-gray-500 mb-1">To</label>
        <input
          type="date"
          value={filters.date_to?.slice(0, 10) ?? ""}
          onChange={(e) => onChange({ ...filters, date_to: e.target.value || undefined, page: 1 })}
          className="border rounded px-2 py-1 text-sm"
        />
      </div>
    </div>
  );
}
