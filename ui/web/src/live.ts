// asl-ui sunucusuyla konuşma ve sunucu verisini arayüzün türlerine çevirme.
// Sayfa asl-ui tarafından sunulduğunda "canlı" moddadır; sunucu yoksa (ör. önizleme) demo veri gösterilir.
import {
  CheckRecord,
  RuleDefinition,
  RuleViolation,
  StationConfig,
  TestCaseSpec,
  TestResultStatus,
  TestStepRecord,
  TrafficRecord,
  VariantId,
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

export const fileUrl = (run: string, name: string) =>
  `api/runs/${encodeURIComponent(run)}/file/${name}${token ? `?token=${encodeURIComponent(token)}` : ''}`;

// ---------------------------------------------------------------- sunucu türleri

export interface ServerStatus {
  busy: boolean;
  owner: 'idle' | 'ui' | 'external';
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
  local: string[];
  error?: string;
  project?: string;
  channels?: string;
  bench?: string;
  variant?: string;
  lines: Record<string, Record<string, unknown>>;
  httpcom?: Record<string, unknown>;
  power?: Record<string, unknown>;
}

export interface ServerTest {
  id: string;
  file: string;
  class: string;
  name: string;
  line: number | null;
  tc_id: string;
  phase: string;
  spec: null | {
    id?: string;
    title?: string;
    description?: string;
    requirements?: string[];
    level?: string;
    technique?: string[];
    preconditions?: string[];
    suite?: string;
  };
  markers: string[];
}

export interface LiveLine {
  type: 'run_start' | 'test_start' | 'record' | 'test_end' | 'run_end';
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
  const num = (v: unknown, d = 0) => (typeof v === 'number' ? v : Number(v) || d);
  return {
    id: s.name,
    label: s.name,
    description: s.error ? `⚠ ${s.error}` : s.file,
    httpComUrl: s.httpcom && typeof s.httpcom.url === 'string' ? (s.httpcom.url as string) : undefined,
    variant: (s.variant === 'B' ? 'B' : 'A') as VariantId,
    channels: lines.map(([key, line], i) => ({
      id: `ch-${i}`,
      name: key,
      link: (key.split('.')[0] as StationConfig['channels'][number]['link']) || 'rs422',
      interfaceNumber: num(line.interface, i + 1),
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
      host: String(power.host ?? power.com ?? ''),
      setVoltageV: num(power.voltage, 0),
      setCurrentA: num(power.current, 0),
      measuredVoltageV: 0,
      measuredCurrentA: 0,
      ovpLimitV: num(power.ovp, 0),
      outputOn: false,
    },
    nodes: [],
    services: [
      { id: 'CommLogger', name: 'CommLogger', description: 'traffic.csv', endpointOrPath: 'results/<run>/traffic.csv', enabled: true },
      { id: 'ErrorLog', name: 'ErrorLog', description: 'test.log', endpointOrPath: 'results/<run>/test.log', enabled: true },
      { id: 'MonitorService', name: 'MonitorService', description: 'live.jsonl', endpointOrPath: 'results/<run>/live.jsonl', enabled: true },
    ],
  };
}

const OUTCOME: Record<string, TestResultStatus> = {
  passed: 'passed',
  failed: 'FAILED',
  error: 'ERROR',
  skipped: 'skipped',
};
export const outcomeStatus = (o: string): TestResultStatus => OUTCOME[o] ?? 'pending';

export function toTest(t: ServerTest): TestCaseSpec {
  const sp = t.spec || {};
  const tc = t.tc_id && t.tc_id !== t.id ? t.tc_id : t.name;
  return {
    id: t.id,
    tcId: tc,
    name: t.name,
    file: t.file,
    className: t.class || undefined,
    title: sp.title || t.name,
    description: sp.description || '',
    requirements: sp.requirements || [],
    level: sp.level || '',
    technique: (sp.technique || []).join(', '),
    phase: (t.phase || '') as TestCaseSpec['phase'],
    preconditions: sp.preconditions || [],
    status: 'pending',
    pythonCode: '',
    steps: [],
    line: t.line ?? undefined,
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

/** Son report.json'u testlere uygular: sonuç, süre, adımlar. */
export function applyReport(tests: TestCaseSpec[], report: any): TestCaseSpec[] {
  const byId = new Map<string, any>((report?.tests || []).map((t: any) => [t.id, t]));
  return tests.map((t) => {
    const r = byId.get(t.id);
    if (!r) return t;
    return { ...t, status: outcomeStatus(r.outcome), durationSec: r.duration_s, steps: stepsFromReport(r.steps, t.requirements) };
  });
}

/** Rapordaki test kurallarından kural listesi (kurallar kodda; burada yalnızca adları, durumları ve ihlalleri). */
export function rulesFromReport(report: any): { rules: RuleDefinition[]; violations: RuleViolation[] } {
  const rules = new Map<string, RuleDefinition>();
  const violations: RuleViolation[] = [];
  const add = (name: string, state: RuleDefinition['state']) => {
    if (!rules.has(name))
      rules.set(name, { id: `r-${name}`, name, kind: '—', conditionText: '', severity: 'fail', source: 'test', state, violationCount: 0 });
  };
  for (const name of report?.run?.bench_info?.rules || []) {
    add(name, 'active');
    rules.get(name)!.source = 'default';
  }
  for (const t of report?.tests || []) {
    const r = t.rules;
    if (!r) continue;
    (r.active || []).forEach((n: string) => add(n, 'active'));
    (r.allowed || []).forEach((n: string) => add(n, 'allowed'));
    (r.suspended || []).forEach((n: string) => add(n, 'suspended'));
    for (const v of r.violations || []) {
      add(v.rule, 'active');
      const rule = rules.get(v.rule)!;
      rule.violationCount += 1;
      if (v.severity === 'fail' || v.severity === 'error' || v.severity === 'warn') rule.severity = v.severity;
      violations.push({
        id: `v-${violations.length}`,
        timeSec: 0,
        ruleName: v.rule,
        severity: (v.severity === 'expected' ? 'warn' : v.severity) as RuleViolation['severity'],
        message: `${v.time ?? ''} ${v.reason}`.trim(),
        testId: t.tc_id || t.id,
      });
    }
  }
  return { rules: Array.from(rules.values()), violations };
}

/** traffic.csv satırı -> trafik kaydı (zaman: koşu başlangıcından saniye). */
export function trafficRow(row: string[], i: number, t0: number): TrafficRecord {
  const [host, , direction, channel, message, , length, data, note] = row;
  const ms = Date.parse((host || '').replace(' ', 'T'));
  return {
    id: `tr-${i}-${host}`,
    timeSec: Number.isFinite(ms) && t0 ? Math.max(0, ms / 1000 - t0) : 0,
    channel: channel || '',
    direction: (direction === 'TX' || direction === 'TX-FAULT' ? direction : 'RX') as TrafficRecord['direction'],
    message: message || (direction || ''),
    lengthBytes: Number(length) || 0,
    values: (data || '').length > 120 ? `${data.slice(0, 120)}…` : data || '',
    origin: note || direction || '',
  };
}
