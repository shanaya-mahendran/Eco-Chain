'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Api, type ApiRequest, type CodeResponse } from '@eco/api-client';
import type { IconName as UiIcon } from '@eco/ui';

export const ACTIVE_STATUSES = ['requested', 'offered', 'accepted', 'code_issued'];

export function isActiveRequest(req: ApiRequest | null | undefined): boolean {
  return !!req && ACTIVE_STATUSES.includes(req.status);
}

export function itemsSummary(req: ApiRequest, t: (key: string) => string): string {
  return req.items
    .map((item) => `${t(materialFor(item.waste_type_code).nameKey)} × ${item.bags} ${t(`household.bag_${item.bag_size}`)}`)
    .join(', ');
}

export const api = new Api('eco.household.token');

export interface MaterialDef {
  code: string;
  icon: UiIcon;
  nameKey: string;
  subKey: string;
}

export const MATERIALS: MaterialDef[] = [
  { code: 'pet_bag', icon: 'bottle', nameKey: 'household.material_plastic', subKey: 'household.material_plastic_sub' },
  { code: 'hdpe_bag', icon: 'bottle', nameKey: 'household.material_hdpe', subKey: 'household.material_hdpe_sub' },
  { code: 'rigid_bag', icon: 'box', nameKey: 'household.material_rigid', subKey: 'household.material_rigid_sub' },
  { code: 'mixed_bag', icon: 'bag', nameKey: 'household.material_mixed', subKey: 'household.material_mixed_sub' },
  { code: 'glass_bag', icon: 'glass', nameKey: 'household.material_glass', subKey: 'household.material_glass_sub' },
  { code: 'metal_bag', icon: 'can', nameKey: 'household.material_metal', subKey: 'household.material_metal_sub' },
  { code: 'paper_bag', icon: 'paper', nameKey: 'household.material_paper', subKey: 'household.material_paper_sub' },
];

export type BagSize = 'small' | 'medium' | 'large';
export const BAG_SIZES: { size: BagSize; factor: number; key: string }[] = [
  { size: 'small', factor: 0.5, key: 'household.bag_small' },
  { size: 'medium', factor: 1, key: 'household.bag_medium' },
  { size: 'large', factor: 2, key: 'household.bag_large' },
];

export function materialFor(code: string): MaterialDef {
  return MATERIALS.find((m) => m.code === code) || { code, icon: 'box', nameKey: code, subKey: '' };
}

export function useHouseholdGuard(): boolean {
  const router = useRouter();
  const [ready, setReady] = useState(false);
  useEffect(() => {
    if (!api.token) router.replace('/');
    else setReady(true);
  }, [router]);
  return ready;
}

export function useTabs(t: (key: string) => string): { href: string; label: string; icon: UiIcon }[] {
  return [
    { href: '/home', label: t('common.home'), icon: 'home' },
    { href: '/pickups', label: t('common.pickups'), icon: 'box' },
    { href: '/rewards', label: t('common.rewards'), icon: 'gift' },
    { href: '/profile', label: t('common.profile'), icon: 'user' },
  ];
}

export const CODE_STORAGE_KEY = 'eco.code';

export function storeCode(code: CodeResponse): void {
  try {
    window.sessionStorage.setItem(CODE_STORAGE_KEY, JSON.stringify(code));
  } catch {
    /* storage may be unavailable in private mode */
  }
}

export function loadStoredCode(): CodeResponse | null {
  try {
    const raw = window.sessionStorage.getItem(CODE_STORAGE_KEY);
    return raw ? (JSON.parse(raw) as CodeResponse) : null;
  } catch {
    return null;
  }
}

export async function requestCodeAndOpen(router: { push: (href: string) => void }, requestId: string): Promise<CodeResponse> {
  const code = await api.post<CodeResponse>(`/household/requests/${requestId}/code`);
  storeCode(code);
  router.push(`/code/?id=${encodeURIComponent(requestId)}`);
  return code;
}

export function collectorUrl(): string {
  const base = process.env.NEXT_PUBLIC_COLLECTOR_URL || 'http://localhost:3001';
  return `${base.replace(/\/$/, '')}/login/`;
}

export function landingUrl(): string {
  return (process.env.NEXT_PUBLIC_LANDING_URL || 'http://localhost:3003').replace(/\/$/, '');
}
