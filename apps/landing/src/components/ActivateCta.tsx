'use client';

import { useEffect, useState } from 'react';
import { ArrowRight } from '@phosphor-icons/react';
import { activateHref } from '@/lib/links';
import { useI18n } from '@/lib/i18n';

type Variant = 'primary' | 'light' | 'menu';

const VARIANTS: Record<Variant, string> = {
  primary:
    'inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-full bg-primary px-3 py-2 button-md text-card transition-[transform,opacity,background-color] duration-300 ease-base hover:opacity-90 active:scale-[0.98] sm:w-auto',
  light:
    'inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-full bg-card px-3 py-2 button-md text-primary transition-[transform,opacity,background-color] duration-300 ease-base hover:bg-soft active:scale-[0.98] sm:w-auto',
  menu: 'inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-full bg-primary px-3 py-2 button-md text-card transition-transform duration-300 ease-base active:scale-[0.98]',
};

/**
 * The single primary action. If the landing URL carries ?sticker=<id>, the same sticker ID is
 * passed on to the activation screen. It is read once into state and never logged or tracked.
 */
export function ActivateCta({ variant = 'primary', label }: { variant?: Variant; label?: string }) {
  const { t } = useI18n();
  const [sticker, setSticker] = useState<string | null>(null);

  useEffect(() => {
    const raw = new URLSearchParams(window.location.search).get('sticker');
    if (raw) setSticker(raw);
  }, []);

  return (
    <a href={activateHref(sticker)} className={VARIANTS[variant]}>
      <span>{label || t('hero.cta')}</span>
      <ArrowRight size={20} weight="bold" aria-hidden="true" />
    </a>
  );
}
