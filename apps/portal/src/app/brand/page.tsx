'use client';

import { useCallback, useEffect, useState } from 'react';
import {
  errorMessage, formatDate, formatKg, formatRs, type WasteType,
} from '@eco/api-client';
import { Button, Loading, Note, useI18n } from '@eco/ui';
import { PortalShell } from '@/components/Shell';
import { api, downloadExport, qs, todayIso, usePortalGuard } from '@/lib/portal';

interface EstimatedGroup {
  material: string; category: string; district: string; month: string; suppressed: boolean;
  households: number | null; transactions: number | null; estimated_kg: number | null;
}
interface WeighedGroup {
  material: string; category: string; district: string; month: string; suppressed: boolean;
  collectors: number | null; sales: number | null; weighed_kg: number | null; value_lkr: number | null;
}
interface RecoveryReport {
  report: string; generated_at: string; period: { from: string; to: string };
  filters: { district: string | null; material: string | null };
  method_note: string; suppression_min: number;
  estimated: { source: string; groups: EstimatedGroup[]; totals: { estimated_kg: number; transactions: number }; suppressed_groups: number };
  weighed: { source: string; groups: WeighedGroup[]; totals: { weighed_kg: number; value_lkr: number }; suppressed_groups: number };
  record_hash: string;
}

export default function BrandPage() {
  const ready = usePortalGuard(['brand', 'council', 'admin']);
  return (
    <PortalShell title="Recovery report" subtitle="Anonymous recovery data for EPR reporting. Estimated and weighed weights are kept separate.">
      {ready ? <RecoveryBody /> : <Loading />}
    </PortalShell>
  );
}

