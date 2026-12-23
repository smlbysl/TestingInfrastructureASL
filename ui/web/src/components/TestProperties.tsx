import React, { useEffect, useRef, useState } from 'react';
import { AlertTriangle, CheckCircle2, ExternalLink, Layers, Pencil } from 'lucide-react';
import { DecoratorEditor } from './DecoratorEditor';
import { TestCaseSpec } from '../types/bench';
import { fill, useT } from '../i18n';

/** Projede tanımlı ön koşullar ve olaylar (@precondition_def / @event_def). */
export interface DefinedConditions {
  preconditions: string[];
  events: { name: string; requires: string; until: string; timeout: number | null }[];
}

interface Props {
  test: TestCaseSpec;
  tests: TestCaseSpec[];
  conditions?: DefinedConditions;
  projectRoot?: string;
  onSelect: (id: string) => void;
  /** Koşu ya da Bench sürüyor: dosya yazılmaz. */
  locked?: boolean;
  /** Dekoratörler yazıldı: testler yeniden toplanır. */
  onSaved?: () => void;
  /** Sağ tık → Testi / Suite'i düzenle (n her istekte artar). */
  editRequest?: { kind: 'test' | 'suite'; n: number } | null;
}

const SPEC_ORDER = ['id', 'requirements', 'description', 'type', 'priority'];

const show = (v: unknown) => (Array.isArray(v) ? v.join(', ') : v === null || v === undefined ? '' : String(v));

const Badge: React.FC<{ kind: 'class' | 'test' | 'both' }> = ({ kind }) => {
  const t = useT();
  const cls =
    kind === 'test'
      ? 'bg-sky-500/10 text-sky-600 dark:text-sky-300 border-sky-500/30'
      : kind === 'class'
        ? 'bg-violet-500/10 text-violet-600 dark:text-violet-300 border-violet-500/30'
        : 'bg-amber-500/10 text-amber-600 dark:text-amber-300 border-amber-500/30';
  const label = kind === 'test' ? t('test') : kind === 'class' ? t('suite') : t('test, suite\'i ezer');
  return <span className={`px-1.5 py-px rounded border text-[10px] whitespace-nowrap ${cls}`}>{label}</span>;
};

const Section: React.FC<{ title: string; children: React.ReactNode }> = ({ title, children }) => (
  <div className="pt-3 border-t border-slate-200 dark:border-slate-800 space-y-2">
    <div className="font-semibold text-slate-800 dark:text-slate-200">{title}</div>
    {children}
  </div>
);

const Empty: React.FC<{ text: string }> = ({ text }) => <div className="text-[11px] text-slate-400 italic">{text}</div>;

