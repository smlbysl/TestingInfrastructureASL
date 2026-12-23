import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  ArrowDownLeft,
  ArrowUpRight,
  Check,
  ChevronDown,
  Download,
  Filter,
  Pause,
  Play,
  Search,
  Send,
  ShieldAlert,
  Trash2,
} from 'lucide-react';
import { MessageDefinition, RuleViolation, TraceMark, TrafficRecord } from '../types/bench';
import { ResizableRightPanel } from './ResizableRightPanel';
import { fill, useT } from '../i18n';
import { copyText, MenuItem, useContextMenu } from './ContextMenu';
import type { Decoded } from '../live';

interface TrafficMessagesViewProps {
  traffic: TrafficRecord[];
  /** Canlı: koşunun adım, doğrulama, kural ve log kayıtları; paketlerle aynı zaman çizgisinde gösterilir. */
  marks?: TraceMark[];
  messages: MessageDefinition[];
  isPaused: boolean;
  onTogglePause: () => void;
  onClearTraffic: () => void;
  /** İstasyondaki kanal sırası: renkler CANoe şemasındaki hat renkleriyle aynı. */
  channelOrder?: string[];
  violations?: RuleViolation[];
  /** Kurallar'dan "Trace'te göster": bu zamanın ±0.5 s penceresi gösterilir. */
  focusTimeSec?: number | null;
  onClearFocus?: () => void;
  onSendMessageOnce: (msgId: string) => void;
  /** Canlı mod: satırın alanlarını projenin mesaj sınıflarıyla çözer. */
  onDecode?: (row: TrafficRecord) => Promise<Decoded>;
  /** Canlı mod: listedeki satırların alanlarını toplu çözer (listede ad=değer gösterilir). */
  onDecodeMany?: (rows: TrafficRecord[]) => Promise<Decoded[]>;
  live?: boolean;
  /** Canlı mod, Bench açık: gönderim satırları (BenchMessages). */
  benchPanel?: React.ReactNode;
  /** Dışarıdan konan arama (Mesajlar → sağ tık → Trace'te süz); n her istekte artar. */
  presetQuery?: { text: string; n: number } | null;
  /** Sağ tık: mesajın sınıfını Mesajlar panelinde göster / Bench'te gönderim satırı ekle (canlı mod). */
  onShowMessageClass?: (name: string) => void;
  onCreateInBench?: (name: string) => void;
  benchOpen?: boolean;
  onChangeFaultInjection: (
    msgId: string,
    fault: MessageDefinition['faultInjection']
  ) => void;
}

