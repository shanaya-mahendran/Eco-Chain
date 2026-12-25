'use client';

import { useCallback, useEffect, useState } from 'react';
import {
  errorMessage, formatDate, formatKg, formatRs, type Sale,
} from '@eco/api-client';
import { Button, Icon, Loading, Note, StatusBadge, useI18n } from '@eco/ui';
import { PortalShell } from '@/components/Shell';
import { api, todayIso, usePortalGuard } from '@/lib/portal';

type Section = 'overview' | 'review' | 'collectors' | 'rates' | 'settings' | 'stickers' | 'sales' | 'settlements' | 'audit';

const SECTIONS: { id: Section; key: string; icon: 'chart' | 'shield' | 'user' | 'coins' | 'settings' | 'qr' | 'scale' | 'store' | 'list' }[] = [
  { id: 'overview', key: 'portal.overview_title', icon: 'chart' },
  { id: 'review', key: 'portal.review_title', icon: 'shield' },
  { id: 'collectors', key: 'portal.collectors_title', icon: 'user' },
  { id: 'rates', key: 'portal.rates_title', icon: 'coins' },
  { id: 'settings', key: 'portal.settings_title', icon: 'settings' },
  { id: 'stickers', key: 'portal.stickers_title', icon: 'qr' },
  { id: 'sales', key: 'portal.yard_sales', icon: 'scale' },
  { id: 'settlements', key: 'portal.settlements', icon: 'store' },
  { id: 'audit', key: 'portal.audit_title', icon: 'list' },
];

export default function AdminPage() {
  const ready = usePortalGuard(['admin']);
  return (
    <PortalShell title="Admin" subtitle="Operations, review queue, rates, settings and audit.">
      {ready ? <AdminBody /> : <Loading />}
    </PortalShell>
  );
}

function AdminBody() {
  const { t } = useI18n();
  const [section, setSection] = useState<Section>('overview');
  return (
    <>
      <div className="chips" role="tablist" aria-label="Admin sections">
        {SECTIONS.map((s) => (
          <button key={s.id} type="button" role="tab" aria-selected={section === s.id} className={`chip${section === s.id ? ' selected' : ''}`}
                  onClick={() => setSection(s.id)}>
            <Icon name={s.icon} size={16} /> {t(s.key)}
          </button>
        ))}
      </div>
      {section === 'overview' ? <OverviewSection /> : null}
      {section === 'review' ? <ReviewSection /> : null}
      {section === 'collectors' ? <CollectorsSection /> : null}
      {section === 'rates' ? <RatesSection /> : null}
      {section === 'settings' ? <SettingsSection /> : null}
      {section === 'stickers' ? <StickersSection /> : null}
      {section === 'sales' ? <SalesSection /> : null}
      {section === 'settlements' ? <SettlementsSection /> : null}
      {section === 'audit' ? <AuditSection /> : null}
    </>
  );
}

// --- overview ---

interface Overview {
  households: number; stickers_unused: number; collectors_active: number; collectors_available: number;
  requests_today: number; credited_pickups: number; held_for_review: number; credited_today: number;
  yards: number; pending_sales: number; disputed_sales: number; active_vouchers: number;
}

function OverviewSection() {
  const { t } = useI18n();
  const [data, setData] = useState<Overview | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.get<Overview>('/admin/overview').then(setData).catch((err) => setError(errorMessage(err)));
  }, []);
  if (error) return <Note tone="err">{error}</Note>;
  if (!data) return <Loading />;
  const cards: { label: string; value: number }[] = [
    { label: t('portal.households'), value: data.households },
    { label: t('portal.stickers_title'), value: data.stickers_unused },
    { label: t('portal.collectors'), value: data.collectors_active },
    { label: t('collector.available_now'), value: data.collectors_available },
    { label: `${t('portal.requests')} (${t('household.pickup_today')})`, value: data.requests_today },
    { label: t('portal.credited_pickups'), value: data.credited_pickups },
    { label: t('portal.held'), value: data.held_for_review },
    { label: t('collector.sale_status_pending'), value: data.pending_sales },
    { label: t('collector.sale_status_disputed'), value: data.disputed_sales },
    { label: t('portal.sales'), value: data.yards },
    { label: t('household.voucher_active'), value: data.active_vouchers },
    { label: `${t('portal.credited_pickups')} (${t('household.pickup_today')})`, value: data.credited_today },
  ];
  return (
    <section className="grid3">
      {cards.map((c) => (
        <div key={c.label} className="stat">
          <p className="caption">{c.label}</p>
          <p className="strong" style={{ fontSize: 26 }}>{c.value}</p>
        </div>
      ))}
    </section>
  );
}

