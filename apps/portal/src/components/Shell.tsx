'use client';

import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import type { ReactNode } from 'react';
import { Icon, LangPicker, LeafMark, useI18n } from '@eco/ui';
import { clearSession, getRole, getName, NAV_BY_ROLE, type StaffRole } from '@/lib/portal';

export function PortalShell({ title, subtitle, children }: { title: string; subtitle?: string; children: ReactNode }) {
  const { t } = useI18n();
  const router = useRouter();
  const pathname = usePathname();
  const role = getRole() as StaffRole | null;
  const name = getName();
  const links = role ? NAV_BY_ROLE[role] || [] : [];

  function signOut() {
    clearSession();
    router.replace('/login/');
  }

  return (
    <div className="portal">
      <nav className="navbar">
        <div className="logo-row">
          <LeafMark size={30} />
          <span className="wordmark">{t('portal.portal_title')}</span>
        </div>
        <div className="row" style={{ gap: 6, flexWrap: 'wrap' }}>
          {links.map((link) => {
            const active = pathname.startsWith(link.href);
            return (
              <Link key={link.href} href={link.href} className={`chip${active ? ' selected' : ''}`}>
                <Icon name={link.icon} size={16} /> {t(link.key)}
              </Link>
            );
          })}
        </div>
        <div className="row" style={{ gap: 8, marginLeft: 'auto' }}>
          {name ? <span className="caption">{t('portal.signed_in_as', { name })}</span> : null}
          <button type="button" className="chip" onClick={signOut}>
            <Icon name="logout" size={16} /> {t('common.sign_out')}
          </button>
        </div>
      </nav>

      <main className="portal-main">
        <header className="hero-band">
          <h1>{title}</h1>
          {subtitle ? <p className="sub">{subtitle}</p> : null}
        </header>
        {children}
        <footer className="stack-sm" style={{ marginTop: 24 }}>
          <LangPicker />
          <p className="caption">{t('common.demo_data')}</p>
        </footer>
      </main>
    </div>
  );
}
