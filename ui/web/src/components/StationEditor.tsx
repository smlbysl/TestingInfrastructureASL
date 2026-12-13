// İstasyon dosyası düzenleyici (Bench sekmesi > "İstasyon dosyası").
// Sunucu: GET schema, GET stations/<ad>/file, POST stations/<ad>/validate|save, POST stations, POST default-station.
// Kaydetmeden önce koşunun yaptığı kontrol (Station.load + check) ayrı süreçte çalışır; dosyadaki yorumlar korunur.
import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  Check,
  Copy,
  FileCode,
  Lock,
  Plus,
  RefreshCw,
  Save,
  ShieldCheck,
  Star,
  Trash2,
  X,
  Zap,
} from 'lucide-react';
import * as L from '../live';
import { fill, useT } from '../i18n';

type Data = Record<string, any>;

interface Schema {
  links: string[];
  vias: Record<string, { keys: string[] | null; links: string[] | null; free?: boolean }>;
  httpcom_keys: string[];
  httpcom_configs: Record<string, { name: string; default: any }[]>;
  power_keys: string[];
  power_types: Record<string, { keys: string[]; outputs: number; transport: string | null; max_voltage: number | null; max_current: number | null }>;
  transports: Record<string, { keys: string[]; required: string[] }>;
  output_keys: string[];
  manual_keys: string[];
}

interface ProjectChannel {
  key: string;
  link: string;
  name: string;
}

interface SaveResult {
  saved: boolean;
  problems: string[];
  text: string;
  path: string;
  backup: string;
}

interface Props {
  live: boolean;
  stationName: string;
  stationNames: string[];
  defaultStation: string;
  defaults: Data; // [tool.asl] of pyproject.toml
  locked: boolean; // a run is going
  onSelectStation: (name: string) => void;
  onStationsChanged: () => Promise<void> | void;
  onApply: () => Promise<unknown> | void;
}

// ---------------------------------------------------------------- values

const SERIAL_LINKS = ['rs232', 'rs422', 'rs485'];
const NUMERIC = /^-?\d+(\.\d+)?$/;

/** Metin kutusundaki değer -> TOML değeri (sayı, true/false, metin). */
const parseValue = (s: string): any => {
  const v = s.trim();
  if (NUMERIC.test(v)) return v.includes('.') ? parseFloat(v) : parseInt(v, 10);
  if (v === 'true') return true;
  if (v === 'false') return false;
  return s;
};
const show = (v: any): string => (v === undefined || v === null ? '' : typeof v === 'object' ? JSON.stringify(v) : String(v));
const setKey = (obj: Data, key: string, text: string): Data => {
  const out = { ...obj };
  if (text.trim() === '') delete out[key];
  else out[key] = parseValue(text);
  return out;
};

/** Bir via'nın hat türüne göre gösterilecek ayarları. */
const lineKeys = (schema: Schema, via: string, link: string): string[] => {
  if (!schema.vias[via]) return []; // "modül:Sınıf": ayarları dosyadakiler + "+ ayar"
  if (via === 'httpcom') return SERIAL_LINKS.includes(link) ? ['com', 'baudrate', 'interface'] : link === 'ethernet' ? ['ip', 'port', 'local_port', 'interface'] : ['interface'];
  if (via === 'serial') return ['com', 'baudrate', 'parity', 'bytesize', 'stopbits', 'serial', 'index'];
  return schema.vias[via]?.keys?.filter((k) => k !== 'config') ?? [];
};

const CUSTOM = '__custom__';

/** "modül:Sınıf" değerini sorar (kütüphane dışı via / güç kaynağı). */
const askSpec = (question: string, current: string): string | null => {
  const v = window.prompt(question, current.includes(':') ? current : '')?.trim();
  return v && v.includes(':') ? v : null;
};

const viasFor = (schema: Schema, link: string) =>
  Object.entries(schema.vias)
    .filter(([, v]) => !v.links || v.links.includes(link))
    .map(([name]) => name);

// ---------------------------------------------------------------- small parts

