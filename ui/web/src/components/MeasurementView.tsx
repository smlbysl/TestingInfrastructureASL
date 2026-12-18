import React, { useEffect, useRef, useState } from 'react';
import { Activity, Check, ChevronDown, Download, Pause, Play, Sliders } from 'lucide-react';
import { SignalDefinition, VariantId } from '../types/bench';
import { ResizableRightPanel } from './ResizableRightPanel';
import { useT } from '../i18n';

/** Canlı mod: koşunun trafiğindeki bir mesaj akışı ve çizilebilir alanları. */
export interface MeasureStream {
  id: string;
  label: string;
  paths: string[];
}

const fmt = (v: number | undefined) => (v !== undefined && Number.isFinite(v) ? v.toFixed(2) : '—');
const range = (a: number, b: number) => (Number.isFinite(a) && Number.isFinite(b) ? `${a}..${b}` : '—');

interface MeasurementViewProps {
  liveNote?: string;
  /** Canlı mod: eklenebilecek sinyaller; verilirse sağ panelde "Sinyal ekle" görünür. */
  available?: MeasureStream[];
  onAddSignal?: (stream: string, path: string) => void;
  onRemoveSignal?: (id: string) => void;
  /** Canlı mod: grafiğin kapsadığı süre (s); örnek numarası yerine zaman gösterilir. */
  spanSec?: number;
  signals: SignalDefinition[];
  variant: VariantId;
  isPaused: boolean;
  onTogglePause: () => void;
  onToggleSignal: (id: string) => void;
}

