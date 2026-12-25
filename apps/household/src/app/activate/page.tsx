'use client';

import { useCallback, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { errorMessage, type TokenResponse } from '@eco/api-client';
import { Button, Icon, LangPicker, Note, Scanner, TopBar, useI18n } from '@eco/ui';
import { api } from '@/lib/hh';
import LocationMap from '@/components/LocationMap';

type Step = 'sticker' | 'home' | 'pin' | 'recovery' | 'restore';

const STICKER_PATTERN = /EC1-[A-Z0-9]{6,20}/;

export default function ActivatePage() {
  const { t } = useI18n();
  const router = useRouter();
  const [step, setStep] = useState<Step>('sticker');
  const [sticker, setSticker] = useState('');
  const [scanning, setScanning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [lat, setLat] = useState(6.9271);
  const [lng, setLng] = useState(79.8612);
  const [ward, setWard] = useState('');
  const [pin, setPin] = useState('');
  const [consent, setConsent] = useState(false);
  const [recoveryCode, setRecoveryCode] = useState('');
  const [copied, setCopied] = useState(false);
  const [restoreCode, setRestoreCode] = useState('');

  // A sticker link from the landing page carries ?sticker=<id>. Prefill it; never log it.
  useEffect(() => {
    const raw = new URLSearchParams(window.location.search).get('sticker') || '';
    const match = raw.trim().toUpperCase().match(STICKER_PATTERN);
    if (match) setSticker(match[0]);
  }, []);

  const onDetect = useCallback((text: string) => {
    const match = text.toUpperCase().match(STICKER_PATTERN);
    const value = match ? match[0] : text.trim().toUpperCase();
    setSticker(value);
    setScanning(false);
  }, []);

  function useMyLocation() {
    setError(null);
    if (!navigator.geolocation) {
      setError('Location is not available in this browser. Tap the map instead.');
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLat(Number(pos.coords.latitude.toFixed(5)));
        setLng(Number(pos.coords.longitude.toFixed(5)));
      },
      () => setError('Could not read your location. Tap the map instead.'),
      { enableHighAccuracy: true, timeout: 8000 },
    );
  }

  async function activate() {
    setError(null);
    if (!/^\d{4}$/.test(pin)) {
      setError('Enter a 4-digit PIN.');
      return;
    }
    if (!consent) {
      setError(t('household.consent_text'));
      return;
    }
    setBusy(true);
    try {
      const res = await api.post<TokenResponse>('/auth/sticker/activate', {
        sticker_id: sticker, language: window.localStorage.getItem('eco.lang') || 'en',
        lat, lng, ward: ward || null, consent: true, redemption_pin: pin,
      }, false);
      api.setToken(res.access_token);
      setRecoveryCode(res.recovery_code || '');
      setStep('recovery');
    } catch (err) {
      const message = errorMessage(err);
      if (message.toLowerCase().includes('already activated')) {
        setStep('restore');
        setError(null);
      } else {
        setError(message);
      }
    } finally {
      setBusy(false);
    }
  }

  async function restore() {
    setError(null);
    setBusy(true);
    try {
      const res = await api.post<TokenResponse>('/auth/household/login', { sticker_id: sticker, recovery_code: restoreCode.trim() }, false);
      api.setToken(res.access_token);
      router.push('/home/');
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function copyRecovery() {
    try {
      await navigator.clipboard.writeText(recoveryCode);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="app">
      {scanning ? (
        <Scanner
          onDetect={onDetect}
          hint={t('household.scan_sticker')}
          footer={<Button variant="secondary" block icon="x" onClick={() => setScanning(false)}>{t('common.cancel')}</Button>}
        />
      ) : null}
      <TopBar title={step === 'restore' ? t('household.restore_title') : t('household.activate_title')} back="/" />
      <main className="app-main">
        {error ? <Note tone="err">{error}</Note> : null}

        {step === 'sticker' ? (
          <>
            <p className="sub">{t('household.activate_sub')}</p>
            <label className="field">
              {t('household.sticker_id')}
              <input className="input" value={sticker} onChange={(e) => setSticker(e.target.value.toUpperCase().trim())}
                     placeholder="EC1-XXXXXXXXXXXX" autoCapitalize="characters" autoComplete="off" spellCheck={false} />
            </label>
            <Button variant="secondary" block icon="scan" onClick={() => setScanning(true)}>{t('household.scan_sticker')}</Button>
            <Button block icon="arrow-right" disabled={sticker.length < 6} onClick={() => { setError(null); setStep('home'); }}>
              {t('common.next')}
            </Button>
          </>
        ) : null}

        {step === 'home' ? (
          <>
            <h2>{t('household.step_home')}</h2>
            <p className="sub">{t('household.step_home_hint')}</p>
            <LocationMap lat={lat} lng={lng} onPick={(a, b) => { setLat(a); setLng(b); }} />
            <p className="caption">Lat {lat.toFixed(4)}, Lng {lng.toFixed(4)}</p>
            <Button variant="secondary" block icon="pin" onClick={useMyLocation}>{t('household.use_my_location')}</Button>
            <label className="field">
              {t('household.ward')}
              <input className="input" value={ward} onChange={(e) => setWard(e.target.value)} maxLength={60} placeholder="e.g. Ward 12" />
            </label>
            <div className="row" style={{ gap: 12 }}>
              <Button variant="secondary" onClick={() => setStep('sticker')} icon="arrow-left">{t('common.back')}</Button>
              <Button className="grow" icon="arrow-right" onClick={() => { setError(null); setStep('pin'); }}>{t('common.next')}</Button>
            </div>
          </>
        ) : null}

        {step === 'pin' ? (
          <>
            <h2>{t('household.step_pin')}</h2>
            <LangPicker />
            <label className="field">
              {t('household.redemption_pin')}
              <input className="input num" value={pin} onChange={(e) => setPin(e.target.value.replace(/\D/g, '').slice(0, 4))}
                     inputMode="numeric" pattern="\d{4}" maxLength={4} autoComplete="off" placeholder="••••" />
              <span className="caption">{t('household.redemption_pin_hint')}</span>
            </label>
            <label className="checks">
              <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
              <span>{t('household.consent_text')}</span>
            </label>
            <div className="row" style={{ gap: 12 }}>
              <Button variant="secondary" onClick={() => setStep('home')} icon="arrow-left">{t('common.back')}</Button>
              <Button className="grow" icon="check" disabled={busy || pin.length !== 4 || !consent} onClick={activate}>
                {t('household.activate_sticker')}
              </Button>
            </div>
          </>
        ) : null}

        {step === 'recovery' ? (
          <>
            <h2>{t('household.save_recovery_title')}</h2>
            <p className="sub">{t('household.save_recovery_text')}</p>
            <div className="card center">
              <p className="caption">{t('household.recovery_code')}</p>
              <p className="strong" style={{ fontSize: 22, letterSpacing: 2, lineHeight: '34px', wordBreak: 'break-all' }}>{recoveryCode}</p>
            </div>
            <Button variant="secondary" block icon={copied ? 'check' : 'list'} onClick={copyRecovery}>
              {copied ? t('common.copied') : t('common.copy')}
            </Button>
            <Button block icon="arrow-right" onClick={() => router.push('/home/')}>{t('household.i_saved_it')}</Button>
          </>
        ) : null}

        {step === 'restore' ? (
          <>
            <p className="sub">{t('household.restore_text')}</p>
            <div className="card">
              <p className="caption">{t('household.my_sticker')}</p>
              <p className="strong" style={{ letterSpacing: 1 }}>{sticker}</p>
            </div>
            <label className="field">
              {t('household.recovery_code')}
              <input className="input" value={restoreCode} onChange={(e) => setRestoreCode(e.target.value.toUpperCase())}
                     autoCapitalize="characters" autoComplete="off" spellCheck={false} placeholder="XXXX-XXXX-XXXX-XXXX" />
            </label>
            <Button block icon="check" disabled={busy || restoreCode.length < 8} onClick={restore}>{t('household.restore_access')}</Button>
            <Button variant="ghost" block icon="arrow-left" onClick={() => { setStep('sticker'); setError(null); }}>{t('common.back')}</Button>
          </>
        ) : null}
      </main>
    </div>
  );
}