const inputBase =
  'px-2 py-1 rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#0B0F17] text-xs font-mono text-slate-800 dark:text-slate-100 focus:outline-none focus:border-sky-500 disabled:opacity-60';
const inputCls = `${inputBase} w-full`;
const btnCls =
  'px-2.5 py-1 rounded text-[11px] font-medium flex items-center gap-1.5 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-50 disabled:cursor-not-allowed';

const Field: React.FC<{ label: string; value: any; placeholder?: string; disabled?: boolean; onChange: (text: string) => void; wide?: boolean }> = ({
  label,
  value,
  placeholder,
  disabled,
  onChange,
  wide,
}) => (
  <label className={`flex flex-col gap-0.5 ${wide ? 'col-span-2' : ''}`}>
    <span className="text-[10px] font-mono text-slate-400">{label}</span>
    <input className={inputCls} value={show(value)} placeholder={placeholder} disabled={disabled} onChange={(e) => onChange(e.target.value)} />
  </label>
);

const Card: React.FC<{ title: string; hint?: string; right?: React.ReactNode; children: React.ReactNode }> = ({ title, hint, right, children }) => (
  <section className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101622]">
    <header className="px-3 py-2 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2">
      <div>
        <h3 className="text-xs font-semibold text-slate-800 dark:text-slate-100">{title}</h3>
        {hint && <p className="text-[10px] text-slate-400 mt-0.5">{hint}</p>}
      </div>
      {right}
    </header>
    <div className="p-3">{children}</div>
  </section>
);

// ---------------------------------------------------------------- the editor

