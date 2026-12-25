'use client';

import { useCallback, useEffect, useState } from 'react';
import {
  errorMessage, formatDate, formatRs, type LedgerEntry, type Partner, type Voucher,
} from '@eco/api-client';
import {
  Button, Icon, Loading, Note, StatusBadge, TabBar, useI18n,
} from '@eco/ui';
import { api, useHouseholdGuard, useTabs } from '@/lib/hh';

interface PointsResponse { balance: number; entries: LedgerEntry[] }
interface VoucherResponse { balance: number; vouchers: Voucher[] }
interface PresetResponse { presets: number[]; points_value_lkr: number; voucher_expiry_days: number }

export default function RewardsPage() {
  const { t } = useI18n();
  const ready = useHouseholdGuard();
  const tabs = useTabs(t);
  const [points, setPoints] = useState<PointsResponse | null>(null);
  const [vouchers, setVouchers] = useState<Voucher[]>([]);
  const [partners, setPartners] = useState<Partner[]>([]);
  const [presets, setPresets] = useState<PresetResponse | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const [cost, setCost] = useState<number | null>(null);
  const [partnerId, setPartnerId] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [issued, setIssued] = useState<Voucher | null>(null);
  const [copied, setCopied] = useState(false);

  const load = useCallback(async () => {
    try {
      const [p, v, pa, pr] = await Promise.all([
        api.get<PointsResponse>('/household/points'),
        api.get<VoucherResponse>('/household/vouchers'),
        api.get<{ partners: Partner[] }>('/household/partners'),
        api.get<PresetResponse>('/household/redeem-presets'),
      ]);
      setPoints(p);
      setVouchers(v.vouchers);
      setPartners(pa.partners);
      setPresets(pr);
      setPartnerId((current) => current || pa.partners[0]?.id || '');
      const affordable = pr.presets.filter((n) => n <= p.balance);
      setCost((current) => (current !== null && affordable.includes(current) ? current : affordable[0] ?? null));
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    if (ready) load();
  }, [ready, load]);

  async function redeem() {
    if (cost === null || !partnerId) return;
    setBusy(true);
    setError(null);
    try {
      const voucher = await api.post<Voucher>('/household/vouchers', { partner_id: partnerId, points_cost: cost });
      setIssued(voucher);
      setCopied(false);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function copyVoucher(code: string) {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  if (!ready) return <div className="app"><main className="app-main"><Loading /></main></div>;

  const balance = points?.balance ?? 0;
  const affordable = (presets?.presets ?? []).filter((n) => n <= balance);

  return (
    <div className="app">
      <header className="topbar">
        <div className="logo-row">
          <Icon name="gift" />
          <div className="titles"><h1>{t('household.rewards_title')}</h1></div>
        </div>
      </header>
      <main className="app-main">
        {error ? <Note tone="err">{error}</Note> : null}
        {!points || !presets ? <Loading /> : (
          <>
            <section className="points-card">
              <div>
                <p className="label">{t('household.your_points')}</p>
                <p className="big">{balance}</p>
                <button type="button" className="btn btn-secondary btn-inline" style={{ marginTop: 10, minHeight: 40 }} onClick={() => setShowHistory((v) => !v)}>
                  <Icon name="list" size={18} /> {t('household.view_history')}
                </button>
              </div>
              <span className="points-leaf"><Icon name="leaf" size={30} /></span>
            </section>

            {showHistory ? (
              <section className="card stack-sm">
                <h2>{t('household.recent_activity')}</h2>
                {points.entries.length === 0 ? <p className="sub">{t('household.no_activity')}</p> : (
                  points.entries.map((e) => (
                    <div key={e.id} className="list-row">
                      <span className="list-icon"><Icon name={e.points >= 0 ? 'coins' : 'gift'} size={20} /></span>
                      <div className="grow">
                        <p className="strong">{e.entry_type.replace(/_/g, ' ')}</p>
                        <p className="caption">{formatDate(e.created_at)}{e.note ? ` · ${e.note}` : ''}</p>
                      </div>
                      <span className={e.points >= 0 ? 'points-pos' : 'points-neg'}>{e.points > 0 ? '+' : ''}{e.points}</span>
                    </div>
                  ))
                )}
              </section>
            ) : null}

            {issued ? (
              <section className="card stack-sm center">
                <p className="caption strong">{t('household.my_vouchers')}</p>
                <p className="code-box">{issued.code}</p>
                <p className="body">{issued.partner_name} · {formatRs(issued.value_lkr)}</p>
                <p className="caption">{t('household.voucher_valid_until', { date: formatDate(issued.expires_at) })}</p>
                <Button variant="secondary" icon={copied ? 'check' : 'list'} onClick={() => copyVoucher(issued.code)}>
                  {copied ? t('common.copied') : t('common.copy')}
                </Button>
              </section>
            ) : null}

            <section className="stack-sm">
              <h2>{t('household.redeem_rewards')}</h2>
              {affordable.length === 0 ? <p className="sub">{t('household.no_vouchers')}</p> : (
                <>
                  <div className="chips" role="group" aria-label={t('household.redeem_rewards')}>
                    {affordable.map((n) => (
                      <button key={n} type="button" className={`chip${cost === n ? ' selected' : ''}`} onClick={() => setCost(n)}>
                        <Icon name="gift" size={16} /> {t('household.voucher_value', { points: n })}
                      </button>
                    ))}
                  </div>
                  <label className="field">
                    {t('household.choose_store')}
                    <select className="input" value={partnerId} onChange={(e) => setPartnerId(e.target.value)}>
                      {partners.map((p) => <option key={p.id} value={p.id}>{p.name} · {p.district}</option>)}
                    </select>
                  </label>
                  {cost !== null ? (
                    <p className="caption">{t('household.voucher_value', { points: cost })} ≈ {formatRs(cost * presets.points_value_lkr)}</p>
                  ) : null}
                  <Button block icon="gift" disabled={busy || cost === null || !partnerId} onClick={redeem}>
                    {t('household.redeem_voucher')}
                  </Button>
                </>
              )}
            </section>

            <section className="stack-sm">
              <h2>{t('household.my_vouchers')}</h2>
              {vouchers.length === 0 ? <p className="sub">{t('household.no_vouchers')}</p> : (
                vouchers.map((v) => (
                  <div key={v.id} className="card stack-sm">
                    <div className="between">
                      <p className="strong">{v.partner_name}</p>
                      <StatusBadge status={v.status} />
                    </div>
                    <p className="code-box" style={{ fontSize: 18, padding: '8px 12px', minHeight: 0 }}>{v.code}</p>
                    <p className="caption">
                      {formatRs(v.value_lkr)} · {v.points_cost} pts · {t('household.voucher_valid_until', { date: formatDate(v.expires_at) })}
                    </p>
                  </div>
                ))
              )}
            </section>
            <p className="caption center">{t('common.demo_data')}</p>
          </>
        )}
      </main>
      <TabBar items={tabs} />
    </div>
  );
}
