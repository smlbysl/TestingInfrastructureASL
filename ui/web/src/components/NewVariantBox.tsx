/**
 * İstasyon sağ paneli → Yeni variant: VARIANTS tablosuna boş bir şablon satırı (+ kendi mesajları için paket) yazar.
 * Sunucu: POST /api/variants/new {name, kind: own|base, base, dry_run}. Önce fark gösterilir, sonra yazılır.
 */
import { useState } from 'react';
import { Plus } from 'lucide-react';
import { fill, useT } from '../i18n';
import * as L from '../live';

type Plan = { table: string; diff: string; files: Record<string, string>; pyproject: string; station: string; new_table: boolean; written?: string[] };

const input =
  'w-full px-2 py-1 font-mono text-[11px] rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white';

export function NewVariantBox({ variants, locked, onWritten }: { variants: string[]; locked: boolean; onWritten: () => void }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState('');
  const [kind, setKind] = useState<'own' | 'base'>('own');
  const [base, setBase] = useState('');
  const [plan, setPlan] = useState<Plan | null>(null);
  const [done, setDone] = useState<Plan | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const body = () => ({ name: name.trim(), kind, base: kind === 'base' ? base || variants[0] || '' : '' });
  const call = async (dry: boolean) => {
    setBusy(true);
    setError('');
    try {
      const r = await L.api<Plan>('variants/new', { ...body(), dry_run: dry });
      if (dry) setPlan(r);
      else {
        setDone(r);
        setPlan(null);
        setName('');
        onWritten();
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (!open)
    return (
      <button type="button" onClick={() => { setOpen(true); setDone(null); }}
        className="w-full py-1.5 rounded border border-dashed border-slate-300 dark:border-slate-700 text-slate-500 hover:border-sky-500 hover:text-sky-500 flex items-center justify-center gap-1.5">
        <Plus className="w-3.5 h-3.5" /> {t('Yeni variant (şablon)')}
      </button>
    );

  return (
    <div className="p-2.5 rounded-md border border-slate-200 dark:border-slate-800 space-y-2">
      <div className="font-semibold text-slate-800 dark:text-slate-200">{t('Yeni variant')}</div>
      <label className="block">
        <span className="text-[10px] font-mono text-slate-400">{t('ad')}</span>
        <input className={input} value={name} placeholder="C" onChange={(e) => { setName(e.target.value.trim()); setPlan(null); }} />
      </label>
      <div className="space-y-1 text-[11px]">
        <label className="flex items-center gap-2">
          <input type="radio" checked={kind === 'own'} onChange={() => { setKind('own'); setPlan(null); }} />
          {t('Kendi mesajları: variant_<ad>/ paketi (boş Signals ve messages.py) yazılır')}
        </label>
        <label className={`flex items-center gap-2 ${variants.length ? '' : 'opacity-50'}`}>
          <input type="radio" disabled={!variants.length} checked={kind === 'base'} onChange={() => { setKind('base'); setPlan(null); }} />
          {t('Başka bir variant gibi, yalnızca farkları yazılır (base=)')}
        </label>
        {kind === 'base' && (
          <select className={input} value={base || variants[0]} onChange={(e) => { setBase(e.target.value); setPlan(null); }}>
            {variants.map((v) => (
              <option key={v} value={v}>{v}</option>
            ))}
          </select>
        )}
      </div>
      {plan && (
        <div className="space-y-1">
          <div className="text-[10px] text-slate-400">
            {fill(t('{f} dosyasına eklenecek satır'), { f: plan.table })}
            {plan.pyproject && <> · pyproject.toml [tool.asl]: <span className="font-mono">{plan.pyproject}</span></>}
          </div>
          <pre className="max-h-40 overflow-auto p-2 rounded bg-slate-900 text-[10px] text-slate-200 whitespace-pre">{plan.diff}</pre>
          {Object.keys(plan.files).map((f) => (
            <div key={f} className="font-mono text-[10px] text-emerald-600 dark:text-emerald-400">+ {f}</div>
          ))}
        </div>
      )}
      {done && (
        <div className="text-[11px] text-emerald-600 dark:text-emerald-400">
          {fill(t('Yazıldı: {f}. İstasyonda {s} yazınca bu variant seçilir; mesajlarını şablonda doldurursun.'), { f: (done.written ?? []).join(', '), s: done.station })}
        </div>
      )}
      {error && <div className="text-rose-500 break-words text-[11px]">{error}</div>}
      <div className="flex gap-2">
        <button type="button" disabled={busy || locked || !name.trim()} onClick={() => (plan ? call(false) : call(true))}
          className="flex-1 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-white font-medium disabled:opacity-50">
          {plan ? t('Yaz') : t('Önizle')}
        </button>
        <button type="button" onClick={() => { setOpen(false); setPlan(null); setError(''); }}
          className="px-3 py-1.5 rounded border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300">
          {t('Kapat')}
        </button>
      </div>
      {locked && <div className="text-[10px] text-amber-500">{t('Bench açıkken ya da koşu sürerken proje dosyaları kilitli.')}</div>}
    </div>
  );
}
