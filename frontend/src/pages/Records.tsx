import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../lib/api";
import type { PaginatedRecords, RecordFilters } from "../lib/types";
import Filters from "../components/Filters";
import RecordsTable from "../components/RecordsTable";

const PAGE_SIZE = 20;

export default function Records() {
  const [searchParams] = useSearchParams();
  const [filters, setFilters] = useState<RecordFilters>(() => ({
    page: 1,
    page_size: PAGE_SIZE,
    flagged: searchParams.get("flagged") === "true" ? true : undefined,
  }));
  const [data, setData] = useState<PaginatedRecords | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [exporting, setExporting] = useState<"csv" | "geojson" | null>(null);

  function load() {
    setLoading(true);
    setError(null);
    api
      .listRecords(filters)
      .then(setData)
      .catch((e: unknown) =>
        setError(e instanceof Error ? e.message : "Could not load observations."),
      )
      .finally(() => setLoading(false));
  }

  useEffect(load, [filters]);

  const totalPages = data ? Math.ceil(data.total / PAGE_SIZE) : 1;

  async function exportRecords(format: "csv" | "geojson") {
    setExporting(format);
    setError(null);
    try {
      await api.downloadExport(format);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not export observations.");
    } finally {
      setExporting(null);
    }
  }

  return (
    <div className="records-page">
      <div className="page-heading records-heading">
        <div>
          <p className="page-eyebrow">DATA MANAGEMENT</p>
          <h1 className="page-title">Observations</h1>
          <p className="page-description">Review, correct, and export sapling field records.</p>
        </div>
        <div className="records-actions">
          <button
            type="button"
            onClick={() => exportRecords("csv")}
            disabled={exporting !== null}
            className="secondary-button"
          >
            {exporting === "csv" ? "Exporting…" : "↓ Export CSV"}
          </button>
          <button
            type="button"
            onClick={() => exportRecords("geojson")}
            disabled={exporting !== null}
            className="secondary-button"
          >
            {exporting === "geojson" ? "Exporting…" : "↓ Export GeoJSON"}
          </button>
        </div>
      </div>

      <Filters filters={filters} onChange={setFilters} />

      {error && <p className="error-message">{error}</p>}
      {loading && <p className="loading-placeholder" aria-live="polite">Loading observations…</p>}

      {data && (
        <>
          <RecordsTable records={data.items} onChanged={load} />
          <div className="records-pagination">
            <span>
              Showing {data.total === 0 ? 0 : (filters.page! - 1) * PAGE_SIZE + 1}–{Math.min((filters.page ?? 1) * PAGE_SIZE, data.total)} of {data.total.toLocaleString()} observations
            </span>
            <div className="pagination-actions">
              <button
                type="button"
                disabled={(filters.page ?? 1) <= 1}
                onClick={() => setFilters((f) => ({ ...f, page: (f.page ?? 1) - 1 }))}
                className="pagination-button"
              >
                ← Previous
              </button>
              <button
                type="button"
                disabled={(filters.page ?? 1) >= totalPages}
                onClick={() => setFilters((f) => ({ ...f, page: (f.page ?? 1) + 1 }))}
                className="pagination-button"
              >
                Next →
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
