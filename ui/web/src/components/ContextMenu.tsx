import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';

/** Bir sağ tık menüsü satırı; 'sep' ayraçtır. */
export type MenuItem =
  | 'sep'
  | {
      label: string;
      onClick: () => void;
      disabled?: boolean;
      danger?: boolean;
      /** Neden kapalı olduğunu söyleyen ipucu. */
      hint?: string;
      icon?: React.ReactNode;
    };

interface Open {
  x: number;
  y: number;
  items: MenuItem[];
  title?: string;
}

/**
 * Sağ tık menüsü: const [menu, openMenu] = useContextMenu(); ... onContextMenu={(e) => openMenu(e, items)} ... {menu}
 * Esc, dışarı tıklama, kaydırma ya da pencere değişince kapanır; ekran kenarına sığdırılır. Klavye: ↑ ↓ Enter.
 */
export function useContextMenu(): [React.ReactNode, (e: React.MouseEvent, items: MenuItem[], title?: string) => void] {
  const [open, setOpen] = useState<Open | null>(null);
  const [pos, setPos] = useState<{ left: number; top: number } | null>(null);
  const [active, setActive] = useState(-1);
  const ref = useRef<HTMLDivElement | null>(null);

  const show = useCallback((e: React.MouseEvent, items: MenuItem[], title?: string) => {
    e.preventDefault();
    e.stopPropagation();
    if (!items.length) return;
    setPos(null);
    setActive(-1);
    setOpen({ x: e.clientX, y: e.clientY, items, title });
  }, []);

  useLayoutEffect(() => {
    if (!open || !ref.current) return;
    const r = ref.current.getBoundingClientRect();
    const left = Math.max(4, Math.min(open.x, window.innerWidth - r.width - 4));
    const top = Math.max(4, Math.min(open.y, window.innerHeight - r.height - 4));
    setPos({ left, top });
    ref.current.focus();
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const close = () => setOpen(null);
    const down = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) close();
    };
    window.addEventListener('mousedown', down);
    window.addEventListener('blur', close);
    window.addEventListener('resize', close);
    window.addEventListener('scroll', close, true);
    return () => {
      window.removeEventListener('mousedown', down);
      window.removeEventListener('blur', close);
      window.removeEventListener('resize', close);
      window.removeEventListener('scroll', close, true);
    };
  }, [open]);

  const usable = open ? open.items.map((it, i) => (it !== 'sep' && !it.disabled ? i : -1)).filter((i) => i >= 0) : [];
  const run = (i: number) => {
    const it = open?.items[i];
    if (!it || it === 'sep' || it.disabled) return;
    setOpen(null);
    it.onClick();
  };
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') {
      e.preventDefault();
      setOpen(null);
    } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      if (!usable.length) return;
      const at = usable.indexOf(active);
      const next = e.key === 'ArrowDown' ? (at + 1) % usable.length : (at - 1 + usable.length) % usable.length;
      setActive(usable[at < 0 && e.key === 'ArrowUp' ? usable.length - 1 : next]);
    } else if (e.key === 'Enter' && active >= 0) {
      e.preventDefault();
      run(active);
    }
  };

  const menu = open ? (
    <div
      ref={ref}
      role="menu"
      tabIndex={-1}
      onKeyDown={onKey}
      onContextMenu={(e) => e.preventDefault()}
      style={{ position: 'fixed', left: pos?.left ?? open.x, top: pos?.top ?? open.y, visibility: pos ? 'visible' : 'hidden' }}
      className="z-[100] min-w-[200px] max-w-[340px] py-1 rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#161F2E] shadow-xl text-xs outline-none"
    >
      {open.title && (
        <div className="px-3 pt-1 pb-1.5 mb-1 border-b border-slate-100 dark:border-slate-800 font-mono text-[10px] text-slate-400 truncate">
          {open.title}
        </div>
      )}
      {open.items.map((it, i) =>
        it === 'sep' ? (
          <div key={`sep-${i}`} className="my-1 border-t border-slate-100 dark:border-slate-800" />
        ) : (
          <button
            key={`${it.label}-${i}`}
            type="button"
            role="menuitem"
            disabled={it.disabled}
            title={it.hint}
            onMouseEnter={() => setActive(i)}
            onClick={() => run(i)}
            className={`w-full text-left px-3 py-1.5 flex items-center gap-2 disabled:opacity-40 disabled:cursor-not-allowed ${
              active === i && !it.disabled ? 'bg-sky-500/10' : ''
            } ${it.danger ? 'text-rose-600 dark:text-rose-400' : 'text-slate-700 dark:text-slate-200'}`}
          >
            <span className="w-3.5 h-3.5 shrink-0 flex items-center justify-center">{it.icon}</span>
            <span className="truncate">{it.label}</span>
          </button>
        )
      )}
    </div>
  ) : null;

  return [menu, show];
}

/** Metni panoya kopyalar (http üzerinde clipboard yoksa eski yol). */
export async function copyText(text: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const area = document.createElement('textarea');
    area.value = text;
    document.body.appendChild(area);
    area.select();
    document.execCommand('copy');
    area.remove();
  }
}
