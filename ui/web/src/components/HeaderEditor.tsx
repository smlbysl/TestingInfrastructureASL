import React, { useEffect, useMemo, useState } from 'react';
import { ArrowDown, ArrowUp, Plus, RotateCcw, Trash2 } from 'lucide-react';
import * as L from '../live';
import { fill, useT } from '../i18n';

/** Header'ın bir alanı. orig: dosyadaki adı (yeniden adlandırmayı bilmek için). */
export interface HeaderField {
  name: string;
  type: string;
  count: number;
  init: boolean;
  comment?: string;
  bits?: string;
  orig?: string;
}

/** Bir aile: signature alanları (null: kanalla bulunur, 'inherit': yazılmaz) ve kendi kanalı. */
export interface HeaderFamily {
  name: string;
  signature: string[] | null | 'inherit' | { expr: string };
  channel: string;
  isNew?: boolean;
}

export interface HeaderSpec {
  class?: string;
  endian: string;
  fields: HeaderField[];
  channel: string;
  direction: string;
  timing: string;
  families: HeaderFamily[];
  init?: string;
}

const input =
  'w-full px-2 py-1 font-mono text-[11px] rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] text-slate-800 dark:text-slate-200 disabled:opacity-50';
const small = 'px-1.5 py-1 rounded border border-slate-200 dark:border-slate-700 text-slate-500 hover:text-sky-500 disabled:opacity-30';

/** Header sınıfının dosyadaki gerçek yerleşimi (ctypes): boy ve alan ofsetleri. */
export interface HeaderLayout {
  size: number;
  fields: { name: string; offset: number; size: number }[];
}

