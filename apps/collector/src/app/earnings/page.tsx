'use client';

import { useCallback, useEffect, useState } from 'react';
import {
  errorMessage, formatDate, formatKg, formatRs, type Sale,
} from '@eco/api-client';
import {
  Button, Icon, LinkButton, Loading, Note, StatusBadge, TabBar, useI18n,
} from '@eco/ui';
import { api, materialLabel, useCollectorGuard, useTabs } from '@/lib/cc';

interface EarningsResponse {
  confirmed_value_lkr: number;
  confirmed_commission_lkr: number;
  net_earnings_lkr: number;
  pending_sales: number;
  disputed_sales: number;
  credited_pickups: number;
  it_pickups_points: number;
  monthly_value_lkr: { month: string; value_lkr: number }[];
  sales: Sale[];
}

export default function EarningsPage() {
  const { t } = useI18n();
  const ready = useCollectorGuard();
  const tabs = useTabs(t);
  const [data, setData] = useState<EarningsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [disputing, setDisputing] = useState<string | null>(null);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setData(await api.get<EarningsResponse>('/collector/earnings'));
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    if (ready) load();
  }, [ready, load]);

  async function dispute(saleId: string) {
    if (reason.trim().length < 2) {
      setError(t('portal.dispute_reason'));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.post(`/collector/sales/${saleId}/dispute`, { reason: reason.trim() });
      setDisputing(null);
      setReason('');
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (!ready) return <div className="app"><main className="app-main"><Loading /></main></div>;

  const months = data?.monthly_value_lkr ?? [];
  const maxMonth = Math.max(1, ...months.map((m) => m.value_lkr));

  return (
    <div className="app">
      <header className="topbar">
        <div className="logo-row">
          <Icon name="wallet" />
          <div className="titles"><h1>{t('common.earnings')}</h1></div>
        </div>
        <LinkButton href="/prices/" icon="store" className="btn-inline">{t('collector.prices_title')}</LinkButton>
      </header>
      <main className="app-main">
        {error ? <Note tone="err">{error}</Note> : null}
        {!data ? (!error ? <Loading /> : null) : (
          <>
            <section className="card stack-sm">
              <p className="caption">{t('collector.net_earnings')}</p>
              <p className="strong" style={{ fontSize: 30, lineHeight: '38px' }}>{formatRs(data.net_earnings_lkr)}</p>
              <p className="caption">{t('collector.earnings_sub')}</p>
            </section>

            <section className="grid2">
              <div className="stat">
                <span className="list-icon"><Icon name="coins" size={20} /></span>
                <p className="caption">{t('collector.confirmed_value')}</p>
                <p className="strong">{formatRs(data.confirmed_value_lkr)}</p>
              </div>
              <div className="stat">
                <span className="list-icon"><Icon name="scale" size={20} /></span>
                <p className="caption">{t('collector.commission_paid')}</p>
                <p className="strong">{formatRs(data.confirmed_commission_lkr)}</p>
              </div>
              <div className="stat">
                <span className="list-icon"><Icon name="clock" size={20} /></span>
                <p className="caption">{t('collector.pending_sales')}</p>
                <p className="strong">{data.pending_sales}</p>
              </div>
              <div className="stat">
                <span className="list-icon"><Icon name="check" size={20} /></span>
                <p className="caption">{t('collector.credited_pickups')}</p>
                <p className="strong">{data.credited_pickups}</p>
              </div>
            </section>

            {months.length > 0 ? (
              <section className="card stack-sm">
                <h2>{t('portal.month')}</h2>
                <div style={{ display: 'flex', alignItems: 'flex-end', gap: 10, height: 120 }} role="img" aria-label={t('common.earnings')}>
                  {months.map((m) => (
                    <div key={m.month} style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 4 }}>
                      <div style={{ width: '100%', maxWidth: 40, height: Math.max(6, Math.round((m.value_lkr / maxMonth) * 96)), background: 'linear-gradient(180deg,#38855A,#0A6043)', borderRadius: 8 }} />
                      <span className="caption">{m.month.slice(5)}</span>
                    </div>
                  ))}
                </div>
              </section>
            ) : null}

            <section className="stack-sm">
              <h2>{t('collector.sales_title')}</h2>
              {data.sales.length === 0 ? <p className="sub">{t('collector.sale_note')}</p> : data.sales.map((sale) => (
                <article key={sale.id} className="card stack-sm">
                  <div className="between">
                    <p className="strong">{sale.yard_name || '—'}</p>
                    <StatusBadge status={sale.status} />
                  </div>
                  <p className="caption">
                    {sale.material_name || materialLabel(sale.waste_type_code || '', t)} · {formatDate(sale.created_at)}
                  </p>
                  <p className="caption">
                    {t('collector.weight_estimate')}: {formatKg(sale.estimated_kg)}
                    {sale.weight_kg !== null ? ` · ${t('portal.weighed_kg')}: ${formatKg(sale.weight_kg)}` : ''}
                  </p>
                  {sale.value_lkr !== null ? (
                    <div className="row" style={{ gap: 12, justifyContent: 'space-between' }}>
                      <span className="caption">{t('collector.sale_value')}: <strong>{formatRs(sale.value_lkr)}</strong></span>
                      <span className="caption">{t('collector.sale_commission')}: {formatRs(sale.commission_lkr)}</span>
                      <span className="caption">{t('collector.sale_net')}: <strong>{formatRs(sale.net_lkr)}</strong></span>
                    </div>
                  ) : null}
                  {sale.dispute_reason ? <Note tone="warn">{sale.dispute_reason}</Note> : null}

                  {sale.status === 'confirmed' && disputing !== sale.id ? (
                    <Button variant="ghost" icon="alert" onClick={() => { setDisputing(sale.id); setReason(''); }}>
                      {t('collector.sale_status_disputed')}
                    </Button>
                  ) : null}
                  {sale.status === 'confirmed' && disputing === sale.id ? (
                    <>
                      <label className="field">
                        {t('portal.dispute_reason')}
                        <input className="input" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={300} />
                      </label>
                      <div className="row" style={{ gap: 12 }}>
                        <Button variant="secondary" icon="x" onClick={() => setDisputing(null)}>{t('common.cancel')}</Button>
                        <Button className="grow" icon="alert" disabled={busy || reason.trim().length < 2} onClick={() => dispute(sale.id)}>
                          {t('portal.dispute_sale')}
                        </Button>
                      </div>
                    </>
                  ) : null}
                </article>
              ))}
            </section>
            <p className="caption center">{t('common.demo_data')}</p>
          </>
        )}
      </main>
      <TabBar items={tabs} />
    </div>
  );
}
