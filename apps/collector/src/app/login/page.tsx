'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { errorMessage, type TokenResponse } from '@eco/api-client';
import { Button, LeafMark, Note, useI18n } from '@eco/ui';
import { api, landingUrl } from '@/lib/cc';

export default function LoginPage() {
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
      const res = await api.post<TokenResponse>('/auth/collector/login', { username: username.trim().toLowerCase(), password }, false);
      api.setToken(res.access_token);
      router.replace('/home/');
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="app">
      <main className="welcome">
        <div className="logo-row"><LeafMark size={36} /><span className="wordmark">EcoChain</span></div>
        <p className="tagline">{t('portal.role_collector')}</p>
        <p className="caption">{t('collector.login_sub')}</p>
        {error ? <Note tone="err">{error}</Note> : null}
        <form className="stack" onSubmit={submit} style={{ width: '100%' }}>
          <label className="field">
            {t('collector.username')}
            <input className="input" value={username} onChange={(e) => setUsername(e.target.value)}
                   autoCapitalize="none" autoComplete="username" placeholder="demo.collector1" />
          </label>
          <label className="field">
            {t('collector.password')}
            <input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)}
                   autoComplete="current-password" placeholder="••••••••" />
          </label>
          <Button type="submit" block icon="arrow-right" disabled={busy || username.length < 2 || password.length < 4}>
            {t('collector.sign_in')}
          </Button>
        </form>
        <p className="caption center">{t('common.demo_data')}: demo.collector1 · demo-pass-2026</p>
        <a className="caption center" style={{ minHeight: 48, display: 'inline-flex', alignItems: 'center', justifyContent: 'center', color: 'var(--muted)' }} href={landingUrl()}>
          {t('common.about_ecochain')}
        </a>
      </main>
    </div>
  );
}
