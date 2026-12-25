/**
 * Typed fetch client for the EcoChain API.
 * Types in schema.d.ts are generated from packages/api-client/openapi.json (npm run gen:types).
 */
import type { paths, components } from './schema';

export type { paths, components };
export type Schemas = components['schemas'];

export class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(status: number, message: string, detail?: unknown) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

export function apiBaseUrl(): string {
  return process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1';
}

export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof TypeError) return 'Cannot reach the server. Check your connection and try again.';
  if (err instanceof Error) return err.message;
  return 'Something went wrong. Try again.';
}

function formatDetail(detail: unknown, status: number): string {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    const first = detail[0];
    if (first && typeof first === 'object' && 'msg' in first) {
      return String((first as { msg: unknown }).msg);
    }
  }
  if (detail && typeof detail === 'object' && 'message' in detail) {
    return String((detail as { message: unknown }).message);
  }
  if (status === 401) return 'Please sign in again.';
  if (status === 403) return 'You do not have access to this data.';
  return `Request failed (${status}).`;
}

export class Api {
  constructor(private tokenKey: string) {}

  get token(): string | null {
    if (typeof window === 'undefined') return null;
    return window.localStorage.getItem(this.tokenKey);
  }

  setToken(token: string | null): void {
    if (typeof window === 'undefined') return;
    if (token) window.localStorage.setItem(this.tokenKey, token);
    else window.localStorage.removeItem(this.tokenKey);
  }

  async request<T>(path: string, options: { method?: string; body?: unknown; auth?: boolean } = {}): Promise<T> {
    const headers: Record<string, string> = { Accept: 'application/json' };
    if (options.body !== undefined) headers['Content-Type'] = 'application/json';
    if (options.auth !== false && this.token) headers.Authorization = `Bearer ${this.token}`;
    let res: Response;
    try {
      res = await fetch(`${apiBaseUrl()}${path}`, {
        method: options.method || 'GET',
        headers,
        body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
        cache: 'no-store',
      });
    } catch {
      throw new ApiError(0, 'Cannot reach the server. Check your connection and try again.');
    }
    const text = await res.text();
    let payload: unknown = null;
    if (text) {
      try {
        payload = JSON.parse(text);
      } catch {
        payload = text;
      }
    }
    if (!res.ok) {
      const detail = payload && typeof payload === 'object' && 'detail' in payload ? (payload as { detail: unknown }).detail : payload;
      throw new ApiError(res.status, formatDetail(detail, res.status), detail);
    }
    return payload as T;
  }

  get<T>(path: string): Promise<T> {
    return this.request<T>(path);
  }

  post<T>(path: string, body?: unknown, auth = true): Promise<T> {
    return this.request<T>(path, { method: 'POST', body: body ?? {}, auth });
  }

  patch<T>(path: string, body: unknown): Promise<T> {
    return this.request<T>(path, { method: 'PATCH', body });
  }
}

// --- Response shapes used by the apps (kept in step with services/api/app/serializers.py and routers) ---

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
  role: string;
  display_name?: string | null;
  household_id?: string | null;
  sticker_id?: string | null;
  recovery_code?: string;
}

export interface WasteType {
  code: string;
  name: string;
  category: string;
  unit_label: string;
  points_per_unit: number;
  estimated_kg_per_unit: number;
  effective_from: string;
}

export interface RequestItem {
  waste_type_code: string;
  bag_size: 'small' | 'medium' | 'large';
  bags: number;
}

export interface ApiRequest {
  id: string;
  status: string;
  local_date: string;
  requested_at: string;
  items: RequestItem[];
  area: { district: string | null; ward: string | null };
  offered_at: string | null;
  offer_expires_at: string | null;
  accepted_at: string | null;
  code_issued_at: string | null;
  completed_at: string | null;
  cancelled_at: string | null;
  expired_at: string | null;
  reject_reason: string | null;
  assigned_collector: { id: string; display_name: string; vehicle_type: string; capacity_kg: number } | null;
  points_awarded?: number;
  lat?: number;
  lng?: number;
  household_ref?: string;
  verification?: { status: string; reason: string | null; reasons: string[]; points: number; captured_at: string };
}

