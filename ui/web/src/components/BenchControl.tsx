import React, { useEffect, useState } from 'react';
import { ChevronDown, ChevronRight, Play, Plus, Power, RotateCw, Send, Square, Trash2 } from 'lucide-react';
import { fill, useT } from '../i18n';

/** asl_testing.ui.bench_worker'ın durumu (GET /api/bench). */
export interface BenchMessage {
  key: string;
  name: string;
  channel: string;
  signature: string;
  period: number | null;
  running: boolean;
  owner: string;
  fields: { path: string; value: unknown }[];
}
export interface BenchState {
  station: string;
  run: string;
  power: { kind: 'psu' | 'manual'; is_on: boolean | null; outputs: number[] | null };
  dut: null | { class: string; state: string | null; requests: string[] };
  nodes: { name: string; class: string; open: boolean; attrs: Record<string, unknown> }[];
  messages: BenchMessage[];
  classes: { name: string; params: string[] }[];
  question: string;
  channels?: { channel: string; adapter: string; connected: boolean }[];
  services?: { name: string; on: boolean }[];
  rule_state?: { suspended: string[]; allowed: string[] };
}
export interface BenchSessionStatus {
  open: boolean;
  station: string;
  run: string;
  question: string;
  error: string;
  log: { t: number; cmd: string; ok: boolean; text: string }[];
  bench?: BenchState;
  bench_error?: string;
  stderr?: string[];
}

export type BenchCmd = (cmd: string, args?: Record<string, unknown>) => Promise<unknown>;

/** "0x21", "12", "1.5", "true" → sayı / bool; gerisi metin. */
export const parseValue = (s: string): unknown => {
  const v = s.trim();
  if (/^-?0x[0-9a-f]+$/i.test(v)) return parseInt(v, 16);
  if (/^-?\d+$/.test(v)) return parseInt(v, 10);
  if (/^-?\d*\.\d+(e-?\d+)?$/i.test(v)) return parseFloat(v);
  if (v === 'true' || v === 'false') return v === 'true';
  return s;
};

const show = (v: unknown) => (v === null || v === undefined ? '' : typeof v === 'number' && Number.isInteger(v) && v > 255 ? `0x${v.toString(16)}` : String(v));

const card = 'rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0E131D] p-4 space-y-3 text-xs';
const btn = 'px-2.5 py-1 rounded border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 flex items-center gap-1';
const input = 'px-2 py-1 font-mono text-[11px] rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] text-slate-800 dark:text-slate-200';

