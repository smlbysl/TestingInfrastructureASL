import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Circle,
  Code2,
  ExternalLink,
  FileCode2,
  Folder,
  FolderOpen,
  Loader2,
  Play,
  ShieldCheck,
  SkipForward,
  Terminal,
  XCircle,
} from 'lucide-react';
import { TestCaseSpec, TestResultStatus, VariantId } from '../types/bench';
import { ResizableRightPanel } from './ResizableRightPanel';
import { DefinedConditions, TestProperties } from './TestProperties';
import { fill, useT } from '../i18n';
import { copyText, MenuItem, useContextMenu } from './ContextMenu';
import { TestRules } from './TestRules';
import { PyCode, testRange } from '../lib/pycode';
import type { ServerRules } from '../live';

interface TestsStepsViewProps {
  /** Canlı modda proje kökü: "VS Code'da aç" vscode://file/<kök>/<dosya>:<satır> açar. */
  projectRoot?: string;
  /** Canlı modda projede tanımlı ön koşullar ve olaylar. */
  conditions?: DefinedConditions;
  /** Canlı mod: dekoratörler yazılınca testleri yeniden topla. */
  onTestsChanged?: () => void;
  tests: TestCaseSpec[];
  variant: VariantId;
  runOwner: 'idle' | 'ui' | 'vscode';
  strictMode: boolean;
  liveStreamLines: string[];
  onToggleStrictMode: () => void;
  /** Canlı projede --asl-strict yok (v2.3). */
  hideStrict?: boolean;
  onRunTest: (testId: string) => void;
  onRunFile: (fileName: string) => void;
  onRunAll: () => void;
  onSimulateVsCodeRun: () => void;
  onUpdateTestCode: (testId: string, code: string) => void;
  onUpdateTestMeta: (testId: string, patch: Partial<TestCaseSpec>) => void;
  onShowInTrace?: (timeSec: number) => void;
  /** Canlı: projenin kuralları (GET /api/rules); seçili testte geçerli olanlar ve sonuçları gösterilir. */
  ruleInfo?: ServerRules | null;
}

