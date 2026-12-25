import type { Metadata, Viewport } from 'next';
import '@eco/ui/fonts.css';
import '@eco/ui/tokens.css';
import { I18nProvider } from '@eco/ui';
import { RegisterSW } from './register-sw';

export const metadata: Metadata = {
  title: 'EcoChain Collector',
  description: 'EcoChain collector app: offers, route, offline QR verification, scrap yard prices and earnings.',
  manifest: '/manifest.webmanifest',
  appleWebApp: { capable: true, statusBarStyle: 'default', title: 'EcoCollector' },
  icons: { icon: '/icons/icon.svg', apple: '/icons/icon.svg' },
};

export const viewport: Viewport = {
  themeColor: '#0A6043',
  width: 'device-width',
  initialScale: 1,
  viewportFit: 'cover',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <I18nProvider>
          {children}
          <RegisterSW />
        </I18nProvider>
      </body>
    </html>
  );
}
