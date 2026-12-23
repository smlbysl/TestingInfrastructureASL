// asl-ui sunucusuyla konuşma ve sunucu verisini arayüzün türlerine çevirme.
// Sayfa asl-ui tarafından sunulduğunda "canlı" moddadır; sunucu yoksa (ör. önizleme) demo veri gösterilir.
import {
  CheckRecord,
  MessageDefinition,
  RuleDefinition,
  RuleViolation,
  StationConfig,
  TestCaseSpec,
  TestResultStatus,
  TestStepRecord,
  TraceMark,
  TrafficRecord,
} from './types/bench';

const token = (() => {
  try {
    return new URLSearchParams(window.location.search).get('token') || '';
  } catch {
    return '';
  }
})();

const headers = (): Record<string, string> => ({
  'Content-Type': 'application/json',
  'X-ASL': '1',
  ...(token ? { 'X-ASL-Token': token } : {}),
});

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function api<T = any>(path: string, body?: unknown, timeoutMs = 130000): Promise<T> {
  const ctrl = new AbortController();
  const timer = window.setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch(`api/${path}`, {
      method: body === undefined ? 'GET' : 'POST',
      headers: headers(),
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: ctrl.signal,
    });
    const text = await res.text();
    const data = text ? JSON.parse(text) : null;
    if (!res.ok) throw new ApiError(res.status, data?.error || res.statusText);
    return data as T;
  } finally {
    window.clearTimeout(timer);
  }
}

/** Sunucu var mı? (asl-ui /api/status cevap veriyorsa canlı mod.) */
export async function detectServer(): Promise<boolean> {
  try {
    const s = await api<{ version?: string }>('status', undefined, 1500);
    return !!s && typeof s === 'object' && 'version' in s;
  } catch {
    return false;
  }
}

export const docUrl = (name: string) => `api/docs/${name}${token ? `?token=${encodeURIComponent(token)}` : ''}`;

export const fileUrl = (run: string, name: string) =>
  `api/runs/${encodeURIComponent(run)}/file/${name}${token ? `?token=${encodeURIComponent(token)}` : ''}`;

// ---------------------------------------------------------------- sunucu türleri

export interface ServerStatus {
  busy: boolean;
  owner: 'idle' | 'ui' | 'external' | 'bench';
  bench_open?: boolean;
  /** Koşu arayüzde açık Bench'in içinde (asl_testing.ui.inbench). */
  in_bench?: boolean;
  pid?: number | null;
  run?: string | null;
  argv: string[];
  returncode?: number | null;
  output: string[];
}

export interface ServerProject {
  root: string;
  name: string;
  tool_asl: Record<string, unknown>;
  default_station: string;
  stations_dir: string;
  results: string;
}

export interface ServerStation {
  name: string;
  file: string;
  error?: string;
  lines: Record<string, Record<string, unknown>>;
  sections?: Record<string, Record<string, unknown>>;
  power?: Record<string, unknown>;
  power_outputs?: Record<string, Record<string, number>>;
  nodes?: Record<string, string>;
  dut?: string;
  variant?: string;
}

/** Projenin variant'ları (asl_testing.ui.variantinfo); [tool.asl] variants yoksa variants boş. */
export interface ServerVariants {
  spec: string;
  error: string;
  variants: { name: string; channels: string[]; error: string }[];
}

/** Bir testin koddaki özellikleri (asl_testing.ui.collect). */
export interface ServerTest {
  id: string;
  dotted?: string;
  file: string;
  class: string;
  name: string;
  line: number | null;
  tc_id: string;
  spec: null | Record<string, any>;
  spec_own?: null | Record<string, any>;
  spec_class?: null | Record<string, any>;
  precondition?: string;
  event?: string;
  rules?: string[];
  variant?: { names: string[]; has: string }[];
  runs_on?: string[];
  rule_info?: ServerRule[];
  markers: string[];
}

/** Bir kural nesnesi (asl_testing.ui.ruleinfo). */
export interface ServerRule {
  key: string;
  name: string;
  group: string;
  severity: string;
  kind: string;
  condition: string;
  /** Kuralın andığı ortak sinyal adı ("status.mode"); mesaj kuralında boş. */
  signal?: string;
}