/** Canlı modda bir testin ve suite'inin koddaki özellikleri (salt okunur). */
export const TestProperties: React.FC<Props> = ({ test, tests, conditions, projectRoot, onSelect, locked = false, onSaved, editRequest }) => {
  const [editing, setEditing] = useState<null | 'test' | 'suite'>(null);
  const handled = useRef(editRequest?.n ?? 0);     // yeniden kurulunca eski istek tekrar açmasın
  useEffect(() => {
    if (editRequest && editRequest.n !== handled.current && !locked) setEditing(editRequest.kind);
    handled.current = editRequest?.n ?? 0;
  }, [editRequest?.n]);
  const t = useT();
  const tt = (x: string, v: Record<string, string | number>) => fill(t(x), v);
  const a = test.asl || {};
  const own: Record<string, any> = a.spec_own || {};
  const fromClass: Record<string, any> = a.spec_class || {};
  const merged: Record<string, any> = a.spec || {};
  const keys = [...SPEC_ORDER.filter((k) => k in merged), ...Object.keys(merged).filter((k) => !SPEC_ORDER.includes(k)).sort()];
  const suiteTests = a.class ? tests.filter((x) => x.file === test.file && x.className === test.className) : [];
  const event = conditions?.events.find((e) => e.name === a.event);
  const pcDefined = !a.precondition || !conditions || conditions.preconditions.includes(a.precondition);
  const href = projectRoot ? `vscode://file/${projectRoot.replace(/\\/g, '/')}/${test.file}${test.line ? `:${test.line}` : ''}` : '';

  return (
    <div className="flex-1 overflow-y-auto p-4 space-y-4 text-xs">
      <div className="space-y-1">
        <div className="font-mono text-[11px] text-slate-500 dark:text-slate-400 break-all">
          {test.file}
          {test.line ? `:${test.line}` : ''}
        </div>
        <div className="font-mono text-[12px] text-slate-900 dark:text-white break-all">
          {a.class ? `${a.class}.` : ''}
          {a.name || test.name}
        </div>
        <div className="flex flex-wrap items-center gap-3">
          {href && (
            <a href={href} className="inline-flex items-center gap-1 text-[11px] text-sky-600 dark:text-sky-400 hover:underline">
              <ExternalLink className="w-3 h-3" /> {t("VS Code'da aç")}
            </a>
          )}
          {onSaved && (
            <button type="button" onClick={() => setEditing('test')} className="inline-flex items-center gap-1 text-[11px] text-sky-600 dark:text-sky-400 hover:underline">
              <Pencil className="w-3 h-3" /> {t('Testi düzenle')}
            </button>
          )}
          {onSaved && a.class && (
            <button type="button" onClick={() => setEditing('suite')} className="inline-flex items-center gap-1 text-[11px] text-sky-600 dark:text-sky-400 hover:underline">
              <Pencil className="w-3 h-3" /> {t("Suite'i düzenle")}
            </button>
          )}
        </div>
      </div>
      {editing && (
        <DecoratorEditor
          path={test.file}
          cls={a.class || ''}
          func={editing === 'test' ? String(a.name || test.name).split('[')[0] : ''}
          locked={locked}
          onClose={() => setEditing(null)}
          onSaved={onSaved!}
        />
      )}

      <Section title="@spec">
        {keys.length ? (
          <table className="w-full text-[11px]">
            <tbody>
              {keys.map((k) => {
                const kind = k in own && k in fromClass ? 'both' : k in own ? 'test' : 'class';
                return (
                  <tr key={k} className="align-top border-b border-slate-100 dark:border-slate-800/60 last:border-0">
                    <td className="py-1 pr-2 font-mono text-slate-400 whitespace-nowrap">{k}</td>
                    <td className="py-1 pr-2 text-slate-900 dark:text-white break-words">{show(merged[k]) || <span className="text-slate-400">—</span>}</td>
                    <td className="py-1 text-right">
                      <Badge kind={kind} />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        ) : (
          <Empty text={t('Bu testte @spec yok.')} />
        )}
      </Section>

      <Section title={t('Ön koşul (@precondition)')}>
        {a.precondition ? (
          <div className="flex items-center gap-2 px-2.5 py-1.5 rounded border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0B0F17] font-mono text-[11px] text-slate-700 dark:text-slate-200">
            {pcDefined ? <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500" /> : <AlertTriangle className="w-3.5 h-3.5 text-amber-500" />}
            {a.precondition}
            {!pcDefined && <span className="ml-auto font-sans text-amber-600 dark:text-amber-300">{t('tanımlı değil')}</span>}
          </div>
        ) : (
          <Empty text={t('Yok')} />
        )}
      </Section>

      <Section title={t('Olay (@after_event)')}>
        {a.event ? (
          <div className="px-2.5 py-1.5 rounded border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0B0F17] text-[11px] space-y-1">
            <div className="font-mono text-slate-700 dark:text-slate-200">{a.event}</div>
            {event ? (
              <div className="grid grid-cols-[auto_1fr] gap-x-2 text-slate-500 dark:text-slate-400">
                <span>requires</span>
                <span className="font-mono">{event.requires || '—'}</span>
                <span>until</span>
                <span className="font-mono">{event.until || '—'}</span>
                <span>timeout</span>
                <span className="font-mono">{event.timeout ?? '—'}</span>
              </div>
            ) : (
              <div className="text-amber-600 dark:text-amber-300">{t('tanımlı değil')}</div>
            )}
          </div>
        ) : (
          <Empty text={t('Yok')} />
        )}
      </Section>

      <Section title={t('Kurallar (@rules)')}>
        {a.rules?.length ? (
          <div className="flex flex-wrap gap-1.5">
            {a.rules.map((r: string) => (
              <span key={r} className="px-2 py-0.5 rounded border border-slate-200 dark:border-slate-700 font-mono text-[11px] text-slate-700 dark:text-slate-200">
                {r}
              </span>
            ))}
          </div>
        ) : (
          <Empty text={t('Yalnızca Bench\'in varsayılan kuralları')} />
        )}
      </Section>

      {a.markers?.length > 0 && (
        <Section title={t("Marker'lar")}>
          <div className="flex flex-wrap gap-1.5">
            {a.markers.map((m: string) => (
              <span key={m} className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 font-mono text-[11px] text-slate-600 dark:text-slate-300">
                @{m}
              </span>
            ))}
          </div>
        </Section>
      )}

      {a.class && (
        <Section title={tt('Suite: {c}', { c: a.class })}>
          <div className="text-[11px] text-slate-500 dark:text-slate-400 flex items-center gap-1.5">
            <Layers className="w-3.5 h-3.5" /> {tt('{n} test', { n: suiteTests.length })}
            {Object.keys(fromClass).length > 0 && <> · {tt('suite @spec: {k}', { k: Object.keys(fromClass).join(', ') })}</>}
          </div>
        </Section>
      )}

      <Section title={t('Gereksinim izlenebilirliği')}>
        {test.requirements.length ? (
          <div className="space-y-2">
            {test.requirements.map((req) => {
              const others = tests.filter((x) => x.requirements.includes(req));
              return (
                <div key={req}>
                  <div className="font-mono text-[11px] text-slate-900 dark:text-white">
                    {req} <span className="text-slate-400">· {tt('{n} test', { n: others.length })}</span>
                  </div>
                  <div className="mt-1 flex flex-wrap gap-1">
                    {others.map((x) => (
                      <button
                        key={x.id}
                        type="button"
                        onClick={() => onSelect(x.id)}
                        className={`px-1.5 py-px rounded border text-[10px] font-mono ${
                          x.id === test.id
                            ? 'border-sky-500 text-sky-600 dark:text-sky-300'
                            : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:border-sky-400'
                        }`}
                      >
                        {x.tcId}
                      </button>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        ) : (
          <Empty text={t('Bu test bir gereksinime bağlı değil.')} />
        )}
      </Section>

      <div className="px-2.5 py-1.5 rounded border border-slate-200 dark:border-slate-700 text-[11px] text-slate-500 dark:text-slate-400">
        {t('Özellikler test dosyasından okunur. "Testi düzenle" / "Suite\'i düzenle" yalnızca bu dekoratör satırlarını değiştirir; önce fark gösterilir, eski dosya yedeklenir.')}
      </div>
    </div>
  );
};
