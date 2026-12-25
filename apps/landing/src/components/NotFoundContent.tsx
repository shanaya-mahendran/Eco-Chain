'use client';

import { useI18n } from '@/lib/i18n';
import { ActivateCta } from '@/components/ActivateCta';
import { Footer } from '@/components/Footer';
import { SimpleHeader } from '@/components/SimpleHeader';

export function NotFoundContent() {
  const { t } = useI18n();
  return (
    <>
      <SimpleHeader />
      <main id="content" className="px-6 pb-20 pt-10">
        <div className="mx-auto flex max-w-hero flex-col items-start">
          <p className="caption-3 uppercase tracking-wide text-primary">{t('notfound.eyebrow')}</p>
          <h1 className="heading-3 md:heading-2 mt-2">{t('notfound.title')}</h1>
          <p className="body-3 mt-4 text-muted">{t('notfound.text')}</p>
          <div className="mt-6 flex w-full flex-col gap-3 sm:w-auto sm:flex-row sm:items-center">
            <ActivateCta label={t('notfound.cta')} />
            <a
              href="/"
              className="inline-flex min-h-12 w-full items-center justify-center rounded-full border border-line bg-card px-3 py-2 button-md text-primary transition-[transform,background-color] duration-300 ease-base hover:bg-soft active:scale-[0.98] sm:w-auto"
            >
              {t('notfound.home')}
            </a>
          </div>
        </div>
      </main>
      <Footer />
    </>
  );
}
