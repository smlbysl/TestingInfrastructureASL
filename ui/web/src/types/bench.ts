export type WorkspaceTab =
  | 'station'
  | 'tests'
  | 'rules'
  | 'traffic'
  | 'signals'
  | 'report';

export type StationId = string;
/** Projenin variants tablosundaki ad ([tool.asl] variants); '—' = istasyonda yok. */
export type VariantId = string;
export type LinkKind = 'rs232' | 'rs422' | 'rs485' | 'ethernet' | 'mil1553';
export type AdapterKind = 'httpcom' | 'serial' | 'udp' | 'sim';
export type FilterMode = 'NONE' | 'INCLUSIVE' | 'EXCLUSIVE';

export type DevState =
  | 'OFF'
  | 'BOOTING'
  | 'PBIT'
  | 'OPERATIONAL'
  | 'IBIT_RUNNING'
  | 'FAULT'
  | 'NO_RESPONSE'
  | 'LOST'
  | 'UNKNOWN';

export type TestResultStatus = 'pending' | 'running' | 'passed' | 'FAILED' | 'ERROR' | 'skipped';
export type RuleSeverity = 'fail' | 'error' | 'warn';
export type RuleState = 'active' | 'suspended' | 'allowed' | 'absent'; // absent: seçili variant'ta sinyali yok, denetlenmez
export type RuleSource = 'default' | 'project' | 'variant' | 'test' | 'DUT';

export interface ChannelFilterGroup {
  id: string;
  entries: { bytePos: number; valueHex: string }[];
}

export interface ChannelConfig {
  id: string;
  name: string;
  link: LinkKind;
  interfaceNumber: number;
  role: string;
  adapter: AdapterKind;
  physicalSettings: string;
  splitter: string;
  envelope: string;
  attached: string[];
  manualRead: boolean;
  connected: boolean;
  filterMode: FilterMode;
  filterGroups: ChannelFilterGroup[];
  variantOnly?: VariantId;
}

export interface PowerSupplyState {
  type: 'PsuPower' | 'ManualPower' | 'SwitchPower';
  model: string;
  host: string;
  setVoltageV: number;
  setCurrentA: number;
  measuredVoltageV: number;
  measuredCurrentA: number;
  ovpLimitV: number;
  outputOn: boolean;
}

export interface DevUnitState {
  name: string;
  state: DevState;
  pbitResult: 'PASS' | 'FAIL' | 'PENDING';
  ibitResult: 'IDLE' | 'PASS' | 'FAIL' | 'RUNNING';
  bootTimeSec: number;
  heartbeatMsg: string;
  heartbeatPeriodSec: number;
  missedPeriods: number;
  lostThreshold: number;
}

export interface SimNodeConfig {
  id: string;
  name: string;
  className: string;
  channel: string;
  scenarios: string[];
  activeScenario: string;
  enabled: boolean;
  description: string;
  txPeriodSec: number;
}

export interface BenchServiceToggle {
  id: 'CommLogger' | 'ErrorLog' | 'MonitorService';
  name: string;
  description: string;
  endpointOrPath: string;
  enabled: boolean;
}

export interface StationConfig {
  id: StationId;
  label: string;
  description: string;
  httpComUrl?: string;
  variant: VariantId;
  channels: ChannelConfig[];
  power: PowerSupplyState;
  nodes: SimNodeConfig[];
  services: BenchServiceToggle[];
  /** Canlı: istasyonun [dut] class değeri; boşsa istasyonda DUT yok. Örnek veride tanımsız (DUT var sayılır). */
  dutClass?: string;
  /** Canlı: istasyonda [power] var mı (yoksa güç operatörden, ManualPower). */
  hasPower?: boolean;
}

export interface MessageDefinition {
  id: string;
  name: string;
  family: string;
  channel: string;
  direction: 'RX' | 'TX' | 'TX (node)';
  periodSec: number | null;
  tolerance: number;
  lengthBytes: number;
  signature: string;
  fields: string[];
  rxCount: number;
  txCount: number;
  lastValues: string;
  /** Canlı: son paketin tam baytları (hex), Trace → send() bunu açık Bench'ten yeniden gönderir. */
  lastRaw?: string;
  faultInjection: 'none' | 'bad_checksum' | 'bad_length(+4)' | 'flip(bit0)';
}

export interface TrafficRecord {
  id: string;
  timeSec: number;
  channel: string;
  direction: 'RX' | 'TX' | 'TX-FAULT';
  message: string;
  lengthBytes: number;
  values: string;
  origin: string;
  /** Canlı modda: tüm baytlar (hex) ve satırın düştüğü test. */
  raw?: string;
  test?: string;
  signature?: string;
}

/** Trace'te paketlerin arasında: koşunun adım, doğrulama, kural ve log kayıtları (results.jsonl). */
export interface TraceMark {
  id: string;
  timeSec: number;
  kind: 'step' | 'check' | 'rule' | 'log';
  text: string;
  result?: string;
  test: string;
}

export interface RuleDefinition {
  id: string;
  name: string;
  kind: string;
  conditionText: string;
  severity: RuleSeverity;
  source: RuleSource;
  state: RuleState;
  violationCount: number;
}

export interface RuleViolation {
  id: string;
  timeSec: number;
  ruleName: string;
  severity: RuleSeverity;
  message: string;
  /** İhlal anında koşan test (tcId); yoksa test dışı (Bench açıkken). */
  testId?: string;
}

export interface CheckRecord {
  id: string;
  what: string;
  logic: string;
  expected: string;
  actual: string;
  result: 'passed' | 'FAILED' | 'ERROR' | 'WARN';
  timeSec: number;
  fileLine: string;
}

export interface TestStepRecord {
  id: string;
  index: number;
  /** Canlı: adım numarası ("1.2"), süre ve hata; adımın log satırları. */
  label?: string;
  durationSec?: number;
  error?: string;
  logs?: { timeSec: number; level: string; text: string }[];
  title: string;
  requirements: string[];
  status: TestResultStatus;
  fileLine: string;
  checks: CheckRecord[];
}

export interface TestCaseSpec {
  id: string;
  tcId: string;
  name: string;
  file: string;
  className?: string;
  title: string;
  description: string;
  requirements: string[];
  level: string;
  technique: string;
  phase: 'power-up' | 'operation' | 'diagnostics' | 'bus' | 'shutdown';
  preconditions: string[];
  /** @variant: testin koştuğu variant'lar (canlı); yoksa hepsinde koşar. */
  runsOn?: VariantId[];
  variantText?: string;
  variantOnly?: VariantId;
  requiresManual?: boolean;
  status: TestResultStatus;
  durationSec?: number;
  pythonCode: string;
  steps: TestStepRecord[];
  /** Satır no (test dosyasında); VS Code bağlantısı için. */
  line?: number;
  /** Koddaki özellikler (sunucunun toplama sonucu, canlı mod). */
  asl?: any;
}

export interface SignalDefinition {
  id: string;
  name: string;
  unit: string;
  minLimit: number;
  maxLimit: number;
  scaleMin: number;
  scaleMax: number;
  color: string;
  enabled: boolean;
  variantASource: string;
  variantBSource: string;
  samples: number[];
}

export interface ManualPrompt {
  id: string;
  kind: 'step' | 'verify';
  testTcId: string;
  text: string;
}
