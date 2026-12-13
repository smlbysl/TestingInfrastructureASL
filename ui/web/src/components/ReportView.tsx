import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  ChevronDown,
  ClipboardList,
  Download,
  FileSpreadsheet,
  Filter,
  SkipForward,
  XCircle,
} from 'lucide-react';
import { RuleViolation, TestCaseSpec, VariantId } from '../types/bench';
import { ResizableRightPanel } from './ResizableRightPanel';
import { useT } from '../i18n';

interface ReportViewProps {
  tests: TestCaseSpec[];
  violations: RuleViolation[];
  stationId: string;
  variant: VariantId;
}

export const ReportView: React.FC<ReportViewProps> = ({
  tests,
  violations,
  stationId,
  variant,
}) => {
  const t = useT();
  const [selectedTestId, setSelectedTestId] = useState<string>(tests[0]?.id || '');
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [openMenu, setOpenMenu] = useState<'report' | 'filter' | null>(null);
  const menuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setOpenMenu(null);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, []);

  const passedCount = tests.filter((t) => t.status === 'passed').length;
  const failedCount = tests.filter((t) => t.status === 'FAILED').length;
  const errorCount = tests.filter((t) => t.status === 'ERROR').length;
  const skippedCount = tests.filter((t) => t.status === 'skipped').length;

  const filteredTests =
    statusFilter === 'ALL' ? tests : tests.filter((t) => t.status === statusFilter);

  const selectedTest = tests.find((t) => t.id === selectedTestId) || tests[0];

  const handleExportReportJson = () => {
    const report = {
      generatedAt: new Date().toISOString(),
      station: stationId,
      variant,
      summary: {
        total: tests.length,
        passed: passedCount,
        failed: failedCount,
        error: errorCount,
        skipped: skippedCount,
        ruleViolations: violations.length,
      },
      tests: tests.map((t) => ({
        tcId: t.tcId,
        name: t.name,
        requirements: t.requirements,
        phase: t.phase,
        status: t.status,
        durationSec: t.durationSec ?? null,
        steps: t.steps,
      })),
    };
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `report_${stationId}_variant_${variant}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleExportTraceMatrix = () => {
    const header = 'Requirement,TC_ID,Test_Name,Phase,Status\n';
    const rows = tests
      .map((t) => `"${t.requirements.join('; ')}",${t.tcId},${t.name},${t.phase},${t.status}`)
      .join('\n');
    const blob = new Blob([header + rows], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `trace_matrix_${stationId}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="flex flex-1 min-h-0 overflow-hidden bg-slate-50 dark:bg-[#0B0F17] relative">
      {/* Main Report Canvas */}
      <main className="flex-1 min-w-0 flex flex-col min-h-0 overflow-hidden">
        {/* Clean IDE Menu Bar */}
        <div
          ref={menuRef}
          className="px-4 h-10 border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101622] flex items-center justify-between gap-4 shrink-0 relative z-20"
        >
          <div className="flex items-center gap-1 text-xs">
            {/* RAPOR DROPDOWN */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setOpenMenu((m) => (m === 'report' ? null : 'report'))}
                className={`px-2.5 py-1.5 rounded flex items-center gap-1.5 font-medium transition-colors whitespace-nowrap ${
                  openMenu === 'report'
                    ? 'bg-slate-100 dark:bg-slate-800 text-sky-600 dark:text-sky-400'
                    : 'text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800/70'
                }`}
              >
                <ClipboardList className="w-3.5 h-3.5 text-sky-500" />
                <span>{t("Rapor")}</span>
                <ChevronDown className="w-3 h-3 text-slate-400" />
              </button>

              {openMenu === 'report' && (
                <div className="absolute left-0 top-full mt-1 w-60 rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] shadow-xl py-1.5 z-50 text-xs">
                  <button
                    type="button"
                    onClick={() => {
                      handleExportReportJson();
                      setOpenMenu(null);
                    }}
                    className="w-full px-3 py-1.5 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center justify-between"
                  >
                    <span className="flex items-center gap-2">
                      <Download className="w-3.5 h-3.5 text-sky-500" />
                      {t("report.json İndir")}
                    </span>
                    <span className="font-mono text-[10px] text-slate-400">.json</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      handleExportTraceMatrix();
                      setOpenMenu(null);
                    }}
                    className="w-full px-3 py-1.5 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center justify-between"
                  >
                    <span className="flex items-center gap-2">
                      <FileSpreadsheet className="w-3.5 h-3.5 text-emerald-500" />
                      {t("trace_matrix.csv İndir")}
                    </span>
                    <span className="font-mono text-[10px] text-slate-400">.csv</span>
                  </button>
                </div>
              )}
            </div>

            {/* DURUM FİLTRE DROPDOWN */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setOpenMenu((m) => (m === 'filter' ? null : 'filter'))}
                className={`px-2.5 py-1.5 rounded flex items-center gap-1.5 font-medium transition-colors whitespace-nowrap ${
                  openMenu === 'filter'
                    ? 'bg-slate-100 dark:bg-slate-800 text-sky-600 dark:text-sky-400'
                    : 'text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800/70'
                }`}
              >
                <Filter className="w-3.5 h-3.5 text-slate-400" />
                <span>Durum: {statusFilter === 'ALL' ? t("Tümü") : statusFilter}</span>
                <ChevronDown className="w-3 h-3 text-slate-400" />
              </button>

              {openMenu === 'filter' && (
                <div className="absolute left-0 top-full mt-1 w-44 rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] shadow-xl py-1.5 z-50 text-xs">
                  {(['ALL', 'passed', 'FAILED', 'ERROR', 'skipped'] as const).map((st) => (
                    <button
                      key={st}
                      type="button"
                      onClick={() => {
                        setStatusFilter(st);
                        setOpenMenu(null);
                      }}
                      className="w-full px-3 py-1.5 text-left font-mono text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center justify-between"
                    >
                      <span>{st === 'ALL' ? t("Tümü") : st}</span>
                      {statusFilter === st && <Check className="w-3.5 h-3.5 text-sky-500" />}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0 text-[11px] font-mono text-slate-400">
            <span className="hidden sm:inline">
              results/&lt;run&gt;/ · {stationId} · Var {variant}
            </span>
          </div>
        </div>

        <div className="flex-1 overflow-auto p-5">
          <div className="min-w-[660px] space-y-5">
            {/* Summary KPI Row */}
            <div className="grid grid-cols-5 gap-3 font-mono tabular-nums">
              <div className="p-3.5 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131A27]">
                <div className="text-[11px] text-slate-400">{t("Toplam Test")}</div>
                <div className="text-xl font-bold text-slate-900 dark:text-white mt-0.5">
                  {tests.length}
                </div>
              </div>
              <div className="p-3.5 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131A27]">
                <div className="text-[11px] text-slate-400 flex items-center gap-1">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500" />
                  Passed
                </div>
                <div className="text-xl font-bold text-emerald-500 mt-0.5">{passedCount}</div>
              </div>
              <div className="p-3.5 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131A27]">
                <div className="text-[11px] text-slate-400 flex items-center gap-1">
                  <XCircle className="w-3.5 h-3.5 text-rose-500" />
                  FAILED
                </div>
                <div className="text-xl font-bold text-rose-500 mt-0.5">{failedCount}</div>
              </div>
              <div className="p-3.5 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131A27]">
                <div className="text-[11px] text-slate-400 flex items-center gap-1">
                  <AlertTriangle className="w-3.5 h-3.5 text-amber-500" />
                  ERROR
                </div>
                <div className="text-xl font-bold text-amber-500 mt-0.5">{errorCount}</div>
              </div>
              <div className="p-3.5 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131A27]">
                <div className="text-[11px] text-slate-400 flex items-center gap-1">
                  <SkipForward className="w-3.5 h-3.5 text-slate-400" />
                  {t("Skipped / İhlal")}
                </div>
                <div className="text-xl font-bold text-slate-600 dark:text-slate-300 mt-0.5">
                  {skippedCount} <span className="text-xs text-rose-400">/ {violations.length}</span>
                </div>
              </div>
            </div>

            {/* Traceability Matrix Table */}
            <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131A27] overflow-hidden">
              <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                  {t("Gereksinim İzlenebilirlik Matrisi (trace_matrix.csv)")}
                </h2>
                <span className="text-xs font-mono text-slate-400">
                  report.json · results.jsonl · live.jsonl · report.html · traffic.csv
                </span>
              </div>
              <table className="w-full text-left border-collapse text-xs font-mono tabular-nums">
                <thead className="bg-slate-50 dark:bg-[#101622] border-b border-slate-200 dark:border-slate-800 text-slate-500 dark:text-slate-400">
                  <tr>
                    <th className="py-2.5 px-4 font-medium">{t("Gereksinim")}</th>
                    <th className="py-2.5 px-4 font-medium">TC ID</th>
                    <th className="py-2.5 px-4 font-medium">{t("Test Adı")}</th>
                    <th className="py-2.5 px-4 font-medium">{t("Faz")}</th>
                    <th className="py-2.5 px-4 font-medium text-right">{t("Adım")}</th>
                    <th className="py-2.5 px-4 font-medium text-right">{t("Süre")}</th>
                    <th className="py-2.5 px-4 font-medium text-right">{t("Sonuç")}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200/70 dark:divide-slate-800/70">
                  {filteredTests.map((t) => {
                    const isSel = selectedTest?.id === t.id;
                    return (
                      <tr
                        key={t.id}
                        onClick={() => setSelectedTestId(t.id)}
                        className={`cursor-pointer transition-colors ${
                          isSel
                            ? 'bg-sky-500/10'
                            : 'hover:bg-slate-50 dark:hover:bg-slate-800/30'
                        }`}
                      >
                        <td className="py-2.5 px-4 text-sky-600 dark:text-sky-400">
                          {t.requirements.join(', ')}
                        </td>
                        <td className="py-2.5 px-4 font-semibold text-slate-900 dark:text-white">
                          {t.tcId}
                        </td>
                        <td className="py-2.5 px-4 text-slate-600 dark:text-slate-300">{t.name}</td>
                        <td className="py-2.5 px-4 text-slate-500">{t.phase}</td>
                        <td className="py-2.5 px-4 text-right text-slate-500">
                          {t.steps.length}
                        </td>
                        <td className="py-2.5 px-4 text-right text-slate-400">
                          {t.durationSec ? `${t.durationSec.toFixed(2)}s` : '--'}
                        </td>
                        <td className="py-2.5 px-4 text-right font-semibold">
                          <span
                            className={
                              t.status === 'passed'
                                ? 'text-emerald-600 dark:text-emerald-400'
                                : t.status === 'FAILED'
                                  ? 'text-rose-600 dark:text-rose-400'
                                  : t.status === 'ERROR'
                                    ? 'text-amber-500'
                                    : 'text-slate-400'
                            }
                          >
                            {t.status}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </main>

      {/* Resizable & Pinnable Right Drawer: Selected Test Evidence & Checks */}
      <ResizableRightPanel
        title={selectedTest ? `Kanıt Özeti: ${selectedTest.tcId}` : t("Rapor Detayı")}
        subtitle={selectedTest ? `${selectedTest.file} · ${selectedTest.phase}` : undefined}
        icon={<ClipboardList className="w-4 h-4 text-sky-500" />}
        defaultWidth={360}
      >
        {selectedTest && (
          <div className="flex-1 overflow-y-auto p-4 space-y-4 text-xs">
            <div className="p-3 rounded-md border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0B0F17] space-y-1.5">
              <div className="font-semibold text-slate-900 dark:text-white">
                {selectedTest.title}
              </div>
              <p className="text-slate-500 dark:text-slate-400 leading-relaxed">
                {selectedTest.description}
              </p>
              <div className="pt-1 flex items-center justify-between font-mono text-[11px]">
                <span className="text-sky-600 dark:text-sky-400">
                  {selectedTest.requirements.join(', ')}
                </span>
                <span className="font-bold">{selectedTest.status}</span>
              </div>
            </div>

            <div className="space-y-2">
              <div className="font-semibold text-slate-800 dark:text-slate-200">
                {t("Adımlar ve Doğrulama Kayıtları")} ({selectedTest.steps.length})
              </div>
              {selectedTest.steps.map((s) => (
                <div
                  key={s.id}
                  className="p-2.5 rounded border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0B0F17] space-y-1.5"
                >
                  <div className="flex items-center justify-between font-mono">
                    <span className="font-semibold text-slate-900 dark:text-white">
                      STEP {s.index}: {s.title}
                    </span>
                    <span
                      className={
                        s.status === 'passed'
                          ? 'text-emerald-500'
                          : s.status === 'FAILED'
                            ? 'text-rose-500'
                            : 'text-amber-500'
                      }
                    >
                      {s.status}
                    </span>
                  </div>
                  {s.checks.map((c) => (
                    <div
                      key={c.id}
                      className="pl-2 border-l-2 border-slate-300 dark:border-slate-700 font-mono text-[11px] text-slate-600 dark:text-slate-300"
                    >
                      {c.what}: beklenen <span className="text-slate-400">{c.expected}</span> →{' '}
                      <span
                        className={
                          c.result === 'passed' ? 'text-emerald-500' : 'text-rose-500 font-semibold'
                        }
                      >
                        {c.actual}
                      </span>
                    </div>
                  ))}
                </div>
              ))}
            </div>
          </div>
        )}
      </ResizableRightPanel>
    </div>
  );
};
