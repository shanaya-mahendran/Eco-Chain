'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  Api, type Offer, type RequestItem, type VerifyResult,
} from '@eco/api-client';
import type { IconName } from '@eco/ui';

export const api = new Api('eco.collector.token');

export interface MaterialDef { code: string; icon: IconName; nameKey: string }
export const MATERIALS: MaterialDef[] = [
  { code: 'pet_bag', icon: 'bottle', nameKey: 'household.material_plastic' },
  { code: 'hdpe_bag', icon: 'bottle', nameKey: 'household.material_hdpe' },
  { code: 'rigid_bag', icon: 'box', nameKey: 'household.material_rigid' },
  { code: 'mixed_bag', icon: 'bag', nameKey: 'household.material_mixed' },
  { code: 'glass_bag', icon: 'glass', nameKey: 'household.material_glass' },
  { code: 'metal_bag', icon: 'can', nameKey: 'household.material_metal' },
  { code: 'paper_bag', icon: 'paper', nameKey: 'household.material_paper' },
];

export type BagSize = 'small' | 'medium' | 'large';
export const BAG_SIZES: { size: BagSize; key: string }[] = [
  { size: 'small', key: 'household.bag_small' },
  { size: 'medium', key: 'household.bag_medium' },
  { size: 'large', key: 'household.bag_large' },
];

export function materialLabel(code: string, t: (key: string) => string): string {
  const m = MATERIALS.find((x) => x.code === code);
  return m ? t(m.nameKey) : code;
}

export function itemsText(items: RequestItem[], t: (key: string) => string): string {
  return items.map((i) => `${materialLabel(i.waste_type_code, t)} × ${i.bags} ${t(`household.bag_${i.bag_size}`)}`).join(', ');
}

export function useCollectorGuard(): boolean {
  const router = useRouter();
  const [ready, setReady] = useState(false);
  useEffect(() => {
    if (!api.token) router.replace('/login/');
    else setReady(true);
  }, [router]);
  return ready;
}

export function useTabs(t: (key: string) => string): { href: string; label: string; icon: IconName }[] {
  return [
    { href: '/home', label: t('common.home'), icon: 'home' },
    { href: '/map', label: t('common.map'), icon: 'map' },
    { href: '/earnings', label: t('common.earnings'), icon: 'wallet' },
    { href: '/profile', label: t('common.profile'), icon: 'user' },
  ];
}

