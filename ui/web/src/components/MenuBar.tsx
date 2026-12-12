import React, { useEffect, useRef, useState } from 'react';
import { Check, ChevronRight } from 'lucide-react';
import { useT } from '../i18n';

/** Bir menü maddesi. hint: altyapıdaki karşılığı (CLI, dosya ya da API). */
export interface MenuItem {
  label?: string;
  hint?: string;
  onClick?: () => void;
  disabled?: boolean;
  checked?: boolean;
  separator?: boolean;
  /** Küçük grup başlığı (tıklanmaz). */
  heading?: string;
}

export interface MenuDef {
  id: string;
  label: string;
  items: MenuItem[];
}

/** Masaüstü uygulaması gibi üst menü çubuğu: bir menü açıkken diğerlerinin üstüne gelmek de açar. */
export const MenuBar: React.FC<{ menus: MenuDef[]; right?: React.ReactNode }> = ({ menus, right }) => {
  const t = useT();
  const [open, setOpen] = useState<string | null>(null);
  const ref = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const onDoc = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(null);
    };
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(null);
    document.addEventListener('mousedown', onDoc);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDoc);
      document.removeEventListener('keydown', onKey);
    };
  }, []);

  return (
    <div
      ref={ref}
      className="h-8 shrink-0 px-4 border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0B0F17] flex items-center justify-between text-xs relative z-40"
    >
      <div className="flex items-center gap-0.5">
        {menus.map((m) => (
          <div key={m.id} className="relative">
            <button
              type="button"
              onClick={() => setOpen((o) => (o === m.id ? null : m.id))}
              onMouseEnter={() => open && setOpen(m.id)}
              className={`px-2.5 py-1 rounded transition-colors ${
                open === m.id
                  ? 'bg-slate-200 dark:bg-slate-800 text-sky-600 dark:text-sky-400'
                  : 'text-slate-600 dark:text-slate-300 hover:bg-slate-200/70 dark:hover:bg-slate-800/70'
              }`}
            >
              {t(m.label)}
            </button>
            {open === m.id && (
              <div className="absolute left-0 top-full mt-1 min-w-[340px] max-h-[75vh] overflow-y-auto rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] shadow-2xl py-1.5">
                {m.items.map((it, i) =>
                  it.separator ? (
                    <div key={i} className="my-1 border-t border-slate-200 dark:border-slate-800" />
                  ) : it.heading ? (
                    <div key={i} className="px-3 pt-1.5 pb-0.5 text-[10px] uppercase tracking-wide text-slate-400">
                      {t(it.heading)}
                    </div>
                  ) : (
                    <button
                      key={i}
                      type="button"
                      disabled={it.disabled}
                      onClick={() => {
                        setOpen(null);
                        it.onClick?.();
                      }}
                      className="w-full px-3 py-1.5 text-left flex items-center justify-between gap-4 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 disabled:cursor-not-allowed disabled:hover:bg-transparent"
                    >
                      <span className="flex items-center gap-2">
                        <span className="w-3.5 inline-flex justify-center">
                          {it.checked && <Check className="w-3.5 h-3.5 text-sky-500" />}
                        </span>
                        {t(it.label ?? '')}
                      </span>
                      {it.hint && (
                        <span className="font-mono text-[10px] text-slate-400 whitespace-nowrap flex items-center gap-1">
                          {t(it.hint)}
                          {it.hint.endsWith('…') && <ChevronRight className="w-3 h-3" />}
                        </span>
                      )}
                    </button>
                  )
                )}
              </div>
            )}
          </div>
        ))}
      </div>
      {right}
    </div>
  );
};
