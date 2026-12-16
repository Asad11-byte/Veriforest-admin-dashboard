import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../lib/api";
import type { RecordOut, StatsResponse, SyncHealth } from "../lib/types";
import StatCard from "../components/StatCard";

function formatDate(value: string) {
  return new Date(value).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

function formatBytes(value: number) {
  if (value < 1_000_000) return `${Math.round(value / 1_000)} KB`;
  return `${(value / 1_000_000).toFixed(1)} MB`;
}

export default function Dashboard() {
  const [stats, setStats] = useState<StatsResponse | null>(null);
  const [flagged, setFlagged] = useState<RecordOut[]>([]);
  const [recent, setRecent] = useState<RecordOut[]>([]);
  const [syncHealth, setSyncHealth] = useState<SyncHealth | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);

  useEffect(() => {
    Promise.all([
      api.getStats(),
      api.listRecords({ flagged: true, page: 1, page_size: 5 }),
      api.listRecords({ page: 1, page_size: 5 }),
      api.getSyncHealth(),
    ])
      .then(([nextStats, flaggedRecords, recentRecords, nextSyncHealth]) => {
        setStats(nextStats);
        setFlagged(flaggedRecords.items);
        setRecent(recentRecords.items);
        setSyncHealth(nextSyncHealth);
      })
      .catch((e: unknown) =>
        setError(e instanceof Error ? e.message : "Could not load dashboard data."),
      )
      .finally(() => setLoading(false));
  }, []);

  async function exportRecords() {
    setExporting(true);
    setError(null);
    try {
      await api.downloadExport("csv");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not export records.");
    } finally {
      setExporting(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-5" aria-live="polite">
        <div className="page-heading">
          <div>
            <p className="page-eyebrow">OVERVIEW</p>
            <h1 className="page-title">Field operations</h1>
            <p className="page-description">Loading your latest field data…</p>
          </div>
        </div>
        <div className="grid grid-cols-2 xl:grid-cols-4 gap-3 md:gap-4">
          {Array.from({ length: 4 }, (_, index) => (
            <div key={index} className="surface-card h-32 animate-pulse bg-white" />
          ))}
        </div>
      </div>
    );
  }

  if (!stats) {
    return (
      <div className="space-y-5">
        <div className="page-heading">
          <div>
            <p className="page-eyebrow">OVERVIEW</p>
            <h1 className="page-title">Field operations</h1>
          </div>
        </div>
        <p className="error-message">{error ?? "Dashboard data is unavailable."}</p>
      </div>
    );
  }

  const trend = stats.trend.slice(-14).map((bucket) => ({
    ...bucket,
    label: new Date(`${bucket.period}T00:00:00`).toLocaleDateString(undefined, {
      month: "short",
      day: "numeric",
    }),
  }));
  const highestSpecies = Math.max(1, ...stats.species_breakdown.map((item) => item.count));

  return (
    <div className="space-y-5">
      <div className="page-heading">
        <div>
          <p className="page-eyebrow">OVERVIEW</p>
          <h1 className="page-title">Field operations</h1>
          <p className="page-description">
            Monitor sapling observations and keep verification work moving.
          </p>
        </div>
        <div className="dashboard-actions">
          <button
            type="button"
            className="secondary-button"
            onClick={exportRecords}
            disabled={exporting}
          >
            <span aria-hidden="true">↓</span>{exporting ? "Exporting…" : "Export CSV"}
          </button>
          <Link to="/map" className="primary-button">
            <span aria-hidden="true">⌖</span> Open field map
          </Link>
        </div>
      </div>

      {error && <p className="error-message">{error}</p>}

      <section className="grid grid-cols-2 xl:grid-cols-4 gap-3 md:gap-4" aria-label="Key metrics">
        <StatCard
          label="Total observations"
          value={stats.total_records}
          note="All submitted field records"
          icon="◉"
        />
        <StatCard
          label="Needs review"
          value={stats.flagged_records}
          note={stats.flagged_records > 0 ? "Flagged for verification" : "No flagged records"}
          tone="amber"
          icon="!"
        />
        <StatCard
          label="Species identified"
          value={stats.species_breakdown.length}
          note="Across submitted observations"
          tone="blue"
          icon="✳"
        />
        <StatCard
          label="Unique sites"
          value={stats.unique_sites}
          note="Approximate GPS clusters"
          tone="sage"
          icon="⌖"
        />
      </section>

      {syncHealth && (
        <section className="surface-card sync-health-panel" aria-label="Sync gateway health">
          <div className="panel-heading">
            <div>
              <h2 className="panel-title">Sync gateway health</h2>
              <p className="panel-subtitle">Mobile sync activity · last {syncHealth.period_days} days</p>
            </div>
            <Link to="/map" className="text-link">Manage spatial boundaries →</Link>
          </div>
          <div className="sync-health-metrics">
            <div><strong>{syncHealth.requests.toLocaleString()}</strong><span>Requests</span></div>
            <div><strong>{syncHealth.accepted.toLocaleString()}</strong><span>Records accepted</span></div>
            <div><strong>{syncHealth.duplicates.toLocaleString()}</strong><span>Retries deduplicated</span></div>
            <div><strong>{syncHealth.rejected.toLocaleString()}</strong><span>Requests rejected</span></div>
            <div><strong>{syncHealth.flagged.toLocaleString()}</strong><span>Records flagged</span></div>
            <div><strong>{syncHealth.uploads_started.toLocaleString()}</strong><span>Media uploads started</span></div>
            <div><strong>{syncHealth.uploads_completed.toLocaleString()}</strong><span>Media uploads completed</span></div>
            <div><strong>{formatBytes(syncHealth.media_bytes)}</strong><span>Verified media received</span></div>
          </div>
          {syncHealth.recent.length > 0 && (
            <div className="sync-health-recent">
              <h3 className="panel-title">Recent sync attempts</h3>
              <div className="table-scroll">
                <table className="records-table">
                  <thead>
                    <tr><th>Time</th><th>Device</th><th>Result</th><th>Accepted</th><th>Duplicates</th><th>Flagged</th></tr>
                  </thead>
                  <tbody>
                    {syncHealth.recent.slice(0, 8).map((event, index) => (
                      <tr key={`${event.created_at}-${event.device_id ?? "legacy"}-${index}`}>
                        <td>{new Date(event.created_at).toLocaleString()}</td>
                        <td>{event.device_id ?? "Legacy / unregistered"}</td>
                        <td><span className={`status-pill ${event.outcome === "accepted" ? "status-pill-verified" : "status-pill-review"}`}>{event.outcome}</span></td>
                        <td>{event.accepted}</td>
                        <td>{event.duplicates}</td>
                        <td>{event.flagged}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </section>
      )}

      <section className="dashboard-grid">
        <article className="surface-card chart-panel">
          <div className="panel-heading">
            <div>
              <h2 className="panel-title">Observation activity</h2>
              <p className="panel-subtitle">Daily submissions · latest 14 active days</p>
            </div>
            <span className="chart-legend"><i /> Observations</span>
          </div>
          {trend.length === 0 ? (
            <div className="empty-state">Activity will appear here once observations arrive.</div>
          ) : (
            <div className="chart-area">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={trend} margin={{ top: 16, right: 12, bottom: 0, left: -18 }}>
                  <CartesianGrid stroke="#edf1ee" vertical={false} />
                  <XAxis
                    dataKey="label"
                    axisLine={false}
                    tickLine={false}
                    tick={{ fill: "#879189", fontSize: 10 }}
                    minTickGap={20}
                  />
                  <YAxis
                    allowDecimals={false}
                    axisLine={false}
                    tickLine={false}
                    tick={{ fill: "#879189", fontSize: 10 }}
                  />
                  <Tooltip
                    contentStyle={{
                      border: "1px solid #e7ece8",
                      borderRadius: 9,
                      boxShadow: "0 6px 20px rgba(25, 50, 34, .08)",
                      fontSize: 12,
                    }}
                    labelStyle={{ color: "#637168", marginBottom: 3 }}
                  />
                  <Line
                    type="monotone"
                    dataKey="count"
                    name="Observations"
                    stroke="#38805a"
                    strokeWidth={2.5}
                    dot={{ r: 3, strokeWidth: 2, fill: "#fff" }}
                    activeDot={{ r: 5, fill: "#38805a", stroke: "#fff", strokeWidth: 2 }}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </article>

        <article className="surface-card species-panel">
          <div className="panel-heading">
            <div>
              <h2 className="panel-title">Species mix</h2>
              <p className="panel-subtitle">Identifications across the dataset</p>
            </div>
            <span className="panel-count">{stats.species_breakdown.length}</span>
          </div>
          {stats.species_breakdown.length === 0 ? (
            <div className="empty-state">Species data will appear here.</div>
          ) : (
            <div className="species-list">
              {stats.species_breakdown.map((item, index) => (
                <div className="species-row" key={item.species}>
                  <div className="species-meta">
                    <span className={`species-dot species-dot-${index % 4}`} />
                    <span className="species-name">{item.species}</span>
                    <span className="species-count">{item.count.toLocaleString()}</span>
                  </div>
                  <div className="species-track">
                    <span
                      className={`species-bar species-bar-${index % 4}`}
                      style={{ width: `${(item.count / highestSpecies) * 100}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
          <Link to="/records" className="species-footer">
            Browse observations <span aria-hidden="true">→</span>
          </Link>
        </article>
      </section>

      <section className="dashboard-grid dashboard-grid-bottom">
        <article className="surface-card list-panel">
          <div className="panel-heading list-panel-heading">
            <div>
              <h2 className="panel-title">Review queue</h2>
              <p className="panel-subtitle">Flagged observations that may need attention</p>
            </div>
            <Link to="/records?flagged=true" className="text-link">View queue →</Link>
          </div>
          {flagged.length === 0 ? (
            <div className="empty-state">You’re all caught up. No observations need review.</div>
          ) : (
            <div className="observation-list">
              {flagged.map((record) => (
                <div className="observation-row" key={record.id}>
                  <span className="review-indicator" aria-hidden="true">!</span>
                  <div className="observation-main">
                    <strong className="capitalize">{record.species}</strong>
                    <span>{record.flag_reason || "Flagged for verification"}</span>
                  </div>
                  <div className="observation-side">
                    <strong>{record.confidence.toFixed(1)}%</strong>
                    <span>{formatDate(record.timestamp)}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </article>

        <article className="surface-card list-panel recent-panel">
          <div className="panel-heading list-panel-heading">
            <div>
              <h2 className="panel-title">Recent observations</h2>
              <p className="panel-subtitle">Latest records from the field</p>
            </div>
            <Link to="/records" className="text-link">View all →</Link>
          </div>
          {recent.length === 0 ? (
            <div className="empty-state">New observations will appear here.</div>
          ) : (
            <div className="observation-list">
              {recent.map((record) => (
                <div className="observation-row" key={record.id}>
                  <span className="recent-indicator" aria-hidden="true">•</span>
                  <div className="observation-main">
                    <strong className="capitalize">{record.species}</strong>
                    <span>{record.latitude.toFixed(3)}, {record.longitude.toFixed(3)}</span>
                  </div>
                  <div className="observation-side">
                    <strong>{record.confidence.toFixed(1)}%</strong>
                    <span>{formatDate(record.timestamp)}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </article>
      </section>
    </div>
  );
}
