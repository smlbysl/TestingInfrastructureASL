import React, { useEffect, useState } from 'react';
import { ChevronUp, Folder, FolderOpen, Home, Plus, Trash2, X } from 'lucide-react';
import * as L from '../live';
import { fill, useT } from '../i18n';
import { HeaderSpec, HeaderTable } from './HeaderEditor';

export type WizardMode = 'new' | 'open' | 'saveas';

interface DirList {
  path: string;
  parent: string;
  dirs: { name: string; path: string; project: boolean }[];
  home: string;
  roots: string[];
  empty: boolean;
  project: boolean;
}

interface Channel {
  attr: string;
  name: string;
  protocol: string;
  interface: number;
}

const input =
  'w-full px-2 py-1 font-mono text-[11px] rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] text-slate-800 dark:text-slate-200 disabled:opacity-50';
const btn = 'px-3 py-1.5 rounded border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 disabled:opacity-40';
const primary = 'px-3 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-white disabled:opacity-40';
const attrOf = (name: string) => {
  const a = name.replace(/\W+/g, '_').replace(/^_+|_+$/g, '').toUpperCase();
  return a && !/^\d/.test(a) ? a : `CH_${a}`;
};
const sep = (p: string) => (p.includes('\\') && !p.includes('/') ? '\\' : '/');

