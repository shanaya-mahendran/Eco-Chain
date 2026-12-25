'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import {
  errorMessage, formatKg, type ApiRequest, type CollectorMe, type Offer, type VerifyResult,
} from '@eco/api-client';
import {
  Badge, Button, Icon, LeafMark, LinkButton, Loading, Note, StatusBadge, TabBar, useI18n,
} from '@eco/ui';
import {
  api, countdown, getPosition, itemsText, queueCount, syncQueue, useCollectorGuard, useTabs,
} from '@/lib/cc';

function resultText(result: VerifyResult, t: (key: string, vars?: Record<string, string | number>) => string): string {
  if (result.status === 'credited') return t('collector.pickup_credited_toast', { points: result.points });
  if (result.status === 'held') return t('collector.pickup_held_toast');
  return `${t('collector.pickup_rejected_toast')}: ${result.reason || result.message}`;
}

export default function CollectorHomePage() {
  const { t } = useI18n();
  const ready = useCollectorGuard();
  const tabs = useTabs(t);
  const [me, setMe] = useState<CollectorMe | null>(null);
  const [offers, setOffers] = useState<Offer[]>([]);
  const [pickups, setPickups] = useState<ApiRequest[]>([]);
  const [pending, setPending] = useState(0);
  const [toasts, setToasts] = useState<{ id: string; tone: 'ok' | 'warn' | 'err'; text: string }[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const [syncing, setSyncing] = useState(false);
  const syncingRef = useRef(false);

  const addToast = useCallback((tone: 'ok' | 'warn' | 'err', text: string) => {
    const id = `${Date.now()}-${Math.random()}`;
    setToasts((list) => [{ id, tone, text }, ...list].slice(0, 4));
  }, []);

  const doSync = useCallback(async (announce: boolean) => {
    if (syncingRef.current) return;
    syncingRef.current = true;
    setSyncing(true);
    try {
      const outcome = await syncQueue();
      if (outcome.error) {
        if (announce) addToast('warn', outcome.error);
      } else if (outcome.results.length > 0) {
        for (const result of outcome.results) {
          addToast(result.status === 'credited' ? 'ok' : result.status === 'held' ? 'warn' : 'err', resultText(result, t));
        }
        refreshPickups();
      } else if (announce) {
        addToast('ok', t('collector.all_synced'));
      }
      setPending(await queueCount());
    } finally {
      syncingRef.current = false;
      setSyncing(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [addToast, t]);

  const refreshPickups = useCallback(async () => {
    try {
      const res = await api.get<{ requests: ApiRequest[] }>('/collector/requests');
      setPickups(res.requests);
    } catch {
      /* keep the previous list */
    }
  }, []);

  const refresh = useCallback(async () => {
    try {
      const [profile, offerRes] = await Promise.all([
        api.get<CollectorMe>('/collector/me'),
        api.get<{ offers: Offer[] }>('/collector/offers'),
      ]);
      setMe(profile);
      setOffers(offerRes.offers.filter((o) => new Date(o.offer_expires_at).getTime() > Date.now()));
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    if (!ready) return;
    refresh();
    refreshPickups();
    doSync(false);
    const poll = window.setInterval(() => { refresh(); refreshPickups(); }, 5000);
    const tick = window.setInterval(() => setNow(Date.now()), 1000);
    const onOnline = () => doSync(false);
    const onVisible = () => { if (document.visibilityState === 'visible') doSync(false); };
    window.addEventListener('online', onOnline);
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      window.clearInterval(poll);
      window.clearInterval(tick);
      window.removeEventListener('online', onOnline);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [ready, refresh, refreshPickups, doSync]);

  async function toggleAvailable() {
    if (!me) return;
    setBusy('toggle');
    setError(null);
    try {
      const pos = await getPosition();
      const body: Record<string, unknown> = { available: !me.available };
      if (pos) { body.lat = pos.lat; body.lng = pos.lng; }
      const updated = await api.patch<CollectorMe>('/collector/me', body);
      setMe(updated);
      refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  async function accept(offer: Offer) {
    setBusy(offer.request_id);
    setError(null);
    try {
      await api.post(`/collector/offers/${offer.request_id}/accept`);
      addToast('ok', t('collector.accepted_title'));
      await refresh();
      await refreshPickups();
    } catch (err) {
      setError(errorMessage(err));
      await refresh();
    } finally {
      setBusy(null);
    }
  }

  async function decline(offer: Offer) {
    setBusy(offer.request_id);
    setError(null);
    try {
      await api.post(`/collector/offers/${offer.request_id}/decline`);
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
      await refresh();
    } finally {
      setBusy(null);
    }
  }

  if (!ready) return <div className="app"><main className="app-main"><Loading /></main></div>;

  return (
    <div className="app">
      <header className="topbar">
        <div className="logo-row">
          <LeafMark size={30} />
          <div className="titles"><h1>{me?.display_name || 'EcoChain'}</h1></div>
        </div>
        <LinkPlus />
      </header>
      <main className="app-main">
        {error ? <Note tone="err">{error}</Note> : null}
        {toasts.map((toast) => (
          <Note key={toast.id} tone={toast.tone}>{toast.text}</Note>
        ))}

        {!me ? <Loading /> : (
          <>
            <section className="card stack-sm">
              <div className="between">
                <div>
                  <p className="caption">{t('collector.available_now')}</p>
                  <p className="strong">{me.available ? t('collector.go_online') : t('collector.go_offline')}</p>
                </div>
                <Badge tone={me.available ? 'mint' : 'muted'} icon={me.available ? 'check' : 'clock'}>
                  {me.available ? t('collector.go_online') : t('collector.go_offline')}
                </Badge>
              </div>
              <Button variant={me.available ? 'secondary' : 'primary'} block icon={me.available ? 'clock' : 'truck'}
                      disabled={busy === 'toggle'} onClick={toggleAvailable}>
                {me.available ? t('collector.go_offline') : t('collector.go_online')}
              </Button>
              {me.available ? <p className="caption">{t('collector.no_offers')}</p> : null}
            </section>

            <section className="card stack-sm">
              <div className="between">
                <p className="strong" style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
                  <Icon name="sync" size={18} /> {pending > 0 ? t('collector.pending_sync_n', { n: pending }) : t('collector.all_synced')}
                </p>
                <Button variant="secondary" icon="refresh" disabled={syncing || pending === 0} onClick={() => doSync(true)}>
                  {t('collector.sync_now')}
                </Button>
              </div>
            </section>

            {offers.map((offer) => (
              <section key={offer.request_id} className="card stack-sm" style={{ borderColor: 'var(--primary)' }}>
                <div className="between">
                  <h2>{t('collector.offers_title')}</h2>
                  <Badge tone="amber" icon="clock">{countdown(new Date(offer.offer_expires_at).getTime() - now)}</Badge>
                </div>
                <p className="body">{itemsText(offer.items, t)}</p>
                <p className="caption">
                  {offer.area.district || '—'} · {offer.area.ward || '—'} · {formatKg(offer.estimated_kg)} · {offer.estimated_points} pts
                </p>
                <div className="row" style={{ gap: 12 }}>
                  <Button variant="secondary" icon="x" disabled={busy === offer.request_id} onClick={() => decline(offer)}>
                    {t('collector.decline')}
                  </Button>
                  <Button className="grow" icon="check" disabled={busy === offer.request_id} onClick={() => accept(offer)}>
                    {t('collector.accept')}
                  </Button>
                </div>
              </section>
            ))}
            {me.available && offers.length === 0 ? <p className="sub">{t('collector.no_offers')}</p> : null}

            <section className="stack-sm">
              <h2>{t('collector.my_pickups')}</h2>
              {pickups.length === 0 ? <p className="sub">{t('collector.route_empty')}</p> : (
                pickups.map((req) => (
                  <article key={req.id} className="card stack-sm">
                    <div className="between">
                      <p className="strong">{req.household_ref || 'Household'}</p>
                      <StatusBadge status={req.status} />
                    </div>
                    <p className="body">{itemsText(req.items, t)}</p>
                    <p className="caption">
                      {req.area.district} · {req.area.ward}
                      {typeof req.lat === 'number' && typeof req.lng === 'number' ? ` · ${req.lat.toFixed(4)}, ${req.lng.toFixed(4)}` : ''}
                    </p>
                    <LinkButton href={`/verify/?id=${encodeURIComponent(req.id)}`} block icon="scan">
                      {t('collector.go_verify')}
                    </LinkButton>
                  </article>
                ))
              )}
            </section>

            <section className="tiles">
              <a className="tile" href="/prices/">
                <span className="list-icon"><Icon name="store" /></span>
                <span>{t('collector.prices_title')}</span>
              </a>
              <a className="tile" href="/map/">
                <span className="list-icon"><Icon name="map" /></span>
                <span>{t('collector.route_title')}</span>
              </a>
            </section>
            <p className="caption center">{t('common.demo_data')}</p>
          </>
        )}
      </main>
      <TabBar items={tabs} />
    </div>
  );
}

function LinkPlus() {
  const { t } = useI18n();
  return (
    <LinkButton href="/verify/" icon="scan" className="btn-inline" aria-label={t('collector.go_verify')}>
      {t('collector.go_verify')}
    </LinkButton>
  );
}
