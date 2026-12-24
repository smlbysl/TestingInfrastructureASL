import React, { useEffect, useMemo, useState } from 'react';
import { AlertTriangle, Copy, FileCode, Filter, Plus, RefreshCw, Search, Send } from 'lucide-react';
import * as L from '../live';
import { fill, useT } from '../i18n';
import { copyText, MenuItem, useContextMenu } from './ContextMenu';
import { EditTarget, MessageEditor } from './MessageEditor';

/** GET /api/messages (asl_testing.ui.messages_probe). */
export interface ServerMessages {
  classes: {
    name: string;
    module: string;
    family: string;
    size: number | null;
    doc: string;
    file: string;
    line: number;
    variable: boolean;
    fields: { name: string; type: string; own: boolean; offset: number | null; size: number | null }[];
  }[];
  objects: { name: string; module: string; cls: string; channel: string; direction: string; signature: string; period: number | null }[];
  module_errors: Record<string, string>;
  searched: string[];
  imported: string[];
  missing: string[];
  error?: string;
}

type Pick = { kind: 'class'; name: string } | { kind: 'object'; module: string; name: string } | null;

const row = 'w-full text-left px-2 py-1 rounded flex items-center gap-2 font-mono text-[11px]';
const btn =
  'px-2 py-1 rounded border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:text-sky-500 disabled:opacity-40 flex items-center gap-1 text-xs';

/**
 * Mesajlar: projenin mesaj sınıfları (alanlar, ofsetler) ve modüllerin kurduğu mesaj nesneleri; Bench açık olmasa da.
 * [tool.asl] messages bir modüle ulaşmıyorsa uyarır ve satırı pyproject.toml'a ekler. Satırlarda sağ tık menüsü.
 */
