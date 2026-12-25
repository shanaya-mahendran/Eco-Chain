'use client';

import { useCallback, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { errorMessage, type CollectorMe } from '@eco/api-client';
import {
  Button, Icon, LangPicker, Loading, Note, TabBar, useI18n,
} from '@eco/ui';
import {
  api, cachedJwk, loadQrJwk, queueCount, syncQueue, useCollectorGuard, useTabs, type QrJwk,
} from '@/lib/cc';

export default function CollectorProfilePage() {
  const { t } = useI18n();
  const router = useRouter();
  const ready = useCollectorGuard();
  const tabs = useTabs(t);
  const [me, setMe] = useState<CollectorMe | null>(null);
  const [jwk, setJwk] = useState<QrJwk | null>(null);
  const [pending, setPending] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setMe(await api.get<CollectorMe>('/collector/me'));
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    if (!ready) return;
    load();
    setJwk(cachedJwk());
    loadQrJwk().then((k) => setJwk(k)).catch(() => undefined);
    queueCount().then(setPending).catch(() => undefined);
  }, [ready, load]);

  async function syncNow() {
    setBusy(true);
    try {
      const outcome = await syncQueue();
      if (outcome.error) setError(outcome.error);
      setPending(await queueCount());
      await load();
    } finally {
      setBusy(false);
    }
  }

  function signOut() {
    api.setToken(null);
    router.replace('/login/');
  }

  if (!ready) return <div className="app"><main className="app-main"><Loading /></main></div>;

  return (
    <div className="app">
      <header className="topbar">
        <div className="titles"><h1>{t('collector.profile_title')}</h1></div>
      </header>
      <main className="app-main">
        {error ? <Note tone="err">{error}</Note> : null}
        {!me ? (!error ? <Loading /> : null) : (
          <>
            <section className="card stack-sm">
              <div className="list-row" style={{ padding: 0 }}>
                <span className="list-icon"><Icon name="user" /></span>
                <div className="grow">
                  <p className="strong">{me.display_name}</p>
                  <p className="caption">@{me.username} · {me.district}</p>
                </div>
              </div>
              <div className="list-row" style={{ padding: 0 }}>
                <span className="list-icon"><Icon name="bike" /></span>
                <div className="grow">
                  <p className="caption">{t('collector.vehicle')}</p>
                  <p className="strong">{me.vehicle_type}</p>
                </div>
              </div>
              <div className="list-row" style={{ padding: 0 }}>
                <span className="list-icon"><Icon name="scale" /></span>
                <div className="grow">
                  <p className="caption">{t('collector.capacity')}</p>
                  <p className="strong">{me.capacity_kg} kg</p>
                </div>
              </div>
              <div className="list-row" style={{ padding: 0 }}>
                <span className="list-icon"><Icon name="pin" /></span>
                <div className="grow">
                  <p className="caption">{t('collector.service_area')}</p>
                  <p className="strong">{me.district}{me.lat !== null && me.lng !== null ? ` · ${me.lat.toFixed(4)}, ${me.lng.toFixed(4)}` : ''}</p>
                </div>
              </div>
            </section>

            <section className="card stack-sm">
              <div className="between">
                <div>
                  <p className="strong">{t('collector.public_key')}</p>
                  <p className="caption">kid: {jwk?.kid || '—'}</p>
                </div>
                <Icon name={jwk ? 'shield' : 'alert'} />
              </div>
              <p className="caption">
                {pending > 0 ? t('collector.pending_sync_n', { n: pending }) : t('collector.all_synced')}
              </p>
              <Button variant="secondary" block icon="sync" disabled={busy || pending === 0} onClick={syncNow}>
                {t('collector.sync_now')}
              </Button>
            </section>

            <section className="stack-sm">
              <LangPicker />
            </section>

            <Button variant="ghost" icon="logout" onClick={signOut}>{t('collector.logout')}</Button>
          </>
        )}
      </main>
      <TabBar items={tabs} />
    </div>
  );
}
