'use client';

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { LeafMark, Loading } from '@eco/ui';
import { api } from '@/lib/cc';

export default function EntryPage() {
  const router = useRouter();
  useEffect(() => {
    router.replace(api.token ? '/home/' : '/login/');
  }, [router]);
  return (
    <div className="app">
      <main className="welcome">
        <div className="logo-row"><LeafMark size={36} /><span className="wordmark">EcoChain</span></div>
        <Loading />
      </main>
    </div>
  );
}
