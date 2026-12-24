/**
 * Bench → Mesajlar → Yeni mesaj / Düzenle. Sunucu: POST /api/messages/class (alanlar, düzenlenebilir mi) ve
 * POST /api/messages/edit (önce fark ve kaldırılan alanın kullanıldığı satırlar, sonra yedekle yazar).
 * Yalnızca düz `_fields_` sınıfları düzenlenir; kendi kodu olan sınıflar salt okunur kalır.
 */
import { useEffect, useState } from 'react';
import { ArrowDown, ArrowUp, Plus, Trash2, X } from 'lucide-react';
import { fill, useT } from '../i18n';
import * as L from '../live';

type Field = { name: string; type: string };
type ClassInfo = { file: string; class: string; editable: boolean; reason: string; fields: Field[]; doc: string; bases: string[]; sha: string; names: string[] };
type Plan = {
  diff: string;
  sha: string;
  removed: string[];
  uses: { file: string; line: number; text: string }[];
  object?: { file: string; sha: string; diff: string };
};

const CTYPES = ['c_uint8', 'c_uint16', 'c_uint32', 'c_uint64', 'c_int8', 'c_int16', 'c_int32', 'c_int64', 'c_float', 'c_double', 'c_bool', 'c_char'];
const input =
  'w-full px-2 py-1 font-mono text-[11px] rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white';
const small = 'p-1 rounded text-slate-400 hover:text-sky-500 disabled:opacity-30';

export type EditTarget =
  | { mode: 'edit'; file: string; cls: string }
  | { mode: 'add'; files: string[]; families: string[]; objectFiles: string[] };

