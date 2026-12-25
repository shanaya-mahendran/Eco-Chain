'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { errorMessage, type TokenResponse } from '@eco/api-client';
import { Button, LeafMark, Note, useI18n } from '@eco/ui';
import { api, landingUrl, roleHome, setSession } from '@/lib/portal';

export default function PortalLoginPage() {
  const { t } = useI18n();
  const router = useRouter();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await api.post<TokenResponse>('/auth/staff/login', { username: username.trim().toLowerCase(), password }, false);
      api.setToken(res.access_token);
      setSession(res.role, res.display_name || null);
      router.replace(roleHome(res.role));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  const accounts: { user: string; key: string }[] = [
    { user: 'demo.admin', key: 'portal.role_admin' },
    { user: 'demo.yard1', key: 'portal.role_yard' },
    { user: 'demo.partner1', key: 'portal.role_partner' },
    { user: 'demo.brand', key: 'portal.role_brand' },
    { user: 'demo.council', key: 'portal.role_council' },
  ];

  return (
    <div className="portal login-wrap">
      <form className="card stack" onSubmit={submit} style={{ width: '100%', maxWidth: 420 }}>
        <div className="logo-row">
          <LeafMark size={34} />
          <span className="wordmark">{t('portal.portal_title')}</span>
        </div>
        <p className="sub">{t('portal.portal_sub')}</p>
        {error ? <Note tone="err">{error}</Note> : null}
        <label className="field">
          {t('collector.username')}
          <input className="input" value={username} onChange={(e) => setUsername(e.target.value)} autoCapitalize="none" autoComplete="username" placeholder="demo.admin" />
        </label>
        <label className="field">
          {t('collector.password')}
          <input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" placeholder="••••••••" />
        </label>
        <Button type="submit" block icon="arrow-right" disabled={busy || username.length < 2 || password.length < 4}>
          {t('collector.sign_in')}
        </Button>
        <div className="stack-sm">
          <p className="caption">{t('common.demo_data')}</p>
          {accounts.map((acc) => (
            <button key={acc.user} type="button" className="chip" style={{ justifyContent: 'flex-start', height: 'auto', minHeight: 36, padding: '6px 12px' }}
                    onClick={() => { setUsername(acc.user); setPassword('demo-pass-2026'); }}>
              <strong>{acc.user}</strong> · {t(acc.key)} · demo-pass-2026
            </button>
          ))}
        </div>
        <a className="caption center" style={{ minHeight: 48, display: 'inline-flex', alignItems: 'center', justifyContent: 'center', color: 'var(--muted)' }} href={landingUrl()}>
          {t('common.about_ecochain')}
        </a>
      </form>
    </div>
  );
}