export const TrafficMessagesView: React.FC<TrafficMessagesViewProps> = ({
  traffic,
  marks = [],
  messages,
  channelOrder = [],
  violations = [],
  focusTimeSec = null,
  onClearFocus,
  isPaused,
  onTogglePause,
  onClearTraffic,
  onSendMessageOnce,
  onDecode,
  onDecodeMany,
  live = false,
  benchPanel,
  presetQuery,
  onShowMessageClass,
  onCreateInBench,
  benchOpen = false,
  onChangeFaultInjection,
}) => {
  const [ctxMenu, openCtx] = useContextMenu();
  const t = useT();
  const [selected, setSelected] = useState<TrafficRecord | null>(null);
  // sağ panel: Ayrıntı (seçili paket + mesaj listesi) | Gönder (etkileşimli Bench) — ikisi üst üste binmesin
  const [rightTab, setRightTab] = useState<'detail' | 'send'>('detail');
  const [decoded, setDecoded] = useState<Decoded | null>(null);
  const pick = (row: TrafficRecord) => {
    setSelected(row);
    setRightTab('detail');
    setDecoded(null);
    if (onDecode) onDecode(row).then(setDecoded).catch((e) => setDecoded({ message: row.message, error: String(e?.message || e) }));
  };
  const [channelFilter, setChannelFilter] = useState('ALL');
  const [dirFilter, setDirFilter] = useState('ALL');
  const [query, setQuery] = useState('');
  useEffect(() => {
    if (presetQuery) {
      setQuery(presetQuery.text);
      setDirFilter('ALL');
    }
  }, [presetQuery?.n]);
  const [showSteps, setShowSteps] = useState(true);
  const [showLogs, setShowLogs] = useState(false);
  // Listede alan adları ve değerleri: aynı mesaj + aynı baytlar bir kez çözülür (önbellek)
  const [showFields, setShowFields] = useState(true);
  const decodedCache = useRef(new Map<string, Decoded>());
  const [decodedVersion, setDecodedVersion] = useState(0);
  const decodeKey = (row: TrafficRecord) => `${row.message}|${row.raw || ''}`;
  const decodingRef = useRef(false);
  // mesajın kendi alanları önce, header alanları sonra (gri)
  const ownFirst = (d: Decoded): [string, unknown][] => {
    const own = new Set(d.own || []);
    const f = d.fields || [];
    return own.size ? [...f.filter(([k]) => own.has(k)), ...f.filter(([k]) => !own.has(k))] : f;
  };
  const fieldText = (d: Decoded) => (d.fields || []).map(([k, v]) => `${k}=${typeof v === 'object' ? JSON.stringify(v) : String(v)}`).join('  ');
  const [openMenu, setOpenMenu] = useState<'traffic' | 'filter' | null>(null);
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

  const channels = useMemo(
    () => ['ALL', ...Array.from(new Set(traffic.map((t) => t.channel)))],
    [traffic]
  );

  const filteredTraffic = useMemo(() => {
    const q = query.toLowerCase();
    return traffic.filter((row) => {
      if (focusTimeSec != null && Math.abs(row.timeSec - focusTimeSec) > 0.5) return false;
      if (channelFilter !== 'ALL' && row.channel !== channelFilter) return false;
      if (dirFilter !== 'ALL' && row.direction !== dirFilter) return false;
      if (
        q &&
        !row.message.toLowerCase().includes(q) &&
        !row.values.toLowerCase().includes(q) &&
        !row.channel.toLowerCase().includes(q) &&
        !(row.test || '').toLowerCase().includes(q) &&
        !(() => {
          const d = decodedCache.current.get(decodeKey(row));
          return !!d?.fields && fieldText(d).toLowerCase().includes(q);
        })()
      ) {
        return false;
      }
      return true;
    });
  }, [traffic, channelFilter, dirFilter, query, focusTimeSec, query ? decodedVersion : 0]);

  useEffect(() => {
    if (!showFields || !onDecodeMany || decodingRef.current) return;
    const seen = new Set<string>();
    const todo: TrafficRecord[] = [];
    for (const row of [...filteredTraffic.slice(0, 400), ...traffic.slice(0, 400)]) {
      const k = decodeKey(row);
      if (!row.raw || decodedCache.current.has(k) || seen.has(k)) continue;
      seen.add(k);
      todo.push(row);
      if (todo.length >= 200) break;
    }
    if (!todo.length) return;
    decodingRef.current = true;
    onDecodeMany(todo)
      .then((out) => todo.forEach((row, i) => decodedCache.current.set(decodeKey(row), out[i] ?? { message: row.message, error: '?' })))
      .catch((e) => todo.forEach((row) => decodedCache.current.set(decodeKey(row), { message: row.message, error: String(e?.message || e) })))
      .finally(() => {
        decodingRef.current = false;
        setDecodedVersion((v) => v + 1);
      });
  }, [filteredTraffic, traffic, showFields, onDecodeMany, decodedVersion]);
  const missingClasses = useMemo(() => {
    const names = new Set<string>();
    decodedCache.current.forEach((d) => d.missing_class && d.message && d.message !== '?' && names.add(d.message));
    return Array.from(names).sort();
  }, [decodedVersion]);

  // Paketler + adım / doğrulama / kural / log satırları, zamana göre (filtre RX / TX seçiliyse yalnızca paketler)
  type Row = { mark: TraceMark; row?: undefined } | { row: TrafficRecord; mark?: undefined };
  const rows: Row[] = useMemo(() => {
    const q = query.toLowerCase();
    const shown = marks.filter((m) => {
      if (dirFilter !== 'ALL') return false;
      if (m.kind === 'log' ? !showLogs : !showSteps) return false;
      if (focusTimeSec != null && Math.abs(m.timeSec - focusTimeSec) > 0.5) return false;
      return !q || m.text.toLowerCase().includes(q) || m.test.toLowerCase().includes(q);
    });
    if (!shown.length) return filteredTraffic.map((row) => ({ row }));
    // Liste en yeni üstte de olabilir: kayıtlar paketlerin sırasına göre yerleşir
    const n = filteredTraffic.length;
    const desc = n > 1 && filteredTraffic[0].timeSec > filteredTraffic[n - 1].timeSec;
    const ordered = desc ? [...shown].reverse() : shown;
    const before = (m: TraceMark, row: TrafficRecord) => (desc ? m.timeSec >= row.timeSec : m.timeSec <= row.timeSec);
    const out: Row[] = [];
    let i = 0;
    for (const row of filteredTraffic) {
      while (i < ordered.length && before(ordered[i], row)) out.push({ mark: ordered[i++] });
      out.push({ row });
    }
    while (i < ordered.length) out.push({ mark: ordered[i++] });
    return out;
  }, [filteredTraffic, marks, showSteps, showLogs, dirFilter, query, focusTimeSec]);

  const markStyle = (m: TraceMark) => {
    if (m.kind === 'step') return m.result === 'FAILED' ? 'text-rose-500 bg-rose-500/5' : 'text-sky-600 dark:text-sky-300 bg-sky-500/5';
    if (m.kind === 'check') return m.result === 'PASSED' ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400 bg-rose-500/5';
    if (m.kind === 'rule') return m.result === 'warn' || m.result === 'expected' ? 'text-amber-500' : 'text-rose-600 dark:text-rose-400 bg-rose-500/5';
    return 'text-slate-400';
  };
  const markIcon = (m: TraceMark) =>
    m.kind === 'step' ? '▶' : m.kind === 'check' ? (m.result === 'PASSED' ? '✔' : '✘') : m.kind === 'rule' ? '⚠' : '·';

  const BUS_COLORS = ['#38BDF8', '#FB923C', '#2DD4BF', '#A78BFA'];
  const chColor = (ch: string) => {
    const i = channelOrder.indexOf(ch);
    return i < 0 ? '#94A3B8' : BUS_COLORS[i % BUS_COLORS.length];
  };
  // Bu satırın zamanına yakın (±0.15 s) bir kural ihlali var mı?
  const nearViolation = (t: number) => violations.find((v) => Math.abs(v.timeSec - t) <= 0.15);

  const handleExportTrafficCsv = () => {
    const header = 'host_time,httpcom_time,direction,channel,message,length,values\n';
    const body = filteredTraffic
      .map(
        (t) =>
          `${t.timeSec.toFixed(3)},${(t.timeSec + 0.002).toFixed(3)},${t.direction},${t.channel},${t.message},${t.lengthBytes},"${t.values.replace(/"/g, '""')}"`
      )
      .join('\n');
    const blob = new Blob([header + body], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `traffic_${Date.now()}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const activeFilterSummary =
    channelFilter === 'ALL' && dirFilter === 'ALL'
      ? t("Tümü")
      : `${channelFilter === 'ALL' ? t("Tüm Kanallar") : channelFilter} · ${dirFilter === 'ALL' ? t("Tümü") : dirFilter}`;

  const rowMenu = (row: TrafficRecord): MenuItem[] => [
    { label: t('Çöz (alanları göster)'), onClick: () => pick(row) },
    'sep',
    { label: t('Bu mesajı süz'), onClick: () => { setQuery(row.message); setDirFilter('ALL'); } },
    { label: t('Bu kanalı süz'), onClick: () => setChannelFilter(row.channel) },
    { label: t('Yalnızca bu yön'), onClick: () => setDirFilter(row.direction === 'RX' ? 'RX' : 'TX') },
    { label: t('Süzgeçleri temizle'), disabled: query === '' && channelFilter === 'ALL' && dirFilter === 'ALL', onClick: () => { setQuery(''); setChannelFilter('ALL'); setDirFilter('ALL'); } },
    ...(onShowMessageClass || onCreateInBench
      ? (['sep',
          ...(onShowMessageClass ? [{ label: t('Mesajlar panelinde göster'), onClick: () => onShowMessageClass(row.message) }] : []),
          ...(onCreateInBench
            ? [{ label: t("Etkileşimli Bench'te gönderim satırı ekle"), disabled: !benchOpen, hint: benchOpen ? undefined : t('Önce Bench açılmalı'), onClick: () => onCreateInBench(row.message) }]
            : []),
        ] as MenuItem[])
      : []),
    'sep',
    { label: t('Baytları kopyala (hex)'), disabled: !(row.raw || row.values), onClick: () => copyText(row.raw || row.values) },
    { label: t('Satırı kopyala'), onClick: () => copyText([row.timeSec.toFixed(6), row.channel, row.direction, row.message, row.lengthBytes, row.raw || row.values, row.test || ''].join('\t')) },
  ];
  const markMenu = (mark: TraceMark): MenuItem[] => [
    { label: t('Metni kopyala'), onClick: () => copyText(mark.text) },
    { label: t('Bu testin satırlarını süz'), disabled: !mark.test, onClick: () => setQuery(mark.test || '') },
    { label: mark.kind === 'log' ? t('Logları gizle') : t('Adımları gizle'), onClick: () => (mark.kind === 'log' ? setShowLogs(false) : setShowSteps(false)) },
  ];

  return (
    <div className="flex flex-1 min-h-0 overflow-hidden bg-slate-50 dark:bg-[#0B0F17]">
      {ctxMenu}
      {/* Left/Main: Clean IDE Menu Bar + Live Comm Traffic Log */}
      <main className="flex-1 min-w-0 flex flex-col min-h-0 overflow-hidden">
        <div
          ref={menuRef}
          className="px-4 h-10 border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101622] flex items-center justify-between gap-3 shrink-0 relative z-20"
        >
          <div className="flex items-center gap-1 text-xs">
            {/* TRAFİK DROPDOWN */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setOpenMenu((m) => (m === 'traffic' ? null : 'traffic'))}
                className={`px-2.5 py-1.5 rounded flex items-center gap-1.5 font-medium transition-colors whitespace-nowrap ${
                  openMenu === 'traffic'
                    ? 'bg-slate-100 dark:bg-slate-800 text-sky-600 dark:text-sky-400'
                    : 'text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800/70'
                }`}
              >
                <Activity className="w-3.5 h-3.5 text-sky-500" />
                <span>{t("Trafik")}</span>
                <ChevronDown className="w-3 h-3 text-slate-400" />
              </button>

              {openMenu === 'traffic' && (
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
                    {isPaused ? t("Akışı Devam Ettir") : t("Akışı Duraklat")}
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      handleExportTrafficCsv();
                      setOpenMenu(null);
                    }}
                    className="w-full px-3 py-1.5 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center justify-between"
                  >
                    <span className="flex items-center gap-2">
                      <Download className="w-3.5 h-3.5 text-sky-500" />
                      {t("traffic.csv İndir")}
                    </span>
                    <span className="font-mono text-[10px] text-slate-400">.csv</span>
                  </button>

                  <div className="my-1 border-t border-slate-200 dark:border-slate-800" />

                  <button
                    type="button"
                    onClick={() => {
                      onClearTraffic();
                      setOpenMenu(null);
                    }}
                    className="w-full px-3 py-1.5 text-left text-rose-500 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center gap-2"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    {t("Logları Temizle")}
                  </button>
                </div>
              )}
            </div>

            {/* FİLTRE DROPDOWN */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setOpenMenu((m) => (m === 'filter' ? null : 'filter'))}
                className={`px-2.5 py-1.5 rounded flex items-center gap-1.5 font-medium transition-colors whitespace-nowrap ${
                  openMenu === 'filter'
                    ? 'bg-slate-100 dark:bg-slate-800 text-sky-600 dark:text-sky-400'
                    : 'text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800/70'
                }`}
              >
                <Filter className="w-3.5 h-3.5 text-slate-400" />
                <span>{t('Filtre')}: {activeFilterSummary}</span>
                <ChevronDown className="w-3 h-3 text-slate-400" />
              </button>

              {openMenu === 'filter' && (
                <div className="absolute left-0 top-full mt-1 w-56 rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] shadow-xl py-1.5 z-50 text-xs">
                  <div className="px-3 py-1 text-[10px] font-mono uppercase tracking-wider text-slate-400">
                    {t("Kanal")}
                  </div>
                  {channels.map((c) => (
                    <button
                      key={c}
                      type="button"
                      onClick={() => {
                        setChannelFilter(c);
                        setOpenMenu(null);
                      }}
                      className="w-full px-3 py-1.5 text-left font-mono text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center justify-between"
                    >
                      <span>{c === 'ALL' ? t("Tüm Kanallar") : c}</span>
                      {channelFilter === c && <Check className="w-3.5 h-3.5 text-sky-500" />}
                    </button>
                  ))}

                  <div className="my-1 border-t border-slate-200 dark:border-slate-800" />

                  <div className="px-3 py-1 text-[10px] font-mono uppercase tracking-wider text-slate-400">
                    {t("Yön (Direction)")}
                  </div>
                  {(['ALL', 'RX', 'TX', 'TX-FAULT'] as const).map((d) => (
                    <button
                      key={d}
                      type="button"
                      onClick={() => {
                        setDirFilter(d);
                        setOpenMenu(null);
                      }}
                      className="w-full px-3 py-1.5 text-left font-mono text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center justify-between"
                    >
                      <span>{d === 'ALL' ? t("Tümü") : d}</span>
                      {dirFilter === d && <Check className="w-3.5 h-3.5 text-sky-500" />}
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div className="h-4 w-px bg-slate-200 dark:bg-slate-800 mx-1" />

            <div className="relative w-48 hidden sm:block">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                placeholder={t("Mesaj / alan ara...")}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                className="w-full pl-8 pr-2.5 py-1 text-xs rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
              />
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {focusTimeSec != null && (
              <button
                type="button"
                onClick={onClearFocus}
                title={t("Kurallar'dan gelen zaman penceresi; kaldırmak için tıklayın")}
                className="px-2 py-0.5 rounded border border-amber-500/50 bg-amber-500/10 text-amber-500 text-[11px] font-mono"
              >
                t={focusTimeSec.toFixed(2)} s ±0.5 s ✕
              </button>
            )}
            {onDecodeMany && (
              <button
                type="button"
                onClick={() => setShowFields((v) => !v)}
                title={t('Listede alan adları ve değerleri (projenin mesaj sınıflarıyla çözülür); kapalıyken ham baytlar')}
                className={`px-2 py-0.5 rounded border text-[11px] ${showFields ? 'border-sky-500/50 bg-sky-500/10 text-sky-500' : 'border-slate-200 dark:border-slate-700 text-slate-500'}`}
              >
                {t('Alanlar')}
              </button>
            )}
            {live && marks.length > 0 && (
              <>
                <button
                  type="button"
                  onClick={() => setShowSteps((v) => !v)}
                  title={t('Adımlar, doğrulamalar ve kural ihlalleri paketlerin arasında (results.jsonl; test bitince gelir)')}
                  className={`px-2 py-0.5 rounded border text-[11px] ${showSteps ? 'border-sky-500/50 bg-sky-500/10 text-sky-500' : 'border-slate-200 dark:border-slate-700 text-slate-500'}`}
                >
                  {t('Adımlar')}
                </button>
                <button
                  type="button"
                  onClick={() => setShowLogs((v) => !v)}
                  title={t('Testin log satırları (DUT geçişleri vb.)')}
                  className={`px-2 py-0.5 rounded border text-[11px] ${showLogs ? 'border-sky-500/50 bg-sky-500/10 text-sky-500' : 'border-slate-200 dark:border-slate-700 text-slate-500'}`}
                >
                  Log
                </button>
              </>
            )}
            <span className="text-[11px] font-mono text-slate-400 tabular-nums hidden md:inline">
              {filteredTraffic.length} {t('kayıt')}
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
              {isPaused ? t('Devam') : t('Duraklat')}
            </button>
          </div>
        </div>

        {showFields && missingClasses.length > 0 && (
          <div className="px-3 py-1.5 border-b border-amber-500/30 bg-amber-500/10 text-[11px] text-amber-700 dark:text-amber-300 flex flex-wrap items-center gap-2 shrink-0">
            <span>
              {fill(t('{n} mesajın alanları çözülemedi: sınıfları arayüzün okuduğu modüllerde yok (header paketi ve [tool.asl] messages).'), { n: missingClasses.length })}{' '}
              <span className="font-mono">{missingClasses.slice(0, 6).join(', ')}{missingClasses.length > 6 ? '…' : ''}</span>
            </span>
            {onShowMessageClass && (
              <button type="button" className="underline" onClick={() => onShowMessageClass(missingClasses[0])}>
                {t('Bench → Mesajlar (modülü ekle)')}
              </button>
            )}
          </div>
        )}
        <div className="flex-1 overflow-auto">
          <table className="w-full min-w-[700px] text-left border-collapse font-mono text-xs tabular-nums">
            <thead className="sticky top-0 z-10 bg-slate-100 dark:bg-[#131A27] border-b border-slate-200 dark:border-slate-800 text-[11px] text-slate-500 dark:text-slate-400">
              <tr>
                <th className="py-2 px-3 font-medium text-right w-24">time (s)</th>
                <th className="py-2 px-3 font-medium w-28">channel</th>
                <th className="py-2 px-3 font-medium w-24">dir</th>
                <th className="py-2 px-3 font-medium w-36">message</th>
                <th className="py-2 px-3 font-medium text-right w-16">len</th>
                <th className="py-2 px-3 font-medium">values</th>
                <th className="py-2 px-3 font-medium w-32">{live ? t("test") : t("kaynak")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200/70 dark:divide-slate-800/70">
              {rows.map(({ row, mark }) =>
                mark ? (
                  <tr key={mark.id} className={markStyle(mark)} onContextMenu={(e) => openCtx(e, markMenu(mark), `${mark.timeSec.toFixed(3)} s`)}>
                    <td className="py-1.5 px-3 text-right text-slate-500 dark:text-slate-400">{mark.timeSec.toFixed(3)}</td>
                    <td colSpan={5} className={`py-1.5 px-3 font-sans ${mark.kind === 'step' ? 'font-semibold' : ''} ${mark.kind === 'step' ? '' : 'pl-8'}`}>
                      <span className="font-mono mr-2">{markIcon(mark)}</span>
                      {mark.text}
                    </td>
                    <td className="py-1.5 px-3 text-slate-400 font-sans truncate max-w-[220px]" title={mark.test}>[{mark.test}]</td>
                  </tr>
                ) : (
                <tr
                  key={row.id}
                  onClick={() => pick(row)}
                  onContextMenu={(e) => openCtx(e, rowMenu(row), `${row.timeSec.toFixed(3)} s · ${row.message}`)}
                  title={nearViolation(row.timeSec) ? `${t('Yakın ihlal')}: ${nearViolation(row.timeSec)!.ruleName}` : undefined}
                  className={`cursor-pointer hover:bg-slate-100/70 dark:hover:bg-slate-800/40 ${selected?.id === row.id ? 'bg-sky-500/10' : ''} ${nearViolation(row.timeSec) ? 'bg-rose-500/5 shadow-[inset_2px_0_0_#F43F5E]' : ''}`}
                >
                  <td className="py-2 px-3 text-right text-slate-500 dark:text-slate-400">
                    {row.timeSec.toFixed(3)}
                  </td>
                  <td className="py-2 px-3 text-slate-700 dark:text-slate-300">
                    <span className="inline-flex items-center gap-1.5">
                      <span className="w-2 h-2 rounded-full" style={{ background: chColor(row.channel) }} />
                      {row.channel}
                    </span>
                  </td>
                  <td className="py-2 px-3">
                    {row.direction === 'RX' ? (
                      <span className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400">
                        <ArrowDownLeft className="w-3 h-3" /> RX
                      </span>
                    ) : row.direction === 'TX-FAULT' ? (
                      <span className="inline-flex items-center gap-1 text-rose-600 dark:text-rose-400 font-semibold">
                        <ShieldAlert className="w-3 h-3" /> TX-FAULT
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-sky-600 dark:text-sky-400">
                        <ArrowUpRight className="w-3 h-3" /> TX
                      </span>
                    )}
                  </td>
                  <td className="py-2 px-3 font-semibold text-slate-900 dark:text-white">
                    {row.message}
                  </td>
                  <td className="py-2 px-3 text-right text-slate-500 dark:text-slate-400">
                    {row.lengthBytes}
                  </td>
                  {(() => {
                    const d = showFields && onDecodeMany ? decodedCache.current.get(decodeKey(row)) : undefined;
                    if (d?.fields)
                      return (
                        <td className="py-2 px-3 text-slate-700 dark:text-slate-200 max-w-0 w-full" title={`${fieldText(d)}\n${row.raw || row.values}`}>
                          <div className="truncate">
                            {d.valid === false && <span className="text-rose-500 mr-1" title={t('Paket geçersiz (uzunluk ya da checksum).')}>✘</span>}
                            {ownFirst(d).map(([k, v]) => (
                              <span key={k} className={`mr-2.5 ${d.own && !d.own.includes(k) ? 'text-slate-400 dark:text-slate-500' : ''}`}>
                                <span className="text-slate-400">{k}=</span>
                                {typeof v === 'object' ? JSON.stringify(v) : String(v)}
                              </span>
                            ))}
                          </div>
                        </td>
                      );
                    return (
                      <td className="py-2 px-3 text-slate-700 dark:text-slate-200" title={d?.error ? `${t('Çözülemedi')}: ${d.error}` : undefined}>
                        {d?.error && <span className="text-amber-500 mr-1.5">⚠</span>}
                        {row.values}
                      </td>
                    );
                  })()}
                  <td className="py-2 px-3 text-slate-400 font-sans truncate max-w-[220px]" title={row.test || row.origin}>[{row.origin}]</td>
                </tr>
                )
              )}
            </tbody>
          </table>
        </div>
      </main>

      {/* Resizable & Pinnable Right Drawer: Message Registry, Counters, Last Values & Fault Injection */}
      <ResizableRightPanel
        title={t("Mesaj Kayıt Defteri (Registry)")}
        subtitle={live ? t("trafikten: ad · kanal · yön") : "(channel, signature) & msg.inject()"}
        defaultWidth={380}
      >
        <div className="flex-1 overflow-y-auto p-3 space-y-3">
          {benchPanel && (
            <div className="flex items-center gap-1 border-b border-slate-200 dark:border-slate-800 -mx-3 -mt-3 px-3 pb-0 mb-1 sticky -top-3 z-10 bg-white dark:bg-[#0E131D]">
              {(['detail', 'send'] as const).map((tab) => (
                <button
                  key={tab}
                  type="button"
                  onClick={() => setRightTab(tab)}
                  className={`px-3 py-2 text-xs font-semibold border-b-2 -mb-px ${
                    rightTab === tab
                      ? 'border-sky-500 text-sky-600 dark:text-sky-400'
                      : 'border-transparent text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
                  }`}
                >
                  {tab === 'detail' ? t('Ayrıntı') : t('Gönder')}
                </button>
              ))}
            </div>
          )}
          {benchPanel && rightTab === 'send' && <div className="space-y-2">{benchPanel}</div>}
          {(!benchPanel || rightTab === 'detail') && (<>
          {selected && (
            <div className="p-3.5 rounded-lg border border-sky-500/40 bg-sky-500/5 space-y-2 text-xs">
              <div className="flex items-center justify-between gap-2">
                <div className="font-mono font-semibold text-slate-900 dark:text-white">
                  {selected.message} <span className="font-normal text-slate-400">{selected.direction} · {selected.channel} · {selected.lengthBytes}B</span>
                </div>
                <button type="button" onClick={() => setSelected(null)} className="text-slate-400 hover:text-slate-200 text-[11px]">✕</button>
              </div>
              <div className="font-mono text-[11px] text-slate-500">
                t={selected.timeSec.toFixed(3)} s{selected.signature ? ` · ${selected.signature}` : ''}{selected.test ? ` · ${selected.test}` : ''}
              </div>
              {onDecode && !decoded && <div className="text-[11px] text-slate-400">{t('Çözülüyor…')}</div>}
              {decoded?.error && <div className="text-[11px] text-amber-600 dark:text-amber-300">{t('Çözülemedi')}: {decoded.error}</div>}
              {decoded?.fields && (
                <table className="w-full font-mono text-[11px]">
                  <tbody>
                    {decoded.fields.map(([k, v]) => (
                      <tr key={k} className="border-b border-slate-200/60 dark:border-slate-800/60 last:border-0">
                        <td className="py-0.5 pr-2 text-slate-400">{k}</td>
                        <td className="py-0.5 text-slate-900 dark:text-white break-all">{Array.isArray(v) ? `[${v.join(', ')}]` : String(v)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              {decoded?.valid === false && <div className="text-[11px] text-rose-500">{t('Paket geçersiz (uzunluk ya da checksum).')}</div>}
              <div className="font-mono text-[10px] text-slate-500 break-all bg-white dark:bg-[#131A27] px-2 py-1 rounded border border-slate-200/70 dark:border-slate-800">
                {selected.raw || selected.values}
              </div>
            </div>
          )}
          {messages.length === 0 && (
            <div className="p-4 text-xs text-slate-400">{live ? t('Henüz trafik yok.') : t('Mesaj sınıfları koddan okunur; canlı modda bu liste sonraki sürümde dolacak.')}</div>
          )}
          {messages.map((msg) => (
            <div
              key={msg.id}
              className="p-3.5 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0B0F17] space-y-2 text-xs"
            >
              <div className="flex items-center justify-between gap-2">
                <div>
                  <div className="font-mono font-semibold text-slate-900 dark:text-white">
                    {msg.name}{' '}
                    <span className="text-[11px] font-normal text-slate-400">({msg.family})</span>
                  </div>
                  <div className="font-mono text-[11px] text-sky-600 dark:text-sky-400">
                    {msg.channel} · {msg.direction} · {msg.periodSec ? `${msg.periodSec}s` : 'event'} · {msg.lengthBytes}B
                  </div>
                </div>
                <div className="text-right font-mono tabular-nums text-[11px] text-slate-500">
                  {msg.direction === 'RX' ? `RX: ${msg.rxCount}` : `TX: ${msg.txCount}`}
                </div>
              </div>

              <div className="font-mono text-[11px] text-slate-600 dark:text-slate-300 bg-white dark:bg-[#131A27] px-2.5 py-1.5 rounded border border-slate-200/70 dark:border-slate-800">
                {msg.lastValues}
              </div>

              {msg.direction !== 'RX' && !live && (
                <div className="pt-1 flex items-center justify-between gap-2">
                  <select
                    aria-label={`${msg.name} fault injection`}
                    value={msg.faultInjection}
                    onChange={(e) =>
                      onChangeFaultInjection(
                        msg.id,
                        e.target.value as MessageDefinition['faultInjection']
                      )
                    }
                    className="flex-1 px-2 py-1 text-[11px] font-mono rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] text-slate-800 dark:text-slate-200"
                  >
                    <option value="none">{t("Fault: Yok (Nominal)")}</option>
                    <option value="bad_checksum">Fault.bad_checksum()</option>
                    <option value="bad_length(+4)">Fault.bad_length(+4)</option>
                    <option value="flip(bit0)">Fault.flip(0)</option>
                  </select>

                  <button
                    type="button"
                    onClick={() => onSendMessageOnce(msg.id)}
                    className="px-2.5 py-1 text-[11px] font-mono font-medium rounded bg-sky-600 hover:bg-sky-500 text-white flex items-center gap-1 shrink-0"
                  >
                    <Send className="w-3 h-3" />
                    send()
                  </button>
                </div>
              )}
            </div>
          ))}
          </>)}
        </div>
      </ResizableRightPanel>
    </div>
  );
};