export function countdown(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`;
}

// --- offline queue (IndexedDB with a localStorage fallback) ---------------------

export interface QueuedEvent {
  client_event_id: string;
  method: 'qr' | 'pin' | 'sticker';
  qr_token?: string;
  pin?: string;
  sticker_id?: string;
  captured_at: string;
  lat?: number | null;
  lng?: number | null;
  accuracy_m?: number | null;
  items?: RequestItem[];
}

export interface QueuedRecord {
  client_event_id: string;
  event: QueuedEvent;
  label: string;
  queued_at: string;
}

const DB_NAME = 'eco-collector';
const STORE = 'queue';
const LS_KEY = 'eco.collector.queue';

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, 1);
    request.onupgradeneeded = () => {
      const db = request.result;
      if (!db.objectStoreNames.contains(STORE)) db.createObjectStore(STORE, { keyPath: 'client_event_id' });
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

function lsAll(): QueuedRecord[] {
  try {
    return JSON.parse(window.localStorage.getItem(LS_KEY) || '[]') as QueuedRecord[];
  } catch {
    return [];
  }
}

function lsSave(records: QueuedRecord[]): void {
  window.localStorage.setItem(LS_KEY, JSON.stringify(records));
}

export async function queuePut(record: QueuedRecord): Promise<void> {
  if (typeof indexedDB === 'undefined') {
    lsSave([...lsAll().filter((r) => r.client_event_id !== record.client_event_id), record]);
    return;
  }
  const db = await openDb();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(STORE, 'readwrite');
    tx.objectStore(STORE).put(record);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
  db.close();
}

export async function queueAll(): Promise<QueuedRecord[]> {
  if (typeof indexedDB === 'undefined') return lsAll().sort((a, b) => a.queued_at.localeCompare(b.queued_at));
  const db = await openDb();
  const rows = await new Promise<QueuedRecord[]>((resolve, reject) => {
    const tx = db.transaction(STORE, 'readonly');
    const request = tx.objectStore(STORE).getAll();
    request.onsuccess = () => resolve(request.result as QueuedRecord[]);
    request.onerror = () => reject(request.error);
  });
  db.close();
  return rows.sort((a, b) => a.queued_at.localeCompare(b.queued_at));
}

export async function queueDelete(clientEventId: string): Promise<void> {
  if (typeof indexedDB === 'undefined') {
    lsSave(lsAll().filter((r) => r.client_event_id !== clientEventId));
    return;
  }
  const db = await openDb();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(STORE, 'readwrite');
    tx.objectStore(STORE).delete(clientEventId);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
  db.close();
}

export async function queueCount(): Promise<number> {
  try {
    return (await queueAll()).length;
  } catch {
    return 0;
  }
}

export interface SyncOutcome {
  results: VerifyResult[];
  records: QueuedRecord[];
  error: string | null;
}

/** Send every queued verification. Safe to call repeatedly: the server de-duplicates client event IDs. */
export async function syncQueue(): Promise<SyncOutcome> {
  let records: QueuedRecord[] = [];
  try {
    records = await queueAll();
  } catch {
    return { results: [], records: [], error: 'Could not read the offline queue.' };
  }
  if (records.length === 0) return { results: [], records: [], error: null };
  try {
    const res = await api.post<{ results: VerifyResult[] }>('/collector/verifications/sync', {
      events: records.map((r) => r.event),
    });
    for (const result of res.results) {
      await queueDelete(result.client_event_id);
    }
    return { results: res.results, records, error: null };
  } catch {
    return { results: [], records, error: 'Sync failed. The pickups are still saved on this device.' };
  }
}

// --- offline QR signature check --------------------------------------------------

export interface QrClaims { typ: string; rid: string; cid: string; iat: number; exp: number; jti: string }
export interface QrJwk { kty: string; crv: string; x: string; y: string; kid?: string }

const JWK_KEY = 'eco.qr.jwk';

export function cachedJwk(): QrJwk | null {
  try {
    const raw = window.localStorage.getItem(JWK_KEY);
    return raw ? (JSON.parse(raw) as QrJwk) : null;
  } catch {
    return null;
  }
}

/** Get the QR public key: from cache first, then from the API (which also refreshes the cache). */
export async function loadQrJwk(): Promise<QrJwk | null> {
  const cached = cachedJwk();
  try {
    const fresh = await api.request<QrJwk>('/keys/qr', { auth: false });
    if (fresh && fresh.kty === 'EC' && fresh.x) {
      window.localStorage.setItem(JWK_KEY, JSON.stringify(fresh));
      return fresh;
    }
  } catch {
    /* offline: fall back to the cached key */
  }
  return cached;
}

function b64uToBytes(text: string): Uint8Array<ArrayBuffer> {
  const base64 = text.replace(/-/g, '+').replace(/_/g, '/');
  const padded = base64 + '='.repeat((4 - (base64.length % 4)) % 4);
  const binary = atob(padded);
  const out = new Uint8Array(new ArrayBuffer(binary.length));
  for (let i = 0; i < binary.length; i += 1) out[i] = binary.charCodeAt(i);
  return out;
}

export interface QrCheck { ok: boolean; reason?: 'invalid' | 'expired' | 'no_key'; claims?: QrClaims }

/** Verify an ES256 pickup QR offline with WebCrypto. Checks the signature, token type and expiry. */
export async function verifyQrOffline(token: string, jwk: QrJwk | null): Promise<QrCheck> {
  if (!jwk) return { ok: false, reason: 'no_key' };
  try {
    const parts = token.trim().split('.');
    if (parts.length !== 3) return { ok: false, reason: 'invalid' };
    const header = JSON.parse(new TextDecoder().decode(b64uToBytes(parts[0]))) as { alg?: string };
    if (header.alg !== 'ES256') return { ok: false, reason: 'invalid' };
    const key = await crypto.subtle.importKey(
      'jwk',
      { kty: jwk.kty, crv: jwk.crv, x: jwk.x, y: jwk.y, ext: true },
      { name: 'ECDSA', namedCurve: 'P-256' },
      false,
      ['verify'],
    );
    const signature = b64uToBytes(parts[2]);
    const data = new TextEncoder().encode(`${parts[0]}.${parts[1]}`);
    const valid = await crypto.subtle.verify({ name: 'ECDSA', hash: { name: 'SHA-256' } }, key, signature, data);
    if (!valid) return { ok: false, reason: 'invalid' };
    const claims = JSON.parse(new TextDecoder().decode(b64uToBytes(parts[1]))) as QrClaims;
    if (claims.typ !== 'pickup' || typeof claims.exp !== 'number') return { ok: false, reason: 'invalid' };
    if (Date.now() / 1000 > claims.exp) return { ok: false, reason: 'expired', claims };
    return { ok: true, claims };
  } catch {
    return { ok: false, reason: 'invalid' };
  }
}

export async function getPosition(): Promise<{ lat: number; lng: number; accuracy: number | null } | null> {
  if (!('geolocation' in navigator)) return null;
  return new Promise((resolve) => {
    navigator.geolocation.getCurrentPosition(
      (pos) => resolve({
        lat: Number(pos.coords.latitude.toFixed(6)),
        lng: Number(pos.coords.longitude.toFixed(6)),
        accuracy: pos.coords.accuracy ? Math.round(pos.coords.accuracy) : null,
      }),
      () => resolve(null),
      { enableHighAccuracy: true, timeout: 8000, maximumAge: 30000 },
    );
  });
}

export function newEventId(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) return crypto.randomUUID();
  return `evt-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export function describeOffer(offer: Offer, t: (key: string) => string): string {
  return itemsText(offer.items, t);
}

export function landingUrl(): string {
  return (process.env.NEXT_PUBLIC_LANDING_URL || 'http://localhost:3003').replace(/\/$/, '');
}