export interface HouseholdMe {
  id: string;
  sticker_id: string | null;
  language: string;
  district: string;
  ward: string;
  points_balance: number;
  today_request: ApiRequest | null;
  recent_requests: ApiRequest[];
  created_at: string;
}

export interface CodeResponse {
  request_id: string;
  code_id: string;
  pin: string;
  qr_token: string;
  issued_at: string;
  expires_at: string;
  collector_display_name: string | null;
  collector_vehicle: string | null;
}

export interface LedgerEntry {
  id: string;
  entry_type: string;
  points: number;
  note: string | null;
  created_at: string;
  voucher_id: string | null;
  transaction_id: string | null;
}

export interface Voucher {
  id: string;
  code: string;
  partner_id: string;
  partner_name: string | null;
  points_cost: number;
  value_lkr: number;
  status: string;
  created_at: string;
  expires_at: string;
  redeemed_at: string | null;
}

export interface Partner {
  id: string;
  name: string;
  district: string;
  address?: string | null;
}

export interface VerifyResult {
  client_event_id: string;
  status: 'credited' | 'held' | 'rejected';
  duplicate: boolean;
  reason: string | null;
  reasons: string[];
  points: number;
  balance: number | null;
  request_id: string | null;
  transaction_id: string | null;
  message: string;
}

export interface CollectorMe {
  id: string;
  username: string;
  display_name: string;
  vehicle_type: string;
  capacity_kg: number;
  district: string;
  active: boolean;
  available: boolean;
  lat: number | null;
  lng: number | null;
  tally: { credited_pickups: number; held_pickups: number; points_credited: number };
}

export interface Offer {
  request_id: string;
  status: string;
  area: { district: string | null; ward: string | null };
  items: RequestItem[];
  estimated_kg: number;
  estimated_points: number;
  offered_at: string;
  offer_expires_at: string;
}

export interface PriceRow {
  yard_id: string;
  yard_name: string;
  district: string;
  yard_lat: number;
  yard_lng: number;
  waste_type_code: string;
  material_name: string;
  category: string;
  price_per_kg: number;
  effective_date: string;
  distance_m: number;
}

export interface RouteStop {
  request_id: string;
  sequence: number;
  lat: number;
  lng: number;
  status: string;
  items: RequestItem[];
}

export interface RouteResponse {
  engine: string;
  stop_count: number;
  zone_count: number;
  max_zones?: number;
  zones: { zone: number; engine: string; distance_km: number; stops: RouteStop[] }[];
  total_distance_km: number;
}

export interface Sale {
  id: string;
  status: string;
  yard_id: string;
  yard_name: string | null;
  waste_type_code: string | null;
  material_name: string | null;
  collector_id: string;
  collector_name: string | null;
  estimated_kg: number;
  weight_kg: number | null;
  price_per_kg: number | null;
  value_lkr: number | null;
  commission_rate: number | null;
  commission_lkr: number | null;
  net_lkr: number | null;
  note: string | null;
  dispute_reason: string | null;
  created_at: string | null;
  confirmed_at: string | null;
}

export function formatRs(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—';
  const rounded = Math.round(value * 100) / 100;
  return `Rs. ${rounded.toLocaleString('en-LK', { maximumFractionDigits: rounded % 1 === 0 ? 0 : 2, minimumFractionDigits: rounded % 1 === 0 ? 0 : 2 })}`;
}

export function formatKg(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—';
  return `${Math.round(value * 100) / 100} kg`;
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' });
}

export function formatTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
}

export function formatDistance(meters: number): string {
  if (meters >= 1000) return `${(meters / 1000).toFixed(1)} km`;
  return `${Math.round(meters)} m`;
}
