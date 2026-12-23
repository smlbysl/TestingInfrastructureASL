/**
 * Bench → kanal → Adaptör filtresi (canlı, açık Bench'te). Worker'ın `filter` komutu: get / set / clear.
 * Filtre gruplardan oluşur: gruplar VEYA, bir grubun (bayt konumu, değer) çiftleri VE. Yalnızca filtresi olan
 * adaptörler (HttpCom) kabul eder; diğerleri "filters not supported" der.
 */
import { useEffect, useState } from 'react';
import { Plus, Trash2, X } from 'lucide-react';
import { fill, useT } from '../i18n';
import * as L from '../live';

type Entry = { pos: string; value: string };
type Answer = { channel: string; kind: string; groups: [number, number][][] };

const hex = (n: number) => `0x${n.toString(16).toUpperCase().padStart(2, '0')}`;
const num = (s: string) => {
  const v = s.trim().toLowerCase().startsWith('0x') ? parseInt(s.trim(), 16) : Number(s.trim());
  if (!Number.isInteger(v) || v < 0) throw new Error(s);
  return v;
};

const input =
  'w-16 px-1.5 py-1 font-mono text-[11px] rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white';

export function AdapterFilterBox({ channel, benchOpen, locked }: { channel: string; benchOpen: boolean; locked: boolean }) {
  const t = useT();
  const [kind, setKind] = useState('NONE');
  const [groups, setGroups] = useState<Entry[][]>([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [unsupported, setUnsupported] = useState(false);

  const take = (a: Answer) => {
    setKind(a.kind);
    setGroups(a.groups.map((g) => g.map(([p, v]) => ({ pos: String(p), value: hex(v) }))));
  };

  const cmd = async (body: Record<string, unknown>) => {
    setBusy(true);
    setError('');
    try {
      take(await L.api<Answer>('bench/cmd', { cmd: 'filter', channel, ...body }));
      setUnsupported(false);
    } catch (e) {
      const m = String((e as Error).message || e);
      if (/not supported/i.test(m)) setUnsupported(true);
      else setError(m);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    setGroups([]);
    setKind('NONE');
    setUnsupported(false);
    setError('');
    if (benchOpen) cmd({ op: 'get' });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [channel, benchOpen]);

  const apply = () => {
    try {
      const g = groups.map((grp) => grp.map((e) => [num(e.pos), num(e.value)]));
      cmd({ op: 'set', kind: kind === 'NONE' ? 'INCLUSIVE' : kind, groups: g });
    } catch (e) {
      setError(fill(t('Geçersiz sayı: {v} (ondalık ya da 0x.. yazın)'), { v: (e as Error).message }));
    }
  };

  return (
    <div className="pt-3 border-t border-slate-200 dark:border-slate-800 space-y-2">
      <div className="font-semibold text-slate-800 dark:text-slate-200">{t('Adaptör Filtresi')}</div>
      {!benchOpen ? (
        <div className="text-slate-400">
          {t("Filtre açık Bench'te adaptöre yazılır. Testte kodla: bench.adapters.set_filter(kanal, [[(bayt, değer)]]) ya da add_filter(mesaj).")}
        </div>
      ) : unsupported ? (
        <div className="text-slate-400">{t('Bu kanalın adaptörü filtre desteklemiyor (yalnızca HttpCom ve sim).')}</div>
      ) : (
        <>
          <div className="grid grid-cols-3 gap-1 p-1 bg-slate-100 dark:bg-[#0B0F17] rounded-md">
            {['NONE', 'INCLUSIVE', 'EXCLUSIVE'].map((m) => (
              <button
                key={m}
                type="button"
                disabled={locked || busy}
                onClick={() => (m === 'NONE' ? cmd({ op: 'clear' }) : setKind(m))}
                className={`py-1 text-[11px] font-mono rounded transition-colors ${
                  kind === m ? 'bg-white dark:bg-[#192233] text-slate-900 dark:text-white shadow-xs' : 'text-slate-500'
                }`}
              >
                {m}
              </button>
            ))}
          </div>
          {kind !== 'NONE' && (
            <div className="space-y-2">
              {groups.map((grp, gi) => (
                <div key={gi} className="p-2 rounded border border-slate-200 dark:border-slate-800 space-y-1">
                  <div className="flex items-center justify-between text-[10px] font-mono text-slate-400">
                    <span>G{gi + 1} {t('(hepsi tutmalı)')}</span>
                    <button type="button" disabled={locked} onClick={() => setGroups((g) => g.filter((_, i) => i !== gi))} className="hover:text-rose-500">
                      <Trash2 className="w-3 h-3" />
                    </button>
                  </div>
                  {grp.map((e, ei) => (
                    <div key={ei} className="flex items-center gap-1.5 font-mono text-[11px]">
                      <span className="text-slate-400">[</span>
                      <input className={input} value={e.pos} disabled={locked}
                        onChange={(ev) => setGroups((g) => g.map((x, i) => (i !== gi ? x : x.map((y, j) => (j === ei ? { ...y, pos: ev.target.value } : y)))))} />
                      <span className="text-slate-400">] ==</span>
                      <input className={input} value={e.value} disabled={locked}
                        onChange={(ev) => setGroups((g) => g.map((x, i) => (i !== gi ? x : x.map((y, j) => (j === ei ? { ...y, value: ev.target.value } : y)))))} />
                      <button type="button" disabled={locked} onClick={() => setGroups((g) => g.map((x, i) => (i !== gi ? x : x.filter((_, j) => j !== ei))))} className="text-slate-400 hover:text-rose-500">
                        <X className="w-3 h-3" />
                      </button>
                    </div>
                  ))}
                  <button type="button" disabled={locked} onClick={() => setGroups((g) => g.map((x, i) => (i === gi ? [...x, { pos: '0', value: '0x00' }] : x)))}
                    className="text-[11px] text-sky-600 dark:text-sky-400 hover:underline flex items-center gap-1">
                    <Plus className="w-3 h-3" /> {t('bayt koşulu')}
                  </button>
                </div>
              ))}
              <button type="button" disabled={locked} onClick={() => setGroups((g) => [...g, [{ pos: '0', value: '0x00' }]])}
                className="w-full py-1.5 rounded border border-dashed border-slate-300 dark:border-slate-700 text-slate-500 hover:border-sky-500 hover:text-sky-500">
                {t('+ Filtre Grubu')}
              </button>
              <button type="button" disabled={locked || busy || !groups.length} onClick={apply}
                className="w-full py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-white font-medium disabled:opacity-50">
                {busy ? t('Yazılıyor…') : t('Adaptöre yaz')}
              </button>
            </div>
          )}
          <div className="text-[10px] text-slate-400">{t('Bench kapanana kadar geçerli; Bench içindeki bir test değiştirirse test sonunda geri alınır.')}</div>
        </>
      )}
      {error && <div className="text-rose-500 break-words">{error}</div>}
    </div>
  );
}
