import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Check,
  ChevronDown,
  ChevronUp,
  Pin,
  PinOff,
  Moon,
  Play,
  RotateCcw,
  Square,
  Sun,
  UserCheck,
  X,
} from 'lucide-react';
import {
  INITIAL_DEV_STATE,
  INITIAL_MESSAGES,
  INITIAL_RULES,
  INITIAL_SIGNALS,
  INITIAL_STATIONS,
  INITIAL_TESTS,
  INITIAL_TRAFFIC,
  INITIAL_VIOLATIONS,
} from './data/initialData';
import {
  CheckRecord,
  DevUnitState,
  ManualPrompt,
  MessageDefinition,
  RuleDefinition,
  RuleState,
  RuleViolation,
  SignalDefinition,
  StationConfig,
  StationId,
  TestCaseSpec,
  TraceMark,
  TrafficRecord,
  VariantId,
  WorkspaceTab,
} from './types/bench';
import { StationBenchView } from './components/StationBenchView';
import { TestsStepsView } from './components/TestsStepsView';
import { RulesView } from './components/RulesView';
import { TrafficMessagesView } from './components/TrafficMessagesView';
import { MeasurementView } from './components/MeasurementView';
import { ReportView } from './components/ReportView';
import { MenuBar, MenuDef, MenuItem } from './components/MenuBar';
import { HeaderPanel } from './components/HeaderEditor';
import { MessagesPanel } from './components/MessagesPanel';
import type { MainSubTab } from './components/StationBenchView';
import { ProjectWizard, WizardMode } from './components/ProjectWizard';
import { fill, useLang, useT } from './i18n';
import * as L from './live';
import { DefinedConditions } from './components/TestProperties';
import type { MeasureStream } from './components/MeasurementView';
import { BenchControl, BenchMessages, BenchSessionStatus } from './components/BenchControl';
import { RunInfo, RunReport, RunReportData } from './components/RunReport';
import * as F from './lib/files';

const NAV_TABS: { id: WorkspaceTab; label: string }[] = [
  { id: 'station', label: 'Bench' },
  { id: 'tests', label: 'Tests & Steps' },
  { id: 'rules', label: 'Rules' },
  { id: 'traffic', label: 'Trace & Messages' },
  { id: 'signals', label: 'Measurement' },
  { id: 'report', label: 'Report' },
];

