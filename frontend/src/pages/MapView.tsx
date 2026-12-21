import { useEffect, useState } from "react";
import {
  CircleMarker,
  GeoJSON as GeoJSONLayer,
  MapContainer,
  Popup,
  TileLayer,
  useMap,
} from "react-leaflet";
import { LatLngBounds } from "leaflet";
import type { GeoJsonObject } from "geojson";
import "leaflet/dist/leaflet.css";
import { api } from "../lib/api";
import type { InspectionBoundary, RecordOut, SpatialCluster } from "../lib/types";

const PAGE_SIZE = 200;
const SPECIES_COLORS: Record<string, string> = {
  neem: "#328052",
  shatoot: "#8b5e3c",
  mango: "#d89b37",
  safaida: "#4387a3",
  ber: "#9a6b3f",
  other: "#7e8990",
};

const DEFAULT_CENTER: [number, number] = [32.5742, 73.4923];

function FitRecords({ records }: { records: RecordOut[] }) {
  const map = useMap();

  useEffect(() => {
    if (records.length === 0) {
      map.setView(DEFAULT_CENTER, 6);
      return;
    }

    const bounds = new LatLngBounds(
      records.map((record) => [record.latitude, record.longitude] as [number, number]),
    );
    map.fitBounds(bounds, {
      padding: [36, 36],
      maxZoom: records.length === 1 ? 14 : 12,
    });
  }, [map, records]);

  return null;
}

