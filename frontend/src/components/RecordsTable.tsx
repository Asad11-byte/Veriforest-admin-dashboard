import { useState } from "react";
import { api } from "../lib/api";
import type { RecordOut } from "../lib/types";

const SPECIES_OPTIONS = [
  { value: "neem", label: "Neem" },
  { value: "shatoot", label: "Shatoot (Mulberry)" },
  { value: "mango", label: "Mango" },
  { value: "safaida", label: "Safaida" },
  { value: "ber", label: "Ber" },
  { value: "other", label: "Other" },
];

export default function RecordsTable({
  records,
  onChanged,
}: {
  records: RecordOut[];
  onChanged: () => void;
}) {
  const [selected, setSelected] = useState<RecordOut | null>(null);
  const [correctedSpecies, setCorrectedSpecies] = useState("");
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [downloadingMedia, setDownloadingMedia] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  function openDrawer(r: RecordOut) {
    setSelected(r);
    setCorrectedSpecies(r.species);
    setNote("");
    setActionError(null);
  }

  async function saveCorrection() {
    if (!selected) return;
    setSaving(true);
    try {
      await api.correctSpecies(selected.id, correctedSpecies, note || undefined);
      setSelected(null);
      onChanged();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Could not save this correction.");
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(id: string) {
    if (!confirm("Remove this record from the dashboard? It stays in the audit log.")) return;
    try {
      await api.deleteRecord(id);
      setSelected(null);
      onChanged();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Could not remove this record.");
    }
  }

  async function downloadMedia(mediaType: "image" | "confidence_log" | "gradcam") {
    if (!selected) return;
    setDownloadingMedia(mediaType);
    setActionError(null);
    try {
      await api.downloadRecordMedia(selected.id, mediaType);
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Could not download encrypted media.");
    } finally {
      setDownloadingMedia(null);
    }
  }

  if (records.length === 0) {
    return (
      <div className="surface-card table-empty">
        <span className="empty-icon" aria-hidden="true">⌕</span>
        <strong>No observations found</strong>
        <span>Try adjusting or clearing your filters.</span>
      </div>
    );
  }

  return (
    <>
      <div className="surface-card table-wrap">
        <div className="table-scroll">
        <table className="records-table">
          <thead>
            <tr>
              <th>Species</th>
              <th>Confidence</th>
              <th>Location</th>
              <th>Captured</th>
              <th>Status</th>
              <th aria-label="Actions" />
            </tr>
          </thead>
          <tbody>
            {records.map((r) => (
              <tr
                key={r.id}
                onClick={() => openDrawer(r)}
                tabIndex={0}
                role="button"
                aria-label={`Review ${r.species} observation`}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    openDrawer(r);
                  }
                }}
              >
                <td><span className="table-species capitalize">{r.species}</span></td>
                <td><span className="confidence-value">{r.confidence.toFixed(1)}%</span></td>
                <td className="table-muted">
                  {r.latitude.toFixed(4)}, {r.longitude.toFixed(4)}
                </td>
                <td className="table-muted">
                  <span>{new Date(r.timestamp).toLocaleDateString()}</span>
                  <small>{new Date(r.timestamp).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })}</small>
                </td>
                <td className="px-4 py-2">
                  {r.flagged ? (
                    <span className="status-pill status-pill-review">
                      Flagged
                    </span>
                  ) : (
                    <span className="status-pill status-pill-verified">
                      Unflagged
                    </span>
                  )}
                </td>
                <td className="row-action" aria-hidden="true">→</td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      </div>

      {selected && (
        <div className="detail-overlay" onClick={() => setSelected(null)}>
          <div
            className="detail-drawer"
            role="dialog"
            aria-modal="true"
            aria-labelledby="record-detail-title"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="detail-heading">
              <div>
                <p className="page-eyebrow">OBSERVATION DETAIL</p>
                <h2 id="record-detail-title" className="detail-title">Record details</h2>
              </div>
              <button type="button" onClick={() => setSelected(null)} className="detail-close" aria-label="Close record details">
                ✕
              </button>
            </div>

            {selected.image_url ? (
              <img src={selected.image_url} alt="Sapling observed in the field" className="detail-image" />
            ) : selected.image_sha256 ? (
              <div className="detail-image-placeholder">
                <span aria-hidden="true">🔒</span>
                Encrypted image attached; download to transfer it to an authorized viewer.
                <button type="button" className="secondary-button" onClick={() => downloadMedia("image")}>
                  {downloadingMedia === "image" ? "Downloading…" : "Download encrypted image"}
                </button>
              </div>
            ) : (
              <div className="detail-image-placeholder">
                <span aria-hidden="true">✳</span>
                No image attached to this observation
              </div>
            )}

            <dl className="detail-data">
              <div>
                <dt className="text-gray-500">Confidence</dt>
                <dd className="confidence-value">{selected.confidence.toFixed(1)}%</dd>
              </div>
              <div>
                <dt className="text-gray-500">GPS</dt>
                <dd>{selected.latitude.toFixed(5)}, {selected.longitude.toFixed(5)}</dd>
              </div>
              <div>
                <dt className="text-gray-500">Captured</dt>
                <dd>{new Date(selected.timestamp).toLocaleString()}</dd>
              </div>
              <div>
                <dt className="text-gray-500">Nearby historical observations</dt>
                <dd>{selected.historical_location_matches}</dd>
              </div>
              {selected.flagged && (
                <div>
                  <dt className="text-gray-500">Flag reason</dt>
                  <dd className="flag-reason">{selected.flag_reason ?? "Needs review"}</dd>
                </div>
              )}
            </dl>

            {(selected.confidence_log_sha256 || selected.gradcam_sha256) && (
              <div className="record-media-actions">
                <h3 className="panel-title">Encrypted inspection files</h3>
                {selected.confidence_log_sha256 && (
                  <button type="button" className="secondary-button" onClick={() => downloadMedia("confidence_log")} disabled={downloadingMedia !== null}>
                    {downloadingMedia === "confidence_log" ? "Downloading…" : "Download confidence log"}
                  </button>
                )}
                {selected.gradcam_sha256 && (
                  <button type="button" className="secondary-button" onClick={() => downloadMedia("gradcam")} disabled={downloadingMedia !== null}>
                    {downloadingMedia === "gradcam" ? "Downloading…" : "Download Grad-CAM file"}
                  </button>
                )}
              </div>
            )}

            <div className="correction-form">
              <div>
                <h3 className="panel-title">Correct identification</h3>
                <p className="panel-subtitle">Corrections are recorded for the audit trail.</p>
              </div>
              <label className="filter-label" htmlFor="corrected-species">Species</label>
              <select
                id="corrected-species"
                value={correctedSpecies}
                onChange={(e) => setCorrectedSpecies(e.target.value)}
                className="filter-input"
              >
                {SPECIES_OPTIONS.map((s) => (
                  <option key={s.value} value={s.value}>
                    {s.label}
                  </option>
                ))}
              </select>
              <input
                aria-label="Correction note"
                placeholder="Correction note (optional)"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                className="filter-input"
              />
              {actionError && <p className="error-message">{actionError}</p>}
              <button
                type="button"
                onClick={saveCorrection}
                disabled={saving}
                className="primary-button drawer-action"
              >
                {saving ? "Saving correction…" : "Save correction"}
              </button>
              <button
                type="button"
                onClick={() => handleDelete(selected.id)}
                className="remove-button drawer-action"
              >
                Remove observation
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