/** Etkileşimli Bench'in gönderim satırları: mesaj seç, alanlarını değiştir, gönder / periyodik başlat. */
export const BenchMessages: React.FC<{ state: BenchState; cmd: BenchCmd; preset?: { cls: string; n: number } | null }> = ({ state, cmd, preset }) => {
  const t = useT();
  const [open, setOpen] = useState<string | null>(null);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [cls, setCls] = useState('');
  const [args, setArgs] = useState<Record<string, string>>({});
  const [period, setPeriod] = useState('');
  // son gönderimin sonucu (mesaj başına): ✓ saat ya da ✗ (neden bildirimde ve Komut geçmişinde)
  const [sent, setSent] = useState<Record<string, { ok: boolean; at: Date }>>({});
  const send = async (m: BenchMessage) => {
    await apply(m);
    const r: any = await cmd('send', { key: m.key });
    setSent((x) => ({ ...x, [m.key]: { ok: !!r && r.sent !== false, at: new Date() } }));
  };
  const params = state.classes.find((c) => c.name === cls)?.params ?? [];
  useEffect(() => {
    // Mesajlar paneli → sağ tık → gönderim satırı ekle: sınıf seçili gelir
    if (preset?.cls && state.classes.some((c) => c.name === preset.cls)) {
      setCls(preset.cls);
      setArgs({});
    }
  }, [preset?.n]);

  const apply = async (m: BenchMessage) => {
    const fields: Record<string, unknown> = {};
    for (const f of m.fields) {
      const k = `${m.key}|${f.path}`;
      if (k in edits) fields[f.path] = parseValue(edits[k]);
    }
    if (Object.keys(fields).length) await cmd('set', { key: m.key, fields });
    setEdits((e) => Object.fromEntries(Object.entries(e).filter(([k]) => !k.startsWith(`${m.key}|`))));
  };

  return (
    <div className="space-y-2">
      {state.messages.map((m) => {
        const expanded = open === m.key;
        const dirty = Object.keys(edits).some((k) => k.startsWith(`${m.key}|`));
        return (
          <div key={m.key} className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0B0F17] text-xs">
            <div className="px-3 py-2 flex items-center gap-2">
              <button type="button" onClick={() => setOpen(expanded ? null : m.key)} className="text-slate-400">
                {expanded ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
              </button>
              <div className="min-w-0 flex-1">
                <div className="font-mono font-semibold text-slate-900 dark:text-white truncate">
                  {m.name} <span className="font-normal text-slate-400">{m.signature}</span>
                </div>
                <div className="font-mono text-[10px] text-slate-500">
                  {m.channel} · {m.period ? `${m.period}s` : 'event'}
                  {m.owner ? ` · ${m.owner === 'ui' ? t('arayüz') : m.owner}` : ''}
                  {m.running ? ` · ${t('gönderiliyor')}` : ''}
                </div>
                {sent[m.key] && (
                  <div className={`font-mono text-[10px] ${sent[m.key].ok ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-500'}`}>
                    {sent[m.key].ok
                      ? fill(t('✓ gönderildi {t}'), { t: sent[m.key].at.toLocaleTimeString() })
                      : fill(t('✗ gönderilemedi {t} (neden: Komut geçmişi)'), { t: sent[m.key].at.toLocaleTimeString() })}
                  </div>
                )}
              </div>
              <button type="button" className={btn} title="comm.send()" onClick={() => void send(m)}>
                <Send className="w-3 h-3" />
              </button>
              {m.period ? (
                m.running ? (
                  <button type="button" className={btn} title="comm.stop()" onClick={() => cmd('stop', { key: m.key })}>
                    <Square className="w-3 h-3" />
                  </button>
                ) : (
                  <button type="button" className={btn} title="comm.start()" onClick={async () => { await apply(m); await cmd('start', { key: m.key }); }}>
                    <Play className="w-3 h-3" />
                  </button>
                )
              ) : null}
              {m.owner === 'ui' && (
                <button type="button" className={btn} title={t('Kaldır')} onClick={() => cmd('remove', { key: m.key })}>
                  <Trash2 className="w-3 h-3" />
                </button>
              )}
            </div>
            {expanded && (
              <div className="px-3 pb-3 space-y-1">
                {m.fields.map((f) => {
                  const k = `${m.key}|${f.path}`;
                  return (
                    <label key={f.path} className="flex items-center gap-2">
                      <span className="w-36 shrink-0 font-mono text-[11px] text-slate-400 truncate" title={f.path}>
                        {f.path}
                      </span>
                      <input
                        className={`${input} flex-1 min-w-0 ${k in edits ? 'border-amber-500' : ''}`}
                        value={k in edits ? edits[k] : show(f.value)}
                        onChange={(e) => setEdits((x) => ({ ...x, [k]: e.target.value }))}
                      />
                    </label>
                  );
                })}
                <div className="pt-1 flex justify-end">
                  <button type="button" disabled={!dirty} className={btn} onClick={() => apply(m)}>
                    {t('Değerleri yaz')}
                  </button>
                </div>
              </div>
            )}
          </div>
        );
      })}

      <div className="rounded-lg border border-dashed border-slate-300 dark:border-slate-700 p-3 space-y-2 text-xs">
        <div className="font-semibold text-slate-800 dark:text-slate-200">{t('Yeni gönderim satırı')}</div>
        <select className={`${input} w-full`} value={cls} onChange={(e) => { setCls(e.target.value); setArgs({}); }}>
          <option value="">{t('Mesaj sınıfı seç…')}</option>
          {state.classes.map((c) => (
            <option key={c.name} value={c.name}>
              {c.name}
            </option>
          ))}
        </select>
        {params.map((p) => (
          <label key={p} className="flex items-center gap-2">
            <span className="w-28 shrink-0 font-mono text-[11px] text-slate-400">{p}</span>
            <input className={`${input} flex-1 min-w-0`} placeholder="0x21" value={args[p] ?? ''} onChange={(e) => setArgs((a) => ({ ...a, [p]: e.target.value }))} />
          </label>
        ))}
        {cls && (
          <label className="flex items-center gap-2">
            <span className="w-28 shrink-0 text-[11px] text-slate-400">{t('periyot (s)')}</span>
            <input className={`${input} flex-1 min-w-0`} placeholder={t('boş: olay')} value={period} onChange={(e) => setPeriod(e.target.value)} />
          </label>
        )}
        <div className="flex justify-end">
          <button
            type="button"
            disabled={!cls || params.some((p) => !(args[p] ?? '').trim())}
            className="px-2.5 py-1 rounded bg-sky-600 hover:bg-sky-500 disabled:opacity-40 text-white flex items-center gap-1"
            onClick={async () => {
              await cmd('create', { class: cls, args: params.map((p) => parseValue(args[p])), period: period ? parseFloat(period) : null });
              setCls('');
              setArgs({});
              setPeriod('');
            }}
          >
            <Plus className="w-3 h-3" /> {t('Ekle')}
          </button>
        </div>
      </div>
    </div>
  );
};

