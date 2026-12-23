// İstasyon dosyası düzenleyici (Bench sekmesi > "İstasyon dosyası").
// Sunucu: GET schema, GET stations/<ad>/file, POST stations/<ad>/validate|save, POST stations, POST default-station.
// Kaydetmeden önce koşunun yaptığı kontrol (Station.load + check) ayrı süreçte çalışır; dosyadaki yorumlar korunur.
import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronRight,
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
import { copyText, MenuItem, useContextMenu } from './ContextMenu';
import { NewAdapterDialog } from './NewAdapterDialog';
import { BenchPartsDialog, PartsMode } from './BenchParts';

type Data = Record<string, any>;

interface Setting {
  name: string;
  default: any;
}

interface ViaInfo {
  class: string;
  line_keys: string[];
  required: string[];
  section: Setting[];
  paths: string[];
  /** Adaptörün isteğe bağlı config_keys'i: {protocol ya da "*": [anahtarlar]}; config = {...} için önerilen alanlar. */
  config_keys?: Record<string, string[]>;
  error?: string;
}

interface Schema {
  vias: Record<string, ViaInfo>;
  protocols: string[];
  power_keys: string[];
  power_types: Record<string, { keys: string[]; outputs: number; transport: string | null; max_voltage: number | null; max_current: number | null }>;
  transports: Record<string, { keys: string[]; required: string[] }>;
  output_keys: string[];
}

interface ProjectChannel {
  name: string;
  attr: string;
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
  variant?: string; // the variant line of the file, as the Variant field shows it
  variantChannels?: string[]; // channels its messages are on
  /** Bench görünümünün Ekle menüsünden: bu parçanın penceresini aç (n her istekte artar). */
  action?: { kind: PartsMode; n: number } | null;
}

// ---------------------------------------------------------------- values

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

const CUSTOM = '__custom__';

/** "modül:Sınıf" değerini sorar (kütüphane dışı via / güç kaynağı). */
const askSpec = (question: string, current: string): string | null => {
  const v = window.prompt(question, current.includes(':') ? current : '')?.trim();
  return v && v.includes(':') ? v : null;
};

const SECTIONS = ['interfaces', 'power', 'nodes', 'dut'];

/** Bir satırın gösterilecek ayarları: via'nın line_keys'i (config ayrı), bilinmeyen via'da dosyadakiler. */
const lineKeys = (vias: Record<string, ViaInfo>, via: string): string[] => (vias[via]?.line_keys ?? []).filter((k) => k !== 'config');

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

/** Bölüm kartı: başlığa tıklayınca açılır / kapanır; başlıkta sağ tık `menu` (ör. ekleme) açar. */
const Card: React.FC<{
  title: string;
  hint?: string;
  right?: React.ReactNode;
  count?: number;
  onMenu?: (e: React.MouseEvent) => void;
  children: React.ReactNode;
}> = ({ title, hint, right, count, onMenu, children }) => {
  const [open, setOpen] = useState(true);
  return (
    <section className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101622]" onContextMenu={onMenu}>
      <header className={`px-3 py-2 ${open ? 'border-b border-slate-200 dark:border-slate-800' : ''} flex items-center justify-between gap-2`}>
        <button type="button" onClick={() => setOpen((o) => !o)} className="flex items-start gap-1.5 text-left min-w-0">
          {open ? <ChevronDown className="w-3.5 h-3.5 mt-px text-slate-400 shrink-0" /> : <ChevronRight className="w-3.5 h-3.5 mt-px text-slate-400 shrink-0" />}
          <span className="min-w-0">
            <h3 className="text-xs font-semibold text-slate-800 dark:text-slate-100">
              {title}
              {count !== undefined && <span className="ml-1.5 font-mono font-normal text-slate-400">({count})</span>}
            </h3>
            {hint && open && <p className="text-[10px] text-slate-400 mt-0.5">{hint}</p>}
          </span>
        </button>
        {open && right}
      </header>
      {open && <div className="p-3">{children}</div>}
    </section>
  );
};

