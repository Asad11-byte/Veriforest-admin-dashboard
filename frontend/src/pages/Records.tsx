import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { PaginatedRecords, RecordFilters } from "../lib/types";
import Filters from "../components/Filters";
import RecordsTable from "../components/RecordsTable";

const PAGE_SIZE = 20;

export default function Records() {
  const [filters, setFilters] = useState<RecordFilters>({ page: 1, page_size: PAGE_SIZE });
  const [data, setData] = useState<PaginatedRecords | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  function load() {
    setLoading(true);
    api
      .listRecords(filters)
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }

  useEffect(load, [filters]);

  const totalPages = data ? Math.ceil(data.total / PAGE_SIZE) : 1;

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center">
        <h1 className="text-lg font-semibold">Records</h1>
        <div className="flex gap-2">
          <button
            onClick={() => api.downloadExport("csv")}
            className="text-sm border rounded px-3 py-1.5 hover:bg-gray-50"
          >
            Export CSV
          </button>
          <button
            onClick={() => api.downloadExport("geojson")}
            className="text-sm border rounded px-3 py-1.5 hover:bg-gray-50"
          >
            Export GeoJSON
          </button>
        </div>
      </div>

      <Filters filters={filters} onChange={setFilters} />

      {error && <p className="text-sm text-red-600">{error}</p>}
      {loading && <p className="text-sm text-gray-500">Loading...</p>}

      {data && (
        <>
          <RecordsTable records={data.items} onChanged={load} />
          <div className="flex justify-between items-center text-sm text-gray-500">
            <span>
              Page {filters.page ?? 1} of {totalPages || 1} — {data.total} records
            </span>
            <div className="flex gap-2">
              <button
                disabled={(filters.page ?? 1) <= 1}
                onClick={() => setFilters((f) => ({ ...f, page: (f.page ?? 1) - 1 }))}
                className="border rounded px-2 py-1 disabled:opacity-40"
              >
                Prev
              </button>
              <button
                disabled={(filters.page ?? 1) >= totalPages}
                onClick={() => setFilters((f) => ({ ...f, page: (f.page ?? 1) + 1 }))}
                className="border rounded px-2 py-1 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
