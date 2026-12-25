'use client';

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { LeafMark, Loading } from '@eco/ui';
import { api, getRole, roleHome } from '@/lib/portal';

export default function PortalEntryPage() {
  const router = useRouter();
  useEffect(() => {
    router.replace(api.token ? roleHome(getRole()) : '/login/');
  }, [router]);
  return (
    <div className="portal login-wrap">
      <div className="logo-row"><LeafMark size={34} /><span className="wordmark">EcoChain Portal</span></div>
      <Loading />
    </div>
  );
}
