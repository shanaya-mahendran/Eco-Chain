import type { Metadata, Viewport } from 'next';
import '@eco/ui/fonts.css';
import '@eco/ui/tokens.css';
import { I18nProvider } from '@eco/ui';

const basePath = (process.env.NEXT_PUBLIC_BASE_PATH || '').replace(/\/+$/, '');

export const metadata: Metadata = {
  title: 'EcoChain Portal',
  description: 'EcoChain portal for scrap yards, partner stores, brands, councils and admin.',
  icons: { icon: `${basePath}/icon.svg` },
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
        <I18nProvider>{children}</I18nProvider>
      </body>
    </html>
  );
}
