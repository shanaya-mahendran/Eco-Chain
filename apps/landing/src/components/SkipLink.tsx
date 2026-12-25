'use client';

import { useI18n } from '@/lib/i18n';

export function SkipLink() {
  const { t } = useI18n();
  return (
    <a
      href="#content"
      className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:inline-flex focus:min-h-12 focus:items-center focus:rounded-full focus:bg-primary focus:px-4 focus:py-2 focus:button-md focus:text-card"
    >
      {t('common.skip')}
    </a>
  );
}
