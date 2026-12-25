'use client';

import { Info } from '@phosphor-icons/react';
import { useI18n } from '@/lib/i18n';
import { Footer } from './Footer';
import { MachineNotice } from './MachineNotice';
import { SimpleHeader } from './SimpleHeader';

interface LegalSection {
  title: string;
  text: string;
}

/** Privacy policy and terms drafts. Both carry a visible legal review notice. */
export function LegalArticle({ kind }: { kind: 'privacy' | 'terms' }) {
  const { t } = useI18n();
  const sections: LegalSection[] =
    kind === 'privacy'
      ? [
          { title: t('legal.p1_title'), text: t('legal.p1_text') },
          { title: t('legal.p2_title'), text: t('legal.p2_text') },
          { title: t('legal.p3_title'), text: t('legal.p3_text') },
          { title: t('legal.p4_title'), text: t('legal.p4_text') },
          { title: t('legal.p5_title'), text: t('legal.p5_text') },
          { title: t('legal.p6_title'), text: t('legal.p6_text') },
          { title: t('legal.p7_title'), text: t('legal.p7_text') },
          { title: t('legal.p8_title'), text: t('legal.p8_text') },
        ]
      : [
          { title: t('legal.t1_title'), text: t('legal.t1_text') },
          { title: t('legal.t2_title'), text: t('legal.t2_text') },
          { title: t('legal.t3_title'), text: t('legal.t3_text') },
          { title: t('legal.t4_title'), text: t('legal.t4_text') },
          { title: t('legal.t5_title'), text: t('legal.t5_text') },
          { title: t('legal.t6_title'), text: t('legal.t6_text') },
          { title: t('legal.t7_title'), text: t('legal.t7_text') },
        ];

  return (
    <>
      <SimpleHeader />
      <main id="content" className="px-6 pb-16 pt-4">
        <div className="mx-auto max-w-hero">
          <MachineNotice className="mb-6" />
          <p role="note" className="flex items-start gap-2 rounded-2xl border border-line bg-soft p-4 body-5 text-primary">
            <Info size={20} weight="bold" className="mt-0.5 shrink-0" aria-hidden="true" />
            <span>{t('legal.draft')}</span>
          </p>
          <h1 className="heading-3 md:heading-2 mt-8">
            {kind === 'privacy' ? t('legal.privacy_title') : t('legal.terms_title')}
          </h1>
          <p className="body-3 mt-3 text-muted">
            {kind === 'privacy' ? t('legal.privacy_sub') : t('legal.terms_sub')}
          </p>
          {sections.map((section) => (
            <section key={section.title} className="mt-8">
              <h2 className="heading-6">{section.title}</h2>
              <p className="body-3 mt-2 text-muted">{section.text}</p>
            </section>
          ))}
          <p className="mt-10">
            <a
              href="/"
              className="inline-flex min-h-12 items-center rounded-full border border-line bg-card px-3 py-2 button-sm text-primary transition-[transform,background-color] duration-300 ease-base hover:bg-soft active:scale-[0.98]"
            >
              {t('legal.back')}
            </a>
          </p>
        </div>
      </main>
      <Footer />
    </>
  );
}
