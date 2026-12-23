import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Check,
  ChevronDown,
  Filter,
  Pause,
  Play,
  Plus,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  X,
} from 'lucide-react';
import {
  RuleDefinition,
  RuleSeverity,
  RuleSource,
  RuleState,
  RuleViolation,
} from '../types/bench';
import { ResizableRightPanel } from './ResizableRightPanel';
import { fill, useT } from '../i18n';
import { AddRuleDialog } from './AddRuleDialog';
import type { TestCaseSpec } from '../types/bench';

interface RulesViewProps {
  rules: RuleDefinition[];
  violations: RuleViolation[];
  onChangeRuleState: (ruleId: string, state: RuleState) => void;
  onAddRule: (rule: Omit<RuleDefinition, 'id' | 'violationCount'>) => void;
  onClearViolations: () => void;
  onShowInTrace?: (timeSec: number) => void;
  /** Seçili variant (canlı projede variant varsa). */
  variant?: string;
  variantError?: string;
  /** Canlı: kural kod olarak dosyaya yazılır (ortak kurallar, suite ya da test @rules). */
  liveAdd?: { tests: TestCaseSpec[]; commonSpec?: string; onWritten: (path: string) => void };
  /** Canlı: açık Bench'te kuralı askıya alma / izin verme. Bench kapalıysa düğmeler kapalıdır. */
  liveControl?: {
    open: boolean;
    suspended: string[];
    allowed: string[];
    onSuspend: (key: string, on: boolean) => void;
    onAllow: (key: string, on: boolean) => void;
  };
}

