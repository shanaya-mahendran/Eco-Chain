import type { Metadata } from 'next';
import { LegalArticle } from '@/components/LegalArticle';

export const metadata: Metadata = {
  title: 'Terms of use (draft) | EcoChain',
  description: 'Draft terms of use for the EcoChain prototype. Needs legal review.',
  robots: { index: false, follow: false },
};

export default function TermsPage() {
  return <LegalArticle kind="terms" />;
}