export const TestsStepsView: React.FC<TestsStepsViewProps> = ({
  tests,
  variant,
  runOwner,
  strictMode,
  liveStreamLines,
  projectRoot,
  conditions,
  onTestsChanged,
  onShowInTrace,
  onToggleStrictMode,
  hideStrict,
  onRunTest,
  onRunFile,
  onRunAll,
  onSimulateVsCodeRun,
  onUpdateTestCode,
  onUpdateTestMeta,
  ruleInfo,
}) => {
  const t = useT();
  // canlı çıktı: yeni satır gelince en alta kaydır
  const consoleRef = React.useRef<HTMLDivElement | null>(null);
  React.useEffect(() => {
    const el = consoleRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [liveStreamLines.length]);
  const [selectedTestId, setSelectedTestId] = useState<string>(tests[0]?.id || '');
  const [expandedFiles, setExpandedFiles] = useState<Record<string, boolean>>(() => {
    const map: Record<string, boolean> = {};
    tests.forEach((t) => {
      map[t.file] = true;
    });
    return map;
  });
  const [centerTab, setCenterTab] = useState<'steps' | 'code'>('steps');
  const [wholeFile, setWholeFile] = useState(false);
  const [vscodeNotice, setVscodeNotice] = useState<string | null>(null);
  const [openMenu, setOpenMenu] = useState<'run' | null>(null);
  const [ctxMenu, openCtx] = useContextMenu();
  const [editRequest, setEditRequest] = useState<{ kind: 'test' | 'suite'; n: number } | null>(null);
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

  const groupedByFile = useMemo(() => {
    const groups: Record<string, TestCaseSpec[]> = {};
    tests.forEach((t) => {
      if (!groups[t.file]) groups[t.file] = [];
      groups[t.file].push(t);
    });
    return groups;
  }, [tests]);

  const activeTest = tests.find((t) => t.id === selectedTestId) || tests[0];

  const renderStatusIcon = (status: TestResultStatus) => {
    switch (status) {
      case 'passed':
        return <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500 shrink-0" />;
      case 'FAILED':
        return <XCircle className="w-3.5 h-3.5 text-rose-500 shrink-0" />;
      case 'ERROR':
        return <AlertTriangle className="w-3.5 h-3.5 text-amber-500 shrink-0" />;
      case 'running':
        return <Loader2 className="w-3.5 h-3.5 text-sky-500 animate-spin shrink-0" />;
      case 'skipped':
        return <SkipForward className="w-3.5 h-3.5 text-slate-400 shrink-0" />;
      default:
        return <Circle className="w-3.5 h-3.5 text-slate-400 shrink-0" />;
    }
  };

  void onUpdateTestCode; void onUpdateTestMeta;
  const busy = runOwner !== 'idle';
  const vscodeAt = (file: string, line?: number) => handleJumpToVsCode(line ? `${file}:${line}` : file);
  const testMenu = (tc: TestCaseSpec): MenuItem[] => [
    { label: t('Bu testi koş'), icon: <Play className="w-3 h-3" />, disabled: busy, hint: busy ? t('Bir koşu sürüyor') : undefined, onClick: () => onRunTest(tc.id) },
    { label: t('Dosyayı koş'), disabled: busy, onClick: () => onRunFile(tc.file) },
    'sep',
    {
      label: t('Testi düzenle'),
      disabled: !tc.asl || busy,
      hint: !tc.asl ? t('Yalnızca canlı projede') : busy ? t('Koşu sürerken dosyalar kilitli') : undefined,
      onClick: () => {
        setSelectedTestId(tc.id);
        setEditRequest((p) => ({ kind: 'test', n: (p?.n ?? 0) + 1 }));
      },
    },
    {
      label: t("Suite'i düzenle"),
      disabled: !tc.asl || !tc.className || busy,
      onClick: () => {
        setSelectedTestId(tc.id);
        setEditRequest((p) => ({ kind: 'suite', n: (p?.n ?? 0) + 1 }));
      },
    },
    { label: t('Kodu göster'), onClick: () => { setSelectedTestId(tc.id); setCenterTab('code'); } },
    { label: t("VS Code'da aç"), onClick: () => vscodeAt(tc.file, tc.line) },
    'sep',
    { label: t('Test adını kopyala'), onClick: () => copyText(tc.name) },
    { label: t('pytest kimliğini kopyala'), onClick: () => copyText(tc.id) },
    { label: t('Gereksinimleri kopyala'), disabled: !tc.requirements.length, onClick: () => copyText(tc.requirements.join(', ')) },
  ];
  const fileMenu = (fileName: string): MenuItem[] => [
    { label: t('Dosyayı koş'), icon: <Play className="w-3 h-3" />, disabled: busy, onClick: () => onRunFile(fileName) },
    { label: t("VS Code'da aç"), onClick: () => vscodeAt(fileName) },
    'sep',
    { label: t('Dosya yolunu kopyala'), onClick: () => copyText(fileName) },
    { label: t('Hepsini kapat'), onClick: () => setExpandedFiles({}) },
  ];
  const handleJumpToVsCode = (fileLine: string) => {
    if (projectRoot && fileLine) {
      window.open(`vscode://file/${projectRoot.replace(/\\/g, '/')}/${fileLine}`, '_blank');
      return;
    }
    setVscodeNotice(`${t('VS Code komutu')}: code --goto ${fileLine}`);
    setTimeout(() => setVscodeNotice(null), 2800);
  };

  const strictIssues = useMemo(() => {
    if (!activeTest || !strictMode) return [];
    const issues: string[] = [];
    if (!activeTest.description || activeTest.description.length < 15) {
      issues.push(t("Description çok kısa (en az 15 karakter)"));
    }
    if (activeTest.requirements.length === 0) {
      issues.push(t('En az 1 SRS gereksinimi (@spec requirements) gerekli'));
    }
    if (activeTest.steps.some((s) => s.checks.length === 0) && activeTest.status !== 'skipped') {
      issues.push(t("Her adımda en az 1 check/verify/measure kaydı olmalı"));
    }
    return issues;
  }, [activeTest, strictMode]);

  return (
    <div className="flex flex-1 min-h-0 overflow-hidden bg-slate-50 dark:bg-[#0B0F17]">
      {ctxMenu}
      {/* Left Sidebar: Pytest File -> Class -> Test Case Hierarchy */}
      <aside className="w-[290px] shrink-0 border-r border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101622] flex flex-col min-h-0">
        <div className="px-3.5 h-10 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2 shrink-0">
          <span className="text-xs font-semibold text-slate-900 dark:text-white flex items-center gap-1.5">
            <FolderOpen className="w-3.5 h-3.5 text-sky-500" />
            {t("Test Ağacı (pytest)")}
          </span>
          <span className="text-[11px] font-mono text-slate-400 tabular-nums">
            {tests.length} test
          </span>
        </div>

        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {Object.entries(groupedByFile).map(([fileName, fileTests]) => {
            const expanded = !!expandedFiles[fileName];
            return (
              <div key={fileName} className="select-none">
                <div
                  className="group flex items-center gap-1.5 px-2 py-1.5 rounded-md hover:bg-slate-100 dark:hover:bg-slate-800/60"
                  onContextMenu={(e) => openCtx(e, fileMenu(fileName), fileName)}
                >
                  <button
                    type="button"
                    onClick={() =>
                      setExpandedFiles((prev) => ({ ...prev, [fileName]: !prev[fileName] }))
                    }
                    className="p-0.5 text-slate-400"
                  >
                    {expanded ? (
                      <ChevronDown className="w-3.5 h-3.5" />
                    ) : (
                      <ChevronRight className="w-3.5 h-3.5" />
                    )}
                  </button>
                  {expanded ? (
                    <FolderOpen className="w-4 h-4 text-sky-500 shrink-0" />
                  ) : (
                    <Folder className="w-4 h-4 text-sky-500 shrink-0" />
                  )}
                  <span className="text-xs font-mono font-semibold text-slate-800 dark:text-slate-200 flex-1 truncate">
                    {fileName}
                  </span>
                  <button
                    type="button"
                    disabled={runOwner !== 'idle'}
                    onClick={() => onRunFile(fileName)}
                    title={`${t('Dosyayı koş')}: ${fileName}`}
                    className="opacity-0 group-hover:opacity-100 p-1 text-slate-400 hover:text-emerald-500 disabled:opacity-30"
                  >
                    <Play className="w-3 h-3" />
                  </button>
                </div>

                {expanded && (
                  <div className="ml-5 pl-2.5 border-l border-slate-200 dark:border-slate-800 mt-0.5 space-y-0.5">
                    {fileTests.map((tc) => {
                      const isSel = activeTest?.id === tc.id;
                      const wrongVariant = tc.runsOn ? !tc.runsOn.includes(variant) : !!tc.variantOnly && tc.variantOnly !== variant;
                      return (
                        <button
                          key={tc.id}
                          type="button"
                          onClick={() => setSelectedTestId(tc.id)}
                          onContextMenu={(e) => {
                            setSelectedTestId(tc.id);
                            openCtx(e, testMenu(tc), tc.id);
                          }}
                          title={wrongVariant ? fill(t('variant {v}: bu test atlanır (@variant: {w})'), { v: variant, w: tc.variantText ?? tc.variantOnly ?? '' }) : undefined}
                          className={`${wrongVariant ? 'opacity-45 ' : ''}w-full text-left px-2 py-1.5 rounded-md flex items-start gap-2 transition-colors ${
                            isSel
                              ? 'bg-sky-500/15 text-slate-900 dark:text-white'
                              : 'hover:bg-slate-100 dark:hover:bg-slate-800/60 text-slate-600 dark:text-slate-300'
                          }`}
                        >
                          <div className="mt-0.5">{renderStatusIcon(tc.status)}</div>
                          <div className="min-w-0 flex-1">
                            <div className="text-xs font-mono font-medium truncate">
                              {tc.tcId} · {tc.name}
                            </div>
                            <div className="text-[11px] font-mono text-slate-400 truncate">
                              {[
                                tc.className,
                                tc.requirements.join(', '),
                                tc.variantText || tc.variantOnly ? `@variant ${tc.variantText ?? tc.variantOnly}${wrongVariant ? ' (skip)' : ''}` : '',
                              ].filter(Boolean).join(' · ')}
                            </div>
                          </div>
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </aside>

      {/* Center Pane: Clean IDE Menu Bar + Steps/Code Viewport + Live Stream */}
      <main className="flex-1 min-w-0 flex flex-col min-h-0 overflow-hidden">
        {activeTest && (
          <>
            {/* Clean IDE-Style Menu Bar */}
            <div
              ref={menuRef}
              className="px-4 h-10 border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101622] flex items-center justify-between gap-3 shrink-0 relative z-20"
            >
              <div className="flex items-center gap-1 text-xs">
                {/* KOŞUM DROPDOWN */}
                <div className="relative">
                  <button
                    type="button"
                    onClick={() => setOpenMenu((m) => (m === 'run' ? null : 'run'))}
                    className={`px-2.5 py-1.5 rounded flex items-center gap-1.5 font-medium transition-colors whitespace-nowrap ${
                      openMenu === 'run'
                        ? 'bg-slate-100 dark:bg-slate-800 text-sky-600 dark:text-sky-400'
                        : 'text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800/70'
                    }`}
                  >
                    <Play className="w-3.5 h-3.5 text-sky-500" />
                    <span>{t("Koşum")}</span>
                    <ChevronDown className="w-3 h-3 text-slate-400" />
                  </button>

                  {openMenu === 'run' && (
                    <div className="absolute left-0 top-full mt-1 w-64 rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] shadow-xl py-1.5 z-50 text-xs">
                      <button
                        type="button"
                        disabled={runOwner !== 'idle'}
                        onClick={() => {
                          onRunTest(activeTest.id);
                          setOpenMenu(null);
                        }}
                        className="w-full px-3 py-1.5 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 flex items-center justify-between gap-2"
                      >
                        <span className="flex items-center gap-2">
                          <Play className="w-3.5 h-3.5 text-sky-500" />
                          {t("Seçili Testi Çalıştır")}
                        </span>
                        <span className="font-mono text-[10px] text-slate-400">
                          {activeTest.tcId}
                        </span>
                      </button>

                      <button
                        type="button"
                        disabled={runOwner !== 'idle'}
                        onClick={() => {
                          onRunFile(activeTest.file);
                          setOpenMenu(null);
                        }}
                        className="w-full px-3 py-1.5 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 flex items-center justify-between gap-2"
                      >
                        <span className="truncate">{t("Dosyayı Koş")} ({activeTest.file})</span>
                      </button>

                      <button
                        type="button"
                        disabled={runOwner !== 'idle'}
                        onClick={() => {
                          onRunAll();
                          setOpenMenu(null);
                        }}
                        className="w-full px-3 py-1.5 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 flex items-center justify-between gap-2"
                      >
                        <span>{t("Tüm Testleri Koş")}</span>
                        <span className="font-mono text-[10px] text-slate-400">
                          {tests.length}
                        </span>
                      </button>

                      <div className="my-1 border-t border-slate-200 dark:border-slate-800" />

                      <button
                        type="button"
                        disabled={runOwner !== 'idle'}
                        onClick={() => {
                          onSimulateVsCodeRun();
                          setOpenMenu(null);
                        }}
                        className="w-full px-3 py-1.5 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 flex items-center justify-between gap-2"
                      >
                        <span className="flex items-center gap-2">
                          <Terminal className="w-3.5 h-3.5 text-slate-400" />
                          {t("VS Code Akışı İzle")}
                        </span>
                        <span className="font-mono text-[10px] text-slate-400">traffic.csv</span>
                      </button>

                      {!hideStrict && <div className="my-1 border-t border-slate-200 dark:border-slate-800" />}

                      {!hideStrict && <button
                        type="button"
                        onClick={() => {
                          onToggleStrictMode();
                          setOpenMenu(null);
                        }}
                        className="w-full px-3 py-1.5 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center justify-between gap-2"
                      >
                        <span className="font-mono">{t("--asl-strict Modu")}</span>
                        {strictMode && <Check className="w-3.5 h-3.5 text-sky-500" />}
                      </button>}
                    </div>
                  )}
                </div>

                <div className="h-4 w-px bg-slate-200 dark:bg-slate-800 mx-1" />

                <button
                  type="button"
                  onClick={() => setCenterTab('steps')}
                  className={`px-2.5 py-1.5 rounded font-medium transition-colors whitespace-nowrap ${
                    centerTab === 'steps'
                      ? 'bg-sky-500/10 text-sky-600 dark:text-sky-400'
                      : 'text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
                  }`}
                >
                  {t("Adımlar ve Kontroller")}
                </button>
                <button
                  type="button"
                  onClick={() => setCenterTab('code')}
                  className={`px-2.5 py-1.5 rounded font-medium transition-colors flex items-center gap-1.5 whitespace-nowrap ${
                    centerTab === 'code'
                      ? 'bg-sky-500/10 text-sky-600 dark:text-sky-400'
                      : 'text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
                  }`}
                >
                  <Code2 className="w-3.5 h-3.5" />
                  {t("Python Kodu (salt okunur)")}
                </button>
              </div>

              <div className="flex items-center gap-2.5 min-w-0">
                {vscodeNotice && (
                  <span className="text-[11px] font-mono text-sky-500 truncate">{vscodeNotice}</span>
                )}
                <span className="text-[11px] font-mono text-slate-400 truncate hidden lg:inline">
                  {activeTest.tcId} · {activeTest.file}::{activeTest.name}
                  {activeTest.durationSec !== undefined
                    ? ` (${activeTest.durationSec.toFixed(2)}s)`
                    : ''}
                </span>
                <button
                  type="button"
                  disabled={runOwner !== 'idle'}
                  onClick={() => onRunAll()}
                  title={t('Tüm Testleri Koş')}
                  className="px-2.5 py-1 text-xs font-medium rounded border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 transition-colors flex items-center gap-1 whitespace-nowrap shrink-0"
                >
                  <Play className="w-3 h-3 text-sky-500" />
                  Run all
                </button>
                <button
                  type="button"
                  disabled={runOwner !== 'idle'}
                  onClick={() => onRunTest(activeTest.id)}
                  title={t('Seçili Testi Çalıştır')}
                  className="px-2.5 py-1 text-xs font-medium rounded bg-sky-600 hover:bg-sky-500 disabled:opacity-40 text-white transition-colors flex items-center gap-1 whitespace-nowrap shrink-0"
                >
                  <Play className="w-3 h-3" />
                  {runOwner === 'vscode' ? 'VS Code' : 'Run'}
                </button>
              </div>
            </div>

            {/* Hardware Single-Owner Banner when VS Code owns the run */}
            {runOwner === 'vscode' && (
              <div className="px-4 py-1.5 bg-amber-500/10 border-b border-amber-500/30 text-xs text-amber-600 dark:text-amber-300 shrink-0">
                {t("Donanım şu an")} <strong>VS Code (pytest --station)</strong> sürecine bağlı. Arayüz{' '}
                <code className="font-mono">logs/runs/&lt;koşu&gt;/traffic.csv</code> {t("akışını salt-okunur takip ediyor.")}
              </div>
            )}

            {/* Center Viewport with horizontal pan support when right panel expands */}
            {centerTab === 'steps' ? (
              <div className="flex-1 overflow-auto p-5">
                <div className="min-w-[620px] space-y-4">
                  {strictMode && strictIssues.length > 0 && (
                    <div className="p-3 rounded-md border border-amber-500/40 bg-amber-500/10 text-xs text-amber-600 dark:text-amber-300 space-y-1">
                      <div className="font-semibold flex items-center gap-1.5">
                        <ShieldCheck className="w-4 h-4" />
                        {t("--asl-strict Uyarıları")}
                      </div>
                      {strictIssues.map((iss, idx) => (
                        <div key={idx}>• {iss}</div>
                      ))}
                    </div>
                  )}

                  {activeTest.asl && <TestRules test={activeTest} info={ruleInfo ?? null} variant={String(variant)} onShowInTrace={onShowInTrace} />}
                  {activeTest.asl && activeTest.steps.length === 0 && (
                    <div className="p-4 rounded-md border border-dashed border-slate-300 dark:border-slate-700 text-xs text-slate-500 dark:text-slate-400 space-y-1">
                      <div>
                        {t("Sonuç")}: <span className="font-mono text-slate-900 dark:text-white">{activeTest.status}</span>
                        {activeTest.durationSec !== undefined ? ` · ${Number(activeTest.durationSec).toFixed(2)} s` : ''}
                      </div>
                      <div>{t("Bu test için adım ya da doğrulama kaydı yok. Adımlar, doğrulamalar ve kural ihlalleri test bitince koşunun results.jsonl dosyasından gelir; testin mesajları Trace & Messages sekmesinde.")}</div>
                    </div>
                  )}
                  {activeTest.steps.map((step) => (
                    <div
                      key={step.id}
                      className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131A27] overflow-hidden"
                    >
                      <div className="px-4 py-2.5 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between gap-3">
                        <div className="flex items-center gap-2.5 min-w-0">
                          {renderStatusIcon(step.status)}
                          <span className="text-xs font-mono text-slate-400">STEP {step.label ?? step.index}</span>
                          <span className="text-sm font-semibold text-slate-900 dark:text-white truncate">
                            {step.label === '—' ? t(step.title) : step.title}
                          </span>
                          {step.durationSec !== undefined && (
                            <span className="text-[11px] font-mono text-slate-400">{step.durationSec.toFixed(3)} s</span>
                          )}
                          <span className="text-xs font-mono text-sky-600 dark:text-sky-400">
                            {step.requirements.join(', ')}
                          </span>
                        </div>

                        {step.fileLine && <button
                          type="button"
                          onClick={() => handleJumpToVsCode(step.fileLine)}
                          className="text-[11px] font-mono text-slate-400 hover:text-sky-500 flex items-center gap-1 shrink-0"
                          title={t("VS Code'da satıra git")}
                        >
                          {step.fileLine}
                          <ExternalLink className="w-3 h-3" />
                        </button>}
                      </div>

                      {step.checks.length > 0 ? (
                        <table className="w-full text-left border-collapse text-xs font-mono tabular-nums">
                          <thead className="bg-slate-50 dark:bg-[#101622] text-[11px] text-slate-400 border-b border-slate-100 dark:border-slate-800">
                            <tr>
                              <th className="py-1.5 px-4 font-medium">{t("Kontrol (What)")}</th>
                              <th className="py-1.5 px-4 font-medium">{t("Beklenen")}</th>
                              <th className="py-1.5 px-4 font-medium">{t("Gerçekleşen")}</th>
                              <th className="py-1.5 px-4 font-medium text-right">{t("Zaman")}</th>
                              <th className="py-1.5 px-4 font-medium text-right">{t("Sonuç")}</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                            {step.checks.map((chk) => (
                              <tr key={chk.id}>
                                <td className="py-2 px-4 font-sans text-slate-800 dark:text-slate-200">
                                  {chk.what}
                                </td>
                                <td className="py-2 px-4 text-slate-500 dark:text-slate-400">
                                  {chk.expected}
                                </td>
                                <td className="py-2 px-4 text-slate-900 dark:text-white font-semibold">
                                  {chk.actual}
                                </td>
                                <td className="py-2 px-4 text-right text-slate-400">
                                  {onShowInTrace ? (
                                    <button
                                      type="button"
                                      onClick={() => onShowInTrace(chk.timeSec)}
                                      title={t("Bu anın trafiğini Trace sekmesinde göster (±0.5 s)")}
                                      className="hover:text-sky-400 hover:underline"
                                    >
                                      {chk.timeSec.toFixed(2)}s
                                    </button>
                                  ) : (
                                    `${chk.timeSec.toFixed(2)}s`
                                  )}
                                </td>
                                <td className="py-2 px-4 text-right">
                                  <span
                                    className={
                                      chk.result === 'passed'
                                        ? 'text-emerald-600 dark:text-emerald-400'
                                        : chk.result === 'ERROR'
                                          ? 'text-amber-500'
                                          : chk.result === 'WARN'
                                            ? 'text-slate-400'
                                            : 'text-rose-600 dark:text-rose-400'
                                    }
                                  >
                                    {chk.result.toUpperCase()}
                                  </span>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      ) : (
                        <div className="px-4 py-2.5 text-xs text-slate-400">
                          {t("Henüz check kaydı yok (test koşulduğunda doldurulur).")}
                        </div>
                      )}
                      {step.error && (
                        <div className="px-4 py-2 text-xs font-mono text-rose-500 border-t border-slate-100 dark:border-slate-800 whitespace-pre-wrap">
                          {step.error}
                        </div>
                      )}
                      {step.logs && step.logs.length > 0 && (
                        <details className="px-4 py-2 border-t border-slate-100 dark:border-slate-800 text-[11px] font-mono text-slate-500">
                          <summary className="cursor-pointer select-none">{t('Log')} ({step.logs.length})</summary>
                          {step.logs.map((l, i) => (
                            <div key={i} className={l.level === 'ERROR' ? 'text-rose-500' : l.level === 'WARNING' ? 'text-amber-500' : ''}>
                              {l.timeSec.toFixed(3)}s {l.level !== 'INFO' ? `${l.level} ` : ''}{l.text}
                            </div>
                          ))}
                        </details>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <div className="flex-1 min-h-0 flex flex-col bg-[#0D1117] text-slate-100 overflow-hidden">
                <div className="px-4 py-1.5 border-b border-slate-800 bg-[#0A0E14] flex items-center justify-between text-[11px] shrink-0">
                  <span className="text-slate-400">{t("Salt okunur: kod VS Code'da düzenlenir, arayüz dosyayı yalnızca gösterir.")}</span>
                  <span className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setWholeFile((w) => !w)}
                    className="px-2 py-0.5 rounded border border-slate-600 text-slate-300 hover:bg-slate-700/40"
                  >
                    {wholeFile ? t('Yalnızca bu test') : t('Tüm dosya')}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleJumpToVsCode(`${activeTest.file}:${activeTest.line ?? 1}`)}
                    className="px-2 py-0.5 rounded border border-sky-500/40 text-sky-400 hover:bg-sky-500/10 font-mono"
                  >
                    {t("VS Code'da aç ↗")}
                  </button>
                  </span>
                </div>
                {(() => {
                  const range = wholeFile ? null : testRange(activeTest.pythonCode, activeTest.line);
                  const code = range
                    ? activeTest.pythonCode.split('\n').slice(range.start - 1, range.end).join('\n')
                    : activeTest.pythonCode;
                  return code ? (
                    <PyCode code={code} first={range ? range.start : 1} />
                  ) : (
                    <div className="p-4 text-xs text-slate-500">{t('Kaynak okunamadı.')}</div>
                  );
                })()}
              </div>
            )}

            {/* Bottom Live Stream Console (results/<run>/live.jsonl & [asl] output) */}
            <div className="h-[168px] shrink-0 border-t border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0E131D] flex flex-col">
              <div className="px-4 py-1.5 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between text-xs">
                <div className="flex items-center gap-2 font-semibold text-slate-700 dark:text-slate-200">
                  <Terminal className="w-3.5 h-3.5 text-sky-500" />
                  {t("Canlı Test Çıktısı")} (logs/runs/&lt;koşu&gt;/traffic.csv)
                </div>
                <span className="font-mono text-[11px] text-slate-400">
                  {t('Kaynak')}: {runOwner === 'vscode' ? 'VS Code / terminal' : runOwner === 'ui' ? 'UI pytest' : t("Hazır")}
                </span>
              </div>
              <div ref={consoleRef} className="flex-1 overflow-auto p-3 font-mono text-xs space-y-1 tabular-nums">
                {liveStreamLines.map((line, i) => {
                  const isFail = line.includes('✘') || line.includes('FAILED') || line.includes('ERROR');
                  const isPass = line.includes('✔') || line.includes('passed');
                  return (
                    <div
                      key={i}
                      className={
                        isFail
                          ? 'text-rose-500 whitespace-nowrap'
                          : isPass
                            ? 'text-emerald-500 whitespace-nowrap'
                            : 'text-slate-500 dark:text-slate-300 whitespace-nowrap'
                      }
                    >
                      {line}
                    </div>
                  );
                })}
              </div>
            </div>
          </>
        )}
      </main>

      {/* Right Inspector: Resizable & Pinnable @spec & Ön Koşullar */}
      <ResizableRightPanel
        title={t("@spec & Ön Koşullar")}
        subtitle={activeTest ? [activeTest.tcId, activeTest.asl ? activeTest.level : activeTest.phase].filter(Boolean).join(' · ') : undefined}
        icon={<FileCode2 className="w-4 h-4 text-sky-500" />}
        defaultWidth={340}
      >
        {activeTest?.asl && (
          <TestProperties test={activeTest} tests={tests} conditions={conditions} projectRoot={projectRoot} onSelect={setSelectedTestId} locked={runOwner !== 'idle'} onSaved={onTestsChanged} editRequest={editRequest} />
        )}
        {activeTest && !activeTest.asl && (
          <div className="flex-1 overflow-y-auto p-4 space-y-4 text-xs">
            <div className="px-2.5 py-1.5 rounded border border-slate-200 dark:border-slate-700 text-[11px] text-slate-500 dark:text-slate-400">
              {t("@spec alanları test dosyasından okunur (salt okunur). Değiştirmek için VS Code'da düzenleyin.")}
            </div>
            <div>
              <label className="block text-slate-500 dark:text-slate-400 mb-1">
                {t("Test Başlığı")}
              </label>
              <input
                type="text"
                value={activeTest.title}
                readOnly
                className="w-full px-2.5 py-1.5 rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
              />
            </div>

            <div>
              <label className="block text-slate-500 dark:text-slate-400 mb-1">
                {t("Açıklama (Description)")}
              </label>
              <textarea
                rows={3}
                value={activeTest.description}
                readOnly
                className="w-full px-2.5 py-1.5 rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white resize-none"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">
                  {t("Gereksinimler")}
                </label>
                <input
                  type="text"
                  value={activeTest.requirements.join(', ')}
                  readOnly
                  className="w-full px-2.5 py-1.5 font-mono rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                />
              </div>
              <div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">
                  {t("Faz (Phase)")}
                </label>
                <select
                  value={activeTest.phase}
                  disabled
                  className="w-full px-2.5 py-1.5 font-mono rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                >
                  <option value="power-up">power-up</option>
                  <option value="operation">operation</option>
                  <option value="diagnostics">diagnostics</option>
                  <option value="bus">bus</option>
                  <option value="shutdown">shutdown</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3 font-mono text-[11px] pt-2 border-t border-slate-200 dark:border-slate-800">
              <div>
                <span className="text-slate-400">Level: </span>
                <span className="text-slate-900 dark:text-white">{activeTest.level}</span>
              </div>
              <div>
                <span className="text-slate-400">Technique: </span>
                <span className="text-slate-900 dark:text-white">{activeTest.technique}</span>
              </div>
            </div>

            <div className="pt-3 border-t border-slate-200 dark:border-slate-800 space-y-2">
              <div className="font-semibold text-slate-800 dark:text-slate-200">
                {t("Ön Koşullar (@precondition)")}
              </div>
              <div className="space-y-1.5">
                {activeTest.preconditions.map((pc, i) => (
                  <div
                    key={i}
                    className="px-2.5 py-1.5 rounded border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0B0F17] font-mono text-[11px] text-slate-700 dark:text-slate-200"
                  >
                    {pc}
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </ResizableRightPanel>
    </div>
  );
};