export const RulesView: React.FC<RulesViewProps> = ({
  rules,
  violations,
  onChangeRuleState,
  onAddRule,
  onClearViolations,
  onShowInTrace,
  variant,
  variantError,
  liveAdd,
  liveControl,
}) => {
  const t = useT();
  const isSuspended = (r: RuleDefinition) => (liveControl ? liveControl.suspended.includes(r.name) : r.state === 'suspended');
  const isAllowed = (r: RuleDefinition) => (liveControl ? liveControl.allowed.includes(r.name) : r.state === 'allowed');
  const [name, setName] = useState('');
  const [kind, setKind] = useState('Range');
  const [conditionText, setConditionText] = useState('');
  const [severity, setSeverity] = useState<RuleSeverity>('fail');
  const [source, setSource] = useState<RuleSource>('test');
  const [scopeFilter, setScopeFilter] = useState<'ALL' | RuleSource>('ALL');
  const [showAddModal, setShowAddModal] = useState(false);
  const [showLiveAdd, setShowLiveAdd] = useState(false);
  const [life, setLife] = useState<'test' | 'suite' | 'run'>('test');
  const [copied, setCopied] = useState(false);
  const [openMenu, setOpenMenu] = useState<'rules' | 'scope' | null>(null);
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

  const filteredRules = useMemo(() => {
    if (scopeFilter === 'ALL') return rules;
    return rules.filter((r) => r.source === scopeFilter);
  }, [rules, scopeFilter]);

  // Arayüz kural EKLEMEZ: kurallar kodda tanımlanır. Form, yapıştırılacak Python kodunu üretir.
  const ruleExpr = () => {
    const n = name.trim();
    const c = conditionText.trim() || 'msg.alan >= 0';
    const kw = `${n ? `name="${n}", ` : ''}severity="${severity}"`;
    switch (kind) {
      case 'Range': return `Range(status, "alan", 0, 100, ${kw})`;
      case 'InList': return `InList(status, "mode", [0, 1, 2], ${kw})`;
      case 'Counter': return `Counter(status, "messageCounter", step=1, wrap=256, ${kw})`;
      case 'Periodic': return `Periodic(status, 0.1, tolerance=0.2, ${kw})`;
      case 'NotReceived': return `NotReceived(fault_report, ${kw})`;
      case 'ReceivedWithin': return `ReceivedWithin(reply, 0.5, ${kw})`;
      default: return `${n || 'kural_adi'}  # @rule(severity="${severity}")\n#   def ${n || 'kural_adi'}(event):\n#       if ${c}: return "neden"`;
    }
  };
  const generatedCode = () => {
    const e = ruleExpr();
    if (life === 'run') return `# lib/project/rules.py ([tool.asl] rules): her testte, arayüzün Bench'inde de\ndef project_rules():\n    return [${e}]`;
    if (life === 'suite') return `# sınıfın her testinde\n@rules(${e})\nclass TestGroup: ...`;
    return `# yalnızca bu test (sonda kaldırılır)\n@rules(${e})\ndef test_x(bench): ...`;
  };
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await navigator.clipboard.writeText(generatedCode());
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  };
  void onAddRule; void onChangeRuleState; void source; void setSource;

  const renderSeverity = (sev: RuleSeverity) => {
    if (sev === 'fail') return <span className="text-rose-600 dark:text-rose-400">fail</span>;
    if (sev === 'error') return <span className="text-amber-600 dark:text-amber-400">error</span>;
    return <span className="text-slate-500 dark:text-slate-400">warn</span>;
  };

  const scopeLabel = (s: 'ALL' | RuleSource) => {
    if (s === 'default') return t("varsayılan (Bench)");
    if (s === 'project') return t("ortak (proje)");
    if (s === 'variant') return variant ? `variant ${variant}` : 'variant';
    if (s === 'test') return '@rules';
    if (s === 'DUT') return 'DUT';
    return t("Tüm Kapsamlar");
  };

  return (
    <div className="flex flex-1 min-h-0 overflow-hidden bg-slate-50 dark:bg-[#0B0F17]">
      {/* Left/Main: Clean IDE Menu Bar + Rules Table */}
      <main className="flex-1 min-w-0 flex flex-col min-h-0 overflow-hidden">
        <div
          ref={menuRef}
          className="px-4 h-10 border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101622] flex items-center justify-between gap-3 shrink-0 relative z-20"
        >
          <div className="flex items-center gap-1 text-xs">
            {/* KURALLAR MENU */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setOpenMenu((m) => (m === 'rules' ? null : 'rules'))}
                className={`px-2.5 py-1.5 rounded flex items-center gap-1.5 font-medium transition-colors whitespace-nowrap ${
                  openMenu === 'rules'
                    ? 'bg-slate-100 dark:bg-slate-800 text-sky-600 dark:text-sky-400'
                    : 'text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800/70'
                }`}
              >
                <ShieldCheck className="w-3.5 h-3.5 text-sky-500" />
                <span>{t("Kurallar")}</span>
                <ChevronDown className="w-3 h-3 text-slate-400" />
              </button>

              {openMenu === 'rules' && (
                <div className="absolute left-0 top-full mt-1 w-60 rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] shadow-xl py-1.5 z-50 text-xs">
                  <button
                    type="button"
                    onClick={() => {
                      if (liveAdd) setShowLiveAdd(true);
                      else setShowAddModal(true);
                      setOpenMenu(null);
                    }}
                    className="w-full px-3 py-1.5 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center justify-between"
                  >
                    <span className="flex items-center gap-2">
                      <Plus className="w-3.5 h-3.5 text-sky-500" />
                      {liveAdd ? t('Kural ekle...') : t("Kural kodu oluştur...")}
                    </span>
                    <span className="font-mono text-[10px] text-slate-400">{liveAdd ? t('→ koda yazar') : t("→ panoya")}</span>
                  </button>

                  <div className="my-1 border-t border-slate-200 dark:border-slate-800" />

                  <button
                    type="button"
                    onClick={() => {
                      onClearViolations();
                      setOpenMenu(null);
                    }}
                    className="w-full px-3 py-1.5 text-left text-rose-500 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center gap-2"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    {t("İhlalleri Temizle")} ({violations.length})
                  </button>
                </div>
              )}
            </div>

            {/* KAPSAM FİLTRE MENU */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setOpenMenu((m) => (m === 'scope' ? null : 'scope'))}
                className={`px-2.5 py-1.5 rounded flex items-center gap-1.5 font-medium transition-colors whitespace-nowrap ${
                  openMenu === 'scope'
                    ? 'bg-slate-100 dark:bg-slate-800 text-sky-600 dark:text-sky-400'
                    : 'text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800/70'
                }`}
              >
                <Filter className="w-3.5 h-3.5 text-slate-400" />
                <span>{t('Kapsam')}: {scopeLabel(scopeFilter)}</span>
                <ChevronDown className="w-3 h-3 text-slate-400" />
              </button>

              {openMenu === 'scope' && (
                <div className="absolute left-0 top-full mt-1 w-48 rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] shadow-xl py-1.5 z-50 text-xs">
                  {(['ALL', 'default', 'project', ...(variant ? (['variant'] as const) : []), 'test', 'DUT'] as const).map((sc) => (
                    <button
                      key={sc}
                      type="button"
                      onClick={() => {
                        setScopeFilter(sc);
                        setOpenMenu(null);
                      }}
                      className="w-full px-3 py-1.5 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center justify-between"
                    >
                      <span>{scopeLabel(sc)}</span>
                      {scopeFilter === sc && <Check className="w-3.5 h-3.5 text-sky-500" />}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="flex items-center gap-3 text-[11px] font-mono tabular-nums text-slate-400 shrink-0">
            <span>
              {t("Aktif:")} <strong className="text-slate-900 dark:text-white">{rules.filter((r) => r.state === 'active').length}</strong>
            </span>
            <span>
              {t("Askıda:")} <strong className="text-amber-500">{rules.filter(isSuspended).length}</strong>
            </span>
            <span>
              {t("İhlal:")} <strong className="text-rose-500">{violations.length}</strong>
            </span>
          </div>
        </div>

        <div className="flex-1 overflow-auto p-5">
          <div className="min-w-[660px] space-y-4">
            {variantError && (
              <div className="p-2 rounded border border-rose-500/40 bg-rose-500/10 text-rose-500 text-xs font-mono">
                variant {variant}: {variantError}
              </div>
            )}
            {/* Rules Table */}
            <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131A27] overflow-hidden">
              <table className="w-full text-left border-collapse text-xs">
                <thead className="bg-slate-50 dark:bg-[#101622] border-b border-slate-200 dark:border-slate-800 text-slate-500 dark:text-slate-400">
                  <tr>
                    <th className="py-2.5 px-4 font-medium">{t("Kural Adı")}</th>
                    <th className="py-2.5 px-4 font-medium">{t("Tür (Kind)")}</th>
                    <th className="py-2.5 px-4 font-medium">{t("Koşul")}</th>
                    <th className="py-2.5 px-4 font-medium">Severity</th>
                    <th className="py-2.5 px-4 font-medium">{t("Kaynak")}</th>
                    <th className="py-2.5 px-4 font-medium text-right">{t("İhlal")}</th>
                    <th className="py-2.5 px-4 font-medium text-right">{t("Durum (koddan)")}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200/70 dark:divide-slate-800/70">
                  {filteredRules.map((r) => (
                    <tr key={r.id} className={`hover:bg-slate-50 dark:hover:bg-slate-800/30 ${r.state === 'absent' ? 'opacity-45' : ''}`}>
                      <td className="py-2.5 px-4 font-mono font-semibold text-slate-900 dark:text-white">
                        {r.name}
                      </td>
                      <td className="py-2.5 px-4 font-mono text-sky-600 dark:text-sky-400">{r.kind}</td>
                      <td className="py-2.5 px-4 text-slate-600 dark:text-slate-300">{r.conditionText}</td>
                      <td className="py-2.5 px-4 font-mono">{renderSeverity(r.severity)}</td>
                      <td className="py-2.5 px-4 font-mono text-slate-500 dark:text-slate-400">{scopeLabel(r.source)}</td>
                      <td className="py-2.5 px-4 text-right font-mono tabular-nums font-semibold">
                        <span className={r.violationCount > 0 ? 'text-rose-500' : 'text-slate-400'}>
                          {r.violationCount}
                        </span>
                      </td>
                      <td className="py-2.5 px-4 text-right">
                        {r.state === 'absent' ? (
                          <span className="text-[11px] font-mono text-slate-400" title={fill(t("variant {v}: bu sinyal yok, kural denetlenmez"), { v: variant ?? '' })}>
                            {t('bu variant\'ta yok')}
                          </span>
                        ) : (
                        <div className="inline-flex items-center gap-1">
                          <button
                            type="button"
                            disabled={!!liveControl && !liveControl.open}
                            onClick={() => {
                              const on = !isSuspended(r);
                              if (liveControl) liveControl.onSuspend(r.name, on);
                              else onChangeRuleState(r.id, on ? 'suspended' : 'active');
                            }}
                            title={liveControl && !liveControl.open ? t("Bench açıkken askıya alınabilir. Kodda: with bench.rules.suspended(\"…\")") : isSuspended(r) ? t('Askıda: tıklayınca yeniden denetlenir') : t('Tıklayınca bu kural açık Bench kapanana kadar denetlenmez')}
                            className={`px-2 disabled:opacity-50 disabled:cursor-not-allowed py-1 text-[11px] font-mono rounded border transition-colors inline-flex items-center gap-1 ${
                              isSuspended(r)
                                ? 'border-amber-500/50 bg-amber-500/10 text-amber-500'
                                : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800'
                            }`}
                          >
                            {isSuspended(r) ? (
                              <>
                                <Play className="w-3 h-3" /> suspended
                              </>
                            ) : (
                              <>
                                <Pause className="w-3 h-3" /> active
                              </>
                            )}
                          </button>
                          <button
                            type="button"
                            disabled={!!liveControl && !liveControl.open}
                            onClick={() => {
                              const on = !isAllowed(r);
                              if (liveControl) liveControl.onAllow(r.name, on);
                              else onChangeRuleState(r.id, on ? 'allowed' : 'active');
                            }}
                            title={liveControl && !liveControl.open ? t("Bench açıkken izin verilebilir. Testte: @allow(\"…\")") : isAllowed(r) ? t('İzinli: ihlal yalnızca uyarı olur. Tıklayınca geri alınır') : t('Tıklayınca bu kuralın ihlali Bench kapanana kadar yalnızca uyarı olur')}
                            className={`px-2 disabled:opacity-50 disabled:cursor-not-allowed py-1 text-[11px] font-mono rounded border transition-colors ${
                              isAllowed(r)
                                ? 'border-sky-500/50 bg-sky-500/10 text-sky-500'
                                : 'border-slate-200 dark:border-slate-700 text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
                            }`}
                          >
                            allow
                          </button>
                        </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </main>

      {/* Resizable & Pinnable Right Drawer: Live Violations Timeline */}
      <ResizableRightPanel
        title={t("İhlal Kayıtları (Violations)")}
        subtitle={`${violations.length} ${t('kayıt')}`}
        icon={<ShieldAlert className="w-4 h-4 text-rose-500" />}
        defaultWidth={360}
        headerExtra={
          <button
            type="button"
            onClick={onClearViolations}
            className="text-xs text-slate-400 hover:text-rose-500 flex items-center gap-1"
          >
            <Trash2 className="w-3.5 h-3.5" />
            {t("Temizle")}
          </button>
        }
      >
        <div className="flex-1 overflow-y-auto p-3 space-y-2">
          {violations.length === 0 ? (
            <div className="p-6 text-center text-xs text-slate-400">
              {t("Aktif kural ihlali kaydedilmedi.")}
            </div>
          ) : (
            violations.map((v) => (
              <div
                key={v.id}
                className="p-3 rounded-md border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0B0F17] space-y-1 text-xs"
              >
                <div className="flex items-center justify-between font-mono tabular-nums">
                  <span className="font-semibold text-slate-900 dark:text-white flex items-center gap-1.5">
                    <AlertTriangle
                      className={`w-3.5 h-3.5 ${
                        v.severity === 'error'
                          ? 'text-amber-500'
                          : v.severity === 'warn'
                            ? 'text-slate-400'
                            : 'text-rose-500'
                      }`}
                    />
                    {v.ruleName}
                  </span>
                  <span className="text-slate-400">
                    t={v.timeSec.toFixed(2)}s · {v.severity}
                  </span>
                </div>
                <p className="text-slate-600 dark:text-slate-300 font-mono text-[11px]">
                  {v.message}
                </p>
                <div className="flex items-center justify-between text-[10px] font-mono pt-0.5">
                  <span className={v.testId ? 'text-violet-500 dark:text-violet-300' : 'text-slate-400'}>
                    {v.testId ? `test: ${v.testId}` : t("test dışı (Bench açık)")}
                  </span>
                  {onShowInTrace && (
                    <button
                      type="button"
                      onClick={() => onShowInTrace(v.timeSec)}
                      className="text-sky-600 dark:text-sky-400 hover:underline"
                    >
                      {t("Trace'te göster →")}
                    </button>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      </ResizableRightPanel>

      {showLiveAdd && liveAdd && (
        <AddRuleDialog
          tests={liveAdd.tests}
          commonSpec={liveAdd.commonSpec}
          onClose={() => setShowLiveAdd(false)}
          onWritten={(path) => {
            setShowLiveAdd(false);
            liveAdd.onWritten(path);
          }}
        />
      )}
      {/* Clean Modal for Adding Custom Rule */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/60 flex items-center justify-center p-4">
          <form
            onSubmit={handleSubmit}
            className="w-full max-w-md rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] p-5 space-y-3.5 shadow-2xl text-xs"
          >
            <div className="flex items-center justify-between border-b border-slate-200 dark:border-slate-800 pb-2.5">
              <span className="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-sky-500" />
                {t("Kural kodu oluştur (kurallar kodda tanımlanır)")}
              </span>
              <button
                type="button"
                onClick={() => setShowAddModal(false)}
                className="text-slate-400 hover:text-slate-200"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">{t("Kural Adı")}</label>
                <input
                  type="text"
                  required
                  placeholder={t("örn: voltage_min")}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="w-full px-2.5 py-1.5 font-mono rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                />
              </div>
              <div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">{t("Tür (Kind)")}</label>
                <select
                  value={kind}
                  onChange={(e) => setKind(e.target.value)}
                  className="w-full px-2.5 py-1.5 font-mono rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                >
                  <option value="Range">Range</option>
                  <option value="InList">InList</option>
                  <option value="Counter">Counter</option>
                  <option value="Periodic">Periodic</option>
                  <option value="NotReceived">NotReceived</option>
                  <option value="ReceivedWithin">ReceivedWithin</option>
                  <option value="rule">@rule</option>
                </select>
              </div>
            </div>

            <div>
              <label className="block text-slate-500 dark:text-slate-400 mb-1">{t("Koşul İfadesi")}</label>
              <input
                type="text"
                required
                placeholder={t("örn: voltage_in >= 24.0 while mode == 2")}
                value={conditionText}
                onChange={(e) => setConditionText(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">{t("Ömür")}</label>
                <select
                  value={life}
                  onChange={(e) => setLife(e.target.value as 'test' | 'suite' | 'run')}
                  className="w-full px-2.5 py-1.5 font-mono rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                >
                  <option value="test">{t("test (varsayılan)")}</option>
                  <option value="suite">{t("suite (sınıfın testleri)")}</option>
                  <option value="run">{t("ortak (her test, [tool.asl] rules)")}</option>
                </select>
              </div>
              <div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">Severity</label>
                <select
                  value={severity}
                  onChange={(e) => setSeverity(e.target.value as RuleSeverity)}
                  className="w-full px-2.5 py-1.5 font-mono rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                >
                  <option value="fail">fail</option>
                  <option value="error">error</option>
                  <option value="warn">warn</option>
                </select>
              </div>
            </div>

            <div>
              <label className="block text-slate-500 dark:text-slate-400 mb-1">{t("Üretilen kod (test dosyasına yapıştırın)")}</label>
              <pre className="px-2.5 py-2 rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-[11px] font-mono text-emerald-600 dark:text-emerald-300 whitespace-pre-wrap">{generatedCode()}</pre>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowAddModal(false)}
                className="px-3 py-1.5 rounded border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300"
              >
                {t("İptal")}
              </button>
              <button
                type="submit"
                className="px-3.5 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-white font-medium flex items-center gap-1"
              >
                <Plus className="w-3.5 h-3.5" />
                {copied ? t("Kopyalandı") : 'Kodu kopyala'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