export default function MapView() {
  const [records, setRecords] = useState<RecordOut[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [species, setSpecies] = useState("");
  const [flaggedOnly, setFlaggedOnly] = useState(false);
  const [boundaries, setBoundaries] = useState<InspectionBoundary[]>([]);
  const [clusters, setClusters] = useState<SpatialCluster[]>([]);
  const [showClusters, setShowClusters] = useState(true);
  const [boundaryName, setBoundaryName] = useState("");
  const [boundaryGeoJson, setBoundaryGeoJson] = useState("");
  const [savingBoundary, setSavingBoundary] = useState(false);
  const [updatingBoundary, setUpdatingBoundary] = useState<string | null>(null);
  const [spatialError, setSpatialError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([api.listBoundaries(), api.getSpatialClusters()])
      .then(([nextBoundaries, nextClusters]) => {
        if (!active) return;
        setBoundaries(nextBoundaries);
        setClusters(nextClusters);
        setSpatialError(null);
      })
      .catch((e: unknown) => {
        if (active) {
          setSpatialError(e instanceof Error ? e.message : "Could not load PostGIS layers.");
        }
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    api
      .listRecords({
        page,
        page_size: PAGE_SIZE,
        species: species || undefined,
        flagged: flaggedOnly || undefined,
      })
      .then((response) => {
        if (!active) return;
        setRecords(response.items);
        setTotal(response.total);
      })
      .catch((e: unknown) => {
        if (active) {
          setError(e instanceof Error ? e.message : "Could not load map observations.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [page, species, flaggedOnly]);

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  async function addBoundary(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSpatialError(null);
    let geometry: GeoJsonObject;
    try {
      geometry = JSON.parse(boundaryGeoJson) as GeoJsonObject;
    } catch {
      setSpatialError("Enter valid GeoJSON for a Polygon or MultiPolygon.");
      return;
    }
    setSavingBoundary(true);
    try {
      const saved = await api.createBoundary(boundaryName.trim(), geometry);
      setBoundaries((current) => [saved, ...current]);
      setBoundaryName("");
      setBoundaryGeoJson("");
    } catch (e) {
      setSpatialError(e instanceof Error ? e.message : "Could not save this boundary.");
    } finally {
      setSavingBoundary(false);
    }
  }

  async function toggleBoundary(boundary: InspectionBoundary) {
    setSpatialError(null);
    setUpdatingBoundary(boundary.id);
    try {
      const updated = await api.updateBoundary(boundary.id, !boundary.active);
      setBoundaries((current) => current.map((item) => item.id === updated.id ? updated : item));
    } catch (e) {
      setSpatialError(e instanceof Error ? e.message : "Could not update this boundary.");
    } finally {
      setUpdatingBoundary(null);
    }
  }

  return (
    <div className="map-page">
      <div className="page-heading map-heading">
        <div>
          <p className="page-eyebrow">FIELD EXPLORER</p>
          <h1 className="page-title">Observation map</h1>
          <p className="page-description">
            Explore where saplings are being recorded across your field sites.
          </p>
        </div>
        <div className="map-result-count">
          <span className="status-dot" />
          {total.toLocaleString()} {total === 1 ? "observation" : "observations"}
        </div>
      </div>

      {spatialError && <p className="error-message">{spatialError}</p>}

      <section className="surface-card spatial-tools" aria-label="Spatial engine controls">
        <div className="panel-heading">
          <div>
            <h2 className="panel-title">PostGIS spatial engine</h2>
            <p className="panel-subtitle">Manage containment polygons and inspect database clusters.</p>
          </div>
          <label className="map-flag-filter">
            <input
              type="checkbox"
              checked={showClusters}
              onChange={(event) => setShowClusters(event.target.checked)}
            />
            <span>Show {clusters.length} clusters</span>
          </label>
        </div>
        <form className="boundary-form" onSubmit={addBoundary}>
          <label>
            <span className="filter-label">Boundary name</span>
            <input
              className="filter-input"
              value={boundaryName}
              onChange={(event) => setBoundaryName(event.target.value)}
              maxLength={120}
              required
              placeholder="Example: North planting plot"
            />
          </label>
          <label>
            <span className="filter-label">Polygon GeoJSON</span>
            <textarea
              className="filter-input boundary-geojson"
              value={boundaryGeoJson}
              onChange={(event) => setBoundaryGeoJson(event.target.value)}
              required
              placeholder='{"type":"Polygon","coordinates":[[[longitude,latitude],...]]}'
            />
          </label>
          <button type="submit" className="primary-button" disabled={savingBoundary}>
            {savingBoundary ? "Saving boundary…" : "Add boundary"}
          </button>
        </form>
        <div className="boundary-list" aria-label="Configured boundaries">
          {boundaries.length === 0 ? (
            <span className="panel-subtitle">No boundaries configured; containment checks are inactive.</span>
          ) : boundaries.map((boundary) => (
            <button
              type="button"
              className={`boundary-chip ${boundary.active ? "" : "boundary-chip-inactive"}`}
              key={boundary.id}
              onClick={() => toggleBoundary(boundary)}
              disabled={updatingBoundary === boundary.id}
              aria-label={`${boundary.active ? "Deactivate" : "Activate"} ${boundary.name} boundary`}
            >
              {boundary.name} · {updatingBoundary === boundary.id ? "Saving…" : boundary.active ? "Active" : "Inactive"}
            </button>
          ))}
        </div>
      </section>

      <section className="surface-card map-workspace">
        <div className="map-toolbar">
          <div className="map-filters">
            <label className="map-filter">
              <span>Species</span>
              <select value={species} onChange={(event) => {
                setSpecies(event.target.value);
                setPage(1);
              }}>
                <option value="">All species</option>
                <option value="neem">Neem</option>
                <option value="shatoot">Shatoot (Mulberry)</option>
                <option value="mango">Mango</option>
                <option value="safaida">Safaida</option>
                <option value="ber">Ber</option>
                <option value="other">Other</option>
              </select>
            </label>
            <label className="map-flag-filter">
              <input
                type="checkbox"
                checked={flaggedOnly}
                onChange={(event) => {
                  setFlaggedOnly(event.target.checked);
                  setPage(1);
                }}
              />
              <span>Flagged only</span>
            </label>
          </div>
          <div className="map-paging">
            <span>{total === 0 ? "No results" : `${Math.min((page - 1) * PAGE_SIZE + 1, total)}–${Math.min(page * PAGE_SIZE, total)} of ${total}`}</span>
            <button
              type="button"
              className="map-page-button"
              aria-label="Previous map page"
              disabled={page <= 1 || loading}
              onClick={() => setPage((current) => Math.max(1, current - 1))}
            >
              ‹
            </button>
            <button
              type="button"
              className="map-page-button"
              aria-label="Next map page"
              disabled={page >= totalPages || loading}
              onClick={() => setPage((current) => Math.min(totalPages, current + 1))}
            >
              ›
            </button>
          </div>
        </div>

        {error && <p className="error-message map-error">{error}</p>}

        <div className="map-canvas" aria-label="Map of sapling observations">
          {loading && (
            <div className="map-loading" role="status">Loading observations…</div>
          )}
          <MapContainer
            center={DEFAULT_CENTER}
            zoom={6}
            scrollWheelZoom
            style={{ height: "100%", width: "100%" }}
          >
            <TileLayer
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
              attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            />
            <FitRecords records={records} />
            {boundaries.filter((boundary) => boundary.active).map((boundary) => (
              <GeoJSONLayer
                key={boundary.id}
                data={boundary.geojson}
                style={() => ({ color: "#174b37", fillColor: "#6fa884", fillOpacity: 0.12, weight: 2 })}
              />
            ))}
            {showClusters && clusters.map((cluster, index) => (
              <CircleMarker
                key={`cluster-${index}`}
                center={[cluster.latitude, cluster.longitude]}
                radius={Math.min(18, 7 + Math.log2(cluster.count))}
                pathOptions={{ color: "#8d5a14", fillColor: "#e8b44e", fillOpacity: 0.52, weight: 2 }}
              >
                <Popup>{cluster.count} historical observations in this cluster</Popup>
              </CircleMarker>
            ))}
            {records.map((record) => {
              const color = SPECIES_COLORS[record.species] ?? SPECIES_COLORS.other;
              return (
                <CircleMarker
                  key={record.id}
                  center={[record.latitude, record.longitude]}
                  radius={7}
                  pathOptions={{
                    color,
                    fillColor: color,
                    fillOpacity: 0.82,
                    weight: 2,
                  }}
                >
                  <Popup>
                    <div className="map-popup">
                      <strong className="capitalize">{record.species}</strong>
                      <span>{record.confidence.toFixed(1)}% confidence</span>
                      <span>{new Date(record.timestamp).toLocaleString()}</span>
                      {record.flagged && (
                        <span className="map-popup-flag">
                          Flagged: {record.flag_reason || "Needs review"}
                        </span>
                      )}
                    </div>
                  </Popup>
                </CircleMarker>
              );
            })}
          </MapContainer>
          {!loading && !error && records.length === 0 && (
            <div className="map-empty">
              <strong>No observations found</strong>
              <span>Try changing the species or flagged filters.</span>
            </div>
          )}
          <div className="map-legend" aria-label="Map species legend">
            {Object.entries(SPECIES_COLORS).map(([name, color]) => (
              <span key={name}><i style={{ backgroundColor: color }} />{name}</span>
            ))}
          </div>
        </div>
        <div className="map-footnote">
          Showing up to {PAGE_SIZE} observations per page · Map tiles © OpenStreetMap contributors
        </div>
      </section>
    </div>
  );
}