/** Header tablosu: alanlar (ad, tip, dizi, kurucu), varsayılanlar, aileler. Sihirbazda ve proje düzenleyicide aynı. */
export const HeaderTable: React.FC<{
  value: HeaderSpec;
  onChange: (v: HeaderSpec) => void;
  types: string[];
  channels: string[];
  disabled?: boolean;
  customInit?: boolean;
  /** Dosyadaki sınıfın gerçek yerleşimi; yoksa (yeni proje, sınıf yüklenmedi) ofset ve toplam boş kalır. */
  layout?: HeaderLayout | null;
  /** Tablo dosyadakinden farklı: gerçek ofsetler artık bu tabloyu anlatmaz. */
  edited?: boolean;
}> = ({ value, onChange, types, channels, disabled, customInit, layout, edited }) => {
  const t = useT();
  const tt = (s: string, v: Record<string, string | number>) => fill(t(s), v);
  const set = (patch: Partial<HeaderSpec>) => onChange({ ...value, ...patch });
  const setField = (i: number, patch: Partial<HeaderField>) =>
    set({ fields: value.fields.map((f, j) => (j === i ? { ...f, ...patch } : f)) });
  const move = (i: number, d: number) => {
    const f = [...value.fields];
    const j = i + d;
    if (j < 0 || j >= f.length) return;
    [f[i], f[j]] = [f[j], f[i]];
    set({ fields: f });
  };
  const removeField = (i: number) => {
    const name = value.fields[i].name;
    set({
      fields: value.fields.filter((_, j) => j !== i),
      families: value.families.map((fam) =>
        Array.isArray(fam.signature) ? { ...fam, signature: fam.signature.filter((s) => s !== name) } : fam
      ),
    });
  };
  const renameField = (i: number, name: string) => {
    const old = value.fields[i].name;
    set({
      fields: value.fields.map((f, j) => (j === i ? { ...f, name } : f)),
      families: value.families.map((fam) =>
        Array.isArray(fam.signature) ? { ...fam, signature: fam.signature.map((s) => (s === old ? name : s)) } : fam
      ),
    });
  };
  const setFam = (i: number, patch: Partial<HeaderFamily>) =>
    set({ families: value.families.map((f, j) => (j === i ? { ...f, ...patch } : f)) });

  const real = layout && !edited ? layout : null;
  const offsets = value.fields.map((f) => real?.fields.find((x) => x.name === f.name)?.offset);
  const typeList = useMemo(() => Array.from(new Set([...types, ...value.fields.map((f) => f.type)])).filter(Boolean), [types, value.fields]);
  const chOptions = useMemo(() => Array.from(new Set(['', ...channels, value.channel, ...value.families.map((f) => f.channel)])), [channels, value]);

  return (
    <div className="space-y-4 text-xs">
      <datalist id="asl-header-types">
        {typeList.map((x) => (
          <option key={x} value={x} />
        ))}
      </datalist>
      <div>
        <div className="flex items-center justify-between mb-1.5">
          <div className="font-semibold text-slate-800 dark:text-slate-200">{t('Header alanları')}</div>
          <div className="text-slate-500">
            {real
              ? tt('Toplam {n} bayt (sınıftan)', { n: real.size })
              : layout
                ? tt('Kayıtlı sınıf {n} bayt; yeni boy "Farkı ve etkiyi göster" ile', { n: layout.size })
                : ''}
          </div>
        </div>
        <table className="w-full">
          <thead>
            <tr className="text-left text-[10px] uppercase tracking-wide text-slate-400">
              <th className="py-1 pr-2 w-10">{t('Ofset')}</th>
              <th className="py-1 pr-2">{t('Ad')}</th>
              <th className="py-1 pr-2">{t('Tip')}</th>
              <th className="py-1 pr-2 w-20">{t('Dizi')}</th>
              <th className="py-1 pr-2 w-20" title={t('Mesaj nesnesi oluşturulurken sırayla verilen değerler, ör. comut(SRC, DEST, 0x51)')}>{t('Kurucuda')}</th>
              <th className="py-1 w-24" />
            </tr>
          </thead>
          <tbody>
            {value.fields.map((f, i) => (
              <tr key={i} className="border-t border-slate-100 dark:border-slate-800">
                <td className="py-1 pr-2 font-mono text-slate-400">{offsets[i] ?? ''}</td>
                <td className="py-1 pr-2">
                  <input className={input} disabled={disabled} value={f.name} onChange={(e) => renameField(i, e.target.value)} />
                  {f.orig && f.orig !== f.name && <div className="text-[10px] text-amber-500">{tt('eski adı: {n}', { n: f.orig })}</div>}
                </td>
                <td className="py-1 pr-2">
                  <input className={input} list="asl-header-types" disabled={disabled} value={f.type} onChange={(e) => setField(i, { type: e.target.value })} />
                </td>
                <td className="py-1 pr-2">
                  <input className={input} type="number" min={0} disabled={disabled} value={f.count || ''} placeholder="-" onChange={(e) => setField(i, { count: Math.max(0, Number(e.target.value) || 0) })} />
                </td>
                <td className="py-1 pr-2 text-center">
                  <input type="checkbox" disabled={disabled || customInit} checked={!!f.init} onChange={(e) => setField(i, { init: e.target.checked })} />
                </td>
                <td className="py-1 text-right whitespace-nowrap space-x-1">
                  <button type="button" className={small} disabled={disabled || i === 0} onClick={() => move(i, -1)} title={t('Yukarı')}>
                    <ArrowUp className="w-3 h-3" />
                  </button>
                  <button type="button" className={small} disabled={disabled || i === value.fields.length - 1} onClick={() => move(i, 1)} title={t('Aşağı')}>
                    <ArrowDown className="w-3 h-3" />
                  </button>
                  <button type="button" className={small} disabled={disabled} onClick={() => removeField(i)} title={t('Sil')}>
                    <Trash2 className="w-3 h-3" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="mt-1.5 flex items-center gap-2">
          <button
            type="button"
            disabled={disabled}
            onClick={() => set({ fields: [...value.fields, { name: `field${value.fields.length + 1}`, type: 'c_uint8', count: 0, init: false }] })}
            className="px-2 py-1 rounded border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 flex items-center gap-1 disabled:opacity-40"
          >
            <Plus className="w-3 h-3" />
            {t('Alan ekle')}
          </button>
          {customInit && <span className="text-amber-500">{t('Kurucu (__init__) elle yazılmış: arayüz onu değiştirmez.')}</span>}
          {!value.fields.length && <span className="text-slate-500">{t("Header'sız proje: mesajlar yalnızca kendi alanlarından oluşur.")}</span>}
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <label className="space-y-1">
          <div className="text-slate-500">{t('Bayt sırası (endian=)')}</div>
          <input className={input} disabled={disabled} list="asl-endian" value={value.endian} onChange={(e) => set({ endian: e.target.value })} />
          <datalist id="asl-endian">
            <option value="ENDIAN" />
            <option value='"little"' />
            <option value='"big"' />
          </datalist>
        </label>
        <label className="space-y-1">
          <div className="text-slate-500">{t('Varsayılan kanal')}</div>
          <select className={input} disabled={disabled} value={value.channel} onChange={(e) => set({ channel: e.target.value })}>
            {chOptions.map((c) => (
              <option key={c} value={c}>
                {c || t('(yok)')}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1">
          <div className="text-slate-500">{t('Varsayılan yön')}</div>
          <select className={input} disabled={disabled} value={value.direction} onChange={(e) => set({ direction: e.target.value })}>
            {Array.from(new Set(['Direction.RX', 'Direction.TX', value.direction])).map((d) => (
              <option key={d} value={d}>
                {d || t('(yok)')}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1">
          <div className="text-slate-500">{t('Varsayılan zamanlama')}</div>
          <input className={input} disabled={disabled} value={value.timing} placeholder="Timing() · Timing(period=0.05)" onChange={(e) => set({ timing: e.target.value })} />
        </label>
      </div>

      <div>
        <div className="font-semibold text-slate-800 dark:text-slate-200 mb-1.5">{t('Aileler (signature)')}</div>
        <div className="text-slate-500 mb-2">{t('Gelen paket, ailesinin signature alanlarının değerleriyle doğru mesaja eşlenir. Signature yoksa paket kanalından bulunur.')}</div>
        <div className="space-y-2">
          {value.families.map((fam, i) => {
            const sig = fam.signature;
            const kind = sig === null ? 'none' : sig === 'inherit' ? 'inherit' : Array.isArray(sig) ? 'fields' : 'expr';
            return (
              <div key={i} className="p-2 rounded border border-slate-200 dark:border-slate-800 space-y-1.5">
                <div className="flex items-center gap-2">
                  <input className={`${input} w-40`} disabled={disabled || !fam.isNew} value={fam.name} onChange={(e) => setFam(i, { name: e.target.value })} />
                  <select
                    className={`${input} w-48`}
                    disabled={disabled || kind === 'expr'}
                    value={kind}
                    onChange={(e) =>
                      setFam(i, { signature: e.target.value === 'none' ? null : e.target.value === 'inherit' ? 'inherit' : [] })
                    }
                  >
                    <option value="fields">{t('Signature alanları')}</option>
                    <option value="none">{t('Signature yok (kanalla)')}</option>
                    <option value="inherit">{t('Yazılmaz (ProjectBase gibi)')}</option>
                    {kind === 'expr' && <option value="expr">{t('Kodla yazılmış')}</option>}
                  </select>
                  <select className={`${input} w-44`} disabled={disabled} value={fam.channel} onChange={(e) => setFam(i, { channel: e.target.value })}>
                    {chOptions.map((c) => (
                      <option key={c} value={c}>
                        {c || t('(varsayılan kanal)')}
                      </option>
                    ))}
                  </select>
                  <div className="flex-1" />
                  <button type="button" className={small} disabled={disabled} onClick={() => set({ families: value.families.filter((_, j) => j !== i) })} title={t('Sil')}>
                    <Trash2 className="w-3 h-3" />
                  </button>
                </div>
                {Array.isArray(sig) && (
                  <div className="flex flex-wrap gap-1.5">
                    {value.fields.map((f) => {
                      const on = sig.includes(f.name);
                      return (
                        <button
                          key={f.name}
                          type="button"
                          disabled={disabled}
                          onClick={() =>
                            setFam(i, {
                              signature: on ? sig.filter((s) => s !== f.name) : value.fields.map((x) => x.name).filter((n) => n === f.name || sig.includes(n)),
                            })
                          }
                          className={`px-2 py-0.5 rounded-full border font-mono text-[11px] ${
                            on ? 'border-sky-500 bg-sky-500/10 text-sky-600 dark:text-sky-300' : 'border-slate-200 dark:border-slate-700 text-slate-500'
                          }`}
                        >
                          {f.name}
                        </button>
                      );
                    })}
                    {!value.fields.length && <span className="text-slate-500">{t('Önce header alanı ekleyin.')}</span>}
                  </div>
                )}
                {kind === 'expr' && <div className="font-mono text-[11px] text-slate-500">{(sig as { expr: string }).expr}</div>}
              </div>
            );
          })}
        </div>
        <button
          type="button"
          disabled={disabled}
          onClick={() => set({ families: [...value.families, { name: `Family${value.families.length + 1}`, signature: [], channel: '', isNew: true }] })}
          className="mt-1.5 px-2 py-1 rounded border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 flex items-center gap-1 disabled:opacity-40"
        >
          <Plus className="w-3 h-3" />
          {t('Aile ekle')}
        </button>
      </div>
    </div>
  );
};

interface ServerHeader extends HeaderSpec {
  path: string;
  sha: string;
  error: string;
  types: string[];
  channels: string[];
  layout: HeaderLayout | null;
}

interface Impact {
  blocking: string[];
  warnings: string[];
  sizes: { message: string; old: number | null; new: number | null; family: string }[];
  calls: { file: string; line: number; code: string; message: string }[];
  attrs: { file: string; line: number; code: string; field: string }[];
  header_size_old: number | null;
  header_size_new: number | null;
}

/** Açık projenin header'ı (Bench → Header): düzenle, fark + etki analizi, onayla yaz (yedekli). */
export const HeaderPanel: React.FC<{ locked: boolean; onSaved: () => void }> = ({ locked, onSaved }) => {
  const t = useT();
  const tt = (s: string, v: Record<string, string | number>) => fill(t(s), v);
  const [found, setFound] = useState<ServerHeader | null>(null);
  const [spec, setSpec] = useState<HeaderSpec | null>(null);
  const [plan, setPlan] = useState<{ diff: string; changed: boolean; impact: Impact; sha: string } | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState('');

  const load = async () => {
    setError('');
    setPlan(null);
    try {
      const h = await L.api<ServerHeader>('header');
      setFound(h);
      if (h.error) setError(h.error);
      setSpec({
        ...h,
        fields: h.fields.map((f) => ({ ...f, orig: f.name })),
        families: h.families.map((f) => ({ ...f })),
      });
    } catch (e) {
      setError((e as Error).message);
    }
  };
  useEffect(() => {
    load();
  }, []);
  useEffect(() => setPlan(null), [spec]);

  const send = async (dryRun: boolean) => {
    if (!spec) return;
    setBusy(true);
    setError('');
    try {
      const body = {
        spec: { ...spec, families: spec.families.map(({ isNew, ...f }) => f) },
        sha: found?.sha,
        dry_run: dryRun,
      };
      const r = await L.api<any>('header', body, 240000);
      if (dryRun) setPlan(r);
      else {
        setSaved(r.written ? tt('Yazıldı: {p} (yedek: {b})', { p: r.path, b: r.backup }) : t('Değişiklik yok.'));
        onSaved();
        await load();
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (!spec) return <div className="p-6 text-xs text-slate-500">{error || t('Header okunuyor…')}</div>;
  const imp = plan?.impact;
  return (
    <div className="p-5 space-y-4 text-xs max-w-5xl">
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="text-sm font-semibold text-slate-900 dark:text-white">{t('Header')}</div>
          <div className="text-slate-500">
            {tt('Tek kaynak: {p} ({c}). Mesaj sınıflarının alanları değişmez; yalnızca önlerindeki header değişir.', { p: found?.path ?? '', c: spec.class ?? '' })}
          </div>
        </div>
        <button type="button" onClick={load} className="px-2 py-1 rounded border border-slate-200 dark:border-slate-700 flex items-center gap-1 text-slate-600 dark:text-slate-300">
          <RotateCcw className="w-3 h-3" />
          {t('Yeniden oku')}
        </button>
      </div>
      {error && <div className="p-2 rounded border border-rose-500/40 bg-rose-500/10 text-rose-500 whitespace-pre-wrap">{error}</div>}
      {saved && <div className="p-2 rounded border border-emerald-500/40 bg-emerald-500/10 text-emerald-600 dark:text-emerald-300">{saved}</div>}
      {locked && <div className="p-2 rounded border border-amber-500/40 bg-amber-500/10 text-amber-600 dark:text-amber-300">{t('Koşu ya da Bench sürerken header yazılamaz; fark ve etki yine görülebilir.')}</div>}
      <HeaderTable
        value={spec}
        onChange={setSpec}
        types={found?.types ?? []}
        channels={found?.channels ?? []}
        customInit={found?.init === 'custom'}
        layout={found?.layout ?? null}
        edited={!!found && JSON.stringify(spec.fields.map(({ orig, ...f }) => f)) !== JSON.stringify(found.fields)}
      />
      <div className="flex items-center gap-2">
        <button type="button" disabled={busy} onClick={() => send(true)} className="px-3 py-1.5 rounded border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 disabled:opacity-40">
          {busy ? t('Hesaplanıyor…') : t('Farkı ve etkiyi göster')}
        </button>
        <button
          type="button"
          disabled={busy || locked || !plan?.changed || !!imp?.blocking.length}
          onClick={() => send(false)}
          className="px-3 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-white disabled:opacity-40"
        >
          {t('Kaydet')}
        </button>
        {plan && !plan.changed && <span className="text-slate-500">{t('Dosyada değişiklik yok.')}</span>}
      </div>
      {plan && imp && (
        <div className="space-y-3">
          {imp.blocking.map((b, i) => (
            <div key={i} className="p-2 rounded border border-rose-500/40 bg-rose-500/10 text-rose-500">
              {t('Kaydedilemez:')} {b}
            </div>
          ))}
          {imp.warnings.map((w, i) => (
            <div key={i} className="p-2 rounded border border-amber-500/40 bg-amber-500/10 text-amber-700 dark:text-amber-300">
              {w}
            </div>
          ))}
          {imp.sizes.length > 0 && (
            <div>
              <div className="font-semibold text-slate-800 dark:text-slate-200 mb-1">
                {tt('Mesaj boyları (header {o} → {n} bayt)', { o: imp.header_size_old ?? '?', n: imp.header_size_new ?? '?' })}
              </div>
              <table className="w-full max-w-xl">
                <tbody>
                  {imp.sizes.map((s) => (
                    <tr key={s.message} className="border-t border-slate-100 dark:border-slate-800">
                      <td className="py-0.5 font-mono">{s.message}</td>
                      <td className="py-0.5 text-slate-500">{s.family}</td>
                      <td className="py-0.5 font-mono text-right">
                        {s.old ?? '?'} → {s.new ?? '?'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {imp.calls.length > 0 && (
            <UseList title={tt('Değerleri sırayla veren çağrılar ({n}): kontrol edin, arayüz değiştirmez', { n: imp.calls.length })} rows={imp.calls} />
          )}
          {imp.attrs.length > 0 && <UseList title={tt('Silinen ya da adı değişen alanın kullanıldığı yerler ({n})', { n: imp.attrs.length })} rows={imp.attrs} />}
          {plan.changed && (
            <pre className="max-h-80 overflow-auto p-2 rounded bg-slate-50 dark:bg-[#0B0F17] font-mono text-[11px] whitespace-pre">
              {plan.diff.split('\n').map((l, i) => (
                <div key={i} className={l.startsWith('+') && !l.startsWith('+++') ? 'text-emerald-500' : l.startsWith('-') && !l.startsWith('---') ? 'text-rose-500' : 'text-slate-500'}>
                  {l || ' '}
                </div>
              ))}
            </pre>
          )}
        </div>
      )}
    </div>
  );
};

const UseList: React.FC<{ title: string; rows: { file: string; line: number; code: string }[] }> = ({ title, rows }) => (
  <div>
    <div className="font-semibold text-slate-800 dark:text-slate-200 mb-1">{title}</div>
    <div className="max-h-48 overflow-auto rounded border border-slate-200 dark:border-slate-800">
      {rows.map((r, i) => (
        <div key={i} className="px-2 py-0.5 font-mono text-[11px] border-b border-slate-100 dark:border-slate-800 flex gap-3">
          <span className="text-sky-600 dark:text-sky-400 whitespace-nowrap">
            {r.file}:{r.line}
          </span>
          <span className="text-slate-500 truncate">{r.code}</span>
        </div>
      ))}
    </div>
  </div>
);
