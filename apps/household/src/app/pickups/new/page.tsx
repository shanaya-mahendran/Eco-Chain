'use client';

import { useCallback, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  errorMessage, type ApiRequest, type HouseholdMe, type WasteType,
} from '@eco/api-client';
import { Button, Icon, LinkButton, Loading, Note, TopBar, useI18n } from '@eco/ui';
import {
  api, BAG_SIZES, isActiveRequest, MATERIALS, useHouseholdGuard, type BagSize,
} from '@/lib/hh';

export default function NewPickupPage() {
  const { t } = useI18n();
  const router = useRouter();
  const ready = useHouseholdGuard();
  const [types, setTypes] = useState<WasteType[] | null>(null);
  const [me, setMe] = useState<HouseholdMe | null>(null);
  const [code, setCode] = useState<string | null>(null);
  const [size, setSize] = useState<BagSize>('medium');
  const [bags, setBags] = useState(1);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [wt, profile] = await Promise.all([
        api.get<WasteType[]>('/waste-types'),
        api.get<HouseholdMe>('/household/me'),
      ]);
      setTypes(wt);
      setMe(profile);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    if (ready) load();
  }, [ready, load]);

  const selectedType = types?.find((w) => w.code === code) || null;
  const factor = BAG_SIZES.find((b) => b.size === size)?.factor ?? 1;
  const estPoints = selectedType ? Math.round(bags * factor * selectedType.points_per_unit) : 0;
  const estKg = selectedType ? Math.round(bags * factor * selectedType.estimated_kg_per_unit * 100) / 100 : 0;
  const blockedByToday = isActiveRequest(me?.today_request);

  async function submit() {
    if (!code) return;
    setBusy(true);
    setError(null);
    try {
      const created = await api.post<ApiRequest>('/household/requests', {
        items: [{ waste_type_code: code, bag_size: size, bags }],
      });
      if (created.status === 'expired') {
        router.push('/pickups/');
      } else {
        router.push('/pickups/');
      }
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (!ready) return <div className="app"><main className="app-main"><Loading /></main></div>;

  return (
    <div className="app">
      <TopBar title={t('household.request_pickup_title')} subtitle={t('household.request_pickup_sub')} back="/home/" />
      <main className="app-main">
        {error ? <Note tone="err">{error}</Note> : null}
        {!types || !me ? <Loading /> : blockedByToday ? (
          <>
            <Note tone="info">{t('household.pickup_today')}: {t('household.waiting_collector')}</Note>
            <LinkButton href="/pickups/" block icon="truck">{t('household.track_pickups')}</LinkButton>
          </>
        ) : (
          <>
            <div className="tiles" role="radiogroup" aria-label={t('household.request_pickup_title')}>
              {MATERIALS.map((m) => {
                const wt = types.find((w) => w.code === m.code);
                if (!wt) return null;
                const active = code === m.code;
                return (
                  <button
                    key={m.code}
                    type="button"
                    role="radio"
                    aria-checked={active}
                    className={`tile${active ? ' selected' : ''}`}
                    onClick={() => setCode(m.code)}
                  >
                    <span className="list-icon"><Icon name={m.icon} /></span>
                    <span className="strong">{t(m.nameKey)}</span>
                    <span className="caption">{t(m.subKey)}</span>
                    <span className="caption">{wt.points_per_unit} pts / {wt.unit_label}</span>
                  </button>
                );
              })}
            </div>

            <section className="card stack-sm">
              <p className="strong">{t('household.bag_size')}</p>
              <div className="chips" role="group" aria-label={t('household.bag_size')}>
                {BAG_SIZES.map((b) => (
                  <button
                    key={b.size}
                    type="button"
                    className={`chip${size === b.size ? ' selected' : ''}`}
                    onClick={() => setSize(b.size)}
                  >
                    {t(b.key)}
                  </button>
                ))}
              </div>
              <p className="strong" style={{ marginTop: 8 }}>{t('household.bags_count')}</p>
              <div className="row" style={{ gap: 12 }}>
                <Button variant="secondary" icon="minus" aria-label={t('household.bags_count')} disabled={bags <= 1} onClick={() => setBags((n) => Math.max(1, n - 1))} />
                <p className="num strong grow center" style={{ fontSize: 22 }}>{bags}</p>
                <Button variant="secondary" icon="plus" aria-label={t('household.bags_count')} disabled={bags >= 20} onClick={() => setBags((n) => Math.min(20, n + 1))} />
              </div>
            </section>

            {selectedType ? (
              <section className="card stack-sm">
                <p className="body">{t('household.about_kg', { kg: estKg })}</p>
                <p className="strong" style={{ color: 'var(--primary)' }}>{t('household.you_earn', { points: estPoints })}</p>
              </section>
            ) : null}

            <Button block icon="check" disabled={!code || busy} onClick={submit}>
              {t('household.request_pickup')}
            </Button>
            <p className="caption center">{t('common.demo_data')}</p>
          </>
        )}
      </main>
    </div>
  );
}
