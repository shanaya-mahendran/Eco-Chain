import type { Metadata } from 'next';
import { LegalArticle } from '@/components/LegalArticle';

export const metadata: Metadata = {
  title: 'Privacy policy (draft) | EcoChain',
  description: 'Draft privacy policy for the EcoChain prototype. Needs legal review.',
  robots: { index: false, follow: false },
};

export default function PrivacyPage() {
  return <LegalArticle kind="privacy" />;
}
