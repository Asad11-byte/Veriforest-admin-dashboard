import { useState } from "react";
import { api } from "../lib/api";
import type { RecordOut } from "../lib/types";

const SPECIES_OPTIONS = ["kikar", "mango", "sufaida", "other"];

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

  function openDrawer(r: RecordOut) {
    setSelected(r);
    setCorrectedSpecies(r.species);
    setNote("");
  }

  async function saveCorrection() {
    if (!selected) return;
    setSaving(true);
    try {
      await api.correctSpecies(selected.id, correctedSpecies, note || undefined);
      setSelected(null);
      onChanged();
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(id: string) {
    if (!confirm("Remove this record from the dashboard? It stays in the audit log.")) return;
    await api.deleteRecord(id);
    setSelected(null);
    onChanged();
  }

  if (records.length === 0) {
    return <p className="text-sm text-gray-500 p-4">No records match these filters.</p>;
  }

  return (
    <>
      <div className="overflow-x-auto bg-white rounded-lg shadow">
        <table className="min-w-full text-sm">
          <thead className="bg-gray-50 text-left text-gray-500">
            <tr>
              <th className="px-4 py-2">Species</th>
              <th className="px-4 py-2">Confidence</th>
              <th className="px-4 py-2">Location</th>
              <th className="px-4 py-2">Date</th>
              <th className="px-4 py-2">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {records.map((r) => (
              <tr
                key={r.id}
                onClick={() => openDrawer(r)}
                className="cursor-pointer hover:bg-gray-50"
              >
                <td className="px-4 py-2 font-medium capitalize">{r.species}</td>
                <td className="px-4 py-2">{r.confidence.toFixed(1)}%</td>
                <td className="px-4 py-2 text-gray-500">
                  {r.latitude.toFixed(4)}, {r.longitude.toFixed(4)}
                </td>
                <td className="px-4 py-2 text-gray-500">
                  {new Date(r.timestamp).toLocaleDateString()}
                </td>
                <td className="px-4 py-2">
                  {r.flagged ? (
                    <span className="text-xs bg-amber-100 text-amber-800 px-2 py-0.5 rounded">
                      Flagged
                    </span>
                  ) : (
                    <span className="text-xs bg-green-100 text-green-800 px-2 py-0.5 rounded">
                      OK
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {selected && (
        <div className="fixed inset-0 bg-black/30 flex justify-end z-50" onClick={() => setSelected(null)}>
          <div
            className="bg-white w-full max-w-sm h-full p-5 space-y-4 overflow-y-auto"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex justify-between items-start">
              <h2 className="font-semibold">Record detail</h2>
              <button onClick={() => setSelected(null)} className="text-gray-400 hover:text-gray-600">
                ✕
              </button>
            </div>

            {selected.image_url ? (
              <img src={selected.image_url} alt="Sapling" className="w-full rounded border" />
            ) : (
              <div className="w-full h-40 bg-gray-100 rounded flex items-center justify-center text-xs text-gray-400">
                No image on this record
              </div>
            )}

            <dl className="text-sm space-y-1">
              <div className="flex justify-between">
                <dt className="text-gray-500">Confidence</dt>
                <dd>{selected.confidence.toFixed(1)}%</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-500">GPS</dt>
                <dd>
                  {selected.latitude.toFixed(5)}, {selected.longitude.toFixed(5)}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-500">Captured</dt>
                <dd>{new Date(selected.timestamp).toLocaleString()}</dd>
              </div>
              {selected.flagged && (
                <div className="flex justify-between">
                  <dt className="text-gray-500">Flag reason</dt>
                  <dd className="text-amber-700">{selected.flag_reason ?? "—"}</dd>
                </div>
              )}
            </dl>

            <div className="border-t pt-4 space-y-2">
              <label className="block text-xs font-medium text-gray-500">Correct species</label>
              <select
                value={correctedSpecies}
                onChange={(e) => setCorrectedSpecies(e.target.value)}
                className="w-full border rounded px-2 py-1 text-sm"
              >
                {SPECIES_OPTIONS.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
              <input
                placeholder="Correction note (optional)"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                className="w-full border rounded px-2 py-1 text-sm"
              />
              <button
                onClick={saveCorrection}
                disabled={saving}
                className="w-full bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white text-sm rounded px-3 py-2"
              >
                {saving ? "Saving..." : "Save correction"}
              </button>
              <button
                onClick={() => handleDelete(selected.id)}
                className="w-full border border-red-200 text-red-700 hover:bg-red-50 text-sm rounded px-3 py-2"
              >
                Remove record
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
