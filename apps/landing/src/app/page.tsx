'use client';

import {
  Check, Clock, Coins, DeviceMobile, Info, Plus, Prohibit, QrCode, Quotes, Recycle, ShieldCheck, X,
} from '@phosphor-icons/react';
import { useI18n } from '@/lib/i18n';
import { ActivateCta } from '@/components/ActivateCta';
import { Footer } from '@/components/Footer';
import { Header } from '@/components/Header';
import { MachineNotice } from '@/components/MachineNotice';
import { Reveal } from '@/components/Reveal';
import { TaglineReveal } from '@/components/TaglineReveal';

export default function HomePage() {
  const { t } = useI18n();

  const facts = [
    { icon: Prohibit, text: t('facts.f1') },
    { icon: QrCode, text: t('facts.f2') },
    { icon: ShieldCheck, text: t('facts.f3') },
  ];

  const problemBefore = [t('problem.before_1'), t('problem.before_2'), t('problem.before_3')];
  const problemAfter = [t('problem.after_1'), t('problem.after_2'), t('problem.after_3')];

  const benefits = [
    { icon: ShieldCheck, title: t('benefits.b1_title'), text: t('benefits.b1_text') },
    { icon: Clock, title: t('benefits.b2_title'), text: t('benefits.b2_text') },
    { icon: DeviceMobile, title: t('benefits.b3_title'), text: t('benefits.b3_text') },
    { icon: Coins, title: t('benefits.b4_title'), text: t('benefits.b4_text') },
  ];

  const steps = [
    { title: t('how.s1_title'), text: t('how.s1_text') },
    { title: t('how.s2_title'), text: t('how.s2_text') },
    { title: t('how.s3_title'), text: t('how.s3_text') },
  ];

  const materials = [
    t('materials.pet'), t('materials.hdpe'), t('materials.rigid'),
    t('materials.mixed'), t('materials.glass'), t('materials.metal'), t('materials.paper'),
  ];

  const faqs = Array.from({ length: 8 }, (_, index) => ({
    q: t(`faq.q${index + 1}`),
    a: t(`faq.a${index + 1}`),
  }));

  return (
    <>
      <Header />
      <main id="content">
        {/* 1. Hero: one offer, one action, one proof line, the real household screen in a phone frame. */}
        <section className="px-6 pb-12 pt-24 md:pb-16 md:pt-32" aria-labelledby="hero-title">
          <div className="mx-auto grid max-w-page items-center gap-12 md:grid-cols-2">
            <div className="max-w-hero">
              <MachineNotice className="mb-4" />
              <p className="inline-flex items-center gap-2 rounded-full bg-soft px-3 py-1 caption-3 text-primary">
                <Recycle size={16} weight="bold" aria-hidden="true" />
                {t('common.prototype_badge')}
              </p>
              <h1 id="hero-title" className="heading-3 md:heading-1 hero-gradient mt-6">
                <span className="block">{t('hero.line1')}</span>
                <span className="block">{t('hero.line2')}</span>
              </h1>
              <p className="body-3 mt-4 max-w-hero text-muted">{t('hero.sub')}</p>
              <div className="mt-6">
                <ActivateCta label={t('hero.cta')} />
              </div>
              <p className="mt-4 flex items-start gap-2 body-6 text-muted">
                <ShieldCheck size={18} weight="fill" className="mt-0.5 shrink-0 text-primary" aria-hidden="true" />
                <span>{t('hero.proof')}</span>
              </p>
            </div>

            <div className="relative flex justify-center">
              <div aria-hidden="true" className="absolute -z-10 hidden size-72 rounded-full bg-soft md:block" />
              <figure className="relative w-72 max-w-full">
                <div className="rounded-3xl bg-ink p-2 shadow-[0_24px_60px_rgba(20,40,31,0.18)]">
                  <div className="overflow-hidden rounded-2xl bg-canvas">
                    <img
                      src="/images/household-home.png"
                      alt={t('hero.phone_alt')}
                      width={390}
                      height={844}
                      className="block h-auto w-full"
                    />
                  </div>
                </div>
                <figcaption className="caption-2 mt-3 text-center text-muted">{t('hero.phone_caption')}</figcaption>
              </figure>
            </div>
          </div>
        </section>

        {/* Proof strip: three short facts that answer privacy worries. */}
        <section aria-label={t('common.primary_nav')} className="border-y border-line bg-card px-6 py-6">
          <ul className="mx-auto grid max-w-page gap-4 sm:grid-cols-3">
            {facts.map((fact) => (
              <li key={fact.text} className="flex items-center gap-3">
                <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-soft text-primary">
                  <fact.icon size={20} weight="bold" aria-hidden="true" />
                </span>
                <span className="body-5 text-ink">{fact.text}</span>
              </li>
            ))}
          </ul>
        </section>

        {/* Tagline reveal: its own moment, word by word on scroll. */}
        <section className="px-6 py-20 md:py-24" aria-label={t('tagline.aria')}>
          <div className="mx-auto max-w-hero">
            <TaglineReveal lines={[t('tagline.line1'), t('tagline.line2')]} />
          </div>
        </section>

        {/* Problem to solution. */}
        <section id="problem" className="bg-soft px-6 py-16 md:py-24">
          <div className="mx-auto max-w-page">
            <Reveal>
              <h2 className="heading-4 md:heading-3 max-w-hero">{t('problem.title')}</h2>
              <p className="body-3 mt-4 max-w-hero text-muted">{t('problem.sub')}</p>
            </Reveal>
            <div className="mt-10 grid gap-6 md:grid-cols-2">
              <Reveal className="h-full">
                <div className="h-full rounded-2xl border border-line bg-card p-6">
                  <h3 className="heading-6 text-muted">{t('problem.before_title')}</h3>
                  <ul className="mt-4 flex flex-col gap-3">
                    {problemBefore.map((item) => (
                      <li key={item} className="flex items-start gap-3">
                        <X size={20} weight="bold" className="mt-0.5 shrink-0 text-muted" aria-hidden="true" />
                        <span className="body-5 text-muted">{item}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </Reveal>
              <Reveal className="h-full">
                <div className="h-full rounded-2xl border border-line bg-card p-6">
                  <h3 className="heading-6 text-primary">{t('problem.after_title')}</h3>
                  <ul className="mt-4 flex flex-col gap-3">
                    {problemAfter.map((item) => (
                      <li key={item} className="flex items-start gap-3">
                        <Check size={20} weight="bold" className="mt-0.5 shrink-0 text-primary" aria-hidden="true" />
                        <span className="body-5 text-ink">{item}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </Reveal>
            </div>
          </div>
        </section>

        {/* 2. Benefits. */}
        <section id="benefits" className="px-6 py-16 md:py-24">
          <div className="mx-auto max-w-page">
            <Reveal>
              <h2 className="heading-4 md:heading-3">{t('benefits.title')}</h2>
              <p className="body-3 mt-4 text-muted">{t('benefits.sub')}</p>
            </Reveal>
            <div className="mt-10 grid gap-6 sm:grid-cols-2">
              {benefits.map((benefit) => (
                <Reveal key={benefit.title} className="h-full">
                  <article className="h-full rounded-2xl border border-line bg-card p-6">
                    <span className="grid size-12 place-items-center rounded-xl bg-soft text-primary">
                      <benefit.icon size={24} weight="bold" aria-hidden="true" />
                    </span>
                    <h3 className="heading-6 mt-4">{benefit.title}</h3>
                    <p className="body-3 mt-2 text-muted">{benefit.text}</p>
                  </article>
                </Reveal>
              ))}
            </div>
          </div>
        </section>

        {/* 3. How it works: three steps. */}
        <section id="how-it-works" className="border-y border-line bg-card px-6 py-16 md:py-24">
          <div className="mx-auto max-w-page">
            <Reveal>
              <h2 className="heading-4 md:heading-3">{t('how.title')}</h2>
              <p className="body-3 mt-4 text-muted">{t('how.sub')}</p>
            </Reveal>
            <ol className="mt-10 grid gap-6 md:grid-cols-3">
              {steps.map((step, index) => (
                <li key={step.title}>
                  <Reveal className="h-full">
                    <div className="h-full rounded-2xl border border-line bg-canvas p-6">
                      <span className="grid size-12 place-items-center rounded-full bg-primary heading-6 text-card">
                        {index + 1}
                      </span>
                      <p className="caption-4 mt-4 uppercase tracking-wide text-muted">
                        {t('how.step_label')} {index + 1}
                      </p>
                      <h3 className="heading-6 mt-1">{step.title}</h3>
                      <p className="body-3 mt-2 text-muted">{step.text}</p>
                    </div>
                  </Reveal>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* Materials. */}
        <section id="materials" className="px-6 py-16 md:py-24">
          <div className="mx-auto max-w-page">
            <Reveal>
              <h2 className="heading-4 md:heading-3">{t('materials.title')}</h2>
              <p className="body-3 mt-4 text-muted">{t('materials.sub')}</p>
              <ul className="mt-8 flex flex-wrap gap-2">
                {materials.map((material) => (
                  <li key={material} className="inline-flex min-h-10 items-center rounded-full bg-soft px-4 py-2 body-5 text-primary">
                    {material}
                  </li>
                ))}
              </ul>
              <p className="caption-1 mt-6 text-muted">{t('materials.note')}</p>
            </Reveal>
          </div>
        </section>

        {/* 4. Proof: marked placeholder, no invented testimonial. */}
        <section id="proof" className="px-6 pb-16 md:pb-24">
          <div className="mx-auto max-w-page">
            <Reveal>
              <h2 className="heading-4 md:heading-3">{t('proof.title')}</h2>
            </Reveal>
            <div className="mt-8 grid gap-6 md:grid-cols-2">
              <Reveal className="h-full">
                <figure className="flex h-full flex-col rounded-2xl border border-line bg-card p-6">
                  <Quotes size={32} weight="fill" className="text-primary" aria-hidden="true" />
                  <blockquote className="title-1 mt-4">{t('proof.placeholder')}</blockquote>
                  <figcaption className="caption-1 mt-4 text-muted">{t('proof.placeholder_attr')}</figcaption>
                </figure>
              </Reveal>
              <Reveal className="h-full">
                <aside className="flex h-full flex-col rounded-2xl bg-soft p-6">
                  <Info size={28} weight="bold" className="text-primary" aria-hidden="true" />
                  <h3 className="heading-6 mt-4">{t('proof.note_title')}</h3>
                  <p className="body-3 mt-2 text-muted">{t('proof.note_text')}</p>
                </aside>
              </Reveal>
            </div>
          </div>
        </section>

        {/* 5. FAQ: eight objections, plain question and answer. */}
        <section id="questions" className="border-y border-line bg-card px-6 py-16 md:py-24">
          <div className="mx-auto max-w-page">
            <Reveal>
              <h2 className="heading-4 md:heading-3">{t('faq.title')}</h2>
              <p className="body-3 mt-4 text-muted">{t('faq.sub')}</p>
              <div className="mt-8 flex max-w-3xl flex-col gap-3">
                {faqs.map((faq) => (
                  <details key={faq.q} className="group rounded-2xl border border-line bg-canvas px-6">
                    <summary className="flex min-h-12 cursor-pointer list-none items-center justify-between gap-4 py-4 title-2 text-ink">
                      <span>{faq.q}</span>
                      <Plus
                        size={20}
                        weight="bold"
                        aria-hidden="true"
                        className="shrink-0 text-primary transition-transform duration-500 ease-base group-open:rotate-45"
                      />
                    </summary>
                    <p className="body-3 pb-5 text-muted">{faq.a}</p>
                  </details>
                ))}
              </div>
            </Reveal>
          </div>
        </section>

        {/* 6. Final CTA: same action, same proof line. */}
        <section className="bg-primary px-6 py-16 text-card md:py-24">
          <div className="mx-auto max-w-hero">
            <Reveal>
              <h2 className="heading-4 md:heading-3 text-card">{t('final.title')}</h2>
              <p className="body-3 mt-4 text-soft">{t('final.sub')}</p>
              <div className="mt-6">
                <ActivateCta variant="light" label={t('final.cta')} />
              </div>
              <p className="mt-4 flex items-start gap-2 body-6 text-soft">
                <ShieldCheck size={18} weight="fill" className="mt-0.5 shrink-0" aria-hidden="true" />
                <span>{t('final.proof')}</span>
              </p>
            </Reveal>
          </div>
        </section>
      </main>
      <Footer />
    </>
  );
}