export function MessageEditor({ target, locked, onClose, onWritten }: { target: EditTarget; locked: boolean; onClose: () => void; onWritten: (text: string) => void }) {
  const t = useT();
  const tt = (s: string, v: Record<string, string | number>) => fill(t(s), v);
  const [info, setInfo] = useState<ClassInfo | null>(null);
  const [fields, setFields] = useState<Field[]>([{ name: '', type: 'c_uint16' }]);
  const [doc, setDoc] = useState('');
  const [file, setFile] = useState(target.mode === 'add' ? target.files[0] ?? '' : target.file);
  const [cls, setCls] = useState(target.mode === 'edit' ? target.cls : '');
  const [base, setBase] = useState(target.mode === 'add' ? target.families[0] ?? '' : '');
  const [obj, setObj] = useState({ on: false, file: target.mode === 'add' ? target.objectFiles[0] ?? target.files[0] ?? '' : '', name: '', args: '' });
  const [plan, setPlan] = useState<Plan | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const readClass = async (f: string, c: string) => {
    try {
      const r = await L.api<ClassInfo>('messages/class', { file: f, class: c });
      setInfo(r);
      if (target.mode === 'edit') {
        setFields(r.fields.map((x) => ({ ...x })));
        setDoc(r.doc);
      }
    } catch (e) {
      setError((e as Error).message);
    }
  };
  useEffect(() => {
    if (target.mode === 'edit') readClass(target.file, target.cls);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const change = (fn: () => void) => {
    fn();
    setPlan(null);
  };
  const body = () =>
    target.mode === 'edit'
      ? { op: 'edit', file, class: cls, fields, doc }
      : { op: 'add', file, class: cls.trim(), base, fields, doc, object: obj.on ? { file: obj.file, name: obj.name.trim(), args: obj.args } : null };

  const call = async (dry: boolean) => {
    setBusy(true);
    setError('');
    try {
      if (dry) setPlan(await L.api<Plan>('messages/edit', { ...body(), dry_run: true }));
      else {
        const r = await L.api<{ written: string[] }>('messages/edit', { ...body(), dry_run: false, sha: plan?.sha, object_sha: plan?.object?.sha ?? '' });
        onWritten(tt('Yazıldı: {f} (eski hâli <logs>/.source-backup)', { f: r.written.join(', ') }));
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const readOnly = target.mode === 'edit' && info != null && !info.editable;
  const known = [...CTYPES, ...(info?.names ?? [])];

  return (
    <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-6" onClick={onClose}>
      <div className="w-[760px] max-h-full overflow-auto rounded-lg bg-white dark:bg-[#131A27] border border-slate-200 dark:border-slate-700 p-4 space-y-3 text-xs" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center">
          <div className="font-semibold text-sm text-slate-900 dark:text-white">
            {target.mode === 'edit' ? tt('{c} mesajını düzenle', { c: target.cls }) : t('Yeni mesaj')}
          </div>
          <div className="flex-1" />
          <button type="button" onClick={onClose} className={small}>
            <X className="w-4 h-4" />
          </button>
        </div>

        {readOnly && (
          <div className="rounded border border-amber-300/60 bg-amber-50 dark:bg-amber-500/10 p-2 text-amber-800 dark:text-amber-300">
            {tt('Bu sınıf kodda düzenlenir: {r}. Arayüz yalnızca düz _fields_ listesi olan sınıfları değiştirir.', { r: info!.reason })}
          </div>
        )}

        {target.mode === 'add' && (
          <div className="grid grid-cols-3 gap-2">
            <label className="block">
              <span className="text-[10px] font-mono text-slate-400">{t('sınıf adı')}</span>
              <input className={input} value={cls} placeholder="status_msg" onChange={(e) => change(() => setCls(e.target.value.trim()))} />
            </label>
            <label className="block">
              <span className="text-[10px] font-mono text-slate-400">{t('aile (header)')}</span>
              <input className={input} list="asl-msg-families" value={base} onChange={(e) => change(() => setBase(e.target.value.trim()))} />
              <datalist id="asl-msg-families">
                {target.families.map((f) => (
                  <option key={f} value={f} />
                ))}
              </datalist>
            </label>
            <label className="block">
              <span className="text-[10px] font-mono text-slate-400">{t('modül dosyası')}</span>
              <select className={input} value={file} onChange={(e) => change(() => setFile(e.target.value))}>
                {target.files.map((f) => (
                  <option key={f} value={f}>{f}</option>
                ))}
              </select>
            </label>
          </div>
        )}

        <label className="block">
          <span className="text-[10px] font-mono text-slate-400">{t('açıklama (docstring)')}</span>
          <input className={input} value={doc} disabled={readOnly} onChange={(e) => change(() => setDoc(e.target.value))} />
        </label>

        <div className="space-y-1">
          <div className="grid grid-cols-[1fr_1fr_auto] gap-2 text-[10px] font-mono text-slate-400">
            <span>{t('alan')}</span>
            <span>{t('tip')}</span>
            <span />
          </div>
          {fields.map((f, i) => (
            <div key={i} className="grid grid-cols-[1fr_1fr_auto] gap-2 items-center">
              <input className={input} value={f.name} disabled={readOnly} onChange={(e) => change(() => setFields((x) => x.map((y, j) => (j === i ? { ...y, name: e.target.value.trim() } : y))))} />
              <input className={input} list="asl-msg-types" value={f.type} disabled={readOnly} onChange={(e) => change(() => setFields((x) => x.map((y, j) => (j === i ? { ...y, type: e.target.value } : y))))} />
              <div className="flex">
                <button type="button" className={small} disabled={readOnly || i === 0} onClick={() => change(() => setFields((x) => { const y = [...x]; [y[i - 1], y[i]] = [y[i], y[i - 1]]; return y; }))}>
                  <ArrowUp className="w-3 h-3" />
                </button>
                <button type="button" className={small} disabled={readOnly || i === fields.length - 1} onClick={() => change(() => setFields((x) => { const y = [...x]; [y[i + 1], y[i]] = [y[i], y[i + 1]]; return y; }))}>
                  <ArrowDown className="w-3 h-3" />
                </button>
                <button type="button" className={small} disabled={readOnly} onClick={() => change(() => setFields((x) => x.filter((_, j) => j !== i)))}>
                  <Trash2 className="w-3 h-3" />
                </button>
              </div>
            </div>
          ))}
          <datalist id="asl-msg-types">
            {known.map((k) => (
              <option key={k} value={k} />
            ))}
          </datalist>
          {!readOnly && (
            <button type="button" onClick={() => change(() => setFields((x) => [...x, { name: '', type: 'c_uint16' }]))} className="text-sky-600 dark:text-sky-400 hover:underline flex items-center gap-1">
              <Plus className="w-3 h-3" /> {t('alan ekle')}
            </button>
          )}
          <div className="text-[10px] text-slate-400">{t('Tip: c_uint16, c_uint8 * 4 ya da modülde import edilmiş bir tip (CRC16). Header alanları burada yazılmaz, aileden gelir.')}</div>
        </div>

        {target.mode === 'add' && (
          <div className="space-y-1">
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={obj.on} onChange={(e) => change(() => setObj({ ...obj, on: e.target.checked }))} />
              {t('Bir nesne de yaz (instances)')}
            </label>
            {obj.on && (
              <div className="grid grid-cols-3 gap-2">
                <select className={input} value={obj.file} onChange={(e) => change(() => setObj({ ...obj, file: e.target.value }))}>
                  {Array.from(new Set([...target.objectFiles, ...target.files])).map((f) => (
                    <option key={f} value={f}>{f}</option>
                  ))}
                </select>
                <input className={input} placeholder={t('nesne adı')} value={obj.name} onChange={(e) => change(() => setObj({ ...obj, name: e.target.value.trim() }))} />
                <input className={input} placeholder="0x0001, 0x0002, 0x0050" value={obj.args} onChange={(e) => change(() => setObj({ ...obj, args: e.target.value }))} />
              </div>
            )}
          </div>
        )}

        {plan && (
          <div className="space-y-2">
            <pre className="max-h-56 overflow-auto p-2 rounded bg-slate-900 text-[10px] text-slate-200 whitespace-pre">{plan.diff + (plan.object?.diff ?? '')}</pre>
            {plan.removed.length > 0 && (
              <div className="rounded border border-amber-300/60 bg-amber-50 dark:bg-amber-500/10 p-2 space-y-1">
                <div className="text-amber-800 dark:text-amber-300">
                  {tt('Kaldırılan ya da adı değişen alan: {f}. Bu adı kullanan satırlar (değiştirilmez, yalnızca listelenir):', { f: plan.removed.join(', ') })}
                </div>
                {plan.uses.length === 0 && <div className="text-slate-500">{t('Kullanan satır bulunmadı.')}</div>}
                {plan.uses.map((u, i) => (
                  <div key={i} className="font-mono text-[10px] text-slate-600 dark:text-slate-300 truncate">
                    {u.file}:{u.line} · {u.text}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
        {error && <div className="text-rose-500 break-words">{error}</div>}
        {locked && <div className="text-amber-500">{t('Bench açıkken ya da koşu sürerken dosyalar kilitli; önizleyebilirsin, yazmak için Bench\'i kapat.')}</div>}
        {!readOnly && (
          <div className="flex gap-2">
            <button type="button" disabled={busy || (target.mode === 'add' && !cls.trim())} onClick={() => call(true)}
              className="px-3 py-1.5 rounded border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200">
              {t('Önizle')}
            </button>
            <button type="button" disabled={busy || locked || !plan} onClick={() => call(false)}
              className="px-3 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-white font-medium disabled:opacity-50">
              {t('Yaz')}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
