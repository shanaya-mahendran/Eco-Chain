import { chromium } from 'playwright-core';
import os from 'node:os';
import path from 'node:path';

const EXE = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const URL = 'http://localhost:3003/';
const tmp = os.tmpdir();
const results = {};
const fail = (name, detail) => { results[name] = detail; console.log('FAIL', name, detail); };
const pass = (name, detail = true) => { results[name] = detail; console.log('PASS', name, detail === true ? '' : JSON.stringify(detail)); };

const browser = await chromium.launch({ executablePath: EXE, headless: true });

async function open(opts) {
  const ctx = await browser.newContext(opts);
  const page = await ctx.newPage();
  const errors = [];
  const reqs = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(String(e)));
  page.on('request', (r) => reqs.push(r.url()));
  return { ctx, page, errors, reqs };
}

// ---------- Mobile 390 x 844 ----------
{
  const mobile = { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true };
  const { ctx, page, errors, reqs } = await open(mobile);
  await page.goto(URL, { waitUntil: 'networkidle' });
  await page.waitForTimeout(400);

  const m = await page.evaluate(() => {
    const cta = [...document.querySelectorAll('main a')].find((a) => a.textContent.includes('Activate your sticker'));
    const r = cta.getBoundingClientRect();
    const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    const hit = document.elementFromPoint(cx, cy);
    const h1 = document.querySelector('h1');
    const gradientEls = [...document.querySelectorAll('*')].filter((el) => {
      const bg = getComputedStyle(el).backgroundImage;
      return bg && bg !== 'none' && el.getBoundingClientRect().width > 0;
    }).map((el) => el.tagName + '.' + el.className);
    const sizes = [...new Set([...document.querySelectorAll('h1,h2,h3,p,summary,a,select,button,li,span,figcaption,blockquote')]
      .filter((el) => el.offsetParent !== null && el.textContent.trim())
      .map((el) => getComputedStyle(el).fontSize))].sort((a, b) => parseFloat(a) - parseFloat(b));
    return {
      scrollW: document.documentElement.scrollWidth, innerW: window.innerWidth,
      ctaTop: Math.round(r.top), ctaBottom: Math.round(r.bottom), ctaHit: hit === cta || cta.contains(hit),
      h1Font: getComputedStyle(h1).fontFamily, h1Size: getComputedStyle(h1).fontSize,
      h1TextWrap: getComputedStyle(h1).textWrap || getComputedStyle(h1).textWrapStyle,
      gradientEls, sizes,
      manropeLoaded: document.fonts.check('600 16px Manrope'),
      title: document.title,
      robots: document.querySelector('meta[name=robots]')?.content,
      headerCtaCount: document.querySelectorAll('header a').length,
    };
  });
  m.scrollW <= m.innerW ? pass('mobile.no_overlap', { scrollW: m.scrollW }) : fail('mobile.overflow', m);
  m.ctaBottom <= 844 && m.ctaTop >= 0 && m.ctaHit ? pass('mobile.cta_first_screen', { top: m.ctaTop, bottom: m.ctaBottom }) : fail('mobile.cta_first_screen', m);
  m.gradientEls.length === 1 && m.gradientEls[0].includes('hero-gradient') ? pass('mobile.only_heading_gradient', m.gradientEls) : fail('gradient_check', m.gradientEls);
  const scale = [12, 14, 16, 18, 20, 24, 30, 36, 48, 60, 72, 96];
  const badSizes = m.sizes.filter((s) => !scale.includes(Math.round(parseFloat(s))));
  badSizes.length === 0 ? pass('mobile.font_sizes_on_scale', m.sizes) : fail('font_sizes', { sizes: m.sizes, badSizes });
  m.manropeLoaded ? pass('manrope_loaded') : fail('manrope_loaded');
  results.meta = { title: m.title, robots: m.robots, fonts: m.h1Font, h1: m.h1Size, h1Wrap: m.h1TextWrap };
  await page.screenshot({ path: path.join(tmp, 'landing-390-top.png') });
  await page.screenshot({ path: path.join(tmp, 'landing-390-full.png'), fullPage: true });

  // tagline reveal: inactive before scroll, activates on scroll
  const before = await page.evaluate(() => {
    const sec = document.querySelector('section[aria-label]');
    sec.scrollIntoView({ block: 'center' });
    return document.querySelectorAll('.tagline-word.is-active').length;
  });
  await page.waitForTimeout(900);
  const afterAll = await page.evaluate(() => {
    const sec = document.querySelector('h2').closest('section');
    sec.scrollIntoView({ block: 'center' });
    window.scrollBy(0, -160);
    return document.querySelectorAll('.tagline-word.is-active').length;
  });
  await page.waitForTimeout(700);
  const after = await page.evaluate(() => ({
    active: document.querySelectorAll('.tagline-word.is-active').length,
    total: document.querySelectorAll('.tagline-word').length,
    text: document.querySelector('h2').innerText.replace(/\s+/g, ' ').trim(),
  }));
  // afterAll may be partial; scroll a bit more to finish crossing the trigger line
  if (after.active < after.total) {
    await page.evaluate(() => window.scrollBy(0, 240));
    await page.waitForTimeout(800);
    after.active = await page.evaluate(() => document.querySelectorAll('.tagline-word.is-active').length);
  }
  pass('tagline.reveal_state', { beforeScroll: before, afterScroll: after });

  // keyboard: skip link, mobile menu, FAQ
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.keyboard.press('Tab');
  const skip = await page.evaluate(() => ({ text: document.activeElement?.textContent, visible: document.activeElement?.getBoundingClientRect().width > 10 }));
  skip.text?.includes('Skip') && skip.visible ? pass('keyboard.skip_link', skip) : fail('keyboard.skip_link', skip);

  const toggle = page.locator('button[aria-controls="mobile-menu"]');
  await toggle.focus();
  await page.keyboard.press('Enter');
  await page.waitForTimeout(700);
  const menuOpen = await page.evaluate(() => {
    const btn = document.querySelector('button[aria-controls="mobile-menu"]');
    const links = [...document.querySelectorAll('#mobile-menu a')];
    return { expanded: btn.getAttribute('aria-expanded'), visible: links.map((a) => ({ t: a.textContent.trim(), o: getComputedStyle(a.parentElement.classList.contains('menu-link') ? a.parentElement : a).opacity })) };
  });
  await page.keyboard.press('Escape');
  await page.waitForTimeout(300);
  const menuClosed = await page.evaluate(() => document.querySelector('button[aria-controls="mobile-menu"]').getAttribute('aria-expanded'));
  menuOpen.expanded === 'true' && menuClosed === 'false' ? pass('keyboard.mobile_menu', menuOpen.visible.length) : fail('keyboard.mobile_menu', { menuOpen, menuClosed });

  // open menu and Tab into the first link
  await toggle.focus();
  await page.keyboard.press('Enter');
  await page.waitForTimeout(650);
  await page.keyboard.press('Tab');
  const inMenu = await page.evaluate(() => document.activeElement?.textContent?.trim());
  await page.keyboard.press('Escape');
  inMenu ? pass('keyboard.menu_focus', inMenu) : fail('keyboard.menu_focus');

  // FAQ details with keyboard
  const summary = page.locator('#questions details summary').first();
  await summary.scrollIntoViewIfNeeded();
  await summary.focus();
  await page.keyboard.press('Enter');
  await page.waitForTimeout(200);
  const faqOpen = await page.evaluate(() => document.querySelector('#questions details').open);
  faqOpen ? pass('keyboard.faq_toggle') : fail('keyboard.faq_toggle');

  // link targets in footer
  const links = await page.evaluate(() => ({
    footerLinks: [...document.querySelectorAll('footer a')].map((a) => ({ text: a.textContent.trim(), href: a.getAttribute('href') })),
    headerLinks: [...document.querySelectorAll('header a')].map((a) => a.textContent.trim()),
    privacy: !!document.querySelector('footer a[href="/privacy/"]'),
    terms: !!document.querySelector('footer a[href="/terms/"]'),
    activateHref: document.querySelector('main a').getAttribute('href'),
  }));
  links.footerLinks.some((l) => l.text === 'Collector log in' && l.href === 'http://localhost:3001/login/') ? pass('footer.collector_link') : fail('footer.collector_link', links.footerLinks);
  links.footerLinks.some((l) => l.text === 'Partner log in' && l.href === 'http://localhost:3002/login/') ? pass('footer.partner_link') : fail('footer.partner_link', links.footerLinks);
  links.privacy && links.terms ? pass('footer.legal_links') : fail('footer.legal_links');
  links.headerLinks.some((t) => t.includes('log in') || t.includes('Log in')) ? fail('header_competing_link', links.headerLinks) : pass('header.no_staff_links', links.headerLinks);
  links.activateHref === 'http://localhost:3000/activate/' ? pass('cta.href', links.activateHref) : fail('cta.href', links.activateHref);

  // language switch to Sinhala: notice, lang attr, no overflow
  await page.locator('#landing-lang').selectOption('si');
  await page.waitForTimeout(400);
  const si = await page.evaluate(() => ({
    notice: document.body.innerText.includes('යන්ත්‍ර පරිවර්තනය'),
    lang: document.documentElement.lang,
    scrollW: document.documentElement.scrollWidth,
    innerW: window.innerWidth,
  }));
  si.notice && si.lang === 'si' && si.scrollW <= si.innerW ? pass('language.si', si) : fail('language.si', si);
  await page.locator('#landing-lang').selectOption('ta');
  await page.waitForTimeout(400);
  const ta = await page.evaluate(() => ({
    notice: document.body.innerText.includes('இயந்திர மொழிபெயர்ப்பு'),
    lang: document.documentElement.lang,
    scrollW: document.documentElement.scrollWidth,
    innerW: window.innerWidth,
  }));
  ta.notice && ta.lang === 'ta' && ta.scrollW <= ta.innerW ? pass('language.ta', ta) : fail('language.ta', ta);
  await page.locator('#landing-lang').selectOption('en');

  // external requests / analytics check
  const external = reqs.filter((u) => !u.startsWith('http://localhost:3003') && !u.startsWith('data:') && !u.startsWith('blob:'));
  external.length === 0 ? pass('network.local_only', { count: reqs.length }) : fail('network.external', external);
  errors.length === 0 ? pass('console.mobile_clean') : fail('console.mobile_errors', errors);

  // CTA reaches activation screen (no sticker)
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.locator('main a', { hasText: 'Activate your sticker' }).first().click();
  await page.waitForURL('**/activate/**', { timeout: 8000 });
  await page.waitForTimeout(800);
  const act = await page.evaluate(() => ({ url: location.href, text: document.body.innerText.slice(0, 200), input: document.querySelector('input')?.value }));
  act.url.startsWith('http://localhost:3000/activate') ? pass('cta.reaches_activation', { url: act.url, input: act.input }) : fail('cta.reaches_activation', act);

  // CTA with sticker in landing URL passes it to activation and prefills
  await page.goto(URL + '?sticker=EC1-DEMO000002', { waitUntil: 'networkidle' });
  await page.waitForTimeout(400);
  const hrefWithSticker = await page.evaluate(() => document.querySelector('main a').getAttribute('href'));
  await page.locator('main a', { hasText: 'Activate your sticker' }).first().click();
  await page.waitForURL('**/activate/**', { timeout: 8000 });
  await page.waitForTimeout(1000);
  const prefill = await page.evaluate(() => ({ url: location.href, input: document.querySelector('input')?.value }));
  hrefWithSticker === 'http://localhost:3000/activate/?sticker=EC1-DEMO000002' && prefill.input === 'EC1-DEMO000002'
    ? pass('cta.sticker_passed_and_prefilled', { hrefWithSticker, prefill })
    : fail('cta.sticker_passed_and_prefilled', { hrefWithSticker, prefill });

  await ctx.close();
}

