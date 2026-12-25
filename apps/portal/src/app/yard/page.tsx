'use client';

import { useCallback, useEffect, useState } from 'react';
import {
  ApiError, errorMessage, formatDate, formatKg, formatRs, type Sale,
} from '@eco/api-client';
import { Button, Icon, Loading, Note, StatusBadge, useI18n } from '@eco/ui';
import { PortalShell } from '@/components/Shell';
import { api, usePortalGuard } from '@/lib/portal';

interface YardMe { id: string; name: string; district: string; commission_rate: number }
interface YardPriceRow {
  waste_type_code: string; material_name: string; price_per_kg: number | null;
  effective_date: string | null; is_today: boolean;
}
interface YardPrices { yard_id: string; today: string; prices: YardPriceRow[] }

export default function YardPage() {
  const ready = usePortalGuard(['yard']);
  return <PortalShell title="Yard" subtitle="Daily scrap prices and collector deliveries.">{ready ? <YardBody /> : <Loading />}</PortalShell>;
}

function YardBody() {
  const { t } = useI18n();
  const [me, setMe] = useState<YardMe | null>(null);
  const [prices, setPrices] = useState<YardPriceRow[]>([]);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [sales, setSales] = useState<Sale[]>([]);
  const [weights, setWeights] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [confirmInfo, setConfirmInfo] = useState<{ message: string; confirm: string[] } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [profile, priceRes, saleRes] = await Promise.all([
        api.get<YardMe>('/yard/me'),
        api.get<YardPrices>('/yard/prices'),
        api.get<{ sales: Sale[] }>('/yard/sales'),
      ]);
      setMe(profile);
      setPrices(priceRes.prices);
      setEdits(Object.fromEntries(priceRes.prices.map((p) => [p.waste_type_code, p.price_per_kg !== null ? String(p.price_per_kg) : ''])));
      setSales(saleRes.sales);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  async function publish(filter: string | null, confirm: boolean) {
    const rows = prices
      .filter((p) => (filter === null || p.waste_type_code === filter))
      .map((p) => ({ waste_type_code: p.waste_type_code, price_per_kg: Number(edits[p.waste_type_code]) }))
      .filter((p) => Number.isFinite(p.price_per_kg) && p.price_per_kg > 0);
    if (rows.length === 0) {
      setError(t('portal.yard_prices_sub'));
      return;
    }
    setBusy(confirm ? 'confirm' : 'publish');
    setError(null);
    setMessage(null);
    try {
      await api.post('/yard/prices/publish', { prices: rows, confirm });
      setConfirmInfo(null);
      setMessage(t('portal.published'));
      await load();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409 && err.detail && typeof err.detail === 'object') {
        const detail = err.detail as { code?: string; message?: string; confirm?: string[] };
        if (detail.code === 'confirm_required') {
          setConfirmInfo({ message: detail.message || '', confirm: detail.confirm || [] });
          setBusy(null);
          return;
        }
      }
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  async function confirmSale(sale: Sale) {
    const weight = Number(weights[sale.id]);
    if (!Number.isFinite(weight) || weight <= 0) {
      setError(t('portal.enter_weight'));
      return;
    }
    setBusy(sale.id);
    setError(null);
    try {
      await api.post(`/yard/sales/${sale.id}/confirm`, { weight_kg: weight });
      setMessage(`${t('portal.confirm_sale')}: ${formatKg(weight)}`);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  async function disputeSale(sale: Sale) {
    setBusy(sale.id);
    setError(null);
    try {
      await api.post(`/yard/sales/${sale.id}/dispute`, { reason: t('portal.dispute_sale') });
      setMessage(t('portal.sale_disputed'));
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      {error ? <Note tone="err">{error}</Note> : null}
      {message ? <Note tone="ok">{message}</Note> : null}
      {me ? <p className="caption">{me.name} · {me.district} · {t('collector.commission_paid')}: {Math.round(me.commission_rate * 1000) / 10}%</p> : null}

      <section className="card stack-sm">
        <div className="between">
          <h2>{t('portal.yard_prices')}</h2>
          <Button icon="truck" disabled={busy !== null} onClick={() => publish(null, false)}>{t('portal.publish')}</Button>
        </div>
        <p className="sub">{t('portal.yard_prices_sub')}</p>
        <div className="table-wrap">
          <table className="eco">
            <thead>
              <tr><th>{t('portal.material')}</th><th>Rs. / kg</th><th>{t('portal.effective_from')}</th><th /></tr>
            </thead>
            <tbody>
              {prices.map((row) => (
                <tr key={row.waste_type_code}>
                  <td>{row.material_name}</td>
                  <td>
                    <input className="input" style={{ maxWidth: 140 }} type="number" inputMode="decimal" min="0.01" step="0.01"
                           value={edits[row.waste_type_code] ?? ''} placeholder="0.00"
                           onChange={(e) => setEdits((prev) => ({ ...prev, [row.waste_type_code]: e.target.value }))} />
                  </td>
                  <td>{row.effective_date || '—'} {row.is_today ? <span className="badge">{t('collector.prices_as_of', { date: 'today' })}</span> : null}</td>
                  <td>
                    <Button variant="secondary" icon="check" disabled={busy !== null} onClick={() => publish(row.waste_type_code, false)}>
                      {t('portal.publish')}
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {confirmInfo ? (
          <Note tone="warn">
            <p className="strong">{t('portal.confirm_large_change', { list: confirmInfo.confirm.join(', ') })}</p>
            <p className="caption">{confirmInfo.message}</p>
            <div className="row" style={{ gap: 12, marginTop: 8 }}>
              <Button variant="secondary" icon="x" onClick={() => setConfirmInfo(null)}>{t('common.cancel')}</Button>
              <Button icon="check" disabled={busy !== null} onClick={() => publish(null, true)}>{t('portal.confirm_publish')}</Button>
            </div>
          </Note>
        ) : null}
      </section>

      <section className="card stack-sm">
        <h2>{t('portal.yard_sales')}</h2>
        {sales.length === 0 ? <p className="sub">{t('collector.sale_note')}</p> : (
          <div className="table-wrap">
            <table className="eco">
              <thead>
                <tr>
                  <th>{t('collector.prices_as_of', { date: '' }).replace(':', '')}</th><th>{t('portal.material')}</th>
                  <th>{t('collector.weight_estimate')}</th><th>{t('portal.weighed_kg')}</th><th>{t('portal.value_lkr')}</th><th />
                </tr>
              </thead>
              <tbody>
                {sales.map((sale) => (
                  <tr key={sale.id}>
                    <td>{sale.collector_name}<br /><span className="caption">{formatDate(sale.created_at)}</span></td>
                    <td>{sale.material_name || sale.waste_type_code}</td>
                    <td>{formatKg(sale.estimated_kg)}</td>
                    <td>{sale.weight_kg !== null ? formatKg(sale.weight_kg) : '—'}</td>
                    <td>{formatRs(sale.value_lkr)}{sale.net_lkr !== null ? <><br /><span className="caption">{t('collector.sale_net')}: {formatRs(sale.net_lkr)}</span></> : null}</td>
                    <td>
                      {sale.status === 'pending' ? (
                        <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
                          <input className="input" style={{ maxWidth: 110 }} type="number" inputMode="decimal" min="0.1" step="0.1"
                                 placeholder={t('portal.enter_weight')} value={weights[sale.id] ?? ''}
                                 onChange={(e) => setWeights((prev) => ({ ...prev, [sale.id]: e.target.value }))} />
                          <Button icon="check" disabled={busy === sale.id} onClick={() => confirmSale(sale)}>{t('portal.confirm_sale')}</Button>
                          <Button variant="ghost" icon="alert" disabled={busy === sale.id} onClick={() => disputeSale(sale)}>{t('portal.dispute_sale')}</Button>
                        </div>
                      ) : (
                        <div className="stack-sm">
                          <StatusBadge status={sale.status} />
                          {sale.dispute_reason ? <span className="caption">{sale.dispute_reason}</span> : null}
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <p className="caption"><Icon name="info" size={14} /> {t('collector.sale_note')}</p>
    </>
  );
}
