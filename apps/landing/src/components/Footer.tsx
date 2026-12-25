'use client';

import Link from 'next/link';
import { Leaf } from '@phosphor-icons/react';
import { useI18n } from '@/lib/i18n';
import { collectorLoginHref, partnerLoginHref } from '@/lib/links';

const linkClass = 'inline-flex min-h-12 items-center body-5 text-muted transition-colors duration-300 ease-base hover:text-primary';

export function Footer() {
  const { t } = useI18n();
  return (
    <footer className="border-t border-line bg-card px-6 py-12">
      <div className="mx-auto grid max-w-page gap-8 md:grid-cols-3">
        <div>
          <p className="flex items-center gap-2">
            <Leaf size={26} weight="fill" className="text-primary" aria-hidden="true" />
            <span className="title-1 tracking-tight text-ink">EcoChain</span>
          </p>
          <p className="body-5 mt-3 text-muted">{t('footer.tagline')}</p>
          <p className="caption-2 mt-4 max-w-xs text-muted">{t('footer.prototype')}</p>
        </div>

        <nav aria-label={t('footer.nav_label')} className="flex flex-col items-start">
          <a href="/#how-it-works" className={linkClass}>{t('footer.how')}</a>
          <a href="/#materials" className={linkClass}>{t('footer.materials')}</a>
          <a href="/#questions" className={linkClass}>{t('footer.questions')}</a>
          <Link href="/privacy/" className={linkClass}>{t('footer.privacy')}</Link>
          <Link href="/terms/" className={linkClass}>{t('footer.terms')}</Link>
        </nav>

        <div className="flex flex-col items-start">
          <p className="caption-3 uppercase tracking-wide text-muted">{t('footer.staff_label')}</p>
          <a href={collectorLoginHref()} className={linkClass}>{t('footer.collector_login')}</a>
          <a href={partnerLoginHref()} className={linkClass}>{t('footer.partner_login')}</a>
          <p className="caption-2 mt-4 text-muted">{t('footer.contact')}</p>
        </div>
      </div>
      <div className="mx-auto mt-10 flex max-w-page flex-col gap-2 border-t border-line pt-6 sm:flex-row sm:items-center sm:justify-between">
        <p className="caption-2 text-muted">{t('footer.rights')}</p>
      </div>
    </footer>
  );
}
