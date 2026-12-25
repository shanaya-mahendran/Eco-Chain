'use client';

import Link from 'next/link';
import { I18nProvider, LangPicker, LeafMark, LinkButton, useI18n } from '@eco/ui';
import { collectorUrl, landingUrl } from '@/lib/hh';

function WelcomeArt() {
  return (
    <svg viewBox="0 0 320 260" role="img" aria-label="Green hills with a recycling bag and leaves">
      <defs>
        <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#E6F2DF" />
          <stop offset="100%" stopColor="#F8FBF4" />
        </linearGradient>
        <linearGradient id="hillA" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#BFE0B7" />
          <stop offset="100%" stopColor="#8FC58B" />
        </linearGradient>
      </defs>
      <rect x="0" y="0" width="320" height="260" rx="28" fill="url(#sky)" />
      <circle cx="250" cy="62" r="26" fill="#FBE6BE" />
      <path d="M0 190 C60 130 120 140 170 178 C215 140 270 140 320 180 V260 H0 Z" fill="url(#hillA)" />
      <path d="M0 222 C70 196 150 200 210 222 C250 208 290 210 320 222 V260 H0 Z" fill="#6FAE74" opacity="0.85" />
      <g transform="translate(104 108)">
        <path d="M22 18 H106 L114 122 H14 Z" fill="#0A6043" />
        <path d="M34 18 C34 -6 94 -6 94 18" stroke="#0A6043" strokeWidth="7" fill="none" strokeLinecap="round" />
        <circle cx="64" cy="72" r="24" fill="#CCE5C6" />
        <path d="M52 72 l8 8 l15 -16" stroke="#0A6043" strokeWidth="5" fill="none" strokeLinecap="round" strokeLinejoin="round" />
      </g>
      <path d="M250 150 c0 -26 18 -44 48 -44 c0 30 -18 46 -48 44 Z" fill="#38855A" />
      <path d="M250 150 c10 -16 22 -27 38 -34" stroke="#EAF5E5" strokeWidth="3" fill="none" strokeLinecap="round" />
      <path d="M40 150 c0 -20 14 -34 36 -34 c0 24 -14 36 -36 34 Z" fill="#38855A" opacity="0.8" />
      <path d="M66 44 c8 -10 22 -10 30 0 M206 96 c6 -8 18 -8 24 0" stroke="#7FA789" strokeWidth="3" fill="none" strokeLinecap="round" />
    </svg>
  );
}

function WelcomeInner() {
  const { t } = useI18n();
  return (
    <main className="welcome">
      <div className="between">
        <div className="logo-row">
          <LeafMark size={34} />
          <span className="wordmark">{t('common.app_name')}</span>
        </div>
      </div>
      <p className="tagline">{t('common.tagline')}</p>
      <p className="caption">{t('common.welcome_sub')}</p>
      <div className="art"><WelcomeArt /></div>
      <p className="headline">{t('common.welcome_headline')}</p>
      <div className="actions">
        <LinkButton href="/activate/" icon="scan" block>{t('common.scan_my_sticker')}</LinkButton>
        <a className="collector-link" href={collectorUrl()}>
          {t('common.collector_login')} <span aria-hidden="true">›</span>
        </a>
        <Link href="/kiosk/" className="caption center" style={{ minHeight: 48, display: 'inline-flex', alignItems: 'center', justifyContent: 'center', color: 'var(--muted)' }}>
          {t('household.kiosk_link')}
        </Link>
        <a className="caption center" style={{ minHeight: 48, display: 'inline-flex', alignItems: 'center', justifyContent: 'center', color: 'var(--muted)' }} href={landingUrl()}>
          {t('common.about_ecochain')}
        </a>
      </div>
      <LangPicker />
    </main>
  );
}

export default function WelcomePage() {
  return <div className="app"><WelcomeInner /></div>;
}