export interface ServerRules {
  defaults: ServerRule[];
  common: ServerRule[];
  /** Variant başına kendi kuralları ve o variant'ta olmayan sinyaller. */
  variants?: Record<string, { rules: ServerRule[]; absent: string[]; error: string }>;
  spec: string;
  error: string;
}

export interface LiveLine {
  type: 'run_start' | 'test_start' | 'record' | 'test_end' | 'run_end' | 'suite_begin' | 'suite_end' | 'event_begin' | 'event_end' | 'marker';
  t: number;
  [k: string]: any;
}

// ---------------------------------------------------------------- çeviriler

const VIA: Record<string, StationConfig['channels'][number]['adapter']> = {
  httpcom: 'httpcom',
  serial: 'serial',
  udp: 'udp',
  sim: 'sim',
};

const settingsText = (line: Record<string, unknown>) =>
  Object.entries(line)
    .filter(([k]) => k !== 'via' && k !== 'config')
    .map(([k, v]) => `${k}=${v}`)
    .join(', ');

export function toStation(s: ServerStation): StationConfig {
  const lines = Object.entries(s.lines || {});
  const power = s.power || {};
  const out1 = (s.power_outputs || {})['1'] || {};
  const num = (v: unknown, d = 0) => (typeof v === 'number' ? v : Number(v) || d);
  return {
    id: s.name,
    label: s.name,
    description: s.error ? `⚠ ${s.error}` : s.file,
    httpComUrl: undefined,
    variant: s.variant || '—',
    channels: lines.map(([key, line], i) => ({
      id: `ch-${i}`,
      name: key,
      link: (String(line.protocol ?? key.split('.')[0]) as StationConfig['channels'][number]['link']) || 'rs422',
      interfaceNumber: num(line.interface, i),
      role: String(line.via ?? ''),
      adapter: VIA[String(line.via)] ?? 'sim',
      physicalSettings: settingsText(line) || '—',
      splitter: '',
      envelope: '',
      attached: [],
      manualRead: false,
      connected: true,
      filterMode: 'NONE' as StationConfig['channels'][number]['filterMode'],
      filterGroups: [],
    })),
    power: {
      type: Object.keys(power).length ? 'PsuPower' : 'ManualPower',
      model: String(power.type ?? (Object.keys(power).length ? 'psu' : 'operatör')),
      host: String(power.host ?? power.port ?? ''),
      setVoltageV: num(out1.voltage, 0),
      setCurrentA: num(out1.current, 0),
      measuredVoltageV: 0,
      measuredCurrentA: 0,
      ovpLimitV: num(out1.ovp, 0),
      outputOn: false,
    },
    dutClass: s.dut || '',
    hasPower: Object.keys(power).length > 0,
    nodes: Object.entries(s.nodes || {}).map(([name, cls]) => ({
      id: name,
      name,
      kind: cls,
      channel: '',
      enabled: true,
      scenarios: ['normal'],
      activeScenario: 'normal',
      messages: [],
    })) as unknown as StationConfig['nodes'],
    services: [
      { id: 'CommLogger', name: 'CommLogger', description: 'traffic.csv', endpointOrPath: '<logs>/<koşu>/traffic.csv', enabled: true },
      { id: 'ErrorLog', name: 'ErrorLog', description: 'errors.log', endpointOrPath: '<logs>/<koşu>/errors.log', enabled: true },
      { id: 'MonitorService', name: 'MonitorService', description: 'spec.csv', endpointOrPath: '<logs>/<koşu>/spec.csv', enabled: true },
    ],
  };
}

const OUTCOME: Record<string, TestResultStatus> = {
  PASSED: 'passed',
  FAILED: 'FAILED',
  ERROR: 'ERROR',
  SKIPPED: 'skipped',
  UNKNOWN: 'ERROR',
  passed: 'passed',
  failed: 'FAILED',
  error: 'ERROR',
  skipped: 'skipped',
};
export const outcomeStatus = (o: string): TestResultStatus => OUTCOME[o] ?? 'pending';