// ---------- Desktop 1440 x 900 ----------
{
  const { ctx, page, errors } = await open({ viewport: { width: 1440, height: 900 } });
  await page.goto(URL, { waitUntil: 'networkidle' });
  await page.waitForTimeout(500);
  const d = await page.evaluate(() => {
    const cta = [...document.querySelectorAll('main a')].find((a) => a.textContent.includes('Activate your sticker'));
    const r = cta.getBoundingClientRect();
    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    const nav = document.querySelector('header nav').getBoundingClientRect();
    return {
      scrollW: document.documentElement.scrollWidth, innerW: window.innerWidth,
      ctaTop: Math.round(r.top), ctaBottom: Math.round(r.bottom), ctaHit: hit === cta || cta.contains(hit),
      navTop: Math.round(nav.top), navFloating: nav.top > 0, navWidth: Math.round(nav.width),
      navLinks: [...document.querySelectorAll('header nav a')].map((a) => a.textContent.trim()),
      headerCta: document.querySelectorAll('header nav a').length,
      h1: getComputedStyle(document.querySelector('h1')).fontSize,
      imgAlt: document.querySelector('main img')?.alt?.slice(0, 40),
      imgLoaded: document.querySelector('main img')?.naturalWidth,
    };
  });
  d.scrollW <= d.innerW ? pass('desktop.no_overflow') : fail('desktop.overflow', d);
  d.ctaBottom <= 900 && d.ctaHit ? pass('desktop.cta_first_screen', { top: d.ctaTop, bottom: d.ctaBottom }) : fail('desktop.cta_first_screen', d);
  d.navFloating && d.navWidth < 700 ? pass('nav.floating_compact', { top: d.navTop, width: d.navWidth, links: d.navLinks }) : fail('nav.floating_compact', d);
  d.imgLoaded > 0 ? pass('hero.phone_image_loaded', d.imgLoaded) : fail('hero.phone_image_loaded');
  await page.screenshot({ path: path.join(tmp, 'landing-1440-top.png') });
  await page.screenshot({ path: path.join(tmp, 'landing-1440-full.png'), fullPage: true });

  // scroll spy sets aria-current on nav link
  await page.locator('#how-it-works').scrollIntoViewIfNeeded();
  await page.waitForTimeout(700);
  const current = await page.evaluate(() => [...document.querySelectorAll('header nav a[aria-current]')].map((a) => a.textContent.trim()));
  current.length === 1 ? pass('nav.current_section', current) : fail('nav.current_section', current);
  errors.length === 0 ? pass('console.desktop_clean') : fail('console.desktop_errors', errors);
  await ctx.close();
}

