import React, { useEffect, useState } from 'react';
import { Plus, Trash2, X } from 'lucide-react';
import * as L from '../live';
import { fill, useT } from '../i18n';

interface Found {
  sha: string;
  spec: null | Record<string, unknown>;
  precondition: string;
  after_event: string;
  rules: string[];
  fixed: string[];
  other: string[];
  defined: { preconditions?: string[]; events?: { name: string }[] };
}

interface Props {
  path: string;
  cls: string;
  func: string;
  locked: boolean;
  onClose: () => void;
  onSaved: () => void;
}

const SPEC_KEYS = ['id', 'requirements', 'description', 'type', 'priority'];
const input = 'w-full px-2 py-1 font-mono text-[11px] rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] text-slate-800 dark:text-slate-200';
const asText = (v: unknown) => (Array.isArray(v) ? v.join(', ') : v === null || v === undefined ? '' : String(v));

/** Bir testin ya da suite'in (sınıf) dekoratörlerini kaynakta düzenler: önce fark, onayla yazılır (yedekli). */
export const DecoratorEditor: React.FC<Props> = ({ path, cls, func, locked, onClose, onSaved }) => {
  const t = useT();
  const tt = (s: string, v: Record<string, string | number>) => fill(t(s), v);
  const [found, setFound] = useState<Found | null>(null);
  const [error, setError] = useState('');
  const [spec, setSpec] = useState<Record<string, string>>({});
  const [precondition, setPrecondition] = useState('');
  const [afterEvent, setAfterEvent] = useState('');
  const [rules, setRules] = useState<string[]>([]);
  const [newRule, setNewRule] = useState('');
  const [newKey, setNewKey] = useState('');
  const [diff, setDiff] = useState<{ diff: string; unknown_names: string[]; changed: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const isSuite = !func;

  const load = async () => {
    setError('');
    setDiff(null);
    try {
      const f = await L.api<Found>(`source/decorators?path=${encodeURIComponent(path)}&cls=${encodeURIComponent(cls)}&func=${encodeURIComponent(func)}`);
      setFound(f);
      setSpec(Object.fromEntries(Object.entries(f.spec || {}).map(([k, v]) => [k, asText(v)])));
      setPrecondition(f.precondition || '');
      setAfterEvent(f.after_event || '');
      setRules(f.rules || []);
    } catch (e) {
      setError((e as Error).message);
    }
  };
  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, cls, func]);

  const changes = () => {
    const fields: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(spec)) {
      if (!v.trim()) continue;
      fields[k] = k === 'requirements' ? v.split(/[;,]/).map((x) => x.trim()).filter(Boolean) : v;
    }
    const out: Record<string, unknown> = { rules };
    if (!found?.fixed.includes('spec')) out.spec = Object.keys(fields).length ? fields : null;
    if (!found?.fixed.includes('precondition')) out.precondition = precondition;
    if (isSuite && !found?.fixed.includes('after_event')) out.after_event = afterEvent;
    return out;
  };

  const send = async (dryRun: boolean) => {
    setBusy(true);
    setError('');
    try {
      const r = await L.api<any>('source/decorators', { path, cls, func, changes: changes(), sha: found?.sha, dry_run: dryRun });
      if (dryRun) setDiff(r);
      else {
        onSaved();
        onClose();
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => setDiff(null), [spec, precondition, afterEvent, rules]);

  const pre = found?.defined?.preconditions ?? [];
  const events = (found?.defined?.events ?? []).map((e) => e.name);
  const keys = [...SPEC_KEYS, ...Object.keys(spec).filter((k) => !SPEC_KEYS.includes(k))];

  return (
    <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4" onClick={onClose}>
      <div className="w-full max-w-3xl max-h-[90vh] overflow-auto rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131A27] p-5 space-y-4 text-xs" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="text-sm font-semibold text-slate-900 dark:text-white">{isSuite ? tt("Suite'i düzenle: {c}", { c: cls }) : tt('Testi düzenle: {f}', { f: func })}</div>
            <div className="font-mono text-[11px] text-slate-500">{path}</div>
          </div>
          <button type="button" onClick={onClose} className="text-slate-400 hover:text-slate-200">
            <X className="w-4 h-4" />
          </button>
        </div>
        {error && <div className="p-2 rounded border border-rose-500/40 bg-rose-500/10 text-rose-500">{error}</div>}
        {locked && <div className="p-2 rounded border border-amber-500/40 bg-amber-500/10 text-amber-600 dark:text-amber-300">{t('Koşu ya da Bench sürerken test dosyaları yazılamaz; fark yine görülebilir.')}</div>}
        {found && (
          <>
            <div className="space-y-2">
              <div className="font-semibold text-slate-800 dark:text-slate-200">@spec {found.fixed.includes('spec') && <span className="font-normal text-amber-500">({t('kodla yazılmış, burada düzenlenmez')})</span>}</div>
              {keys.map((k) => (
                <label key={k} className="flex items-center gap-2">
                  <span className="w-28 shrink-0 font-mono text-[11px] text-slate-400">{k}</span>
                  <input className={input} disabled={found.fixed.includes('spec')} value={spec[k] ?? ''} placeholder={k === 'requirements' ? 'SRS-101, SRS-102' : ''} onChange={(e) => setSpec((s) => ({ ...s, [k]: e.target.value }))} />
                </label>
              ))}
              <div className="flex items-center gap-2">
                <span className="w-28 shrink-0" />
                <input className={input} placeholder={t('yeni alan adı (ör. version)')} value={newKey} onChange={(e) => setNewKey(e.target.value)} />
                <button type="button" disabled={!/^[A-Za-z_]\w*$/.test(newKey) || newKey in spec} onClick={() => { setSpec((s) => ({ ...s, [newKey]: '' })); setNewKey(''); }} className="px-2 py-1 rounded border border-slate-200 dark:border-slate-700 disabled:opacity-40">
                  <Plus className="w-3 h-3" />
                </button>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <label className="space-y-1">
                <div className="font-semibold text-slate-800 dark:text-slate-200">@precondition</div>
                <select className={input} disabled={found.fixed.includes('precondition')} value={precondition} onChange={(e) => setPrecondition(e.target.value)}>
                  <option value="">{t('(yok)')}</option>
                  {[...new Set([...pre, precondition].filter(Boolean))].map((p) => (
                    <option key={p} value={p}>
                      {p}{pre.includes(p) ? '' : ` (${t('tanımlı değil')})`}
                    </option>
                  ))}
                </select>
              </label>
              {isSuite && (
                <label className="space-y-1">
                  <div className="font-semibold text-slate-800 dark:text-slate-200">@after_event</div>
                  <select className={input} disabled={found.fixed.includes('after_event')} value={afterEvent} onChange={(e) => setAfterEvent(e.target.value)}>
                    <option value="">{t('(yok)')}</option>
                    {[...new Set([...events, afterEvent].filter(Boolean))].map((p) => (
                      <option key={p} value={p}>
                        {p}{events.includes(p) ? '' : ` (${t('tanımlı değil')})`}
                      </option>
                    ))}
                  </select>
                </label>
              )}
            </div>

            <div className="space-y-1">
              <div className="font-semibold text-slate-800 dark:text-slate-200">@rules</div>
              {rules.map((r, i) => (
                <div key={i} className="flex items-center gap-2">
                  <code className="flex-1 px-2 py-1 rounded bg-slate-50 dark:bg-[#0B0F17] font-mono text-[11px] text-slate-700 dark:text-slate-200">{r}</code>
                  <button type="button" onClick={() => setRules((rs) => rs.filter((_, j) => j !== i))} className="text-slate-400 hover:text-rose-500">
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
              <div className="flex items-center gap-2">
                <input className={input} placeholder="NotReceived(IBIT_CMD)" value={newRule} onChange={(e) => setNewRule(e.target.value)} />
                <button type="button" disabled={!newRule.trim()} onClick={() => { setRules((rs) => [...rs, newRule.trim()]); setNewRule(''); }} className="px-2 py-1 rounded border border-slate-200 dark:border-slate-700 disabled:opacity-40">
                  <Plus className="w-3 h-3" />
                </button>
              </div>
              <div className="text-[10px] text-slate-400">{t('Kural, test dosyasında geçerli bir Python ifadesi olarak yazılır; kullandığı adlar dosyada import edilmiş olmalı.')}</div>
            </div>

            {found.other.length > 0 && (
              <div className="text-[11px] text-slate-500">
                {t('Dokunulmayan diğer dekoratörler')}: <span className="font-mono">{found.other.join(' · ')}</span>
              </div>
            )}

            {diff && (
              <div className="space-y-1">
                {diff.unknown_names?.length > 0 && (
                  <div className="text-amber-600 dark:text-amber-300">{tt('Dosyada tanımlı olmayan adlar: {n} (import ekleyin)', { n: diff.unknown_names.join(', ') })}</div>
                )}
                <pre className="max-h-72 overflow-auto p-2 rounded bg-slate-50 dark:bg-[#0B0F17] font-mono text-[11px] whitespace-pre">
                  {diff.changed
                    ? diff.diff.split('\n').map((l, i) => (
                        <div key={i} className={l.startsWith('+') && !l.startsWith('+++') ? 'text-emerald-500' : l.startsWith('-') && !l.startsWith('---') ? 'text-rose-500' : 'text-slate-500'}>
                          {l || ' '}
                        </div>
                      ))
                    : t('Değişiklik yok.')}
                </pre>
              </div>
            )}

            <div className="flex justify-end gap-2">
              <button type="button" disabled={busy} onClick={() => send(true)} className="px-3 py-1.5 rounded border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 disabled:opacity-40">
                {t('Farkı göster')}
              </button>
              <button type="button" disabled={busy || locked || !diff?.changed} onClick={() => send(false)} className="px-3 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-white disabled:opacity-40">
                {t('Dosyaya yaz')}
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
};