const AddSetting: React.FC<{ disabled?: boolean; onAdd: (key: string, value: any) => void }> = ({ disabled, onAdd }) => {
  const t = useT();
  return (
    <button
      type="button"
      className="self-end text-[10px] text-sky-500 hover:underline text-left disabled:opacity-40"
      disabled={disabled}
      onClick={() => {
        const k = window.prompt(t('Ayarın adı:'))?.trim();
        if (!k) return;
        const v = window.prompt(fill(t('{k} değeri:'), { k }));
        if (v !== null && v.trim() !== '') onAdd(k, parseValue(v));
      }}
    >
      + {t('ayar')}
    </button>
  );
};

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
  variant,
  variantChannels,
  action,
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

  const name = stationName;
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

  // the Variant field wrote its line into the file: taken over here, or saving would put the old one back
  useEffect(() => {
    if (!variant || variant === '—' || !path) return;
    setData((d) => ({ ...d, variant }));
    setOrig((o) => JSON.stringify({ ...JSON.parse(o), variant }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [variant]);

  const lines: Data = data.interfaces ?? {};
  const setLines = (next: Data) => setData((d) => ({ ...d, interfaces: next }));
  const [ctxMenu, openCtx] = useContextMenu();
  // [<via>] class = "modül:Sınıf": o sınıfın satır ayarları, bölüm ayarları ve config_keys'i (ayrı süreçte okunur)
  const [described, setDescribed] = useState<Record<string, ViaInfo>>({});
  const sectionClasses = Object.keys(data)
    .map((k) => (data[k] && typeof data[k] === 'object' && typeof data[k].class === 'string' ? (data[k].class as string).trim() : ''))
    .filter((c) => /^[\w.]+:[\w.]+$/.test(c));
  const describeKey = sectionClasses.filter((c) => !(c in described)).sort().join('|');
  useEffect(() => {
    if (!live || !describeKey) return;
    L.api<Record<string, ViaInfo>>('via/describe', { classes: describeKey.split('|') })
      .then((r) => setDescribed((d) => ({ ...d, ...r })))
      .catch(() => undefined);
  }, [describeKey]);
  const refreshDescribed = () => setDescribed({});
  const [newAdapter, setNewAdapter] = useState(false);
  const setLine = (key: string, line: Data) => setLines({ ...lines, [key]: line });

  // project channels + lines of the file (a line without a channel is shown too)
  const rows = useMemo(() => {
    const known = new Map(channels.map((c) => [c.name, c]));
    const keys = [...channels.map((c) => c.name), ...Object.keys(lines).filter((k) => !known.has(k))];
    return keys.map((key) => ({ key, channel: known.get(key), line: lines[key] as Data | undefined }));
  }, [channels, lines]);

  const save = async (opts: { force?: boolean; dryRun?: boolean; apply?: boolean } = {}, override?: Data) => {
    const body = override ?? data;
    setBusy(true);
    setMessage('');
    try {
      const r = await L.api<SaveResult>(`stations/${encodeURIComponent(name)}/save`, {
        data: body,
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
      setOrig(JSON.stringify(body));
      setMessage(fill(t('Kaydedildi: {p}'), { p: r.path }) + (r.backup ? ` · ${t('yedek')}: ${r.backup}` : ''));
      await onStationsChanged();
      if (opts.apply) await onApply();
    } catch (e) {
      setMessage((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  // Bench parçaları penceresi: yeni istasyon sihirbazı ya da açık istasyona tek parça (adaptör, DUT, güç, node)
  const [parts, setParts] = useState<PartsMode | null>(null);
  // the file must be read first: the window starts from the station's data
  const [pendingParts, setPendingParts] = useState<PartsMode | null>(null);
  useEffect(() => {
    if (action && live) setPendingParts(action.kind);
  }, [action?.n]);
  useEffect(() => {
    if (pendingParts && path && !busy && schema) {
      setParts(pendingParts);
      setPendingParts(null);
    }
  }, [pendingParts, path, busy, schema]);
  const partsDone = async (next: Data, create?: { name: string; copyFrom: string }) => {
    if (!create) {
      // tek parça: editöre alınır ve her zamanki kontrolle kaydedilir; sorun varsa kaydedilmez, liste görünür
      setData(next);
      setParts(null);
      await save({}, next);
      return;
    }
    await L.api(`stations`, { name: create.name, copy_from: create.copyFrom });
    const r = await L.api<SaveResult>(`stations/${encodeURIComponent(create.name)}/save`, { data: next, force: false, dry_run: false });
    await onStationsChanged();
    setParts(null);
    setTarget('file');
    onSelectStation(create.name);
    if (!r.saved) setMessage(fill(t('{n} oluşturuldu ama parçalar kaydedilmedi: kontrol sorun buldu ({p})'), { n: create.name, p: r.problems.join('; ') }));
    else setMessage(fill(t('Kaydedildi: {p}'), { p: r.path }));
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
  const nodes: Data = data.nodes ?? {};
  const usedVias = Array.from(
    new Set([
      ...Object.values(lines).map((l: any) => String(l?.via ?? '')).filter(Boolean),
      ...Object.keys(data).filter((k) => !SECTIONS.includes(k) && typeof data[k] === 'object'),
    ])
  );
  const vias: Record<string, ViaInfo> = { ...schema.vias };
  usedVias.forEach((v) => {
    const c = typeof data[v]?.class === 'string' ? data[v].class.trim() : '';
    if (c && described[c] && !described[c].error) vias[v] = described[c];
  });
  const viaNames = Array.from(new Set([...Object.keys(schema.vias), ...usedVias]));
  const tomlLine = (key: string, line: Data) =>
    `"${key}" = { ${Object.entries(line).map(([k, v]) => `${k} = ${JSON.stringify(v)}`).join(', ')} }`;
  const lineMenu = (key: string, line: Data | undefined): MenuItem[] => {
    if (!line)
      return viaNames.map((v) => ({
        label: fill(t('{v} ile ekle'), { v }),
        disabled: readOnly,
        onClick: () => setLine(key, { via: v, protocol: key.split('.')[0] }),
      }));
    const empty = rows.filter((r) => !r.line).map((r) => r.key);
    return [
      ...viaNames
        .filter((v) => v !== line.via)
        .map((v) => ({
          label: fill(t('via → {v}'), { v }),
          disabled: readOnly,
          onClick: () => setLine(key, { via: v, ...(line.protocol ? { protocol: line.protocol } : {}) }),
        })),
      'sep' as const,
      ...empty.map((k) => ({
        label: fill(t('Ayarları {k} satırına kopyala'), { k }),
        disabled: readOnly,
        onClick: () => setLine(k, { ...JSON.parse(JSON.stringify(line)), ...(line.protocol ? { protocol: k.split('.')[0] } : {}) }),
      })),
      { label: t('TOML satırını kopyala'), onClick: () => copyText(tomlLine(key, line)) },
      'sep' as const,
      {
        label: t('Satırı sil'),
        danger: true,
        disabled: readOnly,
        onClick: () => {
          const next = { ...lines };
          delete next[key];
          setLines(next);
        },
      },
    ];
  };

  return (
    <div className="flex-1 min-h-0 flex flex-col overflow-hidden">
      {ctxMenu}
      {parts && schema && (
        <BenchPartsDialog
          mode={parts}
          schema={schema}
          channels={channels}
          stationNames={stationNames}
          base={data}
          onClose={() => setParts(null)}
          onDone={partsDone}
        />
      )}
      {newAdapter && (
        <NewAdapterDialog
          channels={rows.map((r) => r.key)}
          onClose={() => setNewAdapter(false)}
          onCreated={(r, chosen) => {
            setNewAdapter(false);
            setData((d) => {
              const ifaces: Data = { ...(d.interfaces ?? {}) };
              chosen.forEach((k) => {
                ifaces[k] = { via: r.via };
              });
              return { ...d, interfaces: ifaces, [r.via]: { ...(d[r.via] ?? {}), class: r.spec } };
            });
            setMessage(fill(t('{f} yazıldı ve [{v}] class = "{c}" eklendi. Kodu dosyada doldurup istasyonu kaydedin.'), { f: r.file, v: r.via, c: r.spec }));
          }}
        />
      )}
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
        <button type="button" className={btnCls} disabled={readOnly || !schema} onClick={() => setParts('new')} title={t('Yeni Bench: kanallar ve via, adaptör, güç kaynağı, DUT, node seçerek')}>
          <Plus className="w-3.5 h-3.5" />
          {t('Yeni')}
        </button>
        <button
          type="button"
          className={btnCls}
          disabled={readOnly || !schema}
          onClick={(e) =>
            openCtx(
              e,
              [
                { label: t('Adaptör / kanal bağlantısı'), hint: '[interfaces]', onClick: () => setParts('adapter') },
                { label: t('DUT'), hint: '[dut]', onClick: () => setParts('dut') },
                { label: t('Güç kaynağı'), hint: '[power]', onClick: () => setParts('power') },
                { label: t('Node'), hint: '[nodes]', onClick: () => setParts('node') },
              ],
              t('Ekle')
            )
          }
        >
          <Plus className="w-3.5 h-3.5" />
          {t('Ekle')} ▾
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
          {/* interfaces */}
          <Card
            count={rows.filter((r) => r.line).length}
            onMenu={readOnly || !schema ? undefined : (e) => openCtx(e, [{ label: t('Adaptör / kanal bağlantısı ekle'), hint: '[interfaces]', onClick: () => setParts('adapter') }], t('Arayüzler'))}
            title={t('Arayüzler (kanal → via)')}
            hint={t('Her satır projenin bir kanalı; via onu neyin taşıdığını söyler: sim, udp, serial, httpcom ya da kendi adaptörün ([<via>] class).')}
          >
            <div className="space-y-2">
              {rows.length === 0 && <p className="text-[11px] text-slate-400">{t('Projede kanal bulunamadı (pyproject.toml [tool.asl] channels ayarına bakın).')}</p>}
              {rows.map(({ key, channel, line }) => {
                if (!line) {
                  const unused = !!variantChannels && !variantChannels.includes(key);
                  return (
                    <div key={key} onContextMenu={(e) => openCtx(e, lineMenu(key, undefined), key)} className={`flex items-center justify-between gap-2 px-2 py-1.5 rounded border border-dashed text-xs ${unused ? 'border-slate-300 dark:border-slate-700' : 'border-amber-500/50'}`}>
                      <span className="font-mono">
                        {key} <span className="text-slate-400">{channel?.attr}</span>
                      </span>
                      <span className={`text-[11px] ${unused ? 'text-slate-400' : 'text-amber-500'}`}>{unused ? t('bu variant kullanmıyor') : t('istasyonda satırı yok')}</span>
                      <button type="button" className={btnCls} disabled={readOnly} onClick={() => setLine(key, { via: 'sim', protocol: key.split('.')[0] })}>
                        <Plus className="w-3 h-3" />
                        {t('Ekle')}
                      </button>
                    </div>
                  );
                }
                const via: string = line.via ?? '';
                const keys = lineKeys(vias, via);
                const extra = Object.keys(line).filter((k) => k !== 'via' && k !== 'config' && !keys.includes(k));
                const required = vias[via]?.required ?? [];
                const cfgKeys = vias[via]?.config_keys ?? {};
                const suggested = Array.from(new Set([...(cfgKeys[String(line.protocol ?? '')] ?? []), ...(cfgKeys['*'] ?? [])]));
                const hasConfig = (vias[via]?.line_keys ?? []).includes('config') || line.config !== undefined || suggested.length > 0;
                const config: Data = line.config ?? {};
                return (
                  <div key={key} onContextMenu={(e) => openCtx(e, lineMenu(key, line), `${key} · ${via}`)} className={`rounded border px-2 py-2 ${channel ? 'border-slate-200 dark:border-slate-800' : 'border-rose-500/50'}`}>
                    <div className="flex items-center gap-2 mb-1.5">
                      <span className="font-mono text-xs font-semibold text-slate-800 dark:text-slate-100">{key}</span>
                      <span className="text-[10px] text-slate-400">{channel ? channel.attr : t('projede böyle kanal yok')}</span>
                      <div className="flex-1" />
                      <select
                        className={`${inputBase} min-w-28 max-w-[22rem]`}
                        value={via}
                        disabled={readOnly}
                        onChange={(e) => {
                          let value = e.target.value;
                          if (value === CUSTOM) {
                            const v = window.prompt(t('Yeni via adı (adaptörü [<ad>] bölümünde class = "modül:ad" ile verilir):'))?.trim();
                            if (!v) return;
                            value = v;
                          }
                          setLine(key, { via: value, ...(line.protocol ? { protocol: line.protocol } : {}) });
                        }}
                      >
                        {viaNames.map((v) => (
                          <option key={v} value={v}>
                            {v}
                          </option>
                        ))}
                        {via && !viaNames.includes(via) && <option value={via}>{via}</option>}
                        <option value={CUSTOM}>{t('yeni via…')}</option>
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
                      {[...keys, ...extra].map((k) =>
                        k === 'protocol' ? (
                          <label key={k} className="flex flex-col gap-0.5">
                            <span className="text-[10px] font-mono text-slate-400">protocol</span>
                            <select className={inputCls} value={line.protocol ?? ''} disabled={readOnly} onChange={(e) => setLine(key, setKey(line, 'protocol', e.target.value))}>
                              <option value="">—</option>
                              {[...schema.protocols, ...(line.protocol && !schema.protocols.includes(line.protocol) ? [line.protocol] : [])].map((x) => (
                                <option key={x} value={x}>
                                  {x}
                                </option>
                              ))}
                            </select>
                          </label>
                        ) : (
                          <Field key={k} label={k + (required.includes(k) ? ' *' : '')} value={line[k]} disabled={readOnly} onChange={(v) => setLine(key, setKey(line, k, v))} />
                        )
                      )}
                      {(!vias[via] || extra.length > 0) && (
                        <AddSetting disabled={readOnly} onAdd={(k, v) => !(k in line) && setLine(key, { ...line, [k]: v })} />
                      )}
                    </div>
                    {hasConfig && (
                      <div className="mt-2 pl-2 border-l-2 border-sky-500/30">
                        <div className="text-[10px] font-mono text-slate-400 mb-1">config ({t('arayüz config’i, adaptör açılırken yazılır')})</div>
                        <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
                          {Object.keys(config).map((k) => (
                            <Field
                              key={k}
                              label={k}
                              value={config[k]}
                              disabled={readOnly}
                              onChange={(v) => {
                                const c = setKey(config, k, v);
                                const next: Data = { ...line, config: c };
                                if (!Object.keys(c).length) delete next.config;
                                setLine(key, next);
                              }}
                            />
                          ))}
                          <AddSetting disabled={readOnly} onAdd={(k, v) => !(k in config) && setLine(key, { ...line, config: { ...config, [k]: v } })} />
                        </div>
                        {suggested.some((k) => !(k in config)) && (
                          <div className="mt-1.5 flex flex-wrap items-center gap-1 text-[10px]">
                            <span className="text-slate-400">{t('adaptörün config alanları:')}</span>
                            {suggested
                              .filter((k) => !(k in config))
                              .map((k) => (
                                <button
                                  key={k}
                                  type="button"
                                  disabled={readOnly}
                                  className="px-1.5 py-0.5 rounded border border-dashed border-sky-500/40 font-mono text-sky-600 dark:text-sky-400 disabled:opacity-40"
                                  onClick={() => {
                                    const v = window.prompt(fill(t('{k} değeri:'), { k }));
                                    if (v !== null && v.trim() !== '') setLine(key, { ...line, config: { ...config, [k]: parseValue(v) } });
                                  }}
                                >
                                  + {k}
                                </button>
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

          {/* via sections */}
          <Card
            right={
              <div className="flex items-center gap-1">
                <button type="button" className={btnCls} disabled={!sectionClasses.length} onClick={refreshDescribed} title={t('Adaptör sınıflarını yeniden oku (dosyayı değiştirdikten sonra)')}>
                  {t('Yeniden oku')}
                </button>
                <button type="button" className={btnCls} disabled={readOnly} onClick={() => setNewAdapter(true)}>
                  <Plus className="w-3 h-3" />
                  {t('Yeni adaptör')}
                </button>
              </div>
            }
            onMenu={readOnly ? undefined : (e) => openCtx(e, [{ label: t('Yeni adaptör…'), hint: 'adapters/<ad>.py', onClick: () => setNewAdapter(true) }, { label: t('Adaptör / kanal bağlantısı ekle'), hint: '[interfaces]', disabled: !schema, onClick: () => setParts('adapter') }], t('Adaptörler'))}
            title={t('Adaptörler (via bölümleri)')} hint={t('[<via>]: o via\'nın adaptörünün ayarları; class = "modül:ad" kendi adaptörünü verir. Boş alan: varsayılan (gri).')}>
            <div className="space-y-3">
              {usedVias.length === 0 && <p className="text-[11px] text-slate-400">—</p>}
              {usedVias.map((v) => {
                const section: Data = data[v] ?? {};
                const known = vias[v];
                const settings: Setting[] = known?.section ?? [];
                const names = settings.map((s) => s.name);
                const extra = Object.keys(section).filter((k) => k !== 'class' && !names.includes(k));
                const update = (next: Data) => {
                  const d: Data = { ...data, [v]: next };
                  if (!Object.keys(next).length) delete d[v];
                  setData(d);
                };
                return (
                  <div key={v} className="rounded border border-slate-200 dark:border-slate-800 px-2 py-2">
                    <div className="flex items-center gap-2 mb-1.5">
                      <span className="font-mono text-xs font-semibold">[{v}]</span>
                      <span className="text-[10px] text-slate-400">
                        {fill(t('{n} kanal'), { n: Object.values(lines).filter((l: any) => l?.via === v).length })}
                        {known ? ` · ${known.class}` : ''}
                      </span>
                      {(() => {
                        const c = typeof section.class === 'string' ? section.class.trim() : '';
                        const err = c && described[c]?.error;
                        return err ? (
                          <span className="text-[10px] text-rose-500 truncate" title={err}>
                            {err}
                          </span>
                        ) : null;
                      })()}
                    </div>
                    <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
                      <Field label={`class${known ? '' : ' *'}`} value={section.class} placeholder={known?.class ?? 'modül:ad'} disabled={readOnly} wide onChange={(x) => update(setKey(section, 'class', x))} />
                      {settings.map((s) => (
                        <Field
                          key={s.name}
                          label={s.name + (known?.paths.includes(s.name) ? ` (${t('yol')})` : '')}
                          value={section[s.name]}
                          placeholder={show(s.default)}
                          disabled={readOnly}
                          onChange={(x) => update(setKey(section, s.name, x))}
                        />
                      ))}
                      {extra.map((k) => (
                        <Field key={k} label={k} value={section[k]} disabled={readOnly} onChange={(x) => update(setKey(section, k, x))} />
                      ))}
                      <AddSetting disabled={readOnly} onAdd={(k, x) => !(k in section) && update({ ...section, [k]: x })} />
                    </div>
                  </div>
                );
              })}
            </div>
          </Card>

          {/* power */}
          <Card
            onMenu={readOnly || !schema ? undefined : (e) => openCtx(e, [{ label: power ? t('Güç kaynağını değiştir…') : t('Güç kaynağı ekle…'), hint: '[power]', onClick: () => setParts('power') }], t('Güç kaynağı'))}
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

          {/* nodes */}
          <Card
            count={Object.keys(nodes).length}
            onMenu={readOnly || !schema ? undefined : (e) => openCtx(e, [{ label: t('Node ekle…'), hint: '[nodes]', onClick: () => setParts('node') }], t("Node'lar"))}
            title={t('Node\'lar (simüle birimler)')}
            hint={t('[nodes] ad = "modül:Sınıf". Gerçek masada node olmaz (gerçek birimler cevap verir). Satırı silmek node\'u kapatır.')}
            right={
              <button
                type="button"
                className={btnCls}
                disabled={readOnly}
                onClick={() => {
                  const n = window.prompt(t('Node adı:'))?.trim();
                  if (!n || n in nodes) return;
                  const cls = window.prompt(t('Sınıf ("modül:Sınıf"):'))?.trim();
                  if (cls && cls.includes(':')) setData({ ...data, nodes: { ...nodes, [n]: cls } });
                }}
              >
                <Plus className="w-3 h-3" />
                {t('Node ekle')}
              </button>
            }
          >
            {Object.keys(nodes).length === 0 ? (
              <p className="text-[11px] text-slate-400">{t('Node yok.')}</p>
            ) : (
              <div className="space-y-1.5">
                {Object.entries(nodes).map(([n, cls]) => (
                  <div key={n} className="grid grid-cols-[10rem_1fr_auto] gap-2 items-center">
                    <span className="font-mono text-xs">{n}</span>
                    <input
                      className={inputCls}
                      value={String(cls)}
                      disabled={readOnly}
                      onChange={(e) => setData({ ...data, nodes: { ...nodes, [n]: e.target.value } })}
                    />
                    <button
                      type="button"
                      className="p-1 text-slate-400 hover:text-rose-500 disabled:opacity-40"
                      disabled={readOnly}
                      title={t('Node\'u kaldır')}
                      onClick={() => {
                        const next = { ...nodes };
                        delete next[n];
                        const d: Data = { ...data, nodes: next };
                        if (!Object.keys(next).length) delete d.nodes;
                        setData(d);
                      }}
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </Card>

          {/* dut */}
          <Card onMenu={readOnly || !schema ? undefined : (e) => openCtx(e, [{ label: t('DUT ekle / değiştir…'), hint: '[dut]', onClick: () => setParts('dut') }], 'DUT')} title="DUT" hint={t('[dut] class = "modül:Sınıf": cihazın durumunu izleyen sınıf (bench.dut). Boş: DUT yok.')}>
            <Field
              label="class"
              value={data.dut?.class}
              placeholder="projects.<proje>.dut:MyDut"
              disabled={readOnly}
              onChange={(v) => {
                const d: Data = { ...data };
                if (v.trim()) d.dut = { class: v.trim() };
                else delete d.dut;
                setData(d);
              }}
            />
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

};

export default StationEditor;