export function toTest(t: ServerTest): TestCaseSpec {
  const sp = t.spec || {};
  return {
    id: t.id,
    tcId: t.tc_id || t.name,
    name: t.name,
    file: t.file,
    className: t.class || undefined,
    title: sp.description || t.name,
    description: sp.description || '',
    requirements: sp.requirements || [],
    level: sp.type || '',
    technique: sp.priority || '',
    phase: '' as TestCaseSpec['phase'],
    preconditions: [t.precondition, t.event ? `@after_event ${t.event}` : ''].filter(Boolean) as string[],
    runsOn: t.runs_on,
    variantText: (t.variant || []).map((v) => [...v.names, ...(v.has ? [`has=${v.has}`] : [])].join(', ')).join(' + ') || undefined,
    status: 'pending',
    pythonCode: '',
    steps: [],
    line: t.line ?? undefined,
    asl: t,
  } as TestCaseSpec;
}

/** report.json adımları -> arayüzün adımları. */
export function stepsFromReport(steps: any[], requirements: string[]): TestStepRecord[] {
  return (steps || []).map((s, i) => ({
    id: `st-${i}`,
    index: i + 1,
    title: s.title || '—',
    requirements: s.requirements?.length ? s.requirements : requirements,
    status: s.passed ? 'passed' : 'FAILED',
    fileLine: '',
    checks: (s.checks || []).map((c: any, j: number) => ({
      id: `ck-${i}-${j}`,
      what: c.what || '',
      logic: c.logic || '',
      expected: c.expected ?? '',
      actual: c.actual ?? c.detail ?? '',
      result: c.passed ? 'passed' : 'FAILED',
      timeSec: 0,
      fileLine: '',
    })) as CheckRecord[],
  }));
}

/** Son koşunun sonuçlarını (traffic.csv TEST_END) testlere uygular. */
export function applyReport(tests: TestCaseSpec[], report: any): TestCaseSpec[] {
  const byName = new Map<string, any>((report?.tests || []).map((t: any) => [t.name, t]));
  return tests.map((t) => {
    const r = byName.get(t.id) || byName.get((t as any).asl?.dotted);
    if (!r || !r.result) return t;
    return { ...t, status: outcomeStatus(r.result) };
  });
}

const epoch = (text: string | null | undefined) => {
  const ms = Date.parse((text || '').replace(' ', 'T'));
  return Number.isFinite(ms) ? ms / 1000 : NaN;
};

const severityOf = (s: string): RuleViolation['severity'] => (s === 'error' || s === 'warn' ? s : s === 'expected' ? 'warn' : 'fail');

/** Son koşunun kural ihlalleri: errors.log'daki RULE satırları (zaman: koşu başından saniye; o an koşan test). */
export function rulesFromReport(report: any): { rules: RuleDefinition[]; violations: RuleViolation[] } {
  const t0 = epoch(report?.run?.started);
  const spans = (report?.tests || []).map((x: any) => ({ name: x.name as string, b: epoch(x.begin), e: epoch(x.end) }));
  const violations: RuleViolation[] = (report?.violations || []).map((v: any, i: number) => {
    const test = spans.find((s: any) => v.t != null && v.t >= s.b && v.t <= s.e + 0.05);
    return {
      id: `v-${i}-${v.t}`,
      timeSec: v.t != null && Number.isFinite(t0) ? Math.max(0, v.t - t0) : 0,
      ruleName: v.key,
      severity: severityOf(v.severity),
      message: v.severity === 'expected' ? `${v.reason} (expected)` : v.reason,
      testId: test ? test.name.split('::').pop()!.split('.').pop() : undefined,
    };
  });
  return { rules: [], violations };
}