interface Props {
  station: string;
  session: BenchSessionStatus | null;
  locked: boolean;
  onOpen: () => void;
  onClose: () => void;
  cmd: BenchCmd;
  preset?: { cls: string; n: number } | null;
}

/** Bench sekmesi → Etkileşimli: arayüzün kendi Bench'i (ayrı süreçte), CANoe'daki gibi elle sürmek için. */
export const BenchControl: React.FC<Props> = ({ station, session, locked, onOpen, onClose, cmd, preset }) => {
  const t = useT();
  const tt = (s: string, v: Record<string, string | number>) => fill(t(s), v);
  const b = session?.bench;
  const [attrEdits, setAttrEdits] = useState<Record<string, string>>({});

  return (
    <div className="flex-1 overflow-auto p-5">
      <div className="max-w-[1100px] mx-auto grid grid-cols-1 xl:grid-cols-2 gap-4">
        <div className={`${card} xl:col-span-2`}>
          <div className="flex items-center justify-between gap-3">
            <div>
              <div className="font-semibold text-slate-900 dark:text-white text-sm">{t('Etkileşimli Bench')}</div>
              <div className="text-slate-500 dark:text-slate-400">
                {session?.open
                  ? tt('Açık: {s} · trafik {r} klasörüne yazılıyor (Trace ve Measurement bu koşuyu gösterir).', { s: session.station, r: session.run })
                  : tt("Kapalı. Açınca {s} istasyonuyla bir Bench ayrı süreçte açılır; açıkken Run testleri bu Bench'in içinde koşar.", { s: station })}
              </div>
            </div>
            {session?.open ? (
              <button type="button" onClick={onClose} className="px-3 py-1.5 rounded bg-rose-600 hover:bg-rose-500 text-white flex items-center gap-1.5">
                <Square className="w-3.5 h-3.5" /> {t("Bench'i kapat")}
              </button>
            ) : (
              <button type="button" disabled={locked} onClick={onOpen} className="px-3 py-1.5 rounded bg-sky-600 hover:bg-sky-500 disabled:opacity-40 text-white flex items-center gap-1.5">
                <Play className="w-3.5 h-3.5" /> {t("Bench'i aç")}
              </button>
            )}
          </div>
          {locked && !session?.open && <div className="text-amber-600 dark:text-amber-300">{t('Bir koşu sürüyor: donanımın tek sahibi olur.')}</div>}
          {session?.error && <div className="text-rose-500 font-mono break-all">{session.error}</div>}
          {session?.stderr?.length ? <pre className="max-h-40 overflow-auto text-[10px] text-slate-500 whitespace-pre-wrap">{session.stderr.join('\n')}</pre> : null}
        </div>

        {session?.question && (
          <div className="xl:col-span-2 rounded-lg border border-amber-500/50 bg-amber-500/10 p-4 text-sm flex items-center justify-between gap-3">
            <div className="text-amber-700 dark:text-amber-200">
              <div className="text-xs font-semibold">{t('Elle adım (operatör)')}</div>
              {session.question}
            </div>
            <div className="flex gap-2 shrink-0">
              <button type="button" onClick={() => cmd('__answer', { yes: true })} className="px-3 py-1.5 rounded bg-emerald-600 text-white">{t('Evet')}</button>
              <button type="button" onClick={() => cmd('__answer', { yes: false })} className="px-3 py-1.5 rounded bg-rose-600 text-white">{t('Hayır')}</button>
            </div>
          </div>
        )}

        {b && (
          <>
            <div className={card}>
              <div className="font-semibold text-slate-800 dark:text-slate-200 flex items-center gap-1.5">
                <Power className="w-3.5 h-3.5" /> {t('Güç')} <span className="font-normal text-slate-400">({b.power.kind === 'psu' ? 'PsuPower' : 'ManualPower'})</span>
              </div>
              <div className="font-mono">
                {t('Durum')}: <strong className={b.power.is_on ? 'text-emerald-500' : 'text-slate-400'}>{b.power.is_on === null ? t('bilinmiyor') : b.power.is_on ? 'ON' : 'OFF'}</strong>
                {b.power.outputs ? ` · outputs ${b.power.outputs.join(', ')}` : ''}
              </div>
              <div className="flex gap-2">
                <button type="button" className={btn} onClick={() => cmd('power', { on: true })}>ON</button>
                <button type="button" className={btn} onClick={() => cmd('power', { on: false })}>OFF</button>
                <button type="button" className={btn} onClick={() => cmd('power_cycle')}>
                  <RotateCw className="w-3 h-3" /> {b.dut ? 'dut.restart()' : 'power.cycle()'}
                </button>
              </div>
            </div>

            <div className={card}>
              <div className="font-semibold text-slate-800 dark:text-slate-200">DUT</div>
              {b.dut ? (
                <>
                  <div className="font-mono">
                    {b.dut.class} · {t('durum')}: <strong className="text-sky-500">{b.dut.state ?? '—'}</strong>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {b.dut.requests.length ? (
                      b.dut.requests.map((r) => (
                        <button key={r} type="button" className={btn} title={`dut.request("${r}")`} onClick={() => cmd('dut_request', { state: r })}>
                          request {r}
                        </button>
                      ))
                    ) : (
                      <span className="text-slate-400">{t('DUT sınıfında go_<DURUM> yok.')}</span>
                    )}
                  </div>
                </>
              ) : (
                <div className="text-slate-400">{t('İstasyonda [dut] yok.')}</div>
              )}
            </div>

            <div className={`${card} xl:col-span-2`}>
              <div className="font-semibold text-slate-800 dark:text-slate-200">{t("Node'lar")}</div>
              {b.nodes.length === 0 && <div className="text-slate-400">{t('İstasyonda [nodes] yok.')}</div>}
              {b.nodes.map((n) => (
                <div key={n.name} className="rounded border border-slate-200 dark:border-slate-800 p-3 space-y-2">
                  <div className="flex items-center justify-between">
                    <div className="font-mono">
                      <strong className="text-slate-900 dark:text-white">{n.name}</strong> <span className="text-slate-400">{n.class}</span>{' '}
                      <span className={n.open ? 'text-emerald-500' : 'text-slate-400'}>{n.open ? t('açık') : t('kapalı')}</span>
                    </div>
                    <button type="button" className={btn} onClick={() => cmd(n.open ? 'node_close' : 'node_open', { name: n.name })}>
                      {n.open ? t('Durdur') : t('Başlat')}
                    </button>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-x-4 gap-y-1">
                    {Object.entries(n.attrs)
                      .filter(([k]) => k !== 'name')
                      .map(([k, v]) => {
                        const id = `${n.name}.${k}`;
                        return (
                          <label key={k} className="flex items-center gap-2">
                            <span className="w-28 shrink-0 font-mono text-[11px] text-slate-400">{k}</span>
                            <input
                              className={`${input} flex-1 min-w-0 ${id in attrEdits ? 'border-amber-500' : ''}`}
                              value={id in attrEdits ? attrEdits[id] : show(v)}
                              onChange={(e) => setAttrEdits((x) => ({ ...x, [id]: e.target.value }))}
                              onKeyDown={async (e) => {
                                if (e.key === 'Enter' && id in attrEdits) {
                                  await cmd('node_set', { name: n.name, attr: k, value: parseValue(attrEdits[id]) });
                                  setAttrEdits((x) => Object.fromEntries(Object.entries(x).filter(([q]) => q !== id)));
                                }
                              }}
                            />
                          </label>
                        );
                      })}
                  </div>
                  <div className="text-[10px] text-slate-400">{t('Değeri yazıp Enter: node özelliği değişir (ör. scenario).')}</div>
                </div>
              ))}
            </div>

            <div className={`${card} xl:col-span-2`}>
              <div className="font-semibold text-slate-800 dark:text-slate-200">{t('Mesaj gönderme')}</div>
              <BenchMessages state={b} cmd={cmd} preset={preset} />
            </div>
          </>
        )}

        {session && session.log.length > 0 && (
          <div className={`${card} xl:col-span-2`}>
            <div className="font-semibold text-slate-800 dark:text-slate-200">{t('Komut geçmişi')}</div>
            <div className="font-mono text-[11px] space-y-0.5 max-h-52 overflow-auto">
              {[...session.log].reverse().map((l, i) => (
                <div key={i} className={l.ok ? 'text-slate-600 dark:text-slate-300' : 'text-rose-500'}>
                  {new Date(l.t * 1000).toLocaleTimeString()} {l.ok ? '✓' : '✖'} {l.cmd} {l.text}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