// ---------- Reduced motion ----------
{
  const { ctx, page } = await open({ viewport: { width: 390, height: 844 }, reducedMotion: 'reduce' });
  await page.goto(URL, { waitUntil: 'networkidle' });
  await page.waitForTimeout(400);
  const rm = await page.evaluate(() => ({
    words: document.querySelectorAll('.tagline-word').length,
    activeWords: document.querySelectorAll('.tagline-word.is-active').length,
    colour: getComputedStyle(document.querySelector('.tagline-word')).color,
    revealOpacity: getComputedStyle(document.querySelector('.reveal')).opacity,
    revealTransform: getComputedStyle(document.querySelector('.reveal')).transform,
    wordTransition: getComputedStyle(document.querySelector('.tagline-word')).transitionDuration,
  }));
  rm.words === rm.activeWords && rm.revealOpacity === '1' && rm.revealTransform === 'none'
    ? pass('reduced_motion', rm)
    : fail('reduced_motion', rm);
  await ctx.close();
}

// ---------- Legal, 404, favicon, og ----------
{
  const { ctx, page } = await open({ viewport: { width: 390, height: 844 } });
  for (const p of ['privacy/', 'terms/']) {
    await page.goto(URL + p, { waitUntil: 'networkidle' });
    const x = await page.evaluate(() => ({
      h1: document.querySelector('h1')?.textContent,
      draft: document.body.innerText.includes('Draft for legal review'),
      robots: document.querySelector('meta[name=robots]')?.content,
      scrollW: document.documentElement.scrollWidth, innerW: window.innerWidth,
      back: !!document.querySelector('a[href="/"]'),
      sections: document.querySelectorAll('main section').length,
    }));
    x.draft && x.robots?.includes('noindex') && x.scrollW <= x.innerW && x.back
      ? pass('page.' + p, x)
      : fail('page.' + p, x);
  }
  const resp = await page.goto(URL + 'does-not-exist/', { waitUntil: 'networkidle' });
  const nf = await page.evaluate(() => ({
    h1: document.querySelector('h1')?.textContent,
    text: document.body.innerText.slice(0, 160),
    robots: document.querySelector('meta[name=robots]')?.content,
    home: !!document.querySelector('a[href="/"]'),
  }));
  resp.status() === 404 && nf.h1?.includes('not here') && nf.robots?.includes('noindex') ? pass('page.404', { status: resp.status(), h1: nf.h1 }) : fail('page.404', { status: resp.status(), nf });
  const heads = {};
  for (const p of ['og.png', 'favicon.svg', 'robots.txt']) {
    const r = await page.request.get(URL + p);
    heads[p] = { status: r.status(), type: r.headers()['content-type'] };
  }
  Object.values(heads).every((h) => h.status === 200) ? pass('assets', heads) : fail('assets', heads);
  await ctx.close();
}

await browser.close();
console.log('\nSUMMARY ' + JSON.stringify(results, null, 1).slice(0, 4000));
