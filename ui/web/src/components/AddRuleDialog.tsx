import React, { useEffect, useMemo, useState } from 'react';
import { ShieldCheck, X } from 'lucide-react';
import * as L from '../live';
import { TestCaseSpec } from '../types/bench';
import { fill, useT } from '../i18n';

type Data = Record<string, any>;

interface MessageClass {
  name: string;
  module: string;
  fields: { name: string; own: boolean }[];
}

const KINDS: { kind: string; text: string }[] = [
  { kind: 'Range', text: 'low <= alan <= high' },
  { kind: 'InList', text: 'alan izin verilen değerlerden biri' },
  { kind: 'Counter', text: 'alan her pakette step kadar artar' },
  { kind: 'Periodic', text: 'mesaj her period saniyede gelir' },
  { kind: 'NotReceived', text: 'mesaj gelmez' },
  { kind: 'ReceivedWithin', text: 'mesaj seconds içinde gelir' },
];

const input =
  'w-full px-2 py-1 font-mono text-[11px] rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#0B0F17] text-slate-800 dark:text-slate-200';

/**
 * Rules → Kural ekle (canlı proje): kural kod olarak yazılır (ör. Range(status, "mode", 0, 3)): projenin ortak
 * kurallarına ([tool.asl] rules fonksiyonunun listesine), bir suite'in ya da bir testin @rules'ına. Önce fark
 * gösterilir, onaylanınca yazılır (eski dosya yedeklenir). @rule fonksiyonları kodda yazılır.
 */
