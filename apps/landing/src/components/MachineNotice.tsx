'use client';

import { Info } from '@phosphor-icons/react';
import { useI18n } from '@/lib/i18n';

/** Machine translated languages show a clear human review notice. */
export function MachineNotice({ className = '' }: { className?: string }) {
  const { t, machineTranslated } = useI18n();
  if (!machineTranslated) return null;
  return (
    <p role="status" className={`flex items-start gap-2 rounded-xl bg-soft px-3 py-2 caption-1 text-primary ${className}`}>
      <Info size={18} weight="bold" className="mt-0.5 shrink-0" aria-hidden="true" />
      <span>{t('common.machine_note')}</span>
    </p>
  );
}
