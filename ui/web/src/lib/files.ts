// İçe/dışa aktarma için dosya üreticileri ve okuyucuları (sahte veriyle, arka uç yok).
// Biçimler altyapının ürettiği dosyalarla aynı adları taşır: report.json, report.html, junit.xml,
// traffic.csv, stations/<ad>.toml, steps.md, requirements.csv.
import {
  RuleDefinition,
  RuleViolation,
  SignalDefinition,
  StationConfig,
  TestCaseSpec,
  TestResultStatus,
  TrafficRecord,
} from '../types/bench';

export const download = (name: string, text: string, mime = 'text/plain') => {
  const blob = new Blob([text], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};

const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const csv = (s: string | number) => `"${String(s).replace(/"/g, '""')}"`;

const summary = (tests: TestCaseSpec[]) => ({
  total: tests.length,
  passed: tests.filter((t) => t.status === 'passed').length,
  failed: tests.filter((t) => t.status === 'FAILED').length,
  error: tests.filter((t) => t.status === 'ERROR').length,
  skipped: tests.filter((t) => t.status === 'skipped').length,
});

export const reportJson = (station: StationConfig, tests: TestCaseSpec[], rules: RuleDefinition[], violations: RuleViolation[]) =>
  JSON.stringify(
    {
      run: { station: station.id, variant: station.variant, generatedAt: new Date().toISOString(), tool: 'asl_testing' },
      summary: { ...summary(tests), ruleViolations: violations.length },
      tests: tests.map((t) => ({
        id: t.tcId,
        nodeid: `${t.file}::${t.className ? t.className + '::' : ''}${t.name}`,
        title: t.title,
        requirements: t.requirements,
        level: t.level,
        technique: t.technique,
        phase: t.phase,
        status: t.status,
        duration: t.durationSec ?? null,
        steps: t.steps,
      })),
      rules: rules.map((r) => ({ name: r.name, kind: r.kind, severity: r.severity, scope: r.source, state: r.state, violations: r.violationCount })),
      violations,
    },
    null,
    2
  );

export const junitXml = (station: StationConfig, tests: TestCaseSpec[]) => {
  const s = summary(tests);
  const cases = tests
    .map((t) => {
      const body =
        t.status === 'FAILED'
          ? '<failure message="check failed"/>'
          : t.status === 'ERROR'
            ? '<error message="environment"/>'
            : t.status === 'skipped'
              ? '<skipped/>'
              : '';
      return `    <testcase classname="${esc(t.file.replace('.py', ''))}${t.className ? '.' + esc(t.className) : ''}" name="${esc(t.name)}" time="${t.durationSec ?? 0}">${body}</testcase>`;
    })
    .join('\n');
  return `<?xml version="1.0" encoding="utf-8"?>\n<testsuites>\n  <testsuite name="asl ${esc(station.id)} variant ${station.variant}" tests="${s.total}" failures="${s.failed}" errors="${s.error}" skipped="${s.skipped}">\n${cases}\n  </testsuite>\n</testsuites>\n`;
};

export const reportHtml = (station: StationConfig, tests: TestCaseSpec[], violations: RuleViolation[]) => {
  const s = summary(tests);
  const rows = tests
    .map(
      (t) =>
        `<tr><td>${esc(t.tcId)}</td><td>${esc(t.title)}</td><td>${esc(t.requirements.join(', '))}</td><td>${esc(t.phase)}</td><td class="${t.status}">${t.status}</td></tr>`
    )
    .join('');
  const vio = violations.map((v) => `<li>t=${v.timeSec.toFixed(2)} s · ${esc(v.ruleName)} · ${v.severity} · ${esc(v.message)}</li>`).join('');
  return `<!DOCTYPE html><html lang="tr"><meta charset="utf-8"><title>ASL rapor ${esc(station.id)}</title>
<style>body{font:14px system-ui;margin:24px;color:#0f172a}table{border-collapse:collapse;width:100%}td,th{border:1px solid #cbd5e1;padding:6px 8px;text-align:left}.passed{color:#059669}.FAILED{color:#e11d48}.ERROR{color:#d97706}</style>
<h1>Test raporu · ${esc(station.id)} · variant ${station.variant}</h1>
<p>${s.total} test · ${s.passed} geçti · ${s.failed} başarısız · ${s.error} hata · ${s.skipped} atlandı</p>
<table><tr><th>ID</th><th>Başlık</th><th>Gereksinim</th><th>Faz</th><th>Sonuç</th></tr>${rows}</table>
<h2>Kural ihlalleri</h2><ul>${vio || '<li>yok</li>'}</ul></html>`;
};

export const traceMatrixCsv = (tests: TestCaseSpec[]) =>
  'requirement,test_id,test,phase,status\n' +
  tests.flatMap((t) => t.requirements.map((r) => [r, t.tcId, t.name, t.phase, t.status].map(csv).join(','))).join('\n');

export const trafficCsv = (traffic: TrafficRecord[]) =>
  'time,channel,direction,message,length,values,origin\n' +
  traffic.map((r) => [r.timeSec.toFixed(3), r.channel, r.direction, r.message, r.lengthBytes, r.values, r.origin].map(csv).join(',')).join('\n');

export const signalsCsv = (signals: SignalDefinition[]) => {
  const on = signals.filter((s) => s.enabled);
  const n = Math.max(0, ...on.map((s) => s.samples.length));
  const lines = ['sample,' + on.map((s) => `${s.name} [${s.unit}]`).join(',')];
  for (let i = 0; i < n; i++) lines.push([i, ...on.map((s) => s.samples[i] ?? '')].join(','));
  return lines.join('\n');
};

export const stationToml = (st: StationConfig) => {
  const L: string[] = [
    `# stations/${st.id}.toml  (asl-station apply ile uygulanır; local.toml bunu ezer)`,
    `project = "dev.bench:DevBench"`,
    `variant = "${st.variant}"`,
    `label = "${st.label}"`,
  ];
  if (st.httpComUrl) L.push('', '[httpcom]', `url = "${st.httpComUrl}"`);
  L.push('', '[interfaces]');
  st.channels.forEach((c) =>
    L.push(`"${c.name}" = { via = "${c.adapter}", settings = "${c.physicalSettings}", splitter = "${c.splitter}", filter = "${c.filterMode}" }`)
  );
  L.push('', '[power]', `type = "${st.power.type}"`, `model = "${st.power.model}"`, `host = "${st.power.host}"`, `voltage = ${st.power.setVoltageV}`, `current = ${st.power.setCurrentA}`, `ovp = ${st.power.ovpLimitV}`);
  L.push('', '[nodes]');
  st.nodes.forEach((n) => L.push(`${n.name} = { class = "${n.className}", channel = "${n.channel}", scenario = "${n.activeScenario}", enabled = ${n.enabled} }`));
  L.push('', '[services]');
  st.services.forEach((s) => L.push(`${s.id} = ${s.enabled}`));
  return L.join('\n') + '\n';
};

export const stepsMd = (tests: TestCaseSpec[]) =>
  tests
    .map(
      (t) =>
        `## ${t.tcId} · ${t.title}\n\nGereksinim: ${t.requirements.join(', ')} · Faz: ${t.phase}\n\n` +
        t.steps.map((s) => `${s.index}. ${s.title} (${s.requirements.join(', ')}) — ${s.status}`).join('\n')
    )
    .join('\n\n') + '\n';

export const rulesPy = (rules: RuleDefinition[]) =>
  '# Bu koşudaki kurallar (salt okunur döküm). Kurallar kodda tanımlanır.\nfrom asl_testing.rules import *\n\n' +
  rules.map((r) => `# [${r.source}] ${r.kind} · ${r.severity} · ${r.state}\n#   ${r.name}: ${r.conditionText}`).join('\n') +
  '\n';

/** report.json okur: test kimliği → sonuç. */
export const parseReportJson = (text: string): Record<string, { status: TestResultStatus; duration?: number }> => {
  const data = JSON.parse(text);
  const out: Record<string, { status: TestResultStatus; duration?: number }> = {};
  for (const t of data.tests ?? []) {
    const id = t.id ?? t.tcId;
    if (id && t.status) out[id] = { status: t.status, duration: t.duration ?? t.durationSec };
  }
  return out;
};

/** traffic.csv okur (bizim dışa aktardığımız biçim). */
export const parseTrafficCsv = (text: string): TrafficRecord[] =>
  text
    .split(/\r?\n/)
    .slice(1)
    .filter(Boolean)
    .map((line, i) => {
      const cells = Array.from(line.matchAll(/"((?:[^"]|"")*)"|([^,]+)/g)).map((m) => (m[1] ?? m[2] ?? '').replace(/""/g, '"'));
      const [time, channel, direction, message, length, values, origin] = cells;
      return {
        id: `imp-${i}`,
        timeSec: Number(time) || 0,
        channel: channel ?? '?',
        direction: (direction as TrafficRecord['direction']) || 'RX',
        message: message ?? '?',
        lengthBytes: Number(length) || 0,
        values: values ?? '',
        origin: origin ?? '[içe aktarıldı]',
      };
    });

/** stations/<ad>.toml içinden basit alanları okur (tam TOML ayrıştırıcı değil). */
export const parseStationToml = (text: string) => {
  const variant = /^variant\s*=\s*"([AB])"/m.exec(text)?.[1] as 'A' | 'B' | undefined;
  const label = /^label\s*=\s*"([^"]*)"/m.exec(text)?.[1];
  const ifaceBlock = /\[interfaces\]([\s\S]*?)(\n\[|$)/.exec(text)?.[1] ?? '';
  const interfaces = Array.from(ifaceBlock.matchAll(/^"([^"]+)"\s*=/gm)).map((m) => m[1]);
  return { variant, label, interfaces };
};

/** Gereksinim listesi (ilk sütun ID). */
export const parseRequirementsCsv = (text: string) =>
  text
    .split(/\r?\n/)
    .map((l) => l.split(/[,;\t]/)[0].replace(/"/g, '').trim())
    .filter((x) => x && !/^(id|requirement)$/i.test(x));