function RecoveryBody() {
  const { t } = useI18n();
  const [from, setFrom] = useState(todayIso(-90));
  const [to, setTo] = useState(todayIso());
  const [district, setDistrict] = useState('');
  const [material, setMaterial] = useState('');
  const [types, setTypes] = useState<WasteType[]>([]);
  const [report, setReport] = useState<RecoveryReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  const load = useCallback(async (f: string, d: string, dist: string, mat: string) => {
    setBusy(true);
    setError(null);
    try {
      const res = await api.get<RecoveryReport>(`/reports/recovery${qs({ date_from: f, date_to: d, district: dist || undefined, material: mat || undefined })}`);
      setReport(res);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    api.get<WasteType[]>('/waste-types').then(setTypes).catch(() => undefined);
    load(from, to, '', '');
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function exportFile(format: 'csv' | 'pdf') {
    setExportError(null);
    try {
      await downloadExport(
        `/reports/recovery/export${qs({ date_from: from, date_to: to, district: district || undefined, material: material || undefined, format })}`,
        `ecochain-recovery-${from}-${to}.${format}`,
      );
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
          <label className="field">
            {t('portal.district')}
            <input className="input" value={district} onChange={(e) => setDistrict(e.target.value)} placeholder="Colombo" list="eco-districts" />
            <datalist id="eco-districts">
              {['Colombo', 'Gampaha', 'Kalutara', 'Kandy', 'Galle', 'Matara', 'Jaffna'].map((d) => <option key={d} value={d} />)}
            </datalist>
          </label>
          <label className="field">
            {t('portal.material')}
            <select className="input" value={material} onChange={(e) => setMaterial(e.target.value)}>
              <option value="">{t('portal.all')}</option>
              {types.map((wt) => <option key={wt.code} value={wt.code}>{wt.name}</option>)}
            </select>
          </label>
        </div>
        <div className="row" style={{ gap: 12, flexWrap: 'wrap' }}>
          <Button icon="chart" disabled={busy} onClick={() => load(from, to, district, material)}>{t('portal.apply')}</Button>
          <Button variant="secondary" icon="list" onClick={() => exportFile('csv')}>{t('portal.export_csv')}</Button>
          <Button variant="secondary" icon="list" onClick={() => exportFile('pdf')}>{t('portal.export_pdf')}</Button>
        </div>
      </section>

      {!report ? (busy ? <Loading /> : null) : (
        <>
          <section className="grid3">
            <div className="stat">
              <p className="caption">{t('portal.estimated_kg')} · {report.period.from} → {report.period.to}</p>
              <p className="strong" style={{ fontSize: 26 }}>{formatKg(report.estimated.totals.estimated_kg)}</p>
              <p className="caption">{report.estimated.totals.transactions} {t('portal.transactions')} · {report.estimated.suppressed_groups} {t('portal.suppressed')}</p>
            </div>
            <div className="stat">
              <p className="caption">{t('portal.weighed_kg')} · {t('portal.weighed_title')}</p>
              <p className="strong" style={{ fontSize: 26 }}>{formatKg(report.weighed.totals.weighed_kg)}</p>
              <p className="caption">{formatRs(report.weighed.totals.value_lkr)} · {report.weighed.suppressed_groups} {t('portal.suppressed')}</p>
            </div>
            <div className="stat">
              <p className="caption">{t('portal.suppressed')}</p>
              <p className="strong" style={{ fontSize: 26 }}>≥ {report.suppression_min} {t('portal.households')}</p>
              <p className="caption">{t('portal.record_hash')}</p>
            </div>
          </section>

          <section className="card stack-sm">
            <h2>{t('portal.estimated_title')}</h2>
            <p className="caption">{t('portal.estimated_title')} — {report.estimated.source}. {t('portal.suppressed')}: {t('portal.hidden_cell')}.</p>
            {report.estimated.groups.length === 0 ? <p className="sub">—</p> : (
              <div className="table-wrap">
                <table className="eco">
                  <thead>
                    <tr>
                      <th>{t('portal.district')}</th><th>{t('portal.material')}</th><th>{t('portal.month')}</th>
                      <th>{t('portal.households')}</th><th>{t('portal.transactions')}</th><th>{t('portal.estimated_kg')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.estimated.groups.map((g) => (
                      <tr key={`${g.district}-${g.material}-${g.month}`}>
                        <td>{g.district}</td>
                        <td>{g.material}<br /><span className="caption">{g.category}</span></td>
                        <td>{g.month}</td>
                        {g.suppressed ? (
                          <td colSpan={3}><span className="badge amber">{t('portal.suppressed')}</span></td>
                        ) : (
                          <>
                            <td>{g.households}</td>
                            <td>{g.transactions}</td>
                            <td>{g.estimated_kg}</td>
                          </>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="card stack-sm">
            <h2>{t('portal.weighed_title')}</h2>
            <p className="caption">{report.weighed.source}. {t('portal.weighed_title')} — never merged with {t('portal.estimated_kg').toLowerCase()}.</p>
            {report.weighed.groups.length === 0 ? <p className="sub">—</p> : (
              <div className="table-wrap">
                <table className="eco">
                  <thead>
                    <tr>
                      <th>{t('portal.district')}</th><th>{t('portal.material')}</th><th>{t('portal.month')}</th>
                      <th>{t('portal.collectors')}</th><th>{t('portal.sales')}</th><th>{t('portal.weighed_kg')}</th><th>{t('portal.value_lkr')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.weighed.groups.map((g) => (
                      <tr key={`${g.district}-${g.material}-${g.month}`}>
                        <td>{g.district}</td>
                        <td>{g.material}<br /><span className="caption">{g.category}</span></td>
                        <td>{g.month}</td>
                        {g.suppressed ? (
                          <td colSpan={4}><span className="badge amber">{t('portal.suppressed')}</span></td>
                        ) : (
                          <>
                            <td>{g.collectors}</td>
                            <td>{g.sales}</td>
                            <td>{g.weighed_kg}</td>
                            <td>{formatRs(g.value_lkr)}</td>
                          </>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="card stack-sm">
            <p className="strong">{t('portal.method_note')}</p>
            <p className="caption">{report.method_note}</p>
            <p className="caption">{t('portal.record_hash')} · {formatDate(report.generated_at)}</p>
            <p className="code-box" style={{ fontSize: 12, letterSpacing: 0.5, minHeight: 0, padding: '10px 12px', wordBreak: 'break-all' }}>{report.record_hash}</p>
          </section>
        </>
      )}
    </>
  );
}
