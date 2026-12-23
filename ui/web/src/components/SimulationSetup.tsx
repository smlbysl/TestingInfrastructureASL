import React from 'react';
import { Network } from 'lucide-react';
import {
  DevUnitState,
  RuleDefinition,
  RuleViolation,
  StationConfig,
  TrafficRecord,
} from '../types/bench';
import { useT } from '../i18n';

const BUS_COLORS = ['#38BDF8', '#FB923C', '#2DD4BF', '#A78BFA'];

export type SetupTarget =
  | { kind: 'station' }
  | { kind: 'dev' }
  | { kind: 'psu' }
  | { kind: 'comm' }
  | { kind: 'rules_summary' }
  | { kind: 'services_all' }
  | { kind: 'testnode' }
  | { kind: 'channel'; id: string }
  | { kind: 'node'; id: string };

interface SimulationSetupProps {
  station: StationConfig;
  dev: DevUnitState;
  benchOpen: boolean;
  runOwner: 'idle' | 'ui' | 'vscode';
  traffic: TrafficRecord[];
  rules: RuleDefinition[];
  violations: RuleViolation[];
  onOpen: (target: SetupTarget) => void;
  /** Canlı: istasyonda olmayan parça (DUT, güç kaynağı, node) çizilmez. */
  live?: { hasDut: boolean; hasPower: boolean };
}

