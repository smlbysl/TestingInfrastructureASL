import React, { useEffect, useRef, useState } from 'react';
import { LiveStationFields } from './LiveStationFields';
import { AdapterFilterBox } from './AdapterFilterBox';
import { NewVariantBox } from './NewVariantBox';
import * as L from '../live';
import {
  Activity,
  ArrowDown,
  Boxes,
  Cable,
  Check,
  ChevronDown,
  CircuitBoard,
  Cpu,
  Download,
  ExternalLink,
  FileCode,
  FolderOpen,
  LayoutGrid,
  Mail,
  Network,
  Pencil,
  Plus,
  Power,
  RefreshCw,
  Send,
  Server,
  ShieldCheck,
  Sliders,
  Terminal,
  Trash2,
  Unplug,
  User,
  X,
  Zap,
} from 'lucide-react';
import {
  AdapterKind,
  ChannelConfig,
  DevUnitState,
  FilterMode,
  MessageDefinition,
  RuleDefinition,
  RuleViolation,
  SimNodeConfig,
  StationConfig,
  TestCaseSpec,
  TrafficRecord,
  VariantId,
  WorkspaceTab,
} from '../types/bench';
import { ResizableRightPanel } from './ResizableRightPanel';
import { SimulationSetup } from './SimulationSetup';
import { StationEditor } from './StationEditor';
import { PartsMode } from './BenchParts';
import { UtsServicePanel } from './UtsServicePanel';
import { useT } from '../i18n';

type InspectorSelection =
  | { kind: 'station' }
  | { kind: 'testnode' }
  | { kind: 'comm' }
  | { kind: 'messages' }
  | { kind: 'rules_summary' }
  | { kind: 'dev' }
  | { kind: 'psu' }
  | { kind: 'channel'; id: string }
  | { kind: 'adapter'; id: string }
  | { kind: 'node'; id: string }
  | { kind: 'services_all' }
  | { kind: 'service'; id: 'CommLogger' | 'ErrorLog' | 'MonitorService' };

export type MainSubTab = 'modular' | 'canoe' | 'bench' | 'services' | 'file' | 'header' | 'messages' | 'live';

interface StationBenchViewProps {
  station: StationConfig;
  allStations: StationConfig[];
  benchOpen: boolean;
  dev: DevUnitState;
  messages: MessageDefinition[];
  traffic?: TrafficRecord[];
  runOwner?: 'idle' | 'ui' | 'vscode';
  /** Canlı: açık Bench'teki DUT'un go_<DURUM> istekleri. */
  dutRequests?: string[];
  onDutRequest?: (state: string) => void;
  rules: RuleDefinition[];
  violations: RuleViolation[];
  tests: TestCaseSpec[];
  localOverridesCount: number;
  onToggleBenchOpen: () => void;
  onNavigateTab: (tab: WorkspaceTab) => void;
  onSendMessageOnce: (msgId: string) => void;
  onSelectStation: (id: string) => void;
  onCreateStation: (
    newId: string,
    label: string,
    description: string,
    baseId: string
  ) => void;
  variants: VariantId[];
  variantLocked: boolean;
  onSelectVariant: (variant: VariantId) => void;
  onUpdateStation: (updated: StationConfig) => void;
  onUpdateDev: (patch: Partial<DevUnitState>) => void;
  onToggleChannelConnection: (channelId: string) => void;
  onDevAction: (action: 'power_on' | 'power_off' | 'power_cycle' | 'run_ibit') => void;
  onTogglePsuOutput: () => void;
  onChangePsuTarget: (v: number, i: number) => void;
  onChangeNodeScenario: (nodeId: string, scenario: string) => void;
  onToggleNodeEnabled: (nodeId: string) => void;
  onToggleService: (serviceId: 'CommLogger' | 'ErrorLog' | 'MonitorService') => void;
  onApplyStation: () => void;
  /** Canlı mod: etkileşimli Bench paneli (Bench sekmesi → Etkileşimli). */
  interactive?: React.ReactNode;
  /** Canlı mod: projenin header düzenleyicisi (Bench sekmesi → Header). */
  header?: React.ReactNode;
  /** Canlı mod: Mesajlar paneli (sınıflar, nesneler, eksik [tool.asl] messages). */
  messagesPanel?: React.ReactNode;
  /** Dışarıdan bir alt sekmeye geçmek için (n her istekte artar). */
  openSubTab?: { tab: MainSubTab; n: number } | null;
  /** İstasyon dosyası düzenleyici (canlı modda sunucuya yazar). */
  editor?: {
    live: boolean;
    variant?: string;
    variantChannels?: string[];
    defaultStation: string;
    defaults: Record<string, any>;
    onStationsChanged: () => Promise<void> | void;
    onApply: () => Promise<unknown> | void;
  };
}

/** Canlı: istasyonda olmayan bir parçanın yeri (DUT, güç kaynağı): kesik çizgili "+ ekle" kartı. */

