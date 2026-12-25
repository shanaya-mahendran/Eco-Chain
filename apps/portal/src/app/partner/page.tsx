'use client';

import { useCallback, useEffect, useState } from 'react';
import {
  errorMessage, formatDate, formatRs, type Voucher,
} from '@eco/api-client';
import { Button, Loading, Note, StatusBadge, useI18n } from '@eco/ui';
import { PortalShell } from '@/components/Shell';
import { api, usePortalGuard } from '@/lib/portal';

interface PartnerMe { id: string; name: string; district: string; address: string | null }
interface SettlementRow {
  id: string; period_start: string; period_end: string; total_amount_lkr: number;
  status: string; created_at: string | null; paid_at: string | null;
}
interface RedeemResult { voucher_id: string; status: string; value_lkr: number; points_cost: number; settlement_id: string }

export default function PartnerPage() {
  const ready = usePortalGuard(['partner']);
  return <PortalShell title="Partner store" subtitle="Check a voucher code and redeem it once.">{ready ? <PartnerBody /> : <Loading />}</PortalShell>;
}

function PartnerBody() {
  const { t } = useI18n();
  const [me, setMe] = useState<PartnerMe | null>(null);
  const [code, setCode] = useState('');
  const [voucher, setVoucher] = useState<Voucher | null>(null);
  const [settlements, setSettlements] = useState<SettlementRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [profile, settlementRes] = await Promise.all([
        api.get<PartnerMe>('/partner/me'),
        api.get<{ settlements: SettlementRow[] }>('/partner/settlements'),
      ]);
      setMe(profile);
      setSettlements(settlementRes.settlements);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  async function lookup(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setMessage(null);
    setVoucher(null);
    try {
      setVoucher(await api.post<Voucher>('/partner/vouchers/lookup', { code: code.trim().toUpperCase() }));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function redeem() {
    if (!voucher) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const res = await api.post<RedeemResult>('/partner/vouchers/redeem', { code: voucher.code });
      setMessage(t('portal.voucher_redeemed_ok', { value: res.value_lkr }));
      setVoucher({ ...voucher, status: 'redeemed', redeemed_at: new Date().toISOString() });
      await load();
    } catch (err) {
      setError(errorMessage(err));
      await load();
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {error ? <Note tone="err">{error}</Note> : null}
      {message ? <Note tone="ok">{message}</Note> : null}
      {me ? <p className="caption">{me.name} · {me.district}{me.address ? ` · ${me.address}` : ''}</p> : null}

      <section className="card stack-sm">
        <h2>{t('portal.partner_title')}</h2>
        <p className="sub">{t('portal.partner_sub')}</p>
        <form className="row" style={{ gap: 12, flexWrap: 'wrap', alignItems: 'flex-end' }} onSubmit={lookup}>
          <label className="field grow" style={{ minWidth: 220 }}>
            {t('portal.voucher_code')}
            <input className="input" value={code} onChange={(e) => setCode(e.target.value.toUpperCase())}
                   autoCapitalize="characters" autoComplete="off" spellCheck={false} placeholder="ECO-XXXXXX" maxLength={16} />
          </label>
          <Button type="submit" icon="scan" disabled={busy || code.trim().length < 4}>{t('portal.lookup')}</Button>
        </form>

        {voucher ? (
          <div className="card stack-sm" style={{ background: 'var(--soft, #CCE5C6)' }}>
            <div className="between">
              <p className="strong">{voucher.code}</p>
              <StatusBadge status={voucher.status} />
            </div>
            <p className="body">{voucher.partner_name} · {formatRs(voucher.value_lkr)} · {voucher.points_cost} pts</p>
            <p className="caption">{t('household.voucher_valid_until', { date: formatDate(voucher.expires_at) })}</p>
            {voucher.status === 'active' ? (
              <Button icon="check" disabled={busy} onClick={redeem}>{t('portal.redeem')}</Button>
            ) : null}
          </div>
        ) : null}
      </section>

      <section className="card stack-sm">
        <h2>{t('portal.settlements')}</h2>
        {settlements.length === 0 ? <p className="sub">—</p> : (
          <div className="table-wrap">
            <table className="eco">
              <thead>
                <tr><th>{t('portal.settlement_period')}</th><th>{t('portal.settlement_total')}</th><th>{t('portal.status_paid')}</th><th>{t('portal.status_unpaid')}</th></tr>
              </thead>
              <tbody>
                {settlements.map((s) => (
                  <tr key={s.id}>
                    <td>{s.period_start} → {s.period_end}</td>
                    <td className="strong">{formatRs(s.total_amount_lkr)}</td>
                    <td>{s.status === 'paid' ? t('portal.status_paid') : t('portal.status_unpaid')}</td>
                    <td>{s.paid_at ? formatDate(s.paid_at) : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="caption">{t('collector.earnings_sub')}</p>
      </section>
    </>
  );
}
