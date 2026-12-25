'use client';

import { useEffect, useState } from 'react';
import { Leaf } from '@phosphor-icons/react';
import { useI18n, LANGUAGE_NAMES, type Lang } from '@/lib/i18n';
import { ActivateCta } from './ActivateCta';

const LINKS = [
  { id: 'how-it-works', href: '#how-it-works', key: 'nav.how' },
  { id: 'materials', href: '#materials', key: 'nav.materials' },
  { id: 'questions', href: '#questions', key: 'nav.questions' },
];

export function Header() {
  const { t, lang, setLang } = useI18n();
  const [open, setOpen] = useState(false);
  const [activeId, setActiveId] = useState<string | null>(null);

  useEffect(() => {
    const sections = LINKS
      .map((link) => document.getElementById(link.id))
      .filter((node): node is HTMLElement => Boolean(node));
    if (sections.length === 0) return;
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) setActiveId(entry.target.id);
        }
      },
      { rootMargin: '-45% 0px -50% 0px', threshold: 0 },
    );
    sections.forEach((section) => observer.observe(section));
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false);
    };
    document.addEventListener('keydown', onKey);
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = previous;
    };
  }, [open]);

  return (
    <>
      <header className="pointer-events-none fixed inset-x-0 top-3 z-50 flex justify-center px-3">
        <nav
          aria-label={t('common.primary_nav')}
          className="pointer-events-auto flex items-center gap-1 rounded-full border border-line bg-card/85 py-1.5 pl-2 pr-1.5 shadow-[0_8px_24px_rgba(20,40,31,0.08)] backdrop-blur-md"
        >
          <a href="#content" className="flex min-h-12 items-center gap-2 rounded-full pl-2 pr-3" aria-label={t('common.app_name')}>
            <Leaf size={26} weight="fill" className="text-primary" aria-hidden="true" />
            <span className="title-2 tracking-tight text-ink">EcoChain</span>
          </a>
          <div className="hidden items-center md:flex">
            {LINKS.map((link) => {
              const active = activeId === link.id;
              return (
                <a
                  key={link.id}
                  href={link.href}
                  aria-current={active ? 'location' : undefined}
                  className={`inline-flex min-h-12 items-center rounded-full px-3 title-4 transition-colors duration-300 ease-base ${
                    active ? 'bg-soft text-primary' : 'text-muted hover:text-ink'
                  }`}
                >
                  {t(link.key)}
                </a>
              );
            })}
          </div>
          <label className="sr-only" htmlFor="landing-lang">{t('common.lang_label')}</label>
          <select
            id="landing-lang"
            value={lang}
            onChange={(event) => setLang(event.target.value as Lang)}
            className="h-12 cursor-pointer rounded-full border border-line bg-card px-2 button-sm text-ink"
          >
            {(Object.keys(LANGUAGE_NAMES) as Lang[]).map((code) => (
              <option key={code} value={code}>
                {LANGUAGE_NAMES[code]}
              </option>
            ))}
          </select>
          <button
            type="button"
            className="grid size-12 place-items-center rounded-full md:hidden"
            aria-label={open ? t('common.close_menu') : t('common.open_menu')}
            aria-expanded={open}
            aria-controls="mobile-menu"
            onClick={() => setOpen((value) => !value)}
          >
            <span className="flex flex-col gap-1.5" aria-hidden="true">
              <span className={`block h-0.5 w-5 rounded-full bg-ink transition-transform duration-500 ease-base ${open ? 'translate-y-1 rotate-45' : ''}`} />
              <span className={`block h-0.5 w-5 rounded-full bg-ink transition-transform duration-500 ease-base ${open ? '-translate-y-1 -rotate-45' : ''}`} />
            </span>
          </button>
        </nav>
      </header>

      <div
        id="mobile-menu"
        aria-hidden={!open}
        inert={!open}
        className={`fixed inset-0 z-40 flex flex-col justify-center gap-3 bg-canvas/95 px-6 backdrop-blur-xl transition-opacity duration-500 ease-base md:hidden ${
          open ? 'menu-open opacity-100' : 'pointer-events-none opacity-0'
        }`}
      >
        {LINKS.map((link, index) => (
          <a
            key={link.id}
            href={link.href}
            onClick={() => setOpen(false)}
            style={{ transitionDelay: open ? `${Math.min(index * 60, 400)}ms` : '0ms' }}
            className="menu-link flex min-h-12 items-center border-b border-line py-3 heading-5 text-ink"
          >
            {t(link.key)}
          </a>
        ))}
        <div
          className="menu-link mt-6"
          style={{ transitionDelay: open ? `${Math.min(LINKS.length * 60, 400)}ms` : '0ms' }}
        >
          <ActivateCta variant="menu" />
        </div>
      </div>
    </>
  );
}
