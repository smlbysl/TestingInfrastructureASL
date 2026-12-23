/**
 * Sağ paneldeki ayarlar, canlı projede: alanlar istasyon dosyasından (stations/<ad>.toml) okunur ve Kaydet ile
 * oraya yazılır. Kayıt istasyon dosyası düzenleyicisinin yolundan geçer: önce koşunun kontrolü, sorun varsa
 * yazılmaz (istenirse yine de yazılır), eski dosya yedeklenir, koşu sürerken kilitli.
 *
 * `path` dosyadaki tabloyu gösterir: ['interfaces', 'rs422.p0'], ['power'], ['power', 'output', '1'], ['dut'],
 * ['nodes'], ['httpcom'] ... Tablo yoksa ilk kayıtta oluşur.
 */
import { useEffect, useMemo, useState } from 'react';
import { Plus, Save, X } from 'lucide-react';
import { fill, useT } from '../i18n';
import * as L from '../live';

type Data = Record<string, any>;

interface SaveResult {
  saved: boolean;
  problems: string[];
  backup: string;
}

export interface LiveStationFieldsProps {
  station: string;
  path: string[];
  title?: string;
  /** Bu anahtarlar için açılır liste: { via: ['sim', 'httpcom', ...] }. */
  choices?: Record<string, string[]>;
  /** Yalnızca gösterilir. */
  readOnly?: string[];
  /** Gösterilmez (ör. power içindeki output tablosu, kendi kutusunda). */
  hide?: string[];
  /** Boş tablo için önerilen anahtarlar. */
  suggest?: string[];
  locked?: boolean;
  onSaved?: () => Promise<void> | void;
}

const isPlainObject = (v: unknown): v is Record<string, unknown> =>
  !!v && typeof v === 'object' && !Array.isArray(v);

const show = (v: unknown): string => {
  if (typeof v === 'string') return v;
  if (v === undefined || v === null) return '';
  if (typeof v === 'object') return JSON.stringify(v);
  return String(v);
};

/** Yazılan metni dosyadaki eski değerin türüne göre çevirir; yeni anahtarda türü metinden tahmin eder. */
export function parseValue(text: string, old: unknown, t: (s: string) => string = (s) => s): unknown {
  const s = text.trim();
  if (typeof old === 'number') {
    const n = Number(s);
    if (s !== '' && Number.isFinite(n)) return n;
    throw new Error(fill(t('Sayı bekleniyor: {v}'), { v: text }));
  }
  if (typeof old === 'boolean') {
    if (s === 'true' || s === 'false') return s === 'true';
    throw new Error(fill(t('true ya da false bekleniyor: {v}'), { v: text }));
  }
  if (old !== undefined && typeof old === 'object') {
    try {
      return JSON.parse(s);
    } catch {
      throw new Error(fill(t('Geçerli bir liste ya da tablo değil (JSON): {v}'), { v: text }));
    }
  }
  if (typeof old === 'string') return text;
  if (/^-?\d+(\.\d+)?$/.test(s)) return Number(s);
  if (s === 'true' || s === 'false') return s === 'true';
  if (s.startsWith('[') || s.startsWith('{')) {
    try {
      return JSON.parse(s);
    } catch {
      /* metin olarak kalır */
    }
  }
  return text;
}

const getAt = (data: Data, path: string[]): Record<string, unknown> | undefined => {
  let cur: any = data;
  for (const p of path) {
    if (!isPlainObject(cur)) return undefined;
    cur = cur[p];
  }
  return isPlainObject(cur) ? cur : undefined;
};

const setAt = (data: Data, path: string[], value: Record<string, unknown>): Data => {
  const root: Data = structuredClone(data);
  let cur: any = root;
  path.slice(0, -1).forEach((p) => {
    if (!isPlainObject(cur[p])) cur[p] = {};
    cur = cur[p];
  });
  if (Object.keys(value).length) cur[path[path.length - 1]] = value;
  else delete cur[path[path.length - 1]];
  return root;
};

const inputCls =
  'w-full px-2 py-1 font-mono rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white disabled:opacity-60';

