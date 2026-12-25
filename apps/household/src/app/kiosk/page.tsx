'use client';

import { useState } from 'react';
import { errorMessage, formatDate, formatRs, type Voucher } from '@eco/api-client';
import { Button, Icon, Note, TopBar, useI18n } from '@eco/ui';
import { api } from '@/lib/hh';

interface KioskPartner { id: string; name: string; district: string }
interface KioskBalance {
  sticker_id: string;
  language: string;
  points_balance: number;
  active_vouchers: Voucher[];
  partners: KioskPartner[];
  redeem_presets: { points: number; value_lkr: number }[];
  today: string;
}
interface KioskVoucher extends Voucher { points_balance: number }

export default function KioskPage() {
  const { t } = useI18n();
  const [stickerId, setStickerId] = useState('');
  const [pin, setPin] = useState('');
  const [session, setSession] = useState<{ stickerId: string; pin: string } | null>(null);
  const [balance, setBalance] = useState<KioskBalance | null>(null);
  const [partnerId, setPartnerId] = useState('');
  const [cost, setCost] = useState<number | null>(null);
  const [voucher, setVoucher] = useState<KioskVoucher | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function checkPoints() {
    setBusy(true);
    setError(null);
    setVoucher(null);
    try {
      const data = await api.post<KioskBalance>('/kiosk/balance', { sticker_id: stickerId, redemption_pin: pin }, false);
      setBalance(data);
      setSession({ stickerId, pin });
      setPartnerId(data.partners[0]?.id || '');
      setCost(data.redeem_presets[0]?.points ?? null);
    } catch (err) {
      setBalance(null);
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function makeVoucher() {
    if (!session || cost === null || !partnerId) return;
    setBusy(true);
    setError(null);
    try {
      const created = await api.post<KioskVoucher>('/kiosk/vouchers', {
        sticker_id: session.stickerId, redemption_pin: session.pin, partner_id: partnerId, points_cost: cost,
      }, false);
      setVoucher(created);
      const refreshed = await api.post<KioskBalance>('/kiosk/balance', { sticker_id: session.stickerId, redemption_pin: session.pin }, false);
      setBalance(refreshed);
      setCost(refreshed.redeem_presets[0]?.points ?? null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    setBalance(null);
    setSession(null);
    setVoucher(null);
    setPin('');
    setError(null);
  }

  return (
    <div className="app">
      <TopBar title={t('household.kiosk_title')} back={balance ? undefined : '/'} />
      <main className="app-main">
        {error ? <Note tone="err">{error}</Note> : null}
        {!balance ? (
          <>
            <p className="sub">{t('household.kiosk_hint')}</p>
            <label className="field">
              {t('household.sticker_id')}
              <input className="input" value={stickerId} onChange={(e) => setStickerId(e.target.value.toUpperCase().trim())}
                     placeholder="EC1-XXXXXXXXXXXX" autoCapitalize="characters" autoComplete="off" spellCheck={false} />
            </label>
            <label className="field">
              {t('household.redemption_pin')}
              <input className="input num" value={pin} onChange={(e) => setPin(e.target.value.replace(/\D/g, '').slice(0, 4))}
                     inputMode="numeric" maxLength={4} pattern="\d{4}" autoComplete="off" placeholder="••••" />
            </label>
            <Button block icon="coins" disabled={busy || stickerId.length < 6 || pin.length !== 4} onClick={checkPoints}>
              {t('household.check_balance')}
            </Button>
          </>
        ) : (
          <>
            <section className="points-card">
              <div>
                <p className="label">{balance.sticker_id}</p>
                <p className="caption" style={{ color: 'rgba(255,255,255,.85)' }}>{t('household.your_points')}</p>
                <p className="big">{balance.points_balance}</p>
              </div>
              <span className="points-leaf"><Icon name="leaf" size={30} /></span>
            </section>

            {voucher ? (
              <section className="card stack-sm center">
                <p className="caption strong">{t('household.redeem_voucher')}</p>
                <p className="code-box">{voucher.code}</p>
                <p className="body">{voucher.partner_name} · {formatRs(voucher.value_lkr)}</p>
                <p className="caption">{t('household.voucher_valid_until', { date: formatDate(voucher.expires_at) })}</p>
                <Note tone="ok">{balance.points_balance} {t('household.your_points')}</Note>
              </section>
            ) : null}

            {balance.active_vouchers.length > 0 ? (
              <section className="stack-sm">
                <h2>{t('household.my_vouchers')}</h2>
                {balance.active_vouchers.map((v) => (
                  <div key={v.id} className="card stack-sm">
                    <div className="between">
                      <p className="strong">{v.partner_name}</p>
                      <span className="caption">{formatRs(v.value_lkr)}</span>
                    </div>
                    <p className="code-box" style={{ fontSize: 18, padding: '8px 12px', minHeight: 0 }}>{v.code}</p>
                    <p className="caption">{t('household.voucher_valid_until', { date: formatDate(v.expires_at) })}</p>
                  </div>
                ))}
              </section>
            ) : null}

            <section className="stack-sm">
              <h2>{t('household.redeem_rewards')}</h2>
              {balance.redeem_presets.length === 0 ? <p className="sub">{t('household.no_vouchers')}</p> : (
                <>
                  <div className="chips" role="group" aria-label={t('household.redeem_rewards')}>
                    {balance.redeem_presets.map((p) => (
                      <button key={p.points} type="button" className={`chip${cost === p.points ? ' selected' : ''}`} onClick={() => setCost(p.points)}>
                        <Icon name="gift" size={16} /> {p.points} pts · {formatRs(p.value_lkr)}
                      </button>
                    ))}
                  </div>
                  <label className="field">
                    {t('household.choose_store')}
                    <select className="input" value={partnerId} onChange={(e) => setPartnerId(e.target.value)}>
                      {balance.partners.map((p) => <option key={p.id} value={p.id}>{p.name} · {p.district}</option>)}
                    </select>
                  </label>
                  <Button block icon="gift" disabled={busy || cost === null || !partnerId} onClick={makeVoucher}>
                    {t('household.redeem_voucher')}
                  </Button>
                  {voucher ? (
                    <Button variant="secondary" block icon="gift" disabled={busy} onClick={() => setVoucher(null)}>
                      {t('household.new_code')}
                    </Button>
                  ) : null}
                </>
              )}
            </section>

            <Button variant="ghost" icon="arrow-left" onClick={reset}>{t('household.kiosk_back')}</Button>
            <p className="caption center">{t('common.demo_data')}</p>
          </>
        )}
      </main>
    </div>
  );
}
