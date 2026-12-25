import type { Metadata } from 'next';
import { NotFoundContent } from '@/components/NotFoundContent';

// Static export writes this as 404.html. Search engines keep it out of the index.
export const metadata: Metadata = {
  title: 'Page not found | EcoChain',
  robots: { index: false, follow: false },
};

export default function NotFound() {
  return <NotFoundContent />;
}
