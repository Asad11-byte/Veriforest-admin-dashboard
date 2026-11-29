import { useEffect, useState } from "react";
import { CircleMarker, MapContainer, Popup, TileLayer } from "react-leaflet";
import { api } from "../lib/api";
import type { RecordOut } from "../lib/types";

const SPECIES_COLORS: Record<string, string> = {
  kikar: "#16a34a",
  mango: "#f59e0b",
  sufaida: "#0ea5e9",
  other: "#6b7280",
};

// Default center: Mandi Bahauddin, Punjab. Adjust if your field sites differ.
const DEFAULT_CENTER: [number, number] = [32.5742, 73.4923];

export default function MapView() {
  const [records, setRecords] = useState<RecordOut[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .listRecords({ page: 1, page_size: 1000 })
      .then((res) => setRecords(res.items))
      .catch((e) => setError(e.message));
  }, []);

  if (error) return <p className="text-sm text-red-600">{error}</p>;

  const center: [number, number] =
    records.length > 0 ? [records[0].latitude, records[0].longitude] : DEFAULT_CENTER;

  return (
    <div className="h-[calc(100vh-8rem)] rounded-lg overflow-hidden shadow">
      <MapContainer center={center} zoom={12} style={{ height: "100%", width: "100%" }}>
        <TileLayer
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          attribution="&copy; OpenStreetMap contributors"
        />
        {records.map((r) => (
          <CircleMarker
            key={r.id}
            center={[r.latitude, r.longitude]}
            radius={7}
            pathOptions={{
              color: SPECIES_COLORS[r.species] ?? "#6b7280",
              fillColor: SPECIES_COLORS[r.species] ?? "#6b7280",
              fillOpacity: 0.8,
            }}
          >
            <Popup>
              <div className="text-sm">
                <p className="font-medium capitalize">{r.species}</p>
                <p>{r.confidence.toFixed(1)}% confidence</p>
                <p className="text-gray-500">{new Date(r.timestamp).toLocaleDateString()}</p>
                {r.flagged && <p className="text-amber-700">Flagged: {r.flag_reason}</p>}
              </div>
            </Popup>
          </CircleMarker>
        ))}
      </MapContainer>
    </div>
  );
}