export const AddRuleDialog: React.FC<{
  tests: TestCaseSpec[];
  commonSpec?: string;
  onClose: () => void;
  onWritten: (path: string) => void;
}> = ({ tests, commonSpec, onClose, onWritten }) => {
  const t = useT();
  const [classes, setClasses] = useState<MessageClass[]>([]);
  useEffect(() => {
    L.api<{ classes: MessageClass[] }>('messages').then((m) => setClasses(m.classes || [])).catch(() => setClasses([]));
  }, []);

  const [kind, setKind] = useState('Range');
  const [msgKey, setMsgKey] = useState(''); // "module:Class" ya da "signal:<ad>"
  const [signal, setSignal] = useState('');
  const [p, setP] = useState<Data>({ field: '', low: '', high: '', values: '', step: '1', wrap: '', period: '0.1', tolerance: '0.2', seconds: '0.5' });
  const [name, setName] = useState('');
  const [severity, setSeverity] = useState('');
  const [target, setTarget] = useState<'common' | 'suite' | 'test'>(commonSpec ? 'common' : 'test');
  const [testId, setTestId] = useState('');
  const [suiteKey, setSuiteKey] = useState('');
  const [plan, setPlan] = useState<{ diff: string; sha: string; path: string; expr: string } | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const cls = classes.find((c) => `${c.module}:${c.name}` === msgKey);
  const needsField = ['Range', 'InList', 'Counter'].includes(kind);
  const suites = useMemo(() => {
    const m = new Map<string, { file: string; cls: string }>();
    tests.forEach((x) => {
      const a = (x as any).asl;
      if (a?.class) m.set(`${a.file}::${a.class}`, { file: a.file, cls: a.class });
    });
    return Array.from(m.entries());
  }, [tests]);

  const rule = (): Data => ({
    kind,
    ...(msgKey === 'signal' ? { signal } : { message: cls ? { cls: cls.name, module: cls.module } : {} }),
    ...p,
    name,
    severity,
  });
  const where = (): Data => {
    if (target === 'test') {
      const a = (tests.find((x) => x.id === testId) as any)?.asl;
      return { path: a?.file || '', cls: a?.class || '', func: String(a?.name || '').split('[')[0] };
    }
    if (target === 'suite') {
      const s = suites.find(([k]) => k === suiteKey)?.[1];
      return { path: s?.file || '', cls: s?.cls || '' };
    }
    return {};
  };

  const preview = async () => {
    setBusy(true);
    setError('');
    setPlan(null);
    try {
      const r = await L.api<{ diff: string; sha: string; path: string; expr: string }>('rules/add', { target, rule: rule(), ...where(), dry_run: true });
      setPlan(r);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const write = async () => {
    if (!plan) return;
    setBusy(true);
    setError('');
    try {
      const r = await L.api<{ path: string }>('rules/add', { target, rule: rule(), ...where(), dry_run: false, sha: plan.sha });
      onWritten(r.path);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  // a change in the form makes the diff stale
  useEffect(() => setPlan(null), [kind, msgKey, signal, JSON.stringify(p), name, severity, target, testId, suiteKey]);

  const set = (k: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setP({ ...p, [k]: e.target.value });
  const field = (label: string, k: string, placeholder = '') => (
    <label className="block">
      <span className="block text-[10px] font-mono text-slate-400 mb-0.5">{label}</span>
      <input className={input} value={p[k]} onChange={set(k)} placeholder={placeholder} />
    </label>
  );

  return (
    <div className="fixed inset-0 z-50 bg-slate-950/60 flex items-center justify-center p-4" onClick={onClose}>
      <div
        className="w-full max-w-2xl max-h-[90vh] flex flex-col rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] shadow-2xl text-xs"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 flex items-center gap-2">
          <ShieldCheck className="w-4 h-4 text-sky-500" />
          <span className="text-sm font-semibold text-slate-900 dark:text-white">{t('Kural ekle')}</span>
          <span className="text-[11px] text-slate-400">{t('kod olarak yazılır, önce fark gösterilir')}</span>
          <button type="button" onClick={onClose} className="ml-auto text-slate-400 hover:text-slate-200">
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="flex-1 overflow-auto p-4 space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <label className="block">
              <span className="block text-[10px] font-mono text-slate-400 mb-0.5">{t('Tür')}</span>
              <select className={input} value={kind} onChange={(e) => setKind(e.target.value)}>
                {KINDS.map((k) => (
                  <option key={k.kind} value={k.kind}>
                    {k.kind} · {t(k.text)}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="block text-[10px] font-mono text-slate-400 mb-0.5">{t('Mesaj')}</span>
              <select className={input} value={msgKey} onChange={(e) => setMsgKey(e.target.value)}>
                <option value="">{classes.length ? t('— seçin —') : t('(mesaj sınıfı bulunamadı: Bench → Mesajlar)')}</option>
                {classes.map((c) => (
                  <option key={`${c.module}:${c.name}`} value={`${c.module}:${c.name}`}>
                    {c.name} · {c.module}
                  </option>
                ))}
                <option value="signal">{t("sinyal adı (variant'lı proje)")}</option>
              </select>
            </label>
          </div>
          {msgKey === 'signal' && (
            <label className="block">
              <span className="block text-[10px] font-mono text-slate-400 mb-0.5">{t('Sinyal grubu')}</span>
              <input className={input} value={signal} onChange={(e) => setSignal(e.target.value)} placeholder="status" />
            </label>
          )}
          <div className="grid grid-cols-3 gap-3">
            {needsField &&
              (cls ? (
                <label className="block">
                  <span className="block text-[10px] font-mono text-slate-400 mb-0.5">{t('Alan')}</span>
                  <select className={input} value={p.field} onChange={set('field')}>
                    <option value="">{t('— seçin —')}</option>
                    {cls.fields.map((f) => (
                      <option key={f.name} value={f.name}>
                        {f.name}
                        {f.own ? '' : ' (header)'}
                      </option>
                    ))}
                  </select>
                </label>
              ) : (
                field(t('Alan'), 'field', 'mode')
              ))}
            {kind === 'Range' && field('low', 'low', '0')}
            {kind === 'Range' && field('high', 'high', '100')}
            {kind === 'InList' && field(t('değerler (virgülle)'), 'values', '0, 1, 2')}
            {kind === 'Counter' && field('step', 'step', '1')}
            {kind === 'Counter' && field('wrap', 'wrap', '256')}
            {kind === 'Periodic' && field(t('period (s)'), 'period', '0.1')}
            {kind === 'Periodic' && field(t('tolerans (oran)'), 'tolerance', '0.2')}
            {kind === 'ReceivedWithin' && field(t('süre (s)'), 'seconds', '0.5')}
          </div>
          <div className="grid grid-cols-2 gap-3">
            <label className="block">
              <span className="block text-[10px] font-mono text-slate-400 mb-0.5">{t('Ad (isteğe bağlı)')}</span>
              <input className={input} value={name} onChange={(e) => setName(e.target.value)} placeholder="mode_range" />
            </label>
            <label className="block">
              <span className="block text-[10px] font-mono text-slate-400 mb-0.5">severity</span>
              <select className={input} value={severity} onChange={(e) => setSeverity(e.target.value)}>
                <option value="">{t('kuralın varsayılanı')}</option>
                <option value="fail">fail</option>
                <option value="error">error</option>
                <option value="warn">warn</option>
              </select>
            </label>
          </div>
          <div className="rounded border border-slate-200 dark:border-slate-800 p-3 space-y-2">
            <div className="text-[11px] font-semibold text-slate-700 dark:text-slate-200">{t('Nereye')}</div>
            <div className="flex flex-wrap gap-4">
              <label className={`flex items-center gap-1.5 ${commonSpec ? '' : 'opacity-50'}`} title={commonSpec ? commonSpec : t('[tool.asl] rules yok')}>
                <input type="radio" disabled={!commonSpec} checked={target === 'common'} onChange={() => setTarget('common')} />
                {t('ortak (her test)')}
              </label>
              <label className="flex items-center gap-1.5">
                <input type="radio" checked={target === 'suite'} onChange={() => setTarget('suite')} />
                {t('suite (sınıfın testleri)')}
              </label>
              <label className="flex items-center gap-1.5">
                <input type="radio" checked={target === 'test'} onChange={() => setTarget('test')} />
                {t('tek test')}
              </label>
            </div>
            {target === 'common' && <div className="text-[11px] text-slate-500 font-mono">[tool.asl] rules = {commonSpec}</div>}
            {target === 'suite' && (
              <select className={input} value={suiteKey} onChange={(e) => setSuiteKey(e.target.value)}>
                <option value="">{t('— suite seçin —')}</option>
                {suites.map(([k]) => (
                  <option key={k} value={k}>
                    {k}
                  </option>
                ))}
              </select>
            )}
            {target === 'test' && (
              <select className={input} value={testId} onChange={(e) => setTestId(e.target.value)}>
                <option value="">{t('— test seçin —')}</option>
                {tests.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.id}
                  </option>
                ))}
              </select>
            )}
          </div>
          {error && <div className="text-[11px] text-rose-500 whitespace-pre-wrap">{error}</div>}
          {plan && (
            <div className="space-y-1">
              <div className="text-[11px] text-slate-500">
                {fill(t('{p} dosyasına yazılacak:'), { p: plan.path })} <span className="font-mono text-emerald-500">{plan.expr}</span>
              </div>
              <pre className="max-h-64 overflow-auto rounded border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0B0F17] p-2 text-[11px] font-mono whitespace-pre">
                {plan.diff.split('\n').map((l, i) => (
                  <div key={i} className={l.startsWith('+') && !l.startsWith('+++') ? 'text-emerald-500' : l.startsWith('-') && !l.startsWith('---') ? 'text-rose-500' : 'text-slate-500'}>
                    {l || ' '}
                  </div>
                ))}
              </pre>
            </div>
          )}
        </div>
        <div className="px-4 py-3 border-t border-slate-200 dark:border-slate-800 flex items-center gap-2">
          <span className="text-[11px] text-slate-400">{t('Eski dosya <logs>/.source-backup klasörüne yedeklenir. Koşu ya da Bench açıkken yazılmaz.')}</span>
          <button type="button" disabled={busy} onClick={preview} className="ml-auto px-3 py-1.5 rounded border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 disabled:opacity-50">
            {t('Farkı göster')}
          </button>
          <button type="button" disabled={busy || !plan} onClick={write} className="px-3 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-white font-medium disabled:opacity-50">
            {t('Yaz')}
          </button>
        </div>
      </div>
    </div>
  );
};

export default AddRuleDialog;