/** Rules sekmesi: Bench'in varsayılan kuralları, projenin ortak kuralları ([tool.asl] rules), seçili variant'ınkiler ve testlerin @rules'ları. */
export function liveRules(info: ServerRules | null, tests: TestCaseSpec[], violations: RuleViolation[], variant: string): RuleDefinition[] {
  const own = info?.variants?.[variant];
  const count = (key: string) => violations.filter((v) => v.ruleName === key).length;
  const row = (r: ServerRule, source: RuleDefinition['source'], extra = ''): RuleDefinition => ({
    id: `${source}:${r.key}:${r.condition}`,
    name: r.key,
    kind: r.kind,
    conditionText: r.condition + extra,
    severity: severityOf(r.severity),
    source,
    state: r.signal && own?.absent.includes(r.signal) ? 'absent' : 'active',
    violationCount: count(r.key),
  });
  const out: RuleDefinition[] = [];
  (info?.defaults || []).forEach((r) => out.push(row(r, 'default')));
  (info?.common || []).forEach((r) => out.push(row(r, 'project')));
  (own?.rules || []).forEach((r) => out.push(row(r, 'variant')));
  const used = new Map<string, { r: ServerRule; tests: string[] }>();
  for (const t of tests) {
    if (t.runsOn && !t.runsOn.includes(variant)) continue; // bu variant'ta atlanan testin kuralı da yok
    for (const r of ((t as any).asl?.rule_info || []) as ServerRule[]) {
      const k = `${r.key}|${r.condition}`;
      const u = used.get(k) || { r, tests: [] };
      u.tests.push(t.name);
      used.set(k, u);
    }
  }
  used.forEach(({ r, tests: names }) =>
    out.push(row(r, 'test', names.length === 1 ? ` · @rules: ${names[0]}` : ` · @rules: ${names.length} test`))
  );
  return out;
}

/** results.jsonl (GET runs/<koşu>/results) */
export interface ServerResults {
  run: { started?: number; finished?: number; station?: string; variant?: string | null };
  tests: { name: string; key: string; result: string; begin: number; end: number | null; error: string; events: any[] }[];
}

const checkResult = (r: string): CheckRecord['result'] => (r === 'PASSED' ? 'passed' : r === 'ERROR' ? 'ERROR' : 'FAILED');
const short = (name: string) => name.split('::').pop()!.split('.').pop() || name;

/** Biten testlerin adımları ve doğrulamaları (koşunun results.jsonl'i) -> testlerin steps alanı. */
export function applyResults(tests: TestCaseSpec[], results: ServerResults, t0: number): TestCaseSpec[] {
  const byName = new Map(results.tests.map((r) => [r.name, r]));
  const rel = (t: number) => (t0 ? Math.max(0, t - t0) : 0);
  return tests.map((t) => {
    const r = byName.get(t.id) || byName.get((t as any).asl?.dotted);
    if (!r) return t;
    const steps: TestStepRecord[] = [];
    const byId = new Map<string, TestStepRecord>();
    const outside = (): TestStepRecord => {
      let s = byId.get('');
      if (!s) {
        s = { id: `${t.id}#-`, index: 0, label: '—', title: 'Adım dışı', requirements: [], status: 'passed', fileLine: '', checks: [], logs: [] };
        byId.set('', s);
        steps.push(s);
      }
      return s;
    };
    r.events.forEach((e: any, i: number) => {
      if (e.kind === 'step') {
        const s: TestStepRecord = {
          id: `${t.id}#${e.id}`,
          index: steps.length + 1,
          label: e.id,
          title: e.title,
          requirements: [],
          status: e.error ? 'FAILED' : e.end == null ? 'running' : 'passed',
          fileLine: '',
          checks: [],
          logs: [],
          durationSec: e.end != null ? e.end - e.t : undefined,
          error: e.error || '',
        };
        byId.set(e.id, s);
        steps.push(s);
        return;
      }
      const s = (e.step != null && byId.get(String(e.step))) || outside();
      if (e.kind === 'check') {
        s.checks.push({
          id: `${s.id}:c${i}`,
          what: e.name,
          logic: e.op,
          expected: `${e.op} ${e.expected}`,
          actual: e.actual,
          result: checkResult(e.result),
          timeSec: rel(e.t),
          fileLine: '',
        });
        if (e.result !== 'PASSED' && s.status === 'passed') s.status = e.result === 'ERROR' ? 'ERROR' : 'FAILED';
      } else if (e.kind === 'rule') {
        const warn = e.severity === 'warn' || e.severity === 'expected';
        s.checks.push({
          id: `${s.id}:r${i}`,
          what: `RULE ${e.key}`,
          logic: 'rule',
          expected: e.severity,
          actual: e.reason,
          result: warn ? 'WARN' : e.severity === 'error' ? 'ERROR' : 'FAILED',
          timeSec: rel(e.t),
          fileLine: '',
        });
      } else if (e.kind === 'log') {
        s.logs!.push({ timeSec: rel(e.t), level: e.level, text: e.text });
      }
    });
    return { ...t, steps };
  });
}

