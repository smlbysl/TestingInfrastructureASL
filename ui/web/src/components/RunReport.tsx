import React, { useMemo, useState } from 'react';
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronRight, Download, FileText, SkipForward, XCircle } from 'lucide-react';
import { ResizableRightPanel } from './ResizableRightPanel';
import { fill, useT } from '../i18n';

/** GET /api/runs satırı. */
export interface RunInfo {
  id: string;
  station: string;
  variant?: string;
  started: string | null;
  finished: string | null;
  summary: Record<string, number>;
  running: boolean;
  has_report?: boolean;
  has_results?: boolean;
}
/** GET /api/runs/<koşu>/report. */
export interface RunReportData {
  run: RunInfo;
  tests: {
    name: string;
    result: string;
    spec: null | Record<string, string>;
    begin: string | null;
    end: string | null;
    duration_s: number | null;
    rx: number;
    tx: number;
  }[];
  errors: string;
}

interface Props {
  runs: RunInfo[];
  run: string;
  report: RunReportData | null;
  onSelectRun: (id: string) => void;
  fileUrl: (name: string) => string;
  /** asl-report ile report.html (+ doors/*.csv, test_report.docx) oluşturur */
  onMakeReport?: () => Promise<unknown>;
}

const RESULT_CLASS: Record<string, string> = {
  PASSED: 'text-emerald-500',
  FAILED: 'text-rose-500',
  ERROR: 'text-amber-500',
  SKIPPED: 'text-slate-400',
};
const short = (name: string) =>
  name.includes('::') ? (name.split('/').pop() || name).split('::').slice(-2).join('::') : name.split('.').slice(-2).join('.');
const reqs = (spec: null | Record<string, string>) =>
  (spec?.requirements || '')
    .split(';')
    .map((r) => r.trim())
    .filter(Boolean);