export const StationBenchView: React.FC<StationBenchViewProps> = ({
  station,
  allStations,
  benchOpen,
  dev,
  messages,
  traffic = [],
  runOwner = 'idle',
  dutRequests = [],
  onDutRequest = () => {},
  rules,
  violations,
  tests,
  localOverridesCount,
  onToggleBenchOpen,
  onNavigateTab,
  onSendMessageOnce,
  onSelectStation,
  onCreateStation,
  variants,
  variantLocked,
  onSelectVariant,
  onUpdateStation,
  onUpdateDev,
  onToggleChannelConnection,
  onDevAction,
  onTogglePsuOutput,
  onChangePsuTarget,
  onChangeNodeScenario,
  onToggleNodeEnabled,
  onToggleService,
  onApplyStation,
  editor,
  interactive,
  header,
  messagesPanel,
  openSubTab,
}) => {
  const t = useT();
  const [selection, setSelectionState] = useState<InspectorSelection>({ kind: 'station' });
  const [inspectorOpen, setInspectorOpen] = useState(true);
  const [mainSubTab, setMainSubTab] = useState<MainSubTab>('modular');
  useEffect(() => {
    if (openSubTab) setMainSubTab(openSubTab.tab);
  }, [openSubTab?.n]);
  // canlı: Ekle menüsü ve "+ ekle" kartları istasyon dosyası görünümünde parça penceresini açar
  const liveEditor = !!editor?.live;
  const [liveSchema, setLiveSchema] = useState<any>(null);
  useEffect(() => {
    if (liveEditor && !liveSchema) L.api('schema').then(setLiveSchema).catch(() => {});
  }, [liveEditor, liveSchema]);
  const liveVia = (name: string) => station.channels.find((c) => c.name === name)?.role || '';
  const liveSectionNames = Array.from(new Set(station.channels.map((c) => c.role).filter(Boolean)));
  const [partsAction, setPartsAction] = useState<{ kind: PartsMode; n: number } | null>(null);
  const quickAdd = (kind: PartsMode) => {
    setMainSubTab('file');
    setPartsAction((a) => ({ kind, n: (a?.n ?? 0) + 1 }));
    setOpenMenu(null);
  };
  const noDut = liveEditor && station.dutClass === '';
  const noPower = liveEditor && station.hasPower === false;
  const [busSheet, setBusSheet] = useState<string>('ALL');
  const [checkOutput, setCheckOutput] = useState<string[] | null>(null);
  const [showTomlModal, setShowTomlModal] = useState(false);
  const [showNewStationModal, setShowNewStationModal] = useState(false);
  const [openMenu, setOpenMenu] = useState<'bench' | 'add' | null>(null);
  const [selectedMsgId, setSelectedMsgId] = useState<string | null>(messages[0]?.id || null);

  const [newIdInput, setNewIdInput] = useState('');
  const [newLabelInput, setNewLabelInput] = useState('');
  const [newDescInput, setNewDescInput] = useState('');
  const [newBaseId, setNewBaseId] = useState(station.id);

  const menuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const handleOutside = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setOpenMenu(null);
      }
    };
    window.addEventListener('mousedown', handleOutside);
    return () => window.removeEventListener('mousedown', handleOutside);
  }, []);

  const setSelection = (next: InspectorSelection) => {
    setSelectionState(next);
    setInspectorOpen(true);
  };

  const visibleChannels = station.channels.filter(
    (c) => !c.variantOnly || c.variantOnly === station.variant
  );

  const displayedChannels =
    busSheet === 'ALL'
      ? visibleChannels
      : visibleChannels.filter((c) => c.name === busSheet);

  const isSelected = (target: InspectorSelection) => {
    if (target.kind !== selection.kind) return false;
    if ('id' in target && 'id' in selection) return target.id === selection.id;
    return true;
  };

  const selectedChannel =
    selection.kind === 'channel' || selection.kind === 'adapter'
      ? visibleChannels.find((c) => c.id === selection.id)
      : undefined;
  const selectedNode =
    selection.kind === 'node'
      ? station.nodes.find((n) => n.id === selection.id)
      : undefined;
  const selectedService =
    selection.kind === 'service'
      ? station.services.find((s) => s.id === selection.id)
      : undefined;

  const handleRunStationCheck = () => {
    const diffs: string[] = [];
    if (!benchOpen) diffs.push(t("! Bench kapalı (open() bekleniyor)"));
    visibleChannels.forEach((c) => {
      diffs.push(
        c.connected
          ? `✓ ${c.name} (${c.adapter}): ${c.physicalSettings}`
          : `✖ ${c.name} (${c.adapter}): ${t('Hat bağlantısı kesik')}`
      );
    });
    if (localOverridesCount > 0) {
      diffs.push(`~ local.toml: ${localOverridesCount} ${t('uygulanmamış değişiklik')}`);
    } else {
      diffs.push(`✓ ${station.id}.toml ${t('ile canlı durum senkron')}`);
    }
    setCheckOutput(diffs);
  };

  const generateTomlContent = () => {
    const lines = [
      `# stations/local.toml (overrides stations/${station.id}.toml)`,
      `project = "asl_dev_project:DevBench"`,
      `variant = "${station.variant}"`,
      ``,
    ];
    if (station.httpComUrl) {
      lines.push(`[httpcom]`, `url = "${station.httpComUrl}"`, ``);
    }
    lines.push(`[channels]`);
    visibleChannels.forEach((c) => {
      lines.push(
        `"${c.name}" = { via = "${c.adapter}", settings = "${c.physicalSettings}", filter = "${c.filterMode}" }`
      );
    });
    lines.push(
      ``,
      `[power]`,
      `type = "${station.power.type}"`,
      `model = "${station.power.model}"`,
      `host = "${station.power.host}"`,
      ``,
      `[power.output.1]`,
      `voltage = ${station.power.setVoltageV.toFixed(2)}`,
      `current = ${station.power.setCurrentA.toFixed(2)}`,
      ``
    );
    station.nodes.forEach((n) => {
      lines.push(
        `[nodes.${n.name}]`,
        `class = "${n.className}"`,
        `channel = "${n.channel}"`,
        `scenario = "${n.activeScenario}"`,
        `enabled = ${n.enabled}`,
        ``
      );
    });
    return lines.join('\n');
  };

  const handleDownloadToml = () => {
    const blob = new Blob([generateTomlContent()], { type: 'text/plain;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `local_${station.id}.toml`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const updateChannel = (channelId: string, patch: Partial<ChannelConfig>) => {
    onUpdateStation({
      ...station,
      channels: station.channels.map((c) => (c.id === channelId ? { ...c, ...patch } : c)),
    });
  };

  const updateNode = (nodeId: string, patch: Partial<SimNodeConfig>) => {
    onUpdateStation({
      ...station,
      nodes: station.nodes.map((n) => (n.id === nodeId ? { ...n, ...patch } : n)),
    });
  };

  const handleAddNode = () => {
    const id = `node-${Date.now()}`;
    const defaultCh =
      busSheet !== 'ALL' ? busSheet : visibleChannels[0]?.name || 'rs422.0';
    const created: SimNodeConfig = {
      id,
      name: `node_${station.nodes.length + 1}`,
      className: 'CustomSimNode',
      channel: defaultCh,
      scenarios: ['normal', 'timeout', 'fault'],
      activeScenario: 'normal',
      enabled: true,
      description: t("Özel simülasyon düğümü"),
      txPeriodSec: 0.5,
    };
    onUpdateStation({ ...station, nodes: [...station.nodes, created] });
    setSelection({ kind: 'node', id });
    setOpenMenu(null);
  };

  const handleDeleteNode = (nodeId: string) => {
    onUpdateStation({
      ...station,
      nodes: station.nodes.filter((n) => n.id !== nodeId),
    });
    setSelection({ kind: 'station' });
  };

  const handleCreateStationSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const cleanId = newIdInput.trim().toLowerCase().replace(/[^a-z0-9_-]/g, '_');
    if (!cleanId) return;
    onCreateStation(
      cleanId,
      newLabelInput.trim() || `${cleanId} (Custom Bench)`,
      newDescInput.trim() || t("Özel test istasyonu yapılandırması"),
      newBaseId
    );
    setSelection({ kind: 'station' });
    setNewIdInput('');
    setNewLabelInput('');
    setNewDescInput('');
    setShowNewStationModal(false);
  };

  const devStateTone =
    dev.state === 'OPERATIONAL'
      ? 'text-emerald-600 dark:text-emerald-400'
      : dev.state === 'LOST' || dev.state === 'FAULT' || dev.state === 'NO_RESPONSE'
        ? 'text-rose-500'
        : dev.state === 'OFF'
          ? 'text-slate-400'
          : 'text-amber-500';

  const inspectorTitle =
    selection.kind === 'station'
      ? `Bench Config (${station.id})`
      : selection.kind === 'testnode'
        ? t("Test modülü (pytest)")
        : selection.kind === 'comm'
          ? 'Comm'
          : selection.kind === 'messages'
            ? `${t('Comm Mesajları')} (${messages.length})`
            : selection.kind === 'rules_summary'
              ? t("RuleEngine (varsayılan / run / suite / test)")
              : selection.kind === 'dev'
                ? t("DUT / DEV Yapılandırma")
                : selection.kind === 'psu'
                  ? 'PS — Power Supply'
                  : selection.kind === 'channel'
                    ? `Channel: ${selectedChannel?.name || ''}`
                    : selection.kind === 'adapter'
                      ? `Adapter: ${selectedChannel?.adapter || ''}`
                      : selection.kind === 'node'
                        ? `Node: ${selectedNode?.name || ''}`
                        : selection.kind === 'services_all'
                          ? 'Servisler (Bench Services)'
                          : `Servis: ${selectedService?.name || ''}`;

  return (
    <div className="flex flex-1 min-h-0 overflow-hidden bg-slate-50 dark:bg-[#0B0F17] relative">
      {/* MAIN WORKSPACE */}
      <main className="flex-1 min-w-0 flex flex-col min-h-0 overflow-hidden">
        {/* Clean IDE-Style Menu Bar */}
        <div
          ref={menuRef}
          className="px-4 h-10 border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-[#101622] flex items-center justify-between gap-4 shrink-0 relative z-20"
        >
          <div className="flex items-center gap-1 text-xs">
            {/* BENCH MENU DROPDOWN */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setOpenMenu((m) => (m === 'bench' ? null : 'bench'))}
                className={`px-2.5 py-1.5 rounded flex items-center gap-1.5 font-medium transition-colors ${
                  openMenu === 'bench'
                    ? 'bg-slate-100 dark:bg-slate-800 text-sky-600 dark:text-sky-400'
                    : 'text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800/70'
                }`}
              >
                <Cpu className="w-3.5 h-3.5 text-sky-500" />
                <span>Bench</span>
                <span className="font-mono text-[11px] text-slate-400">({station.id})</span>
                <ChevronDown className="w-3 h-3 text-slate-400" />
              </button>

              {openMenu === 'bench' && (
                <div className="absolute left-0 top-full mt-1 w-64 rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] shadow-xl py-1.5 z-50 text-xs">
                  <div className="px-3 py-1 text-[10px] font-mono uppercase tracking-wider text-slate-400">
                    {t("Aktif Bench Seç")}
                  </div>
                  {allStations.map((st) => (
                    <button
                      key={st.id}
                      type="button"
                      onClick={() => {
                        onSelectStation(st.id);
                        setSelection({ kind: 'station' });
                        setBusSheet('ALL');
                        setCheckOutput(null);
                        setOpenMenu(null);
                      }}
                      className="w-full px-3 py-1.5 text-left hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center justify-between gap-2"
                    >
                      <span className="font-mono text-slate-800 dark:text-slate-200 truncate">
                        {st.label}
                      </span>
                      {st.id === station.id && <Check className="w-3.5 h-3.5 text-sky-500 shrink-0" />}
                    </button>
                  ))}

                  <div className="my-1 border-t border-slate-200 dark:border-slate-800" />

                  <button
                    type="button"
                    onClick={() => {
                      setOpenMenu(null);
                      if (editor?.live) {
                        setMainSubTab('file');
                        return;
                      }
                      setNewBaseId(station.id);
                      setShowNewStationModal(true);
                    }}
                    className="w-full px-3 py-1.5 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center gap-2"
                  >
                    <Plus className="w-3.5 h-3.5 text-sky-500" />
                    {t("Yeni Bench Oluştur...")}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setOpenMenu(null);
                      if (liveEditor) return setMainSubTab('file');
                      setSelection({ kind: 'station' });
                    }}
                    className="w-full px-3 py-1.5 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center gap-2"
                  >
                    <Sliders className="w-3.5 h-3.5 text-slate-400" />
                    {t("Bench Özelliklerini Düzenle")}
                  </button>

                  <div className="my-1 border-t border-slate-200 dark:border-slate-800" />

                  <button
                    type="button"
                    onClick={() => {
                      handleRunStationCheck();
                      setOpenMenu(null);
                    }}
                    className="w-full px-3 py-1.5 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center justify-between"
                  >
                    <span>{t("Doğrula (station check)")}</span>
                    <span className="font-mono text-[10px] text-slate-400">check</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      onApplyStation();
                      setCheckOutput([t("✓ Ayarlar istasyona ve local.toml dosyasına uygulandı.")]);
                      setOpenMenu(null);
                    }}
                    className="w-full px-3 py-1.5 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center justify-between"
                  >
                    <span>{t("Değişiklikleri Uygula")}</span>
                    <span className="font-mono text-[10px] text-sky-500">
                      apply{localOverridesCount > 0 ? ` (${localOverridesCount})` : ''}
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setShowTomlModal(true);
                      setOpenMenu(null);
                    }}
                    className="w-full px-3 py-1.5 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center justify-between"
                  >
                    <span>{t("local.toml Önizle / İndir")}</span>
                    <span className="font-mono text-[10px] text-slate-400">.toml</span>
                  </button>
                </div>
              )}
            </div>

            {/* EKLE MENU DROPDOWN */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setOpenMenu((m) => (m === 'add' ? null : 'add'))}
                className={`px-2.5 py-1.5 rounded flex items-center gap-1.5 font-medium transition-colors ${
                  openMenu === 'add'
                    ? 'bg-slate-100 dark:bg-slate-800 text-sky-600 dark:text-sky-400'
                    : 'text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800/70'
                }`}
              >
                <Plus className="w-3.5 h-3.5 text-slate-400" />
                <span>{t("Ekle")}</span>
                <ChevronDown className="w-3 h-3 text-slate-400" />
              </button>

              {openMenu === 'add' && liveEditor && (
                <div className="absolute left-0 top-full mt-1 w-56 rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] shadow-xl py-1.5 z-50 text-xs">
                  {(
                    [
                      ['adapter', t('Adaptör / kanal bağlantısı'), Cable, 'text-sky-500'],
                      ['dut', station.dutClass ? t('DUT değiştir') : t('DUT ekle'), CircuitBoard, 'text-emerald-500'],
                      ['power', station.hasPower ? t('Güç kaynağı değiştir') : t('Güç kaynağı ekle'), Zap, 'text-amber-500'],
                      ['node', t('Node ekle'), Boxes, 'text-sky-500'],
                      ['new', t('Yeni Bench (istasyon)…'), Cpu, 'text-emerald-500'],
                    ] as [PartsMode, string, React.ComponentType<{ className?: string }>, string][]
                  ).map(([kind, label, Icon, tone]) => (
                    <button
                      key={kind}
                      type="button"
                      onClick={() => quickAdd(kind)}
                      className="w-full px-3 py-1.5 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center gap-2"
                    >
                      <Icon className={`w-3.5 h-3.5 ${tone}`} />
                      {label}
                    </button>
                  ))}
                </div>
              )}
              {openMenu === 'add' && !liveEditor && (
                <div className="absolute left-0 top-full mt-1 w-52 rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] shadow-xl py-1.5 z-50 text-xs">
                  <button
                    type="button"
                    onClick={handleAddNode}
                    className="w-full px-3 py-1.5 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center gap-2"
                  >
                    <Boxes className="w-3.5 h-3.5 text-sky-500" />
                    {t("Simülasyon Node Ekle")}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setNewBaseId(station.id);
                      setShowNewStationModal(true);
                      setOpenMenu(null);
                    }}
                    className="w-full px-3 py-1.5 text-left text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center gap-2"
                  >
                    <Cpu className="w-3.5 h-3.5 text-emerald-500" />
                    {t("Yeni Bench Config")}
                  </button>
                </div>
              )}
            </div>

            <div className="h-4 w-px bg-slate-200 dark:bg-slate-800 mx-1.5" />

            {/* CLEAN SUB-VIEW SWITCHER INSIDE MENU BAR */}
            <button
              type="button"
              onClick={() => setMainSubTab('modular')}
              className={`px-2.5 py-1.5 rounded flex items-center gap-1.5 font-medium transition-colors ${
                mainSubTab === 'modular'
                  ? 'bg-sky-500/10 text-sky-600 dark:text-sky-400'
                  : 'text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
              }`}
            >
              <LayoutGrid className="w-3.5 h-3.5" />
              {t("Modüler")}
            </button>
            <button
              type="button"
              onClick={() => setMainSubTab('canoe')}
              className={`px-2.5 py-1.5 rounded flex items-center gap-1.5 font-medium transition-colors ${
                mainSubTab === 'canoe'
                  ? 'bg-sky-500/10 text-sky-600 dark:text-sky-400'
                  : 'text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
              }`}
            >
              <Cable className="w-3.5 h-3.5" />
              {t("Şema (CANoe)")}
            </button>
            <button
              type="button"
              onClick={() => setMainSubTab('bench')}
              className={`px-2.5 py-1.5 rounded flex items-center gap-1.5 font-medium transition-colors ${
                mainSubTab === 'bench'
                  ? 'bg-sky-500/10 text-sky-600 dark:text-sky-400'
                  : 'text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
              }`}
            >
              <Network className="w-3.5 h-3.5" />
              {t("Hatlar")}
            </button>
            <button
              type="button"
              onClick={() => setMainSubTab('services')}
              className={`px-2.5 py-1.5 rounded flex items-center gap-1.5 font-medium transition-colors ${
                mainSubTab === 'services'
                  ? 'bg-sky-500/10 text-sky-600 dark:text-sky-400'
                  : 'text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
              }`}
            >
              <Server className="w-3.5 h-3.5" />
              {t("Servisler")}
            </button>
            <button
              type="button"
              onClick={() => setMainSubTab('file')}
              className={`px-2.5 py-1.5 rounded flex items-center gap-1.5 font-medium transition-colors ${
                mainSubTab === 'file'
                  ? 'bg-sky-500/10 text-sky-600 dark:text-sky-400'
                  : 'text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
              }`}
            >
              <FileCode className="w-3.5 h-3.5" />
              {t("İstasyon dosyası")}
            </button>
            {header && (
              <button
                type="button"
                onClick={() => setMainSubTab('header')}
                className={`px-2.5 py-1.5 rounded flex items-center gap-1.5 font-medium transition-colors ${
                  mainSubTab === 'header'
                    ? 'bg-sky-500/10 text-sky-600 dark:text-sky-400'
                    : 'text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
                }`}
              >
                <FileCode className="w-3.5 h-3.5" />
                {t("Header")}
              </button>
            )}
            {messagesPanel && (
              <button
                type="button"
                onClick={() => setMainSubTab('messages')}
                className={`px-2.5 py-1.5 rounded flex items-center gap-1.5 font-medium transition-colors ${
                  mainSubTab === 'messages'
                    ? 'bg-sky-500/10 text-sky-600 dark:text-sky-400'
                    : 'text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
                }`}
              >
                <FileCode className="w-3.5 h-3.5" />
                {t("Mesajlar")}
              </button>
            )}
            {interactive && (
              <button
                type="button"
                onClick={() => setMainSubTab('live')}
                className={`px-2.5 py-1.5 rounded flex items-center gap-1.5 font-medium transition-colors ${
                  mainSubTab === 'live'
                    ? 'bg-sky-500/10 text-sky-600 dark:text-sky-400'
                    : 'text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
                }`}
              >
                <Zap className="w-3.5 h-3.5" />
                {t("Etkileşimli")}
              </button>
            )}
          </div>

          <div className="flex items-center gap-2 text-xs shrink-0">
            {localOverridesCount > 0 && (
              <button
                type="button"
                onClick={() => {
                  onApplyStation();
                  setCheckOutput([t("✓ Ayarlar istasyona ve local.toml dosyasına uygulandı.")]);
                }}
                className="px-2.5 py-1 text-[11px] font-mono font-medium rounded bg-sky-600 hover:bg-sky-500 text-white"
              >
                apply ({localOverridesCount})
              </button>
            )}
            <span className="text-[11px] font-mono text-slate-400 hidden md:inline">
              {station.label} · Varyant {station.variant}
            </span>
          </div>
        </div>

        {/* Station Check Strip */}
        {checkOutput && (
          <div className="mx-4 mt-3 p-2.5 rounded border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131A27] font-mono text-xs flex items-center justify-between gap-2 shrink-0">
            <div className="flex flex-wrap gap-x-4 gap-y-1">
              {checkOutput.map((line, i) => (
                <span
                  key={i}
                  className={
                    line.startsWith('✖')
                      ? 'text-rose-500'
                      : line.startsWith('!') || line.startsWith('~')
                        ? 'text-amber-500'
                        : 'text-emerald-600 dark:text-emerald-400'
                  }
                >
                  {line}
                </span>
              ))}
            </div>
            <button
              type="button"
              onClick={() => setCheckOutput(null)}
              className="text-slate-400 hover:text-slate-200 shrink-0"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        {/* SUB-TAB: CANoe Simulation Setup benzeri hat/node şeması */}
        {mainSubTab === 'canoe' && (
          <div className="flex-1 min-h-0 p-4 flex flex-col overflow-auto">
            <SimulationSetup
              station={station}
              dev={dev}
              benchOpen={benchOpen}
              runOwner={runOwner}
              traffic={traffic}
              rules={rules}
              violations={violations}
              onOpen={(t) => setSelection(t)}
              live={liveEditor ? { hasDut: !noDut, hasPower: !noPower } : undefined}
            />
          </div>
        )}

        {/* SUB-TAB 0 (DEFAULT): MODÜLER MİMARİ — User Sketch Architecture */}
        {mainSubTab === 'modular' && (
          <div className="flex-1 min-h-0 p-4 flex flex-col overflow-hidden">
            <section className="flex-1 min-h-0 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0E131D] flex flex-col overflow-hidden">
              <div className="flex-1 overflow-auto p-6 bg-[radial-gradient(#cbd5e1_1px,transparent_1px)] dark:bg-[radial-gradient(#1b2434_1px,transparent_1px)] [background-size:18px_18px]">
                <div className="min-w-[880px] max-w-[1040px] mx-auto flex flex-col gap-0">
                  {/* TOP ROW: Node 1 | Test Node | Node 2 above Bench, and RuleEngine above Servisler */}
                  <div className="flex items-end gap-0">
                    <div className="flex-1 flex flex-wrap items-end justify-center gap-4 px-4">
                      {(() => {
                        const firstHalf = station.nodes.slice(0, Math.ceil(station.nodes.length / 2));
                        const secondHalf = station.nodes.slice(Math.ceil(station.nodes.length / 2));

                        const renderNodeCard = (n: SimNodeConfig) => {
                          const sel = isSelected({ kind: 'node', id: n.id });
                          return (
                            <div key={n.id} className="flex flex-col items-center">
                              <button
                                type="button"
                                onClick={() => setSelection({ kind: 'node', id: n.id })}
                                className={`w-[152px] rounded-md border p-2.5 text-left transition-all bg-white dark:bg-[#151E2E] ${
                                  sel
                                    ? 'border-sky-500 ring-2 ring-sky-500/30'
                                    : 'border-slate-300 dark:border-slate-700 hover:border-sky-400'
                                }`}
                              >
                                <div className="flex items-center justify-between text-[10px] font-mono text-slate-400 mb-0.5">
                                  <span>Node</span>
                                  <span
                                    className={
                                      n.enabled ? 'text-emerald-500 font-semibold' : 'text-slate-400'
                                    }
                                  >
                                    {n.enabled ? 'ON' : 'OFF'}
                                  </span>
                                </div>
                                <div className="text-xs font-bold text-slate-900 dark:text-white truncate">
                                  {n.name}
                                </div>
                                <div className="text-[10px] font-mono text-slate-500 dark:text-slate-400 truncate">
                                  {n.channel} · {n.activeScenario}
                                </div>
                              </button>
                              <div
                                className={`w-[2px] h-5 ${
                                  n.enabled
                                    ? 'bg-indigo-500 dark:bg-sky-400'
                                    : 'bg-slate-300 dark:bg-slate-700'
                                }`}
                              />
                            </div>
                          );
                        };

                        const testNodeSel = isSelected({ kind: 'testnode' });

                        return (
                          <>
                            {firstHalf.map(renderNodeCard)}

                            {/* Test Node (pytest Runner) */}
                            <div className="flex flex-col items-center">
                              <button
                                type="button"
                                onClick={() => setSelection({ kind: 'testnode' })}
                                className={`w-[164px] rounded-md border p-2.5 text-left transition-all bg-white dark:bg-[#151E2E] ${
                                  testNodeSel
                                    ? 'border-sky-500 ring-2 ring-sky-500/30'
                                    : 'border-indigo-300 dark:border-indigo-700/80 hover:border-sky-400'
                                }`}
                              >
                                <div className="flex items-center justify-between text-[10px] font-mono text-indigo-500 dark:text-sky-400 mb-0.5">
                                  <span className="flex items-center gap-1">
                                    <Terminal className="w-3 h-3" />
                                    {t("Test modülü")}
                                  </span>
                                  <span>pytest</span>
                                </div>
                                <div className="text-xs font-bold text-slate-900 dark:text-white truncate">
                                  pytest ({tests.length} test)
                                </div>
                                <div className="text-[10px] font-mono text-slate-500 dark:text-slate-400 truncate">
                                  --station={station.id}
                                </div>
                              </button>
                              <div className="w-[2px] h-5 bg-indigo-500 dark:bg-sky-400" />
                            </div>

                            {secondHalf.map(renderNodeCard)}
                          </>
                        );
                      })()}
                    </div>

                    {/* RuleEngine Bench'in içine taşındı (Bench parçası); hizalama için boşluk */}
                    <div className="w-[224px] shrink-0" />
                  </div>

                  {/* MIDDLE / MAIN ROW: Central Bench Container + Right Servisler Column */}
                  <div className="flex items-stretch gap-0">
                    {/* CENTRAL BENCH CONTAINER */}
                    <div
                      onClick={() => setSelection({ kind: 'station' })}
                      className={`flex-1 min-w-0 rounded-lg border-2 p-4 cursor-pointer transition-colors bg-slate-50/90 dark:bg-[#111826]/95 flex flex-col gap-3 ${
                        isSelected({ kind: 'station' })
                          ? 'border-sky-500 ring-2 ring-sky-500/20'
                          : 'border-slate-300 dark:border-slate-700 hover:border-slate-400 dark:hover:border-slate-600'
                      }`}
                    >
                      {/* Bench Container Header with Integrated Variant Switch */}
                      <div className="flex items-center justify-between gap-2 pb-2 border-b border-slate-200 dark:border-slate-800">
                        <div className="flex items-center gap-2">
                          <Cpu className="w-4 h-4 text-sky-500" />
                          <span className="text-xs font-bold text-slate-900 dark:text-white">
                            Bench: {station.id}
                          </span>
                          <span className="text-[11px] font-mono text-slate-400">
                            ({station.label})
                          </span>
                        </div>

                        <div className="flex items-center gap-2.5">
                          {/* Variant belongs inside Bench */}
                          {(!liveEditor || variants.length > 0) && (
                          <div
                            onClick={(e) => e.stopPropagation()}
                            className="flex items-center gap-0.5 p-0.5 bg-slate-200/80 dark:bg-[#0B0F17] rounded border border-slate-300 dark:border-slate-700"
                          >
                            {(variants.length ? variants : ['—']).map((v) => (
                              <button
                                key={v}
                                type="button"
                                disabled={variantLocked || !variants.length}
                                onClick={() => onSelectVariant(v)}
                                className={`px-2 py-0.5 text-[10px] font-mono rounded transition-colors ${
                                  station.variant === v
                                    ? 'bg-white dark:bg-[#192233] text-sky-600 dark:text-sky-400 font-semibold shadow-xs'
                                    : 'text-slate-500'
                                }`}
                              >
                                Var {v}
                              </button>
                            ))}
                          </div>
                          )}

                          <span
                            className={`text-[11px] font-mono font-semibold ${
                              benchOpen ? 'text-emerald-500' : 'text-slate-400'
                            }`}
                          >
                            {benchOpen ? 'OPEN' : 'CLOSED'}
                          </span>
                        </div>
                      </div>

                      {/* Inside Bench: Left = Comm (Channels + Messages) + Adapters, Right = DUT + PS */}
                      <div className="grid grid-cols-12 gap-4 items-stretch">
                        {/* LEFT INSIDE BENCH: Comm (Channels + Messages) -> Adapters below */}
                        <div className="col-span-7 flex flex-col gap-2">
                          {/* COMM BOX */}
                          <div
                            onClick={(e) => {
                              e.stopPropagation();
                              setSelection({ kind: 'comm' });
                            }}
                            className={`rounded-md border p-3 cursor-pointer transition-all bg-white dark:bg-[#161F30] flex flex-col gap-2.5 ${
                              isSelected({ kind: 'comm' })
                                ? 'border-sky-500 ring-2 ring-sky-500/25'
                                : 'border-slate-300 dark:border-slate-700 hover:border-sky-400'
                            }`}
                          >
                            <div className="flex items-center justify-between">
                              <div className="flex items-center gap-1.5 text-xs font-bold text-slate-900 dark:text-white">
                                <Cable className="w-3.5 h-3.5 text-sky-500" />
                                Comm
                              </div>
                              <span className="text-[10px] font-mono text-slate-400">
                                {visibleChannels.length} Channel · {messages.length} Mesaj
                              </span>
                            </div>

                            {/* CHANNELS INSIDE COMM */}
                            <div className="space-y-1.5">
                              {visibleChannels.map((ch) => {
                                const chSel = isSelected({ kind: 'channel', id: ch.id });
                                return (
                                  <button
                                    key={ch.id}
                                    type="button"
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      setSelection({ kind: 'channel', id: ch.id });
                                    }}
                                    className={`w-full px-2.5 py-1.5 rounded border text-left flex items-center justify-between gap-2 transition-all ${
                                      chSel
                                        ? 'border-sky-500 bg-sky-500/10 ring-1 ring-sky-500/30'
                                        : 'border-slate-200 dark:border-slate-700/80 bg-slate-50 dark:bg-[#0E1420] hover:border-sky-400'
                                    }`}
                                  >
                                    <div className="min-w-0">
                                      <div className="text-[11px] font-mono font-bold text-slate-900 dark:text-white">
                                        Channel: {ch.name}
                                      </div>
                                      <div className="text-[10px] font-mono text-slate-400 truncate">
                                        {ch.role} · {ch.attached.join(', ')}
                                      </div>
                                    </div>
                                    <span
                                      className={`text-[10px] font-mono font-semibold shrink-0 ${
                                        ch.connected ? 'text-emerald-500' : 'text-rose-500'
                                      }`}
                                    >
                                      {ch.connected ? 'LINK UP' : t("KESİK")}
                                    </span>
                                  </button>
                                );
                              })}
                            </div>

                            {/* MESSAGES BLOCK INSIDE COMM */}
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                setSelection({ kind: 'messages' });
                              }}
                              className={`w-full px-2.5 py-2 rounded border text-left flex items-center justify-between gap-2 transition-all ${
                                isSelected({ kind: 'messages' })
                                  ? 'border-sky-500 bg-sky-500/10 ring-1 ring-sky-500/30'
                                  : 'border-slate-200 dark:border-slate-700/80 bg-slate-50 dark:bg-[#0E1420] hover:border-sky-400'
                              }`}
                            >
                              <div className="min-w-0">
                                <div className="text-[11px] font-bold text-slate-900 dark:text-white flex items-center gap-1.5">
                                  <Mail className="w-3.5 h-3.5 text-sky-500 shrink-0" />
                                  {t("Mesajlar (Message Registry)")}
                                </div>
                                <div className="text-[10px] font-mono text-slate-400 truncate">
                                  {messages.map((m) => m.name).join(', ')}
                                </div>
                              </div>
                              <span className="text-[10px] font-mono font-semibold text-sky-600 dark:text-sky-400 shrink-0">
                                {messages.length} mesaj
                              </span>
                            </button>
                          </div>

                          {/* DOWNWARD ARROWS FROM CHANNELS TO ADAPTERS */}
                          <div className="grid grid-cols-3 gap-2 px-1">
                            {visibleChannels.map((ch) => (
                              <div key={`arr-${ch.id}`} className="flex flex-col items-center">
                                <ArrowDown
                                  className={`w-4 h-4 ${
                                    ch.connected
                                      ? 'text-indigo-500 dark:text-sky-400'
                                      : 'text-rose-500'
                                  }`}
                                />
                              </div>
                            ))}
                          </div>

                          {/* ADAPTERS ROW */}
                          <div className="grid grid-cols-3 gap-2">
                            {visibleChannels.map((ch) => {
                              const adSel = isSelected({ kind: 'adapter', id: ch.id });
                              return (
                                <button
                                  key={`adap-${ch.id}`}
                                  type="button"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    setSelection({ kind: 'adapter', id: ch.id });
                                  }}
                                  className={`rounded-md border p-2 text-center transition-all bg-white dark:bg-[#161F30] ${
                                    adSel
                                      ? 'border-sky-500 ring-2 ring-sky-500/25'
                                      : 'border-slate-300 dark:border-slate-700 hover:border-sky-400'
                                  }`}
                                >
                                  <div className="text-[10px] font-mono text-slate-400">
                                    Adapter
                                  </div>
                                  <div className="text-xs font-mono font-bold text-sky-600 dark:text-sky-400">
                                    {ch.adapter}
                                  </div>
                                  <div className="text-[10px] font-mono text-slate-500 dark:text-slate-300 truncate">
                                    {ch.name}
                                  </div>
                                  <div
                                    className={`mt-1 text-[10px] font-mono ${
                                      ch.connected ? 'text-emerald-500' : 'text-rose-500'
                                    }`}
                                  >
                                    {ch.connected ? t("Bağlı") : t("Çekili")}
                                  </div>
                                </button>
                              );
                            })}
                          </div>
                        </div>

                        {/* RIGHT INSIDE BENCH: DUT + PS */}
                        <div className="col-span-5 flex flex-col gap-3">
                          {/* DUT BLOCK */}
                          {noDut && noPower ? (
                            <div className="rounded-md border border-slate-200 dark:border-slate-800 p-3 text-[10px] text-slate-400 dark:text-slate-500">
                              {t('Bu istasyonda DUT ve güç kaynağı yok. Eklemek için: Ekle menüsü ya da sağ tık.')}
                            </div>
                          ) : null}
                          {noDut ? null : (
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              setSelection({ kind: 'dev' });
                            }}
                            className={`flex-1 rounded-md border p-3.5 text-left transition-all bg-white dark:bg-[#161F30] flex flex-col justify-between ${
                              isSelected({ kind: 'dev' })
                                ? 'border-sky-500 ring-2 ring-sky-500/25'
                                : 'border-slate-300 dark:border-slate-700 hover:border-emerald-400'
                            }`}
                          >
                            <div className="flex items-center justify-between">
                              <span className="text-xs font-bold text-slate-900 dark:text-white flex items-center gap-1.5">
                                <CircuitBoard className="w-4 h-4 text-emerald-500" />
                                DUT (DEV)
                              </span>
                              <span className={`text-[11px] font-mono font-bold ${devStateTone}`}>
                                {dev.state}
                              </span>
                            </div>
                            <div className="mt-2 space-y-1 text-[10px] font-mono text-slate-500 dark:text-slate-400">
                              {liveEditor ? (
                                <div className="truncate" title={dev.heartbeatMsg}>{dev.heartbeatMsg}</div>
                              ) : (
                                <>
                                  <div>Heartbeat: {dev.heartbeatMsg}</div>
                                  <div>
                                    PBIT: {dev.pbitResult} · IBIT: {dev.ibitResult}
                                  </div>
                                </>
                              )}
                            </div>
                          </button>
                          )}

                          {/* PS (POWER SUPPLY) BLOCK */}
                          {noPower ? null : (
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              setSelection({ kind: 'psu' });
                            }}
                            className={`flex-1 rounded-md border p-3.5 text-left transition-all bg-white dark:bg-[#161F30] flex flex-col justify-between ${
                              isSelected({ kind: 'psu' })
                                ? 'border-sky-500 ring-2 ring-sky-500/25'
                                : 'border-slate-300 dark:border-slate-700 hover:border-amber-400'
                            }`}
                          >
                            <div className="flex items-center justify-between">
                              <span className="text-xs font-bold text-slate-900 dark:text-white flex items-center gap-1.5">
                                <Zap className="w-4 h-4 text-amber-500" />
                                PS (Power Supply)
                              </span>
                              <span
                                className={`text-[11px] font-mono font-bold ${
                                  station.power.outputOn ? 'text-emerald-500' : 'text-rose-500'
                                }`}
                              >
                                {station.power.outputOn ? 'ON' : 'OFF'}
                              </span>
                            </div>
                            <div className="mt-2 space-y-0.5">
                              <div className="text-[10px] font-mono text-slate-400 truncate">
                                {station.power.type} · {station.power.model}
                              </div>
                              <div className="text-xs font-mono tabular-nums text-slate-700 dark:text-slate-200">
                                {station.power.outputOn
                                  ? `${station.power.measuredVoltageV.toFixed(2)} V · ${station.power.measuredCurrentA.toFixed(2)} A`
                                  : `${t('Hedef')}: ${station.power.setVoltageV.toFixed(1)} V · ${t('Kapalı')}`}
                              </div>
                            </div>
                          </button>
                          )}

                          {/* RULEENGINE: Bench'in parçası (bench.rules), olay yolunu dinler */}
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              setSelection({ kind: 'rules_summary' });
                            }}
                            className={`rounded-md border p-2.5 text-left transition-all bg-white dark:bg-[#161F30] ${
                              isSelected({ kind: 'rules_summary' })
                                ? 'border-sky-500 ring-2 ring-sky-500/25'
                                : 'border-slate-300 dark:border-slate-700 hover:border-sky-400'
                            }`}
                          >
                            <div className="flex items-center justify-between">
                              <span className="text-[11px] font-bold text-slate-900 dark:text-white flex items-center gap-1.5">
                                <ShieldCheck className="w-3.5 h-3.5 text-sky-500" />
                                RuleEngine (bench.rules)
                              </span>
                              <span className={`text-[10px] font-mono font-semibold ${violations.length > 0 ? 'text-rose-500' : 'text-emerald-500'}`}>
                                {violations.length > 0 ? `${violations.length} ihlal` : `${rules.filter((r) => r.state === 'active').length} aktif`}
                              </span>
                            </div>
                            <div className="mt-1 text-[10px] font-mono text-slate-400">{t("varsayılan · run · suite · test")}</div>
                          </button>

                          {/* SIGNALS + OPERATÖR (YAPI_ANLATIMI: Bench parçaları); canlıda yalnızca varsa */}
                          {(!liveEditor || variants.length > 0 || noPower) && (
                          <div className="grid grid-cols-2 gap-3">
                            {(!liveEditor || variants.length > 0) && (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                onNavigateTab('signals');
                              }}
                              title={t("bench.signals: variant'tan bağımsız sinyal modeli (Measurement sekmesine gider)")}
                              className="rounded-md border border-slate-300 dark:border-slate-700 hover:border-violet-400 p-2.5 text-left bg-white dark:bg-[#161F30]"
                            >
                              <div className="text-[11px] font-bold text-slate-900 dark:text-white flex items-center gap-1.5">
                                <Activity className="w-3.5 h-3.5 text-violet-400" />
                                Signals
                              </div>
                              <div className="mt-1 text-[10px] font-mono text-slate-400">variant {station.variant} · {t('eşleme')}me</div>
                            </button>
                            )}
                            {(!liveEditor || noPower) && (
                            <div
                              title={t("ManualPower / Manual: PSU yoksa ya da elle adım gerekiyorsa operatöre sorulur (manual-step penceresi)")}
                              className="rounded-md border border-slate-300 dark:border-slate-700 p-2.5 text-left bg-white dark:bg-[#161F30]"
                            >
                              <div className="text-[11px] font-bold text-slate-900 dark:text-white flex items-center gap-1.5">
                                <User className="w-3.5 h-3.5 text-slate-400" />
                                {t("Operatör")}
                              </div>
                              <div className="mt-1 text-[10px] font-mono text-slate-400">{liveEditor ? t('güç kaynağı yok: aç / kapa operatöre sorulur') : t("manual-step · bekleyen yok")}</div>
                            </div>
                            )}
                          </div>
                          )}
                        </div>
                      </div>
                    </div>

                    {/* HORIZONTAL LINK TO SERVİSLER */}
                    <div className="w-7 flex items-center justify-center shrink-0">
                      <div className="w-full h-[2px] bg-indigo-500 dark:bg-sky-400" />
                    </div>

                    {/* RIGHT VERTICAL BLOCK: SERVİSLER (Strictly Services, NO RuleEngine) */}
                    <div
                      onClick={() => setSelection({ kind: 'services_all' })}
                      className={`w-[196px] shrink-0 rounded-lg border p-3 cursor-pointer transition-all bg-white dark:bg-[#151E2E] flex flex-col justify-between gap-2 ${
                        isSelected({ kind: 'services_all' })
                          ? 'border-sky-500 ring-2 ring-sky-500/25'
                          : 'border-slate-300 dark:border-slate-700 hover:border-sky-400'
                      }`}
                    >
                      <div className="pb-2 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
                        <span className="text-xs font-bold text-slate-900 dark:text-white flex items-center gap-1.5">
                          <Server className="w-3.5 h-3.5 text-sky-500" />
                          {t("Servisler")}
                        </span>
                        <span className="text-[10px] font-mono text-slate-400">
                          {station.services.filter((s) => s.enabled).length}/{station.services.length}
                        </span>
                      </div>

                      <div className="flex-1 flex flex-col gap-1.5">
                        {station.services.map((srv) => {
                          const srvSel = isSelected({ kind: 'service', id: srv.id });
                          return (
                            <button
                              key={srv.id}
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                setSelection({ kind: 'service', id: srv.id });
                              }}
                              className={`w-full px-2.5 py-2 rounded border text-left transition-all ${
                                srvSel
                                  ? 'border-sky-500 bg-sky-500/10'
                                  : 'border-slate-200 dark:border-slate-700/80 bg-slate-50 dark:bg-[#0E1420] hover:border-sky-400'
                              }`}
                            >
                              <div className="flex items-center justify-between gap-1">
                                <span className="text-[11px] font-semibold text-slate-900 dark:text-white truncate">
                                  {srv.name}
                                </span>
                                <span
                                  className={`text-[10px] font-mono font-semibold ${
                                    srv.enabled ? 'text-emerald-500' : 'text-slate-400'
                                  }`}
                                >
                                  {srv.enabled ? 'ON' : 'OFF'}
                                </span>
                              </div>
                              <div className="text-[10px] font-mono text-slate-400 truncate">
                                {srv.endpointOrPath}
                              </div>
                            </button>
                          );
                        })}

                        <div className="pt-1.5 mt-1 border-t border-slate-200 dark:border-slate-800 space-y-1">
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              onNavigateTab('traffic');
                            }}
                            className="w-full px-2 py-1 rounded text-[11px] font-mono text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center justify-between"
                          >
                            <span>Trace &amp; Traffic</span>
                            <ExternalLink className="w-3 h-3 text-slate-400" />
                          </button>
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              onNavigateTab('signals');
                            }}
                            className="w-full px-2 py-1 rounded text-[11px] font-mono text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center justify-between"
                          >
                            <span>Measurement</span>
                            <ExternalLink className="w-3 h-3 text-slate-400" />
                          </button>
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              onNavigateTab('report');
                            }}
                            className="w-full px-2 py-1 rounded text-[11px] font-mono text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center justify-between"
                          >
                            <span>Report</span>
                            <ExternalLink className="w-3 h-3 text-slate-400" />
                          </button>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </section>
          </div>
        )}

        {/* SUB-TAB 1: BENCH SETUP (CommEngine -> Channels -> Nodes / DEV -> Adapters + Power Supply) */}
        {mainSubTab === 'bench' && (
          <div className="flex-1 min-h-0 p-4 flex flex-col overflow-hidden">
            <section className="flex-1 min-h-0 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0E131D] flex flex-col overflow-hidden">
              <div className="px-3.5 py-2 border-b border-slate-200 dark:border-slate-800 bg-slate-100/80 dark:bg-[#131A27] flex items-center justify-between text-xs shrink-0">
                <div className="flex items-center gap-2 font-semibold text-slate-800 dark:text-slate-100">
                  <CircuitBoard className="w-3.5 h-3.5 text-sky-500" />
                  Bench Setup — Comm, Power Supply, {t("Kanallar ve Adaptörler")}
                </div>
                <span className="font-mono text-[11px] text-slate-400">
                  {station.id} · Varyant {station.variant}
                </span>
              </div>

              <div className="flex-1 overflow-auto p-5 bg-[radial-gradient(#cbd5e1_1px,transparent_1px)] dark:bg-[radial-gradient(#1b2434_1px,transparent_1px)] [background-size:18px_18px]">
                <div className="min-w-[860px] flex flex-col gap-6">
                  <div className="flex items-stretch gap-0">
                    {/* Left Core Column: CommEngine Node */}
                    <div className="w-[172px] shrink-0 flex flex-col justify-center pr-3 relative">
                      <button
                        type="button"
                        onClick={() => setSelection({ kind: 'comm' })}
                        className={`w-full rounded border px-3 py-2.5 text-center transition-colors bg-gradient-to-b from-white to-slate-100 dark:from-[#1A2334] dark:to-[#131A27] relative z-10 ${
                          isSelected({ kind: 'comm' })
                            ? 'border-sky-500 ring-1 ring-sky-500/40'
                            : 'border-slate-300 dark:border-slate-700 hover:border-sky-400'
                        }`}
                      >
                        <div className="text-[10px] font-mono text-slate-400">Bench</div>
                        <div className="text-xs font-bold text-slate-900 dark:text-white flex items-center justify-center gap-1.5 mt-0.5">
                          <Cable className="w-3.5 h-3.5 text-sky-500" />
                          Comm
                        </div>
                        <div className="text-[10px] font-mono text-sky-600 dark:text-sky-400 mt-0.5">
                          {visibleChannels.length} kanal · {messages.length} mesaj
                        </div>
                        <div className="text-[10px] font-mono text-slate-400 truncate mt-0.5">
                          {benchOpen ? 'ONLINE' : 'OFFLINE'}
                        </div>
                      </button>

                      <div
                        className={`absolute right-0 top-1/2 -translate-y-1/2 w-3 h-[2px] ${
                          benchOpen ? 'bg-indigo-600 dark:bg-sky-400' : 'bg-slate-400 dark:bg-slate-600'
                        }`}
                      />
                    </div>

                    {/* Right Zone: Orthogonal Distribution Spine + Channel Bus Lines */}
                    <div
                      className={`flex-1 flex flex-col gap-5 border-l-2 pl-0 py-2 ${
                        benchOpen
                          ? 'border-indigo-600 dark:border-sky-400'
                          : 'border-slate-400 dark:border-slate-600'
                      }`}
                    >
                      {displayedChannels.map((ch) => {
                        const attachedNodes = station.nodes.filter((n) => n.channel === ch.name);
                        const devOnBus = !noDut && ch.attached.some((a) => a.startsWith('DEV'));
                        const splitIdx = Math.ceil(attachedNodes.length / 2) || 1;
                        const topNodes = attachedNodes.slice(0, splitIdx);
                        const bottomNodes = attachedNodes.slice(splitIdx);
                        const busSel = isSelected({ kind: 'channel', id: ch.id });

                        return (
                          <div key={ch.id} className="relative flex flex-col">
                            {/* TOP ROW */}
                            <div className="flex flex-wrap items-end gap-5 pl-10 pr-48 min-h-[70px]">
                              {topNodes.map((n) => {
                                const sel = isSelected({ kind: 'node', id: n.id });
                                return (
                                  <div key={n.id} className="flex flex-col items-center">
                                    <button
                                      type="button"
                                      onClick={() => setSelection({ kind: 'node', id: n.id })}
                                      className={`w-[146px] rounded border px-2.5 py-2 text-center transition-colors bg-gradient-to-b from-white to-slate-100 dark:from-[#1A2334] dark:to-[#131A27] ${
                                        sel
                                          ? 'border-sky-500 ring-1 ring-sky-500/40'
                                          : 'border-slate-300 dark:border-slate-700 hover:border-sky-400'
                                      }`}
                                    >
                                      <div className="text-[10px] font-mono text-slate-400">
                                        Sim Node
                                      </div>
                                      <div className="text-xs font-bold text-slate-900 dark:text-white truncate">
                                        {n.name}
                                      </div>
                                      <div className="text-[10px] font-mono text-slate-500 dark:text-slate-400 truncate">
                                        {n.activeScenario} · {n.txPeriodSec}s
                                      </div>
                                      <div className="mt-1 pt-1 border-t border-slate-200/80 dark:border-slate-700/70 flex items-center justify-center gap-2 text-slate-500">
                                        <Pencil className="w-3 h-3 text-amber-500" />
                                        <Boxes
                                          className={`w-3 h-3 ${
                                            n.enabled ? 'text-emerald-500' : 'text-slate-400'
                                          }`}
                                        />
                                        <span
                                          className={`text-[10px] font-mono ${
                                            n.enabled ? 'text-emerald-500' : 'text-slate-400'
                                          }`}
                                        >
                                          {n.enabled ? 'ON' : 'OFF'}
                                        </span>
                                      </div>
                                    </button>
                                    <div
                                      className={`w-[2px] h-5 ${
                                        ch.connected && n.enabled
                                          ? 'bg-rose-500 dark:bg-rose-400'
                                          : 'bg-slate-300 dark:bg-slate-700'
                                      }`}
                                    />
                                  </div>
                                );
                              })}
                            </div>

                            {/* MIDDLE BUS WIRE */}
                            <div className="flex items-center">
                              <div
                                className={`w-2.5 h-2.5 border border-white dark:border-slate-900 shrink-0 -ml-[6px] ${
                                  ch.connected ? 'bg-sky-500' : 'bg-rose-500'
                                }`}
                              />
                              <div
                                onClick={() => setSelection({ kind: 'channel', id: ch.id })}
                                className="flex-1 relative flex items-center cursor-pointer group"
                              >
                                <div
                                  className={`w-full h-[2px] transition-colors ${
                                    !ch.connected
                                      ? 'border-t-2 border-dashed border-rose-500'
                                      : benchOpen
                                        ? 'bg-indigo-600 dark:bg-sky-400'
                                        : 'bg-slate-400 dark:bg-slate-600'
                                  }`}
                                />
                                <span className="absolute left-3 -top-4 px-1.5 py-0.5 rounded bg-slate-100 dark:bg-[#131A27] border border-slate-200 dark:border-slate-800 text-[10px] font-mono font-semibold text-slate-700 dark:text-slate-200">
                                  {ch.name}
                                </span>
                                <button
                                  type="button"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    onToggleChannelConnection(ch.id);
                                  }}
                                  className={`absolute right-3 -top-3 px-2 py-0.5 rounded border text-[10px] font-mono flex items-center gap-1 transition-colors ${
                                    ch.connected
                                      ? 'border-slate-300 dark:border-slate-700 bg-white dark:bg-[#131A27] text-slate-500 hover:text-rose-500 hover:border-rose-400'
                                      : 'border-rose-500 bg-rose-500 text-white'
                                  }`}
                                >
                                  <Unplug className="w-2.5 h-2.5" />
                                  {ch.connected ? t("Kabloyu Çek") : t("Hat Kesik (Bağla)")}
                                </button>
                              </div>

                              <button
                                type="button"
                                onClick={() => setSelection({ kind: 'adapter', id: ch.id })}
                                className={`w-[172px] shrink-0 rounded border px-3 py-2 text-center transition-colors bg-gradient-to-b from-white to-slate-100 dark:from-[#1A2334] dark:to-[#131A27] ${
                                  busSel || isSelected({ kind: 'adapter', id: ch.id })
                                    ? 'border-sky-500 ring-1 ring-sky-500/40'
                                    : 'border-slate-300 dark:border-slate-700 hover:border-sky-400'
                                }`}
                              >
                                <div className="text-[10px] font-mono text-slate-400">
                                  Adapter · {ch.role}
                                </div>
                                <div className="text-xs font-bold font-mono text-sky-600 dark:text-sky-400">
                                  {ch.adapter}
                                </div>
                                <div className="text-[11px] font-mono text-slate-900 dark:text-white">
                                  {ch.name}
                                </div>
                                <div className="text-[10px] font-mono text-slate-400 truncate mt-0.5">
                                  {ch.physicalSettings}
                                </div>
                              </button>
                            </div>

                            {/* BOTTOM ROW */}
                            <div className="flex flex-wrap items-start gap-5 pl-14 pr-48 min-h-[70px]">
                              {bottomNodes.map((n) => {
                                const sel = isSelected({ kind: 'node', id: n.id });
                                return (
                                  <div key={n.id} className="flex flex-col items-center">
                                    <div
                                      className={`w-[2px] h-5 ${
                                        ch.connected && n.enabled
                                          ? 'bg-rose-500 dark:bg-rose-400'
                                          : 'bg-slate-300 dark:bg-slate-700'
                                      }`}
                                    />
                                    <button
                                      type="button"
                                      onClick={() => setSelection({ kind: 'node', id: n.id })}
                                      className={`w-[146px] rounded border px-2.5 py-2 text-center transition-colors bg-gradient-to-b from-white to-slate-100 dark:from-[#1A2334] dark:to-[#131A27] ${
                                        sel
                                          ? 'border-sky-500 ring-1 ring-sky-500/40'
                                          : 'border-slate-300 dark:border-slate-700 hover:border-sky-400'
                                      }`}
                                    >
                                      <div className="text-[10px] font-mono text-slate-400">
                                        Sim Node
                                      </div>
                                      <div className="text-xs font-bold text-slate-900 dark:text-white truncate">
                                        {n.name}
                                      </div>
                                      <div className="text-[10px] font-mono text-slate-500 dark:text-slate-400 truncate">
                                        {n.activeScenario} · {n.txPeriodSec}s
                                      </div>
                                    </button>
                                  </div>
                                );
                              })}

                              {devOnBus && (
                                <div className="flex flex-col items-center">
                                  <div
                                    className={`w-[2px] h-5 ${
                                      ch.connected && station.power.outputOn
                                        ? 'bg-rose-500 dark:bg-rose-400'
                                        : 'bg-slate-300 dark:bg-slate-700'
                                    }`}
                                  />
                                  <button
                                    type="button"
                                    onClick={() => setSelection({ kind: 'dev' })}
                                    className={`w-[164px] rounded border px-2.5 py-2 text-center transition-colors bg-gradient-to-b from-white to-slate-100 dark:from-[#1A2334] dark:to-[#131A27] ${
                                      isSelected({ kind: 'dev' })
                                        ? 'border-sky-500 ring-1 ring-sky-500/40'
                                        : 'border-slate-300 dark:border-slate-700 hover:border-emerald-400'
                                    }`}
                                  >
                                    <div className="text-[10px] font-mono text-slate-400">
                                      DUT
                                    </div>
                                    <div className="text-xs font-bold text-slate-900 dark:text-white flex items-center justify-center gap-1">
                                      <CircuitBoard className="w-3.5 h-3.5 text-emerald-500" />
                                      DEV
                                    </div>
                                    <div
                                      className={`text-[11px] font-mono font-semibold ${devStateTone}`}
                                    >
                                      {dev.state}
                                    </div>
                                    <div className="mt-0.5 text-[10px] font-mono text-slate-400">
                                      {liveEditor ? dev.heartbeatMsg : `PBIT: ${dev.pbitResult} · ${dev.heartbeatMsg}`}
                                    </div>
                                  </button>
                                </div>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>

                  {/* Power Supply Line */}
                  {!noPower && (
                  <div className="pt-4 border-t border-slate-200/80 dark:border-slate-800/80 flex items-center gap-0">
                    <button
                      type="button"
                      onClick={() => setSelection({ kind: 'psu' })}
                      className={`w-[172px] shrink-0 px-3 py-2.5 rounded border text-left transition-colors bg-gradient-to-b from-white to-slate-100 dark:from-[#1A2334] dark:to-[#131A27] ${
                        isSelected({ kind: 'psu' })
                          ? 'border-sky-500 ring-1 ring-sky-500/40'
                          : 'border-slate-300 dark:border-slate-700 hover:border-amber-400'
                      }`}
                    >
                      <div className="flex items-center justify-between text-xs font-semibold text-slate-900 dark:text-white">
                        <span className="flex items-center gap-1.5">
                          <Zap className="w-3.5 h-3.5 text-amber-500" />
                          Power Supply
                        </span>
                        <span
                          className={`text-[10px] font-mono ${
                            station.power.outputOn ? 'text-emerald-500' : 'text-rose-500'
                          }`}
                        >
                          {station.power.outputOn ? 'ON' : 'OFF'}
                        </span>
                      </div>
                      <div className="text-[10px] font-mono text-slate-400 mt-0.5 truncate">
                        {station.power.type} · {station.power.model}
                      </div>
                      <div className="text-[11px] font-mono tabular-nums text-slate-600 dark:text-slate-300 mt-0.5">
                        {station.power.outputOn
                          ? `${station.power.measuredVoltageV.toFixed(2)} V · ${station.power.measuredCurrentA.toFixed(2)} A`
                          : '0.00 V · 0.00 A'}
                      </div>
                    </button>

                    <div className="flex-1 flex flex-col items-center px-2">
                      <span className="text-[10px] font-mono text-amber-600 dark:text-amber-400 mb-1">
                        {station.power.setVoltageV.toFixed(1)}V / {station.power.setCurrentA.toFixed(1)}A {t('DC Besleme Hattı')}
                      </span>
                      <div
                        className={`w-full h-[2px] ${
                          station.power.outputOn ? 'bg-amber-500' : 'bg-slate-300 dark:bg-slate-700'
                        }`}
                      />
                    </div>

                    <button
                      type="button"
                      onClick={() => setSelection({ kind: 'dev' })}
                      className={`w-[172px] shrink-0 px-3 py-2.5 rounded border text-center transition-colors bg-gradient-to-b from-white to-slate-100 dark:from-[#1A2334] dark:to-[#131A27] ${
                        isSelected({ kind: 'dev' })
                          ? 'border-sky-500 ring-1 ring-sky-500/40'
                          : 'border-slate-300 dark:border-slate-700 hover:border-emerald-400'
                      }`}
                    >
                      <div className="text-[10px] font-mono text-slate-400">DUT Power Input</div>
                      <div className="text-xs font-semibold text-slate-900 dark:text-white">
                        DEV Supply
                      </div>
                      <div className={`text-[11px] font-mono font-semibold ${devStateTone}`}>
                        {dev.state}
                      </div>
                    </button>
                  </div>
                  )}
                </div>
              </div>

              <div className="px-3 py-1.5 border-t border-slate-200 dark:border-slate-800 bg-slate-100 dark:bg-[#131A27] flex items-center gap-1 overflow-x-auto shrink-0">
                <button
                  type="button"
                  onClick={() => setBusSheet('ALL')}
                  className={`px-3 py-1 text-xs font-mono rounded-t border-b-2 transition-colors whitespace-nowrap ${
                    busSheet === 'ALL'
                      ? 'bg-white dark:bg-[#0E131D] text-slate-900 dark:text-white border-sky-500 font-semibold'
                      : 'text-slate-500 border-transparent hover:text-slate-800 dark:hover:text-slate-200'
                  }`}
                >
                  {t("Tümü")} ({visibleChannels.length})
                </button>
                {visibleChannels.map((ch) => (
                  <button
                    key={ch.id}
                    type="button"
                    onClick={() => {
                      setBusSheet(ch.name);
                      setSelection({ kind: 'channel', id: ch.id });
                    }}
                    className={`px-3 py-1 text-xs font-mono rounded-t border-b-2 transition-colors whitespace-nowrap ${
                      busSheet === ch.name
                        ? 'bg-white dark:bg-[#0E131D] text-sky-600 dark:text-sky-400 border-sky-500 font-semibold'
                        : 'text-slate-500 border-transparent hover:text-slate-800 dark:hover:text-slate-200'
                    }`}
                  >
                    {ch.name}
                  </button>
                ))}
              </div>
            </section>
          </div>
        )}

        {mainSubTab === 'live' && interactive}
        {mainSubTab === 'header' && header && <div className="flex-1 overflow-auto">{header}</div>}
        {mainSubTab === 'messages' && messagesPanel && <div className="flex-1 min-h-0 flex flex-col">{messagesPanel}</div>}

        {/* SUB-TAB 2: SERVICE SETUP (Strictly Services & EventBus Loggers — NO RuleEngine) */}
        {mainSubTab === 'file' && (
          <StationEditor
            live={!!editor?.live}
            stationName={station.id}
            stationNames={allStations.map((s) => s.id)}
            defaultStation={editor?.defaultStation ?? ''}
            defaults={editor?.defaults ?? {}}
            locked={runOwner !== 'idle'}
            variant={editor?.variant}
            variantChannels={editor?.variantChannels}
            onSelectStation={onSelectStation}
            onStationsChanged={editor?.onStationsChanged ?? (() => {})}
            onApply={editor?.onApply ?? onApplyStation}
            action={partsAction}
          />
        )}

        {mainSubTab === 'services' && (
          <div className="flex-1 min-h-0 p-4 flex flex-col gap-3 overflow-hidden">
            {liveEditor && <UtsServicePanel station={station.id} locked={runOwner !== 'idle'} onStationChanged={editor?.onStationsChanged} />}
            <section className="flex-1 min-h-0 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0E131D] flex flex-col overflow-hidden">
              <div className="px-3.5 py-2 border-b border-slate-200 dark:border-slate-800 bg-slate-100/80 dark:bg-[#131A27] flex items-center justify-between text-xs shrink-0">
                <div className="flex items-center gap-2 font-semibold text-slate-800 dark:text-slate-100">
                  <Activity className="w-3.5 h-3.5 text-sky-500" />
                  Service Setup — EventBus &amp; Arka Plan Servisleri
                </div>
                <span className="font-mono text-[11px] text-slate-400">
                  Comm EventBus → Servisler
                </span>
              </div>

              <div className="flex-1 p-6 flex items-center bg-[radial-gradient(#cbd5e1_1px,transparent_1px)] dark:bg-[radial-gradient(#1b2434_1px,transparent_1px)] [background-size:18px_18px] overflow-auto">
                <div className="flex items-center gap-0 min-w-[680px] max-w-[760px] mx-auto">
                  <div className="flex flex-col items-center gap-2 shrink-0">
                    <div className="text-[11px] font-mono text-slate-400">
                      {station.id === 'sim' ? 'Sim.' : 'Live'}
                    </div>
                    <div className="px-3 py-1.5 rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#161F30] text-xs font-mono text-slate-700 dark:text-slate-200">
                      &gt;&gt;
                    </div>
                  </div>

                  <div className="w-6 h-[2px] bg-indigo-600 dark:bg-sky-400 shrink-0" />

                  <button
                    type="button"
                    onClick={onToggleBenchOpen}
                    title={t("Bench Online / Offline anahtarı")}
                    className={`px-3.5 py-2 rounded border text-center transition-colors shrink-0 ${
                      benchOpen
                        ? 'border-sky-500 bg-sky-500/10 text-sky-600 dark:text-sky-300'
                        : 'border-slate-300 dark:border-slate-700 bg-white dark:bg-[#161F30] text-slate-400'
                    }`}
                  >
                    <div className="text-[10px] font-mono opacity-75">
                      {benchOpen ? 'Offline' : 'Online'}
                    </div>
                    <div className="text-xs font-mono font-bold">
                      {benchOpen ? 'Online' : 'Offline'}
                    </div>
                  </button>

                  <div className="w-5 h-[2px] bg-indigo-600 dark:bg-sky-400 shrink-0" />

                  <button
                    type="button"
                    onClick={() => setSelection({ kind: 'comm' })}
                    className={`px-3 py-2 rounded border text-center transition-colors shrink-0 bg-gradient-to-b from-white to-slate-100 dark:from-[#1A2334] dark:to-[#131A27] ${
                      isSelected({ kind: 'comm' })
                        ? 'border-sky-500 ring-1 ring-sky-500/40'
                        : 'border-slate-300 dark:border-slate-700 hover:border-sky-400'
                    }`}
                  >
                    <div className="text-[10px] font-mono text-slate-400">EventBus</div>
                    <div className="text-xs font-mono font-bold text-slate-900 dark:text-white">
                      Comm EventBus
                    </div>
                  </button>

                  <div className="w-6 h-[2px] bg-indigo-600 dark:bg-sky-400 shrink-0" />

                  {/* Branching Spine: Services + Trace / Signals Outputs (NO RuleEngine) */}
                  <div className="flex-1 flex flex-col gap-3 border-l-2 border-indigo-600 dark:border-sky-400 pl-0 py-1">
                    {station.services.map((srv) => {
                      const srvSel = isSelected({ kind: 'service', id: srv.id });
                      return (
                        <div key={srv.id} className="flex items-center">
                          <div className="w-6 h-[2px] bg-indigo-600 dark:bg-sky-400 shrink-0" />
                          <div
                            className={`w-2.5 h-2.5 border border-white dark:border-slate-900 shrink-0 -ml-1 mr-2 ${
                              srv.enabled ? 'bg-emerald-500' : 'bg-slate-400'
                            }`}
                          />
                          <div
                            onClick={() => setSelection({ kind: 'service', id: srv.id })}
                            className={`flex-1 px-3.5 py-2.5 rounded border cursor-pointer flex items-center justify-between gap-3 transition-colors ${
                              srv.enabled
                                ? 'bg-gradient-to-b from-white to-slate-100 dark:from-[#1A2334] dark:to-[#131A27]'
                                : 'opacity-65 bg-slate-100 dark:bg-[#101622]'
                            } ${
                              srvSel
                                ? 'border-sky-500 ring-1 ring-sky-500/40'
                                : 'border-slate-300 dark:border-slate-700 hover:border-sky-400'
                            }`}
                          >
                            <div className="min-w-0">
                              <div className="text-xs font-semibold text-slate-900 dark:text-white flex items-center gap-1.5">
                                {srv.id === 'CommLogger' ? (
                                  <FolderOpen className="w-3.5 h-3.5 text-amber-500 shrink-0" />
                                ) : (
                                  <Server className="w-3.5 h-3.5 text-emerald-500 shrink-0" />
                                )}
                                <span className="truncate">{srv.name}</span>
                              </div>
                              <div className="text-[10px] font-mono text-slate-400 truncate">
                                {srv.endpointOrPath}
                              </div>
                            </div>
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                onToggleService(srv.id);
                                setSelection({ kind: 'service', id: srv.id });
                              }}
                              className={`px-2 py-0.5 rounded text-[10px] font-mono font-semibold shrink-0 border transition-colors ${
                                srv.enabled
                                  ? 'border-emerald-500/50 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'
                                  : 'border-slate-300 dark:border-slate-700 text-slate-400'
                              }`}
                            >
                              {srv.enabled ? 'ON' : 'OFF'}
                            </button>
                          </div>
                        </div>
                      );
                    })}

                    <div className="flex items-center">
                      <div className="w-6 h-[2px] bg-indigo-600 dark:bg-sky-400 shrink-0" />
                      <div className="w-2.5 h-2.5 bg-sky-500 border border-white dark:border-slate-900 shrink-0 -ml-1 mr-2" />
                      <button
                        type="button"
                        onClick={() => onNavigateTab('traffic')}
                        className="flex-1 px-3.5 py-2.5 rounded border border-slate-300 dark:border-slate-700 bg-gradient-to-b from-white to-slate-100 dark:from-[#1A2334] dark:to-[#131A27] hover:border-sky-400 text-left flex items-center justify-between gap-2"
                      >
                        <div>
                          <div className="text-xs font-semibold text-slate-900 dark:text-white">
                            Comm Trace Stream
                          </div>
                          <div className="text-[10px] font-mono text-slate-400">
                            {t("RX / TX / TX-FAULT ham çerçeve kaydı")}
                          </div>
                        </div>
                        <ExternalLink className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                      </button>
                    </div>

                    <div className="flex items-center">
                      <div className="w-6 h-[2px] bg-indigo-600 dark:bg-sky-400 shrink-0" />
                      <div className="w-2.5 h-2.5 bg-sky-500 border border-white dark:border-slate-900 shrink-0 -ml-1 mr-2" />
                      <button
                        type="button"
                        onClick={() => onNavigateTab('signals')}
                        className="flex-1 px-3.5 py-2.5 rounded border border-slate-300 dark:border-slate-700 bg-gradient-to-b from-white to-slate-100 dark:from-[#1A2334] dark:to-[#131A27] hover:border-sky-400 text-left flex items-center justify-between gap-2"
                      >
                        <div>
                          <div className="text-xs font-semibold text-slate-900 dark:text-white">
                            Measurement (Signals)
                          </div>
                          <div className="text-[10px] font-mono text-slate-400">
                            Variant {station.variant} · {t("canlı sinyal ve ölçüm ekranı")}
                          </div>
                        </div>
                        <ExternalLink className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                      </button>
                    </div>

                    <div className="flex items-center">
                      <div className="w-6 h-[2px] bg-indigo-600 dark:bg-sky-400 shrink-0" />
                      <div className="w-2.5 h-2.5 bg-sky-500 border border-white dark:border-slate-900 shrink-0 -ml-1 mr-2" />
                      <button
                        type="button"
                        onClick={() => onNavigateTab('report')}
                        className="flex-1 px-3.5 py-2.5 rounded border border-slate-300 dark:border-slate-700 bg-gradient-to-b from-white to-slate-100 dark:from-[#1A2334] dark:to-[#131A27] hover:border-sky-400 text-left flex items-center justify-between gap-2"
                      >
                        <div>
                          <div className="text-xs font-semibold text-slate-900 dark:text-white">
                            Report &amp; Trace Matrix
                          </div>
                          <div className="text-[10px] font-mono text-slate-400">
                            results/&lt;run&gt;/ report.json ve trace_matrix.csv
                          </div>
                        </div>
                        <ExternalLink className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            </section>
          </div>
        )}
      </main>

      {/* RESIZABLE & PINNABLE RIGHT INSPECTOR PANEL */}
      {mainSubTab !== 'file' && mainSubTab !== 'live' && (
      <ResizableRightPanel
        title={inspectorTitle}
        icon={<Sliders className="w-4 h-4 text-sky-500" />}
        defaultWidth={350}
        isOpen={inspectorOpen}
        onOpenChange={setInspectorOpen}
        headerExtra={
          <select
            aria-label={t("Hızlı Bileşen Seçici")}
            value={
              selection.kind === 'station' ||
              selection.kind === 'testnode' ||
              selection.kind === 'comm' ||
              selection.kind === 'messages' ||
              selection.kind === 'rules_summary' ||
              selection.kind === 'dev' ||
              selection.kind === 'psu' ||
              selection.kind === 'services_all'
                ? selection.kind
                : `${selection.kind}:${selection.id}`
            }
            onChange={(e) => {
              const val = e.target.value;
              if (
                val === 'station' ||
                val === 'testnode' ||
                val === 'comm' ||
                val === 'messages' ||
                val === 'rules_summary' ||
                val === 'dev' ||
                val === 'psu' ||
                val === 'services_all'
              ) {
                setSelection({ kind: val });
              } else {
                const [kind, id] = val.split(':');
                if (kind === 'channel' || kind === 'adapter' || kind === 'node') {
                  setSelection({ kind, id });
                } else if (kind === 'service') {
                  setSelection({
                    kind: 'service',
                    id: id as 'CommLogger' | 'ErrorLog' | 'MonitorService',
                  });
                }
              }
            }}
            className="w-full px-2.5 py-1.5 text-xs font-mono rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-800 dark:text-slate-200"
          >
            <option value="station">Bench: {station.id} ({station.label})</option>
            <option value="testnode">{t("Test modülü")}: pytest ({tests.length} test)</option>
            <option value="comm">Comm ({visibleChannels.length} kanal)</option>
            <option value="messages">{t("Comm Mesajları")} ({messages.length})</option>
            <option value="rules_summary">{t("RuleEngine (varsayılan / run / suite / test)")}</option>
            {!noDut && <option value="dev">DUT (DEV): {dev.state}</option>}
            {!noPower && <option value="psu">PS (Power Supply): {station.power.model}</option>}
            <option value="services_all">{t("Servisler (Tümü)")}</option>
            {visibleChannels.map((c) => (
              <option key={`ch-${c.id}`} value={`channel:${c.id}`}>
                Channel: {c.name} ({c.role})
              </option>
            ))}
            {visibleChannels.map((c) => (
              <option key={`ad-${c.id}`} value={`adapter:${c.id}`}>
                Adapter: {c.adapter} → {c.name}
              </option>
            ))}
            {station.nodes.map((n) => (
              <option key={n.id} value={`node:${n.id}`}>
                Node: {n.name} ({n.activeScenario})
              </option>
            ))}
            {station.services.map((s) => (
              <option key={s.id} value={`service:${s.id}`}>
                Servis: {s.name} ({s.enabled ? 'ON' : 'OFF'})
              </option>
            ))}
          </select>
        }
      >
        <div className="flex-1 overflow-y-auto p-4 space-y-4 text-xs">
          {liveEditor && (
            <button
              type="button"
              onClick={() => setMainSubTab('file')}
              className="w-full px-2.5 py-1.5 rounded border border-sky-300 dark:border-sky-700 text-sky-700 dark:text-sky-300 hover:bg-sky-50 dark:hover:bg-sky-950/40 text-[11px] font-semibold flex items-center justify-center gap-1.5"
              title={t('Kalıcı değişiklikler istasyon dosyasına yazılır')}
            >
              <Sliders className="w-3.5 h-3.5" />
              {t('İstasyon dosyasında düzenle')}
            </button>
          )}
          {/* 1. Station / Bench Config */}
          {selection.kind === 'station' && (
            <div className="space-y-3.5">
              {!liveEditor && (<>
<div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">
                  {t("Bench Etiketi (Label)")}
                </label>
                <input
                  type="text"
                  value={station.label}
                  onChange={(e) => onUpdateStation({ ...station, label: e.target.value })}
                  className="w-full px-2.5 py-1.5 rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                />
              </div>

              <div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">
                  {t("Açıklama")}
                </label>
                <textarea
                  rows={2}
                  value={station.description}
                  onChange={(e) => onUpdateStation({ ...station, description: e.target.value })}
                  className="w-full px-2.5 py-1.5 rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white resize-none"
                />
              </div>

              <div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">
                  {t("HttpCom Servis URL")}
                </label>
                <input
                  type="text"
                  placeholder="http://127.0.0.1:8080"
                  value={station.httpComUrl || ''}
                  onChange={(e) => onUpdateStation({ ...station, httpComUrl: e.target.value })}
                  className="w-full px-2.5 py-1.5 font-mono rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                />
              </div>

              </>)}
              {liveEditor && (
                <div className="space-y-2">
                  <div className="p-2.5 rounded-md border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0B0F17] font-mono text-[11px] space-y-1">
                    <div><span className="text-slate-400">{t("İstasyon")}: </span><span className="text-slate-900 dark:text-white">{station.id}</span></div>
                    <div className="break-all text-slate-500">{station.description}</div>
                  </div>
                  {liveSectionNames.map((via) => (
                    <LiveStationFields station={station.id} locked={runOwner !== 'idle' || benchOpen} onSaved={editor?.onStationsChanged} path={[via]} title={`[${via}]`} suggest={(liveSchema?.vias?.[via]?.section ?? []).map((k: any) => k.name)} />
                  ))}
                </div>
              )}
{(!liveEditor || variants.length > 0) && (
              <div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">
                  {t("Bench Varyantı")}
                </label>
                <div className="grid grid-cols-2 gap-1 p-1 bg-slate-100 dark:bg-[#0B0F17] rounded-md max-h-40 overflow-auto">
                  {(variants.length ? variants : ['—']).map((v) => (
                    <button
                      key={v}
                      type="button"
                      disabled={variantLocked || !variants.length}
                                onClick={() => onSelectVariant(v)}
                      className={`py-1.5 font-mono rounded transition-colors ${
                        station.variant === v
                          ? 'bg-white dark:bg-[#192233] text-sky-600 dark:text-sky-400 font-semibold shadow-xs'
                          : 'text-slate-500'
                      }`}
                    >
                      Variant {v}
                    </button>
                  ))}
                </div>
              </div>
              )}
              {liveEditor && (
                <NewVariantBox variants={variants} locked={runOwner !== 'idle' || benchOpen} onWritten={() => editor?.onStationsChanged?.()} />
              )}

              <div className="pt-3 border-t border-slate-200 dark:border-slate-800 space-y-2">
                <button
                  type="button"
                  onClick={() => {
                    if (liveEditor) return setMainSubTab('file');
                    setNewBaseId(station.id);
                    setShowNewStationModal(true);
                  }}
                  className="w-full py-2 px-3 rounded border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 font-medium flex items-center justify-center gap-1.5"
                >
                  <Plus className="w-3.5 h-3.5" />
                  {t("Yeni Bench Config Tanımla")}
                </button>
              </div>
            </div>
          )}

          {/* 1a. Test Node (pytest Runner) Inspector */}
          {selection.kind === 'testnode' && (
            <div className="space-y-3.5">
              <div className="p-3 rounded-md border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0B0F17] space-y-1.5">
                <div className="text-[11px] font-mono text-slate-400">{t("Aktif Çalıştırma Komutu")}</div>
                <div className="text-xs font-mono text-sky-600 dark:text-sky-400 break-all">
                  ASL_STATION=stations/{station.id}.toml pytest
                </div>
              </div>

              <div className="p-3 rounded-md border border-slate-200 dark:border-slate-800 space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">{t("Toplam Test Case")}</span>
                  <span className="font-mono tabular-nums font-semibold text-slate-900 dark:text-white">
                    {tests.length}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">{t("Geçen / Hatalı")}</span>
                  <span className="font-mono tabular-nums">
                    <span className="text-emerald-500 font-semibold">
                      {tests.filter((t) => t.status === 'passed').length}
                    </span>
                    {' / '}
                    <span className="text-rose-500 font-semibold">
                      {tests.filter((t) => t.status === 'FAILED' || t.status === 'ERROR').length}
                    </span>
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">{t("Bench Bağlantısı")}</span>
                  <span
                    className={`font-mono font-semibold ${
                      benchOpen ? 'text-emerald-500' : 'text-amber-500'
                    }`}
                  >
                    {benchOpen ? 'Bench OPEN' : 'Bench CLOSED'}
                  </span>
                </div>
              </div>

              <p className="text-slate-500 dark:text-slate-400 leading-relaxed">
                {t("Test modülü, donanımdan bağımsız mantıksal kanal ve sinyal adlarıyla Bench üzerinden testleri koşturur; adımları results/<koşu>/live.jsonl akışına yazar.")}
              </p>

              <button
                type="button"
                onClick={() => onNavigateTab('tests')}
                className="w-full py-2 px-3 rounded bg-sky-600 hover:bg-sky-500 text-white font-medium flex items-center justify-center gap-1.5"
              >
                <Terminal className="w-3.5 h-3.5" />
                {t("Tests & Steps Sekmesini Aç")}
              </button>
            </div>
          )}

          {/* 1b. CommEngine Inspector */}
          {selection.kind === 'comm' && (
            <div className="space-y-3.5">
              <div className="flex items-center justify-between pb-2 border-b border-slate-200 dark:border-slate-800">
                <span className="font-semibold text-slate-900 dark:text-white">
                  {t("Comm Durumu")}
                </span>
                <button
                  type="button"
                  onClick={onToggleBenchOpen}
                  className={`px-3 py-1 rounded font-mono font-medium ${
                    benchOpen
                      ? 'bg-emerald-600 text-white'
                      : 'bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-200'
                  }`}
                >
                  {benchOpen ? 'ONLINE' : 'OFFLINE'}
                </button>
              </div>

              {!liveEditor && (
<div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">
                  {t("HttpCom Köprü URL")}
                </label>
                <input
                  type="text"
                  placeholder="http://127.0.0.1:8080"
                  value={station.httpComUrl || ''}
                  onChange={(e) => onUpdateStation({ ...station, httpComUrl: e.target.value })}
                  className="w-full px-2.5 py-1.5 font-mono rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                />
              </div>
              )}

              <div>
                <div className="text-slate-500 dark:text-slate-400 mb-1.5">
                  {t("Bağlı Kanallar")} ({visibleChannels.length})
                </div>
                <div className="space-y-1.5">
                  {visibleChannels.map((c) => (
                    <button
                      key={c.id}
                      type="button"
                      onClick={() => setSelection({ kind: 'channel', id: c.id })}
                      className="w-full px-2.5 py-2 rounded border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0B0F17] hover:border-sky-500 flex items-center justify-between font-mono text-[11px]"
                    >
                      <span className="text-slate-800 dark:text-slate-200">{c.name}</span>
                      <span className="text-sky-600 dark:text-sky-400">
                        {c.adapter} · {c.connected ? 'OK' : t("KESİK")}
                      </span>
                    </button>
                  ))}
                </div>
              </div>

              <button
                type="button"
                onClick={() => setSelection({ kind: 'messages' })}
                className="w-full py-2 px-3 rounded border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:border-sky-500 hover:text-sky-500 font-medium flex items-center justify-between"
              >
                <span className="flex items-center gap-1.5">
                  <Mail className="w-3.5 h-3.5 text-sky-500" />
                  {t("Kayıtlı Mesaj Listesini Gör")}
                </span>
                <span className="font-mono text-[11px]">{messages.length}</span>
              </button>
            </div>
          )}

          {/* 1c. Comm Messages List Inspector */}
          {selection.kind === 'messages' && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-slate-500 dark:text-slate-400">
                  {t("Comm Mesaj Kayıtları")} ({messages.length})
                </span>
                <button
                  type="button"
                  onClick={() => onNavigateTab('traffic')}
                  className="text-[11px] font-mono text-sky-600 dark:text-sky-400 hover:underline flex items-center gap-1"
                >
                  {t("Tam Trace")}
                  <ExternalLink className="w-3 h-3" />
                </button>
              </div>

              <div className="space-y-2">
                {messages.map((msg) => {
                  const isOpenMsg = selectedMsgId === msg.id;
                  return (
                    <div
                      key={msg.id}
                      className={`rounded-md border transition-colors ${
                        isOpenMsg
                          ? 'border-sky-500 bg-sky-500/5'
                          : 'border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0B0F17]'
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => setSelectedMsgId(isOpenMsg ? null : msg.id)}
                        className="w-full p-2.5 text-left flex items-center justify-between gap-2"
                      >
                        <div className="min-w-0">
                          <div className="font-mono font-bold text-slate-900 dark:text-white truncate">
                            {msg.name}{' '}
                            <span className="font-normal text-[10px] text-slate-400">
                              ({msg.family})
                            </span>
                          </div>
                          <div className="font-mono text-[10px] text-sky-600 dark:text-sky-400">
                            {msg.channel} · {msg.direction} ·{' '}
                            {msg.periodSec ? `${msg.periodSec}s` : 'event'} · {msg.lengthBytes}B
                          </div>
                        </div>
                        <span className="font-mono tabular-nums text-[10px] text-slate-500 shrink-0">
                          {msg.direction === 'RX' ? `RX:${msg.rxCount}` : `TX:${msg.txCount}`}
                        </span>
                      </button>

                      {isOpenMsg && (
                        <div className="px-2.5 pb-2.5 pt-1 border-t border-slate-200/70 dark:border-slate-800 space-y-2">
                          <div className="text-[10px] font-mono text-slate-400">
                            Signature: {msg.signature}
                          </div>
                          <div className="flex flex-wrap gap-1">
                            {msg.fields.map((f) => (
                              <span
                                key={f}
                                className="px-1.5 py-0.5 rounded bg-white dark:bg-[#131A27] border border-slate-200 dark:border-slate-800 font-mono text-[10px] text-slate-700 dark:text-slate-300"
                              >
                                {f}
                              </span>
                            ))}
                          </div>
                          <div className="p-2 rounded bg-white dark:bg-[#131A27] border border-slate-200/70 dark:border-slate-800 font-mono text-[11px] text-slate-700 dark:text-slate-200 break-all">
                            {msg.lastValues}
                          </div>
                          {msg.direction !== 'RX' && (
                            <button
                              type="button"
                              onClick={() => onSendMessageOnce(msg.id)}
                              className="w-full py-1.5 px-2.5 rounded bg-sky-600 hover:bg-sky-500 text-white font-mono text-[11px] flex items-center justify-center gap-1"
                            >
                              <Send className="w-3 h-3" />
                              {t("Tek Gönder (send)")}
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* 1d. RuleEngine Summary Inspector (System / Run / Test Scope) */}
          {selection.kind === 'rules_summary' && (
            <div className="space-y-3.5">
              <div className="p-3 rounded-md border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0B0F17] space-y-1.5">
                <div className="font-semibold text-slate-900 dark:text-white">
                  {t("Kapsamlar (varsayılan / run / suite / test)")}
                </div>
                <p className="text-slate-500 dark:text-slate-400 leading-relaxed">
                  {t("Kurallar kodda tanımlanır; RuleEngine olay yolunu dinler. Ömür: varsayılan (Bench.default_rules, her testte), run (bench.for_run), suite = test grubu (bench.for_suite), test (varsayılan; test bitince kaldırılır). İhlal testi durdurmaz: sonda fail → FAILED, error → ERROR (ortam), warn → yalnızca rapor.")}
                </p>
              </div>

              <div className="grid grid-cols-3 gap-2 font-mono text-center">
                <div className="p-2 rounded border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0B0F17]">
                  <div className="text-[10px] text-slate-400">{t("Aktif")}</div>
                  <div className="text-sm font-bold text-emerald-500 tabular-nums">
                    {rules.filter((r) => r.state === 'active').length}
                  </div>
                </div>
                <div className="p-2 rounded border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0B0F17]">
                  <div className="text-[10px] text-slate-400">{t("Askıda")}</div>
                  <div className="text-sm font-bold text-amber-500 tabular-nums">
                    {rules.filter((r) => r.state === 'suspended').length}
                  </div>
                </div>
                <div className="p-2 rounded border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0B0F17]">
                  <div className="text-[10px] text-slate-400">{t("İhlal")}</div>
                  <div className="text-sm font-bold text-rose-500 tabular-nums">
                    {violations.length}
                  </div>
                </div>
              </div>

              <div className="space-y-1.5">
                {rules.map((r) => (
                  <div
                    key={r.id}
                    className="p-2 rounded border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0B0F17] flex items-center justify-between gap-2 font-mono text-[11px]"
                  >
                    <div className="min-w-0">
                      <div className="font-semibold text-slate-900 dark:text-white truncate">
                        {r.name}
                      </div>
                      <div className="text-[10px] text-slate-400 truncate">
                        {r.source} · {r.kind}
                      </div>
                    </div>
                    <span
                      className={
                        r.violationCount > 0
                          ? 'text-rose-500 font-semibold'
                          : 'text-emerald-500'
                      }
                    >
                      {r.violationCount > 0 ? `${r.violationCount} ihlal` : r.state}
                    </span>
                  </div>
                ))}
              </div>

              <button
                type="button"
                onClick={() => onNavigateTab('rules')}
                className="w-full py-2 px-3 rounded bg-sky-600 hover:bg-sky-500 text-white font-medium flex items-center justify-center gap-1.5"
              >
                <ShieldCheck className="w-3.5 h-3.5" />
                {t("Rules Sekmesinde Düzenle")}
              </button>
            </div>
          )}

          {/* 2. DEV Inspector */}
          {selection.kind === 'dev' && (
            <div className="space-y-3.5">
              <div className="p-3 rounded-md border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0B0F17] flex items-center justify-between font-mono">
                <span className="text-slate-500">{t("Durum")}</span>
                <span className={`font-bold ${devStateTone}`}>{dev.state}</span>
              </div>

              {!liveEditor && (<>
<div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">
                  {t("Heartbeat Mesajı")}
                </label>
                <input
                  type="text"
                  value={dev.heartbeatMsg}
                  onChange={(e) => onUpdateDev({ heartbeatMsg: e.target.value })}
                  className="w-full px-2.5 py-1.5 font-mono rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-slate-500 dark:text-slate-400 mb-1">
                    Boot Timeout (s)
                  </label>
                  <input
                    type="number"
                    step={0.5}
                    value={dev.bootTimeSec}
                    onChange={(e) => onUpdateDev({ bootTimeSec: Number(e.target.value) || 2 })}
                    className="w-full px-2.5 py-1.5 font-mono tabular-nums rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                  />
                </div>
                <div>
                  <label className="block text-slate-500 dark:text-slate-400 mb-1">
                    {t("Lost Eşiği (adet)")}
                  </label>
                  <input
                    type="number"
                    min={1}
                    value={dev.lostThreshold}
                    onChange={(e) => onUpdateDev({ lostThreshold: Number(e.target.value) || 5 })}
                    className="w-full px-2.5 py-1.5 font-mono tabular-nums rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                  />
                </div>
              </div>

              </>)}
              {liveEditor && <LiveStationFields station={station.id} locked={runOwner !== 'idle' || benchOpen} onSaved={editor?.onStationsChanged} path={['dut']} title={t('DUT sınıfı')} suggest={['class']} />}
              <div className="pt-3 border-t border-slate-200 dark:border-slate-800 grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => onDevAction('power_on')}
                  className="py-1.5 px-2.5 rounded bg-emerald-600 hover:bg-emerald-500 text-white font-medium"
                >
                  ensure(OP)
                </button>
                <button
                  type="button"
                  onClick={() => onDevAction('power_cycle')}
                  className="py-1.5 px-2.5 rounded border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center justify-center gap-1"
                >
                  <RefreshCw className="w-3 h-3" /> Cycle
                </button>
{!liveEditor && (
                <button
                  type="button"
                  onClick={() => onDevAction('run_ibit')}
                  className="py-1.5 px-2.5 rounded border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  run_ibit()
                </button>
                )}
                <button
                  type="button"
                  onClick={() => onDevAction('power_off')}
                  className="py-1.5 px-2.5 rounded border border-rose-200 dark:border-rose-900/60 text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/30"
                >
                  Power OFF
                </button>
              </div>
              {liveEditor && (
                <div className="space-y-1.5">
                  <div className="text-slate-500 dark:text-slate-400">{t('DUT istekleri (Bench açıkken)')}</div>
                  {dutRequests.length ? (
                    <div className="flex flex-wrap gap-1.5">
                      {dutRequests.map((r) => (
                        <button key={r} type="button" disabled={!benchOpen} onClick={() => onDutRequest(r)}
                          className="px-2 py-1 rounded border border-slate-200 dark:border-slate-700 font-mono text-[11px] hover:border-sky-500 disabled:opacity-50">
                          request("{r}")
                        </button>
                      ))}
                    </div>
                  ) : (
                    <div className="text-slate-400">{benchOpen ? t('DUT sınıfında go_<DURUM> metodu yok.') : t('Bench açılınca DUT istekleri burada listelenir.')}</div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* 3. PSU Inspector */}
          {selection.kind === 'psu' && (
            <div className="space-y-3.5">
              <div className="flex items-center justify-between pb-2 border-b border-slate-200 dark:border-slate-800">
                <span className="font-semibold text-slate-900 dark:text-white">{t("Güç Çıkışı")}</span>
                <button
                  type="button"
                  onClick={onTogglePsuOutput}
                  className={`px-3 py-1 rounded font-medium flex items-center gap-1.5 ${
                    station.power.outputOn
                      ? 'bg-emerald-600 text-white'
                      : 'bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-200'
                  }`}
                >
                  <Power className="w-3.5 h-3.5" />
                  {station.power.outputOn ? 'ON' : 'OFF'}
                </button>
              </div>

              {!liveEditor && (<>
<div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">
                  {t("Güç Uygulaması (Type)")}
                </label>
                <select
                  value={station.power.type}
                  onChange={(e) =>
                    onUpdateStation({
                      ...station,
                      power: {
                        ...station.power,
                        type: e.target.value as StationConfig['power']['type'],
                      },
                    })
                  }
                  className="w-full px-2.5 py-1.5 font-mono rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                >
                  <option value="PsuPower">PsuPower</option>
                  <option value="ManualPower">ManualPower</option>
                  <option value="SwitchPower">SwitchPower</option>
                </select>
              </div>

              <div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">
                  Model / Host
                </label>
                <input
                  type="text"
                  value={station.power.model}
                  onChange={(e) =>
                    onUpdateStation({
                      ...station,
                      power: { ...station.power, model: e.target.value },
                    })
                  }
                  className="w-full px-2.5 py-1.5 rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white mb-2"
                />
                <input
                  type="text"
                  value={station.power.host}
                  onChange={(e) =>
                    onUpdateStation({
                      ...station,
                      power: { ...station.power, host: e.target.value },
                    })
                  }
                  className="w-full px-2.5 py-1.5 font-mono rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-slate-500 dark:text-slate-400 mb-1">
                    {t("Gerilim (V)")}
                  </label>
                  <input
                    type="number"
                    step={0.5}
                    value={station.power.setVoltageV}
                    onChange={(e) =>
                      onChangePsuTarget(Number(e.target.value) || 0, station.power.setCurrentA)
                    }
                    className="w-full px-2.5 py-1.5 font-mono tabular-nums rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                  />
                </div>
                <div>
                  <label className="block text-slate-500 dark:text-slate-400 mb-1">
                    {t("Akım (A)")}
                  </label>
                  <input
                    type="number"
                    step={0.1}
                    value={station.power.setCurrentA}
                    onChange={(e) =>
                      onChangePsuTarget(station.power.setVoltageV, Number(e.target.value) || 0.1)
                    }
                    className="w-full px-2.5 py-1.5 font-mono tabular-nums rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                  />
                </div>
              </div>
</>)}
              {liveEditor && (<>
                <LiveStationFields station={station.id} locked={runOwner !== 'idle' || benchOpen} onSaved={editor?.onStationsChanged} path={['power']} title='[power]' hide={['output']} choices={{ type: Object.keys(liveSchema?.power_types ?? {}) }} suggest={[...(liveSchema?.power_keys ?? []), ...Object.values(liveSchema?.transports ?? {}).flatMap((x: any) => x.keys)].filter((k: string) => k !== 'output')} />
                <LiveStationFields station={station.id} locked={runOwner !== 'idle' || benchOpen} onSaved={editor?.onStationsChanged} path={['power', 'output', '1']} title={t('Çıkış 1 değerleri')} suggest={liveSchema?.output_keys ?? ['voltage', 'current', 'ovp']} />
              </>)}
            </div>
          )}

          {/* 4. Channel & Adapter Inspector */}
          {(selection.kind === 'channel' || selection.kind === 'adapter') && selectedChannel && (
            <div className="space-y-3.5">
              <div className="flex items-center justify-between pb-2 border-b border-slate-200 dark:border-slate-800">
                <div>
                  <div className="font-semibold text-slate-900 dark:text-white font-mono">
                    {selectedChannel.name}
                  </div>
                  <div className="text-[11px] font-mono text-slate-400">
                    {selectedChannel.role} · {selectedChannel.attached.join(', ')}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => onToggleChannelConnection(selectedChannel.id)}
                  className={`px-2.5 py-1 rounded text-[11px] font-mono font-medium flex items-center gap-1 ${
                    selectedChannel.connected
                      ? 'bg-emerald-600 text-white'
                      : 'bg-rose-600 text-white'
                  }`}
                >
                  <Unplug className="w-3 h-3" />
                  {selectedChannel.connected ? t("Bağlı") : 'Kesik'}
                </button>
              </div>

              {!liveEditor && (<>
<div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">
                  {t("Adapter Türü")}
                </label>
                <select
                  value={selectedChannel.adapter}
                  onChange={(e) =>
                    updateChannel(selectedChannel.id, { adapter: e.target.value as AdapterKind })
                  }
                  className="w-full px-2.5 py-1.5 font-mono rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                >
                  <option value="httpcom">httpcom</option>
                  <option value="serial">serial</option>
                  <option value="udp">udp</option>
                  <option value="sim">sim</option>
                </select>
              </div>

              <div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">
                  {t("Fiziksel Ayarlar")}
                </label>
                <input
                  type="text"
                  value={selectedChannel.physicalSettings}
                  onChange={(e) =>
                    updateChannel(selectedChannel.id, { physicalSettings: e.target.value })
                  }
                  className="w-full px-2.5 py-1.5 font-mono rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                />
              </div>

              <div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">
                  Splitter
                </label>
                <input
                  type="text"
                  value={selectedChannel.splitter}
                  onChange={(e) => updateChannel(selectedChannel.id, { splitter: e.target.value })}
                  className="w-full px-2.5 py-1.5 font-mono rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                />
              </div>

              <label className="flex items-center justify-between pt-1 cursor-pointer">
                <span className="text-slate-700 dark:text-slate-300">manual=True</span>
                <input
                  type="checkbox"
                  checked={selectedChannel.manualRead}
                  onChange={(e) =>
                    updateChannel(selectedChannel.id, { manualRead: e.target.checked })
                  }
                  className="rounded border-slate-300 text-sky-600"
                />
              </label>

              <div className="pt-3 border-t border-slate-200 dark:border-slate-800 space-y-2.5">
                <div className="font-semibold text-slate-800 dark:text-slate-200">
                  {t("Adapter Filtresi")}
                </div>
                <div className="grid grid-cols-3 gap-1 p-1 bg-slate-100 dark:bg-[#0B0F17] rounded-md">
                  {(['NONE', 'INCLUSIVE', 'EXCLUSIVE'] as FilterMode[]).map((mode) => (
                    <button
                      key={mode}
                      type="button"
                      onClick={() => updateChannel(selectedChannel.id, { filterMode: mode })}
                      className={`py-1 text-[11px] font-mono rounded transition-colors ${
                        selectedChannel.filterMode === mode
                          ? 'bg-white dark:bg-[#192233] text-slate-900 dark:text-white shadow-xs'
                          : 'text-slate-500'
                      }`}
                    >
                      {mode}
                    </button>
                  ))}
                </div>

                {selectedChannel.filterMode !== 'NONE' && (
                  <div className="space-y-2">
                    {selectedChannel.filterGroups.map((fg, idx) => (
                      <div
                        key={fg.id}
                        className="p-2 rounded border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0B0F17] flex items-center justify-between font-mono text-[11px]"
                      >
                        <span>
                          G{idx + 1}:{' '}
                          {fg.entries.map((e) => `[${e.bytePos}]==${e.valueHex}`).join(' & ')}
                        </span>
                        <button
                          type="button"
                          onClick={() =>
                            updateChannel(selectedChannel.id, {
                              filterGroups: selectedChannel.filterGroups.filter(
                                (g) => g.id !== fg.id
                              ),
                            })
                          }
                          className="text-slate-400 hover:text-rose-500"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    ))}
                    <button
                      type="button"
                      onClick={() =>
                        updateChannel(selectedChannel.id, {
                          filterGroups: [
                            ...selectedChannel.filterGroups,
                            {
                              id: `fg-${Date.now()}`,
                              entries: [{ bytePos: 1, valueHex: '0x10' }],
                            },
                          ],
                        })
                      }
                      className="w-full py-1.5 rounded border border-dashed border-slate-300 dark:border-slate-700 text-slate-500 hover:border-sky-500 hover:text-sky-500"
                    >
                      {t("+ Filtre Grubu")}
                    </button>
                  </div>
                )}
              </div>
</>)}
              {liveEditor && (<>
                <LiveStationFields station={station.id} locked={runOwner !== 'idle' || benchOpen} onSaved={editor?.onStationsChanged} path={['interfaces', selectedChannel.name]} title={t('Kanal satırı')} choices={{ via: Object.keys(liveSchema?.vias ?? {}) }} suggest={[...(liveSchema?.vias?.[liveVia(selectedChannel.name)]?.line_keys ?? []), 'config']} />
                {liveVia(selectedChannel.name) && <LiveStationFields station={station.id} locked={runOwner !== 'idle' || benchOpen} onSaved={editor?.onStationsChanged} path={[liveVia(selectedChannel.name)]} title={`[${liveVia(selectedChannel.name)}]`} suggest={(liveSchema?.vias?.[liveVia(selectedChannel.name)]?.section ?? []).map((k: any) => k.name)} />}
                <AdapterFilterBox channel={selectedChannel.name} benchOpen={benchOpen} locked={runOwner !== 'idle'} />
              </>)}
            </div>
          )}

          {/* 5. Simulation Node Inspector */}
          {selection.kind === 'node' && selectedNode && (
            <div className="space-y-3.5">
              <div className="flex items-center justify-between pb-2 border-b border-slate-200 dark:border-slate-800">
                <span className="font-semibold text-slate-900 dark:text-white">{t("Düğüm Durumu")}</span>
                <button
                  type="button"
                  onClick={() => onToggleNodeEnabled(selectedNode.id)}
                  className={`px-3 py-1 rounded font-medium ${
                    selectedNode.enabled
                      ? 'bg-emerald-600 text-white'
                      : 'bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-200'
                  }`}
                >
                  {selectedNode.enabled ? 'Aktif' : 'Durduruldu'}
                </button>
              </div>

              {!liveEditor && (<>
<div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">{t("Düğüm Adı")}</label>
                <input
                  type="text"
                  value={selectedNode.name}
                  onChange={(e) => updateNode(selectedNode.id, { name: e.target.value })}
                  className="w-full px-2.5 py-1.5 font-mono rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                />
              </div>

              <div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">
                  {t("Bağlı Kanal (Bus Line)")}
                </label>
                <select
                  value={selectedNode.channel}
                  onChange={(e) => updateNode(selectedNode.id, { channel: e.target.value })}
                  className="w-full px-2.5 py-1.5 font-mono rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                >
                  {visibleChannels.map((c) => (
                    <option key={c.id} value={c.name}>
                      {c.name} ({c.role})
                    </option>
                  ))}
                </select>
              </div>

              </>)}
              <div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">
                  {t("Aktif Senaryo")}
                </label>
                <select
                  value={selectedNode.activeScenario}
                  onChange={(e) => onChangeNodeScenario(selectedNode.id, e.target.value)}
                  className="w-full px-2.5 py-1.5 font-mono rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                >
                  {selectedNode.scenarios.map((sc) => (
                    <option key={sc} value={sc}>
                      {sc}
                    </option>
                  ))}
                </select>
              </div>

              {!liveEditor && (<>
<div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">
                  {t("Periyot (sn)")}
                </label>
                <input
                  type="number"
                  step={0.1}
                  min={0.05}
                  value={selectedNode.txPeriodSec}
                  onChange={(e) =>
                    updateNode(selectedNode.id, { txPeriodSec: Number(e.target.value) || 0.5 })
                  }
                  className="w-full px-2.5 py-1.5 font-mono tabular-nums rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                />
              </div>

              <button
                type="button"
                onClick={() => handleDeleteNode(selectedNode.id)}
                className="w-full mt-2 py-1.5 rounded border border-rose-200 dark:border-rose-900/60 text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/30 flex items-center justify-center gap-1.5"
              >
                <Trash2 className="w-3.5 h-3.5" />
                {t("Düğümü Kaldır")}
              </button>
</>)}
              {liveEditor && <LiveStationFields station={station.id} locked={runOwner !== 'idle' || benchOpen} onSaved={editor?.onStationsChanged} path={['nodes']} title='[nodes]' />}
            </div>
          )}

          {/* 6. All Services Overview Inspector */}
          {selection.kind === 'services_all' && (
            <div className="space-y-3">
              <p className="text-slate-500 dark:text-slate-400 leading-relaxed">
                {t("Bench üzerinde çalışan arka plan servislerini buradan açıp kapatabilir veya detaylarına geçebilirsiniz.")}
              </p>
              <div className="space-y-2">
                {station.services.map((srv) => (
                  <div
                    key={srv.id}
                    className="p-2.5 rounded border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0B0F17] space-y-1.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <button
                        type="button"
                        onClick={() => setSelection({ kind: 'service', id: srv.id })}
                        className="font-semibold text-slate-900 dark:text-white hover:text-sky-500 text-left"
                      >
                        {srv.name}
                      </button>
                      <button
                        type="button"
                        onClick={() => onToggleService(srv.id)}
                        className={`px-2 py-0.5 rounded text-[11px] font-mono ${
                          srv.enabled
                            ? 'bg-emerald-600 text-white'
                            : 'bg-slate-200 dark:bg-slate-700 text-slate-600 dark:text-slate-300'
                        }`}
                      >
                        {srv.enabled ? 'ON' : 'OFF'}
                      </button>
                    </div>
                    <div className="text-[11px] font-mono text-slate-400 truncate">
                      {srv.endpointOrPath}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* 7. Service Inspector */}
          {selection.kind === 'service' && selectedService && (
            <div className="space-y-3.5">
              <div className="flex items-center justify-between pb-2 border-b border-slate-200 dark:border-slate-800">
                <span className="font-semibold text-slate-900 dark:text-white">{t("Servis Durumu")}</span>
                <button
                  type="button"
                  onClick={() => onToggleService(selectedService.id)}
                  className={`px-3 py-1 rounded font-medium ${
                    selectedService.enabled
                      ? 'bg-emerald-600 text-white'
                      : 'bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-200'
                  }`}
                >
                  {selectedService.enabled ? t("Açık") : t("Kapalı")}
                </button>
              </div>

              <p className="text-slate-600 dark:text-slate-300 leading-relaxed">
                {selectedService.description}
              </p>

              <div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">
                  {t("Çıktı Yolu / Endpoint")}
                </label>
{liveEditor ? (
                  <div className="px-2.5 py-1.5 font-mono rounded bg-slate-50 dark:bg-[#0B0F17] text-slate-600 dark:text-slate-300">{selectedService.endpointOrPath}</div>
                ) : (
                <input
                  type="text"
                  value={selectedService.endpointOrPath}
                  onChange={(e) =>
                    onUpdateStation({
                      ...station,
                      services: station.services.map((s) =>
                        s.id === selectedService.id
                          ? { ...s, endpointOrPath: e.target.value }
                          : s
                      ),
                    })
                  }
                  className="w-full px-2.5 py-1.5 font-mono rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                />
                )}
              </div>
            </div>
          )}
        </div>
      </ResizableRightPanel>
      )}

      {/* New Station / Bench Config Modal */}
      {showNewStationModal && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131A27] p-5 space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-200 dark:border-slate-800">
              <div className="flex items-center gap-2">
                <Cpu className="w-4 h-4 text-sky-500" />
                <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
                  {t("Yeni Bench / Station Config Oluştur")}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setShowNewStationModal(false)}
                className="text-slate-400 hover:text-slate-200"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <form onSubmit={handleCreateStationSubmit} className="space-y-3 text-xs">
              <div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">
                  Station ID (stations/&lt;id&gt;.toml)
                </label>
                <input
                  type="text"
                  required
                  placeholder={t("örn: lab3")}
                  value={newIdInput}
                  onChange={(e) => setNewIdInput(e.target.value)}
                  className="w-full px-3 py-1.5 font-mono rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                />
              </div>
              <div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">
                  {t("Bench Etiketi")}
                </label>
                <input
                  type="text"
                  placeholder={t("örn: lab3 (MIL-1553 Rack B)")}
                  value={newLabelInput}
                  onChange={(e) => setNewLabelInput(e.target.value)}
                  className="w-full px-3 py-1.5 rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                />
              </div>
              <div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">
                  {t("Temel Şablon")}
                </label>
                <select
                  value={newBaseId}
                  onChange={(e) => setNewBaseId(e.target.value)}
                  className="w-full px-3 py-1.5 font-mono rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                >
                  {allStations.map((st) => (
                    <option key={st.id} value={st.id}>
                      {st.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-slate-500 dark:text-slate-400 mb-1">{t("Açıklama")}</label>
                <input
                  type="text"
                  placeholder={t("Kısa istasyon açıklaması...")}
                  value={newDescInput}
                  onChange={(e) => setNewDescInput(e.target.value)}
                  className="w-full px-3 py-1.5 rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#0B0F17] text-slate-900 dark:text-white"
                />
              </div>
              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowNewStationModal(false)}
                  className="px-3 py-1.5 rounded border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300"
                >
                  {t("İptal")}
                </button>
                <button
                  type="submit"
                  className="px-3.5 py-1.5 font-medium rounded bg-sky-600 hover:bg-sky-500 text-white flex items-center gap-1"
                >
                  <Check className="w-3.5 h-3.5" />
                  {t("Oluştur ve Aktifleştir")}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* local.toml Modal */}
      {showTomlModal && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
          <div className="w-full max-w-xl rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131A27] p-5 space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-200 dark:border-slate-800">
              <div className="flex items-center gap-2">
                <FileCode className="w-4 h-4 text-sky-500" />
                <h3 className="text-sm font-semibold text-slate-900 dark:text-white font-mono">
                  stations/local.toml
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setShowTomlModal(false)}
                className="text-slate-400 hover:text-slate-200"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <pre className="p-3.5 rounded-md bg-[#0B0F17] border border-slate-800 text-xs font-mono text-slate-200 overflow-auto max-h-80">
              {generateTomlContent()}
            </pre>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowTomlModal(false)}
                className="px-3 py-1.5 text-xs rounded border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300"
              >
                {t("Kapat")}
              </button>
              <button
                type="button"
                onClick={() => {
                  handleDownloadToml();
                  setShowTomlModal(false);
                }}
                className="px-3.5 py-1.5 text-xs font-medium rounded bg-sky-600 hover:bg-sky-500 text-white flex items-center gap-1.5"
              >
                <Download className="w-3.5 h-3.5" />
                {t("local.toml İndir")}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
