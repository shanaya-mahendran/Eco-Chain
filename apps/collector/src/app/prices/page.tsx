'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  errorMessage, formatDate, formatDistance, formatRs, type PriceRow, type Sale,
} from '@eco/api-client';
import {
  Button, Icon, LinkButton, Loading, Note, TopBar, useI18n,
} from '@eco/ui';
import { api, materialLabel, useCollectorGuard } from '@/lib/cc';

interface PricesResponse { as_of: string; radius_m: number; rows: PriceRow[] }

export default function PricesPage() {
  const { t } = useI18n();
  const ready = useCollectorGuard();
  const [data, setData] = useState<PricesResponse | null>(null);
  const [filter, setFilter] = useState<string>('all');
  const [selected, setSelected] = useState<PriceRow | null>(null);
  const [kg, setKg] = useState('');
  const [note, setNote] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await api.get<PricesResponse>('/collector/prices?radius_m=15000');
      setData(res);
      setSelected((current) => current || res.rows[0] || null);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    if (ready) load();
  }, [ready, load]);

  const materials = useMemo(() => {
    const codes = new Set<string>();
    (data?.rows || []).forEach((r) => codes.add(r.waste_type_code));
    return Array.from(codes);
  }, [data]);

  const rows = (data?.rows || []).filter((r) => filter === 'all' || r.waste_type_code === filter);
  const bestYardId = rows[0]?.yard_id;
  const bestCode = rows[0]?.waste_type_code;

  async function submitSale(event: React.FormEvent) {
    event.preventDefault();
    if (!selected) return;
    const weight = Number(kg);
    if (!Number.isFinite(weight) || weight <= 0) {
      setError(t('collector.weight_estimate'));
      return;
    }
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await api.post<Sale>('/collector/sales', {
        yard_id: selected.yard_id,
        waste_type_code: selected.waste_type_code,
        estimated_kg: weight,
        note: note.trim() || null,
      });
      setMessage(t('collector.sale_sent'));
      setKg('');
      setNote('');
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (!ready) return <div className="app"><main className="app-main"><Loading /></main></div>;

  return (
    <div className="app">
      <TopBar title={t('collector.prices_title')} subtitle={t('collector.prices_sub')} back="/earnings/" />
      <main className="app-main">
        {error ? <Note tone="err">{error}</Note> : null}
        {message ? <Note tone="ok">{message}</Note> : null}
        {!data ? (!error ? <Loading /> : null) : (
          <>
            <p className="caption">{t('collector.prices_as_of', { date: `${formatDate(data.as_of)} ${new Date(data.as_of).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}` })}</p>

            <div className="chips" role="group" aria-label={t('portal.material')}>
              <button type="button" className={`chip${filter === 'all' ? ' selected' : ''}`} onClick={() => setFilter('all')}>
                {t('portal.all')}
              </button>
              {materials.map((code) => (
                <button key={code} type="button" className={`chip${filter === code ? ' selected' : ''}`} onClick={() => setFilter(code)}>
                  {materialLabel(code, t)}
                </button>
              ))}
            </div>

            {rows.length === 0 ? <Note tone="info">{t('collector.no_offers')}</Note> : rows.map((row) => {
              const isBest = row.yard_id === bestYardId && row.waste_type_code === bestCode && filter === 'all';
              const isSelected = selected?.yard_id === row.yard_id && selected?.waste_type_code === row.waste_type_code;
              return (
                <button
                  key={`${row.yard_id}-${row.waste_type_code}`}
                  type="button"
                  className="card list-row"
                  style={{ width: '100%', textAlign: 'left', borderColor: isSelected ? 'var(--primary)' : undefined, cursor: 'pointer' }}
                  onClick={() => setSelected(row)}
                >
                  <span className="list-icon"><Icon name="store" /></span>
                  <div className="grow">
                    <p className="strong">{row.yard_name}</p>
                    <p className="caption">{materialLabel(row.waste_type_code, t)} · {row.effective_date}</p>
                    <p className="caption" style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                      <Icon name="pin" size={14} /> {t('collector.away', { distance: formatDistance(row.distance_m) })}
                    </p>
                  </div>
                  <div className="right stack-sm" style={{ alignItems: 'flex-end', gap: 4 }}>
                    <span className="strong" style={{ color: 'var(--primary)' }}>{t('collector.per_kg', { price: row.price_per_kg })}</span>
                    {isBest ? <span className="badge"><Icon name="star" size={14} /> {t('collector.prices_sub')}</span> : null}
                  </div>
                </button>
              );
            })}

            <form className="card stack-sm" onSubmit={submitSale}>
              <h2>{t('collector.record_sale')}</h2>
              {selected ? (
                <Note tone="info">
                  {selected.yard_name} · {materialLabel(selected.waste_type_code, t)} · {t('collector.per_kg', { price: selected.price_per_kg })} · {formatDate(selected.effective_date)}
                </Note>
              ) : null}
              <label className="field">
                {t('collector.weight_estimate')}
                <input className="input" type="number" inputMode="decimal" min="0.1" step="0.1" value={kg}
                       onChange={(e) => setKg(e.target.value)} placeholder="e.g. 12.5" />
              </label>
              <label className="field">
                {t('portal.dispute_reason')}
                <input className="input" value={note} onChange={(e) => setNote(e.target.value)} maxLength={200} placeholder="—" />
              </label>
              {selected && kg && Number(kg) > 0 ? (
                <p className="body">{t('collector.sale_value')}: {formatRs(Number(kg) * selected.price_per_kg)}</p>
              ) : null}
              <Button type="submit" block icon="truck" disabled={busy || !selected || !kg}>{t('collector.send_delivery')}</Button>
              <p className="caption">{t('collector.sale_note')}</p>
            </form>

            <LinkButton href="/earnings/" variant="secondary" block icon="wallet">{t('common.earnings')}</LinkButton>
            <p className="caption center">{t('common.demo_data')}</p>
          </>
        )}
      </main>
    </div>
  );
}