export const MessagesPanel: React.FC<{
  locked: boolean;
  benchOpen: boolean;
  projectRoot: string;
  onFilterTrace: (text: string) => void;
  onCreateInBench: (cls: string) => void;
  onSettingsChanged: () => void;
  notify: (text: string) => void;
  /** Trace → sağ tık → Mesajlar panelinde göster (n her istekte artar). */
  focus?: { name: string; n: number } | null;
}> = ({ focus, locked, benchOpen, projectRoot, onFilterTrace, onCreateInBench, onSettingsChanged, notify }) => {
  const t = useT();
  const tt = (s: string, v: Record<string, string | number>) => fill(t(s), v);
  const [data, setData] = useState<ServerMessages | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [query, setQuery] = useState('');
  const [pick, setPick] = useState<Pick>(null);
  const [chosen, setChosen] = useState<Record<string, boolean>>({});
  const [menu, openMenu] = useContextMenu();
  const [editing, setEditing] = useState<EditTarget | null>(null);

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const d = await L.api<ServerMessages>('messages');
      setData(d);
      setChosen(Object.fromEntries((d.missing || []).map((m) => [m, true])));
      if (d.error) setError(d.error);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => {
    load();
  }, []);
  useEffect(() => {
    if (focus) setPick({ kind: 'class', name: focus.name });
  }, [focus?.n]);

  const addSetting = async (modules: string[]) => {
    try {
      const r = await L.api<{ messages: string[]; added: string[] }>('messages/add', { modules });
      notify(tt('[tool.asl] messages: {m} eklendi', { m: r.added.join(', ') || '—' }));
      onSettingsChanged();
      await load();
    } catch (e) {
      notify((e as Error).message);
    }
  };

  const q = query.trim().toLowerCase();
  const classes = useMemo(
    () =>
      (data?.classes || []).filter(
        (c) => !q || c.name.toLowerCase().includes(q) || c.module.toLowerCase().includes(q) || c.fields.some((f) => f.name.toLowerCase().includes(q))
      ),
    [data, q]
  );
  const objects = useMemo(
    () => (data?.objects || []).filter((o) => !q || o.name.toLowerCase().includes(q) || o.cls.toLowerCase().includes(q) || o.channel.toLowerCase().includes(q)),
    [data, q]
  );
  const byModule = useMemo(() => {
    const m = new Map<string, typeof classes>();
    classes.forEach((c) => m.set(c.module, [...(m.get(c.module) || []), c]));
    return Array.from(m.entries());
  }, [classes]);

  const vscode = (file: string, line = 0) => {
    if (!projectRoot || !file) return;
    window.open(`vscode://file/${projectRoot.replace(/\\/g, '/')}/${file}${line ? `:${line}` : ''}`, '_blank');
  };
  const moduleFile = (module: string) => module.replace(/\./g, '/') + '.py';

  const newMessage = () =>
    setEditing({
      mode: 'add',
      files: Array.from(new Set((data?.classes || []).map((c) => c.file).filter(Boolean))),
      families: Array.from(new Set((data?.classes || []).map((c) => c.family).filter(Boolean))),
      objectFiles: Array.from(new Set((data?.objects || []).map((o) => moduleFile(o.module)))),
    });
  const editClass = (c: ServerMessages['classes'][number]) => c.file && setEditing({ mode: 'edit', file: c.file, cls: c.name });

  const classMenu = (c: ServerMessages['classes'][number]): MenuItem[] => [
    { label: t('Düzenle'), disabled: !c.file, onClick: () => editClass(c) },
    { label: t('Ayrıntıyı göster'), onClick: () => setPick({ kind: 'class', name: c.name }) },
    { label: t("VS Code'da aç"), icon: <FileCode className="w-3 h-3" />, disabled: !c.file, onClick: () => vscode(c.file, c.line) },
    'sep',
    { label: t("Trace'te bu mesajı süz"), icon: <Filter className="w-3 h-3" />, onClick: () => onFilterTrace(c.name) },
    {
      label: t("Etkileşimli Bench'te gönderim satırı ekle"),
      icon: <Send className="w-3 h-3" />,
      disabled: !benchOpen,
      hint: benchOpen ? undefined : t('Önce Bench açılmalı'),
      onClick: () => onCreateInBench(c.name),
    },
    'sep',
    { label: t('Sınıf adını kopyala'), icon: <Copy className="w-3 h-3" />, onClick: () => copyText(c.name) },
    { label: t('import satırını kopyala'), onClick: () => copyText(`from ${c.module} import ${c.name}`) },
  ];
  const objectMenu = (o: ServerMessages['objects'][number]): MenuItem[] => [
    { label: t('Ayrıntıyı göster'), onClick: () => setPick({ kind: 'object', module: o.module, name: o.name }) },
    { label: t("VS Code'da aç"), icon: <FileCode className="w-3 h-3" />, onClick: () => vscode(moduleFile(o.module)) },
    'sep',
    { label: t("Trace'te bu mesajı süz"), icon: <Filter className="w-3 h-3" />, onClick: () => onFilterTrace(o.cls) },
    { label: t('Sınıfına git'), onClick: () => setPick({ kind: 'class', name: o.cls }) },
    'sep',
    { label: t('Nesne adını kopyala'), icon: <Copy className="w-3 h-3" />, onClick: () => copyText(o.name) },
    { label: t('import satırını kopyala'), onClick: () => copyText(`from ${o.module} import ${o.name}`) },
  ];

  const cls = pick?.kind === 'class' ? data?.classes.find((c) => c.name === pick.name) : undefined;
  const obj = pick?.kind === 'object' ? data?.objects.find((o) => o.module === pick.module && o.name === pick.name) : undefined;
  const shown = cls ?? (obj ? data?.classes.find((c) => c.name === obj.cls) : undefined);
  const missing = data?.missing || [];
  const errors = Object.entries(data?.module_errors || {});

  return (
    <div className="flex-1 min-h-0 flex flex-col p-4 gap-3 overflow-hidden">
      {menu}
      {editing && (
        <MessageEditor
          target={editing}
          locked={locked}
          onClose={() => setEditing(null)}
          onWritten={(text) => {
            notify(text);
            setEditing(null);
            load();
          }}
        />
      )}
      <div className="flex items-center gap-2 text-xs">
        <div className="relative flex-1 max-w-sm">
          <Search className="w-3.5 h-3.5 absolute left-2 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            className="w-full pl-7 pr-2 py-1.5 rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] text-slate-800 dark:text-slate-200"
            placeholder={t('Sınıf, alan, nesne ya da kanal ara…')}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <span className="text-slate-400">
          {tt('{c} sınıf · {o} nesne', { c: data?.classes.length ?? 0, o: data?.objects.length ?? 0 })}
        </span>
        <button type="button" className={btn} onClick={newMessage} disabled={!data?.classes.length}>
          <Plus className="w-3 h-3" /> {t('Yeni mesaj')}
        </button>
        <button type="button" className={btn} onClick={load} disabled={loading}>
          <RefreshCw className={`w-3 h-3 ${loading ? 'animate-spin' : ''}`} /> {t('Yenile')}
        </button>
      </div>

      {missing.length > 0 && (
        <div className="rounded-lg border border-amber-300/60 bg-amber-50 dark:bg-amber-500/10 p-3 text-xs space-y-2">
          <div className="flex items-start gap-2 text-amber-800 dark:text-amber-300">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
            <div>
              <div className="font-semibold">{t('Bazı mesaj modülleri okunmuyor')}</div>
              <div>
                {t('Bu modüllerde mesaj sınıfı ya da nesnesi var ama pyproject.toml [tool.asl] messages onlara ulaşmıyor. Arayüz yalnızca header modülünün yanındakileri ve messages satırındakileri okur.')}
              </div>
            </div>
          </div>
          <div className="pl-6 space-y-1">
            {missing.map((m) => (
              <label key={m} className="flex items-center gap-2 font-mono text-[11px] text-slate-700 dark:text-slate-200">
                <input type="checkbox" checked={!!chosen[m]} onChange={(e) => setChosen((c) => ({ ...c, [m]: e.target.checked }))} />
                {m}
              </label>
            ))}
          </div>
          <div className="pl-6 flex items-center gap-2">
            <button
              type="button"
              className="px-2.5 py-1 rounded bg-amber-600 hover:bg-amber-500 disabled:opacity-40 text-white flex items-center gap-1"
              disabled={locked || !missing.some((m) => chosen[m])}
              title={locked ? t('Koşu ya da Bench sürerken pyproject.toml kilitli') : undefined}
              onClick={() => addSetting(missing.filter((m) => chosen[m]))}
            >
              <Plus className="w-3 h-3" /> {t("pyproject.toml'a ekle")}
            </button>
            <code className="text-[10px] text-slate-500 truncate">
              messages = {JSON.stringify([...(data?.searched || []).filter((s) => !s.endsWith('.*')), ...missing.filter((m) => chosen[m])])}
            </code>
          </div>
        </div>
      )}

      {!loading && data && !data.classes.length && !missing.length && (
        <div className="rounded-lg border border-slate-200 dark:border-slate-700 p-3 text-xs text-slate-600 dark:text-slate-300">
          <div className="font-semibold mb-1">{t('Hiç mesaj sınıfı bulunamadı')}</div>
          <div>
            {tt('Aranan yerler: {s}. Mesajlarınız başka bir paketteyse pyproject.toml [tool.asl] içine messages = ["paket.modül"] yazın.', {
              s: (data.searched || []).join(', ') || '—',
            })}
          </div>
        </div>
      )}

      {(error || errors.length > 0) && (
        <div className="rounded-lg border border-rose-300/60 bg-rose-50 dark:bg-rose-500/10 p-3 text-[11px] font-mono text-rose-700 dark:text-rose-300 space-y-1 max-h-32 overflow-auto">
          {error && <div>{error}</div>}
          {errors.map(([m, e]) => (
            <div key={m}>
              {m}: {e}
            </div>
          ))}
        </div>
      )}

      <div className="flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-[320px_1fr] gap-3">
        <div className="min-h-0 overflow-auto rounded-lg border border-slate-200 dark:border-slate-700 p-2 space-y-3">
          <div>
            <div className="px-2 pb-1 text-[10px] uppercase tracking-wide text-slate-400">{t('Sınıflar')}</div>
            {byModule.map(([module, list]) => (
              <div key={module} className="mb-2">
                <div className="px-2 py-0.5 font-mono text-[10px] text-slate-400 truncate" title={module}>
                  {module}
                </div>
                {list.map((c) => (
                  <button
                    key={c.name}
                    type="button"
                    className={`${row} ${cls?.name === c.name ? 'bg-sky-500/10 text-sky-600 dark:text-sky-400' : 'text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800'}`}
                    onClick={() => setPick({ kind: 'class', name: c.name })}
                    onContextMenu={(e) => openMenu(e, classMenu(c), c.name)}
                    title={c.doc || undefined}
                  >
                    <span className="truncate flex-1">{c.name}</span>
                    <span className="text-[10px] text-slate-400">{c.family}</span>
                    <span className="text-[10px] text-slate-400 w-10 text-right">{c.size != null ? `${c.size} B` : ''}</span>
                  </button>
                ))}
              </div>
            ))}
            {!classes.length && <div className="px-2 text-[11px] text-slate-400">{loading ? t('Okunuyor…') : '—'}</div>}
          </div>
          <div>
            <div className="px-2 pb-1 text-[10px] uppercase tracking-wide text-slate-400">{t('Nesneler (modüllerin kurduğu)')}</div>
            {objects.map((o) => (
              <button
                key={`${o.module}:${o.name}`}
                type="button"
                className={`${row} ${obj?.name === o.name && obj?.module === o.module ? 'bg-sky-500/10 text-sky-600 dark:text-sky-400' : 'text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800'}`}
                onClick={() => setPick({ kind: 'object', module: o.module, name: o.name })}
                onContextMenu={(e) => openMenu(e, objectMenu(o), `${o.module}.${o.name}`)}
                title={o.module}
              >
                <span className="truncate flex-1">{o.name}</span>
                <span className="text-[10px] text-slate-400">{o.cls}</span>
                <span className="text-[10px] text-slate-400">{o.direction}</span>
              </button>
            ))}
            {!objects.length && (
              <div className="px-2 text-[11px] text-slate-400">
                {t('Modüllerin üst seviyesinde mesaj nesnesi yok (testlerin içinde kurulanlar burada görünmez).')}
              </div>
            )}
          </div>
        </div>

        <div className="min-h-0 overflow-auto rounded-lg border border-slate-200 dark:border-slate-700 p-3 text-xs">
          {!shown && <div className="text-slate-400">{t('Soldan bir sınıf ya da nesne seçin. Satırlarda sağ tık menüsü var.')}</div>}
          {obj && (
            <div className="mb-3 rounded border border-slate-200 dark:border-slate-700 p-2 grid grid-cols-[110px_1fr] gap-x-3 gap-y-1 font-mono text-[11px]">
              <span className="text-slate-400">{t('nesne')}</span>
              <span className="text-slate-800 dark:text-slate-100">{obj.name}</span>
              <span className="text-slate-400">{t('modül')}</span>
              <span>{obj.module}</span>
              <span className="text-slate-400">{t('kanal')}</span>
              <span>{obj.channel || '—'}</span>
              <span className="text-slate-400">{t('yön')}</span>
              <span>{obj.direction || '—'}</span>
              <span className="text-slate-400">signature</span>
              <span>{obj.signature || '—'}</span>
              <span className="text-slate-400">{t('periyot (s)')}</span>
              <span>{obj.period ?? '—'}</span>
            </div>
          )}
          {shown && (
            <>
              <div className="flex items-center gap-2 mb-1">
                <span className="font-mono font-semibold text-sm text-slate-900 dark:text-white">{shown.name}</span>
                <span className="text-slate-400">
                  {shown.family} · {shown.size != null ? `${shown.size} B` : '—'}
                  {shown.variable ? ` · ${t('değişken boy')}` : ''}
                </span>
                <div className="flex-1" />
                <button type="button" className={btn} disabled={!shown.file} onClick={() => editClass(shown)}>
                  {t('Düzenle')}
                </button>
                <button type="button" className={btn} disabled={!shown.file} onClick={() => vscode(shown.file, shown.line)}>
                  <FileCode className="w-3 h-3" /> {shown.file ? `${shown.file}:${shown.line}` : '—'}
                </button>
              </div>
              {shown.doc && <div className="mb-2 text-slate-500">{shown.doc}</div>}
              <table className="w-full font-mono text-[11px]">
                <thead>
                  <tr className="text-left text-slate-400 border-b border-slate-200 dark:border-slate-700">
                    <th className="py-1 pr-2 font-normal">{t('ofset')}</th>
                    <th className="py-1 pr-2 font-normal">{t('boy')}</th>
                    <th className="py-1 pr-2 font-normal">{t('alan')}</th>
                    <th className="py-1 font-normal">{t('tip')}</th>
                  </tr>
                </thead>
                <tbody>
                  {shown.fields.map((f) => (
                    <tr
                      key={f.name}
                      className={`border-b border-slate-100 dark:border-slate-800 ${f.own ? 'text-slate-800 dark:text-slate-100' : 'text-slate-400'}`}
                      onContextMenu={(e) =>
                        openMenu(
                          e,
                          [
                            { label: t('Alan adını kopyala'), icon: <Copy className="w-3 h-3" />, onClick: () => copyText(f.name) },
                            { label: t("Trace'te bu alanı süz"), icon: <Filter className="w-3 h-3" />, onClick: () => onFilterTrace(f.name) },
                          ],
                          `${shown.name}.${f.name}`
                        )
                      }
                    >
                      <td className="py-1 pr-2">{f.offset ?? '—'}</td>
                      <td className="py-1 pr-2">{f.size ?? '—'}</td>
                      <td className="py-1 pr-2">{f.name}</td>
                      <td className="py-1">{f.type}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div className="mt-2 text-[10px] text-slate-400">{t('Soluk satırlar header’dan gelir.')}</div>
              <div className="mt-3">
                <div className="text-[10px] uppercase tracking-wide text-slate-400 mb-1">{t('Bu sınıftan nesneler')}</div>
                {(data?.objects || [])
                  .filter((o) => o.cls === shown.name)
                  .map((o) => (
                    <button
                      key={`${o.module}:${o.name}`}
                      type="button"
                      className={`${row} text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800`}
                      onClick={() => setPick({ kind: 'object', module: o.module, name: o.name })}
                      onContextMenu={(e) => openMenu(e, objectMenu(o), `${o.module}.${o.name}`)}
                    >
                      <span className="flex-1 truncate">{o.name}</span>
                      <span className="text-[10px] text-slate-400">
                        {o.channel} · {o.direction} · {o.signature || '—'}
                      </span>
                    </button>
                  ))}
                {!(data?.objects || []).some((o) => o.cls === shown.name) && <div className="text-[11px] text-slate-400">—</div>}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
