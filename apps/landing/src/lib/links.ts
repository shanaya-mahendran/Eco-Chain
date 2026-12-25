// App addresses come from the environment. Local defaults are ports 3000, 3001 and 3002.
// A sticker ID in the landing URL is passed to the activation screen as ?sticker=...
// It is never logged and never sent to analytics (this site has no analytics).

const DEFAULTS = {
  household: 'http://localhost:3000',
  collector: 'http://localhost:3001',
  portal: 'http://localhost:3002',
} as const;

function clean(value: string | undefined, fallback: string): string {
  return (value || fallback).trim().replace(/\/+$/, '');
}

export function householdUrl(): string {
  return clean(process.env.NEXT_PUBLIC_HOUSEHOLD_URL, DEFAULTS.household);
}

export function collectorUrl(): string {
  return clean(process.env.NEXT_PUBLIC_COLLECTOR_URL, DEFAULTS.collector);
}

export function portalUrl(): string {
  return clean(process.env.NEXT_PUBLIC_PORTAL_URL, DEFAULTS.portal);
}

/** Sticker IDs use the same pattern as the household app: EC1- followed by 6 to 20 letters or digits. */
export const STICKER_PATTERN = /^EC1-[A-Z0-9]{6,20}$/;

export function activateHref(stickerId?: string | null): string {
  const base = `${householdUrl()}/activate/`;
  const id = (stickerId || '').trim().toUpperCase();
  return STICKER_PATTERN.test(id) ? `${base}?sticker=${encodeURIComponent(id)}` : base;
}

export function collectorLoginHref(): string {
  return `${collectorUrl()}/login/`;
}

export function partnerLoginHref(): string {
  return `${portalUrl()}/login/`;
}
