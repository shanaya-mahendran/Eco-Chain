import type { Metadata, Viewport } from 'next';
import './fonts.css';
import './globals.css';
import { I18nProvider } from '@/lib/i18n';
import { SkipLink } from '@/components/SkipLink';

const siteUrl = process.env.NEXT_PUBLIC_SITE_URL || 'http://localhost:3003';

const title = 'EcoChain | Recyclables collected. No phone number needed.';
const description =
  'Request a recycling pickup from an independent collector near you and earn points. No name, phone number or email needed.';

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl),
  title,
  description,
  // noindex stays on until launch is approved.
  robots: { index: false, follow: false, nocache: true },
  applicationName: 'EcoChain',
  icons: { icon: [{ url: '/favicon.svg', type: 'image/svg+xml' }] },
  openGraph: {
    title,
    description,
    type: 'website',
    siteName: 'EcoChain',
    locale: 'en_LK',
    url: '/',
    images: [{ url: '/og.png', width: 1200, height: 630, alt: 'EcoChain: recyclables collected, no phone number needed.' }],
  },
  twitter: {
    card: 'summary_large_image',
    title,
    description,
    images: ['/og.png'],
  },
};

export const viewport: Viewport = {
  themeColor: '#0A6043',
  width: 'device-width',
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <I18nProvider>
          <SkipLink />
          {children}
        </I18nProvider>
        <script
          dangerouslySetInnerHTML={{
            __html:
              "(function(){try{if(window.matchMedia('(prefers-reduced-motion: reduce)').matches){document.querySelectorAll('.tagline-word').forEach(function(w){w.classList.add('is-active');});}}catch(e){}})();",
          }}
        />
      </body>
    </html>
  );
}
