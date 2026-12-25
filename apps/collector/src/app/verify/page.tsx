'use client';

import { Suspense, useCallback, useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import {
  errorMessage, type CollectorMe, type RequestItem, type VerifyResult,
} from '@eco/api-client';
import {
  Badge, Button, Icon, Loading, Note, Scanner, TopBar, useI18n,
} from '@eco/ui';
import {
  api, BAG_SIZES, getPosition, loadQrJwk, MATERIALS, newEventId, queueCount, queuePut, syncQueue,
  useCollectorGuard, verifyQrOffline, type BagSize, type QrJwk, type QueuedEvent, type QueuedRecord,
} from '@/lib/cc';

type Mode = 'qr' | 'pin' | 'sticker';

interface Pending {
  mode: Mode;
  qrToken?: string;
  pin?: string;
  stickerId?: string;
  requestId?: string | null;
}

const STICKER_PATTERN = /EC1-[A-Z0-9]{6,20}/;

function VerifyInner() {
  const { t } = useI18n();
  const ready = useCollectorGuard();
  const params = useSearchParams();
  const requestHint = params.get('id');

  const [me, setMe] = useState<CollectorMe | null>(null);
  const [jwk, setJwk] = useState<QrJwk | null>(null);
  const [phase, setPhase] = useState<'scan' | 'review' | 'pin' | 'sticker' | 'done'>('scan');
  const [scannerOn, setScannerOn] = useState(true);
  const [pending, setPending] = useState<Pending | null>(null);
  const [pin, setPin] = useState('');
  const [stickerId, setStickerId] = useState('');
  const [stickerScan, setStickerScan] = useState(false);
  const [material, setMaterial] = useState<string | null>(null);
  const [size, setSize] = useState<BagSize>('medium');
  const [bags, setBags] = useState(1);
  const [useItems, setUseItems] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [result, setResult] = useState<VerifyResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [pendingCount, setPendingCount] = useState(0);
  const [queuedOffline, setQueuedOffline] = useState<string | null>(null);
  const handledRef = useRef(false);

  useEffect(() => {
    if (!ready) return;
    api.get<CollectorMe>('/collector/me').then(setMe).catch((err) => setError(errorMessage(err)));
    loadQrJwk().then(setJwk).catch(() => undefined);
    queueCount().then(setPendingCount).catch(() => undefined);
  }, [ready]);

  // If navigated from a specific pickup, tell the collector which household to expect.
  useEffect(() => {
    if (me && requestHint && !pending && phase === 'scan') {
      setInfo(t('collector.verify_title'));
    }
  }, [me, requestHint, pending, phase, t]);

  const resetToScan = useCallback(() => {
    setPending(null);
    setResult(null);
    setError(null);
    setPin('');
    setStickerId('');
    setMaterial(null);
    setUseItems(false);
    setBags(1);
    setSize('medium');
    setQueuedOffline(null);
    setPhase('scan');
    setScannerOn(true);
    handledRef.current = false;
    queueCount().then(setPendingCount).catch(() => undefined);
  }, []);

  const onDetect = useCallback(async (text: string) => {
    if (handledRef.current) return;
    const raw = text.trim();
    if (!raw) return;
    setError(null);

    if (stickerScan) {
      const match = raw.toUpperCase().match(STICKER_PATTERN);
      if (!match) {
        setError(t('collector.verify_qr_invalid'));
        return;
      }
      handledRef.current = true;
      setStickerScan(false);
      setStickerId(match[0]);
      setPhase('sticker');
      return;
    }

    const stickerMatch = raw.toUpperCase().match(STICKER_PATTERN);
    if (stickerMatch) {
      handledRef.current = true;
      setScannerOn(false);
      setStickerId(stickerMatch[0]);
      setPhase('sticker');
      return;
    }

    // Otherwise treat it as a signed pickup QR token.
    handledRef.current = true;
    setScannerOn(false);
    let key = jwk;
    if (!key) {
      key = await loadQrJwk();
      setJwk(key);
    }
    const check = await verifyQrOffline(raw, key);
    if (!check.ok) {
      setError(check.reason === 'expired' ? t('collector.verify_qr_expired') : t('collector.verify_qr_invalid'));
      window.setTimeout(() => { handledRef.current = false; setScannerOn(true); }, 1200);
      return;
    }
    if (me && check.claims && check.claims.cid !== me.id) {
      setError(t('collector.verify_qr_invalid'));
      window.setTimeout(() => { handledRef.current = false; setScannerOn(true); }, 1200);
      return;
    }
    setPending({ mode: 'qr', qrToken: raw, requestId: check.claims?.rid || null });
    setPhase('review');
  }, [jwk, me, stickerScan, t]);

  function openPin() {
    setError(null);
    setResult(null);
    setPending({ mode: 'pin', requestId: requestHint });
    setPhase('pin');
    setScannerOn(false);
  }

  async function submitEvent(event: QueuedEvent, label: string) {
    setBusy(true);
    setError(null);
    setResult(null);
    setQueuedOffline(null);
    try {
      const record: QueuedRecord = { client_event_id: event.client_event_id, event, label, queued_at: new Date().toISOString() };
      await queuePut(record);
      setPendingCount(await queueCount());
      if (!navigator.onLine) {
        setQueuedOffline(t('collector.pickup_saved_offline'));
        setPhase('done');
        return;
      }
      const outcome = await syncQueue();
      setPendingCount(await queueCount());
      if (outcome.error) {
        setQueuedOffline(t('collector.pickup_saved_offline'));
        setPhase('done');
        return;
      }
      const mine = outcome.results.find((r) => r.client_event_id === event.client_event_id);
      if (mine) {
        setResult(mine);
      }
      if (!mine) {
        // Result missing (should not happen): keep the queue record visible on home.
        setQueuedOffline(t('collector.pickup_saved_offline'));
      }
      setPhase('done');
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  function buildItems(): RequestItem[] | undefined {
    if (!material || !useItems) return undefined;
    return [{ waste_type_code: material, bag_size: size, bags }];
  }

  async function captureQr() {
    if (!pending?.qrToken) return;
    const pos = await getPosition();
    const event: QueuedEvent = {
      client_event_id: newEventId(),
      method: 'qr',
      qr_token: pending.qrToken,
      captured_at: new Date().toISOString(),
      lat: pos?.lat ?? null,
      lng: pos?.lng ?? null,
      accuracy_m: pos?.accuracy ?? null,
    };
    const items = buildItems();
    if (items) event.items = items;
    await submitEvent(event, t('collector.verify_title'));
  }

  async function capturePin() {
    if (!/^\d{4}$/.test(pin)) {
      setError(t('collector.enter_pin_hint'));
      return;
    }
    if (!navigator.onLine) {
      setError(t('collector.enter_pin_hint'));
      return;
    }
    const pos = await getPosition();
    const event: QueuedEvent = {
      client_event_id: newEventId(),
      method: 'pin',
      pin,
      captured_at: new Date().toISOString(),
      lat: pos?.lat ?? null,
      lng: pos?.lng ?? null,
      accuracy_m: pos?.accuracy ?? null,
    };
    const items = buildItems();
    if (items) event.items = items;
    await submitEvent(event, `${t('collector.enter_pin')} ••••`);
  }

  async function captureSticker() {
    if (stickerId.length < 6) {
      setError(t('household.sticker_id'));
      return;
    }
    const items = buildItems();
    if (!items) {
      setError(t('collector.select_materials'));
      return;
    }
    const pos = await getPosition();
    const event: QueuedEvent = {
      client_event_id: newEventId(),
      method: 'sticker',
      sticker_id: stickerId.trim().toUpperCase(),
      captured_at: new Date().toISOString(),
      lat: pos?.lat ?? null,
      lng: pos?.lng ?? null,
      accuracy_m: pos?.accuracy ?? null,
      items,
    };
    await submitEvent(event, `${t('collector.verify_sticker_title')} ${stickerId}`);
  }

  function MaterialPicker({ required }: { required?: boolean }) {
    return (
      <div className="stack-sm">
        <p className="strong">{t('collector.select_materials')}</p>
        <div className="chips" role="group" aria-label={t('collector.select_materials')}>
          {MATERIALS.map((m) => (
            <button key={m.code} type="button" className={`chip${material === m.code ? ' selected' : ''}`}
                    onClick={() => { setMaterial(m.code); setUseItems(true); }}>
              <Icon name={m.icon} size={16} /> {t(m.nameKey)}
            </button>
          ))}
        </div>
        {material ? (
          <>
            <div className="chips" role="group" aria-label={t('household.bag_size')}>
              {BAG_SIZES.map((b) => (
                <button key={b.size} type="button" className={`chip${size === b.size ? ' selected' : ''}`}
                        onClick={() => setSize(b.size)}>
                  {t(b.key)}
                </button>
              ))}
            </div>
            <div className="row" style={{ gap: 12 }}>
              <Button variant="secondary" icon="minus" aria-label={t('household.bags_count')} disabled={bags <= 1}
                      onClick={() => setBags((n) => Math.max(1, n - 1))} />
              <p className="strong grow center" style={{ fontSize: 20 }}>{bags} × {t(`household.bag_${size}`)}</p>
              <Button variant="secondary" icon="plus" aria-label={t('household.bags_count')} disabled={bags >= 20}
                      onClick={() => setBags((n) => Math.min(20, n + 1))} />
            </div>
            {!required ? (
              <Button variant="ghost" icon="x" onClick={() => { setMaterial(null); setUseItems(false); }}>
                {t('common.cancel')}
              </Button>
            ) : null}
          </>
        ) : !required ? (
          <p className="caption">{t('collector.select_materials')} ({t('common.demo_data')})</p>
        ) : null}
      </div>
    );
  }

  if (!ready) return <div className="app"><main className="app-main"><Loading /></main></div>;

  // --- full screen scanner ---
  if (phase === 'scan') {
    return (
      <div className="app">
        {scannerOn ? (
          <Scanner
            onDetect={onDetect}
            hint={stickerScan ? t('collector.verify_sticker_hint') : t('collector.verify_sub')}
            footer={(
              <div className="stack-sm" style={{ width: '100%' }}>
                {error ? <Note tone="err">{error}</Note> : null}
                {info && !error ? <Note tone="info">{info}</Note> : null}
                {stickerScan ? (
                  <Button variant="secondary" block icon="x" onClick={() => { setStickerScan(false); setError(null); }}>
                    {t('common.cancel')}
                  </Button>
                ) : (
                  <>
                    <Button block icon="lock" onClick={openPin}>{t('collector.enter_pin')}</Button>
                    <Button variant="secondary" block icon="qr" onClick={() => { setError(null); setStickerScan(true); }}>
                      {t('collector.verify_sticker_title')}
                    </Button>
                    <Button variant="ghost" block icon="arrow-left" onClick={() => { window.location.href = '/home/'; }}>
                      {t('common.back')}
                    </Button>
                  </>
                )}
              </div>
            )}
          />
        ) : (
          <>
            <TopBar title={t('collector.verify_title')} back="/home/" />
            <main className="app-main">
              {error ? <Note tone="err">{error}</Note> : null}
              <Button block icon="scan" onClick={() => { handledRef.current = false; setScannerOn(true); setError(null); }}>
                {t('collector.verify_title')}
              </Button>
              <Button variant="secondary" block icon="lock" onClick={openPin}>{t('collector.enter_pin')}</Button>
            </main>
          </>
        )}
        {pendingCount > 0 ? (
          <div style={{ position: 'fixed', left: 12, right: 12, bottom: 84, zIndex: 5 }}>
            <Note tone="warn">{t('collector.pending_sync_n', { n: pendingCount })}</Note>
          </div>
        ) : null}
      </div>
    );
  }

  return (
    <div className="app">
      <TopBar
        title={phase === 'pin' ? t('collector.enter_pin_title')
          : phase === 'sticker' ? t('collector.verify_sticker_title')
          : phase === 'done' ? t('collector.verify_title') : t('collector.verify_title')}
        back="/home/"
      />
      <main className="app-main">
        {error ? <Note tone="err">{error}</Note> : null}

        {pendingCount > 0 && phase !== 'done' ? (
          <Badge tone="amber" icon="sync">{t('collector.pending_sync_n', { n: pendingCount })}</Badge>
        ) : null}

        {phase === 'review' && pending?.mode === 'qr' ? (
          <>
            <Note tone="ok">{t('collector.verify_qr_ok')}</Note>
            <section className="card stack-sm">
              <p className="caption">{t('household.show_code_hint')}</p>
              <p className="body">{t('collector.verify_sub')}</p>
            </section>
            <section className="card stack-sm">
              <label className="checks">
                <input type="checkbox" checked={useItems} onChange={(e) => setUseItems(e.target.checked)} />
                <span>{t('collector.select_materials')}</span>
              </label>
              {useItems ? <MaterialPicker required /> : null}
            </section>
            <Button block icon="check" disabled={busy} onClick={captureQr}>{t('collector.verify_capture')}</Button>
            <Button variant="secondary" block icon="x" disabled={busy} onClick={resetToScan}>{t('common.cancel')}</Button>
          </>
        ) : null}

        {phase === 'pin' ? (
          <>
            <p className="sub">{t('collector.enter_pin_hint')}</p>
            <label className="field">
              {t('household.pin_label')}
              <input className="input num" value={pin} onChange={(e) => setPin(e.target.value.replace(/\D/g, '').slice(0, 4))}
                     inputMode="numeric" pattern="\d{4}" maxLength={4} autoFocus placeholder="••••" />
            </label>
            <section className="card stack-sm">
              <label className="checks">
                <input type="checkbox" checked={useItems} onChange={(e) => setUseItems(e.target.checked)} />
                <span>{t('collector.select_materials')}</span>
              </label>
              {useItems ? <MaterialPicker required /> : null}
            </section>
            <Button block icon="check" disabled={busy || pin.length !== 4} onClick={capturePin}>{t('collector.verify_capture')}</Button>
            <Button variant="secondary" block icon="arrow-left" disabled={busy} onClick={resetToScan}>{t('common.back')}</Button>
          </>
        ) : null}

        {phase === 'sticker' ? (
          <>
            <p className="sub">{t('collector.verify_sticker_hint')}</p>
            <label className="field">
              {t('household.sticker_id')}
              <input className="input" value={stickerId} onChange={(e) => setStickerId(e.target.value.toUpperCase().trim())}
                     placeholder="EC1-XXXXXXXXXXXX" autoCapitalize="characters" autoComplete="off" spellCheck={false} />
            </label>
            <section className="card stack-sm">
              <MaterialPicker required />
            </section>
            <Button block icon="check" disabled={busy || stickerId.length < 6 || !material} onClick={captureSticker}>
              {t('collector.verify_capture')}
            </Button>
            <Button variant="secondary" block icon="arrow-left" disabled={busy} onClick={resetToScan}>{t('common.back')}</Button>
          </>
        ) : null}

        {phase === 'done' ? (
          <section className="card stack-sm center">
            {result?.status === 'credited' ? (
              <>
                <span className="list-icon" style={{ width: 64, height: 64 }}><Icon name="check" size={30} /></span>
                <h2>{t('collector.pickup_credited_toast', { points: result.points })}</h2>
                <p className="caption">{t('household.your_points')}: {result.balance ?? '—'}</p>
              </>
            ) : null}
            {result?.status === 'held' ? (
              <>
                <span className="list-icon" style={{ width: 64, height: 64 }}><Icon name="alert" size={30} /></span>
                <h2>{t('collector.pickup_held_toast')}</h2>
                <p className="caption">{result.reason || result.reasons.join(', ')}</p>
              </>
            ) : null}
            {result?.status === 'rejected' ? (
              <>
                <span className="list-icon" style={{ width: 64, height: 64 }}><Icon name="x" size={30} /></span>
                <h2>{t('collector.pickup_rejected_toast')}</h2>
                <p className="caption">{result.reason || result.message}</p>
              </>
            ) : null}
            {queuedOffline ? (
              <>
                <span className="list-icon" style={{ width: 64, height: 64 }}><Icon name="clock" size={30} /></span>
                <h2>{t('collector.pickup_saved_offline')}</h2>
              </>
            ) : null}
            {!result && !queuedOffline ? <h2>{t('collector.all_synced')}</h2> : null}
            <Button block icon="scan" onClick={resetToScan}>{t('collector.verify_title')}</Button>
            <Button variant="secondary" block icon="arrow-left" onClick={() => { window.location.href = '/home/'; }}>
              {t('common.home')}
            </Button>
          </section>
        ) : null}

        {phase === 'done' ? (
          <p className="caption center">
            {t('collector.pending_sync_n', { n: pendingCount })}
          </p>
        ) : null}
      </main>
    </div>
  );
}

export default function VerifyPage() {
  return (
    <Suspense fallback={<div className="app"><main className="app-main"><Loading /></main></div>}>
      <VerifyInner />
    </Suspense>
  );
}
