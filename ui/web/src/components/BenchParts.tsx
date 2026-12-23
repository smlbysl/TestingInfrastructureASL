import React, { useEffect, useMemo, useState } from 'react';
import { Plus, X } from 'lucide-react';
import * as L from '../live';
import { fill, useT } from '../i18n';
import { NewAdapterDialog, NewAdapterResult } from './NewAdapterDialog';

type Data = Record<string, any>;

/** İstasyon düzenleyicisinin şeması (GET /api/schema) içinden burada gerekenler. */
export interface PartsSchema {
  vias: Record<string, { class: string; line_keys: string[]; required: string[] }>;
  protocols: string[];
  power_types: Record<string, { keys: string[]; outputs: number; transport: string | null }>;
  transports: Record<string, { keys: string[]; required: string[] }>;
}

/** Ne açılır: yeni istasyon sihirbazı ya da açık istasyona tek parça ekleme. */
export type PartsMode = 'new' | 'adapter' | 'dut' | 'power' | 'node';

const input =
  'w-full px-2 py-1 font-mono text-[11px] rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] text-slate-800 dark:text-slate-200 disabled:opacity-50';
const box = 'rounded-lg border border-slate-200 dark:border-slate-800 p-3 space-y-2';

const NUMERIC = /^-?\d+(\.\d+)?$/;
const value = (s: string): any => (NUMERIC.test(s.trim()) ? (s.includes('.') ? parseFloat(s) : parseInt(s, 10)) : s.trim());
/** "rs422.p1" → sim satırı { protocol: "rs422", interface: 1 }. */
const simLine = (channel: string, index: number): Data => {
  const m = channel.match(/(\d+)\s*$/);
  return { via: 'sim', protocol: channel.split('.')[0], interface: m ? parseInt(m[1], 10) : index };
};
const nodeName = (spec: string) =>
  spec
    .split(':')[1]
    .replace(/Node$/, '')
    .replace(/(?<!^)([A-Z])/g, '_$1')
    .toLowerCase() || 'node';

/**
 * Bench parçaları: yeni istasyon (kanallar ve via'ları, adaptörler, güç kaynağı, DUT, node'lar) ya da açık
 * istasyona tek parça ekleme (Ekle menüsü). Sonuç istasyon dosyasının verisi olarak döner; çağıran kaydeder ve
 * kayıt her zamanki kontrolden geçer. Yeni DUT ve yeni adaptör sınıfları dosya olarak hemen yazılır.
 */
