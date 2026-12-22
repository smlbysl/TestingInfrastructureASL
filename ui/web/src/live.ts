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
  markers: string[];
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
    variant: 'A' as VariantId,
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

/** v2.3 koşu dosyalarında kural kaydı yok: kurallar test özelliklerinden (@rules) gelir. */
export function rulesFromReport(_report: any): { rules: RuleDefinition[]; violations: RuleViolation[] } {
  return { rules: [], violations: [] };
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
    } else {
      by.set(key, {
        id: key, name: r.message, family: r.signature || '—', channel: r.channel,
        direction: r.direction === 'RX' ? 'RX' : 'TX', periodSec: null, tolerance: 0,
        lengthBytes: r.lengthBytes, signature: r.signature || '', fields: [],
        rxCount: r.direction === 'RX' ? 1 : 0, txCount: r.direction === 'RX' ? 0 : 1,
        lastValues: r.values, faultInjection: 'none',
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
}
