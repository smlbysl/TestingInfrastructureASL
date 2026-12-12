import React, { useEffect, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight, Pin, PinOff, X } from 'lucide-react';
import { useT } from '../i18n';

interface ResizableRightPanelProps {
  title: string;
  subtitle?: string;
  icon?: React.ReactNode;
  headerExtra?: React.ReactNode;
  defaultWidth?: number;
  minWidth?: number;
  maxWidth?: number;
  isOpen?: boolean;
  onOpenChange?: (open: boolean) => void;
  children: React.ReactNode;
}

export const ResizableRightPanel: React.FC<ResizableRightPanelProps> = ({
  title,
  subtitle,
  icon,
  headerExtra,
  defaultWidth = 350,
  minWidth = 280,
  maxWidth = 720,
  isOpen,
  onOpenChange,
  children,
}) => {
  const t = useT();
  const [width, setWidth] = useState(defaultWidth);
  const [isPinned, setIsPinned] = useState(true);
  const [internalOpen, setInternalOpen] = useState(true);
  const [isDragging, setIsDragging] = useState(false);
  const startXRef = useRef(0);
  const startWRef = useRef(defaultWidth);

  const drawerOpen = isOpen !== undefined ? isOpen : internalOpen;
  const setDrawerOpen = (next: boolean) => {
    setInternalOpen(next);
    onOpenChange?.(next);
  };

  useEffect(() => {
    if (!isDragging) return;

    const handleMouseMove = (e: MouseEvent) => {
      const deltaX = startXRef.current - e.clientX;
      const nextWidth = Math.max(minWidth, Math.min(maxWidth, startWRef.current + deltaX));
      setWidth(nextWidth);
    };

    const handleMouseUp = () => {
      setIsDragging(false);
      document.body.style.cursor = '';
      document.body.style.userSelect = '';
    };

    document.body.style.cursor = 'ew-resize';
    document.body.style.userSelect = 'none';
    window.addEventListener('mousemove', handleMouseMove);
    window.addEventListener('mouseup', handleMouseUp);

    return () => {
      document.body.style.cursor = '';
      document.body.style.userSelect = '';
      window.removeEventListener('mousemove', handleMouseMove);
      window.removeEventListener('mouseup', handleMouseUp);
    };
  }, [isDragging, maxWidth, minWidth]);

  const handleDragStart = (e: React.MouseEvent) => {
    e.preventDefault();
    startXRef.current = e.clientX;
    startWRef.current = width;
    setIsDragging(true);
  };

  const handleTogglePin = () => {
    if (isPinned) {
      setIsPinned(false);
      setDrawerOpen(true);
    } else {
      setIsPinned(true);
      setDrawerOpen(true);
    }
  };

  // Collapsed slim dock bar when unpinned and closed
  if (!isPinned && !drawerOpen) {
    return (
      <div className="w-9 shrink-0 border-l border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101622] flex flex-col items-center py-3 gap-3 select-none">
        <button
          type="button"
          onClick={() => setDrawerOpen(true)}
          title={`${title} · ${t('paneli aç')}`}
          className="p-1.5 rounded border border-slate-200 dark:border-slate-700 text-slate-500 hover:text-sky-500 hover:border-sky-500 transition-colors"
        >
          <ChevronLeft className="w-3.5 h-3.5" />
        </button>
        <button
          type="button"
          onClick={() => {
            setIsPinned(true);
            setDrawerOpen(true);
          }}
          title="Paneli sabitle (Pin)"
          className="p-1.5 rounded text-slate-400 hover:text-sky-500 transition-colors"
        >
          <Pin className="w-3.5 h-3.5" />
        </button>
        <span
          onClick={() => setDrawerOpen(true)}
          className="text-[11px] font-mono text-slate-400 hover:text-slate-200 cursor-pointer tracking-wider"
          style={{ writingMode: 'vertical-rl' }}
        >
          {title}
        </span>
      </div>
    );
  }

  return (
    <aside
      style={{ width: `${width}px` }}
      className={`${
        isPinned
          ? 'relative shrink-0'
          : 'fixed right-0 top-[82px] bottom-0 z-40 shadow-2xl'
      } border-l border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101622] flex flex-col min-h-0 max-w-[85vw]`}
    >
      {/* Left-Edge Resize Handle */}
      <div
        role="separator"
        aria-orientation="vertical"
        title={t("Genişletmek için sola sürükleyin")}
        onMouseDown={handleDragStart}
        className={`absolute left-0 top-0 bottom-0 w-1.5 -ml-[3px] cursor-ew-resize z-20 transition-colors group ${
          isDragging ? 'bg-sky-500' : 'hover:bg-sky-500/60'
        }`}
      >
        <div className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 w-1 h-8 rounded-full bg-slate-300 dark:bg-slate-600 opacity-0 group-hover:opacity-100 transition-opacity" />
      </div>

      {/* Header with Quick Width Expand + Pin/Unpin Controls */}
      <div className="px-3.5 py-2.5 border-b border-slate-200 dark:border-slate-800 space-y-2 shrink-0">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            {icon && <span className="shrink-0">{icon}</span>}
            <div className="min-w-0">
              <h3 className="text-xs font-semibold text-slate-900 dark:text-white truncate">
                {title}
              </h3>
              {subtitle && (
                <p className="text-[11px] font-mono text-slate-400 truncate">{subtitle}</p>
              )}
            </div>
          </div>

          <div className="flex items-center gap-1 shrink-0">
            {/* Quick Toggle Wide / Normal */}
            <button
              type="button"
              onClick={() => setWidth((w) => (w >= 480 ? defaultWidth : Math.min(maxWidth, 540)))}
              title={width >= 480 ? t("Normal genişliğe döndür") : t("Sola doğru genişlet")}
              className="p-1 rounded text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
            >
              {width >= 480 ? (
                <ChevronRight className="w-3.5 h-3.5" />
              ) : (
                <ChevronLeft className="w-3.5 h-3.5" />
              )}
            </button>

            {/* Pin / Unpin Button */}
            <button
              type="button"
              onClick={handleTogglePin}
              title={isPinned ? t("Sabitlemeyi kaldır (Unpin)") : 'Paneli sabitle (Pin)'}
              className={`p-1 rounded transition-colors ${
                isPinned
                  ? 'text-sky-500 bg-sky-500/10 hover:bg-sky-500/20'
                  : 'text-slate-400 hover:text-sky-500 hover:bg-slate-100 dark:hover:bg-slate-800'
              }`}
            >
              {isPinned ? <Pin className="w-3.5 h-3.5" /> : <PinOff className="w-3.5 h-3.5" />}
            </button>

            {/* Close Drawer when Unpinned */}
            {!isPinned && (
              <button
                type="button"
                onClick={() => setDrawerOpen(false)}
                title="Paneli gizle"
                className="p-1 rounded text-slate-400 hover:text-rose-500 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        </div>

        {headerExtra}
      </div>

      {/* Body */}
      <div className="flex-1 min-h-0 flex flex-col overflow-hidden">{children}</div>
    </aside>
  );
};