export const BenchPartsDialog: React.FC<{
  mode: PartsMode;
  schema: PartsSchema;
  channels: { name: string; attr: string }[];
  stationNames: string[];
  /** Açık istasyonun verisi (tek parça eklerken başlangıç). */
  base: Data;
  onClose: () => void;
  /** name: yeni istasyonun adı (mode 'new'), copyFrom: kaynağı. */
  onDone: (data: Data, create?: { name: string; copyFrom: string }) => Promise<void> | void;
}> = ({ mode, schema, channels, stationNames, base, onClose, onDone }) => {
  const t = useT();
  const tt = (s: string, v: Record<string, string | number>) => fill(t(s), v);
  const isNew = mode === 'new';
  const show = (part: PartsMode) => isNew || mode === part;

  // ---- yeni istasyon
  const [name, setName] = useState('');
  const [copyFrom, setCopyFrom] = useState('');
  const [start, setStart] = useState<Data>(isNew ? {} : base);
  useEffect(() => {
    if (!isNew) return;
    if (!copyFrom) return setStart({});
    L.api<{ data: Data }>(`stations/${encodeURIComponent(copyFrom)}/file`)
      .then((f) => setStart(f.data))
      .catch(() => setStart({}));
  }, [copyFrom]);

  // ---- kanallar ve via'lar
  const [customVias, setCustomVias] = useState<Record<string, string>>({}); // via -> "modül:Sınıf" (yeni adaptör)
  const viaNames = useMemo(
    () =>
      Array.from(
        new Set([
          ...Object.keys(schema.vias),
          ...Object.keys(start).filter((k) => start[k] && typeof start[k] === 'object' && typeof start[k].class === 'string'),
          ...Object.keys(customVias),
        ])
      ),
    [schema, start, customVias]
  );
  const [lines, setLines] = useState<Record<string, Data | null>>({});
  useEffect(() => {
    const from: Data = start.interfaces ?? {};
    setLines(Object.fromEntries(channels.map((c, i) => [c.name, from[c.name] ? { ...from[c.name] } : isNew ? simLine(c.name, i) : null])));
  }, [start, channels]);
  const [adapterFor, setAdapterFor] = useState(false);

  // ---- güç
  const [powerOn, setPowerOn] = useState<boolean>(!!(base.power && !isNew) || mode === 'power');
  const types = Object.keys(schema.power_types);
  const [power, setPower] = useState<Data>(() => ({ type: types.includes('sim') && isNew ? 'sim' : types[0] ?? 'sim', voltage: '28', current: '3' }));
  useEffect(() => {
    if (isNew && start.power) {
      setPowerOn(true);
      setPower({ ...start.power, voltage: String(start.power.output?.['1']?.voltage ?? ''), current: String(start.power.output?.['1']?.current ?? '') });
    }
  }, [start]);
  const ptype = schema.power_types[power.type];
  const transport = String(power.transport || ptype?.transport || '');
  const connKeys = transport ? schema.transports[transport]?.keys ?? [] : [];
  const connRequired = transport ? schema.transports[transport]?.required ?? [] : [];

  // ---- DUT
  const [parts, setParts] = useState<{ duts: string[]; nodes: string[]; loaded?: boolean }>({ duts: [], nodes: [] });
  const [beats, setBeats] = useState<{ name: string; module: string; cls: string; direction: string }[]>([]);
  useEffect(() => {
    L.api<{ duts: string[]; nodes: string[] }>('parts')
      .then((r) => setParts({ ...r, loaded: true }))
      .catch(() => setParts({ duts: [], nodes: [], loaded: true }));
    if (show('dut')) L.api<{ objects: typeof beats }>('messages').then((m) => setBeats(m.objects || [])).catch(() => undefined);
  }, []);
  const [dutMode, setDutMode] = useState<'none' | 'existing' | 'new'>(mode === 'dut' ? 'existing' : 'none');
  const [dutClass, setDutClass] = useState('');
  const [newDut, setNewDut] = useState({ cls: 'MyDut', heartbeat: '', ready: 'OPERATIONAL' });
  useEffect(() => {
    if (start.dut?.class) {
      setDutMode('existing');
      setDutClass(start.dut.class);
    }
  }, [start]);
  useEffect(() => {
    if (!dutClass && parts.duts.length) setDutClass(parts.duts[0]);
    if (parts.loaded && dutMode === 'existing' && !parts.duts.length && mode === 'dut') setDutMode('new');
  }, [parts]);

  // ---- node'lar
  const [nodes, setNodes] = useState<Record<string, { on: boolean; name: string }>>({});
  useEffect(() => {
    const had: Data = start.nodes ?? {};
    setNodes(
      Object.fromEntries(
        parts.nodes.map((spec) => {
          const existing = Object.entries(had).find(([, v]) => v === spec);
          return [spec, { on: !!existing, name: existing ? existing[0] : nodeName(spec) }];
        })
      )
    );
  }, [parts, start]);
  const [extraNode, setExtraNode] = useState({ name: '', spec: '' });
  const [newNode, setNewNode] = useState({ name: '', cls: '' });

  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const build = async (): Promise<Data> => {
    const d: Data = JSON.parse(JSON.stringify(start));
    Object.entries(customVias).forEach(([via, spec]) => (d[via] = { ...(d[via] ?? {}), class: spec }));
    if (show('adapter') || isNew) {
      const ifaces: Data = { ...(d.interfaces ?? {}) };
      Object.entries(lines).forEach(([k, l]) => {
        if (l) ifaces[k] = l;
        else if (isNew) delete ifaces[k];
      });
      d.interfaces = ifaces;
    }
    if (show('power')) {
      if (powerOn) {
        const { voltage, current, ...rest } = power;
        const out: Data = {};
        if (String(voltage).trim()) out.voltage = value(String(voltage));
        if (String(current).trim()) out.current = value(String(current));
        const p: Data = {};
        Object.entries(rest).forEach(([k, v]) => {
          if (k === 'output' || k === 'switch') return;
          if (String(v ?? '').trim() !== '') p[k] = typeof v === 'string' ? value(v) : v;
        });
        p.switch = rest.switch ?? [1];
        p.output = { ...(rest.output ?? {}), ...(Object.keys(out).length ? { '1': { ...(rest.output?.['1'] ?? {}), ...out } } : {}) };
        if (!Object.keys(p.output).length) delete p.output;
        d.power = p;
      } else if (isNew) delete d.power;
    }
    if (show('dut')) {
      if (dutMode === 'none') {
        if (isNew) delete d.dut;
      } else if (dutMode === 'existing') {
        if (!dutClass.trim()) throw new Error(t('DUT sınıfı seçin'));
        d.dut = { class: dutClass.trim() };
      } else {
        const r = await L.api<{ spec: string; file: string }>('dut/new', { class: newDut.cls, heartbeat: newDut.heartbeat, ready: newDut.ready });
        d.dut = { class: r.spec };
      }
    }
    if (show('node')) {
      const n: Data = isNew ? {} : { ...(d.nodes ?? {}) };
      Object.entries(nodes).forEach(([spec, v]) => {
        if (v.on && v.name.trim()) n[v.name.trim()] = spec;
        else Object.keys(n).forEach((k) => n[k] === spec && delete n[k]);
      });
      if (extraNode.name.trim() && extraNode.spec.trim()) n[extraNode.name.trim()] = extraNode.spec.trim();
      if (newNode.name.trim() || newNode.cls.trim()) {
        if (!newNode.name.trim() || !newNode.cls.trim()) throw new Error(t('Yeni node için ad ve sınıf adı gerekli'));
        if (n[newNode.name.trim()]) throw new Error(tt('{n} adında node var', { n: newNode.name.trim() }));
        const r = await L.api<{ spec: string; file: string }>('node/new', { class: newNode.cls.trim() });
        n[newNode.name.trim()] = r.spec;
      }
      if (Object.keys(n).length) d.nodes = n;
      else delete d.nodes;
    }
    return d;
  };

  const done = async () => {
    setBusy(true);
    setError('');
    try {
      if (isNew && !/^[\w.-]+$/.test(name.trim())) throw new Error(t('İstasyon adı: harf, rakam, _ . -'));
      if (isNew && stationNames.includes(name.trim())) throw new Error(tt('{n} istasyonu var', { n: name.trim() }));
      const data = await build();
      await onDone(data, isNew ? { name: name.trim(), copyFrom } : undefined);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const title: Record<PartsMode, string> = {
    new: t('Yeni Bench (istasyon)'),
    adapter: t('Adaptör ekle'),
    dut: t('DUT ekle'),
    power: t('Güç kaynağı ekle'),
    node: t('Node ekle'),
  };

  return (
    <div className="fixed inset-0 z-[80] bg-black/40 flex items-center justify-center p-4" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      {adapterFor && (
        <NewAdapterDialog
          channels={channels.map((c) => c.name)}
          onClose={() => setAdapterFor(false)}
          onCreated={(r: NewAdapterResult, chosen) => {
            setAdapterFor(false);
            setCustomVias((v) => ({ ...v, [r.via]: r.spec }));
            setLines((ls) => ({ ...ls, ...Object.fromEntries(chosen.map((c) => [c, { via: r.via }])) }));
          }}
        />
      )}
      <div className="w-full max-w-3xl max-h-[92vh] flex flex-col rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#101622] shadow-2xl text-xs">
        <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
          <div className="font-semibold text-slate-900 dark:text-white text-sm">{title[mode]}</div>
          <button type="button" onClick={onClose} className="p-1 text-slate-400 hover:text-slate-700 dark:hover:text-slate-200">
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="flex-1 overflow-auto p-4 space-y-3">
          {isNew && (
            <div className={`${box} grid grid-cols-2 gap-2`}>
              <label className="block">
                <span className="text-[10px] text-slate-400">{t('ad')}</span>
                <input className={input} value={name} placeholder="lab1" onChange={(e) => setName(e.target.value)} />
              </label>
              <label className="block">
                <span className="text-[10px] text-slate-400">{t('Başlangıç')}</span>
                <select className={input} value={copyFrom} onChange={(e) => setCopyFrom(e.target.value)}>
                  <option value="">{t('(boş)')}</option>
                  {stationNames.map((n) => (
                    <option key={n} value={n}>
                      {tt('{n} kopyası', { n })}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          )}

          {show('adapter') && (
            <div className={box}>
              <div className="flex items-center justify-between">
                <div className="font-semibold text-slate-800 dark:text-slate-100">{t('Kanallar ve adaptörler (via)')}</div>
                <button type="button" onClick={() => setAdapterFor(true)} className="px-2 py-1 rounded border border-slate-200 dark:border-slate-700 hover:text-sky-500 flex items-center gap-1">
                  <Plus className="w-3 h-3" /> {t('Yeni adaptör yaz')}
                </button>
              </div>
              <div className="text-[10px] text-slate-400">{t('Her kanalı neyin taşıdığı. sim: donanım yok; serial / udp / httpcom: gerçek hat; kendi adaptörün de seçilebilir.')}</div>
              {channels.map((c, i) => {
                const l = lines[c.name];
                const via = l?.via ?? '';
                const req = Array.from(new Set([...(schema.vias[via]?.required ?? []), ...(via === 'sim' || via === 'httpcom' ? ['protocol', 'interface'] : [])]));
                return (
                  <div key={c.name} className="flex flex-wrap items-center gap-2">
                    <span className="w-28 font-mono text-[11px] text-slate-700 dark:text-slate-200">{c.name}</span>
                    <select
                      className={`${input} !w-32`}
                      value={via}
                      onChange={(e) => {
                        const v = e.target.value;
                        setLines((ls) => ({ ...ls, [c.name]: !v ? null : v === 'sim' ? simLine(c.name, i) : { via: v, ...(v === 'httpcom' ? { protocol: c.name.split('.')[0], interface: simLine(c.name, i).interface } : {}) } }));
                      }}
                    >
                      <option value="">{isNew ? t('(kullanılmaz)') : t('(değişmez)')}</option>
                      {viaNames.map((v) => (
                        <option key={v} value={v}>
                          {v}
                        </option>
                      ))}
                    </select>
                    {l &&
                      req.map((k) => (
                        <label key={k} className="flex items-center gap-1">
                          <span className="text-[10px] font-mono text-slate-400">{k}</span>
                          <input
                            className={`${input} !w-24`}
                            value={l[k] ?? ''}
                            onChange={(e) => setLines((ls) => ({ ...ls, [c.name]: { ...l, [k]: value(e.target.value) } }))}
                          />
                        </label>
                      ))}
                  </div>
                );
              })}
            </div>
          )}

          {show('power') && (
            <div className={box}>
              <label className="flex items-center gap-2 font-semibold text-slate-800 dark:text-slate-100">
                <input type="checkbox" checked={powerOn} onChange={(e) => setPowerOn(e.target.checked)} />
                {t('Güç kaynağı')}
                <span className="font-normal text-[10px] text-slate-400">{powerOn ? '[power]' : t('yok: operatör elle açıp kapatır (Evet / Hayır sorusu)')}</span>
              </label>
              {powerOn && (
                <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
                  <label className="block">
                    <span className="text-[10px] font-mono text-slate-400">type</span>
                    <select className={input} value={power.type} onChange={(e) => setPower({ ...power, type: e.target.value })}>
                      {types.map((x) => (
                        <option key={x} value={x}>
                          {x}
                        </option>
                      ))}
                    </select>
                  </label>
                  {ptype?.transport !== null && (
                    <label className="block">
                      <span className="text-[10px] font-mono text-slate-400">transport</span>
                      <select className={input} value={power.transport ?? ''} onChange={(e) => setPower({ ...power, transport: e.target.value })}>
                        <option value="">{tt('(varsayılan: {d})', { d: ptype?.transport ?? '—' })}</option>
                        {Object.keys(schema.transports).map((x) => (
                          <option key={x} value={x}>
                            {x}
                          </option>
                        ))}
                      </select>
                    </label>
                  )}
                  {ptype?.transport !== null &&
                    connKeys
                      .filter((k) => k !== 'timeout')
                      .map((k) => (
                        <label key={k} className="block">
                          <span className="text-[10px] font-mono text-slate-400">
                            {k}
                            {connRequired.includes(k) ? ' *' : ''}
                          </span>
                          <input className={input} value={power[k] ?? ''} onChange={(e) => setPower({ ...power, [k]: e.target.value })} />
                        </label>
                      ))}
                  <label className="block">
                    <span className="text-[10px] font-mono text-slate-400">{t('çıkış 1 gerilim (V)')}</span>
                    <input className={input} value={power.voltage ?? ''} onChange={(e) => setPower({ ...power, voltage: e.target.value })} />
                  </label>
                  <label className="block">
                    <span className="text-[10px] font-mono text-slate-400">{t('çıkış 1 akım (A)')}</span>
                    <input className={input} value={power.current ?? ''} onChange={(e) => setPower({ ...power, current: e.target.value })} />
                  </label>
                </div>
              )}
            </div>
          )}

          {show('dut') && (
            <div className={box}>
              <div className="font-semibold text-slate-800 dark:text-slate-100">{t('DUT (test edilen cihaz)')}</div>
              <div className="flex flex-wrap gap-3">
                {(
                  [
                    ['none', t('Yok')],
                    ['existing', t('Projedeki bir sınıf')],
                    ['new', t('Yeni DUT sınıfı yaz')],
                  ] as const
                ).map(([k, label]) => (
                  <label key={k} className="flex items-center gap-1">
                    <input type="radio" checked={dutMode === k} onChange={() => setDutMode(k)} />
                    {label}
                  </label>
                ))}
              </div>
              {dutMode === 'existing' && (
                <label className="block">
                  <span className="text-[10px] font-mono text-slate-400">[dut] class</span>
                  <input className={input} list="asl-dut-classes" value={dutClass} placeholder="lib.project.dut:MyDut" onChange={(e) => setDutClass(e.target.value)} />
                  <datalist id="asl-dut-classes">
                    {parts.duts.map((d) => (
                      <option key={d} value={d} />
                    ))}
                  </datalist>
                  {!parts.duts.length && <span className="text-[10px] text-amber-500">{t('Projede Dut sınıfı bulunamadı; "Yeni DUT sınıfı yaz" seçin.')}</span>}
                </label>
              )}
              {dutMode === 'new' && (
                <div className="grid grid-cols-3 gap-2">
                  <label className="block">
                    <span className="text-[10px] font-mono text-slate-400">{t('sınıf adı')}</span>
                    <input className={input} value={newDut.cls} onChange={(e) => setNewDut({ ...newDut, cls: e.target.value.trim() })} />
                  </label>
                  <label className="block">
                    <span className="text-[10px] font-mono text-slate-400">{t('heartbeat (durum mesajı)')}</span>
                    <select className={input} value={newDut.heartbeat} onChange={(e) => setNewDut({ ...newDut, heartbeat: e.target.value })}>
                      <option value="">{t('(sonra kodda)')}</option>
                      {beats
                        .filter((b) => b.direction.includes('RX'))
                        .map((b) => (
                          <option key={`${b.module}:${b.name}`} value={`${b.module}:${b.name}`}>
                            {b.name} ({b.cls})
                          </option>
                        ))}
                    </select>
                  </label>
                  <label className="block">
                    <span className="text-[10px] font-mono text-slate-400">{t('hazır durumu')}</span>
                    <input className={input} value={newDut.ready} onChange={(e) => setNewDut({ ...newDut, ready: e.target.value.trim() })} />
                  </label>
                  <div className="col-span-3 text-[10px] text-slate-400">{t('Header modülünün yanına dut.py yazılır; durumu mesajdan okuyan satırı kodda doldurursun.')}</div>
                </div>
              )}
            </div>
          )}

          {show('node') && (
            <div className={box}>
              <div className="font-semibold text-slate-800 dark:text-slate-100">{t("Node'lar (simüle birimler)")}</div>
              <div className="text-[10px] text-slate-400">{t('Gerçek masada genelde node olmaz; simülasyonda cihazı ya da karşı birimi taklit eder.')}</div>
              {parts.nodes.map((spec) => {
                const v = nodes[spec] ?? { on: false, name: nodeName(spec) };
                return (
                  <div key={spec} className="flex items-center gap-2">
                    <input type="checkbox" checked={v.on} onChange={(e) => setNodes((n) => ({ ...n, [spec]: { ...v, on: e.target.checked } }))} />
                    <input className={`${input} !w-32`} value={v.name} onChange={(e) => setNodes((n) => ({ ...n, [spec]: { ...v, name: e.target.value } }))} />
                    <span className="font-mono text-[11px] text-slate-500 truncate">{spec}</span>
                  </div>
                );
              })}
              {!parts.nodes.length && <div className="text-[11px] text-slate-400">{t('Projede Node sınıfı bulunamadı.')}</div>}
              <div className="flex items-center gap-2">
                <span className="text-[10px] text-slate-400 w-16">{t('başka')}</span>
                <input className={`${input} !w-32`} placeholder={t('ad')} value={extraNode.name} onChange={(e) => setExtraNode({ ...extraNode, name: e.target.value })} />
                <input className={input} placeholder="modül:Sınıf" value={extraNode.spec} onChange={(e) => setExtraNode({ ...extraNode, spec: e.target.value })} />
              </div>
              <div className="flex items-center gap-2">
                <span className="text-[10px] text-slate-400 w-16">{t('yeni sınıf')}</span>
                <input className={`${input} !w-32`} placeholder={t('ad')} value={newNode.name} onChange={(e) => setNewNode({ ...newNode, name: e.target.value.trim() })} />
                <input className={input} placeholder="MotorNode" value={newNode.cls} onChange={(e) => setNewNode({ ...newNode, cls: e.target.value.trim() })} />
              </div>
              <div className="text-[10px] text-slate-400">{t("Yeni sınıf: header modülünün yanına boş bir Node şablonu (messages, on_open, @on örneği) yazılır ve [nodes]'a eklenir; davranışı kodda doldurursun.")}</div>
            </div>
          )}

          {error && <div className="rounded border border-rose-300/60 bg-rose-50 dark:bg-rose-500/10 p-2 text-rose-700 dark:text-rose-300 font-mono text-[11px]">{error}</div>}
        </div>
        <div className="px-4 py-3 border-t border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2">
          <span className="text-[10px] text-slate-400">{t('Kaydederken istasyon koşudaki kontrolden geçer; sorun varsa dosya yazılmaz.')}</span>
          <button
            type="button"
            disabled={busy || (isNew && !name.trim())}
            onClick={done}
            className="px-3 py-1.5 rounded bg-sky-600 hover:bg-sky-500 disabled:opacity-40 text-white flex items-center gap-1"
          >
            <Plus className="w-3 h-3" /> {isNew ? t('Oluştur ve kontrol et') : t('Ekle ve kaydet')}
          </button>
        </div>
      </div>
    </div>
  );
};