/** Rapor sekmesi (canlı mod): bir koşunun klasöründen (traffic.csv sınır satırları, spec.csv, errors.log). */
export const RunReport: React.FC<Props> = ({ runs, run, report, onSelectRun, fileUrl, onMakeReport }) => {
  const t = useT();
  const tt = (s: string, v: Record<string, string | number>) => fill(t(s), v);
  const [filter, setFilter] = useState('ALL');
  const [selected, setSelected] = useState('');
  const [showErrors, setShowErrors] = useState(false);
  const [making, setMaking] = useState(false);
  const info = runs.find((r) => r.id === run);
  const tests = report?.tests ?? [];
  const count = (r: string) => tests.filter((x) => x.result === r).length;

  const rows = useMemo(() => {
    const out: { req: string; test: RunReportData['tests'][number] }[] = [];
    for (const x of tests) {
      if (filter !== 'ALL' && x.result !== filter) continue;
      const rs = reqs(x.spec);
      (rs.length ? rs : ['—']).forEach((req) => out.push({ req, test: x }));
    }
    return out.sort((a, b) => (a.req === '—' ? 1 : b.req === '—' ? -1 : a.req.localeCompare(b.req)));
  }, [tests, filter]);

  const coverage = useMemo(() => {
    const by: Record<string, string[]> = {};
    for (const x of tests) for (const r of reqs(x.spec)) (by[r] ||= []).push(x.result);
    const all = Object.keys(by);
    return { all: all.length, passed: all.filter((r) => by[r].every((v) => v === 'PASSED')).length };
  }, [tests]);

  const exportCsv = () => {
    const lines = ['requirement,tc_id,test,type,result,duration_s,rx,tx'];
    for (const { req, test: x } of rows)
      lines.push([req, x.spec?.id || '', x.name, x.spec?.type || '', x.result, x.duration_s ?? '', x.rx, x.tx].map((v) => `"${String(v).replace(/"/g, '""')}"`).join(','));
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8' }));
    a.download = `trace_matrix_${run}.csv`;
    a.click();
  };

  const sel = tests.find((x) => x.name === selected);
  const kpi = 'p-3.5 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131A27]';

  return (
    <div className="flex-1 flex min-h-0 overflow-hidden">
      <main className="flex-1 min-w-0 flex flex-col min-h-0 overflow-hidden">
        <div className="px-4 min-h-10 py-1.5 border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101622] flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5 shrink-0 text-xs">
          <div className="flex items-center gap-2 min-w-0">
            <span className="text-slate-400">{t('Koşu')}</span>
            <select
              value={run}
              onChange={(e) => onSelectRun(e.target.value)}
              className="px-2 py-1 font-mono text-[11px] rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] text-slate-800 dark:text-slate-200 max-w-[300px]"
            >
              {runs.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.id}
                  {r.running ? ` (${t('sürüyor')})` : ''} · {Object.entries(r.summary || {}).map(([k, v]) => `${v} ${k}`).join(', ') || '—'}
                </option>
              ))}
            </select>
            <select
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              className="px-2 py-1 font-mono text-[11px] rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] text-slate-800 dark:text-slate-200"
            >
              {['ALL', 'PASSED', 'FAILED', 'ERROR', 'SKIPPED'].map((s) => (
                <option key={s} value={s}>
                  {s === 'ALL' ? t('Tümü') : s}
                </option>
              ))}
            </select>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {run && info?.has_report && (
              <a href={fileUrl('report.html')} target="_blank" rel="noreferrer" className="px-2 py-1 rounded border border-sky-300 dark:border-sky-700 font-semibold text-[11px] text-sky-700 dark:text-sky-300 hover:bg-sky-50 dark:hover:bg-sky-950/40 flex items-center gap-1">
                <FileText className="w-3 h-3" /> {t('Raporu aç')}
              </a>
            )}
            {run && onMakeReport && (
              <button
                type="button"
                disabled={making || !!info?.running || info?.has_results === false}
                title={info?.has_results === false ? t('Bu koşuda results.jsonl yok: rapor oluşturulamaz') : 'asl-report'}
                onClick={async () => {
                  setMaking(true);
                  try {
                    await onMakeReport();
                  } finally {
                    setMaking(false);
                  }
                }}
                className="px-2 py-1 rounded border border-slate-200 dark:border-slate-700 text-[11px] text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 flex items-center gap-1"
              >
                <FileText className="w-3 h-3" /> {making ? t('Oluşturuluyor…') : info?.has_report ? t('Raporu yenile') : t('Rapor oluştur')}
              </button>
            )}
            {run &&
              ['traffic.csv', 'errors.log', 'spec.csv'].map((f) => (
                <a key={f} href={fileUrl(f)} target="_blank" rel="noreferrer" className="px-2 py-1 rounded border border-slate-200 dark:border-slate-700 font-mono text-[11px] text-sky-600 dark:text-sky-400 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center gap-1">
                  <FileText className="w-3 h-3" /> {f}
                </a>
              ))}
            <button type="button" onClick={exportCsv} disabled={!rows.length} className="px-2 py-1 rounded border border-slate-200 dark:border-slate-700 text-[11px] text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 flex items-center gap-1">
              <Download className="w-3 h-3" /> trace_matrix.csv
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-auto p-5">
          {!report ? (
            <div className="text-xs text-slate-400">{runs.length ? t('Koşu yükleniyor…') : t('Henüz koşu yok: logs klasöründe traffic.csv olan bir koşu klasörü bulunamadı.')}</div>
          ) : (
            <div className="min-w-[660px] space-y-5">
              <div className="text-[11px] font-mono text-slate-500">
                {report.run.station}
                {report.run.variant ? ` · variant ${report.run.variant}` : ''} · {report.run.started || '—'} → {report.run.finished || (report.run.running ? t('sürüyor') : '—')}
              </div>
              <div className="grid grid-cols-6 gap-3 font-mono tabular-nums">
                <div className={kpi}>
                  <div className="text-[11px] text-slate-400">{t('Toplam Test')}</div>
                  <div className="text-xl font-bold text-slate-900 dark:text-white mt-0.5">{tests.length}</div>
                </div>
                <div className={kpi}>
                  <div className="text-[11px] text-slate-400 flex items-center gap-1"><CheckCircle2 className="w-3.5 h-3.5 text-emerald-500" />PASSED</div>
                  <div className="text-xl font-bold text-emerald-500 mt-0.5">{count('PASSED')}</div>
                </div>
                <div className={kpi}>
                  <div className="text-[11px] text-slate-400 flex items-center gap-1"><XCircle className="w-3.5 h-3.5 text-rose-500" />FAILED</div>
                  <div className="text-xl font-bold text-rose-500 mt-0.5">{count('FAILED')}</div>
                </div>
                <div className={kpi}>
                  <div className="text-[11px] text-slate-400 flex items-center gap-1"><AlertTriangle className="w-3.5 h-3.5 text-amber-500" />ERROR</div>
                  <div className="text-xl font-bold text-amber-500 mt-0.5">{count('ERROR')}</div>
                </div>
                <div className={kpi}>
                  <div className="text-[11px] text-slate-400 flex items-center gap-1"><SkipForward className="w-3.5 h-3.5 text-slate-400" />SKIPPED</div>
                  <div className="text-xl font-bold text-slate-600 dark:text-slate-300 mt-0.5">{count('SKIPPED')}</div>
                </div>
                <div className={kpi}>
                  <div className="text-[11px] text-slate-400">{t('Gereksinim')}</div>
                  <div className="text-xl font-bold text-slate-900 dark:text-white mt-0.5">
                    {coverage.passed}<span className="text-xs text-slate-400">/{coverage.all}</span>
                  </div>
                </div>
              </div>

              <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131A27] overflow-hidden">
                <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2">
                  <h2 className="text-sm font-semibold text-slate-900 dark:text-white">{t('Gereksinim İzlenebilirlik Matrisi')}</h2>
                  <span className="text-xs font-mono text-slate-400">spec.csv · traffic.csv</span>
                </div>
                <table className="w-full text-left border-collapse text-xs font-mono tabular-nums">
                  <thead className="bg-slate-50 dark:bg-[#101622] border-b border-slate-200 dark:border-slate-800 text-slate-500 dark:text-slate-400">
                    <tr>
                      <th className="py-2.5 px-4 font-medium">{t('Gereksinim')}</th>
                      <th className="py-2.5 px-4 font-medium">TC ID</th>
                      <th className="py-2.5 px-4 font-medium">{t('Test Adı')}</th>
                      <th className="py-2.5 px-4 font-medium">{t('Tür')}</th>
                      <th className="py-2.5 px-4 font-medium text-right">RX / TX</th>
                      <th className="py-2.5 px-4 font-medium text-right">{t('Süre')}</th>
                      <th className="py-2.5 px-4 font-medium text-right">{t('Sonuç')}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200/70 dark:divide-slate-800/70">
                    {rows.map(({ req, test: x }, i) => (
                      <tr key={`${req}-${x.name}-${i}`} onClick={() => setSelected(x.name)} className={`cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800/30 ${selected === x.name ? 'bg-sky-500/10' : ''}`}>
                        <td className="py-2 px-4 text-slate-900 dark:text-white">{req}</td>
                        <td className="py-2 px-4 text-sky-600 dark:text-sky-400">{x.spec?.id || '—'}</td>
                        <td className="py-2 px-4 text-slate-700 dark:text-slate-200 truncate max-w-[300px]" title={x.name}>{short(x.name)}</td>
                        <td className="py-2 px-4 text-slate-500">{x.spec?.type || '—'}</td>
                        <td className="py-2 px-4 text-right text-slate-500">{x.rx} / {x.tx}</td>
                        <td className="py-2 px-4 text-right text-slate-500">{x.duration_s != null ? `${x.duration_s.toFixed(2)} s` : '—'}</td>
                        <td className={`py-2 px-4 text-right font-semibold ${RESULT_CLASS[x.result] || 'text-slate-400'}`}>{x.result || '…'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131A27]">
                <button type="button" onClick={() => setShowErrors((v) => !v)} className="w-full px-4 py-3 flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
                  {showErrors ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
                  errors.log
                  <span className="text-xs font-normal text-slate-400">{report.errors.trim() ? tt('{n} satır', { n: report.errors.trim().split('\n').length }) : t('boş')}</span>
                </button>
                {showErrors && report.errors.trim() && (
                  <pre className="px-4 pb-4 max-h-80 overflow-auto text-[11px] font-mono text-rose-500 whitespace-pre-wrap">{report.errors}</pre>
                )}
              </div>
            </div>
          )}
        </div>
      </main>

      <ResizableRightPanel title={t('Test ayrıntısı')} subtitle={sel ? short(sel.name) : undefined} defaultWidth={340}>
        <div className="flex-1 overflow-y-auto p-4 text-xs space-y-3">
          {!sel ? (
            <div className="text-slate-400">{t('Matriste bir satır seçin.')}</div>
          ) : (
            <>
              <div className="font-mono text-[11px] text-slate-500 break-all">{sel.name}</div>
              <div className={`font-mono font-semibold ${RESULT_CLASS[sel.result] || ''}`}>{sel.result}</div>
              <table className="w-full font-mono text-[11px]">
                <tbody>
                  {[
                    ['begin', sel.begin],
                    ['end', sel.end],
                    ['duration', sel.duration_s != null ? `${sel.duration_s} s` : ''],
                    ['rx / tx', `${sel.rx} / ${sel.tx}`],
                    ...Object.entries(sel.spec || {}).filter(([k]) => k !== 'test' && k !== 'result'),
                  ].map(([k, v]) => (
                    <tr key={String(k)} className="border-b border-slate-100 dark:border-slate-800/60 last:border-0 align-top">
                      <td className="py-1 pr-2 text-slate-400 whitespace-nowrap">{k}</td>
                      <td className="py-1 text-slate-900 dark:text-white break-words">{v || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
        </div>
      </ResizableRightPanel>
    </div>
  );
};
