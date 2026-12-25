'use client';

import { useCallback, useEffect, useState } from 'react';
import { errorMessage, formatDate } from '@eco/api-client';
import { Button, Loading, Note, useI18n } from '@eco/ui';
import { PortalShell } from '@/components/Shell';
import { api, downloadExport, qs, todayIso, usePortalGuard } from '@/lib/portal';

interface DistrictRow {
  district: string; wards: number; households: number; requests: number;
  credited_pickups: number; unmatched_requests: number;
}
interface WardRow {
  district: string; ward: string; suppressed: boolean;
  households: number | null; requests: number | null; credited_pickups: number | null;
  unmatched_requests: number | null; held_pickups: number | null; last_pickup: string | null;
}
interface CoverageReport {
  report: string; generated_at: string; period: { from: string; to: string };
  method_note: string; suppression_min: number; districts: DistrictRow[]; wards: WardRow[];
  suppressed_wards: number; record_hash: string;
}

export default function CouncilPage() {
  const ready = usePortalGuard(['council', 'admin']);
  return (
    <PortalShell title="Waste coverage" subtitle="Collection activity and gaps by ward. Small groups are hidden.">
      {ready ? <CoverageBody /> : <Loading />}
    </PortalShell>
  );
}

function CoverageBody() {
  const { t } = useI18n();
  const [from, setFrom] = useState(todayIso(-90));
  const [to, setTo] = useState(todayIso());
  const [report, setReport] = useState<CoverageReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async (f: string, d: string) => {
    setBusy(true);
    setError(null);
    try {
      setReport(await api.get<CoverageReport>(`/reports/coverage${qs({ date_from: f, date_to: d })}`));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    load(from, to);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function exportFile(format: 'csv' | 'pdf') {
    setExportError(null);
    try {
      await downloadExport(`/reports/coverage/export${qs({ date_from: from, date_to: to, format })}`, `ecochain-coverage-${from}-${to}.${format}`);
    } catch (err) {
      setExportError(errorMessage(err));
    }
  }

  return (
    <>
      {error ? <Note tone="err">{error}</Note> : null}
      {exportError ? <Note tone="err">{exportError}</Note> : null}

      <section className="card stack-sm">
        <div className="grid3">
          <label className="field">
            {t('portal.from')}
            <input className="input" type="date" value={from} max={to} onChange={(e) => setFrom(e.target.value)} />
          </label>
          <label className="field">
            {t('portal.to')}
            <input className="input" type="date" value={to} min={from} onChange={(e) => setTo(e.target.value)} />
          </label>
        </div>
        <div className="row" style={{ gap: 12, flexWrap: 'wrap' }}>
          <Button icon="map" disabled={busy} onClick={() => load(from, to)}>{t('portal.apply')}</Button>
          <Button variant="secondary" icon="list" onClick={() => exportFile('csv')}>{t('portal.export_csv')}</Button>
          <Button variant="secondary" icon="list" onClick={() => exportFile('pdf')}>{t('portal.export_pdf')}</Button>
        </div>
      </section>

      {!report ? (busy ? <Loading /> : null) : (
        <>
          <section className="card stack-sm">
            <h2>{t('portal.coverage_district')}</h2>
            {report.districts.length === 0 ? <p className="sub">—</p> : (
              <div className="table-wrap">
                <table className="eco">
                  <thead>
                    <tr>
                      <th>{t('portal.district')}</th><th>{t('portal.coverage_wards')}</th><th>{t('portal.households')}</th>
                      <th>{t('portal.requests')}</th><th>{t('portal.credited_pickups')}</th><th>{t('portal.unmatched')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.districts.map((d) => (
                      <tr key={d.district}>
                        <td className="strong">{d.district}</td><td>{d.wards}</td><td>{d.households}</td>
                        <td>{d.requests}</td><td>{d.credited_pickups}</td><td>{d.unmatched_requests}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="card stack-sm">
            <h2>{t('portal.coverage_wards')}</h2>
            <p className="caption">{report.suppressed_wards} {t('portal.suppressed')} · {t('portal.suppressed')}: ≥ {report.suppression_min} {t('portal.households')}</p>
            <div className="table-wrap">
              <table className="eco">
                <thead>
                  <tr>
                    <th>{t('portal.district')}</th><th>{t('portal.coverage_wards')}</th><th>{t('portal.households')}</th>
                    <th>{t('portal.requests')}</th><th>{t('portal.credited_pickups')}</th><th>{t('portal.unmatched')}</th>
                    <th>{t('portal.held')}</th><th>{t('portal.last_pickup')}</th>
                  </tr>
                </thead>
                <tbody>
                  {report.wards.map((w) => (
                    <tr key={`${w.district}-${w.ward}`}>
                      <td>{w.district}</td>
                      <td className="strong">{w.ward}</td>
                      {w.suppressed ? (
                        <td colSpan={6}><span className="badge amber">{t('portal.suppressed')}</span></td>
                      ) : (
                        <>
                          <td>{w.households}</td><td>{w.requests}</td><td>{w.credited_pickups}</td>
                          <td>{w.unmatched_requests}</td><td>{w.held_pickups}</td>
                          <td>{w.last_pickup ? formatDate(w.last_pickup) : '—'}</td>
                        </>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="card stack-sm">
            <p className="strong">{t('portal.method_note')}</p>
            <p className="caption">{report.method_note}</p>
            <p className="code-box" style={{ fontSize: 12, letterSpacing: 0.5, minHeight: 0, padding: '10px 12px', wordBreak: 'break-all' }}>{report.record_hash}</p>
          </section>
        </>
      )}
    </>
  );
}
