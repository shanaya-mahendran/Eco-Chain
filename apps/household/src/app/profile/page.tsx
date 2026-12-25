'use client';

import { useCallback, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { errorMessage, type HouseholdMe } from '@eco/api-client';
import {
  Button, Icon, LangPicker, LinkButton, Loading, Note, TabBar, useI18n,
} from '@eco/ui';
import { api, useHouseholdGuard, useTabs } from '@/lib/hh';

export default function ProfilePage() {
  const { t } = useI18n();
  const router = useRouter();
  const ready = useHouseholdGuard();
  const tabs = useTabs(t);
  const [me, setMe] = useState<HouseholdMe | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setMe(await api.get<HouseholdMe>('/household/me'));
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    if (ready) load();
  }, [ready, load]);

  function removeDevice() {
    api.setToken(null);
    router.replace('/');
  }

  if (!ready) return <div className="app"><main className="app-main"><Loading /></main></div>;

  return (
    <div className="app">
      <header className="topbar">
        <div className="titles"><h1>{t('household.profile_title')}</h1></div>
      </header>
      <main className="app-main">
        {error ? <Note tone="err">{error}</Note> : null}
        {!me ? <Loading /> : (
          <>
            <section className="card stack-sm">
              <div className="list-row" style={{ padding: 0 }}>
                <span className="list-icon"><Icon name="qr" /></span>
                <div className="grow">
                  <p className="caption">{t('household.my_sticker')}</p>
                  <p className="strong" style={{ letterSpacing: 1, wordBreak: 'break-all' }}>{me.sticker_id || '—'}</p>
                </div>
              </div>
              <div className="list-row" style={{ padding: 0 }}>
                <span className="list-icon"><Icon name="pin" /></span>
                <div className="grow">
                  <p className="caption">{t('household.my_area')}</p>
                  <p className="strong">{me.district} · {me.ward}</p>
                </div>
              </div>
              <div className="list-row" style={{ padding: 0 }}>
                <span className="list-icon"><Icon name="coins" /></span>
                <div className="grow">
                  <p className="caption">{t('household.your_points')}</p>
                  <p className="strong">{me.points_balance}</p>
                </div>
              </div>
            </section>

            <section className="stack-sm">
              <h2>{t('common.language')}</h2>
              <LangPicker />
            </section>

            <section className="stack-sm">
              <LinkButton href="/kiosk/" variant="secondary" block icon="store">{t('household.kiosk_link')}</LinkButton>
              <LinkButton href="/pickups/new/" variant="secondary" block icon="box">{t('household.schedule_pickup')}</LinkButton>
            </section>

            <Note tone="info">{t('household.recovery_help')}</Note>

            <Button variant="ghost" icon="logout" onClick={removeDevice}>{t('household.remove_device')}</Button>
          </>
        )}
      </main>
      <TabBar items={tabs} />
    </div>
  );
}
