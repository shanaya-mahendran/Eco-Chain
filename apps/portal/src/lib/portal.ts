'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Api, apiBaseUrl } from '@eco/api-client';

export const api = new Api('eco.portal.token');

export type StaffRole = 'admin' | 'yard' | 'partner' | 'brand' | 'council';

const ROLE_KEY = 'eco.portal.role';
const NAME_KEY = 'eco.portal.name';

export function roleHome(role: string | null): string {
  switch (role) {
    case 'admin': return '/admin/';
    case 'yard': return '/yard/';
    case 'partner': return '/partner/';
    case 'brand': return '/brand/';
    case 'council': return '/council/';
    default: return '/login/';
  }
}

export function getRole(): string | null {
  if (typeof window === 'undefined') return null;
  return window.localStorage.getItem(ROLE_KEY);
}

export function getName(): string | null {
  if (typeof window === 'undefined') return null;
  return window.localStorage.getItem(NAME_KEY);
}

export function setSession(role: string, name: string | null): void {
  window.localStorage.setItem(ROLE_KEY, role);
  if (name) window.localStorage.setItem(NAME_KEY, name);
}

export function clearSession(): void {
  api.setToken(null);
  window.localStorage.removeItem(ROLE_KEY);
  window.localStorage.removeItem(NAME_KEY);
}

/** Redirect to sign-in when there is no token, or when the signed-in role cannot open this page. */
export function usePortalGuard(roles: StaffRole[]): boolean {
  const router = useRouter();
  const [ready, setReady] = useState(false);
  useEffect(() => {
    if (!api.token) { router.replace('/login/'); return; }
    const role = getRole();
    if (!role || !roles.includes(role as StaffRole)) { router.replace(roleHome(role)); return; }
    setReady(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);
  return ready;
}

export const NAV_BY_ROLE: Record<StaffRole, { href: string; key: string; icon: 'home' | 'store' | 'gift' | 'chart' | 'map' | 'settings' }[]> = {
  admin: [
    { href: '/admin/', key: 'portal.role_admin', icon: 'settings' },
    { href: '/brand/', key: 'portal.role_brand', icon: 'chart' },
    { href: '/council/', key: 'portal.role_council', icon: 'map' },
  ],
  yard: [{ href: '/yard/', key: 'portal.role_yard', icon: 'store' }],
  partner: [{ href: '/partner/', key: 'portal.role_partner', icon: 'gift' }],
  brand: [{ href: '/brand/', key: 'portal.role_brand', icon: 'chart' }],
  council: [
    { href: '/council/', key: 'portal.role_council', icon: 'map' },
    { href: '/brand/', key: 'portal.role_brand', icon: 'chart' },
  ],
};

/** Download a CSV or PDF export with the bearer token attached. */
export async function downloadExport(path: string, filename: string): Promise<void> {
  const res = await fetch(`${apiBaseUrl()}${path}`, { headers: { Authorization: `Bearer ${api.token || ''}` } });
  if (!res.ok) throw new Error(`Export failed (${res.status})`);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export function qs(params: Record<string, string | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value) search.set(key, value);
  }
  const text = search.toString();
  return text ? `?${text}` : '';
}

export function landingUrl(): string {
  return (process.env.NEXT_PUBLIC_LANDING_URL || 'http://localhost:3003').replace(/\/$/, '');
}

export function todayIso(offsetDays = 0): string {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  return d.toLocaleDateString('en-CA');
}