export const MeasurementView: React.FC<MeasurementViewProps> = ({
  liveNote,
  available,
  onAddSignal,
  onRemoveSignal,
  spanSec,
  signals,
  variant,
  isPaused,
  onTogglePause,
  onToggleSignal,
}) => {
  const t = useT();
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const [pickStream, setPickStream] = useState('');
  const [pickPath, setPickPath] = useState('');
  const streamPaths = available?.find((x) => x.id === pickStream)?.paths ?? [];
  const [openMenu, setOpenMenu] = useState<'measure' | 'signals' | null>(null);
  const menuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setOpenMenu(null);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, []);

  const activeSignals = signals.filter((s) => s.enabled);
  const sampleCount = signals[0]?.samples.length || 40;

  const width = 880;
  const height = 290;
  const padX = 48;
  const padY = 20;
  const plotW = width - padX * 2;
  const plotH = height - padY * 2;

  const buildPath = (sig: SignalDefinition) =>
    sig.samples
      .map((val, idx) => {
        if (!Number.isFinite(val)) return '';
        const x = padX + (idx / Math.max(1, sig.samples.length - 1)) * plotW;
        const norm = (val - sig.scaleMin) / Math.max(0.001, sig.scaleMax - sig.scaleMin);
        const clamped = Math.max(0, Math.min(1, norm));
        const y = padY + plotH - clamped * plotH;
        const move = idx === 0 || !Number.isFinite(sig.samples[idx - 1]);
        return `${move ? 'M' : 'L'} ${x.toFixed(1)} ${y.toFixed(1)}`;
      })
      .filter(Boolean)
      .join(' ');

  const handleMouseMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const relX = ((e.clientX - rect.left) / rect.width) * width;
    const idx = Math.round(((relX - padX) / plotW) * (sampleCount - 1));
    setHoverIdx(idx >= 0 && idx < sampleCount ? idx : null);
  };

  const handleExportCsv = () => {
    const header = ['sample_index', ...signals.map((s) => `${s.name}(${s.unit})`)].join(',');
    const rows = Array.from({ length: sampleCount }, (_, i) =>
      [i, ...signals.map((s) => (s.samples[i] ?? 0).toFixed(3))].join(',')
    );
    const blob = new Blob([[header, ...rows].join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `measurement_variant_${variant}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const inspectedIdx = hoverIdx !== null ? hoverIdx : sampleCount - 1;

  return (
    <div className="flex flex-1 min-h-0 overflow-hidden bg-slate-50 dark:bg-[#0B0F17] relative">
      {/* Main Measurement Canvas */}
      <main className="flex-1 min-w-0 flex flex-col min-h-0 overflow-hidden">
        {liveNote && (
          <div className="px-4 py-2 text-xs border-b border-amber-500/30 bg-amber-500/10 text-amber-600 dark:text-amber-400 shrink-0">
            {liveNote}
          </div>
        )}
        {/* Clean IDE Menu Bar */}
        <div
          ref={menuRef}
          className="px-4 h-10 border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101622] flex items-center justify-between gap-4 shrink-0 relative z-20"
        >
          <div className="flex items-center gap-1 text-xs">
            {/* ÖLÇÜM DROPDOWN */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setOpenMenu((m) => (m === 'measure' ? null : 'measure'))}
                className={`px-2.5 py-1.5 rounded flex items-center gap-1.5 font-medium transition-colors whitespace-nowrap ${
                  openMenu === 'measure'
                    ? 'bg-slate-100 dark:bg-slate-800 text-sky-600 dark:text-sky-400'
                    : 'text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800/70'
                }`}
              >
                <Activity className="w-3.5 h-3.5 text-sky-500" />
                <span>{t("Ölçüm")}</span>
                <ChevronDown className="w-3 h-3 text-slate-400" />
              </button>

              {openMenu === 'measure' && (
                <div className="absolute left-0 top-full mt-1 w-56 rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] shadow-xl py-1.5 z-50 text-xs">
                  <button
                    type="button"
                    onClick={() => {
                      onTogglePause();
                      setOpenMenu(null);
                    }}
                    className="w-full px-3 py-1.5 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center gap-2"
                  >
                    {isPaused ? (
                      <Play className="w-3.5 h-3.5 text-emerald-500" />
                    ) : (
                      <Pause className="w-3.5 h-3.5 text-amber-500" />
                    )}
                    {isPaused ? t("Örneklemeyi Başlat") : t("Örneklemeyi Duraklat")}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      handleExportCsv();
                      setOpenMenu(null);
                    }}
                    className="w-full px-3 py-1.5 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center justify-between"
                  >
                    <span className="flex items-center gap-2">
                      <Download className="w-3.5 h-3.5 text-sky-500" />
                      {t("Ölçüm CSV İndir")}
                    </span>
                    <span className="font-mono text-[10px] text-slate-400">.csv</span>
                  </button>
                </div>
              )}
            </div>

            {/* SİNYALLER DROPDOWN */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setOpenMenu((m) => (m === 'signals' ? null : 'signals'))}
                className={`px-2.5 py-1.5 rounded flex items-center gap-1.5 font-medium transition-colors whitespace-nowrap ${
                  openMenu === 'signals'
                    ? 'bg-slate-100 dark:bg-slate-800 text-sky-600 dark:text-sky-400'
                    : 'text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800/70'
                }`}
              >
                <Sliders className="w-3.5 h-3.5 text-slate-400" />
                <span>Sinyaller ({activeSignals.length}/{signals.length})</span>
                <ChevronDown className="w-3 h-3 text-slate-400" />
              </button>

              {openMenu === 'signals' && (
                <div className="absolute left-0 top-full mt-1 w-60 rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] shadow-xl py-1.5 z-50 text-xs">
                  {signals.map((sig) => (
                    <button
                      key={sig.id}
                      type="button"
                      onClick={() => onToggleSignal(sig.id)}
                      className="w-full px-3 py-1.5 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center justify-between gap-2"
                    >
                      <span className="flex items-center gap-2 font-mono truncate">
                        <span
                          className="w-2 h-2 rounded-xs shrink-0"
                          style={{ backgroundColor: sig.color }}
                        />
                        {sig.name}
                      </span>
                      {sig.enabled && <Check className="w-3.5 h-3.5 text-sky-500 shrink-0" />}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            <span className="text-[11px] font-mono text-slate-400 hidden sm:inline">
              Variant {variant}
            </span>
            <button
              type="button"
              onClick={onTogglePause}
              className={`px-2.5 py-1 text-xs font-medium rounded border flex items-center gap-1 whitespace-nowrap ${
                isPaused
                  ? 'border-amber-500/60 bg-amber-500/10 text-amber-500'
                  : 'border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800'
              }`}
            >
              {isPaused ? <Play className="w-3 h-3" /> : <Pause className="w-3 h-3" />}
              {isPaused ? t("Başlat") : t('Duraklat')}
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-auto p-5">
          <div className="min-w-[660px] space-y-5">
            {/* SVG Signal Plot */}
            <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0E131D] p-4">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-3 mb-2 border-b border-slate-100 dark:border-slate-800 text-xs font-mono tabular-nums">
                <span className="text-slate-400">
                  {spanSec !== undefined ? `t = ${((inspectedIdx / Math.max(1, sampleCount - 1)) * spanSec).toFixed(2)} s` : `${t("Örnek")} #${inspectedIdx}`}
                </span>
                <div className="flex flex-wrap items-center gap-4">
                  {activeSignals.map((s) => (
                    <span key={s.id} className="flex items-center gap-1.5">
                      <span className="w-2 h-2 rounded-xs" style={{ backgroundColor: s.color }} />
                      <span className="text-slate-400">{s.name}:</span>
                      <strong className="text-slate-900 dark:text-white">
                        {fmt(s.samples[inspectedIdx])} {s.unit}
                      </strong>
                    </span>
                  ))}
                </div>
              </div>

              <svg
                viewBox={`0 0 ${width} ${height}`}
                onMouseMove={handleMouseMove}
                onMouseLeave={() => setHoverIdx(null)}
                className="w-full h-[270px] cursor-crosshair select-none"
              >
                {[0, 0.25, 0.5, 0.75, 1].map((t) => {
                  const y = padY + plotH - t * plotH;
                  return (
                    <line
                      key={t}
                      x1={padX}
                      y1={y}
                      x2={padX + plotW}
                      y2={y}
                      stroke="currentColor"
                      className="text-slate-200 dark:text-slate-800"
                      strokeDasharray={t === 0 || t === 1 ? undefined : '4 4'}
                    />
                  );
                })}
                {activeSignals.map((sig) => (
                  <path
                    key={sig.id}
                    d={buildPath(sig)}
                    fill="none"
                    stroke={sig.color}
                    strokeWidth={2}
                    strokeLinejoin="round"
                  />
                ))}
                {hoverIdx !== null && (
                  <line
                    x1={padX + (hoverIdx / Math.max(1, sampleCount - 1)) * plotW}
                    y1={padY}
                    x2={padX + (hoverIdx / Math.max(1, sampleCount - 1)) * plotW}
                    y2={padY + plotH}
                    stroke="#94A3B8"
                    strokeDasharray="3 3"
                  />
                )}
              </svg>
            </div>

            {/* Live Measurement Summary Table */}
            <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131A27] overflow-hidden">
              <div className="px-4 py-2.5 border-b border-slate-200 dark:border-slate-800 text-xs font-semibold text-slate-900 dark:text-white">
                {t("Ölçüm Kanalları ve Limit Değerleri")} (Variant {variant})
              </div>
              <table className="w-full text-left border-collapse text-xs font-mono tabular-nums">
                <thead className="bg-slate-50 dark:bg-[#101622] border-b border-slate-200 dark:border-slate-800 text-slate-500 dark:text-slate-400">
                  <tr>
                    <th className="py-2 px-4 font-medium">{t("Sinyal")}</th>
                    <th className="py-2 px-4 font-medium">Kaynak ({variant})</th>
                    <th className="py-2 px-4 font-medium text-right">{t("Anlık Değer")}</th>
                    <th className="py-2 px-4 font-medium text-right">{t("Limit Aralığı")}</th>
                    <th className="py-2 px-4 font-medium text-right">{t("Durum")}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200/70 dark:divide-slate-800/70">
                  {signals.map((sig) => {
                    const val = sig.samples[inspectedIdx] ?? 0;
                    const out = val < sig.minLimit || val > sig.maxLimit;
                    const src = variant === 'A' ? sig.variantASource : sig.variantBSource;
                    return (
                      <tr key={sig.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/30">
                        <td className="py-2 px-4 font-semibold text-slate-900 dark:text-white flex items-center gap-2">
                          <span
                            className="w-2.5 h-2.5 rounded-xs shrink-0"
                            style={{ backgroundColor: sig.color }}
                          />
                          {sig.name}
                        </td>
                        <td className="py-2 px-4 text-slate-500 dark:text-slate-400">{src}</td>
                        <td className="py-2 px-4 text-right text-slate-900 dark:text-white font-semibold">
                          {fmt(val)} {sig.unit}
                        </td>
                        <td className="py-2 px-4 text-right text-slate-400">
                          {range(sig.minLimit, sig.maxLimit)} {sig.unit}
                        </td>
                        <td className="py-2 px-4 text-right font-semibold">
                          <span className={out ? 'text-rose-500' : 'text-emerald-500'}>
                            {out ? t("LIMIT DIŞI") : 'NORMAL'}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </main>

      {/* Resizable & Pinnable Right Drawer: Signal Selector & Variant Mapping */}
      <ResizableRightPanel
        title={`Sinyaller (Variant ${variant})`}
        subtitle={t("Grafikte görüntülenecek sinyalleri seçin")}
        icon={<Sliders className="w-4 h-4 text-sky-500" />}
        defaultWidth={330}
      >
        <div className="flex-1 overflow-y-auto p-3 space-y-2">
          {available && (
            <div className="p-3 rounded-lg border border-sky-500/30 bg-sky-500/5 space-y-2 text-xs">
              <div className="font-semibold text-slate-800 dark:text-slate-200">{t('Sinyal ekle')}</div>
              {available.length === 0 ? (
                <div className="text-[11px] text-slate-400">{t('Bu koşuda çözülebilen mesaj yok.')}</div>
              ) : (
                <>
                  <select
                    value={pickStream}
                    onChange={(e) => {
                      setPickStream(e.target.value);
                      setPickPath('');
                    }}
                    className="w-full px-2 py-1 font-mono text-[11px] rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] text-slate-800 dark:text-slate-200"
                  >
                    <option value="">{t('Mesaj seç…')}</option>
                    {available.map((x) => (
                      <option key={x.id} value={x.id}>
                        {x.label}
                      </option>
                    ))}
                  </select>
                  <div className="flex gap-2">
                    <select
                      value={pickPath}
                      onChange={(e) => setPickPath(e.target.value)}
                      disabled={!pickStream}
                      className="flex-1 min-w-0 px-2 py-1 font-mono text-[11px] rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] text-slate-800 dark:text-slate-200"
                    >
                      <option value="">{t('Alan seç…')}</option>
                      {streamPaths.map((path) => (
                        <option key={path} value={path}>
                          {path}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      disabled={!pickStream || !pickPath}
                      onClick={() => onAddSignal?.(pickStream, pickPath)}
                      className="px-2.5 py-1 rounded bg-sky-600 hover:bg-sky-500 disabled:opacity-40 text-white text-[11px]"
                    >
                      {t('Ekle')}
                    </button>
                  </div>
                </>
              )}
            </div>
          )}
          {signals.map((sig) => {
            const latest = sig.samples[sig.samples.length - 1] ?? 0;
            const outOfRange = latest < sig.minLimit || latest > sig.maxLimit;
            const src = variant === 'A' ? sig.variantASource : sig.variantBSource;
            return (
              <button
                key={sig.id}
                type="button"
                onClick={() => onToggleSignal(sig.id)}
                className={`w-full text-left p-3 rounded-lg border transition-colors ${
                  sig.enabled
                    ? 'border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-[#131A27]'
                    : 'border-transparent opacity-60 hover:opacity-90 hover:bg-slate-100 dark:hover:bg-slate-800/50'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <span
                      className="w-2.5 h-2.5 rounded-xs shrink-0"
                      style={{ backgroundColor: sig.color }}
                    />
                    <span className="text-xs font-mono font-semibold text-slate-900 dark:text-white">
                      {sig.name}
                    </span>
                  </div>
                  <span className="flex items-center gap-2 text-xs font-mono tabular-nums font-semibold text-slate-900 dark:text-white">
                    {fmt(latest)} {sig.unit}
                    {onRemoveSignal && (
                      <span
                        role="button"
                        tabIndex={0}
                        title={t('Kaldır')}
                        onClick={(e) => {
                          e.stopPropagation();
                          onRemoveSignal(sig.id);
                        }}
                        className="text-slate-400 hover:text-rose-500"
                      >
                        ✕
                      </span>
                    )}
                  </span>
                </div>
                <div className="mt-1.5 flex items-center justify-between text-[11px] font-mono">
                  <span className="text-slate-500 dark:text-slate-400 truncate">{src}</span>
                  <span className={outOfRange ? 'text-rose-500' : 'text-emerald-500'}>
                    {range(sig.minLimit, sig.maxLimit)}
                  </span>
                </div>
              </button>
            );
          })}
        </div>
      </ResizableRightPanel>
    </div>
  );
};
