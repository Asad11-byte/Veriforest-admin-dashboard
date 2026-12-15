import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { MobileDevice, MobileSettings, MobileSettingsUpdate } from "../lib/types";

function formatBytes(bytes: number | null) {
  if (bytes === null) return "Not reported";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toFixed(unit === 0 ? 0 : 1)} ${units[unit]}`;
}

function formatDate(value: string | null) {
  return value ? new Date(value).toLocaleString() : "Never";
}

export default function MobileSettingsPage() {
  const [settings, setSettings] = useState<MobileSettings | null>(null);
  const [draft, setDraft] = useState<MobileSettingsUpdate | null>(null);
  const [history, setHistory] = useState<MobileSettings[]>([]);
  const [devices, setDevices] = useState<MobileDevice[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  function load() {
    setLoading(true);
    setError(null);
    Promise.all([api.getMobileSettings(), api.getMobileSettingsHistory(), api.listMobileDevices()])
      .then(([nextSettings, nextHistory, nextDevices]) => {
        setSettings(nextSettings);
        setDraft({
          app_config: nextSettings.app_config,
          cache_policy: nextSettings.cache_policy,
        });
        setHistory(nextHistory);
        setDevices(nextDevices);
      })
      .catch((cause: unknown) =>
        setError(cause instanceof Error ? cause.message : "Could not load mobile settings."),
      )
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    load();
  }, []);

  function updateAppConfig<K extends keyof MobileSettingsUpdate["app_config"]>(
    key: K,
    value: MobileSettingsUpdate["app_config"][K],
  ) {
    setDraft((current) =>
      current ? { ...current, app_config: { ...current.app_config, [key]: value } } : current,
    );
  }

  function updateCamera(key: "jpeg_quality" | "max_width" | "max_height", value: number) {
    setDraft((current) =>
      current
        ? {
            ...current,
            app_config: {
              ...current.app_config,
              camera: { ...current.app_config.camera, [key]: value },
            },
          }
        : current,
    );
  }

  function updateInspection(
    key: "min_confidence" | "max_gps_accuracy_m" | "gps_required" | "compass_enabled",
    value: number | boolean,
  ) {
    setDraft((current) =>
      current
        ? {
            ...current,
            app_config: {
              ...current.app_config,
              inspection: { ...current.app_config.inspection, [key]: value },
            },
          }
        : current,
    );
  }

  function updatePolicy<K extends keyof MobileSettingsUpdate["cache_policy"]>(
    key: K,
    value: MobileSettingsUpdate["cache_policy"][K],
  ) {
    setDraft((current) =>
      current ? { ...current, cache_policy: { ...current.cache_policy, [key]: value } } : current,
    );
  }

  async function save() {
    if (!draft) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const saved = await api.updateMobileSettings(draft);
      setSettings(saved);
      setDraft({ app_config: saved.app_config, cache_policy: saved.cache_policy });
      setHistory((previous) => [saved, ...previous.filter((item) => item.revision !== saved.revision)]);
      setNotice(`Configuration revision ${saved.revision} published.`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save mobile settings.");
    } finally {
      setSaving(false);
    }
  }

  async function revoke(device: MobileDevice) {
    if (!window.confirm(
      `Revoke ${device.device_id}? It will be denied future sync when it reconnects. ` +
        "Pending local records will not be deleted.",
    )) {
      return;
    }
    setError(null);
    setNotice(null);
    try {
      await api.revokeMobileDevice(device.device_id);
      setNotice(`Device ${device.device_id} revoked. Its offline queue remains on the device.`);
      setDevices((items) =>
        items.map((item) =>
          item.device_id === device.device_id
            ? { ...item, revoked_at: new Date().toISOString() }
            : item,
        ),
      );
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not revoke device.");
    }
  }

  if (loading) {
    return <p className="loading-placeholder" aria-live="polite">Loading mobile controls…</p>;
  }

  if (!draft || !settings) {
    return (
      <div className="space-y-4">
        <div className="page-heading">
          <div>
            <p className="page-eyebrow">MOBILE OPERATIONS</p>
            <h1 className="page-title">Mobile settings & devices</h1>
          </div>
        </div>
        {error && <p className="error-message">{error}</p>}
        <button className="secondary-button" type="button" onClick={load}>Retry</button>
      </div>
    );
  }

  const fieldsClass = "mobile-settings-fields";
  const fieldClass = "login-field";

  return (
    <div className="space-y-5">
      <div className="page-heading">
        <div>
          <p className="page-eyebrow">MOBILE OPERATIONS</p>
          <h1 className="page-title">Mobile settings & devices</h1>
          <p className="page-description">
            Publish bounded app settings, cache guidance, and device access controls.
          </p>
        </div>
        <button className="primary-button" type="button" onClick={save} disabled={saving}>
          {saving ? "Publishing…" : "Publish settings"}
        </button>
      </div>
      {error && <p className="error-message" role="alert">{error}</p>}
      {notice && <p className="mobile-settings-notice" role="status">{notice}</p>}

      <section className="surface-card mobile-settings-card">
        <div className="panel-heading">
          <div>
            <h2 className="panel-title">Remote app configuration</h2>
            <p className="panel-subtitle">Revision {settings.revision} · Schema v1</p>
          </div>
          <span className="panel-count">{settings.updated_at ? formatDate(settings.updated_at) : "Defaults"}</span>
        </div>
        <div className={fieldsClass}>
          <label className={fieldClass}>
            <span>Minimum supported app version</span>
            <input
              className="filter-input"
              value={draft.app_config.minimum_supported_version}
              onChange={(event) => updateAppConfig("minimum_supported_version", event.target.value)}
              placeholder="0.0.0 (no minimum)"
            />
          </label>
          <label className={fieldClass}>
            <span>Android update/store URL</span>
            <input
              className="filter-input"
              type="url"
              value={draft.app_config.update_url ?? ""}
              onChange={(event) => updateAppConfig("update_url", event.target.value || null)}
              placeholder="https://play.google.com/store/apps/details?id=…"
            />
          </label>
          <label className={fieldClass}>
            <span>JPEG quality (40–100)</span>
            <input
              className="filter-input"
              type="number"
              min={40}
              max={100}
              value={draft.app_config.camera.jpeg_quality}
              onChange={(event) => updateCamera("jpeg_quality", Number(event.target.value))}
            />
          </label>
          <label className={fieldClass}>
            <span>Maximum camera width (320–4096 px)</span>
            <input
              className="filter-input"
              type="number"
              min={320}
              max={4096}
              value={draft.app_config.camera.max_width}
              onChange={(event) => updateCamera("max_width", Number(event.target.value))}
            />
          </label>
          <label className={fieldClass}>
            <span>Maximum camera height (240–3072 px)</span>
            <input
              className="filter-input"
              type="number"
              min={240}
              max={3072}
              value={draft.app_config.camera.max_height}
              onChange={(event) => updateCamera("max_height", Number(event.target.value))}
            />
          </label>
          <label className={fieldClass}>
            <span>Minimum inspection confidence (0–100)</span>
            <input
              className="filter-input"
              type="number"
              min={0}
              max={100}
              value={draft.app_config.inspection.min_confidence}
              onChange={(event) =>
                updateInspection("min_confidence", Number(event.target.value))
              }
            />
          </label>
          <label className={fieldClass}>
            <span>Maximum GPS accuracy (1–1000 m)</span>
            <input
              className="filter-input"
              type="number"
              min={1}
              max={1000}
              value={draft.app_config.inspection.max_gps_accuracy_m}
              onChange={(event) =>
                updateInspection("max_gps_accuracy_m", Number(event.target.value))
              }
            />
          </label>
          <label className="mobile-settings-checkbox">
            <input
              type="checkbox"
              checked={draft.app_config.inspection.gps_required}
              onChange={(event) => updateInspection("gps_required", event.target.checked)}
            />
            Require GPS for inspection
          </label>
          <label className="mobile-settings-checkbox">
            <input
              type="checkbox"
              checked={draft.app_config.inspection.compass_enabled}
              onChange={(event) => updateInspection("compass_enabled", event.target.checked)}
            />
            Enable optional compass metadata
          </label>
        </div>
        <p className="mobile-settings-help">
          Devices should keep their last valid revision when offline. A client must compare versions
          and show the update URL; this repository does not contain the Flutter app that implements
          that behavior.
        </p>
      </section>

      <section className="surface-card mobile-settings-card">
        <div className="panel-heading">
          <div>
            <h2 className="panel-title">Offline cache policy</h2>
            <p className="panel-subtitle">Policy guidance for supported client versions</p>
          </div>
        </div>
        <div className={fieldsClass}>
          <label className={fieldClass}>
            <span>Storage quota (64 MiB–20 GiB)</span>
            <input
              className="filter-input"
              type="number"
              min={67_108_864}
              max={21_474_836_480}
              value={draft.cache_policy.storage_quota_bytes}
              onChange={(event) =>
                updatePolicy("storage_quota_bytes", Number(event.target.value))
              }
            />
          </label>
          <label className={fieldClass}>
            <span>Verified record retention days (0 = no automatic purge)</span>
            <input
              className="filter-input"
              type="number"
              min={0}
              max={3650}
              value={draft.cache_policy.verified_record_retention_days}
              onChange={(event) =>
                updatePolicy("verified_record_retention_days", Number(event.target.value))
              }
            />
          </label>
          <label className={fieldClass}>
            <span>Purge schedule</span>
            <select
              className="filter-input"
              value={draft.cache_policy.purge_schedule}
              onChange={(event) =>
                updatePolicy(
                  "purge_schedule",
                  event.target.value as MobileSettingsUpdate["cache_policy"]["purge_schedule"],
                )
              }
            >
              <option value="manual">Manual</option>
              <option value="daily">Daily</option>
              <option value="weekly">Weekly</option>
            </select>
          </label>
          <div className="login-field">
            <span>Encryption policy</span>
            <strong className="mobile-settings-readonly">
              {draft.cache_policy.encryption_policy}
            </strong>
          </div>
        </div>
        <p className="mobile-settings-help">
          Never purge pending or unsynced records. Only a client-confirmed synced and verified local
          record may be eligible; missing photos must not block safe metadata handling. This policy
          does not delete server records or migrate encryption. Offline devices retain their last
          received policy, and usage is unavailable until a device reports it.
        </p>
      </section>

      <section className="surface-card mobile-settings-card">
        <div className="panel-heading">
          <div>
            <h2 className="panel-title">Provisioned devices</h2>
            <p className="panel-subtitle">Metrics are shown only when voluntarily reported by the app.</p>
          </div>
          <span className="panel-count">{devices.length}</span>
        </div>
        {devices.length === 0 ? (
          <div className="empty-state">No device has enrolled yet.</div>
        ) : (
          <div className="table-scroll mobile-device-scroll">
            <table className="records-table mobile-device-table">
              <thead>
                <tr>
                  <th>Device</th>
                  <th>App version</th>
                  <th>Last seen</th>
                  <th>Metrics reported</th>
                  <th>Battery</th>
                  <th>Device storage used</th>
                  <th>Key fingerprint</th>
                  <th>Access</th>
                </tr>
              </thead>
              <tbody>
                {devices.map((device) => (
                  <tr key={device.device_id}>
                    <td>{device.device_id}<small>{device.user_id}</small></td>
                    <td>{device.app_version}</td>
                    <td>{formatDate(device.last_seen_at)}</td>
                    <td>{formatDate(device.metrics_reported_at)}</td>
                    <td>{device.battery_percent === null ? "Not reported" : `${device.battery_percent}%`}</td>
                    <td>{formatBytes(device.storage_used_bytes)} / {formatBytes(device.storage_total_bytes)}</td>
                    <td><code>{device.public_key_fingerprint.slice(0, 16)}…</code></td>
                    <td>
                      {device.revoked_at ? (
                        <span className="status-pill status-pill-review">Revoked</span>
                      ) : (
                        <button
                          type="button"
                          className="mobile-revoke-button"
                          onClick={() => revoke(device)}
                        >
                          Revoke
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="mobile-settings-help">
          Revocation is enforced by FastAPI on subsequent sync for enrolled devices; an offline
          device learns about it when it reconnects. Its pending local records are not erased.
        </p>
      </section>

      <section className="surface-card mobile-settings-card">
        <div className="panel-heading">
          <div>
            <h2 className="panel-title">Configuration audit history</h2>
            <p className="panel-subtitle">Immutable settings revisions and publishing admin.</p>
          </div>
        </div>
        <div className="mobile-history-list">
          {history.length === 0 ? (
            <p className="mobile-settings-help">No settings revisions have been published.</p>
          ) : history.map((entry) => (
            <div className="mobile-history-row" key={entry.revision}>
              <strong>Revision {entry.revision}</strong>
              <span>{formatDate(entry.updated_at)}</span>
              <small>{entry.updated_by ?? "System default"}</small>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
