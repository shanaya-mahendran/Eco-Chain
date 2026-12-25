'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import 'leaflet/dist/leaflet.css';
import type * as Leaflet from 'leaflet';
import {
  errorMessage, type CollectorMe, type RouteResponse,
} from '@eco/api-client';
import {
  Badge, Icon, LinkButton, Loading, Note, TabBar, useI18n,
} from '@eco/ui';
import {
  api, getPosition, itemsText, useCollectorGuard, useTabs,
} from '@/lib/cc';

const ZONE_COLORS = ['#0A6043', '#38855A', '#7A4300'];
const CENTER: [number, number] = [6.9271, 79.8612];

export default function MapPage() {
  const { t } = useI18n();
  const ready = useCollectorGuard();
  const tabs = useTabs(t);
  const [route, setRoute] = useState<RouteResponse | null>(null);
  const [me, setMe] = useState<CollectorMe | null>(null);
  const [error, setError] = useState<string | null>(null);

  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<Leaflet.Map | null>(null);
  const layerRef = useRef<Leaflet.LayerGroup | null>(null);
  const leafletRef = useRef<typeof Leaflet | null>(null);

  const draw = useCallback(async () => {
    const L = leafletRef.current;
    const map = mapRef.current;
    const layer = layerRef.current;
    if (!L || !map || !layer) return;
    layer.clearLayers();
    const points: [number, number][] = [];

    if (me && me.lat !== null && me.lng !== null) {
      L.circleMarker([me.lat, me.lng], { radius: 8, color: '#14281F', fillColor: '#14281F', fillOpacity: 0.9 })
        .bindPopup(`${me.display_name} (${t('common.map')})`).addTo(layer);
      points.push([me.lat, me.lng]);
    }

    for (const zone of route?.zones || []) {
      const color = ZONE_COLORS[(zone.zone - 1) % ZONE_COLORS.length];
      const line: [number, number][] = [];
      for (const stop of zone.stops) {
        const latlng: [number, number] = [stop.lat, stop.lng];
        line.push(latlng);
        points.push(latlng);
        L.circleMarker(latlng, { radius: 11, color, fillColor: color, fillOpacity: 0.95 })
          .bindPopup(`<strong>${t('collector.zone', { n: zone.zone })} · ${t('collector.stop', { n: stop.sequence })}</strong><br/>${itemsText(stop.items, t)}`)
          .addTo(layer);
        L.marker(latlng, {
          icon: L.divIcon({
            className: 'stop-number',
            html: `<span style="display:grid;place-items:center;width:18px;height:18px;border-radius:50%;background:#fff;color:${color};font:700 11px sans-serif">${stop.sequence}</span>`,
            iconSize: [18, 18],
            iconAnchor: [9, 9],
          }),
          interactive: false,
        }).addTo(layer);
      }
      if (line.length > 1) {
        L.polyline(line, { color, weight: 4, opacity: 0.85, dashArray: '6 8' }).addTo(layer);
      }
    }
    if (points.length > 0) {
      map.fitBounds(L.latLngBounds(points).pad(0.25));
    }
  }, [me, route, t]);

  const load = useCallback(async () => {
    try {
      const [routeRes, profile] = await Promise.all([
        api.get<RouteResponse>('/collector/route'),
        api.get<CollectorMe>('/collector/me'),
      ]);
      setRoute(routeRes);
      setMe(profile);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    if (!ready) return;
    load();
    const timer = window.setInterval(load, 10000);
    return () => window.clearInterval(timer);
  }, [ready, load]);

  useEffect(() => {
    if (!ready) return;
    let cancelled = false;
    (async () => {
      const L = (await import('leaflet')).default;
      if (cancelled || !containerRef.current || mapRef.current) return;
      const map = L.map(containerRef.current, { center: CENTER, zoom: 12 });
      L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 18,
        attribution: '© OpenStreetMap contributors',
      }).addTo(map);
      mapRef.current = map;
      leafletRef.current = L;
      layerRef.current = L.layerGroup().addTo(map);
      draw();
    })();
    return () => {
      cancelled = true;
      if (mapRef.current) {
        mapRef.current.remove();
        mapRef.current = null;
        layerRef.current = null;
        leafletRef.current = null;
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready]);

  useEffect(() => {
    draw();
    if (mapRef.current && leafletRef.current) {
      window.setTimeout(() => mapRef.current?.invalidateSize(), 50);
    }
  }, [draw]);

  async function useMyLocation() {
    const pos = await getPosition();
    if (!pos) {
      setError(t('household.use_my_location'));
      return;
    }
    try {
      const updated = await api.patch<CollectorMe>('/collector/me', { lat: pos.lat, lng: pos.lng });
      setMe(updated);
      load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  if (!ready) return <div className="app"><main className="app-main"><Loading /></main></div>;

  return (
    <div className="app">
      <header className="topbar">
        <div className="titles">
          <h1>{t('collector.route_title')}</h1>
          <p className="sub">{route ? t('collector.route_hint') : ''}</p>
        </div>
        <button type="button" className="btn-icon" aria-label={t('household.use_my_location')} onClick={useMyLocation}>
          <Icon name="pin" />
        </button>
      </header>
      <main className="app-main">
        {error ? <Note tone="err">{error}</Note> : null}
        <div ref={containerRef} className="map" style={{ minHeight: 280 }} aria-label={t('common.map')} />

        {route ? (
          <>
            <div className="chips">
              <Badge tone="mint" icon="map">{route.stop_count} {t('collector.stop', { n: '' }).trim()}</Badge>
              <Badge tone="plain" icon="clock">{route.total_distance_km} km</Badge>
              <Badge tone={route.engine === 'osrm' ? 'mint' : 'muted'} icon="truck">
                {route.engine === 'osrm' ? t('collector.engine_osrm') : t('collector.engine_straight')}
              </Badge>
            </div>

            {route.stop_count === 0 ? (
              <section className="card stack-sm center">
                <p className="sub">{t('collector.route_empty')}</p>
                <LinkButton href="/home/" icon="arrow-left">{t('common.home')}</LinkButton>
              </section>
            ) : (
              route.zones.map((zone) => {
                const color = ZONE_COLORS[(zone.zone - 1) % ZONE_COLORS.length];
                return (
                  <section key={zone.zone} className="card stack-sm">
                    <div className="between">
                      <p className="strong" style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
                        <span style={{ width: 12, height: 12, borderRadius: '50%', background: color, display: 'inline-block' }} />
                        {t('collector.zone', { n: zone.zone })}
                      </p>
                      <span className="caption">{zone.distance_km} km · {zone.engine === 'osrm' ? 'OSRM' : 'straight-line'}</span>
                    </div>
                    {zone.stops.map((stop) => (
                      <div key={stop.request_id} className="list-row">
                        <span className="list-icon"><Icon name="pin" size={20} /></span>
                        <div className="grow">
                          <p className="strong">{t('collector.stop', { n: stop.sequence })}</p>
                          <p className="caption">{itemsText(stop.items, t)}</p>
                        </div>
                        <LinkButton href={`/verify/?id=${encodeURIComponent(stop.request_id)}`} className="btn-inline" icon="scan">
                          {t('collector.go_verify')}
                        </LinkButton>
                      </div>
                    ))}
                  </section>
                );
              })
            )}
            <p className="caption center">{t('common.demo_data')}</p>
          </>
        ) : !error ? <Loading /> : null}
      </main>
      <TabBar items={tabs} />
    </div>
  );
}