export function LiveStationFields({
  station,
  path,
  title,
  choices = {},
  readOnly = [],
  hide = [],
  suggest = [],
  locked = false,
  onSaved,
}: LiveStationFieldsProps) {
  const t = useT();
  const [data, setData] = useState<Data | null>(null);
  const [file, setFile] = useState('');
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [removed, setRemoved] = useState<string[]>([]);
  const [added, setAdded] = useState<{ key: string; value: string }[]>([]);
  const [problems, setProblems] = useState<string[]>([]);
  const [error, setError] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const pathKey = path.join('\u0000');

  const load = async () => {
    try {
      const r = await L.api<{ data: Data; path: string }>(`stations/${encodeURIComponent(station)}/file`);
      setData(r.data || {});
      setFile(r.path || '');
      setError('');
    } catch (e) {
      setError(String((e as Error).message || e));
    }
  };

  useEffect(() => {
    setEdits({});
    setRemoved([]);
    setAdded([]);
    setProblems([]);
    setNote('');
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [station, pathKey]);

  const table = useMemo(() => (data ? getAt(data, path) ?? {} : {}), [data, pathKey]); // eslint-disable-line react-hooks/exhaustive-deps
  const keys = Object.keys(table).filter((k) => !hide.includes(k) && !removed.includes(k));
  const dirty = Object.keys(edits).length > 0 || removed.length > 0 || added.some((a) => a.key.trim());

  const build = (): Record<string, unknown> => {
    const next: Record<string, unknown> = {};
    Object.entries(table).forEach(([k, v]) => {
      if (removed.includes(k)) return;
      next[k] = k in edits ? parseValue(edits[k], v, t) : v;
    });
    added.forEach(({ key, value }) => {
      const k = key.trim();
      if (!k) return;
      if (k in next) throw new Error(fill(t('Bu anahtar zaten var: {k}'), { k }));
      next[k] = parseValue(value, undefined, t);
    });
    return next;
  };

  const save = async (force: boolean) => {
    if (!data) return;
    setBusy(true);
    setError('');
    setNote('');
    try {
      const next = setAt(data, path, build());
      const r = await L.api<SaveResult>(`stations/${encodeURIComponent(station)}/save`, {
        data: next,
        force,
        dry_run: false,
      });
      setProblems(r.problems || []);
      if (r.saved) {
        setEdits({});
        setRemoved([]);
        setAdded([]);
        setNote(t('Kaydedildi. Bench bir sonraki açılışta bu ayarlarla açılır.'));
        await load();
        await onSaved?.();
      }
    } catch (e) {
      setError(String((e as Error).message || e));
    } finally {
      setBusy(false);
    }
  };

  const cancel = () => {
    setEdits({});
    setRemoved([]);
    setAdded([]);
    setProblems([]);
    setError('');
  };

  const field = (k: string) => {
    const old = table[k];
    const value = k in edits ? edits[k] : show(old);
    const ro = readOnly.includes(k) || locked;
    const options = choices[k];
    const set = (v: string) => setEdits((e) => ({ ...e, [k]: v }));
    return (
      <div key={k} className="flex items-center gap-1.5">
        <span className="w-24 shrink-0 font-mono text-[11px] text-slate-500 dark:text-slate-400 truncate" title={k}>
          {k}
        </span>
        {typeof old === 'boolean' ? (
          <input
            type="checkbox"
            disabled={ro}
            checked={value === 'true'}
            onChange={(e) => set(String(e.target.checked))}
            className="rounded border-slate-300 text-sky-600"
          />
        ) : options ? (
          <select disabled={ro} value={value} onChange={(e) => set(e.target.value)} className={inputCls}>
            {(options.includes(value) ? options : [value, ...options]).map((o) => (
              <option key={o} value={o}>
                {o}
              </option>
            ))}
          </select>
        ) : (
          <input type="text" disabled={ro} value={value} onChange={(e) => set(e.target.value)} className={inputCls} />
        )}
        {!ro && !readOnly.includes(k) && (
          <button
            type="button"
            title={t('Anahtarı sil')}
            onClick={() => {
              setRemoved((r) => [...r, k]);
              setEdits(({ [k]: _drop, ...rest }) => rest);
            }}
            className="text-slate-400 hover:text-rose-500 shrink-0"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        )}
      </div>
    );
  };

  const fileName = file.split(/[\\/]/).pop() || `${station}.toml`;
  const where = `[${path.join('.')}]`;

  return (
    <div className="space-y-2 p-2.5 rounded-md border border-slate-200 dark:border-slate-800">
      <div className="flex items-center justify-between gap-2">
        <span className="font-semibold text-slate-800 dark:text-slate-200">{title ?? where}</span>
        <span className="font-mono text-[10px] text-slate-400 truncate" title={file}>
          {fileName} {where}
        </span>
      </div>
      {!data && !error && <div className="text-slate-400">{t('Okunuyor…')}</div>}
      {data && keys.length === 0 && added.length === 0 && (
        <div className="text-slate-400">{t('Dosyada bu bölüm yok; anahtar ekleyince kayıtta oluşur.')}</div>
      )}
      {data && keys.map(field)}
      {added.map((a, i) => (
        <div key={`add-${i}`} className="flex items-center gap-1.5">
          <input
            type="text"
            placeholder={t('anahtar')}
            list={`live-suggest-${pathKey}`}
            value={a.key}
            onChange={(e) => setAdded((xs) => xs.map((x, j) => (j === i ? { ...x, key: e.target.value } : x)))}
            className={`${inputCls} w-24 shrink-0`}
          />
          <input
            type="text"
            placeholder={t('değer')}
            value={a.value}
            onChange={(e) => setAdded((xs) => xs.map((x, j) => (j === i ? { ...x, value: e.target.value } : x)))}
            className={inputCls}
          />
          <button
            type="button"
            onClick={() => setAdded((xs) => xs.filter((_, j) => j !== i))}
            className="text-slate-400 hover:text-rose-500 shrink-0"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      ))}
      <datalist id={`live-suggest-${pathKey}`}>
        {suggest.filter((s) => !(s in table)).map((s) => (
          <option key={s} value={s} />
        ))}
      </datalist>
      {data && !locked && (
        <button
          type="button"
          onClick={() => setAdded((xs) => [...xs, { key: '', value: '' }])}
          className="flex items-center gap-1 text-sky-600 dark:text-sky-400 hover:underline"
        >
          <Plus className="w-3 h-3" />
          {t('Anahtar ekle')}
        </button>
      )}
      {locked && <div className="text-amber-500">{t("Bench açıkken ya da koşu sürerken istasyon dosyası kilitli. Bench'i kapatınca buradan düzenleyebilirsiniz.")}</div>}
      {error && <div className="text-rose-500 break-words">{error}</div>}
      {problems.length > 0 && (
        <div className="space-y-1">
          <div className="text-rose-500 font-medium">{t('Kontrol sorun buldu, dosya yazılmadı:')}</div>
          <ul className="list-disc pl-4 text-rose-500 break-words">
            {problems.map((p, i) => (
              <li key={i}>{p}</li>
            ))}
          </ul>
        </div>
      )}
      {note && <div className="text-emerald-600 dark:text-emerald-400">{note}</div>}
      {dirty && !locked && (
        <div className="flex items-center gap-2 pt-1">
          <button
            type="button"
            disabled={busy}
            onClick={() => save(false)}
            className="px-2.5 py-1 rounded bg-sky-600 hover:bg-sky-500 text-white font-medium flex items-center gap-1 disabled:opacity-60"
          >
            <Save className="w-3.5 h-3.5" />
            {busy ? t('Kontrol ediliyor…') : t('Kaydet')}
          </button>
          {problems.length > 0 && (
            <button
              type="button"
              disabled={busy}
              onClick={() => save(true)}
              className="px-2.5 py-1 rounded border border-rose-400 text-rose-500 hover:bg-rose-50 dark:hover:bg-rose-950"
            >
              {t('Yine de kaydet')}
            </button>
          )}
          <button type="button" onClick={cancel} className="px-2.5 py-1 rounded text-slate-500 hover:text-slate-800">
            {t('Vazgeç')}
          </button>
        </div>
      )}
    </div>
  );
}