export default function App() {
  const [activeTab, setActiveTab] = useState<WorkspaceTab>('station');
  const [isDark, setIsDark] = useState(true);

  const [stations, setStations] = useState<Record<StationId, StationConfig>>(INITIAL_STATIONS);
  const [activeStationId, setActiveStationId] = useState<StationId>('lab1');
  const [localOverridesCount, setLocalOverridesCount] = useState(0);

  const [benchOpen, setBenchOpen] = useState(true);
  const [dev, setDev] = useState<DevUnitState>(INITIAL_DEV_STATE);
  const [messages, setMessages] = useState<MessageDefinition[]>(INITIAL_MESSAGES);
  const [traffic, setTraffic] = useState<TrafficRecord[]>(INITIAL_TRAFFIC);
  const [rules, setRules] = useState<RuleDefinition[]>(INITIAL_RULES);
  const [violations, setViolations] = useState<RuleViolation[]>(INITIAL_VIOLATIONS);
  const [tests, setTests] = useState<TestCaseSpec[]>(INITIAL_TESTS);
  const [signals, setSignals] = useState<SignalDefinition[]>(INITIAL_SIGNALS);

  const [runOwner, setRunOwner] = useState<'idle' | 'ui' | 'vscode'>('idle');
  const [strictMode, setStrictMode] = useState(true);
  const [isTrafficPaused, setIsTrafficPaused] = useState(false);
  const [isSignalsPaused, setIsSignalsPaused] = useState(false);
  // Canlı Measurement: koşunun traffic.csv'sinden seçilen sinyaller (akış id|alan)
  const [liveSignals, setLiveSignals] = useState<SignalDefinition[]>([]);
  // Canlı etkileşimli Bench (asl_testing.ui.bench_worker)
  const [benchSession, setBenchSession] = useState<BenchSessionStatus | null>(null);
  // Rapor sekmesi (canlı): koşu listesi ve seçili koşunun raporu
  const [reportRuns, setReportRuns] = useState<RunInfo[]>([]);
  const [reportRun, setReportRun] = useState('');
  const [runReport, setRunReport] = useState<RunReportData | null>(null);
  const [variantInfo, setVariantInfo] = useState<L.ServerVariants | null>(null);   // canlı: projenin variant tablosu
  const [benchOwnsHw, setBenchOwnsHw] = useState(false);
  const [wizard, setWizard] = useState<WizardMode | null>(null);
  const benchOwnsHwRef = useRef(false);
  benchOwnsHwRef.current = benchOwnsHw;
  const [measureStreams, setMeasureStreams] = useState<MeasureStream[]>([]);
  const [measureSpan, setMeasureSpan] = useState(0);
  const [liveStreamLines, setLiveStreamLines] = useState<string[]>([
    '[asl] ▶ STEP 1  Temperature read  (SRS-021)',
    '[asl]   ✘ temperature: expected 0..60 °C, actual 63.4 °C',
    '[asl] ■ STEP 1  failed (1 check)',
  ]);

  const [manualPrompt, setManualPrompt] = useState<ManualPrompt | null>(null);
  const manualResolverRef = useRef<((ans: boolean) => void) | null>(null);
  const simTimeRef = useRef(12.8);
  // Koşu ilerlemesi ve ihlalin hangi testin penceresinde olduğu
  const currentTestRef = useRef<string | null>(null);
  const [runProgress, setRunProgress] = useState<{ done: number; total: number; current: string; failed: number } | null>(null);
  const [traceFocus, setTraceFocus] = useState<number | null>(null);
  // Üst menü: bilgi kutusu (toast) ve içe aktarma için gizli dosya seçici
  const [toast, setToast] = useState<string | null>(null);
  const toastTimer = useRef<number | undefined>(undefined);
  const notify = (msg: string) => {
    setToast(msg);
    window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToast(null), 4500);
  };
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const importKindRef = useRef<'report' | 'station' | 'traffic' | 'requirements'>('report');
  const [requirementIds, setRequirementIds] = useState<string[]>([]);
  const [phaseFilter, setPhaseFilter] = useState<string>('hepsi');
  const [conditions, setConditions] = useState<DefinedConditions | undefined>();

  const station = stations[activeStationId] ?? Object.values(stations)[0];

  // ---------------------------------------------------------------- canlı mod (asl-ui sunucusu)
  const t = useT();
  const { lang, setLang } = useLang();
  const tt = (s: string, vars: Record<string, string | number> = {}) => fill(t(s), vars);
  const [mode, setMode] = useState<'detecting' | 'demo' | 'live'>('detecting');
  const live = mode === 'live';
  const [ruleInfo, setRuleInfo] = useState<L.ServerRules | null>(null);
  // Koşunun adım / doğrulama / kural / log kayıtları (results.jsonl): Trace'te paketlerin arasında
  const [traceMarks, setTraceMarks] = useState<TraceMark[]>([]);
  const resultsTimer = useRef<number | null>(null);
  const loadRules = () =>
    L.api<L.ServerRules>('rules')
      .then((r) => {
        setRuleInfo(r);
        if (r.error) notify(tt('Ortak kurallar okunamadı: {e}', { e: r.error.split('\n').slice(-1)[0] }));
      })
      .catch(() => setRuleInfo(null));
  const [project, setProject] = useState<L.ServerProject | null>(null);
  // sağ tık menülerinden: Trace'te süz, Bench'te gönderim satırı, alt sekmeye geç
  const [tracePreset, setTracePreset] = useState<{ text: string; n: number } | null>(null);
  const [benchPreset, setBenchPreset] = useState<{ cls: string; n: number } | null>(null);
  // üst şerit: kapalıyken yalnızca istasyon (ve koşu ilerlemesi); açılınca variant/DEV/PSU/Donanım; sabitlenebilir
  const [stripPinned, setStripPinned] = useState(() => localStorage.getItem('asl-strip-pinned') === '1');
  const [stripOpen, setStripOpen] = useState(false);
  useEffect(() => localStorage.setItem('asl-strip-pinned', stripPinned ? '1' : '0'), [stripPinned]);
  const stripShown = stripPinned || stripOpen;
  const [stationSubTab, setStationSubTab] = useState<{ tab: MainSubTab; n: number } | null>(null);
  const [messagesFocus, setMessagesFocus] = useState<{ name: string; n: number } | null>(null);
  const filterTrace = (text: string) => {
    setTracePreset((p) => ({ text, n: (p?.n ?? 0) + 1 }));
    setActiveTab('traffic');
  };
  const [defaultStation, setDefaultStation] = useState('');
  const stationsLoaded = useRef(false);
  const [serverStatus, setServerStatus] = useState<L.ServerStatus | null>(null);
  const [liveRun, setLiveRun] = useState<string | null>(null);
  const liveRunRef = useRef<string | null>(null);
  const offsetsRef = useRef({ live: 0, traffic: 0 });
  const runT0Ref = useRef(0);
  const trafficCountRef = useRef(0);
  const testsRef = useRef<TestCaseSpec[]>(tests);
  testsRef.current = tests;

  const loadTests = async (refresh = false) => {
    const data = await L.api<{ tests: L.ServerTest[]; conditions?: DefinedConditions; error: string }>(`tests${refresh ? '?refresh=1' : ''}`);
    setConditions(data.conditions);
    if (data.error && !data.tests.length) notify(tt('Testler toplanamadı: {e}', { e: data.error.slice(-300) }));
    let mapped = data.tests.map(L.toTest);
    const files = Array.from(new Set(mapped.map((x) => x.file)));
    const sources: Record<string, string> = {};
    await Promise.all(
      files.map(async (f) => {
        try {
          sources[f] = (await L.api<{ text: string }>(`source?path=${encodeURIComponent(f)}`)).text;
        } catch {
          sources[f] = '';
        }
      })
    );
    mapped = mapped.map((x) => ({ ...x, pythonCode: sources[x.file] ?? '' }));
    const runs = await L.api<{ runs: { id: string; running: boolean }[] }>('runs');
    const last = runs.runs.find((r) => !r.running);
    if (last) {
      const report = await L.api<any>(`runs/${encodeURIComponent(last.id)}/report`).catch(() => null);
      if (!liveRunRef.current) {
        // son koşunun trafiği Trace'te görünsün (yeni koşu başlayınca o gelir)
        liveRunRef.current = last.id;
        offsetsRef.current = { live: 0, traffic: 0 };
        trafficCountRef.current = 0;
        setTraffic([]);
        setLiveRun(last.id);
      }
      const results = await L.api<L.ServerResults>(`runs/${encodeURIComponent(last.id)}/results`).catch(() => null);
      if (results && liveRunRef.current === last.id) {
        const t0 = runT0Ref.current || results.run.started || 0;
        mapped = L.applyResults(mapped, results, t0);
        setTraceMarks(L.marksFromResults(results, t0));
      }
      if (report) {
        mapped = L.applyReport(mapped, report);
        const rv = L.rulesFromReport(report);
        setRules(rv.rules);
        setViolations(rv.violations);
      }
    }
    setTests(mapped);
    if (refresh) loadVariants();
    loadRules();                              // [tool.asl] rules (the project's common rules) may have changed too
    return mapped.length;
  };

  const loadVariants = async () => {
    try {
      const v = await L.api<L.ServerVariants>('variants');
      setVariantInfo(v);
      if (v.error) notify(v.error);
    } catch (e) {
      notify((e as Error).message);
    }
  };

  const loadStations = async () => {
    const data = await L.api<{ stations: L.ServerStation[]; default: string }>('stations');
    const mapped = data.stations.length ? data.stations.map(L.toStation) : [L.toStation({ name: data.default || 'bench', file: '', lines: {} })];
    const byId: Record<string, StationConfig> = {};
    mapped.forEach((s) => (byId[s.id] = s));
    setStations(byId);
    setDefaultStation(data.default || '');
    const first = !stationsLoaded.current;
    stationsLoaded.current = true;
    setActiveStationId((cur) => (!first && byId[cur] ? cur : byId[data.default] ? data.default : mapped[0].id));
  };

  useEffect(() => {
    let cancelled = false;
    L.detectServer().then(async (ok) => {
      if (cancelled) return;
      if (!ok) {
        setMode('demo');
        return;
      }
      setMode('live');
      setBenchOpen(false);
      setDev((d) => ({ ...d, state: 'UNKNOWN', pbitResult: 'PENDING', ibitResult: 'IDLE' }));
      setStrictMode(false);                     // projenin ayarı geçerli (asl_strict); menüden açılabilir
      setMessages([]);                          // mesaj sınıfları koddan; canlı listesi sonraki sürümde
      setTraffic([]);
      setViolations([]);
      setRules([]);
      setLiveStreamLines([]);
      setTests([]);
      try {
        setProject(await L.api<L.ServerProject>('project'));
        await loadStations();
        await loadVariants();
        await loadTests();
        // mesaj modülü [tool.asl] messages dışında kaldıysa bir kez söyle (Station & Bench → Mesajlar düzeltir)
        L.api<{ missing?: string[] }>('messages')
          .then((m) => {
            if (m.missing?.length)
              notify(tt('{n} mesaj modülü okunmuyor ({m}). Station & Bench → Mesajlar ile pyproject.toml\'a ekleyebilirsiniz.', { n: m.missing.length, m: m.missing.slice(0, 2).join(', ') }));
          })
          .catch(() => undefined);
      } catch (e) {
        notify(String((e as Error).message));
      }
    });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Durum: donanımın sahibi ve koşan koşu (1 s'de bir)
  useEffect(() => {
    if (!live) return;
    const tick = async () => {
      try {
        const s = await L.api<L.ServerStatus>('status');
        setServerStatus((prev) => {
          // arayüzün başlattığı koşu bitti: pytest hata koduyla bittiyse (2+: kesildi, kullanım hatası ...) çıktısını göster
          const ended = (prev?.busy && !s.busy) || (prev?.owner === 'ui' && s.owner !== 'ui');   // Bench içindeki koşu da
          if (ended && liveRunRef.current) {
            // koşu bitti: son raporu yükle (adımların tamamı, kurallar, ihlaller)
            const run = liveRunRef.current;
            window.setTimeout(() => {
              L.api<any>(`runs/${encodeURIComponent(run)}/report`)
                .then((report) => {
                  if (!report) return;
                  setTests((ts) => L.applyReport(ts, report));
                  const rv = L.rulesFromReport(report);
                  setRules(rv.rules);
                  if (rv.violations.length) setViolations(rv.violations);
                })
                .catch(() => undefined);
            }, 800);
          }
          if (prev?.owner === 'ui' && s.owner !== 'ui' && s.returncode != null && s.returncode > 1) {
            const tail = s.output.filter((x) => x.trim()).slice(-12);
            notify(tt('pytest {c} koduyla bitti: {m}', { c: s.returncode, m: tail.slice(-3).join(' · ') }));
            setLiveStreamLines((l) => [...l, `[pytest] exit ${s.returncode}`, ...tail.map((x) => `[pytest] ${x}`)].slice(-400));
          }
          return s;
        });
        setRunOwner(s.owner === 'ui' ? 'ui' : s.owner === 'external' ? 'vscode' : 'idle');
        setBenchOwnsHw(s.owner === 'bench');
        if (s.run && s.run !== liveRunRef.current) {
          liveRunRef.current = s.run;
          offsetsRef.current = { live: 0, traffic: 0 };
          trafficCountRef.current = 0;
          setLiveRun(s.run);
          setTraffic([]);
          setTraceMarks([]);
          setViolations([]);
          setLiveStreamLines([]);
        }
      } catch {
        /* sunucu kısa süre cevap vermeyebilir */
      }
    };
    tick();
    const id = window.setInterval(tick, 1000);
    return () => window.clearInterval(id);
  }, [live]);

  const SIGNAL_COLORS = ['#38BDF8', '#F59E0B', '#34D399', '#F472B6', '#A78BFA', '#FB7185', '#FACC15', '#2DD4BF'];
  const measure = async () => {
    if (!liveRunRef.current) return;
    const ids = liveSignals.map((x) => x.id);
    const r = await L.api<{ streams: any[]; t0: number | null; t1: number | null; series: Record<string, (number | null)[] | null> }>('measure', {
      run: liveRunRef.current,
      signals: ids.map((id) => {
        const cut = id.lastIndexOf('|');
        return [id.slice(0, cut), id.slice(cut + 1)];
      }),
      points: 300,
    });
    setMeasureStreams(
      r.streams.map((x) => ({
        id: x.id,
        label: `${x.direction} ${x.name} · ${x.channel}${x.signature ? ` · ${x.signature}` : ''} (${x.count})`,
        paths: x.fields.filter((f: any) => f.plot).map((f: any) => f.path),
      }))
    );
    setMeasureSpan(r.t0 != null && r.t1 != null ? r.t1 - r.t0 : 0);
    setLiveSignals((prev) =>
      prev.map((sig) => {
        const vals = (r.series[sig.id] || []).map((v) => (v === null ? NaN : v));
        const finite = vals.filter((v) => Number.isFinite(v));
        const lo = finite.length ? Math.min(...finite) : 0;
        const hi = finite.length ? Math.max(...finite) : 1;
        const pad = hi === lo ? Math.max(1, Math.abs(hi) * 0.1) : (hi - lo) * 0.08;
        return { ...sig, samples: vals, scaleMin: lo - pad, scaleMax: hi + pad };
      })
    );
  };
  useEffect(() => {
    if (!live || activeTab !== 'signals' || !liveRun) return;
    let stop = false;
    const loop = async () => {
      while (!stop) {
        try {
          await measure();
        } catch (e) {
          notify(tt('Ölçüm okunamadı: {e}', { e: (e as Error).message.slice(0, 200) }));
          return;
        }
        if (isSignalsPaused || runOwner === 'idle') return;      // koşu yoksa bir kez yeter
        await new Promise((res) => setTimeout(res, 2000));
      }
    };
    loop();
    return () => {
      stop = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [live, activeTab, liveRun, isSignalsPaused, runOwner, liveSignals.map((x) => x.id).join(',')]);

  const liveMessages = useMemo(() => (live ? L.messagesFromTraffic(traffic) : []), [live, traffic]);
  const decodeRow = async (row: TrafficRecord): Promise<L.Decoded> => {
    const r = await L.api<{ rows: L.Decoded[] }>('decode', { rows: [{ message: row.message, data: row.raw || '' }] });
    return r.rows[0];
  };

  const decodeRows = useCallback(async (rows: TrafficRecord[]): Promise<L.Decoded[]> => {
    const r = await L.api<{ rows: L.Decoded[] }>('decode', { rows: rows.map((row) => ({ message: row.message, data: row.raw || '' })) });
    return r.rows;
  }, []);

  const relTime = (ts: number) => (runT0Ref.current ? Math.max(0, ts - runT0Ref.current) : 0);

  // Biten testlerin adımları results.jsonl'e yazılır: test bitince (biraz bekleyip, toplu) okunur
  const loadResults = (run: string | null) => {
    if (!run) return;
    if (resultsTimer.current) window.clearTimeout(resultsTimer.current);
    resultsTimer.current = window.setTimeout(async () => {
      const r = await L.api<L.ServerResults>(`runs/${encodeURIComponent(run)}/results`).catch(() => null);
      if (!r || run !== liveRunRef.current) return;
      const t0 = runT0Ref.current || r.run.started || 0;
      setTests((ts) => L.applyResults(ts, r, t0));
      setTraceMarks(L.marksFromResults(r, t0));
    }, 400);
  };

  const applyLive = (lines: L.LiveLine[]) => {
    if (!lines.length) return;
    if (lines.some((ln) => ln.type === 'test_end' || ln.type === 'run_end')) loadResults(liveRunRef.current);
    const stream: string[] = [];
    let testsNext = testsRef.current;
    const patch = (id: string, fn: (x: TestCaseSpec) => TestCaseSpec) => {
      testsNext = testsNext.map((x) => (x.id === id ? fn(x) : x));
    };
    const newViolations: RuleViolation[] = [];
    for (const ln of lines) {
      if (ln.type === 'run_start') {
        runT0Ref.current = ln.t;
        if (ln.in_bench || !benchOwnsHwRef.current) setRunProgress({ done: 0, total: ln.total || 0, current: '', failed: 0 });
        stream.push(`[asl] ▶ RUN station=${ln.station || '-'} · ${ln.total} test${ln.pid ? ` · pid ${ln.pid}` : ''}`);
      } else if (ln.type === 'test_start') {
        currentTestRef.current = ln.tc_id;
        setRunProgress((p) => (p ? { ...p, current: ln.tc_id } : p));
        patch(ln.id, (x) => ({ ...x, status: 'running', steps: [] }));
        stream.push(`[asl] ▶ ${ln.tc_id}`);
      } else if (ln.type === 'record') {
        const r = ln.record || {};
        if (r.kind === 'step') {
          patch(ln.id, (x) => ({
            ...x,
            steps: [...x.steps, { id: `ls-${r.no}`, index: r.no, title: r.title || '—', requirements: r.requirements?.length ? r.requirements : x.requirements, status: 'running', fileLine: '', checks: [] }],
          }));
          stream.push(`[asl]   ▶ STEP ${r.no}  ${r.title || ''}`);
        } else if (r.kind === 'step_end') {
          patch(ln.id, (x) => ({ ...x, steps: x.steps.map((s) => (s.index === r.no ? { ...s, status: r.result === 'pass' ? 'passed' : 'FAILED' } : s)) }));
          stream.push(`[asl]   ■ STEP ${r.no}  ${r.result === 'pass' ? 'passed' : 'FAILED'}${r.detail ? ` — ${r.detail}` : ''}`);
        } else if (r.kind === 'check') {
          const chk: CheckRecord = {
            id: `lc-${ln.t}-${Math.random().toString(36).slice(2, 6)}`,
            what: r.what || '',
            logic: r.logic || '',
            expected: r.expected ?? '',
            actual: r.actual ?? r.detail ?? '',
            result: r.result === 'pass' ? 'passed' : 'FAILED',
            timeSec: relTime(ln.t),
            fileLine: '',
          };
          patch(ln.id, (x) => {
            const steps = [...x.steps];
            let owner = r.step_no ? steps.find((s) => s.index === r.step_no) : undefined;
            if (!owner) {
              owner = { id: 'ls-0', index: 0, title: '—', requirements: x.requirements, status: 'running', fileLine: '', checks: [] };
              steps.unshift(owner);
            }
            const idx = steps.indexOf(owner);
            steps[idx] = { ...owner, checks: [...owner.checks, chk] };
            return { ...x, steps };
          });
          stream.push(`[asl]     ${r.result === 'pass' ? '✔' : '✘'} ${r.what}${r.detail ? `: ${r.detail}` : ''}`);
        } else if (r.kind === 'violation') {
          newViolations.push({
            id: `lv-${ln.t}-${newViolations.length}`,
            timeSec: relTime(ln.t),
            ruleName: r.rule,
            severity: (r.severity === 'expected' ? 'warn' : r.severity) as RuleViolation['severity'],
            message: r.reason || '',
            testId: currentTestRef.current ?? undefined,
          });
          stream.push(`[asl]     ⚠ ${r.rule} (${r.severity}): ${r.reason}`);
        } else if (r.kind === 'state') {
          setDev((d) => ({ ...d, state: r.new }));
        } else if (r.kind === 'error') {
          stream.push(`[asl]     ✖ ${r.event}${r.channel ? ` ${r.channel}` : ''}${r.detail ? `: ${r.detail}` : ''}`);
        }
      } else if (ln.type === 'test_end') {
        patch(ln.id, (x) => ({ ...x, status: L.outcomeStatus(ln.outcome), durationSec: ln.duration_s }));
        setRunProgress((p) => (p ? { ...p, done: p.done + 1, failed: p.failed + (ln.outcome === 'passed' || ln.outcome === 'skipped' ? 0 : 1) } : p));
        stream.push(`[asl]   ${ln.outcome === 'passed' ? '✔' : ln.outcome === 'skipped' ? '○' : '✘'} ${ln.tc_id} ${ln.outcome} (${Number(ln.duration_s).toFixed(2)}s)${ln.message ? ` — ${String(ln.message).split('\n')[0]}` : ''}`);
      } else if (ln.type === 'suite_begin') {
        stream.push(`[asl] ┌ SUITE ${ln.name}`);
      } else if (ln.type === 'suite_end') {
        stream.push(`[asl] └ SUITE ${ln.name}`);
      } else if (ln.type === 'event_begin') {
        stream.push(`[asl]   ◆ EVENT ${ln.name}`);
      } else if (ln.type === 'event_end') {
        stream.push(`[asl]   ◇ EVENT ${ln.name} bitti`);
      } else if (ln.type === 'marker') {
        stream.push(`[asl]   · ${ln.kind} ${ln.name}`);
      } else if (ln.type === 'run_end') {
        currentTestRef.current = null;
        setRunProgress(null);
        const s = ln.summary || {};
        stream.push(`[asl] ■ RUN ${Object.entries(s).filter(([, v]) => v).map(([k, v]) => `${v} ${k}`).join(', ')}`);
      }
    }
    if (testsNext !== testsRef.current) setTests(testsNext);
    if (newViolations.length) {
      setViolations((v) => [...newViolations.reverse(), ...v].slice(0, 500));
      setRules((rs) => {
        const next = [...rs];
        for (const v of newViolations) {
          const i = next.findIndex((r) => r.name === v.ruleName);
          if (i >= 0) next[i] = { ...next[i], violationCount: next[i].violationCount + 1 };
          else next.push({ id: `r-${v.ruleName}`, name: v.ruleName, kind: '—', conditionText: '', severity: v.severity, source: 'test', state: 'active', violationCount: 1 });
        }
        return next;
      });
    }
    if (stream.length) setLiveStreamLines((l) => [...l, ...stream].slice(-400));
  };

  // Koşunun canlı kaydı: live.jsonl ve traffic.csv'nin yeni satırları
  useEffect(() => {
    if (!live || !liveRun) return;
    let stop = false;
    const poll = async () => {
      try {
        const lv = await L.api<{ offset: number; lines: L.LiveLine[] }>(`runs/${encodeURIComponent(liveRun)}/live?offset=${offsetsRef.current.live}`);
        offsetsRef.current.live = lv.offset;
        applyLive(lv.lines);
        if (!isTrafficPaused) {
          const tr = await L.api<{ offset: number; lines: string[][] }>(`runs/${encodeURIComponent(liveRun)}/traffic?offset=${offsetsRef.current.traffic}`);
          offsetsRef.current.traffic = tr.offset;
          if (tr.lines.length) {
            const rows = tr.lines.map((r) => L.trafficRow(r, trafficCountRef.current++, runT0Ref.current));
            setTraffic((prev) => [...rows.reverse(), ...prev].slice(0, 3000));
          }
        }
      } catch {
        /* sonraki turda yeniden */
      }
    };
    const loop = async () => {
      while (!stop) {
        await poll();
        await new Promise((r) => setTimeout(r, 600));
      }
    };
    loop();
    return () => {
      stop = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [live, liveRun, isTrafficPaused]);

  const liveRunTests = async (ids: string[]) => {
    try {
      const r = await L.api<{ in_bench?: boolean }>('run', { station: station?.id, tests: ids });
      notify(
        r.in_bench
          ? t("Testler açık Bench'in içinde koşuyor (Bench kapanmaz, sizin başlattıklarınız kalır)")
          : tt('pytest başlatıldı: {n} test', { n: ids.length || tests.length })
      );
    } catch (e) {
      notify(tt('Koşu başlatılamadı: {e}', { e: (e as Error).message }));
    }
  };
  const liveStop = async () => {
    try {
      const r = await L.api<{ stopped: boolean; in_bench?: boolean }>('run/stop', {});
      notify(
        !r.stopped
          ? t('Bu arayüzün başlattığı koşu yok.')
          : r.in_bench
            ? t('Durdurma istendi: çalışan test bitince koşu durur; Bench açık kalır.')
            : t('Durdurma istendi (Ctrl+C gibi): teardown çalışır, Bench kapanır.')
      );
    } catch (e) {
      notify((e as Error).message);
    }
  };
  const stationTool = async (cmd: 'status' | 'check' | 'apply') => {
    if (!live) return false;
    notify(tt('asl-station {c} {s}…', { c: cmd, s: station.id }));
    try {
      const r = await L.api<{ code: number; items: { what: string; ok: boolean; detail: string }[]; error: string; output: string }>(`stations/${encodeURIComponent(station.id)}/${cmd}`, {});
      const lines = r.items.map((i) => `${i.ok ? '✓' : '✖'} ${i.what}${i.detail ? `: ${i.detail}` : ''}`);
      notify(lines.join(' · ') || r.error.trim() || r.output.trim() || (r.code === 0 ? t('istasyon hazır') : `exit ${r.code}`));
      if (cmd === 'apply') setLocalOverridesCount(0);
    } catch (e) {
      notify((e as Error).message);
    }
    return true;
  };
  // Etkileşimli Bench: açıkken 1 s'de bir durum
  const loadBench = async () => {
    try {
      setBenchSession(await L.api<BenchSessionStatus>('bench'));
    } catch {
      /* sunucu yok */
    }
  };
  useEffect(() => {
    if (!live) return;
    loadBench();
    if (!benchOwnsHw && !benchSession?.open) return;
    const id = window.setInterval(loadBench, 1000);
    return () => window.clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [live, benchOwnsHw, benchSession?.open]);
  const benchCmd = async (cmd: string, args: Record<string, unknown> = {}) => {
    try {
      const r: any = cmd === '__answer' ? await L.api('bench/answer', args) : await L.api('bench/cmd', { cmd, ...args });
      if (r?.pending) notify(t('Komut sürüyor (ör. operatör cevabı bekleniyor).'));
      return r;
    } catch (e) {
      notify(tt('Bench: {e}', { e: (e as Error).message }));
      return null;
    } finally {
      loadBench();
    }
  };
  const benchOpenClose = async (open: boolean) => {
    notify(open ? tt("Bench açılıyor: {s}…", { s: station.id }) : t('Bench kapanıyor…'));
    try {
      await L.api(open ? 'bench/open' : 'bench/close', open ? { station: station.id } : {});
    } catch (e) {
      notify(tt('Bench: {e}', { e: (e as Error).message }));
    }
    loadBench();
  };

  const loadReport = async (run?: string) => {
    try {
      const list = (await L.api<{ runs: RunInfo[] }>('runs')).runs;
      setReportRuns(list);
      const id = run || reportRun || list[0]?.id || '';
      setReportRun(id);
      setRunReport(id ? await L.api<RunReportData>(`runs/${encodeURIComponent(id)}/report`) : null);
    } catch (e) {
      notify(tt('Rapor okunamadı: {e}', { e: (e as Error).message }));
    }
  };
  useEffect(() => {
    if (!live || activeTab !== 'report') return;
    loadReport();
    if (runOwner === 'idle' && !benchOwnsHw) return;
    const id = window.setInterval(() => loadReport(), 3000);
    return () => window.clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [live, activeTab, runOwner, benchOwnsHw, reportRun]);

  const liveBench = live && benchSession?.open ? benchSession.bench : undefined;
  const devState = liveBench?.dut?.state ?? dev.state;
  // Canlı ve Bench açıkken Bench sekmesi açık Bench'in gerçek durumunu gösterir: kanal bağlantısı, güç çıkışı,
  // node açık/kapalı ve senaryo, servisler. Kaydedilen istasyon verisi değişmez.
  const shownStation = useMemo(() => {
    if (!liveBench) return station;
    const conn = new Map((liveBench.channels || []).map((c) => [c.channel, c.connected]));
    const svc = new Map((liveBench.services || []).map((x) => [x.name, x.on]));
    const nodes = new Map(liveBench.nodes.map((n) => [n.name, n]));
    return {
      ...station,
      channels: station.channels.map((c) => ({ ...c, connected: conn.get(c.name) ?? c.connected })),
      power: { ...station.power, outputOn: !!liveBench.power.is_on },
      nodes: station.nodes.map((n) => {
        const ln = nodes.get(n.name);
        if (!ln) return n;
        const sc = ln.attrs.scenario;
        const list = Array.isArray(ln.attrs.scenarios) ? (ln.attrs.scenarios as string[]) : null;
        const active = sc === undefined || sc === null ? n.activeScenario : String(sc);
        return {
          ...n,
          enabled: ln.open,
          activeScenario: active,
          scenarios: list ?? Array.from(new Set([active, ...n.scenarios])),
        };
      }),
      services: station.services.map((x) => ({ ...x, enabled: svc.get(x.id) ?? x.enabled })),
    };
  }, [station, liveBench]);
  const liveNode = (nodeId: string) => liveBench?.nodes.find((n) => n.name === nodeId);

  // Canlı: Trace'teki send() satırın son baytlarını açık Bench'ten gönderir; Bench kapalıysa ya da gönderim
  // başarısızsa nedeni söylenir (eskiden hiçbir şey yapmıyordu).
  const liveSendOnce = async (msgId: string) => {
    const msg = liveMessages.find((m) => m.id === msgId);
    if (!msg) return;
    if (!benchSession?.open) {
      notify(t("Göndermek için önce Bench'i açın: Bench → Etkileşimli → Bench'i aç. Bench kapalıyken arayüz yalnızca izler."));
      return;
    }
    if (!msg.lastRaw) {
      notify(tt('{m}: gönderilecek bayt yok (trafikte bu mesajın paketi yok)', { m: msg.name }));
      return;
    }
    if (msg.faultInjection !== 'none') notify(t('Fault seçimi bu düğmede uygulanmaz; paket hatasız gönderiliyor.'));
    const r: any = await benchCmd('send_raw', { class: msg.name, data: msg.lastRaw });
    if (r?.sent) notify(tt('{m} gönderildi ({c})', { m: msg.name, c: msg.channel }));
  };

  const openDoc = async (name: string) => {
    const w = window.open(L.docUrl(name), '_blank');
    if (!w) notify(tt('Tarayıcı yeni sekmeyi engelledi: {u}', { u: L.docUrl(name) }));
  };
  // Report: seçili koşu için asl-report (report.html, doors/*.csv, python-docx varsa test_report.docx)
  const makeReport = async (run: string) => {
    if (!run) return null;
    notify(tt('{r}: rapor oluşturuluyor (asl-report)…', { r: run }));
    try {
      const r = await L.api<{ code: number; files: string[]; report: boolean; notes: string[] }>(`runs/${encodeURIComponent(run)}/make_report`, {});
      const docx = r.files.some((f) => f.endsWith('.docx'));
      notify(
        r.report
          ? tt('Rapor hazır: {f}', { f: r.files.join(', ') }) + (docx ? '' : ' · ' + t('Word için: pip install python-docx'))
          : r.notes.slice(-2).join(' · ') || tt('asl-report çıkış kodu {c}', { c: r.code })
      );
      return r;
    } catch (e) {
      notify(tt('Rapor oluşturulamadı: {e}', { e: (e as Error).message }));
      return null;
    }
  };

  const notInLive = () => {
    notify(t("Önce Bench'i açın (Open Bench ya da Bench → Etkileşimli)."));
  };

  useEffect(() => {
    const root = document.documentElement;
    if (isDark) root.classList.add('dark');
    else root.classList.remove('dark');
  }, [isDark]);

  const primaryChannelName = station.variant === 'B' ? 'mil1553.0' : 'rs422.0';
  const primaryChannel = useMemo(
    () =>
      station.channels.find((c) => c.name === primaryChannelName) ||
      station.channels[0],
    [station, primaryChannelName]
  );

  const motorNode = station.nodes.find((n) => n.name === 'motor');
  const diagNode = station.nodes.find((n) => n.name === 'diag');

  // Helper to record a RuleEngine violation if rule is active (or allowed)
  const recordViolation = (ruleName: string, message: string, timeSec: number) => {
    setRules((prev) =>
      prev.map((r) => {
        if (r.name !== ruleName || r.state === 'suspended') return r;
        const sev = r.state === 'allowed' ? 'warn' : r.severity;
        setViolations((vPrev) => [
          {
            id: `v-${Date.now()}-${Math.random().toString(36).slice(2, 5)}`,
            timeSec,
            ruleName,
            severity: sev,
            message,
            testId: currentTestRef.current ?? undefined,
          },
          ...vPrev.slice(0, 60),
        ]);
        return { ...r, violationCount: r.violationCount + 1 };
      })
    );
  };

  // Real-time Cause-and-Effect Simulation Loop (Section 19)
  useEffect(() => {
    if (!benchOpen) return;

    const interval = window.setInterval(() => {
      simTimeRef.current = Number((simTimeRef.current + 0.1).toFixed(3));
      const now = simTimeRef.current;

      const motorBad = motorNode?.enabled && motorNode.activeScenario === 'bad_value';
      const controlLinkOk = Boolean(primaryChannel?.connected && station.power.outputOn);

      // Update PSU measured readings
      setStations((prev) => {
        const cur = prev[activeStationId];
        const measV = cur.power.outputOn
          ? Number((cur.power.setVoltageV - 0.02 + (Math.random() - 0.5) * 0.03).toFixed(2))
          : 0;
        const measI = cur.power.outputOn
          ? Number((0.84 + (Math.random() - 0.5) * 0.06).toFixed(2))
          : 0;
        return {
          ...prev,
          [activeStationId]: {
            ...cur,
            power: { ...cur.power, measuredVoltageV: measV, measuredCurrentA: measI },
          },
        };
      });

      // Update DEV state machine based on PSU + control line connection
      setDev((prev) => {
        if (!station.power.outputOn) {
          return { ...prev, state: 'OFF', missedPeriods: 0 };
        }
        if (!primaryChannel?.connected) {
          const nextMissed = Math.min(prev.lostThreshold, prev.missedPeriods + 1);
          if (nextMissed >= prev.lostThreshold && prev.state !== 'LOST') {
            recordViolation('linkok', `RxTimeout on ${primaryChannelName} -> DEV LOST`, now);
            return { ...prev, state: 'LOST', missedPeriods: nextMissed };
          }
          return { ...prev, missedPeriods: nextMissed };
        }
        return {
          ...prev,
          state: prev.state === 'LOST' || prev.state === 'OFF' ? 'OPERATIONAL' : prev.state,
          missedPeriods: 0,
        };
      });

      const currentTemp = motorBad
        ? Number((63.4 + (Math.random() - 0.5) * 0.8).toFixed(1))
        : Number((42.3 + (Math.random() - 0.5) * 0.7).toFixed(1));
      const currentRpm = motorBad ? 99999 : Math.round(1512 + (Math.random() - 0.5) * 24);
      const currentVin = station.power.outputOn
        ? Number((station.power.setVoltageV - 0.02).toFixed(2))
        : 0;

      // Cause & effect rules triggered by motor bad_value scenario
      if (motorBad) {
        if (Math.random() > 0.55) {
          recordViolation('rpm_valid', `motor_status.rpm=${currentRpm} (>= 10000)`, now);
        }
        if (Math.random() > 0.55) {
          recordViolation('temp_range', `temperature=${currentTemp} out of range (0..60)`, now);
        }
      }

      // Update Signals time series
      if (!isSignalsPaused) {
        setSignals((prev) =>
          prev.map((s) => {
            let next = s.samples[s.samples.length - 1] ?? 0;
            if (s.id === 'sig-temp') next = currentTemp;
            else if (s.id === 'sig-vin') next = currentVin;
            else if (s.id === 'sig-counter') next = (next + 5) % 255;
            else if (s.id === 'sig-bit') next = controlLinkOk ? 1 : 0;
            return { ...s, samples: [...s.samples.slice(1), next] };
          })
        );
      }

      // Update Traffic & Message Counters
      if (!isTrafficPaused) {
        const newRecords: TrafficRecord[] = [];
        if (controlLinkOk) {
          newRecords.push({
            id: `tr-${Date.now()}-1`,
            timeSec: now,
            channel: primaryChannelName,
            direction: 'RX',
            message: 'dut_status',
            lengthBytes: 256,
            values: `mode=1 counter=${Math.round((now * 50) % 255)} temp=${currentTemp} bit=1 (10 Hz)`,
            origin: 'DEV',
          });
        }
        if (motorNode?.enabled && Math.round(now * 10) % 5 === 0) {
          newRecords.push({
            id: `tr-${Date.now()}-2`,
            timeSec: Number((now + 0.004).toFixed(3)),
            channel: motorNode.channel,
            direction: 'TX',
            message: 'motor_status',
            lengthBytes: 16,
            values: `rpm=${currentRpm}`,
            origin: 'node motor',
          });
        }
        if (diagNode?.enabled && diagNode.activeScenario !== 'silent' && Math.round(now * 10) % 10 === 0) {
          newRecords.push({
            id: `tr-${Date.now()}-3`,
            timeSec: Number((now + 0.008).toFixed(3)),
            channel: 'ethernet.1',
            direction: 'RX',
            message: 'diag_frame',
            lengthBytes: 64,
            values: `vin=${currentVin.toFixed(2)} uptime=${Math.round(now)}`,
            origin: 'DEV',
          });
        }

        if (newRecords.length > 0) {
          setTraffic((prev) => [...newRecords, ...prev].slice(0, 140));
          setMessages((prev) =>
            prev.map((m) => {
              if (m.name === 'dut_status' && controlLinkOk) {
                return {
                  ...m,
                  channel: primaryChannelName,
                  rxCount: m.rxCount + 1,
                  lastValues: `mode=1 temp=${currentTemp} bit=1`,
                };
              }
              if (m.name === 'motor_status' && motorNode?.enabled) {
                return {
                  ...m,
                  txCount: m.txCount + (Math.round(now * 10) % 5 === 0 ? 1 : 0),
                  lastValues: `rpm=${currentRpm}`,
                };
              }
              return m;
            })
          );
        }
      }
    }, 900);

    return () => window.clearInterval(interval);
  }, [
    benchOpen,
    activeStationId,
    station.power.outputOn,
    station.power.setVoltageV,
    primaryChannel?.connected,
    primaryChannelName,
    motorNode?.enabled,
    motorNode?.activeScenario,
    diagNode?.enabled,
    diagNode?.activeScenario,
    isTrafficPaused,
    isSignalsPaused,
  ]);

  const variantNames = live ? (variantInfo?.variants ?? []).map((v) => v.name) : ['A', 'B'];
  const variantLocked = runOwner !== 'idle' || (live && (benchOwnsHw || !!benchSession?.open));
  const selectVariant = async (variant: VariantId) => {
    if (variant === station.variant) return;
    if (!live) return updateActiveStation({ ...station, variant });
    try {
      const r = await L.api<{ problems: string[] }>(`stations/${encodeURIComponent(station.id)}/variant`, { variant });
      await loadStations();
      notify(
        r.problems.length
          ? tt('{s}: variant = "{v}" yazıldı, ama istasyon kontrolü sorun buldu: {p}', { s: station.id, v: variant, p: r.problems.join(' · ') })
          : tt('{s}: variant = "{v}" yazıldı.', { s: station.id, v: variant })
      );
    } catch (e) {
      notify((e as Error).message);
    }
  };

  const updateActiveStation = (updated: StationConfig) => {
    setStations((prev) => ({ ...prev, [updated.id]: updated }));
    setLocalOverridesCount((c) => c + 1);
  };

  const handleToggleOpenBench = () => {
    if (live) return void benchOpenClose(!benchSession?.open);
    setBenchOpen((prev) => {
      const next = !prev;
      setLiveStreamLines((lines) => [
        ...lines,
        next
          ? `[bench] open(station="${station.id}", variant="${station.variant}") -> adapters & nodes started`
          : `[bench] close() -> adapters closed, buffers flushed`,
      ]);
      return next;
    });
  };

  const handleDevAction = (action: 'power_on' | 'power_off' | 'power_cycle' | 'run_ibit') => {
    if (live) {
      if (!benchSession?.open) return notInLive();
      if (action === 'power_on' || action === 'power_off') return void benchCmd('power', { on: action === 'power_on' });
      if (action === 'power_cycle') return void benchCmd('power_cycle');
      return void benchCmd('dut_request', { state: 'IBIT' });
    }
    if (action === 'power_off') {
      setStations((prev) => ({
        ...prev,
        [activeStationId]: {
          ...prev[activeStationId],
          power: { ...prev[activeStationId].power, outputOn: false },
        },
      }));
      setDev((d) => ({ ...d, state: 'OFF', missedPeriods: 0 }));
      return;
    }

    if (action === 'run_ibit') {
      setDev((d) => ({ ...d, state: 'IBIT_RUNNING', ibitResult: 'RUNNING' }));
      window.setTimeout(() => {
        setDev((d) => ({ ...d, state: 'OPERATIONAL', ibitResult: 'PASS' }));
      }, 900);
      return;
    }

    // power_on or power_cycle
    setStations((prev) => ({
      ...prev,
      [activeStationId]: {
        ...prev[activeStationId],
        power: { ...prev[activeStationId].power, outputOn: true },
      },
    }));
    setDev((d) => ({ ...d, state: 'BOOTING', pbitResult: 'PENDING', missedPeriods: 0 }));
    window.setTimeout(() => {
      setDev((d) => ({ ...d, state: 'PBIT' }));
    }, 450);
    window.setTimeout(() => {
      setDev((d) => ({
        ...d,
        state: primaryChannel?.connected ? 'OPERATIONAL' : 'NO_RESPONSE',
        pbitResult: primaryChannel?.connected ? 'PASS' : 'FAIL',
      }));
    }, 1000);
  };

  const promptManualStep = (testTcId: string, text: string): Promise<boolean> =>
    new Promise((resolve) => {
      manualResolverRef.current = resolve;
      setManualPrompt({ id: `mp-${Date.now()}`, kind: 'verify', testTcId, text });
    });

  // Execute a single test case respecting Variant, Cable/LinkOk, Node Scenarios & Manual steps
  const executeSingleTest = async (
    testId: string,
    owner: 'ui' | 'vscode' = 'ui'
  ) => {
    const tc = tests.find((t) => t.id === testId);
    if (!tc) return;
    currentTestRef.current = tc.tcId;
    setRunProgress((p) => (p ? { ...p, current: tc.tcId } : p));

    // Check variant skip rule
    if (tc.variantOnly && tc.variantOnly !== station.variant) {
      setTests((prev) =>
        prev.map((t) => (t.id === testId ? { ...t, status: 'skipped', durationSec: 0 } : t))
      );
      setLiveStreamLines((l) => [
        ...l,
        `[asl] ↷ SKIP ${tc.tcId} (${tc.name}) — @variant("${tc.variantOnly}")`,
      ]);
      return;
    }

    setTests((prev) => prev.map((t) => (t.id === testId ? { ...t, status: 'running' } : t)));
    setLiveStreamLines((l) => [
      ...l,
      `[${owner === 'vscode' ? 'vscode:live.jsonl' : 'asl'}] ▶ RUN ${tc.tcId} ${tc.name}`,
    ]);

    // Check hardware/link preconditions -> ERROR if broken
    if (!benchOpen || !station.power.outputOn || !primaryChannel?.connected || dev.state === 'LOST') {
      await new Promise((r) => setTimeout(r, 450));
      setTests((prev) =>
        prev.map((t) =>
          t.id === testId
            ? {
                ...t,
                status: 'ERROR',
                durationSec: 0.45,
                steps: t.steps.map((s, idx) =>
                  idx === 0
                    ? {
                        ...s,
                        status: 'ERROR',
                        checks: [
                          {
                            id: `err-${Date.now()}`,
                            what: 'LinkOk / Precondition',
                            logic: 'equal',
                            expected: 'OPERATIONAL & LinkUp',
                            actual: !station.power.outputOn
                              ? 'PSU OFF'
                              : !primaryChannel?.connected
                                ? `${primaryChannelName} LinkError (cable pulled)`
                                : `DEV ${dev.state}`,
                            result: 'ERROR',
                            timeSec: simTimeRef.current,
                            fileLine: s.fileLine,
                          },
                        ],
                      }
                    : s
                ),
              }
            : t
        )
      );
      setLiveStreamLines((l) => [
        ...l,
        `[asl] ✖ ERROR ${tc.tcId} — environment/link precondition failed (LinkOk)`,
      ]);
      return;
    }

    // Handle manual verify test
    let manualOk = true;
    if (tc.requiresManual) {
      if (station.id === 'sim') {
        manualOk = true;
      } else {
        manualOk = await promptManualStep(
          tc.tcId,
          'STATUS LED yeşil ve sabit yanıyor mu?'
        );
      }
    }

    await new Promise((r) => setTimeout(r, 550));

    // Evaluate Cause & Effect from Section 19
    let finalStatus: 'passed' | 'FAILED' = 'passed';
    const motorBad = motorNode?.enabled && motorNode.activeScenario === 'bad_value';
    const diagSlow = diagNode?.enabled && diagNode.activeScenario === 'slow';
    const diagSilent = diagNode?.enabled && diagNode.activeScenario === 'silent';

    if (tc.tcId === 'DEV-TC003' && motorBad) finalStatus = 'FAILED';
    if (tc.tcId === 'DEV-TC005' && (diagSlow || diagSilent)) finalStatus = 'FAILED';
    if (tc.requiresManual && !manualOk) finalStatus = 'FAILED';

    const dur = tc.tcId === 'DEV-TC005' && diagSlow ? 0.14 : 0.82;

    setTests((prev) =>
      prev.map((t) => {
        if (t.id !== testId) return t;
        const updatedSteps = t.steps.map((s) => {
          if (tc.tcId === 'DEV-TC003') {
            return {
              ...s,
              status: finalStatus,
              checks: [
                {
                  id: `chk-${Date.now()}-${s.index}`,
                  what: s.index === 1 ? 'temperature' : 'Range violations',
                  logic: s.index === 1 ? 'between' : 'equal',
                  expected: s.index === 1 ? '0..60 °C' : '0',
                  actual:
                    s.index === 1
                      ? motorBad
                        ? '63.4 °C'
                        : '42.3 °C'
                      : motorBad
                        ? '3'
                        : '0',
                  result: finalStatus,
                  timeSec: simTimeRef.current,
                  fileLine: s.fileLine,
                },
              ],
            };
          }
          if (tc.tcId === 'DEV-TC005') {
            return {
              ...s,
              status: finalStatus,
              checks: [
                {
                  id: `chk-${Date.now()}`,
                  what: 'answer time',
                  logic: 'less',
                  expected: '< 50 ms',
                  actual: diagSilent ? 'TIMEOUT (>200 ms)' : diagSlow ? '120 ms' : '18 ms',
                  result: finalStatus,
                  timeSec: simTimeRef.current,
                  fileLine: s.fileLine,
                },
              ],
            };
          }
          if (tc.requiresManual) {
            return {
              ...s,
              status: finalStatus,
              checks: [
                {
                  id: `chk-${Date.now()}`,
                  what: 'LED green (manual.verify)',
                  logic: 'equal',
                  expected: 'True',
                  actual: manualOk ? 'True (Yes)' : 'False (No)',
                  result: finalStatus,
                  timeSec: simTimeRef.current,
                  fileLine: s.fileLine,
                },
              ],
            };
          }
          return { ...s, status: finalStatus };
        });

        return { ...t, status: finalStatus, durationSec: dur, steps: updatedSteps };
      })
    );

    const firstStep = tc.steps[0];
    setLiveStreamLines((l) => [
      ...l,
      `[asl] ▶ STEP ${firstStep?.index ?? 1}  ${firstStep?.title ?? tc.name}  (${tc.requirements.join(', ')})`,
      finalStatus === 'passed'
        ? `[asl]   ✔ ${tc.tcId} passed (${dur.toFixed(2)}s)`
        : `[asl]   ✘ ${tc.tcId} FAILED — check failed`,
    ]);
  };

  // Seçilen testleri sırayla koşar; başlık şeridinde ilerleme gösterilir.
  const runSequence = async (ids: string[], owner: 'ui' | 'vscode') => {
    setRunOwner(owner);
    setRunProgress({ done: 0, total: ids.length, current: '', failed: 0 });
    for (const id of ids) {
      await executeSingleTest(id, owner);
      setRunProgress((p) => (p ? { ...p, done: p.done + 1 } : p));
    }
    currentTestRef.current = null;
    setRunProgress(null);
    setRunOwner('idle');
  };

  const handleRunTest = async (testId: string) => (live ? liveRunTests([testId]) : runSequence([testId], 'ui'));

  const handleRunFile = async (fileName: string) =>
    live ? liveRunTests([fileName]) : runSequence(tests.filter((x) => x.file === fileName).map((x) => x.id), 'ui');

  // Test türü (@spec type) seçiliyse ağaç ve "Tümünü koş" yalnızca o türün testleri
  const typeTests = live && phaseFilter !== 'hepsi' ? tests.filter((x) => x.level === phaseFilter) : tests;

  const handleRunAll = async (owner: 'ui' | 'vscode' = 'ui') =>
    live
      ? owner === 'vscode'
        ? notify(t('VS Code\'dan (ya da terminalden) pytest koşun; arayüz koşuyu kendiliğinden izler.'))
        : phaseFilter === 'hepsi'
          ? liveRunTests([])
          : typeTests.length
            ? liveRunTests(typeTests.map((x) => x.id))
            : notify(tt('{p} türünde test yok', { p: phaseFilter }))
      : runSequence(tests.filter((x) => phaseFilter === 'hepsi' || (live ? x.level : x.phase) === phaseFilter).map((x) => x.id), owner);

  const handleSendMessageOnce = (msgId: string) => {
    if (live) return void liveSendOnce(msgId);
    const msg = messages.find((m) => m.id === msgId);
    if (!msg) return;
    const isFault = msg.faultInjection !== 'none';
    const now = Number((simTimeRef.current + 0.015).toFixed(3));
    simTimeRef.current = now;

    setTraffic((prev) => [
      {
        id: `tr-send-${Date.now()}`,
        timeSec: now,
        channel: msg.channel,
        direction: isFault ? 'TX-FAULT' : 'TX',
        message: msg.name,
        lengthBytes: msg.lengthBytes,
        values: isFault ? msg.faultInjection : msg.lastValues,
        origin: isFault ? 'test, injection' : 'test',
      },
      ...prev.slice(0, 139),
    ]);

    setMessages((prev) =>
      prev.map((m) =>
        m.id === msgId
          ? { ...m, txCount: m.txCount + 1, faultInjection: 'none' }
          : m
      )
    );
  };

  const handleResetAll = () => {
    if (live) {
      loadStations().then(() => loadTests(true)).then((n) => notify(tt('Proje yeniden okundu: {n} test', { n })));
      return;
    }
    setStations(INITIAL_STATIONS);
    setActiveStationId('lab1');
    setDev(INITIAL_DEV_STATE);
    setMessages(INITIAL_MESSAGES);
    setTraffic(INITIAL_TRAFFIC);
    setRules(INITIAL_RULES);
    setViolations(INITIAL_VIOLATIONS);
    setTests(INITIAL_TESTS);
    setSignals(INITIAL_SIGNALS);
    setLocalOverridesCount(0);
    setRunOwner('idle');
  };

  // ---------------- Üst menü (altyapının tüm işlevleri; ipucu = CLI/dosya karşılığı) ----------------
  const busy = runOwner !== 'idle';
  const openImport = (kind: typeof importKindRef.current, accept: string) => {
    importKindRef.current = kind;
    if (fileInputRef.current) {
      fileInputRef.current.accept = accept;
      fileInputRef.current.value = '';
      fileInputRef.current.click();
    }
  };
  const handleImportFile = async (file: File) => {
    const text = await file.text();
    try {
      const kind = importKindRef.current;
      if (kind === 'report') {
        const res = F.parseReportJson(text);
        const n = Object.keys(res).length;
        setTests((prev) => prev.map((x) => (res[x.tcId] ? { ...x, status: res[x.tcId].status, durationSec: res[x.tcId].duration ?? x.durationSec } : x)));
        setActiveTab('report');
        notify(tt('{f}: {n} test sonucu yüklendi (Report sekmesi). Canlı koşu değil, geçmiş koşu görüntüsü.', { f: file.name, n }));
      } else if (kind === 'traffic') {
        const rows = F.parseTrafficCsv(text);
        setIsTrafficPaused(true);
        setTraffic(rows);
        setActiveTab('traffic');
        notify(tt('{f}: {n} trafik kaydı yüklendi; canlı akış duraklatıldı.', { f: file.name, n: rows.length }));
      } else if (kind === 'station' && live) {
        const name = file.name.replace(/\.toml$/i, '').replace(/[^a-zA-Z0-9_.-]/g, '_') || 'imported';
        let r = await L.api<{ saved: boolean; problems: string[]; name: string }>('stations/import', { name, text });
        if (!r.saved && r.problems.length) {
          const ok = window.confirm(tt('{f} kontrolde sorun verdi:\n{p}\n\nYine de stations/{n}.toml olarak kaydedilsin mi?', { f: file.name, p: r.problems.slice(0, 8).join('\n'), n: name }));
          if (!ok) return notify(tt('{f} içe aktarılmadı.', { f: file.name }));
          r = await L.api('stations/import', { name, text, force: true });
        }
        await loadStations();
        setActiveStationId(name);
        setActiveTab('station');
        notify(tt('{f} → stations/{n}.toml olarak kaydedildi.', { f: file.name, n: name }));
      } else if (kind === 'station') {
        const st = F.parseStationToml(text);
        const id = file.name.replace(/\.toml$/i, '').replace(/[^a-zA-Z0-9_-]/g, '_') || 'imported';
        setStations((prev) => ({
          ...prev,
          [id]: { ...JSON.parse(JSON.stringify(station)), id, label: st.label ?? id, description: file.name, variant: st.variant ?? station.variant },
        }));
        setActiveStationId(id);
        setActiveTab('station');
        notify(tt('{f}: istasyon "{id}" eklendi (yalnızca bu görünümde) · {n} arayüz ({list}). Kalıcı olması için dosyayı stations/ klasörüne koyun.', { f: file.name, id, n: st.interfaces.length, list: st.interfaces.join(', ') || '—' }));
      } else if (kind === 'requirements') {
        const ids = F.parseRequirementsCsv(text);
        setRequirementIds(ids);
        const covered = new Set(tests.flatMap((x) => x.requirements));
        const missing = ids.filter((x) => !covered.has(x));
        notify(tt('{f}: {n} gereksinim · {c} testle kapsanıyor · kapsanmayan: {m}', { f: file.name, n: ids.length, c: ids.length - missing.length, m: (missing.slice(0, 6).join(', ') || t('yok')) + (missing.length > 6 ? '…' : '') }));
      }
    } catch (e) {
      notify(tt('{f} okunamadı: {e}', { f: file.name, e: (e as Error).message }));
    }
  };
  const copy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      notify(tt('Panoya kopyalandı: {x}', { x: text }));
    } catch {
      notify(text);
    }
  };
  const pytestCmd = live ? `ASL_STATION=stations/${station.id}.toml pytest` : `pytest --station=${station.id}${phaseFilter !== 'hepsi' ? ` --phase=${phaseFilter}` : ''}`;
  const tag = `${station.id}_variant_${station.variant}`;
  // Test case'ler: canlıda koddan toplanan her şey (@spec sınıf/test ayrı, precondition, after_event, rules, marker'lar
  // ve projede tanımlı precondition / event'ler); demoda arayüzdeki liste.
  const exportTestCases = async () => {
    try {
      const data = live
        ? await L.api<any>('tests')
        : { tests: tests.map((x) => ({ id: x.id, tc_id: x.tcId, file: x.file, class: x.className ?? '', name: x.name, line: x.line ?? null, spec: { description: x.description, requirements: x.requirements, type: x.level, priority: x.technique }, preconditions: x.preconditions })) };
      const out = { project: project?.root ?? '', exported: new Date().toISOString(), count: data.tests.length, conditions: data.conditions ?? {}, tests: data.tests };
      F.download(`testcases_${tag}.json`, JSON.stringify(out, null, 2), 'application/json');
      notify(tt("{n} test case dışa aktarıldı.", { n: out.count }));
    } catch (e) {
      notify(tt("Test case'ler alınamadı: {e}", { e: (e as Error).message }));
    }
  };
  const phases = Array.from(new Set(tests.map((x) => (live ? x.level : x.phase)).filter(Boolean))) as string[];
  const vscodeRoot = project?.root ? `vscode://file/${project.root.replace(/\\/g, '/')}` : '';
  const openVsCode = () => {
    if (vscodeRoot) window.open(vscodeRoot, '_blank');
    else notify(t('VS Code komutu: code . (arayüz sunucuda koşarken bağlantı yerel makinede açılır)'));
  };
  const lastRun = liveRun;

  const menus: MenuDef[] = [
    {
      id: 'file',
      label: 'Dosya',
      items: [
        { heading: 'Proje' },
        { label: 'Yeni proje…', hint: 'asl-ui new <klasör>', disabled: !live, onClick: () => setWizard('new') },
        { label: 'Aç…', hint: '[tool.asl]', disabled: !live, onClick: () => setWizard('open') },
        { label: 'Farklı kaydet…', hint: 'kopya (logs/, local.toml hariç)', disabled: !live, onClick: () => setWizard('saveas') },
        { separator: true },
        {
          label: 'Projeyi yeniden tara',
          hint: 'pyproject [tool.asl]',
          onClick: () =>
            live ? handleResetAll() : notify(t('Proje yeniden tarandı: tests/, stations/, dev/signals, kurallar ve mesaj sınıfları okundu (sahte).')),
        },
        { label: "Projeyi VS Code'da aç", hint: 'vscode://file/…', onClick: openVsCode },
        { separator: true },
        { heading: 'İstasyon' },
        ...Object.values(stations).map((s) => ({
          label: s.label === s.id ? s.id : `${s.id} · ${s.label}`,
          hint: `--station=${s.id}`,
          checked: s.id === station.id,
          disabled: busy,
          onClick: () => setActiveStationId(s.id),
        })),
        { separator: true },
        { label: live ? 'Projeyi yeniden oku' : 'Her şeyi sıfırla', hint: live ? project?.name ?? '' : 'demo', onClick: handleResetAll },
      ],
    },
    {
      id: 'import',
      label: 'İçe aktar',
      items: [
        { label: 'İstasyon dosyası…', hint: 'stations/<ad>.toml', disabled: busy, onClick: () => openImport('station', '.toml,text/plain') },
        ...(live
          ? []
          : ([
              { label: 'Geçmiş koşu raporu…', hint: 'results/<koşu>/report.json', onClick: () => openImport('report', '.json,application/json') },
              { label: 'Trafik kaydı…', hint: 'traffic.csv', onClick: () => openImport('traffic', '.csv,text/csv') },
            ] as MenuItem[])),
        { label: 'Gereksinim listesi…', hint: '--asl-requirements', onClick: () => openImport('requirements', '.csv,.txt,text/csv') },
        { separator: true },
        { heading: 'Koddan okunur (arayüzde düzenlenmez)' },
        { label: 'Mesaj sınıfları', hint: 'project = "modül:Sınıf"', onClick: () => setActiveTab('traffic') },
        { label: 'Signals eşlemesi', hint: 'signals', onClick: () => setActiveTab('signals') },
        { label: 'Kurallar', hint: 'rules · @use_rules', onClick: () => setActiveTab('rules') },
        { label: 'Testler ve @spec', hint: 'pytest --collect-only', onClick: () => (live ? loadTests(true).then((n) => notify(tt('{n} test toplandı', { n }))) : setActiveTab('tests')) },
      ],
    },
    {
      id: 'export',
      label: 'Dışa aktar',
      items: [
        ...(live && lastRun
          ? ([
              { heading: 'Son koşu (sunucudaki dosyalar)' },
              { label: 'Trafik', hint: 'traffic.csv', onClick: () => window.open(L.fileUrl(lastRun, 'traffic.csv'), '_blank') },
              { label: 'Hatalar', hint: 'errors.log', onClick: () => window.open(L.fileUrl(lastRun, 'errors.log'), '_blank') },
              { label: 'Test kimlikleri', hint: 'spec.csv', onClick: () => window.open(L.fileUrl(lastRun, 'spec.csv'), '_blank') },
              { separator: true },
            ] as MenuItem[])
          : []),
        { heading: 'Testler' },
        { label: "Test case'ler (JSON)", hint: 'testcases.json', onClick: () => void exportTestCases() },
        { separator: true },
        { heading: 'Rapor' },
        { label: 'Rapor (JSON)', hint: 'report.json', onClick: () => F.download(`report_${tag}.json`, F.reportJson(station, tests, rules, violations), 'application/json') },
        { label: 'Rapor (HTML)', hint: 'report.html', onClick: () => F.download(`report_${tag}.html`, F.reportHtml(station, tests, violations), 'text/html') },
        { label: 'JUnit XML', hint: 'junit.xml (CI)', onClick: () => F.download(`junit_${tag}.xml`, F.junitXml(station, tests), 'application/xml') },
        { label: 'İzlenebilirlik matrisi', hint: 'gereksinim × test .csv', onClick: () => F.download(`traceability_${tag}.csv`, F.traceMatrixCsv(tests), 'text/csv') },
        { label: 'Test adımları', hint: 'steps.md', onClick: () => F.download('steps.md', F.stepsMd(tests), 'text/markdown') },
        { separator: true },
        { heading: 'Kayıt' },
        { label: 'Trafik', hint: 'traffic.csv', onClick: () => F.download(`traffic_${tag}.csv`, F.trafficCsv(traffic), 'text/csv') },
        { label: 'Ölçüm (eklenen sinyaller)', hint: 'signals.csv', onClick: () => F.download(`signals_${tag}.csv`, F.signalsCsv(signals), 'text/csv') },
        { label: 'Kural ihlalleri', hint: 'violations.json', onClick: () => F.download(`violations_${tag}.json`, JSON.stringify(violations, null, 2), 'application/json') },
        { separator: true },
        { heading: 'Yapılandırma' },
        { label: 'İstasyon dosyası', hint: `stations/${station.id}.toml`, onClick: () => F.download(`${station.id}.toml`, F.stationToml(station), 'text/plain') },
        { label: 'Kural dökümü', hint: 'rules (salt okunur)', onClick: () => F.download(`rules_${tag}.py`, F.rulesPy(rules), 'text/x-python') },
        { label: 'pytest komutunu kopyala', hint: pytestCmd, onClick: () => copy(pytestCmd) },
      ],
    },
    {
      id: 'bench',
      label: 'Bench',
      items: live
        ? [
            { label: benchSession?.open ? "Bench'i kapat" : "Bench'i aç", hint: `station=${station.id}`, disabled: runOwner !== 'idle', onClick: () => void benchOpenClose(!benchSession?.open) },
            { label: 'Etkileşimli Bench…', hint: 'Bench → Etkileşimli', onClick: () => { setActiveTab('station'); setStationSubTab((p) => ({ tab: 'live', n: (p?.n ?? 0) + 1 })); } },
            { separator: true },
            { heading: 'İstasyon' },
            { label: 'İstasyonu denetle', hint: `stations/${station.id}.toml`, disabled: runOwner !== 'idle', onClick: () => void stationTool('check') },
            { label: 'İstasyon dosyası…', hint: 'Bench → İstasyon dosyası', onClick: () => { setActiveTab('station'); setStationSubTab((p) => ({ tab: 'file', n: (p?.n ?? 0) + 1 })); } },
            { separator: true },
            { heading: 'Donanım (açık Bench)' },
            { label: liveBench?.power.is_on ? 'Güç kapat' : 'Güç aç', hint: liveBench?.power.kind === 'manual' ? t('operatöre sorulur') : 'power.on()/off()', disabled: !benchSession?.open, onClick: () => void benchCmd('power', { on: !liveBench?.power.is_on }) },
            { label: 'Güç kes-aç (power cycle)', hint: liveBench?.dut ? 'dut.restart()' : 'power.cycle()', disabled: !benchSession?.open, onClick: () => void benchCmd('power_cycle') },
            ...(liveBench?.dut
              ? liveBench.dut.requests.map((r) => ({ label: tt('DUT → {s}', { s: r }), hint: `dut.request("${r}")`, onClick: () => void benchCmd('dut_request', { state: r }) }))
              : []),
          ]
        : [
        { label: benchOpen ? "Bench'i kapat" : "Bench'i aç", hint: 'Bench.open()/close()', disabled: busy || live, onClick: handleToggleOpenBench },
        { separator: true },
        { heading: 'asl-station' },
        {
          label: 'Durum',
          hint: `asl-station status ${station.id}`,
          onClick: () => {
            if (!live) notify(tt('status: {s} · {c}/{n} arayüz bağlı · PSU {p} · DEV {d}', { s: station.id, c: station.channels.filter((c) => c.connected).length, n: station.channels.length, p: station.power.outputOn ? t('açık') : t('kapalı'), d: dev.state }));
            else stationTool('status');
          },
        },
        {
          label: 'Kontrol et',
          hint: `asl-station check ${station.id}`,
          onClick: () => {
            if (!live) notify(`check: ${station.channels.map((c) => `${c.name} ${c.connected ? '✓' : '✖'}`).join(' · ')}`);
            else stationTool('check');
          },
        },
        {
          label: 'Uygula',
          hint: `asl-station apply ${station.id}`,
          disabled: busy || (!live && localOverridesCount === 0),
          onClick: () => {
            if (!live) {
              setLocalOverridesCount(0);
              notify(t('apply: servis başlatıldı, INI güncellendi, configure yazıldı (idempotent).'));
            } else stationTool('apply');
          },
        },
        { separator: true },
        { heading: 'Donanım' },
        { label: station.power.outputOn ? 'Güç kapat' : 'Güç aç', hint: station.power.type, disabled: busy || live, onClick: () => updateActiveStation({ ...station, power: { ...station.power, outputOn: !station.power.outputOn } }) },
        { label: 'Güç kes-aç (power cycle)', hint: 'power.cycle()', disabled: busy || live, onClick: () => handleDevAction('power_cycle') },
        { label: 'IBIT başlat', hint: 'dut_cmd IBIT', disabled: busy || live || !benchOpen, onClick: () => handleDevAction('run_ibit') },
        { label: 'DUT hazır olana kadar bekle', hint: 'dut.ensure(OPERATIONAL)', disabled: busy || live, onClick: () => notify(tt('dut.ensure(OPERATIONAL): şu an {d}', { d: dev.state })) },
        { separator: true },
        { heading: 'Bench parçaları' },
        { label: 'Comm, node, güç, servisler…', hint: 'Bench', onClick: () => setActiveTab('station') },
        { label: 'Test bağlamını sıfırla', hint: 'bench.reset()', disabled: busy || live, onClick: () => notify(t('reset: son resetten sonra eklenen aboneler ve kurallar kaldırıldı; run/suite kapsamı korunur.')) },
          ],
    },
    {
      id: 'run',
      label: 'Koşu',
      items: [
        { label: 'Tümünü koş', hint: pytestCmd, disabled: busy, onClick: () => handleRunAll('ui') },
        { label: 'Koşuyu durdur', hint: 'Ctrl+C', disabled: !live || runOwner !== 'ui', onClick: liveStop },
        { label: 'VS Code koşusunu izle', hint: 'results/<koşu>/live.jsonl', disabled: busy, onClick: () => handleRunAll('vscode') },
        { label: 'Seçili test / dosya…', hint: 'Tests & Steps', onClick: () => setActiveTab('tests') },
        { separator: true },
        { heading: live ? 'Test türü (@spec type)' : 'Faz (--phase)' },
        ...['hepsi', ...(phases.length || live ? phases : ['power-up', 'operation', 'diagnostics', 'bus', 'shutdown'])].map((p) => ({
          label: p,
          checked: phaseFilter === p,
          disabled: busy,
          onClick: () => setPhaseFilter(p),
        })),
        { separator: true },
        { heading: 'Seçenekler' },
        ...(variantNames.length
          ? variantNames.map((v) => ({ label: `Variant ${v}`, checked: station.variant === v, disabled: variantLocked, hint: live ? `${station.id}.toml` : '@variant', onClick: () => void selectVariant(v) }))
          : [{ label: "Variant (projede tanımlı değil)", hint: '[tool.asl] variants', disabled: true, onClick: () => undefined }]),
        ...(live
          ? []
          : [
              { label: 'Strict (test standardı kuralları)', checked: strictMode, hint: '--asl-strict', disabled: busy, onClick: () => setStrictMode((s) => !s) },
            ]),
      ],
    },
    {
      id: 'view',
      label: 'Görünüm',
      items: [
        ...NAV_TABS.map((tab) => ({ label: tab.label, checked: activeTab === tab.id, onClick: () => setActiveTab(tab.id) })),
        { separator: true },
        { heading: 'Dil / Language' },
        { label: 'Türkçe', checked: lang === 'tr', onClick: () => setLang('tr') },
        { label: 'English', checked: lang === 'en', onClick: () => setLang('en') },
        { separator: true },
        { label: isDark ? 'Açık tema' : 'Koyu tema', onClick: () => setIsDark((d) => !d) },
        { label: 'Trafiği duraklat', checked: isTrafficPaused, onClick: () => setIsTrafficPaused((p) => !p) },
        { label: 'Ölçümü duraklat', checked: isSignalsPaused, onClick: () => setIsSignalsPaused((p) => !p) },
      ],
    },
    {
      id: 'tools',
      label: 'Araçlar',
      items: live
        ? [
            { label: 'Kural ekle…', hint: 'Rules · @rules', onClick: () => setActiveTab('rules') },
            { label: 'Mesaj gönder…', hint: 'Bench → Etkileşimli', disabled: !benchSession?.open, onClick: () => { setActiveTab('station'); setStationSubTab((p) => ({ tab: 'live', n: (p?.n ?? 0) + 1 })); } },
            { label: 'Mesaj sınıfları…', hint: '[tool.asl] messages', onClick: () => { setActiveTab('station'); setStationSubTab((p) => ({ tab: 'messages', n: (p?.n ?? 0) + 1 })); } },
            { label: 'Header…', hint: 'header.py', onClick: () => { setActiveTab('station'); setStationSubTab((p) => ({ tab: 'header', n: (p?.n ?? 0) + 1 })); } },
            { separator: true },
            { label: 'Son koşunun raporunu oluştur', hint: 'asl-report', disabled: !(lastRun || reportRuns[0]?.id) || runOwner !== 'idle', onClick: () => void makeReport(lastRun || reportRuns[0]?.id || '') },
            { label: 'Testleri yeniden topla', hint: 'pytest --collect-only', disabled: runOwner !== 'idle', onClick: () => loadTests(true).then((n) => notify(tt('{n} test toplandı', { n }))) },
          ]
        : [
        { label: 'Kural kodu oluştur…', hint: 'Rules', onClick: () => { setActiveTab('rules'); notify(t('Rules sekmesinde Kurallar → "Kural kodu oluştur…"')); } },
        { label: 'Manual-step penceresini dene', hint: 'Manual.ask()', disabled: busy, onClick: () => { promptManualStep('DEMO', t('Operatör penceresi deneme: devam edilsin mi?')).then((ok) => notify(tt('Operatör cevabı: {a}', { a: ok ? t('Evet') : t('Hayır') }))); } },
        { label: 'Mesaj gönder (tek sefer)…', hint: 'comm.send()', disabled: !benchOpen, onClick: () => setActiveTab('traffic') },
        { label: 'İhlalleri temizle', hint: `${violations.length}`, onClick: () => { setViolations([]); setRules((p) => p.map((r) => ({ ...r, violationCount: 0 }))); } },
      ],
    },
    {
      id: 'help',
      label: 'Yardım',
      items: [
        { label: 'Arayüz kılavuzu', hint: 'docs/kilavuz/arayuz_kilavuzu.html', onClick: () => (live ? openDoc('arayuz_kilavuzu') : notify(t('Kurulum ve kullanım: repoda docs/kilavuz/arayuz_kilavuzu.html (asl-ui).'))) },
        { label: 'Kod kılavuzu', hint: 'docs/kilavuz/kod_kilavuzu.html', onClick: () => (live ? openDoc('kod_kilavuzu') : notify(t('Kod kılavuzu: repoda docs/kilavuz/kod_kilavuzu.html.'))) },
        { separator: true },
        { label: 'Tek donanım sahibi kuralı', onClick: () => notify(t("Donanımı aynı anda tek sahip kullanır: bir koşu (VS Code ya da arayüz) ya da arayüzde açık Bench. Bench açıkken Run testleri o Bench'in içinde koşar.")) },
        { label: 'Hakkında', hint: live ? `asl-ui · ${project?.name ?? ''}` : 'demo', onClick: () => notify(live ? tt('asl-ui · proje: {n} · {r} · Python: {p}', { n: project?.name ?? '', r: project?.root ?? '', p: (project as any)?.python ?? '' }) : t('ASLTestSuite örnek arayüz. Sunucu yok: demo veri gösteriliyor. Gerçek proje için: asl-ui')) },
      ],
    },
  ];

  return (
    <div className="h-screen w-screen flex flex-col overflow-hidden bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-slate-100">
      {wizard && live && (
        <ProjectWizard mode={wizard} current={project?.root ?? ''} locked={runOwner !== 'idle' || benchOwnsHw} onClose={() => setWizard(null)} />
      )}
      <MenuBar
        menus={menus}
        right={
          <span className="flex items-center gap-3">
            <span className="font-mono text-[10px] text-slate-400 hidden md:inline">
              {phaseFilter !== 'hepsi' ? `${live ? 'type' : '--phase'}=${phaseFilter} · ` : ''}{strictMode && !live ? 'strict · ' : ''}{requirementIds.length ? tt('{n} gereksinim yüklü', { n: requirementIds.length }) + ' · ' : ''}stations/{station.id}.toml
            </span>
            <span
              title={live ? project?.root : t('Sunucu yok: demo veri. Gerçek proje için asl-ui çalıştırın.')}
              className={`px-1.5 py-0.5 rounded text-[10px] font-mono border ${live ? 'border-emerald-500/40 text-emerald-500' : mode === 'detecting' ? 'border-slate-500/40 text-slate-400' : 'border-amber-500/40 text-amber-500'}`}
            >
              {live ? `${t('Canlı')} · ${project?.name ?? ''}` : mode === 'detecting' ? '…' : 'Demo'}
            </span>
            <span className="flex rounded border border-slate-300 dark:border-slate-700 overflow-hidden text-[10px] font-mono">
              {(['tr', 'en'] as const).map((l) => (
                <button
                  key={l}
                  type="button"
                  onClick={() => setLang(l)}
                  className={`px-1.5 py-0.5 ${lang === l ? 'bg-sky-600 text-white' : 'text-slate-500 hover:text-slate-200'}`}
                >
                  {l.toUpperCase()}
                </button>
              ))}
            </span>
          </span>
        }
      />
      <input
        ref={fileInputRef}
        type="file"
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) handleImportFile(f);
        }}
      />
      {toast && (
        <div className="fixed bottom-4 right-4 z-[60] max-w-md px-3.5 py-2.5 rounded-md border border-sky-500/40 bg-white dark:bg-[#131A27] shadow-2xl text-xs text-slate-700 dark:text-slate-200 flex items-start gap-2">
          <span className="flex-1 break-words">{toast}</span>
          <button type="button" onClick={() => setToast(null)} className="text-slate-400 hover:text-slate-200">
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}
      {/* Top Bar Contract: Zone 1 (Wordmark) — Zone 2 (5 Single-Line Nav Tabs) — Zone 3 (Open/Close Bench CTA) */}
      <header className="h-14 shrink-0 px-6 border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101622] flex items-center justify-between gap-8">
        <a
          href="#top"
          onClick={(e) => {
            e.preventDefault();
            setActiveTab('station');
          }}
          className="text-lg font-bold tracking-tight text-slate-900 dark:text-white whitespace-nowrap shrink-0"
        >
          ASLTestSuite
        </a>

        <nav className="flex items-center gap-6 overflow-x-auto no-scrollbar">
          {NAV_TABS.map((tab) => {
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`relative py-4 text-sm font-medium transition-colors whitespace-nowrap shrink-0 border-b-2 ${
                  active
                    ? 'text-sky-600 dark:text-sky-400 border-sky-500'
                    : 'text-slate-600 dark:text-slate-400 border-transparent hover:text-slate-900 dark:hover:text-slate-200'
                }`}
              >
                {t(tab.label)}
              </button>
            );
          })}
        </nav>

        <div className="shrink-0">
          <button
            type="button"
            onClick={handleToggleOpenBench}
            disabled={runOwner !== 'idle' && !(live && benchSession?.open)}
            title={live ? t("Etkileşimli Bench: istasyonla ayrı süreçte açılır, açıkken test koşusu başlatılamaz (tek sahip).") : runOwner !== 'idle' ? t("Koşu sürerken donanım pytest'te: Bench açılıp kapatılamaz (tek sahip kuralı)") : t("Bench'i arayüzden aç/kapat (donanım arayüze geçer)")}
            className={`px-4 py-2 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 flex items-center gap-1.5 disabled:opacity-40 disabled:cursor-not-allowed ${
              (live ? benchSession?.open : benchOpen)
                ? 'bg-rose-600 hover:bg-rose-500 text-white'
                : 'bg-sky-600 hover:bg-sky-500 text-white'
            }`}
          >
            {(live ? benchSession?.open : benchOpen) ? (
              <>
                <Square className="w-3.5 h-3.5" />
                Close Bench
              </>
            ) : (
              <>
                <Play className="w-3.5 h-3.5" />
                Open Bench
              </>
            )}
          </button>
        </div>
      </header>

      {/* Secondary Workspace Telemetry & Context Strip */}
      <div className="h-10 shrink-0 px-6 border-b border-slate-200 dark:border-slate-800 bg-slate-100/70 dark:bg-[#0D121C] flex items-center justify-between gap-4 text-xs">
        <div className="flex items-center gap-4 min-w-0 font-mono tabular-nums">
          <span className="text-slate-500 dark:text-slate-400 shrink-0">
            station=<strong className="text-slate-900 dark:text-white">{station.id}</strong>
          </span>
          {stripShown && (<>
          {(!live || variantNames.length > 0) && (<>
          <span aria-hidden="true" className="text-slate-300 dark:text-slate-700">·</span>
          <span className="text-slate-500 dark:text-slate-400 shrink-0" title={!variantNames.length ? t('Bu projede variant yok ([tool.asl] variants).') : variantLocked ? t('Koşu ya da Bench sürerken variant değişmez.') : t('İstasyon dosyasındaki variant satırı')}>
            variant=
            {live && variantNames.length > 0 ? (
              <select
                aria-label="variant"
                value={station.variant}
                disabled={variantLocked}
                onChange={(e) => void selectVariant(e.target.value)}
                className="ml-0.5 rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#131A27] font-semibold text-sky-600 dark:text-sky-400 disabled:opacity-60"
              >
                {!variantNames.includes(station.variant) && <option value={station.variant}>{station.variant}</option>}
                {variantNames.map((v) => (
                  <option key={v} value={v}>
                    {v}
                  </option>
                ))}
              </select>
            ) : (
              <strong className={live ? 'text-slate-400' : 'text-sky-600 dark:text-sky-400'}>{station.variant}</strong>
            )}
          </span>
          </>)}
          {!(live && station.dutClass === '') && (
            <>
          <span aria-hidden="true" className="text-slate-300 dark:text-slate-700">·</span>
          <span
            className={
              devState === 'OPERATIONAL'
                ? 'text-emerald-600 dark:text-emerald-400'
                : devState === 'LOST' || devState === 'FAULT' || devState === 'NO_RESPONSE'
                  ? 'text-rose-500'
                  : 'text-amber-500'
            }
          >
            DEV: {devState}
          </span>
            </>
          )}
          {!(live && station.hasPower === false) && (<>
          <span aria-hidden="true" className="text-slate-300 dark:text-slate-700 hidden md:inline">·</span>
          <span className="hidden md:inline text-slate-600 dark:text-slate-300">
            PSU:{' '}
            {liveBench
              ? liveBench.power.is_on === null ? '?' : liveBench.power.is_on ? 'ON' : 'OFF'
              : station.power.outputOn
                ? `${station.power.measuredVoltageV.toFixed(2)}V / ${station.power.measuredCurrentA.toFixed(2)}A`
                : 'OFF'}
          </span>
          </>)}
          <span aria-hidden="true" className="text-slate-300 dark:text-slate-700 hidden lg:inline">·</span>
          <span className="hidden lg:inline text-slate-500 dark:text-slate-400">
            {t('Donanım')}: {liveBench ? t('etkileşimli Bench') : runOwner === 'idle' ? (benchOpen && !live ? t('arayüz') : t('boş')) : runOwner === 'vscode' ? t('pytest (VS Code / terminal)') : t('pytest (arayüzden başlatıldı)')}
          </span>
          </>)}
          {runProgress && (
            <>
              <span aria-hidden="true" className="text-slate-300 dark:text-slate-700">·</span>
              <span className="flex items-center gap-2 shrink-0 text-violet-500 dark:text-violet-300">
                <span>{t('Koşu')} {runProgress.done}/{runProgress.total}</span>
                <span className="w-24 h-1.5 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                  <span
                    className="block h-full bg-violet-500 transition-all"
                    style={{ width: `${(runProgress.done / Math.max(1, runProgress.total)) * 100}%` }}
                  />
                </span>
                {runProgress.current && <span className="text-slate-500 dark:text-slate-400">{runProgress.current}</span>}
              </span>
            </>
          )}
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {!stripPinned && (
            <button
              type="button"
              onClick={() => setStripOpen((o) => !o)}
              title={stripOpen ? t('Ayrıntıyı gizle') : t('Variant, DEV, PSU ve donanım sahibini göster')}
              className="px-1.5 py-1 text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200"
            >
              {stripOpen ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            </button>
          )}
          <button
            type="button"
            onClick={() => setStripPinned((v) => !v)}
            title={stripPinned ? t('Sabitlemeyi kaldır') : t('Ayrıntıyı hep göster (sabitle)')}
            className={`px-1.5 py-1 hover:text-slate-800 dark:hover:text-slate-200 ${stripPinned ? 'text-sky-500' : 'text-slate-500 dark:text-slate-400'}`}
          >
            {stripPinned ? <PinOff className="w-3.5 h-3.5" /> : <Pin className="w-3.5 h-3.5" />}
          </button>
          <button
            type="button"
            onClick={handleResetAll}
            title={live ? t('İstasyonları ve testleri projeden yeniden okur') : undefined}
            className="px-2 py-1 text-xs text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200 flex items-center gap-1 whitespace-nowrap"
          >
            <RotateCcw className="w-3 h-3" />
            {live ? t('Yeniden oku') : t("Sıfırla")}
          </button>
          <button
            type="button"
            onClick={() => setIsDark((d) => !d)}
            className="px-2.5 py-1 text-xs rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 flex items-center gap-1.5 whitespace-nowrap"
          >
            {isDark ? <Sun className="w-3.5 h-3.5 text-amber-400" /> : <Moon className="w-3.5 h-3.5" />}
            {isDark ? t('Açık tema') : t('Koyu tema')}
          </button>
        </div>
      </div>

      {/* Main Tab Viewport */}
      <div className="flex-1 min-h-0 flex flex-col overflow-hidden">
        {activeTab === 'station' && (
          <StationBenchView
            station={shownStation}
            allStations={Object.values(stations)}
            benchOpen={live ? !!benchSession?.open : benchOpen}
            dev={
              live
                ? {
                    ...dev,
                    state: (liveBench?.dut?.state ?? (liveBench ? '—' : t('Bench kapalı'))) as DevUnitState['state'],
                    heartbeatMsg: (station.dutClass || '').split(':').pop() || '—',
                  }
                : dev
            }
            messages={messages}
            traffic={traffic}
            runOwner={runOwner}
            dutRequests={liveBench?.dut?.requests ?? []}
            onDutRequest={(r) => void benchCmd('dut_request', { state: r })}
            rules={rules}
            violations={violations}
            tests={tests}
            localOverridesCount={localOverridesCount}
            onToggleBenchOpen={handleToggleOpenBench}
            onNavigateTab={(tab) => setActiveTab(tab)}
            onSendMessageOnce={handleSendMessageOnce}
            onSelectStation={(id) => setActiveStationId(id)}
            onCreateStation={(newId, label, description, baseId) => {
              const template = stations[baseId] || stations.lab1;
              const created: StationConfig = {
                ...JSON.parse(JSON.stringify(template)),
                id: newId,
                label,
                description,
              };
              setStations((prev) => ({ ...prev, [newId]: created }));
              setActiveStationId(newId);
              setLocalOverridesCount((c) => c + 1);
            }}
            variants={variantNames}
            variantLocked={variantLocked}
            onSelectVariant={(variant: VariantId) => void selectVariant(variant)}
            onUpdateStation={live ? () => notify(t('Kalıcı ayarlar istasyon dosyasında değişir: sağ paneldeki "İstasyon dosyasında düzenle" ya da Bench → İstasyon dosyası.')) : updateActiveStation}
            onUpdateDev={(patch) => setDev((prev) => ({ ...prev, ...patch }))}
            onToggleChannelConnection={(chId) => {
              if (live) {
                if (!benchSession?.open) return notInLive();
                const ch = shownStation.channels.find((c) => c.id === chId);
                if (!ch) return;
                return void benchCmd('link', { channel: ch.name, connect: !ch.connected }).then((r: any) => {
                  if (r) notify(tt(r.connected ? '{c}: adaptör bağlandı' : '{c}: adaptör bağlantısı kesildi (aynı adaptördeki kanallar da)', { c: ch.name }));
                });
              }
              updateActiveStation({
                ...station,
                channels: station.channels.map((c) =>
                  c.id === chId ? { ...c, connected: !c.connected } : c
                ),
              });
            }}
            onDevAction={handleDevAction}
            onTogglePsuOutput={() => {
              if (live) {
                if (!benchSession?.open) return notInLive();
                return void benchCmd('power', { on: !liveBench?.power.is_on });
              }
              updateActiveStation({
                ...station,
                power: { ...station.power, outputOn: !station.power.outputOn },
              });
            }}
            onChangePsuTarget={(v, i) => {
              if (live) return notify(t('Güç kaynağı çıkış değerleri istasyon dosyasında ([power.output.N]) değişir; Bench açılırken yazılır.'));
              updateActiveStation({
                ...station,
                power: { ...station.power, setVoltageV: v, setCurrentA: i },
              });
            }}
            onChangeNodeScenario={(nodeId, scenario) => {
              if (live) {
                if (!benchSession?.open) return notInLive();
                const ln = liveNode(nodeId);
                if (!ln || !('scenario' in ln.attrs))
                  return notify(tt('{n}: node sınıfında "scenario" özelliği yok; senaryo seçilemez', { n: nodeId }));
                return void benchCmd('node_set', { name: nodeId, attr: 'scenario', value: scenario });
              }
              updateActiveStation({
                ...station,
                nodes: station.nodes.map((n) =>
                  n.id === nodeId ? { ...n, activeScenario: scenario } : n
                ),
              });
            }}
            onToggleNodeEnabled={(nodeId) => {
              if (live) {
                if (!benchSession?.open) return notInLive();
                const ln = liveNode(nodeId);
                if (!ln) return;
                return void benchCmd(ln.open ? 'node_close' : 'node_open', { name: nodeId });
              }
              updateActiveStation({
                ...station,
                nodes: station.nodes.map((n) =>
                  n.id === nodeId ? { ...n, enabled: !n.enabled } : n
                ),
              });
            }}
            onToggleService={(srvId) => {
              if (live) {
                if (!benchSession?.open) return notInLive();
                const on = !(liveBench?.services || []).find((x) => x.name === srvId)?.on;
                return void benchCmd('service', { name: srvId, on }).then((r: any) => {
                  if (r) notify(tt(on ? '{s} açıldı' : '{s} kapatıldı (koşu dosyasına yazmıyor)', { s: srvId }));
                });
              }
              updateActiveStation({
                ...station,
                services: station.services.map((s) =>
                  s.id === srvId ? { ...s, enabled: !s.enabled } : s
                ),
              });
            }}
            header={
              live ? (
                <HeaderPanel
                  locked={runOwner !== 'idle' || benchOwnsHw}
                  onSaved={() => {
                    notify(t('Header yazıldı; testler yeniden toplanıyor…'));
                    loadTests(true);
                  }}
                />
              ) : undefined
            }
            openSubTab={stationSubTab}
            messagesPanel={
              live ? (
                <MessagesPanel
                  focus={messagesFocus}
                  locked={runOwner !== 'idle' || benchOwnsHw}
                  benchOpen={!!benchSession?.open}
                  projectRoot={project?.root ?? ''}
                  notify={notify}
                  onFilterTrace={filterTrace}
                  onCreateInBench={(cls) => {
                    setBenchPreset((p) => ({ cls, n: (p?.n ?? 0) + 1 }));
                    setStationSubTab((p) => ({ tab: 'live', n: (p?.n ?? 0) + 1 }));
                  }}
                  onSettingsChanged={() => loadTests(true)}
                />
              ) : undefined
            }
            interactive={
              live ? (
                <BenchControl
                  station={station.id}
                  session={benchSession}
                  locked={runOwner !== 'idle'}
                  onOpen={() => benchOpenClose(true)}
                  onClose={() => benchOpenClose(false)}
                  cmd={benchCmd}
                  preset={benchPreset}
                />
              ) : undefined
            }
            editor={{
              live,
              variant: station.variant,
              variantChannels: variantInfo?.variants.find((v) => v.name === station.variant && !v.error)?.channels,
              defaultStation,
              defaults: (project?.tool_asl as Record<string, any>) ?? {},
              onStationsChanged: async () => {
                await loadStations();
                loadVariants();
                try {
                  setProject(await L.api<L.ServerProject>('project'));
                } catch {
                  /* the editor shows its own message */
                }
              },
              onApply: () => stationTool('apply'),
            }}
            onApplyStation={() => (live ? void stationTool('apply') : setLocalOverridesCount(0))}
          />
        )}

        {activeTab === 'tests' && (
          <TestsStepsView
            tests={typeTests}
            projectRoot={project?.root}
            conditions={conditions}
            onTestsChanged={live ? () => { notify(t('Dekoratörler yazıldı; testler yeniden toplanıyor…')); loadTests(true); } : undefined}
            onShowInTrace={(t) => {
              setTraceFocus(t);
              setActiveTab('traffic');
            }}
            ruleInfo={live ? ruleInfo : undefined}
            variant={station.variant}
            runOwner={runOwner}
            strictMode={strictMode}
            liveStreamLines={liveStreamLines}
            onToggleStrictMode={() => setStrictMode((s) => !s)}
            hideStrict={live}
            onRunTest={handleRunTest}
            onRunFile={handleRunFile}
            onRunAll={() => handleRunAll('ui')}
            onSimulateVsCodeRun={() => handleRunAll('vscode')}
            onUpdateTestCode={(id, code) =>
              setTests((prev) => prev.map((t) => (t.id === id ? { ...t, pythonCode: code } : t)))
            }
            onUpdateTestMeta={(id, patch) =>
              setTests((prev) => prev.map((t) => (t.id === id ? { ...t, ...patch } : t)))
            }
          />
        )}

        {activeTab === 'rules' && (
          <RulesView
            variant={live && variantNames.length ? station.variant : undefined}
            variantError={live ? ruleInfo?.variants?.[station.variant]?.error : undefined}
            rules={live ? L.liveRules(ruleInfo, tests, violations, station.variant) : rules}
            violations={violations}
            liveAdd={
              live
                ? {
                    tests,
                    commonSpec: ruleInfo?.spec || undefined,
                    onWritten: (path) => {
                      notify(tt('Kural yazıldı: {p}. Testler ve kurallar yeniden okunuyor…', { p: path }));
                      loadTests(true);
                    },
                  }
                : undefined
            }
            liveControl={
              live
                ? {
                    open: !!liveBench,
                    suspended: liveBench?.rule_state?.suspended ?? [],
                    allowed: liveBench?.rule_state?.allowed ?? [],
                    onSuspend: (key, on) => void benchCmd('rule_state', { key, suspended: on }),
                    onAllow: (key, on) => void benchCmd('rule_state', { key, allowed: on }),
                  }
                : undefined
            }
            onShowInTrace={(t) => {
              setTraceFocus(t);
              setActiveTab('traffic');
            }}
            onChangeRuleState={(ruleId, state: RuleState) =>
              setRules((prev) => prev.map((r) => (r.id === ruleId ? { ...r, state } : r)))
            }
            onAddRule={(rule) =>
              setRules((prev) => [
                ...prev,
                { ...rule, id: `rule-${Date.now()}`, violationCount: 0 },
              ])
            }
            onClearViolations={() => {
              setViolations([]);
              setRules((prev) => prev.map((r) => ({ ...r, violationCount: 0 })));
            }}
          />
        )}

        {activeTab === 'traffic' && (
          <TrafficMessagesView
            traffic={traffic}
            marks={live ? traceMarks : []}
            messages={live ? liveMessages : messages}
            live={live}
            onDecode={live ? decodeRow : undefined}
            onDecodeMany={live ? decodeRows : undefined}
            presetQuery={tracePreset}
            benchOpen={!!benchSession?.open}
            onShowMessageClass={live ? (name) => { setActiveTab('station'); setStationSubTab((p) => ({ tab: 'messages', n: (p?.n ?? 0) + 1 })); setMessagesFocus((p) => ({ name, n: (p?.n ?? 0) + 1 })); } : undefined}
            onCreateInBench={live ? (cls) => { setBenchPreset((p) => ({ cls, n: (p?.n ?? 0) + 1 })); setActiveTab('station'); setStationSubTab((p) => ({ tab: 'live', n: (p?.n ?? 0) + 1 })); } : undefined}
            benchPanel={live && benchSession?.open && benchSession.bench ? <BenchMessages state={benchSession.bench} cmd={benchCmd} preset={benchPreset} /> : undefined}
            channelOrder={station.channels.filter((c) => !c.variantOnly || c.variantOnly === station.variant).map((c) => c.name)}
            violations={violations}
            focusTimeSec={traceFocus}
            onClearFocus={() => setTraceFocus(null)}
            isPaused={isTrafficPaused}
            onTogglePause={() => setIsTrafficPaused((p) => !p)}
            onClearTraffic={() => setTraffic([])}
            onSendMessageOnce={handleSendMessageOnce}
            onChangeFaultInjection={(msgId, fault) =>
              setMessages((prev) =>
                prev.map((m) => (m.id === msgId ? { ...m, faultInjection: fault } : m))
              )
            }
          />
        )}

        {activeTab === 'signals' && (
          <MeasurementView
            liveNote={live ? t("Koşunun trafiğinden: bir mesaj ve alanını ekleyin. Koşu sürerken grafik 2 s'de bir yenilenir.") : undefined}
            available={live ? measureStreams : undefined}
            spanSec={live ? measureSpan : undefined}
            onAddSignal={(stream, path) => {
              const id = `${stream}|${path}`;
              setLiveSignals((prev) =>
                prev.some((x) => x.id === id)
                  ? prev
                  : [
                      ...prev,
                      {
                        id, name: `${stream.split('|')[1]}.${path}`, unit: '', minLimit: NaN, maxLimit: NaN, scaleMin: 0, scaleMax: 1,
                        color: SIGNAL_COLORS[prev.length % SIGNAL_COLORS.length], enabled: true,
                        variantASource: `${stream.split('|')[0]} ${stream.split('|')[2]}`, variantBSource: `${stream.split('|')[0]} ${stream.split('|')[2]}`, samples: [],
                      },
                    ]
              );
            }}
            onRemoveSignal={live ? (id) => setLiveSignals((prev) => prev.filter((x) => x.id !== id)) : undefined}
            signals={live ? liveSignals : signals}
            variant={station.variant}
            isPaused={isSignalsPaused}
            onTogglePause={() => setIsSignalsPaused((p) => !p)}
            onToggleSignal={(id) =>
              (live ? setLiveSignals : setSignals)((prev) =>
                prev.map((s) => (s.id === id ? { ...s, enabled: !s.enabled } : s))
              )
            }
          />
        )}

        {activeTab === 'report' && (
          live ? (
            <RunReport
              runs={reportRuns}
              run={reportRun}
              report={runReport}
              onSelectRun={(id) => {
                if (id === reportRun) return;
                setRunReport(null);
                setReportRun(id);
                loadReport(id);
              }}
              fileUrl={(name) => L.fileUrl(reportRun, name)}
              onMakeReport={async () => {
                const r = await makeReport(reportRun);
                await loadReport(reportRun);
                if (r?.report) window.open(L.fileUrl(reportRun, 'report.html'), '_blank');
              }}
            />
          ) : <ReportView
            tests={tests}
            violations={violations}
            stationId={station.id}
            variant={station.variant}
          />
        )}
      </div>

      {/* Operator Manual.verify / Manual.step Popup Modal */}
      {manualPrompt && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131A27] p-5 space-y-4">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
              <UserCheck className="w-4 h-4 text-sky-500" />
              {t("Operatör Doğrulaması")} ({manualPrompt.testTcId})
            </div>
            <p className="text-sm text-slate-600 dark:text-slate-300">{manualPrompt.text}</p>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => {
                  manualResolverRef.current?.(false);
                  setManualPrompt(null);
                }}
                className="px-3.5 py-1.5 text-xs font-medium rounded border border-rose-300 dark:border-rose-800 text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/30 flex items-center gap-1"
              >
                <X className="w-3.5 h-3.5" />
                {t("Hayır (FAIL)")}
              </button>
              <button
                type="button"
                onClick={() => {
                  manualResolverRef.current?.(true);
                  setManualPrompt(null);
                }}
                className="px-4 py-1.5 text-xs font-medium rounded bg-emerald-600 hover:bg-emerald-500 text-white flex items-center gap-1"
              >
                <Check className="w-3.5 h-3.5" />
                {t("Evet (PASS)")}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
