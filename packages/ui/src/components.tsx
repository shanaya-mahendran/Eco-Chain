'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import type { AnchorHTMLAttributes, ButtonHTMLAttributes, ReactNode } from 'react';
import { LANGUAGE_NAMES, useI18n, type Lang } from './i18n';

export type IconName =
  | 'home' | 'map' | 'wallet' | 'user' | 'box' | 'scan' | 'gift' | 'leaf' | 'check' | 'alert'
  | 'clock' | 'pin' | 'arrow-right' | 'arrow-left' | 'refresh' | 'camera' | 'qr' | 'store' | 'scale'
  | 'logout' | 'plus' | 'minus' | 'sync' | 'trash' | 'lock' | 'chart' | 'list' | 'settings' | 'info'
  | 'x' | 'torch' | 'bike' | 'star' | 'lang' | 'truck' | 'bottle' | 'bag' | 'glass' | 'can' | 'paper' | 'coins' | 'shield';

const PATHS: Record<IconName, string> = {
  home: 'M3 10.5 12 3l9 7.5V21h-6v-6H9v6H3z',
  map: 'M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2Zm0 0v14m6-12v14',
  wallet: 'M3 7h18v12H3zM3 7l3-3h11l1 3M15.5 13h2.5',
  user: 'M12 12a4 4 0 1 0 0-8a4 4 0 0 0 0 8Zm-7 8a7 7 0 0 1 14 0',
  box: 'M12 3 4 7v10l8 4 8-4V7zM4 7l8 4 8-4M12 11v10',
  scan: 'M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4M7 12h10',
  gift: 'M4 11h16v9H4zM3 7h18v4H3zM12 7v13M12 7c-2.5 0-4-1-4-2.5S9.5 2 12 7Zm0 0c2.5 0 4-1 4-2.5S14.5 2 12 7Z',
  leaf: 'M5 19c0-8 5-14 14-14 0 9-5 14-14 14Zm0 0c2-4 5-7 9-9',
  check: 'M5 12.5 10 17.5 19.5 6.5',
  alert: 'M12 3 2 20h20L12 3Zm0 6v5m0 3h.01',
  clock: 'M12 21a9 9 0 1 0 0-18a9 9 0 0 0 0 18Zm0-13v5l3 2',
  pin: 'M12 21s7-6.2 7-11a7 7 0 1 0-14 0c0 4.8 7 11 7 11Zm0-8a3 3 0 1 0 0-6a3 3 0 0 0 0 6Z',
  'arrow-right': 'M4 12h16m-6-6 6 6-6 6',
  'arrow-left': 'M20 12H4m6-6-6 6 6 6',
  refresh: 'M20 12a8 8 0 1 1-2.3-5.6M20 4v5h-5',
  camera: 'M4 8h3l2-3h6l2 3h3v12H4zM12 17a3.5 3.5 0 1 0 0-7a3.5 3.5 0 0 0 0 7Z',
  qr: 'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2v2h-2zM18 14h2v2h-2zM14 18h2v2h-2zM18 18h2v2h-2z',
  store: 'M4 9 5.5 4h13L20 9M4 9v11h16V9M4 9h16M9 20v-6h6v6',
  scale: 'M12 4v16M7 20h10M5 8l-3 6a3 3 0 0 0 6 0L5 8Zm14 0-3 6a3 3 0 0 0 6 0l-3-6ZM5 8l7-2 7 2',
  logout: 'M10 4H4v16h6M14 8l4 4-4 4M18 12H9',
  plus: 'M12 5v14M5 12h14',
  minus: 'M5 12h14',
  sync: 'M4 12a8 8 0 0 1 14-5M20 4v4h-4M20 12a8 8 0 0 1-14 5M4 20v-4h4',
  trash: 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13',
  lock: 'M6 11h12v9H6zM8 11V8a4 4 0 0 1 8 0v3',
  chart: 'M4 20V4M4 20h16M8 16v-5m4 5V8m4 8v-3',
  list: 'M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01',
  settings: 'M12 15a3 3 0 1 0 0-6a3 3 0 0 0 0 6Zm8-3-2-1 .3-2.2-2.1-2.1L14 7l-1-2h-2l-1 2-2.2-.3-2.1 2.1L6 11l-2 1 2 1-.3 2.2 2.1 2.1L10 17l1 2h2l1-2 2.2.3 2.1-2.1L18 13l2-1Z',
  info: 'M12 21a9 9 0 1 0 0-18a9 9 0 0 0 0 18Zm0-11v5m0-8h.01',
  x: 'M6 6l12 12M18 6 6 18',
  torch: 'M9 3h6l1 5H8l1-5Zm-1 5 4 4v9l-4-4V8Z',
  bike: 'M5 17a3 3 0 1 0 0-6a3 3 0 0 0 0 6Zm14 0a3 3 0 1 0 0-6a3 3 0 0 0 0 6ZM5 14l4-7h5l3 7M12 7l2 7',
  star: 'm12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9L12 3Z',
  lang: 'M4 5h9M8.5 3v2M6 5c.5 4 3 7 6 8.5M11 5c-.7 4-3 7-6 8.5M13 20l4-9 4 9m-6.5-3h5',
  truck: 'M3 7h11v9H3zM14 10h4l3 3v3h-7M7 18a2 2 0 1 0 0-4a2 2 0 0 0 0 4Zm10 0a2 2 0 1 0 0-4a2 2 0 0 0 0 4Z',
  bottle: 'M10 3h4v4l2 3v10a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1V10l2-3V3Zm0 8h4',
  bag: 'M6 8h12l1 12H5L6 8Zm3 0V6a3 3 0 0 1 6 0v2',
  glass: 'M8 3h8l-1 8a3 3 0 0 1-6 0L8 3Zm4 11v6m-3 1h6',
  can: 'M8 4h8v16H8zM8 8h8M8 16h8',
  paper: 'M6 3h9l3 3v15H6zM15 3v3h3M9 11h6M9 15h6',
  coins: 'M4 7c0-2 3.6-3.5 8-3.5S20 5 20 7s-3.6 3.5-8 3.5S4 9 4 7Zm0 0v5c0 2 3.6 3.5 8 3.5s8-1.5 8-3.5V7M4 12v5c0 2 3.6 3.5 8 3.5s8-1.5 8-3.5v-5',
  shield: 'M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6l-8-3Zm-3 9 2 2 4-4',
};

