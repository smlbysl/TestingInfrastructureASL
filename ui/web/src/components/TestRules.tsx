import React, { useMemo, useState } from 'react';
import { ChevronDown, ChevronRight, ShieldCheck } from 'lucide-react';
import type { ServerRule, ServerRules } from '../live';
import { TestCaseSpec } from '../types/bench';
import { fill, useT } from '../i18n';

type Source = 'default' | 'project' | 'variant' | 'test';

interface Row {
  rule: ServerRule;
  source: Source;
  absent: boolean;
  hits: { step: string; stepTitle: string; reason: string; result: string; timeSec: number }[];
}

/**
 * Tests & Steps: bu testte geçerli kurallar (Bench'in varsayılanları, projenin ortak kuralları, variant'ın kendi
 * kuralları, testin / sınıfının @rules'ı) ve son koşudaki sonuçları: ihlal yoksa geçti, varsa hangi adımda, neden.
 * İhlaller koşunun results.jsonl'inden (test bitince) gelir; kuralların tanımı kodda kalır.
 */
export const TestRules: React.FC<{
  test: TestCaseSpec;
  info: ServerRules | null;
  variant: string;
  onShowInTrace?: (timeSec: number) => void;
}> = ({ test, info, variant, onShowInTrace }) => {
  const t = useT();
  const [open, setOpen] = useState(true);
  const ran = ['passed', 'FAILED', 'ERROR'].includes(test.status);

  const rows = useMemo<Row[]>(() => {
    const own = info?.variants?.[variant];
    const hitsOf = (key: string) => {
      const out: Row['hits'] = [];
      for (const s of test.steps) {
        for (const c of s.checks) {
          if (c.logic === 'rule' && c.what === `RULE ${key}`)
            out.push({ step: s.label || String(s.index), stepTitle: s.title, reason: c.actual, result: c.result, timeSec: c.timeSec });
        }
      }
      return out;
    };
    const mk = (rule: ServerRule, source: Source): Row => ({
      rule,
      source,
      absent: !!(rule.signal && own?.absent.includes(rule.signal)),
      hits: hitsOf(rule.key),
    });
    const testRules = (((test as any).asl?.rule_info || []) as ServerRule[]).map((r) => mk(r, 'test'));
    const out = [
      ...(info?.defaults || []).map((r) => mk(r, 'default')),
      ...(info?.common || []).map((r) => mk(r, 'project')),
      ...(own?.rules || []).map((r) => mk(r, 'variant')),
      ...testRules,
    ];
    // results.jsonl'de olup listede olmayan kural (ör. testin içinde bench.rules.add ile eklenen)
    const known = new Set(out.map((r) => r.rule.key));
    const extra = new Map<string, Row>();
    for (const s of test.steps)
      for (const c of s.checks) {
        const key = c.logic === 'rule' ? c.what.replace(/^RULE /, '') : '';
        if (key && !known.has(key) && !extra.has(key))
          extra.set(key, mk({ key, name: key, group: '', severity: c.expected, kind: 'bench.rules.add', condition: t('testin içinde eklenmiş') }, 'test'));
      }
    return [...out, ...extra.values()];
  }, [test, info, variant]);

  const sourceLabel: Record<Source, string> = {
    default: t('varsayılan'),
    project: t('proje'),
    variant: `variant ${variant}`,
    test: '@rules',
  };
  const broken = rows.filter((r) => r.hits.some((h) => h.result !== 'WARN')).length;

  return (
    <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131A27] overflow-hidden">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="w-full px-3 py-2 flex items-center gap-2 text-xs font-semibold text-slate-800 dark:text-slate-100 bg-slate-50 dark:bg-[#161F30] border-b border-slate-200 dark:border-slate-800"
      >
        {open ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
        <ShieldCheck className="w-3.5 h-3.5 text-sky-500" />
        {fill(t('Bu testte geçerli kurallar ({n})'), { n: rows.length })}
        <span className={`ml-auto font-mono text-[11px] ${broken ? 'text-rose-500' : ran ? 'text-emerald-500' : 'text-slate-400'}`}>
          {!ran ? t('koşulmadı') : broken ? fill(t('{n} kuralda ihlal'), { n: broken }) : t('ihlal yok')}
        </span>
      </button>
      {open && (
        <table className="w-full text-[11px]">
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
            {rows.length === 0 && (
              <tr>
                <td className="px-3 py-2 text-slate-400">{info ? t('Kural yok.') : t('Kurallar okunuyor…')}</td>
              </tr>
            )}
            {rows.map((r, i) => (
              <tr key={`${r.source}:${r.rule.key}:${i}`} className={r.absent ? 'opacity-50' : ''}>
                <td className="px-3 py-1.5 align-top w-24 text-slate-400">{sourceLabel[r.source]}</td>
                <td className="px-2 py-1.5 align-top">
                  <div className="font-mono text-slate-800 dark:text-slate-100">{r.rule.key}</div>
                  <div className="text-slate-500 dark:text-slate-400">
                    {r.rule.condition}
                    <span className="ml-1.5 text-slate-400">· {r.rule.severity}</span>
                  </div>
                </td>
                <td className="px-3 py-1.5 align-top text-right w-[45%]">
                  {r.absent ? (
                    <span className="text-slate-400">{t("bu variant'ta yok")}</span>
                  ) : r.hits.length ? (
                    <div className="space-y-0.5">
                      {r.hits.map((h, j) => (
                        <div key={j} className={h.result === 'WARN' ? 'text-amber-500' : 'text-rose-500'}>
                          <button
                            type="button"
                            disabled={!onShowInTrace}
                            onClick={() => onShowInTrace?.(h.timeSec)}
                            className="font-mono hover:underline disabled:no-underline"
                            title={t("Trace'te göster")}
                          >
                            {fill(t('adım {s}'), { s: h.step })}
                          </button>
                          <span className="text-slate-500 dark:text-slate-400"> · {h.reason}</span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <span className={ran ? 'text-emerald-500' : 'text-slate-400'}>{ran ? t('✔ ihlal yok') : '—'}</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
};

export default TestRules;
