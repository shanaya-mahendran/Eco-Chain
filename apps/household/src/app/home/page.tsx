'use client';

import Link from 'next/link';
import { useCallback, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  errorMessage, formatDate, formatTime, type ApiRequest, type HouseholdMe,
} from '@eco/api-client';
import {
  Button, Icon, LeafMark, LinkButton, Loading, Note, StatusBadge, TabBar, useI18n,
} from '@eco/ui';
import { api, isActiveRequest, itemsSummary, materialFor, requestCodeAndOpen, useHouseholdGuard, useTabs } from '@/lib/hh';

export default function HomePage() {
  const { t } = useI18n();
  const router = useRouter();
  const ready = useHouseholdGuard();
  const tabs = useTabs(t);
  const [me, setMe] = useState<HouseholdMe | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setMe(await api.get<HouseholdMe>('/household/me'));
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    if (!ready) return;
    load();
    const timer = window.setInterval(load, 8000);
    return () => window.clearInterval(timer);
  }, [ready, load]);

  async function collectorHere(requestId: string) {
    setBusy(true);
    setError(null);
    try {
      await requestCodeAndOpen(router, requestId);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (!ready) return <div className="app"><main className="app-main"><Loading /></main></div>;

  const today = me?.today_request ?? null;
  const activeToday = isActiveRequest(today);
  const recent: ApiRequest[] = me?.recent_requests ?? [];

  return (
    <div className="app">
      <header className="topbar">
        <div className="logo-row">
          <LeafMark size={30} />
          <span className="wordmark">{t('common.app_name')}</span>
        </div>
        <Link href="/profile/" className="btn-icon" aria-label={t('common.language')}>
          <Icon name="lang" />
        </Link>
      </header>
      <main className="app-main">
        {error ? <Note tone="err">{error}</Note> : null}
        {!me ? <Loading /> : (
          <>
            <div>
              <p className="caption">{t('household.home_hello')}</p>
              <h1 style={{ fontSize: 24, lineHeight: '32px' }}>{t('household.home_sub')}</h1>
            </div>

            <Link href="/rewards/" className="points-card" style={{ textDecoration: 'none' }}>
              <div>
                <p className="label">{t('household.your_points')}</p>
                <p className="big">{me.points_balance}</p>
              </div>
              <span className="points-leaf"><Icon name="leaf" size={30} /></span>
            </Link>

            {today ? (
              <section className="card stack-sm">
                <div className="between">
                  <span className="caption strong">{t('household.pickup_today')}</span>
                  <StatusBadge status={today.status} />
                </div>
                <p className="body">{itemsSummary(today, t)}</p>
                {today.status === 'accepted' ? (
                  <>
                    <p className="sub">{t('household.collector_accepted')}</p>
                    <Button block icon="pin" disabled={busy} onClick={() => collectorHere(today.id)}>
                      {t('household.collector_is_here')}
                    </Button>
                    <p className="caption">{t('household.collector_is_here_hint')}</p>
                  </>
                ) : null}
                {today.status === 'requested' || today.status === 'offered' ? (
                  <p className="sub">{t('household.waiting_collector')}</p>
                ) : null}
                {today.status === 'code_issued' ? (
                  <LinkButton href={`/code/?id=${encodeURIComponent(today.id)}`} block icon="qr">
                    {t('household.show_code_title')}
                  </LinkButton>
                ) : null}
                {today.status === 'credited' ? (
                  <Note tone="ok">{t('household.pickup_credited_text', { points: today.points_awarded ?? 0 })}</Note>
                ) : null}
                {today.status === 'held' ? <Note tone="warn">{t('household.under_review')}</Note> : null}
                {today.status === 'rejected' ? <Note tone="err">{today.reject_reason || t('household.status_rejected')}</Note> : null}
                {today.status === 'expired' ? <Note tone="info">{t('household.no_collector')}</Note> : null}
              </section>
            ) : null}

            <section className="stack-sm">
              <h2>{t('household.quick_actions')}</h2>
              <div className="tiles">
                <Link href="/pickups/new/" className="tile">
                  <span className="list-icon"><Icon name="box" /></span>
                  <span>{t('household.schedule_pickup')}</span>
                </Link>
                <Link href="/rewards/" className="tile">
                  <span className="list-icon"><Icon name="gift" /></span>
                  <span>{t('household.view_rewards')}</span>
                </Link>
                <Link href="/pickups/" className="tile">
                  <span className="list-icon"><Icon name="truck" /></span>
                  <span>{t('household.track_pickups')}</span>
                </Link>
                <Link href="/kiosk/" className="tile">
                  <span className="list-icon"><Icon name="store" /></span>
                  <span>{t('household.kiosk_link')}</span>
                </Link>
              </div>
            </section>

            <section className="stack-sm">
              <h2>{t('household.recent_activity')}</h2>
              {recent.length === 0 ? <p className="sub">{t('household.no_activity')}</p> : (
                recent.map((req) => (
                  <div key={req.id} className="list-row">
                    <span className="list-icon"><Icon name={materialFor(req.items[0]?.waste_type_code || '').icon} /></span>
                    <div className="grow">
                      <p className="strong">{itemsSummary(req, t)}</p>
                      <p className="caption">{formatDate(req.requested_at)} · {formatTime(req.requested_at)}</p>
                    </div>
                    <div className="right stack-sm" style={{ alignItems: 'flex-end', gap: 4 }}>
                      {req.status === 'credited' ? <span className="points-pos">+{req.points_awarded ?? 0}</span> : <StatusBadge status={req.status} />}
                    </div>
                  </div>
                ))
              )}
            </section>

            {!activeToday ? (
              <LinkButton href="/pickups/new/" block icon="plus">{t('household.request_pickup')}</LinkButton>
            ) : null}
            <p className="caption center">{t('common.demo_data')}</p>
          </>
        )}
      </main>
      <TabBar items={tabs} />
    </div>
  );
}