/** Trace'te paketlerin arasına girecek adım, doğrulama, kural ve log kayıtları. */
export function marksFromResults(results: ServerResults, t0: number): TraceMark[] {
  const rel = (t: number) => (t0 ? Math.max(0, t - t0) : 0);
  const out: TraceMark[] = [];
  for (const r of results.tests) {
    const test = short(r.name);
    r.events.forEach((e: any, i: number) => {
      const id = `${r.key}:${i}`;
      if (e.kind === 'step') out.push({ id, timeSec: rel(e.t), kind: 'step', text: `STEP ${e.id} ${e.title}${e.error ? ` — ${e.error}` : ''}`, result: e.error ? 'FAILED' : 'PASSED', test });
      else if (e.kind === 'check') out.push({ id, timeSec: rel(e.t), kind: 'check', text: `${e.name}: ${e.actual} (${e.op} ${e.expected})`, result: e.result, test });
      else if (e.kind === 'rule') out.push({ id, timeSec: rel(e.t), kind: 'rule', text: `RULE ${e.key}: ${e.reason}`, result: e.severity, test });
      else if (e.kind === 'log') out.push({ id, timeSec: rel(e.t), kind: 'log', text: e.text, result: e.level, test });
    });
  }
  return out.sort((a, b) => a.timeSec - b.timeSec);
}

/** traffic.csv satırı -> trafik kaydı (zaman: koşu başlangıcından saniye). */
export function trafficRow(row: string[], i: number, t0: number): TrafficRecord {
  const [host, , direction, channel, message, signature, length, data, test] = row;
  const ms = Date.parse((host || '').replace(' ', 'T'));
  const short = (test || '').split('::').pop()!.split('.').pop() || '';
  return {
    id: `tr-${i}-${host}`,
    timeSec: Number.isFinite(ms) && t0 ? Math.max(0, ms / 1000 - t0) : 0,
    channel: channel || '',
    direction: (direction === 'TX' || direction === 'TX-FAULT' ? direction : 'RX') as TrafficRecord['direction'],
    message: message || '?',
    lengthBytes: Number(length) || 0,
    values: (data || '').length > 120 ? `${data.slice(0, 120)}…` : data || '',
    origin: short || '—',
    raw: data || '',
    test: test || '',
    signature: signature || '',
  };
}

/** Trafikten mesaj listesi: ad + kanal + yön başına sayaç ve son değer. */
export function messagesFromTraffic(rows: TrafficRecord[]): MessageDefinition[] {
  const by = new Map<string, MessageDefinition>();
  for (let i = rows.length - 1; i >= 0; i--) {
    const r = rows[i];
    const key = `${r.message}|${r.channel}|${r.direction}`;
    const m = by.get(key);
    if (m) {
      if (r.direction === 'RX') m.rxCount++;
      else m.txCount++;
      m.lastValues = r.values;
      m.lastRaw = r.raw;
    } else {
      by.set(key, {
        id: key, name: r.message, family: r.signature || '—', channel: r.channel,
        direction: r.direction === 'RX' ? 'RX' : 'TX', periodSec: null, tolerance: 0,
        lengthBytes: r.lengthBytes, signature: r.signature || '', fields: [],
        rxCount: r.direction === 'RX' ? 1 : 0, txCount: r.direction === 'RX' ? 0 : 1,
        lastValues: r.values, lastRaw: r.raw, faultInjection: 'none',
      });
    }
  }
  return Array.from(by.values()).sort((a, b) => a.channel.localeCompare(b.channel) || a.name.localeCompare(b.name));
}

export interface Decoded {
  message: string;
  valid?: boolean;
  fields?: [string, unknown][];
  error?: string;
  /** Satırdaki mesaj sınıfı arayüzün okuduğu modüllerde yok ([tool.asl] messages eksik olabilir). */
  missing_class?: boolean;
  /** Mesaj sınıfının kendi alanları (header'dan gelmeyenler). */
  own?: string[];
}