// --- review queue ---

interface HeldItem { waste_type_id: string; bag_size: string; bags: number; estimated_kg: number; points: number }
interface HeldTx {
  id: string; method: string; status: string; captured_at: string; received_at: string; distance_m: number | null;
  fraud_reasons: { rule?: string; detail?: string }[] | null; collector_name: string | null; collector_id: string | null;
  district: string | null; ward: string | null; items: HeldItem[]; potential_points: number;
}

function ReviewSection() {
  const { t } = useI18n();
  const [rows, setRows] = useState<HeldTx[] | null>(null);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await api.get<{ held: HeldTx[] }>('/admin/review');
      setRows(res.held);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  async function decide(tx: HeldTx, decision: 'release' | 'reject') {
    setBusy(tx.id);
    setError(null);
    setMessage(null);
    try {
      const res = await api.post<{ status: string; points_awarded: number }>(`/admin/review/${tx.id}`, {
        decision, note: (notes[tx.id] || '').trim() || null,
      });
      setMessage(`${tx.id.slice(0, 8)} → ${res.status} (${res.points_awarded} pts)`);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="stack">
      {error ? <Note tone="err">{error}</Note> : null}
      {message ? <Note tone="ok">{message}</Note> : null}
      {!rows ? (!error ? <Loading /> : null) : rows.length === 0 ? <Note tone="info">{t('portal.no_review')}</Note> : rows.map((tx) => (
        <article key={tx.id} className="card stack-sm">
          <div className="between">
            <p className="strong">{tx.collector_name || tx.collector_id || '—'} · {tx.method}</p>
            <StatusBadge status="held" />
          </div>
          <p className="caption">
            {formatDate(tx.captured_at)} · {tx.district || '—'} · {tx.ward || '—'} · {t('portal.potential_points')}: {tx.potential_points}
            {tx.distance_m !== null ? ` · ${Math.round(tx.distance_m)} m` : ''}
          </p>
          <p className="body">
            {tx.items.map((i, idx) => (
              <span key={idx} className="badge amber" style={{ marginRight: 6 }}>{i.bags} × {i.bag_size} · {i.points} pts</span>
            ))}
          </p>
          {tx.fraud_reasons && tx.fraud_reasons.length > 0 ? (
            <Note tone="warn">
              {t('portal.flags')}: {tx.fraud_reasons.map((f, idx) => (
                <span key={idx} className="badge error" style={{ marginRight: 6 }}>{f.rule || f.detail || JSON.stringify(f)}</span>
              ))}
            </Note>
          ) : null}
          <label className="field">
            {t('portal.review_note')}
            <input className="input" value={notes[tx.id] || ''} onChange={(e) => setNotes((prev) => ({ ...prev, [tx.id]: e.target.value }))} maxLength={300} />
          </label>
          <div className="row" style={{ gap: 12 }}>
            <Button variant="secondary" icon="x" disabled={busy === tx.id} onClick={() => decide(tx, 'reject')}>{t('portal.reject')}</Button>
            <Button className="grow" icon="check" disabled={busy === tx.id} onClick={() => decide(tx, 'release')}>{t('portal.release')}</Button>
          </div>
        </article>
      ))}
    </section>
  );
}

// --- collectors ---

interface CollectorRow {
  id: string; username: string; display_name: string; vehicle_type: string; capacity_kg: number;
  district: string; active: boolean; available: boolean;
}

function CollectorsSection() {
  const { t } = useI18n();
  const [rows, setRows] = useState<CollectorRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({ username: '', display_name: '', password: '', vehicle_type: 'handcart', capacity_kg: '50', district: 'Colombo', lat: '', lng: '' });

  const load = useCallback(async () => {
    try {
      const res = await api.get<{ collectors: CollectorRow[] }>('/admin/collectors');
      setRows(res.collectors);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  async function toggle(row: CollectorRow) {
    setBusy(true);
    setError(null);
    try {
      await api.patch(`/admin/collectors/${row.id}`, { active: !row.active });
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function create(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const body: Record<string, unknown> = {
        username: form.username.trim().toLowerCase(), display_name: form.display_name.trim(), password: form.password,
        vehicle_type: form.vehicle_type, capacity_kg: Number(form.capacity_kg) || 50, district: form.district.trim() || 'Colombo',
      };
      if (form.lat && form.lng) { body.lat = Number(form.lat); body.lng = Number(form.lng); }
      const created = await api.post<CollectorRow>('/admin/collectors', body);
      setMessage(`${t('portal.add_collector')}: ${created.username}`);
      setForm({ username: '', display_name: '', password: '', vehicle_type: 'handcart', capacity_kg: '50', district: 'Colombo', lat: '', lng: '' });
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="stack">
      {error ? <Note tone="err">{error}</Note> : null}
      {message ? <Note tone="ok">{message}</Note> : null}
      <form className="card stack-sm" onSubmit={create}>
        <h2>{t('portal.add_collector')}</h2>
        <div className="grid3">
          <label className="field">{t('collector.username')}<input className="input" value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} placeholder="new.collector" /></label>
          <label className="field">{t('portal.display_name')}<input className="input" value={form.display_name} onChange={(e) => setForm({ ...form, display_name: e.target.value })} /></label>
          <label className="field">{t('portal.initial_password')}<input className="input" type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></label>
          <label className="field">{t('collector.vehicle')}
            <select className="input" value={form.vehicle_type} onChange={(e) => setForm({ ...form, vehicle_type: e.target.value })}>
              {['foot', 'bike', 'handcart', 'three_wheeler', 'van'].map((v) => <option key={v} value={v}>{v}</option>)}
            </select>
          </label>
          <label className="field">{t('collector.capacity')} (kg)<input className="input" type="number" value={form.capacity_kg} onChange={(e) => setForm({ ...form, capacity_kg: e.target.value })} /></label>
          <label className="field">{t('portal.district')}<input className="input" value={form.district} onChange={(e) => setForm({ ...form, district: e.target.value })} /></label>
          <label className="field">Lat<input className="input" value={form.lat} onChange={(e) => setForm({ ...form, lat: e.target.value })} placeholder="6.9300" /></label>
          <label className="field">Lng<input className="input" value={form.lng} onChange={(e) => setForm({ ...form, lng: e.target.value })} placeholder="79.8600" /></label>
        </div>
        <Button type="submit" icon="plus" disabled={busy || form.username.length < 3 || form.display_name.length < 2 || form.password.length < 8}>
          {t('portal.add_collector')}
        </Button>
      </form>

      {!rows ? <Loading /> : (
        <div className="card table-wrap">
          <table className="eco">
            <thead>
              <tr><th>{t('portal.display_name')}</th><th>{t('collector.username')}</th><th>{t('collector.vehicle')}</th><th>{t('portal.district')}</th><th>{t('collector.capacity')}</th><th>{t('collector.available_now')}</th><th /></tr>
            </thead>
            <tbody>
              {rows.map((c) => (
                <tr key={c.id}>
                  <td className="strong">{c.display_name}</td><td>{c.username}</td><td>{c.vehicle_type}</td><td>{c.district}</td>
                  <td>{c.capacity_kg} kg</td>
                  <td>{c.active ? t('portal.account_active') : t('portal.account_inactive')} · {c.available ? '✓' : '—'}</td>
                  <td>
                    <Button variant="secondary" icon={c.active ? 'x' : 'check'} disabled={busy} onClick={() => toggle(c)}>
                      {c.active ? t('portal.deactivate') : t('portal.activate')}
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

// --- rates ---

interface RateRow {
  id: string; code: string; category: string; name: string; unit_label: string;
  estimated_kg_per_unit: number; points_per_unit: number; effective_from: string; effective_to: string | null; active: boolean;
}

function RatesSection() {
  const { t } = useI18n();
  const [rows, setRows] = useState<RateRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({ code: '', points: '', from: todayIso(1), kg: '' });

  const load = useCallback(async () => {
    try {
      const res = await api.get<{ waste_types: RateRow[] }>('/admin/waste-types');
      setRows(res.waste_types);
      setForm((f) => ({ ...f, code: f.code || res.waste_types[0]?.code || '' }));
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  const codes = Array.from(new Set((rows || []).map((r) => r.code)));

  async function create(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const body: Record<string, unknown> = { waste_type_code: form.code, points_per_unit: Number(form.points), effective_from: form.from };
      if (form.kg) body.estimated_kg_per_unit = Number(form.kg);
      await api.post('/admin/waste-types/rates', body);
      setMessage(t('portal.rates_saved'));
      setForm({ ...form, points: '', kg: '' });
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="stack">
      {error ? <Note tone="err">{error}</Note> : null}
      {message ? <Note tone="ok">{message}</Note> : null}
      <form className="card stack-sm" onSubmit={create}>
        <h2>{t('portal.new_rate')}</h2>
        <div className="grid3">
          <label className="field">{t('portal.material')}
            <select className="input" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })}>
              {codes.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </label>
          <label className="field">{t('portal.new_points')}<input className="input" type="number" min="0" value={form.points} onChange={(e) => setForm({ ...form, points: e.target.value })} /></label>
          <label className="field">{t('portal.effective_from')}<input className="input" type="date" value={form.from} onChange={(e) => setForm({ ...form, from: e.target.value })} /></label>
          <label className="field">kg / unit (optional)<input className="input" type="number" step="0.01" value={form.kg} onChange={(e) => setForm({ ...form, kg: e.target.value })} /></label>
        </div>
        <Button type="submit" icon="plus" disabled={busy || !form.code || form.points === '' || !form.from}>{t('portal.new_rate')}</Button>
        <p className="caption">{t('portal.rates_title')}: {t('portal.effective_from')} → {t('portal.to')}</p>
      </form>
      {!rows ? <Loading /> : (
        <div className="card table-wrap">
          <table className="eco">
            <thead>
              <tr><th>{t('portal.material')}</th><th>{t('portal.new_points')}</th><th>kg / unit</th><th>{t('portal.effective_from')}</th><th>{t('portal.to')}</th></tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  <td className="strong">{r.code}<br /><span className="caption">{r.name}</span></td>
                  <td>{r.points_per_unit}</td><td>{r.estimated_kg_per_unit}</td>
                  <td>{r.effective_from}</td><td>{r.effective_to || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

// --- settings ---

const SETTING_LABELS: Record<string, string> = {
  matching_radius_m: 'Matching radius (m)', radius_widen_factor: 'Radius widen factor', require_same_district: 'Require same district',
  offer_timeout_minutes: 'Offer timeout (minutes)', code_ttl_minutes: 'Code lifetime (minutes)', pin_max_attempts: 'PIN max attempts',
  verify_max_distance_m: 'Max GPS distance for verify (m)', sticker_max_distance_m: 'Max GPS distance for sticker (m)',
  sync_gap_max_hours: 'Max sync gap (hours)', clock_drift_max_minutes: 'Max clock drift (minutes)', volume_max_units: 'Max volume (units)',
  impossible_travel_kmh: 'Impossible travel speed (km/h)', repeated_pair_window_days: 'Repeated pair window (days)',
  repeated_pair_max: 'Repeated pair max', commission_rate: 'Commission rate (0.02–0.05)', price_change_alert_pct: 'Price change alert',
  suppression_min_households: 'Suppression min households', points_value_lkr: 'Points value (Rs.)', voucher_presets: 'Voucher presets (comma separated)',
  voucher_expiry_days: 'Voucher expiry (days)', route_max_zones: 'Route max zones', redemption_pin_max_attempts: 'Redemption PIN max attempts',
  redemption_pin_lock_minutes: 'Redemption PIN lock (minutes)',
};

function SettingsSection() {
  const { t } = useI18n();
  const [original, setOriginal] = useState<Record<string, unknown> | null>(null);
  const [values, setValues] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await api.get<{ settings: Record<string, unknown> }>('/admin/settings');
      setOriginal(res.settings);
      setValues(Object.fromEntries(Object.entries(res.settings).map(([k, v]) => [k, Array.isArray(v) ? v.join(', ') : String(v)])));
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  function parseValue(key: string, raw: unknown, text: string): unknown {
    if (Array.isArray(raw)) return text.split(',').map((p) => Number(p.trim())).filter((n) => Number.isFinite(n));
    if (typeof raw === 'boolean') return text.trim().toLowerCase() === 'true';
    return Number(text);
  }

  async function save() {
    if (!original) return;
    const changed: Record<string, unknown> = {};
    for (const [key, raw] of Object.entries(original)) {
      const next = values[key] ?? '';
      const before = Array.isArray(raw) ? raw.join(', ') : String(raw);
      if (next.trim() !== before.trim()) changed[key] = parseValue(key, raw, next);
    }
    if (Object.keys(changed).length === 0) {
      setMessage(t('portal.settings_saved'));
      return;
    }
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const res = await api.patch<{ settings: Record<string, unknown> }>('/admin/settings', { values: changed });
      setOriginal(res.settings);
      setValues(Object.fromEntries(Object.entries(res.settings).map(([k, v]) => [k, Array.isArray(v) ? v.join(', ') : String(v)])));
      setMessage(t('portal.settings_saved'));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card stack-sm">
      <h2>{t('portal.settings_title')}</h2>
      {error ? <Note tone="err">{error}</Note> : null}
      {message ? <Note tone="ok">{message}</Note> : null}
      {!original ? (!error ? <Loading /> : null) : (
        <>
          <div className="grid3">
            {Object.keys(original).map((key) => (
              <label key={key} className="field">
                {SETTING_LABELS[key] || key}
                <input className="input" value={values[key] ?? ''} onChange={(e) => setValues((prev) => ({ ...prev, [key]: e.target.value }))} />
              </label>
            ))}
          </div>
          <Button icon="check" disabled={busy} onClick={save}>{t('portal.save_settings')}</Button>
        </>
      )}
    </section>
  );
}

// --- stickers ---

interface StickerRow { code: string; status: string; activated_at: string | null; created_at: string | null }

function StickersSection() {
  const { t } = useI18n();
  const [rows, setRows] = useState<StickerRow[] | null>(null);
  const [count, setCount] = useState('10');
  const [generated, setGenerated] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await api.get<{ stickers: StickerRow[] }>('/admin/stickers');
      setRows(res.stickers);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  async function generate() {
    setBusy(true);
    setError(null);
    try {
      const res = await api.post<{ codes: string[] }>('/admin/stickers/generate', { count: Math.max(1, Math.min(200, Number(count) || 1)) });
      setGenerated(res.codes);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function revoke(code: string) {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/admin/stickers/${encodeURIComponent(code)}/revoke`);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="stack">
      {error ? <Note tone="err">{error}</Note> : null}
      <div className="card stack-sm">
        <h2>{t('portal.stickers_title')}</h2>
        <div className="row" style={{ gap: 12, alignItems: 'flex-end', flexWrap: 'wrap' }}>
          <label className="field" style={{ maxWidth: 160 }}>
            {t('portal.generate_stickers')}
            <input className="input" type="number" min="1" max="200" value={count} onChange={(e) => setCount(e.target.value)} />
          </label>
          <Button icon="plus" disabled={busy} onClick={generate}>{t('portal.generate_stickers')}</Button>
        </div>
        {generated.length > 0 ? (
          <div className="stack-sm">
            <p className="caption">{t('portal.stickers_title')} (+{generated.length})</p>
            <p className="code-box" style={{ fontSize: 13, minHeight: 0, padding: '10px 12px', wordWrap: 'break-word' }}>{generated.join('  ')}</p>
          </div>
        ) : null}
      </div>
      {!rows ? <Loading /> : (
        <div className="card table-wrap">
          <table className="eco">
            <thead>
              <tr><th>{t('household.my_sticker')}</th><th>{t('portal.role_admin')}</th><th>{t('portal.effective_from')}</th><th /></tr>
            </thead>
            <tbody>
              {rows.map((s) => (
                <tr key={s.code}>
                  <td className="strong" style={{ letterSpacing: 0.5 }}>{s.code}</td>
                  <td>
                    <span className={`badge${s.status === 'revoked' ? ' error' : s.status === 'unused' ? ' muted' : ''}`}>
                      {s.status === 'revoked' ? t('portal.sticker_revoked') : s.status === 'unused' ? t('portal.sticker_unused') : t('portal.sticker_active')}
                    </span>
                  </td>
                  <td>{s.activated_at ? formatDate(s.activated_at) : '—'}</td>
                  <td>{s.status !== 'revoked' ? <Button variant="ghost" icon="trash" disabled={busy} onClick={() => revoke(s.code)}>{t('portal.revoke')}</Button> : null}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

// --- disputed sales ---

function SalesSection() {
  const { t } = useI18n();
  const [rows, setRows] = useState<Sale[] | null>(null);
  const [weights, setWeights] = useState<Record<string, string>>({});
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await api.get<{ sales: Sale[] }>('/admin/sales?status=disputed');
      setRows(res.sales);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  async function resolve(sale: Sale) {
    const weight = Number(weights[sale.id]);
    if (!Number.isFinite(weight) || weight <= 0) {
      setError(t('portal.enter_weight'));
      return;
    }
    setBusy(sale.id);
    setError(null);
    try {
      const res = await api.post<Sale>(`/admin/sales/${sale.id}/resolve`, { weight_kg: weight, note: (notes[sale.id] || '').trim() || null });
      setMessage(`${sale.id.slice(0, 8)} → ${res.status} · ${formatKg(res.weight_kg)} · ${formatRs(res.value_lkr)}`);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="stack">
      {error ? <Note tone="err">{error}</Note> : null}
      {message ? <Note tone="ok">{message}</Note> : null}
      {!rows ? (!error ? <Loading /> : null) : rows.length === 0 ? <Note tone="info">{t('collector.all_synced')}</Note> : rows.map((sale) => (
        <article key={sale.id} className="card stack-sm">
          <div className="between">
            <p className="strong">{sale.yard_name} · {sale.material_name || sale.waste_type_code}</p>
            <StatusBadge status={sale.status} />
          </div>
          <p className="caption">
            {sale.collector_name} · {t('collector.weight_estimate')}: {formatKg(sale.estimated_kg)} · {formatDate(sale.created_at)}
          </p>
          {sale.dispute_reason ? <Note tone="warn">{sale.dispute_reason}</Note> : null}
          <div className="row" style={{ gap: 12, flexWrap: 'wrap', alignItems: 'flex-end' }}>
            <label className="field" style={{ maxWidth: 160 }}>
              {t('portal.resolve_sale')}
              <input className="input" type="number" min="0.1" step="0.1" value={weights[sale.id] ?? ''} onChange={(e) => setWeights((prev) => ({ ...prev, [sale.id]: e.target.value }))} />
            </label>
            <label className="field grow" style={{ minWidth: 200 }}>
              {t('portal.review_note')}
              <input className="input" value={notes[sale.id] ?? ''} onChange={(e) => setNotes((prev) => ({ ...prev, [sale.id]: e.target.value }))} maxLength={300} />
            </label>
            <Button icon="check" disabled={busy === sale.id} onClick={() => resolve(sale)}>{t('portal.resolve_sale')}</Button>
          </div>
        </article>
      ))}
    </section>
  );
}

// --- settlements ---

interface AdminSettlementRow {
  id: string; partner_id: string; partner_name: string | null; period_start: string; period_end: string;
  total_amount_lkr: number; status: string; created_at: string | null; paid_at: string | null;
}

function SettlementsSection() {
  const { t } = useI18n();
  const [rows, setRows] = useState<AdminSettlementRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await api.get<{ settlements: AdminSettlementRow[] }>('/admin/settlements');
      setRows(res.settlements);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  async function pay(id: string) {
    setBusy(id);
    setError(null);
    try {
      await api.post(`/admin/settlements/${id}/pay`);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="card stack-sm">
      {error ? <Note tone="err">{error}</Note> : null}
      <h2>{t('portal.settlements')}</h2>
      {!rows ? (!error ? <Loading /> : null) : rows.length === 0 ? <p className="sub">—</p> : (
        <div className="table-wrap">
          <table className="eco">
            <thead>
              <tr><th>{t('portal.role_partner')}</th><th>{t('portal.settlement_period')}</th><th>{t('portal.settlement_total')}</th><th>{t('portal.status_paid')}</th><th /></tr>
            </thead>
            <tbody>
              {rows.map((s) => (
                <tr key={s.id}>
                  <td className="strong">{s.partner_name || s.partner_id}</td>
                  <td>{s.period_start} → {s.period_end}</td>
                  <td>{formatRs(s.total_amount_lkr)}</td>
                  <td>{s.status === 'paid' ? `${t('portal.status_paid')} ${s.paid_at ? formatDate(s.paid_at) : ''}` : t('portal.status_unpaid')}</td>
                  <td>{s.status !== 'paid' ? <Button icon="check" disabled={busy === s.id} onClick={() => pay(s.id)}>{t('portal.mark_paid')}</Button> : null}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

// --- audit ---

interface AuditRow {
  id: string; actor_type: string; actor_id: string | null; action: string;
  entity_type: string | null; entity_id: string | null; detail: unknown; created_at: string;
}

function AuditSection() {
  const { t } = useI18n();
  const [rows, setRows] = useState<AuditRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.get<{ entries: AuditRow[] }>('/admin/audit?limit=100').then((r) => setRows(r.entries)).catch((err) => setError(errorMessage(err)));
  }, []);
  return (
    <section className="card stack-sm">
      {error ? <Note tone="err">{error}</Note> : null}
      <h2>{t('portal.audit_title')}</h2>
      {!rows ? (!error ? <Loading /> : null) : (
        <div className="table-wrap">
          <table className="eco">
            <thead><tr><th>{formatDate(null)}</th><th>Actor</th><th>Action</th><th>Entity</th></tr></thead>
            <tbody>
              {rows.map((a) => (
                <tr key={a.id}>
                  <td>{formatDate(a.created_at)}<br /><span className="caption">{new Date(a.created_at).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', second: '2-digit' })}</span></td>
                  <td>{a.actor_type}<br /><span className="caption">{(a.actor_id || '').slice(0, 8)}</span></td>
                  <td className="strong">{a.action}</td>
                  <td>{a.entity_type || '—'}<br /><span className="caption">{(a.entity_id || '').slice(0, 8)}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