export function Icon({ name, size = 22, className, strokeWidth = 1.8 }: { name: IconName; size?: number; className?: string; strokeWidth?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" className={className} aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}

export function LeafMark({ size = 30 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <path d="M6 26C6 13 13 5 27 5c0 14-7 21-21 21Z" fill="#38855A" />
      <path d="M6 26c4-7 9-12 15-15" stroke="#fff" strokeWidth="2" strokeLinecap="round" fill="none" />
    </svg>
  );
}

export function Button({
  variant = 'primary',
  icon,
  children,
  className = '',
  block,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'ghost' | 'danger'; icon?: IconName; block?: boolean }) {
  const cls = ['btn', `btn-${variant}`, block ? 'btn-block' : 'btn-inline', className].filter(Boolean).join(' ');
  return (
    <button className={cls} {...rest}>
      {icon ? <Icon name={icon} size={20} /> : null}
      {children}
    </button>
  );
}

export function LinkButton({
  href, variant = 'primary', icon, children, className = '', block,
  ...rest
}: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string; variant?: 'primary' | 'secondary' | 'ghost' | 'danger'; icon?: IconName; block?: boolean }) {
  const cls = ['btn', `btn-${variant}`, block ? 'btn-block' : 'btn-inline', className].filter(Boolean).join(' ');
  return (
    <Link href={href} className={cls} {...rest}>
      {icon ? <Icon name={icon} size={20} /> : null}
      {children}
    </Link>
  );
}

export function Card({ children, className = '', shadow = false }: { children: ReactNode; className?: string; shadow?: boolean }) {
  return <div className={`card${shadow ? ' shadow' : ''}${className ? ` ${className}` : ''}`}>{children}</div>;
}

export function Note({ tone = 'info', children }: { tone?: 'ok' | 'err' | 'warn' | 'info'; children: ReactNode }) {
  return <div className={`note ${tone}`} role={tone === 'err' ? 'alert' : undefined}>{children}</div>;
}

export function Badge({ tone = 'mint', icon, children }: { tone?: 'mint' | 'amber' | 'error' | 'muted' | 'plain'; icon?: IconName; children: ReactNode }) {
  return (
    <span className={`badge${tone === 'mint' ? '' : ` ${tone}`}`}>
      {icon ? <Icon name={icon} size={14} /> : null}
      {children}
    </span>
  );
}

export function TopBar({ title, subtitle, back, right }: { title: string; subtitle?: string; back?: string; right?: ReactNode }) {
  return (
    <header className="topbar">
      {back ? (
        <Link href={back} className="btn-icon" aria-label="Back">
          <Icon name="arrow-left" />
        </Link>
      ) : null}
      <div className="titles">
        <h1>{title}</h1>
        {subtitle ? <p className="sub">{subtitle}</p> : null}
      </div>
      {right}
    </header>
  );
}

export function Loading({ label }: { label?: string }) {
  const { t } = useI18n();
  return <div className="loading" role="status"><Icon name="sync" className="spin" /> {label || t('common.loading')}</div>;
}

export function EmptyState({ icon, title, text, children }: { icon: IconName; title: string; text?: string; children?: ReactNode }) {
  return (
    <Card className="center stack" >
      <div style={{ display: 'grid', placeItems: 'center' }}>
        <div className="list-icon" style={{ width: 56, height: 56 }}><Icon name={icon} size={26} /></div>
      </div>
      <h2>{title}</h2>
      {text ? <p className="sub">{text}</p> : null}
      {children}
    </Card>
  );
}

const STATUS_MAP: Record<string, { key: string; tone: 'mint' | 'amber' | 'error' | 'muted'; icon: IconName }> = {
  requested: { key: 'household.status_requested', tone: 'amber', icon: 'clock' },
  offered: { key: 'household.status_offered', tone: 'amber', icon: 'clock' },
  accepted: { key: 'household.status_accepted', tone: 'mint', icon: 'truck' },
  code_issued: { key: 'household.status_code_issued', tone: 'mint', icon: 'qr' },
  verified: { key: 'household.status_credited', tone: 'mint', icon: 'check' },
  credited: { key: 'household.status_credited', tone: 'mint', icon: 'check' },
  held: { key: 'household.status_held', tone: 'amber', icon: 'alert' },
  cancelled: { key: 'household.status_cancelled', tone: 'muted', icon: 'x' },
  expired: { key: 'household.status_expired', tone: 'muted', icon: 'clock' },
  rejected: { key: 'household.status_rejected', tone: 'error', icon: 'alert' },
  pending: { key: 'collector.sale_status_pending', tone: 'amber', icon: 'clock' },
  confirmed: { key: 'collector.sale_status_confirmed', tone: 'mint', icon: 'check' },
  disputed: { key: 'collector.sale_status_disputed', tone: 'error', icon: 'alert' },
  active: { key: 'household.voucher_active', tone: 'mint', icon: 'check' },
  redeemed: { key: 'household.voucher_redeemed', tone: 'muted', icon: 'check' },
  expired_voucher: { key: 'household.voucher_expired', tone: 'muted', icon: 'clock' },
};

export function StatusBadge({ status }: { status: string }) {
  const { t } = useI18n();
  const known = STATUS_MAP[status];
  const info = known ?? { key: status, tone: 'muted' as const, icon: 'info' as const };
  const label = (() => {
    if (known) return t(known.key);
    if (status === 'expired') return t('household.voucher_expired');
    return status;
  })();
  return <Badge tone={info.tone} icon={info.icon}>{label}</Badge>;
}

export function TabBar({ items }: { items: { href: string; label: string; icon: IconName }[] }) {
  const pathname = usePathname();
  return (
    <nav className="tabbar" aria-label="Main">
      {items.map((item) => {
        const active = item.href === '/' ? pathname === '/' : pathname.startsWith(item.href);
        return (
          <Link key={item.href} href={item.href} className={active ? 'active' : ''} aria-current={active ? 'page' : undefined}>
            <Icon name={item.icon} size={22} />
            <span>{item.label}</span>
            <span className="tab-dot" />
          </Link>
        );
      })}
    </nav>
  );
}

export function LangPicker() {
  const { lang, setLang, machineTranslated, t } = useI18n();
  return (
    <div className="stack-sm">
      <div className="chips" role="group" aria-label={t('common.language')}>
        {(Object.keys(LANGUAGE_NAMES) as Lang[]).map((code) => (
          <button key={code} type="button" className={`chip${lang === code ? ' selected' : ''}`} onClick={() => setLang(code)}>
            <Icon name="lang" size={16} /> {LANGUAGE_NAMES[code]}
          </button>
        ))}
      </div>
      {machineTranslated ? <p className="caption">{t('common.machine_translation_note')}</p> : null}
    </div>
  );
}

export function DemoRibbon({ children }: { children?: ReactNode }) {
  const { t } = useI18n();
  return <div className="note warn" style={{ fontWeight: 600 }}>{children || t('common.demo_data')}</div>;
}