/** Sunucudaki klasörler (tarayıcı yerel yol veremez): gez, seç, yeni klasör adı yaz. */
const FolderPicker: React.FC<{ value: string; onChange: (p: string) => void; allowNew?: boolean }> = ({ value, onChange, allowNew }) => {
  const t = useT();
  const [list, setList] = useState<DirList | null>(null);
  const [error, setError] = useState('');
  const [newName, setNewName] = useState('');
  const go = async (path: string) => {
    setError('');
    try {
      const l = await L.api<DirList>(`fs/list?path=${encodeURIComponent(path)}`);
      setList(l);
      onChange(l.path);
    } catch (e) {
      setError((e as Error).message);
    }
  };
  useEffect(() => {
    go(value);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return (
    <div className="space-y-1.5">
      <div className="flex items-center gap-1.5">
        <button type="button" className="px-1.5 py-1 rounded border border-slate-200 dark:border-slate-700" title={t('Ana klasör')} onClick={() => list && go(list.home)}>
          <Home className="w-3 h-3" />
        </button>
        <button type="button" className="px-1.5 py-1 rounded border border-slate-200 dark:border-slate-700 disabled:opacity-30" disabled={!list?.parent} title={t('Üst klasör')} onClick={() => list && go(list.parent)}>
          <ChevronUp className="w-3 h-3" />
        </button>
        <input className={input} value={value} onChange={(e) => onChange(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && go(value)} />
        <button type="button" className={btn} onClick={() => go(value)}>
          {t('Git')}
        </button>
      </div>
      {list && list.roots.length > 0 && (
        <div className="flex gap-1">
          {list.roots.map((r) => (
            <button key={r} type="button" className="px-1.5 py-0.5 rounded border border-slate-200 dark:border-slate-700 font-mono text-[10px]" onClick={() => go(r)}>
              {r}
            </button>
          ))}
        </div>
      )}
      {error && <div className="text-rose-500">{error}</div>}
      <div className="h-48 overflow-auto rounded border border-slate-200 dark:border-slate-800">
        {list?.dirs.map((d) => (
          <button
            key={d.path}
            type="button"
            onClick={() => go(d.path)}
            className="w-full px-2 py-1 text-left flex items-center gap-2 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-200"
          >
            {d.project ? <FolderOpen className="w-3.5 h-3.5 text-sky-500" /> : <Folder className="w-3.5 h-3.5 text-slate-400" />}
            <span className="font-mono text-[11px]">{d.name}</span>
            {d.project && <span className="text-[10px] text-sky-500">pyproject.toml</span>}
          </button>
        ))}
        {list && !list.dirs.length && <div className="p-2 text-slate-500">{t('Alt klasör yok.')}</div>}
      </div>
      {allowNew && list && (
        <div className="flex items-center gap-1.5">
          <input className={input} placeholder={t('yeni klasör adı (oluşturulur)')} value={newName} onChange={(e) => setNewName(e.target.value)} />
          <button
            type="button"
            className={btn}
            disabled={!/^[^\\/:*?"<>|]+$/.test(newName)}
            onClick={() => {
              onChange(`${list.path.replace(/[\\/]$/, '')}${sep(list.path)}${newName}`);
              setNewName('');
            }}
          >
            {t('Bu adla')}
          </button>
        </div>
      )}
    </div>
  );
};

interface Inspect {
  root: string;
  name: string;
  pyproject: boolean;
  tool_asl: Record<string, any>;
  ready: boolean;
  candidates: { channels: string[]; projects: string[]; messages: string[]; rules?: string[]; variants?: string[]; folders: string[] };
}

/** Dosya → Yeni proje / Aç / Farklı kaydet. Başarılı olunca sayfa yeni projeyle yeniden yüklenir. */
export const ProjectWizard: React.FC<{ mode: WizardMode; current: string; locked: boolean; onClose: () => void }> = ({ mode, current, locked, onClose }) => {
  const t = useT();
  const tt = (s: string, v: Record<string, string | number>) => fill(t(s), v);
  const parent = current ? current.replace(/[\\/][^\\/]+[\\/]?$/, '') : '';
  const [folder, setFolder] = useState(mode === 'open' ? parent : parent);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<any>(null);

  // yeni proje
  const [step, setStep] = useState(0);
  const [name, setName] = useState('');
  const [channels, setChannels] = useState<Channel[]>([]);
  const [protocols, setProtocols] = useState<string[]>(['rs422', 'ethernet', 'mil1553']);
  const [header, setHeader] = useState<HeaderSpec | null>(null);
  const [example, setExample] = useState(true);
  const [variants, setVariants] = useState('');
  const [git, setGit] = useState(false);
  // aç
  const [recent, setRecent] = useState<{ root: string; name: string; exists: boolean }[]>([]);
  const [inspect, setInspect] = useState<Inspect | null>(null);
  const [link, setLink] = useState<Record<string, string>>({});
  // farklı kaydet
  const [skeleton, setSkeleton] = useState(false);
  const [openAfter, setOpenAfter] = useState(true);

  useEffect(() => {
    if (mode === 'new')
      L.api<any>('project/template').then((r) => {
        setChannels(r.channels);
        setProtocols(r.protocols);
        setHeader({ ...r.header, families: r.header.families.map((f: any) => ({ ...f, isNew: true })) });
      });
    if (mode === 'open') L.api<any>('project/recent').then((r) => setRecent(r.recent.filter((x: any) => x.root !== r.current)));
  }, [mode]);

  const reload = () => window.setTimeout(() => window.location.reload(), 600);
  const call = async (fn: () => Promise<any>) => {
    setBusy(true);
    setError('');
    try {
      const r = await fn();
      return r;
    } catch (e) {
      setError((e as Error).message);
      return null;
    } finally {
      setBusy(false);
    }
  };

  const doInspect = async (path: string) => {
    const r = await call(() => L.api<Inspect>(`project/inspect?path=${encodeURIComponent(path)}`));
    if (!r) return;
    setInspect(r);
    const c = r.candidates || {};
    setLink({
      channels: r.tool_asl.channels || c.channels?.[0] || '',
      projects: (r.tool_asl.projects || [c.projects?.[0] || ''])[0] || '',
      messages: (r.tool_asl.messages || c.messages || []).join(', '),
      rules: r.tool_asl.rules || c.rules?.[0] || '',
      variants: r.tool_asl.variants || c.variants?.[0] || '',
      stations: r.tool_asl.stations || c.folders?.find((f: string) => f.endsWith('stations')) || 'stations',
      logs: r.tool_asl.logs || 'logs',
    });
  };
  const openProject = async (root: string) => {
    const r = await call(() => L.api('project/open', { root }));
    if (r) reload();
  };

  const channelNames = channels.map((c) => `Channels.${c.attr || attrOf(c.name)}`);
  const setCh = (i: number, patch: Partial<Channel>) => setChannels((cs) => cs.map((c, j) => (j === i ? { ...c, ...patch } : c)));

  const variantList = variants.split(/[\s,]+/).filter(Boolean);

  const create = async () => {
    const body = {
      root: folder,
      name: name.trim() || folder.split(/[\\/]/).filter(Boolean).pop() || 'project',
      channels: channels.map((c) => ({ ...c, attr: c.attr || attrOf(c.name) })),
      header: header && {
        ...header,
        channel: channelNames.includes(header.channel) ? header.channel : channelNames[0],
        families: header.families.map(({ isNew, ...f }) => f),
      },
      example,
      variants: variantList,
      git,
      open: true,
    };
    const r = await call(() => L.api<any>('project/new', body, 300000));
    if (r) setDone(r);
  };

  const title = mode === 'new' ? t('Yeni proje') : mode === 'open' ? t('Proje aç') : t('Farklı kaydet');
  const steps = [t('Klasör'), t('Ad ve kanallar'), t('Header'), t('Seçenekler')];

  return (
    <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4" onClick={onClose}>
      <div
        className="w-full max-w-4xl max-h-[92vh] overflow-auto rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131A27] p-5 space-y-4 text-xs"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between">
          <div>
            <div className="text-sm font-semibold text-slate-900 dark:text-white">{title}</div>
            <div className="text-slate-500">{tt('Şu an açık: {p}', { p: current || '-' })}</div>
          </div>
          <button type="button" onClick={onClose} className="text-slate-400 hover:text-slate-200">
            <X className="w-4 h-4" />
          </button>
        </div>
        {locked && mode !== 'saveas' && (
          <div className="p-2 rounded border border-amber-500/40 bg-amber-500/10 text-amber-600 dark:text-amber-300">
            {t('Koşu ya da Bench sürerken başka projeye geçilemez: önce kapatın.')}
          </div>
        )}
        {error && <div className="p-2 rounded border border-rose-500/40 bg-rose-500/10 text-rose-500 whitespace-pre-wrap">{error}</div>}

        {/* ------------------------------------------------------------ yeni proje */}
        {mode === 'new' && !done && (
          <>
            <div className="flex gap-1">
              {steps.map((s, i) => (
                <button key={s} type="button" onClick={() => i < step && setStep(i)} className={`px-2.5 py-1 rounded-full border ${i === step ? 'border-sky-500 text-sky-600 dark:text-sky-300 bg-sky-500/10' : 'border-slate-200 dark:border-slate-700 text-slate-500'}`}>
                  {i + 1}. {s}
                </button>
              ))}
            </div>
            {step === 0 && (
              <div className="space-y-2">
                <div className="text-slate-500">{t('Boş ya da henüz olmayan bir klasör seçin (dolu klasör için Dosya → Aç). Yeni klasör adını alttan yazabilirsiniz.')}</div>
                <FolderPicker value={folder} onChange={setFolder} allowNew />
              </div>
            )}
            {step === 1 && (
              <div className="space-y-3">
                <label className="block space-y-1">
                  <div className="text-slate-500">{t('Proje (component) adı')}</div>
                  <input className={input} value={name} placeholder={folder.split(/[\\/]/).pop()} onChange={(e) => setName(e.target.value)} />
                </label>
                <div>
                  <div className="font-semibold text-slate-800 dark:text-slate-200 mb-1">{t('Kanallar')}</div>
                  <div className="text-slate-500 mb-1.5">{t("Mantıksal adlar. stations/sim.toml her kanalı simüle UTS'ye bağlar; gerçek masa için istasyon dosyasından via değişir.")}</div>
                  <table className="w-full">
                    <thead>
                      <tr className="text-left text-[10px] uppercase tracking-wide text-slate-400">
                        <th className="py-1 pr-2">{t('Kanal adı')}</th>
                        <th className="py-1 pr-2">{t('Koddaki adı')}</th>
                        <th className="py-1 pr-2 w-32">{t('Protokol (sim)')}</th>
                        <th className="py-1 pr-2 w-20">{t('Arayüz no')}</th>
                        <th className="w-8" />
                      </tr>
                    </thead>
                    <tbody>
                      {channels.map((c, i) => (
                        <tr key={i}>
                          <td className="py-0.5 pr-2">
                            <input className={input} value={c.name} placeholder="rs422.p1" onChange={(e) => setCh(i, { name: e.target.value })} />
                          </td>
                          <td className="py-0.5 pr-2">
                            <input className={input} value={c.attr} placeholder={attrOf(c.name)} onChange={(e) => setCh(i, { attr: e.target.value })} />
                          </td>
                          <td className="py-0.5 pr-2">
                            <select className={input} value={c.protocol} onChange={(e) => setCh(i, { protocol: e.target.value })}>
                              {protocols.map((p) => (
                                <option key={p}>{p}</option>
                              ))}
                            </select>
                          </td>
                          <td className="py-0.5 pr-2">
                            <input className={input} type="number" min={0} value={c.interface} onChange={(e) => setCh(i, { interface: Number(e.target.value) || 0 })} />
                          </td>
                          <td>
                            <button type="button" disabled={channels.length < 2} onClick={() => setChannels((cs) => cs.filter((_, j) => j !== i))} className="px-1.5 py-1 rounded border border-slate-200 dark:border-slate-700 disabled:opacity-30">
                              <Trash2 className="w-3 h-3" />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <button
                    type="button"
                    onClick={() => setChannels((cs) => [...cs, { attr: '', name: `rs422.p${cs.length}`, protocol: 'rs422', interface: cs.length }])}
                    className="mt-1.5 px-2 py-1 rounded border border-slate-200 dark:border-slate-700 flex items-center gap-1 text-slate-600 dark:text-slate-300"
                  >
                    <Plus className="w-3 h-3" />
                    {t('Kanal ekle')}
                  </button>
                </div>
              </div>
            )}
            {step === 2 && header && (
              <div className="space-y-2">
                <div className="text-slate-500">{t("Hazır şablon örnek projenin header'ı. Değiştirin ya da alanları silip sıfırdan oluşturun; sonra Bench → Header'dan da düzenlenir.")}</div>
                <HeaderTable
                  value={{ ...header, channel: channelNames.includes(header.channel) ? header.channel : channelNames[0] }}
                  onChange={setHeader}
                  types={['c_uint8', 'c_uint16', 'c_uint32', 'c_uint64', 'c_int8', 'c_int16', 'c_int32', 'c_int64', 'c_float', 'c_double', 'c_char', 'Length16', 'Counter8', 'CRC16']}
                  channels={channelNames}
                />
              </div>
            )}
            {step === 3 && (
              <div className="space-y-2">
                <label className="block space-y-1">
                  <div className="text-slate-500">{t('Cihazın variant\'ları (virgülle, ör. A, B; boş: variant yok)')}</div>
                  <input className={input} value={variants} placeholder="A, B" onChange={(e) => setVariants(e.target.value)} />
                </label>
                <label className="flex items-center gap-2">
                  <input type="checkbox" checked={example} onChange={(e) => setExample(e.target.checked)} />
                  {t('Örnek mesaj ve örnek test ekle (lib/icd, test_cases/test_example.py)')}
                </label>
                <label className="flex items-center gap-2">
                  <input type="checkbox" checked={git} onChange={(e) => setGit(e.target.checked)} />
                  git init
                </label>
                <div className="p-2 rounded bg-slate-50 dark:bg-[#0B0F17] font-mono text-[11px] text-slate-500 whitespace-pre">
                  {`${folder}
  pyproject.toml   [tool.asl] + pytest (pythonpath = ["."])
  asl-ui.bat · asl-ui.sh · .vscode/tasks.json
  lib/project/     settings, types, channels, header, conditions, rules, fixtures${variantList.length ? ', variants' : ''}
  lib/icd/         ${variantList.length ? `signals.py, ${variantList.map((v) => `variant_${v.toLowerCase()}/`).join(' ')}` : 'messages.py, instances.py'}
  lib/helpers/
  stations/        ${variantList.length ? variantList.map((v) => `sim_${v.toLowerCase()}.toml`).join(', ') : 'sim.toml'}
  test_cases/      conftest.py${example ? ', test_example.py' : ''}
  logs/`}
                </div>
                <div className="text-slate-500">{t('.venv kurulmaz: asl-ui.bat projenin yanındaki venv\'i bulur. Oluşturulunca testler toplanır ve arayüz yeni projeye geçer.')}</div>
              </div>
            )}
            <div className="flex justify-between">
              <button type="button" className={btn} disabled={step === 0 || busy} onClick={() => setStep((s) => s - 1)}>
                {t('Geri')}
              </button>
              {step < 3 ? (
                <button type="button" className={primary} disabled={!folder || (step === 1 && !channels.every((c) => c.name.trim()))} onClick={() => setStep((s) => s + 1)}>
                  {t('İleri')}
                </button>
              ) : (
                <button type="button" className={primary} disabled={busy || locked} onClick={create}>
                  {busy ? t('Oluşturuluyor…') : t('Oluştur ve aç')}
                </button>
              )}
            </div>
          </>
        )}
        {mode === 'new' && done && (
          <div className="space-y-2">
            <div className="p-2 rounded border border-emerald-500/40 bg-emerald-500/10 text-emerald-600 dark:text-emerald-300">
              {tt('Proje oluşturuldu: {p} ({n} dosya). Toplanan test: {t}.', { p: done.root, n: done.files.length, t: done.check?.tests ?? 0 })}
            </div>
            {done.check?.error && <pre className="p-2 rounded bg-slate-50 dark:bg-[#0B0F17] font-mono text-[11px] text-rose-500 whitespace-pre-wrap">{done.check.error}</pre>}
            <button type="button" className={primary} onClick={() => window.location.reload()}>
              {t('Projeye geç')}
            </button>
          </div>
        )}

        {/* ------------------------------------------------------------ aç */}
        {mode === 'open' && (
          <div className="space-y-3">
            {recent.length > 0 && !inspect && (
              <div>
                <div className="font-semibold text-slate-800 dark:text-slate-200 mb-1">{t('Son projeler')}</div>
                {recent.map((r) => (
                  <button key={r.root} type="button" disabled={!r.exists || locked || busy} onClick={() => openProject(r.root)} className="w-full px-2 py-1 text-left flex items-center gap-2 rounded hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40">
                    <FolderOpen className="w-3.5 h-3.5 text-sky-500" />
                    <span className="font-semibold">{r.name}</span>
                    <span className="font-mono text-[11px] text-slate-500">{r.root}</span>
                  </button>
                ))}
              </div>
            )}
            {!inspect && (
              <>
                <FolderPicker value={folder} onChange={setFolder} />
                <div className="flex justify-end">
                  <button type="button" className={primary} disabled={busy || !folder} onClick={() => doInspect(folder)}>
                    {t('Bu klasörü aç')}
                  </button>
                </div>
              </>
            )}
            {inspect && inspect.ready && (
              <div className="space-y-2">
                <div className="font-mono text-[11px] text-slate-500">{inspect.root}</div>
                <div>{t('[tool.asl] bulundu: proje doğrudan açılır.')}</div>
                <div className="flex justify-between">
                  <button type="button" className={btn} onClick={() => setInspect(null)}>
                    {t('Geri')}
                  </button>
                  <button type="button" className={primary} disabled={busy || locked} onClick={() => openProject(inspect.root)}>
                    {t('Aç')}
                  </button>
                </div>
              </div>
            )}
            {inspect && !inspect.ready && (
              <div className="space-y-2">
                <div className="font-mono text-[11px] text-slate-500">{inspect.root}</div>
                <div className="text-slate-500">
                  {inspect.pyproject
                    ? t("pyproject.toml'da [tool.asl] yok. Arayüzün projeyi bulması için dosyaları bağlayın; yalnızca [tool.asl] bölümü yazılır, klasör yapınız değişmez.")
                    : t('Bu klasörde pyproject.toml yok: bağlayınca yalnızca [tool.asl] içeren bir pyproject.toml oluşturulur.')}
                </div>
                {(
                  [
                    ['channels', t('Kanallar (ChannelSet)'), inspect.candidates.channels],
                    ['projects', t('Header sınıfı (ProjectBase)'), inspect.candidates.projects],
                    ['messages', t('Mesaj modülleri (virgülle)'), inspect.candidates.messages],
                    ['rules', t('Ortak kurallar (her test, isteğe bağlı)'), inspect.candidates.rules || []],
                    ['variants', t("Variant tablosu (isteğe bağlı)"), inspect.candidates.variants || []],
                    ['stations', t('İstasyon klasörü'), inspect.candidates.folders],
                    ['logs', t('Koşu klasörü'), []],
                  ] as [string, string, string[]][]
                ).map(([k, label, options]) => (
                  <label key={k} className="flex items-center gap-2">
                    <span className="w-48 shrink-0 text-slate-500">{label}</span>
                    <input className={input} list={`asl-link-${k}`} value={link[k] ?? ''} onChange={(e) => setLink((l) => ({ ...l, [k]: e.target.value }))} />
                    <datalist id={`asl-link-${k}`}>
                      {options.map((o) => (
                        <option key={o} value={o} />
                      ))}
                    </datalist>
                  </label>
                ))}
                <div className="flex justify-between">
                  <button type="button" className={btn} onClick={() => setInspect(null)}>
                    {t('Geri')}
                  </button>
                  <button
                    type="button"
                    className={primary}
                    disabled={busy || locked || !link.channels || !link.projects}
                    onClick={async () => {
                      const settings = {
                        ...link,
                        projects: [link.projects],
                        messages: (link.messages || '').split(',').map((x) => x.trim()).filter(Boolean),
                      };
                      const r = await call(() => L.api('project/link', { root: inspect.root, settings }));
                      if (r) reload();
                    }}
                  >
                    {t('Bağla ve aç')}
                  </button>
                </div>
              </div>
            )}
          </div>
        )}

        {/* ------------------------------------------------------------ farklı kaydet */}
        {mode === 'saveas' && !done && (
          <div className="space-y-2">
            <div className="text-slate-500">{t('Projenin kopyası boş ya da olmayan bir klasöre yazılır. Kopyalanmaz: logs/, stations/local.toml, .venv, önbellekler, yedekler, .git.')}</div>
            <FolderPicker value={folder} onChange={setFolder} allowNew />
            <label className="flex items-center gap-2">
              <span className="w-48 shrink-0 text-slate-500">{t('Yeni ad (isteğe bağlı)')}</span>
              <input className={input} value={name} onChange={(e) => setName(e.target.value)} />
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={skeleton} onChange={(e) => setSkeleton(e.target.checked)} />
              {t('Yalnızca iskelet (testler kopyalanmaz, conftest kalır)')}
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={openAfter} disabled={locked} onChange={(e) => setOpenAfter(e.target.checked)} />
              {t('Kopyayı aç')}
            </label>
            <div className="flex justify-end">
              <button
                type="button"
                className={primary}
                disabled={busy || !folder}
                onClick={async () => {
                  const r = await call(() => L.api<any>('project/save_as', { root: folder, skeleton, name, open: openAfter && !locked }));
                  if (r) {
                    setDone(r);
                    if (r.project) reload();
                  }
                }}
              >
                {busy ? t('Kopyalanıyor…') : t('Kaydet')}
              </button>
            </div>
          </div>
        )}
        {mode === 'saveas' && done && (
          <div className="p-2 rounded border border-emerald-500/40 bg-emerald-500/10 text-emerald-600 dark:text-emerald-300">
            {tt('Kopyalandı: {p} ({n} dosya).', { p: done.root, n: done.files.length })}
          </div>
        )}
      </div>
    </div>
  );
};
