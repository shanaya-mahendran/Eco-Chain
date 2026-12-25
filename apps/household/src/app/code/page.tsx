'use client';

import { Suspense, useCallback, useEffect, useRef, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import QRCode from 'qrcode';
import {
  errorMessage, formatTime, type ApiRequest, type CodeResponse,
} from '@eco/api-client';
import { Button, Icon, LinkButton, Loading, Note, StatusBadge, TopBar, useI18n } from '@eco/ui';
import { api, loadStoredCode, storeCode, useHouseholdGuard } from '@/lib/hh';

function countdownText(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000));
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

function CodeInner() {
  const { t } = useI18n();
  const router = useRouter();
  const params = useSearchParams();
  const ready = useHouseholdGuard();
  const requestId = params.get('id') || '';
  const [code, setCode] = useState<CodeResponse | null>(null);
  const [qrDataUrl, setQrDataUrl] = useState<string | null>(null);
  const [request, setRequest] = useState<ApiRequest | null>(null);
  const [now, setNow] = useState<number>(() => Date.now());
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const issuedRef = useRef(false);

  useEffect(() => {
    const stored = loadStoredCode();
    if (stored && (!requestId || stored.request_id === requestId)) setCode(stored);
  }, [requestId]);

  // One clock tick per second for the countdown.
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    let cancelled = false;
    if (!code) { setQrDataUrl(null); return; }
    QRCode.toDataURL(code.qr_token, { width: 440, margin: 1, errorCorrectionLevel: 'M', color: { dark: '#14281F', light: '#FFFFFF' } })
      .then((url) => { if (!cancelled) setQrDataUrl(url); })
      .catch(() => { if (!cancelled) setQrDataUrl(null); });
    return () => { cancelled = true; };
  }, [code]);

  const poll = useCallback(async () => {
    if (!requestId) return;
    try {
      const req = await api.get<ApiRequest>(`/household/requests/${requestId}`);
      setRequest(req);
    } catch {
      /* transient poll errors are ignored */
    }
  }, [requestId]);

  useEffect(() => {
    if (!ready || !requestId) return;
    poll();
    const timer = window.setInterval(poll, 4000);
    return () => window.clearInterval(timer);
  }, [ready, requestId, poll]);

  const issueNew = useCallback(async () => {
    if (!requestId) return;
    setBusy(true);
    setError(null);
    try {
      const fresh = await api.post<CodeResponse>(`/household/requests/${requestId}/code`);
      storeCode(fresh);
      setCode(fresh);
      setCopied(false);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }, [requestId]);

  // If the household accepted the pickup and lands here without a stored code, ask for one.
  useEffect(() => {
    if (!ready || code || issuedRef.current || !request) return;
    if (request.status === 'accepted' && requestId) {
      issuedRef.current = true;
      issueNew();
    }
  }, [ready, code, request, requestId, issueNew]);

  async function copyPin() {
    if (!code) return;
    try {
      await navigator.clipboard.writeText(code.pin);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  if (!ready) return <div className="app"><main className="app-main"><Loading /></main></div>;

  const expiresMs = code ? new Date(code.expires_at).getTime() : 0;
  const remainingMs = expiresMs - now;
  const expired = !!code && remainingMs <= 0;
  const verification = request?.verification ?? null;
  const done = request?.status === 'credited' || request?.status === 'held' || request?.status === 'rejected';

  return (
    <div className="app">
      <TopBar title={done ? t('household.pickup_today') : t('household.show_code_title')} back="/pickups/" />
      <main className="app-main">
        {error ? <Note tone="err">{error}</Note> : null}

        {request?.status === 'credited' ? (
          <section className="card stack-sm center">
            <span className="list-icon" style={{ width: 64, height: 64 }}><Icon name="check" size={30} /></span>
            <h2>{t('household.pickup_credited')}</h2>
            <p className="sub">{t('household.pickup_credited_text', { points: request.points_awarded ?? verification?.points ?? 0 })}</p>
            <LinkButton href="/pickups/" block icon="truck">{t('household.track_pickups')}</LinkButton>
            <LinkButton href="/rewards/" block variant="secondary" icon="gift">{t('household.view_rewards')}</LinkButton>
          </section>
        ) : null}

        {request?.status === 'held' ? (
          <section className="card stack-sm">
            <div className="between"><StatusBadge status="held" /><span /></div>
            <Note tone="warn">{t('household.under_review')}</Note>
            <LinkButton href="/pickups/" block variant="secondary" icon="truck">{t('household.track_pickups')}</LinkButton>
          </section>
        ) : null}

        {request?.status === 'rejected' ? (
          <section className="card stack-sm">
            <div className="between"><StatusBadge status="rejected" /><span /></div>
            <Note tone="err">{t('household.status_rejected')}</Note>
            <LinkButton href="/pickups/" block variant="secondary" icon="truck">{t('household.track_pickups')}</LinkButton>
          </section>
        ) : null}

        {!done && code ? (
          <>
            {code.collector_display_name ? (
              <p className="sub center">{t('household.collector_accepted')} <strong>{code.collector_display_name}</strong></p>
            ) : null}
            <section className="card stack-sm center">
              {qrDataUrl && !expired ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={qrDataUrl} alt={t('household.show_code_title')} width={260} height={260} style={{ width: '100%', maxWidth: 280, height: 'auto', borderRadius: 12 }} />
              ) : null}
              {expired ? (
                <Note tone="warn">{t('verify_qr_expired')}</Note>
              ) : (
                <>
                  <p className="caption">{t('household.pin_label')}</p>
                  <p className="pin-display" aria-label={code.pin}>{code.pin.split('').join(' ')}</p>
                  <p className="caption" style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                    <Icon name="clock" size={16} /> {t('household.code_valid_for', { time: countdownText(remainingMs) })}
                  </p>
                </>
              )}
              <p className="caption">{t('household.show_code_hint')}</p>
            </section>
            <div className="row" style={{ gap: 12 }}>
              <Button variant="secondary" icon={copied ? 'check' : 'list'} disabled={expired} onClick={copyPin}>
                {copied ? t('common.copied') : `${t('household.pin_label')} · ${t('common.copy')}`}
              </Button>
              <Button className="grow" icon="refresh" disabled={busy} onClick={issueNew}>{t('household.new_code')}</Button>
            </div>
          </>
        ) : null}

        {!done && !code ? (
          request?.status === 'accepted' ? (
            <Button block icon="qr" disabled={busy} onClick={issueNew}>{t('household.collector_is_here')}</Button>
          ) : (
            <>
              <Note tone="info">{request ? t('household.waiting_collector') : t('household.no_activity')}</Note>
              <LinkButton href="/pickups/" block variant="secondary" icon="arrow-left">{t('common.back')}</LinkButton>
            </>
          )
        ) : null}

        {request?.status === 'code_issued' && code ? (
          <p className="caption center">{formatTime(code.issued_at)} → {formatTime(code.expires_at)}</p>
        ) : null}
      </main>
    </div>
  );
}

export default function CodePage() {
  return (
    <Suspense fallback={<div className="app"><main className="app-main"><Loading /></main></div>}>
      <CodeInner />
    </Suspense>
  );
}
