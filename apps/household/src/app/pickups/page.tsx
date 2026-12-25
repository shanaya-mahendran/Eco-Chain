'use client';

import { useCallback, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  errorMessage, formatDate, formatTime, type ApiRequest,
} from '@eco/api-client';
import {
  Button, EmptyState, Icon, LinkButton, Loading, Note, StatusBadge, TabBar, useI18n,
} from '@eco/ui';
import {
  api, isActiveRequest, itemsSummary, materialFor, requestCodeAndOpen, useHouseholdGuard, useTabs,
} from '@/lib/hh';

const CANCELLABLE = ['requested', 'offered', 'accepted'];

export default function PickupsPage() {
  const { t } = useI18n();
  const router = useRouter();
  const ready = useHouseholdGuard();
  const tabs = useTabs(t);
  const [requests, setRequests] = useState<ApiRequest[] | null>(null);
  const [todayActive, setTodayActive] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await api.get<{ requests: ApiRequest[] }>('/household/requests');
      setRequests(res.requests);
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

  useEffect(() => {
    if (!requests) return;
    const today = new Date().toLocaleDateString('en-CA');
    setTodayActive(requests.some((r) => r.local_date === today && isActiveRequest(r)));
  }, [requests]);

  async function collectorHere(id: string) {
    setBusyId(id);
    setError(null);
    try {
      await requestCodeAndOpen(router, id);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusyId(null);
    }
  }

  async function cancel(id: string) {
    setBusyId(id);
    setError(null);
    try {
      await api.post(`/household/requests/${id}/cancel`);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusyId(null);
    }
  }

  if (!ready) return <div className="app"><main className="app-main"><Loading /></main></div>;

  return (
    <div className="app">
      <header className="topbar">
        <div className="titles"><h1>{t('common.pickups')}</h1></div>
        <LinkPlus />
      </header>
      <main className="app-main">
        {error ? <Note tone="err">{error}</Note> : null}
        {!requests ? <Loading /> : requests.length === 0 ? (
          <EmptyState icon="box" title={t('household.request_pickup')} text={t('household.no_activity')} />
        ) : (
          requests.map((req) => (
            <article key={req.id} className="card stack-sm">
              <div className="between">
                <p className="strong">{formatDate(req.local_date)} · {formatTime(req.requested_at)}</p>
                <StatusBadge status={req.status} />
              </div>
              <div className="list-row" style={{ padding: 0 }}>
                <span className="list-icon"><Icon name={materialFor(req.items[0]?.waste_type_code || '').icon} /></span>
                <div className="grow">
                  <p className="body">{itemsSummary(req, t)}</p>
                  {req.assigned_collector ? (
                    <p className="caption">
                      {req.assigned_collector.display_name} · {t(`collector.vehicle_${req.assigned_collector.vehicle_type}`)}
                    </p>
                  ) : null}
                </div>
              </div>

              {req.status === 'requested' || req.status === 'offered' ? (
                <p className="sub">{t('household.waiting_collector')}</p>
              ) : null}
              {req.status === 'accepted' ? (
                <>
                  <p className="sub">{t('household.collector_accepted')}</p>
                  <Button block icon="pin" disabled={busyId === req.id} onClick={() => collectorHere(req.id)}>
                    {t('household.collector_is_here')}
                  </Button>
                </>
              ) : null}
              {req.status === 'code_issued' ? (
                <LinkButton href={`/code/?id=${encodeURIComponent(req.id)}`} block icon="qr">
                  {t('household.show_code_title')}
                </LinkButton>
              ) : null}
              {req.status === 'credited' ? (
                <Note tone="ok">{t('household.pickup_credited_text', { points: req.points_awarded ?? 0 })}</Note>
              ) : null}
              {req.status === 'held' ? <Note tone="warn">{t('household.under_review')}</Note> : null}
              {req.status === 'rejected' ? (
                <Note tone="err">{req.reject_reason ? `${t('household.status_rejected')}: ${req.reject_reason}` : t('household.status_rejected')}</Note>
              ) : null}
              {req.status === 'expired' ? <Note tone="info">{t('household.no_collector')}</Note> : null}

              {CANCELLABLE.includes(req.status) ? (
                <Button variant="ghost" icon="x" disabled={busyId === req.id} onClick={() => cancel(req.id)}>
                  {t('household.cancel_request')}
                </Button>
              ) : null}
            </article>
          ))
        )}
        <p className="caption center">{t('common.demo_data')}</p>
      </main>
      <TabBar items={tabs} />
    </div>
  );
}

function LinkPlus() {
  const { t } = useI18n();
  return (
    <LinkButton href="/pickups/new/" icon="plus" className="btn-inline" aria-label={t('household.request_pickup')}>
      {t('household.request_pickup')}
    </LinkButton>
  );
}
