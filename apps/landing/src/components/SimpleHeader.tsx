'use client';

import { ArrowLeft, Leaf } from '@phosphor-icons/react';
import { useI18n } from '@/lib/i18n';

export function SimpleHeader() {
  const { t } = useI18n();
  return (
    <header className="px-6 py-3">
      <div className="mx-auto flex max-w-page items-center justify-between gap-4">
        <a href="/" className="flex min-h-12 items-center gap-2 rounded-full pr-3" aria-label={t('common.app_name')}>
          <Leaf size={26} weight="fill" className="text-primary" aria-hidden="true" />
          <span className="title-2 tracking-tight text-ink">EcoChain</span>
        </a>
        <a
          href="/"
          className="inline-flex min-h-12 items-center gap-2 rounded-full border border-line bg-card px-3 py-2 button-sm text-primary transition-[transform,background-color] duration-300 ease-base hover:bg-soft active:scale-[0.98]"
        >
          <ArrowLeft size={18} weight="bold" aria-hidden="true" />
          {t('common.back_home')}
        </a>
      </div>
    </header>
  );
}