export const StationEditor: React.FC<Props> = ({
  live,
  stationName,
  stationNames,
  defaultStation,
  defaults,
  locked,
  onSelectStation,
  onStationsChanged,
  onApply,
}) => {
  const t = useT();
  const [schema, setSchema] = useState<Schema | null>(null);
  const [target, setTarget] = useState<'file' | 'local'>('file');
  const [data, setData] = useState<Data>({});
  const [orig, setOrig] = useState<string>('{}');
  const [path, setPath] = useState('');
  const [channels, setChannels] = useState<ProjectChannel[]>([]);
  const [problems, setProblems] = useState<string[] | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [canForce, setCanForce] = useState(false);
  const [creating, setCreating] = useState<{ name: string; from: string } | null>(null);
  const [openConfig, setOpenConfig] = useState<string | null>(null);

  const name = target === 'local' ? 'local' : stationName;
  const dirty = JSON.stringify(data) !== orig;
  const readOnly = locked || busy;

  const load = async () => {
    if (!live || !stationName) return;
    setBusy(true);
    setProblems(null);
    setPreview(null);
    setCanForce(false);
    try {
      if (!schema) setSchema(await L.api<Schema>('schema'));
      const file = await L.api<{ data: Data; path: string }>(`stations/${encodeURIComponent(name)}/file`);
      setData(file.data);
      setOrig(JSON.stringify(file.data));
      setPath(file.path);
      const check = await L.api<{ ok: boolean; problems: string[]; channels: ProjectChannel[] }>(
        `stations/${encodeURIComponent(stationName)}/validate`,
        {}
      );
      setChannels(check.channels);
      setProblems(check.problems);
      setMessage('');
    } catch (e) {
      setMessage((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [live, stationName, target]);

  const lines: Data = data.interfaces ?? {};
  const setLines = (next: Data) => setData((d) => ({ ...d, interfaces: next }));
  const setLine = (key: string, line: Data) => setLines({ ...lines, [key]: line });

  // project channels + lines of the file (a line without a channel is shown too)
  const rows = useMemo(() => {
    const known = new Map(channels.map((c) => [c.key, c]));
    const keys = [...channels.map((c) => c.key), ...Object.keys(lines).filter((k) => !known.has(k))];
    return keys.map((key) => ({ key, channel: known.get(key), line: lines[key] as Data | undefined }));
  }, [channels, lines]);

  const save = async (opts: { force?: boolean; dryRun?: boolean; apply?: boolean } = {}) => {
    setBusy(true);
    setMessage('');
    try {
      const r = await L.api<SaveResult>(`stations/${encodeURIComponent(name)}/save`, {
        data,
        station: stationName,
        force: !!opts.force,
        dry_run: !!opts.dryRun,
      });
      setProblems(r.problems);
      if (opts.dryRun) {
        setPreview(r.text);
        return;
      }
      if (!r.saved) {
        setCanForce(true);
        setMessage(t('Kaydedilmedi: kontrol sorun buldu (aşağıda).'));
        return;
      }
      setCanForce(false);
      setOrig(JSON.stringify(data));
      setMessage(fill(t('Kaydedildi: {p}'), { p: r.path }) + (r.backup ? ` · ${t('yedek')}: ${r.backup}` : ''));
      await onStationsChanged();
      if (opts.apply) await onApply();
    } catch (e) {
      setMessage((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const createStation = async () => {
    if (!creating) return;
    setBusy(true);
    try {
      await L.api(`stations`, { name: creating.name.trim(), copy_from: creating.from });
      await onStationsChanged();
      onSelectStation(creating.name.trim());
      setTarget('file');
      setCreating(null);
    } catch (e) {
      setMessage((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const makeDefault = async () => {
    setBusy(true);
    try {
      await L.api('default-station', { name: stationName });
      await onStationsChanged();
      setMessage(fill(t('Varsayılan istasyon: {s} (pyproject.toml [tool.asl] station)'), { s: stationName }));
    } catch (e) {
      setMessage((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (!live) {
    return (
      <div className="flex-1 p-6 text-xs text-slate-500 dark:text-slate-400">
        <div className="max-w-xl rounded-lg border border-dashed border-slate-300 dark:border-slate-700 p-4 space-y-2">
          <div className="flex items-center gap-2 text-slate-700 dark:text-slate-200 font-semibold">
            <FileCode className="w-4 h-4 text-sky-500" />
            {t('İstasyon dosyası düzenleyici')}
          </div>
          <p>{t('Bu bölüm canlı modda çalışır: proje kökünde asl-ui (ya da asl-ui.bat) ile açınca stations/<ad>.toml dosyalarını buradan düzenlersin.')}</p>
          <p className="font-mono text-[11px]">asl-ui --root &lt;proje&gt; --open</p>
        </div>
      </div>
    );
  }

  if (!schema) {
    return <div className="flex-1 p-6 text-xs text-slate-400">{message || t('Yükleniyor…')}</div>;
  }

  const power: Data | undefined = data.power;
  const powerType = power?.type ? schema.power_types[power.type] : undefined;
  const transport: string = power?.transport ?? powerType?.transport ?? 'tcp';
  const outputs = Math.max(
    Number(power?.outputs ?? powerType?.outputs ?? 1),
    ...Object.keys(power?.output ?? {}).map((n) => parseInt(n, 10)).filter((n) => !isNaN(n))
  );
  const knownPowerKeys = [
    ...(powerType?.transport || !powerType ? schema.transports[transport]?.keys ?? [] : []),
    ...(powerType?.keys ?? []),
    'off_time',
    'verify',
  ];
  const powerKeys = [
    ...knownPowerKeys,
    ...Object.keys(power ?? {}).filter((k) => !knownPowerKeys.includes(k) && !['type', 'transport', 'switch', 'output'].includes(k)),
  ];
  const httpcomUsed = Object.values(lines).some((l: any) => l?.via === 'httpcom') || !!data.httpcom;

  return (
    <div className="flex-1 min-h-0 flex flex-col overflow-hidden">
      {/* toolbar */}
      <div className="px-4 py-2 border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101622] flex flex-wrap items-center gap-2 text-xs shrink-0">
        <select
          className={`${inputBase} w-40`}
          value={stationName}
          disabled={busy}
          onChange={(e) => {
            if (dirty && !window.confirm(t('Kaydedilmemiş değişiklikler var. Yine de geçilsin mi?'))) return;
            onSelectStation(e.target.value);
          }}
        >
          {stationNames.map((n) => (
            <option key={n} value={n}>
              {n}
              {n === defaultStation ? ' ★' : ''}
            </option>
          ))}
        </select>
        <div className="flex rounded border border-slate-200 dark:border-slate-700 overflow-hidden">
          {(['file', 'local'] as const).map((k) => (
            <button
              key={k}
              type="button"
              disabled={busy}
              onClick={() => {
                if (dirty && !window.confirm(t('Kaydedilmemiş değişiklikler var. Yine de geçilsin mi?'))) return;
                setTarget(k);
              }}
              className={`px-2 py-1 font-mono text-[11px] ${target === k ? 'bg-sky-500/15 text-sky-600 dark:text-sky-400' : 'text-slate-500'}`}
              title={k === 'local' ? t('local.toml: bu bilgisayara özel değerler, her istasyonun üstüne yazılır, repoya girmez') : t('İstasyon dosyası (repoda)')}
            >
              {k === 'file' ? `${stationName}.toml` : 'local.toml'}
            </button>
          ))}
        </div>
        <button type="button" className={btnCls} disabled={readOnly} onClick={() => setCreating({ name: '', from: '' })}>
          <Plus className="w-3.5 h-3.5" />
          {t('Yeni')}
        </button>
        <button type="button" className={btnCls} disabled={readOnly} onClick={() => setCreating({ name: `${stationName}_copy`, from: stationName })}>
          <Copy className="w-3.5 h-3.5" />
          {t('Kopyala')}
        </button>
        <button type="button" className={btnCls} disabled={readOnly || stationName === defaultStation} onClick={makeDefault}>
          <Star className="w-3.5 h-3.5" />
          {stationName === defaultStation ? t('Varsayılan') : t('Varsayılan yap')}
        </button>
        <div className="flex-1" />
        {dirty && <span className="text-amber-500 font-mono text-[11px]">● {t('kaydedilmedi')}</span>}
        <button type="button" className={btnCls} disabled={busy} onClick={load}>
          <RefreshCw className="w-3.5 h-3.5" />
          {t('Yeniden oku')}
        </button>
        <button type="button" className={btnCls} disabled={busy} onClick={() => save({ dryRun: true })}>
          <ShieldCheck className="w-3.5 h-3.5" />
          {t('Doğrula ve önizle')}
        </button>
        <button type="button" className={`${btnCls} !border-sky-600 !bg-sky-600 !text-white hover:!bg-sky-500`} disabled={readOnly || !dirty} onClick={() => save()}>
          <Save className="w-3.5 h-3.5" />
          {t('Kaydet')}
        </button>
        <button type="button" className={btnCls} disabled={readOnly || target === 'local' && !stationName} onClick={() => (dirty ? save({ apply: true }) : onApply())} title={t('Kaydet, sonra asl-station apply (HttpCom INI/config, güç çıkışları)')}>
          <Zap className="w-3.5 h-3.5" />
          {dirty ? t('Kaydet + apply') : 'apply'}
        </button>
      </div>

      {locked && (
        <div className="mx-4 mt-3 px-3 py-2 rounded border border-amber-500/40 bg-amber-500/10 text-amber-600 dark:text-amber-400 text-xs flex items-center gap-2">
          <Lock className="w-3.5 h-3.5" />
          {t('Koşu sürüyor: istasyon dosyaları koşu bitene kadar kilitli (okuyabilirsin, kaydedemezsin).')}
        </div>
      )}

      {creating && (
        <div className="mx-4 mt-3 p-3 rounded border border-sky-500/40 bg-sky-500/5 text-xs flex flex-wrap items-end gap-2">
          <Field label={t('Yeni istasyon adı')} value={creating.name} onChange={(v) => setCreating({ ...creating, name: v })} placeholder="lab4" />
          <label className="flex flex-col gap-0.5">
            <span className="text-[10px] font-mono text-slate-400">{t('Kaynak')}</span>
            <select className={`${inputBase} w-40`} value={creating.from} onChange={(e) => setCreating({ ...creating, from: e.target.value })}>
              <option value="">{t('(boş)')}</option>
              {stationNames.map((n) => (
                <option key={n} value={n}>
                  {fill(t('{n} kopyası'), { n })}
                </option>
              ))}
            </select>
          </label>
          <button type="button" className={btnCls} disabled={busy || !creating.name.trim()} onClick={createStation}>
            <Check className="w-3.5 h-3.5" />
            {t('Oluştur')}
          </button>
          <button type="button" className={btnCls} onClick={() => setCreating(null)}>
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {message && <div className="mx-4 mt-3 text-[11px] font-mono text-slate-500 dark:text-slate-400 break-all">{message}</div>}

      <div className="flex-1 min-h-0 overflow-auto p-4 grid grid-cols-1 xl:grid-cols-[1fr_380px] gap-4">
        <div className="space-y-4 min-w-0">
          {/* project & bench */}
          <Card
            title={t('Proje ve Bench')}
            hint={target === 'local' ? t('Boş alan: istasyon dosyasındaki değer kalır.') : t('Boş alan: pyproject.toml [tool.asl] değeri kullanılır (gri yazı).')}
          >
            <div className="grid grid-cols-2 gap-2">
              {(['project', 'channels', 'bench', 'variant', 'signals'] as const).map((k) => (
                <Field
                  key={k}
                  label={k}
                  value={data[k]}
                  placeholder={show(defaults[k]) || (k === 'bench' ? 'modül:Sınıf' : '')}
                  disabled={readOnly}
                  onChange={(v) => setData(setKey(data, k, v))}
                />
              ))}
            </div>
            <p className="mt-2 text-[10px] text-slate-400">
              {t('DUT, node ve kurallar Bench sınıfının kodunda tanımlıdır; burada yalnızca hangi sınıfın kullanılacağı seçilir.')}
            </p>
          </Card>

          {/* interfaces */}
          <Card
            title={t('Arayüzler (kanal → via)')}
            hint={t('Her satır projenin bir mantıksal kanalı; via onu neyin taşıdığını söyler: sim, httpcom, serial (COM/Moxa), udp.')}
          >
            <div className="space-y-2">
              {rows.length === 0 && <p className="text-[11px] text-slate-400">{t('Projede kanal bulunamadı (project / channels ayarına bakın).')}</p>}
              {rows.map(({ key, channel, line }) => {
                const link = channel?.link ?? key.split('.')[0];
                if (!line) {
                  return (
                    <div key={key} className="flex items-center justify-between gap-2 px-2 py-1.5 rounded border border-dashed border-amber-500/50 text-xs">
                      <span className="font-mono">
                        {key} <span className="text-slate-400">{channel?.name}</span>
                      </span>
                      <span className="text-amber-500 text-[11px]">{target === 'local' ? t('local.toml değiştirmiyor') : t('istasyonda satırı yok')}</span>
                      <button type="button" className={btnCls} disabled={readOnly} onClick={() => setLine(key, target === 'local' ? {} : { via: 'sim' })}>
                        <Plus className="w-3 h-3" />
                        {t('Ekle')}
                      </button>
                    </div>
                  );
                }
                const via: string = line.via ?? '';
                const keys = via ? lineKeys(schema, via, link) : [];
                const extra = Object.keys(line).filter((k) => k !== 'via' && k !== 'config' && !keys.includes(k));
                const configFields = schema.httpcom_configs[link] ?? [];
                return (
                  <div key={key} className={`rounded border px-2 py-2 ${channel ? 'border-slate-200 dark:border-slate-800' : 'border-rose-500/50'}`}>
                    <div className="flex items-center gap-2 mb-1.5">
                      <span className="font-mono text-xs font-semibold text-slate-800 dark:text-slate-100">{key}</span>
                      <span className="text-[10px] text-slate-400">{channel?.name ?? t('projede böyle kanal yok')}</span>
                      <span className="text-[10px] font-mono px-1 rounded bg-slate-100 dark:bg-slate-800 text-slate-500">{link}</span>
                      <div className="flex-1" />
                      <select
                        className={`${inputBase} min-w-28 max-w-[22rem]`}
                        value={via}
                        disabled={readOnly}
                        onChange={(e) => {
                          let value = e.target.value;
                          if (value === CUSTOM) {
                            const spec = askSpec(t('Kütüphane dışı via: "modül:Sınıf" (Adapter sınıfı ya da @via kaydı)'), via);
                            if (!spec) return;
                            value = spec;
                          }
                          const next: Data = { via: value };
                          if (!value) delete next.via;
                          setLine(key, next);
                        }}
                      >
                        {target === 'local' && <option value="">{t('(değişmez)')}</option>}
                        {viasFor(schema, link).map((v) => (
                          <option key={v} value={v}>
                            {v}
                          </option>
                        ))}
                        {via && !viasFor(schema, link).includes(via) && <option value={via}>{via}</option>}
                        <option value={CUSTOM}>{t('modül:Sınıf…')}</option>
                      </select>
                      <button
                        type="button"
                        className="p-1 text-slate-400 hover:text-rose-500 disabled:opacity-40"
                        disabled={readOnly}
                        title={t('Satırı sil')}
                        onClick={() => {
                          const next = { ...lines };
                          delete next[key];
                          setLines(next);
                        }}
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                    <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
                      {[...keys, ...extra].map((k) => (
                        <Field key={k} label={k} value={line[k]} disabled={readOnly} onChange={(v) => setLine(key, setKey(line, k, v))} />
                      ))}
                      {(via === 'httpcom' || schema.vias[via]?.free || (!!via && !schema.vias[via])) && (
                        <button
                          type="button"
                          className="self-end text-[10px] text-sky-500 hover:underline text-left disabled:opacity-40"
                          disabled={readOnly}
                          onClick={() => {
                            const k = window.prompt(via === 'httpcom' ? t('INI ayarının adı (HttpCom satırı):') : t('Ayarın adı:'))?.trim();
                            if (!k || k in line) return;
                            const v = window.prompt(fill(t('{k} değeri:'), { k }));
                            if (v !== null && v.trim() !== '') setLine(key, { ...line, [k]: parseValue(v) });
                          }}
                        >
                          + {t('ayar')}
                        </button>
                      )}
                    </div>
                    {via === 'httpcom' && configFields.length > 0 && (
                      <div className="mt-2">
                        <button type="button" className="text-[10px] text-sky-500 hover:underline" onClick={() => setOpenConfig(openConfig === key ? null : key)}>
                          {openConfig === key ? '▾' : '▸'} config ({Object.keys(line.config ?? {}).length}) — {t('HttpCom arayüz config’i')}
                        </button>
                        {openConfig === key && (
                          <div className="grid grid-cols-2 md:grid-cols-4 gap-2 mt-1.5">
                            {configFields.map((f) => (
                              <Field
                                key={f.name}
                                label={f.name}
                                value={line.config?.[f.name]}
                                placeholder={show(f.default)}
                                disabled={readOnly}
                                onChange={(v) => {
                                  const config = setKey(line.config ?? {}, f.name, v);
                                  const next: Data = { ...line, config };
                                  if (!Object.keys(config).length) delete next.config;
                                  setLine(key, next);
                                }}
                              />
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </Card>

          {/* httpcom */}
          {httpcomUsed && (
            <Card title="HttpCom" hint={t('Servisin adresi, INI dosyası ve başlatma komutları (asl-station apply kullanır).')}>
              <div className="grid grid-cols-2 gap-2">
                {schema.httpcom_keys.map((k) => (
                  <Field
                    key={k}
                    label={k}
                    value={data.httpcom?.[k]}
                    disabled={readOnly}
                    onChange={(v) => {
                      const next = setKey(data.httpcom ?? {}, k, v);
                      const d: Data = { ...data, httpcom: next };
                      if (!Object.keys(next).length) delete d.httpcom;
                      setData(d);
                    }}
                  />
                ))}
              </div>
            </Card>
          )}

          {/* power */}
          <Card
            title={t('Güç kaynağı')}
            hint={t('bench.power: DUT beslemesi. Çıkış değerleri Bench açılırken yazılır.')}
            right={
              <label className="flex items-center gap-1.5 text-[11px] text-slate-500">
                <input
                  type="checkbox"
                  checked={!!power}
                  disabled={readOnly}
                  onChange={(e) => {
                    const d = { ...data };
                    if (e.target.checked) d.power = { type: Object.keys(schema.power_types)[0] ?? 'sim' };
                    else delete d.power;
                    setData(d);
                  }}
                />
                [power]
              </label>
            }
          >
            {!power ? (
              <p className="text-[11px] text-slate-400">{t('Güç kaynağı yok (manuel güç: operatör açar/kapatır).')}</p>
            ) : (
              <div className="space-y-3">
                <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
                  <label className="flex flex-col gap-0.5">
                    <span className="text-[10px] font-mono text-slate-400">type</span>
                    <select
                      className={inputCls}
                      value={power.type ?? ''}
                      disabled={readOnly}
                      onChange={(e) => {
                        let value = e.target.value;
                        if (value === CUSTOM) {
                          const spec = askSpec(t('Kütüphane dışı güç kaynağı: "modül:Sınıf" (Psu alt sınıfı)'), power.type ?? '');
                          if (!spec) return;
                          value = spec;
                        }
                        setData({ ...data, power: { ...power, type: value } });
                      }}
                    >
                      {Object.keys(schema.power_types).map((p) => (
                        <option key={p} value={p}>
                          {p}
                        </option>
                      ))}
                      {power.type && !schema.power_types[power.type] && <option value={power.type}>{power.type}</option>}
                      <option value={CUSTOM}>{t('modül:Sınıf…')}</option>
                    </select>
                  </label>
                  {(powerType?.transport || !powerType) && (
                    <label className="flex flex-col gap-0.5">
                      <span className="text-[10px] font-mono text-slate-400">transport</span>
                      <select
                        className={inputCls}
                        value={power.transport ?? ''}
                        disabled={readOnly}
                        onChange={(e) => setData({ ...data, power: setKey(power, 'transport', e.target.value) })}
                      >
                        <option value="">{powerType?.transport ? fill(t('(varsayılan: {d})'), { d: powerType.transport }) : t('(sınıfın varsayılanı)')}</option>
                        {Object.keys(schema.transports).map((x) => (
                          <option key={x} value={x}>
                            {x}
                          </option>
                        ))}
                      </select>
                    </label>
                  )}
                  {powerKeys.map((k) => (
                    <Field
                      key={k}
                      label={k + (schema.transports[transport]?.required.includes(k) && (powerType?.transport || !powerType) ? ' *' : '')}
                      value={power[k]}
                      disabled={readOnly}
                      onChange={(v) => setData({ ...data, power: setKey(power, k, v) })}
                    />
                  ))}
                  <Field
                    label="switch"
                    value={Array.isArray(power.switch) ? power.switch.join(', ') : power.switch}
                    placeholder={t('hepsi')}
                    disabled={readOnly}
                    onChange={(v) => {
                      const nums = v
                        .split(/[,\s]+/)
                        .filter(Boolean)
                        .map((x) => parseInt(x, 10))
                        .filter((x) => !isNaN(x));
                      const p = { ...power };
                      if (nums.length) p.switch = nums;
                      else delete p.switch;
                      setData({ ...data, power: p });
                    }}
                  />
                  {!powerType && (
                    <button
                      type="button"
                      className="self-end text-[10px] text-sky-500 hover:underline text-left disabled:opacity-40"
                      disabled={readOnly}
                      onClick={() => {
                        const k = window.prompt(t('Ayarın adı:'))?.trim();
                        if (!k || k in power) return;
                        const v = window.prompt(fill(t('{k} değeri:'), { k }));
                        if (v !== null && v.trim() !== '') setData({ ...data, power: { ...power, [k]: parseValue(v) } });
                      }}
                    >
                      + {t('ayar')}
                    </button>
                  )}
                </div>
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-[10px] font-mono text-slate-400 text-left">
                      <th className="py-1">{t('Çıkış')}</th>
                      {schema.output_keys.map((k) => (
                        <th key={k}>
                          {k}
                          {k === 'voltage' && powerType?.max_voltage ? ` ≤${powerType.max_voltage}` : ''}
                          {k === 'current' && powerType?.max_current ? ` ≤${powerType.max_current}` : ''}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {Array.from({ length: Math.max(1, Math.min(outputs, 8)) }, (_, i) => String(i + 1)).map((n) => {
                      const out: Data = power.output?.[n] ?? {};
                      return (
                        <tr key={n}>
                          <td className="py-1 font-mono text-slate-500">{n}</td>
                          {schema.output_keys.map((k) => (
                            <td key={k} className="pr-2 py-1">
                              <input
                                className={inputCls}
                                value={show(out[k])}
                                disabled={readOnly}
                                onChange={(e) => {
                                  const o = setKey(out, k, e.target.value);
                                  const output = { ...(power.output ?? {}), [n]: o };
                                  if (!Object.keys(o).length) delete output[n];
                                  const p: Data = { ...power, output };
                                  if (!Object.keys(output).length) delete p.output;
                                  setData({ ...data, power: p });
                                }}
                              />
                            </td>
                          ))}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          {/* manual */}
          <Card title={t('Operatör (manual)')} hint={t('Güç kaynağı yoksa açma/kapama operatöre sorulur: ask / confirm fonksiyonları ya da auto.')}>
            <div className="grid grid-cols-2 md:grid-cols-3 gap-2 items-end">
              <Field label="ask" value={data.manual?.ask} placeholder="modül:fonksiyon" disabled={readOnly} onChange={(v) => setManual(setKey(data.manual ?? {}, 'ask', v))} />
              <Field label="confirm" value={data.manual?.confirm} placeholder="modül:fonksiyon" disabled={readOnly} onChange={(v) => setManual(setKey(data.manual ?? {}, 'confirm', v))} />
              <label className="flex items-center gap-1.5 text-[11px] text-slate-500 pb-1">
                <input
                  type="checkbox"
                  checked={!!data.manual?.auto}
                  disabled={readOnly}
                  onChange={(e) => setManual(e.target.checked ? { ...(data.manual ?? {}), auto: true } : setKey(data.manual ?? {}, 'auto', ''))}
                />
                auto ({t('sormadan geç')})
              </label>
            </div>
          </Card>
        </div>

        {/* right: check and preview */}
        <div className="space-y-4 min-w-0">
          <Card title={t('Kontrol')} hint={t('Koşunun yaptığı kontrolün aynısı (proje kanalları, via ayarları, güç).')}>
            {problems === null ? (
              <p className="text-[11px] text-slate-400">…</p>
            ) : problems.length === 0 ? (
              <p className="text-[11px] text-emerald-600 dark:text-emerald-400 flex items-center gap-1.5">
                <Check className="w-3.5 h-3.5" />
                {t('Sorun yok')}
              </p>
            ) : (
              <ul className="space-y-1">
                {problems.map((p, i) => (
                  <li key={i} className="text-[11px] font-mono text-rose-500 flex gap-1.5">
                    <AlertTriangle className="w-3 h-3 shrink-0 mt-0.5" />
                    <span className="break-all">{p}</span>
                  </li>
                ))}
              </ul>
            )}
            {canForce && problems && problems.length > 0 && (
              <button type="button" className={`${btnCls} mt-2 !border-rose-500/60 !text-rose-500`} disabled={readOnly} onClick={() => save({ force: true })}>
                <Save className="w-3.5 h-3.5" />
                {t('Yine de kaydet')}
              </button>
            )}
          </Card>
          <Card title={t('Dosya')} hint={path}>
            {preview === null ? (
              <p className="text-[11px] text-slate-400">{t('“Doğrula ve önizle” kaydedilecek metni gösterir (yorumlar korunur).')}</p>
            ) : (
              <pre className="text-[10.5px] leading-snug font-mono text-slate-700 dark:text-slate-300 whitespace-pre overflow-auto max-h-[60vh]">{preview}</pre>
            )}
          </Card>
        </div>
      </div>
    </div>
  );

  function setManual(next: Data) {
    const d: Data = { ...data, manual: next };
    if (!Object.keys(next).length) delete d.manual;
    setData(d);
  }
};

export default StationEditor;