export const SimulationSetup: React.FC<SimulationSetupProps> = ({
  station,
  dev,
  benchOpen,
  runOwner,
  traffic,
  rules,
  violations,
  onOpen,
  live,
}) => {
  const t = useT();
  const showDut = !live || live.hasDut;
  const showPower = !live || live.hasPower;
  const showNodes = !live || station.nodes.length > 0;
  const channels = station.channels.filter((c) => !c.variantOnly || c.variantOnly === station.variant);
  const devOk = dev.state === 'OPERATIONAL';
  const columns = [
    ...(showDut ? [
    {
      key: 'DEV',
      title: 'DEV',
      sub: t("Dut · gerçek cihaz"),
      info: dev.state,
      infoClass: devOk ? 'text-emerald-500' : dev.state === 'OFF' ? 'text-slate-400' : 'text-rose-500',
      on: dev.state !== 'OFF',
      buses: channels.filter((c) => c.attached.some((a) => a.startsWith('DEV'))).map((c) => c.name),
      kind: 'dev' as const,
      target: { kind: 'dev' } as SetupTarget,
    }
    ] : []),
    ...station.nodes.map((n) => ({
      key: n.id,
      title: n.name,
      sub: n.className,
      info: `senaryo: ${n.activeScenario}`,
      infoClass: n.activeScenario === 'normal' ? 'text-slate-400' : 'text-amber-500',
      on: n.enabled && benchOpen,
      buses: [n.channel],
      kind: 'sim' as const,
      target: { kind: 'node', id: n.id } as SetupTarget,
    })),
    {
      key: 'test',
      title: t("Test modülü"),
      sub: 'tests/ · pytest',
      info: runOwner === 'idle' ? 'bekliyor' : runOwner === 'vscode' ? t("koşuyor (VS Code)") : t("koşuyor (arayüz)"),
      infoClass: runOwner === 'idle' ? 'text-slate-400' : 'text-sky-400',
      on: runOwner !== 'idle',
      buses: channels.map((c) => c.name),
      kind: 'test' as const,
      target: { kind: 'testnode' } as SetupTarget,
    },
  ];
  const grid = { gridTemplateColumns: `170px repeat(${columns.length}, minmax(100px, 1fr))` };
  const recent = traffic.slice(0, 60);
  const rate = (ch: string) => recent.filter((r) => r.channel === ch).length;
  const violationsOn = (ch: string) =>
    violations.filter((v) => v.message.includes(ch) || (ch.startsWith('rs422.2') && v.ruleName === 'rpm_valid')).length;
  const totalViolations = rules.reduce((a, r) => a + r.violationCount, 0);

  const tile = (
    label: string,
    icon: string,
    color: string,
    sub: string,
    target: SetupTarget,
    badge?: { text: string; tone: 'ok' | 'bad' | 'idle' },
    bars: string[] = []
  ) => (
    <button
      type="button"
      onClick={() => onOpen(target)}
      className="text-left p-2 rounded-md border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#131A27] hover:border-sky-500/60 transition-colors min-w-0"
    >
      <span className="flex items-center gap-1.5">
        <span
          className="w-4 h-4 rounded text-[9px] font-bold flex items-center justify-center text-[#0B0F17]"
          style={{ background: color }}
        >
          {icon}
        </span>
        <span className="text-[11px] font-semibold text-slate-900 dark:text-white">{label}</span>
        {badge && (
          <span
            className={`ml-auto text-[9px] font-mono px-1.5 rounded ${
              badge.tone === 'ok'
                ? 'bg-emerald-500/15 text-emerald-500'
                : badge.tone === 'bad'
                  ? 'bg-rose-500/15 text-rose-400'
                  : 'bg-slate-500/15 text-slate-400'
            }`}
          >
            {badge.text}
          </span>
        )}
      </span>
      {bars.length > 0 && (
        <span className="flex gap-0.5 mt-1.5 h-1">
          {bars.map((b, i) => (
            <span key={i} className="flex-1 rounded-sm" style={{ background: b }} />
          ))}
        </span>
      )}
      <span className="block mt-1 text-[10px] font-mono text-slate-500 dark:text-slate-400 truncate">{sub}</span>
    </button>
  );

  return (
    <div className="flex-1 min-h-0 flex flex-wrap gap-3 p-3 overflow-auto">
      <div
        className="flex-1 min-w-[600px] overflow-x-auto rounded-md p-2"
        style={{ backgroundImage: 'radial-gradient(circle at 1px 1px, rgba(148,163,184,0.14) 1px, transparent 0)', backgroundSize: '18px 18px' }}
      >
        <div className="min-w-[640px]">
          <div className="grid gap-x-3" style={grid}>
            <div className="flex items-end pb-1 text-[10px] font-mono text-slate-400">
              <Network className="w-3 h-3 mr-1" /> {station.id} · variant {station.variant}
            </div>
            {columns.map((c) => (
              <button
                key={c.key}
                type="button"
                onClick={() => onOpen(c.target)}
                className={`text-left px-2.5 py-2 rounded-md border transition-colors hover:border-sky-500/70 ${
                  c.kind === 'dev'
                    ? 'border-slate-300 dark:border-slate-700 bg-gradient-to-b from-white to-slate-100 dark:from-[#1A2334] dark:to-[#131A27]'
                    : c.kind === 'test'
                      ? 'border-violet-400/40 bg-violet-500/5'
                      : 'border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131A27]'
                }`}
              >
                <span className="flex items-center gap-1.5">
                  <span className={`w-1.5 h-1.5 rounded-full ${c.on ? 'bg-emerald-500' : 'bg-slate-500'}`} />
                  <span className="text-xs font-semibold text-slate-900 dark:text-white truncate">{c.title}</span>
                </span>
                <span className="block text-[10px] font-mono text-slate-500 dark:text-slate-400 truncate">{c.sub}</span>
                <span className={`block text-[10px] font-mono truncate ${c.infoClass}`}>{c.info}</span>
              </button>
            ))}
          </div>
          {channels.map((ch, i) => {
            const color = ch.connected ? BUS_COLORS[i % BUS_COLORS.length] : '#F43F5E';
            const lowest = (col: (typeof columns)[number]) =>
              Math.max(-1, ...col.buses.map((b) => channels.findIndex((x) => x.name === b)));
            const n = rate(ch.name);
            const vio = violationsOn(ch.name);
            return (
              <div key={ch.id} className="grid gap-x-3" style={grid}>
                <div className="relative h-[60px]">
                  <div
                    className="absolute left-[150px] -right-3 top-[29px] h-[2px]"
                    style={{ background: ch.connected ? color : 'transparent', borderTop: ch.connected ? undefined : `2px dashed ${color}` }}
                  />
                  <button
                    type="button"
                    onClick={() => onOpen({ kind: 'channel', id: ch.id })}
                    className="absolute left-0 right-3 top-[7px] text-left px-2 py-1 rounded border bg-white dark:bg-[#0B0F17] hover:bg-slate-50 dark:hover:bg-[#131A27]"
                    style={{ borderColor: color }}
                  >
                    <span className="flex items-baseline gap-1.5">
                      <span className="text-[11px] font-mono font-semibold" style={{ color }}>{ch.name}</span>
                      <span className="text-[9px] font-mono text-slate-400">{ch.role}</span>
                    </span>
                    <span className="block text-[9px] font-mono text-slate-500 dark:text-slate-400 truncate">
                      {ch.adapter} · {ch.physicalSettings.split(',')[0]}
                    </span>
                    <span className={`block text-[9px] font-mono ${!ch.connected || vio ? 'text-rose-400' : 'text-emerald-500'}`}>
                      {!ch.connected ? 'hat kesik' : benchOpen ? `${n} paket · ihlal ${vio}` : t("kapalı")}
                    </span>
                  </button>
                </div>
                {columns.map((col) => {
                  const low = lowest(col);
                  const on = col.buses.includes(ch.name);
                  return (
                    <div key={col.key} className="relative h-[60px]">
                      <div
                        className="absolute -left-3 -right-3 top-[29px] h-[2px]"
                        style={{ background: ch.connected ? color : 'transparent', borderTop: ch.connected ? undefined : `2px dashed ${color}` }}
                      />
                      {i <= low && (
                        <div
                          className="absolute left-1/2 -translate-x-1/2 top-0 w-[2px] bg-slate-400/70 dark:bg-slate-500"
                          style={{ height: i < low ? 60 : 30 }}
                        />
                      )}
                      {on && (
                        <div
                          className="absolute left-1/2 -translate-x-1/2 top-[23px] w-[14px] h-[14px] rounded-full bg-white dark:bg-[#0B0F17]"
                          style={{ border: `3px solid ${color}` }}
                        />
                      )}
                    </div>
                  );
                })}
              </div>
            );
          })}
        </div>
      </div>

      <aside className="w-[290px] shrink-0 rounded-lg border border-sky-500/30 bg-white dark:bg-[#0B0F17] p-2.5 self-start">
        <button type="button" onClick={() => onOpen({ kind: 'station' })} className="w-full text-left mb-2">
          <span className="flex items-center gap-1.5">
            <span className="text-xs font-semibold text-slate-900 dark:text-white">Bench</span>
            <span className="text-[10px] font-mono text-slate-400 truncate">{station.label}</span>
            <span className={`ml-auto text-[10px] font-mono ${benchOpen ? 'text-emerald-500' : 'text-slate-400'}`}>
              ● {benchOpen ? t("açık") : t("kapalı")}
            </span>
          </span>
          <span className="block text-[10px] font-mono text-slate-500">stations/{station.id}.toml · variant {station.variant}</span>
        </button>
        <div className="grid grid-cols-2 gap-1.5">
          {tile(
            'Comm',
            'C',
            '#38BDF8',
            `${channels.length} kanal · ${[...new Set(channels.map((c) => c.adapter))].join('+')}`,
            { kind: 'comm' },
            undefined,
            channels.map((c, i) => (c.connected ? BUS_COLORS[i % 4] : '#F43F5E'))
          )}
          {(!live || station.variant !== '—') && tile('Signals', 'Σ', '#2DD4BF', `variant ${station.variant} ${t("eşlemesi")}`, { kind: 'station' }, { text: station.variant, tone: 'idle' })}
          {tile(
            'Kurallar',
            'R',
            '#F87171',
            `${rules.length} kural · salt okunur`,
            { kind: 'rules_summary' },
            totalViolations ? { text: `${totalViolations} ihlal`, tone: 'bad' } : { text: '0', tone: 'ok' },
            rules.map((r) => (r.violationCount ? '#F87171' : r.state === 'suspended' ? '#64748B' : '#10B981'))
          )}
          {showDut && tile('Dut', 'D', '#E2E8F0', live ? dev.heartbeatMsg : `PBIT ${dev.pbitResult} · ${dev.heartbeatMsg}`, { kind: 'dev' }, { text: dev.state === 'OPERATIONAL' ? 'OPER.' : dev.state, tone: devOk ? 'ok' : 'bad' })}
          {showPower && tile(
            'Power',
            'P',
            '#FBBF24',
            station.power.outputOn ? `${station.power.measuredVoltageV.toFixed(2)} V · ${station.power.measuredCurrentA.toFixed(2)} A` : t("çıkış kapalı"),
            { kind: 'psu' },
            { text: station.power.type === 'ManualPower' ? 'manual' : station.power.outputOn ? t("açık") : t("kapalı"), tone: station.power.outputOn ? 'ok' : 'idle' }
          )}
          {showNodes && tile(
            'Nodes',
            'N',
            '#34D399',
            station.nodes.map((n) => n.name).join(', ') || '—',
            station.nodes[0] ? { kind: 'node', id: station.nodes[0].id } : { kind: 'station' },
            { text: `${station.nodes.length}`, tone: 'idle' },
            station.nodes.map((n) => (n.enabled ? '#34D399' : '#64748B'))
          )}
          {!live && tile('Reset', '↺', '#94A3B8', 'kapsam: her test', { kind: 'station' })}
          {(!live || !live.hasPower) && tile(t("Operatör"), 'O', '#FB923C', live ? t('güç kaynağı yok: aç / kapa operatöre sorulur') : 'manual-step popup', live ? { kind: 'station' } : { kind: 'psu' })}
        </div>
        <button
          type="button"
          onClick={() => onOpen({ kind: 'services_all' })}
          className="w-full mt-1.5 text-left p-2 rounded-md border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#131A27] hover:border-sky-500/60"
        >
          <span className="text-[11px] font-semibold text-slate-900 dark:text-white">{t("Servisler")}</span>
          <span className="block mt-1 space-y-0.5">
            {station.services.map((s) => (
              <span key={s.id} className="flex items-center gap-1.5 text-[10px] font-mono text-slate-500 dark:text-slate-400">
                <span className={`w-1.5 h-1.5 rounded-full ${s.enabled ? 'bg-emerald-500' : 'bg-slate-500'}`} />
                {s.name}
                <span className="ml-auto truncate max-w-[130px]">{s.endpointOrPath}</span>
              </span>
            ))}
          </span>
        </button>
      </aside>
    </div>
  );
};
