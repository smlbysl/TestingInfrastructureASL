import React, { useState } from 'react';
import { Plus, X } from 'lucide-react';
import * as L from '../live';
import { fill, useT } from '../i18n';

export interface NewAdapterResult {
  file: string;
  module: string;
  class: string;
  spec: string;
  via: string;
}

const input =
  'w-full px-2 py-1 font-mono text-[11px] rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#131A27] text-slate-800 dark:text-slate-200';
const list = (text: string) =>
  text
    .split(/[\s,]+/)
    .map((x) => x.trim())
    .filter(Boolean);

/**
 * Yeni adaptör: header'ın yanına adapters/<ad>.py iskeleti yazılır (POST /api/adapter/new). Sonra istasyona
 * [<ad>] class = "modül:Sınıf" girer ve seçilen kanalların via'sı <ad> olur; istasyon her zamanki gibi kontrol
 * edilip kaydedilir. İskeletteki open_port / read_port / write_port (ya da send / receive) kodda doldurulur.
 */
export const NewAdapterDialog: React.FC<{
  channels: string[];
  onCreated: (result: NewAdapterResult, channels: string[]) => void;
  onClose: () => void;
}> = ({ channels, onCreated, onClose }) => {
  const t = useT();
  const [name, setName] = useState('');
  const [kind, setKind] = useState<'link' | 'raw'>('link');
  const [lineKeys, setLineKeys] = useState('port');
  const [required, setRequired] = useState('port');
  const [settings, setSettings] = useState('');
  const [description, setDescription] = useState('');
  const [chosen, setChosen] = useState<Record<string, boolean>>({});
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const valid = /^[a-z][a-z0-9_]{0,40}$/.test(name);

  const create = async () => {
    setBusy(true);
    setError('');
    try {
      const r = await L.api<NewAdapterResult>('adapter/new', {
        name,
        kind,
        line_keys: list(lineKeys),
        required: list(required),
        settings: list(settings),
        description,
      });
      onCreated(
        r,
        channels.filter((c) => chosen[c])
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-[90] bg-black/40 flex items-center justify-center p-4" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="w-full max-w-lg rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#101622] shadow-2xl text-xs">
        <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
          <div className="font-semibold text-slate-900 dark:text-white text-sm">{t('Yeni adaptör')}</div>
          <button type="button" onClick={onClose} className="p-1 text-slate-400 hover:text-slate-700 dark:hover:text-slate-200">
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="p-4 space-y-3">
          <p className="text-slate-500">
            {t('Header modülünün yanına adapters/<ad>.py iskeleti yazılır. Ad aynı zamanda via adıdır. Kodu (port açma, okuma, yazma) sonra dosyada doldurursun.')}
          </p>
          <label className="block">
            <span className="text-[10px] text-slate-400">{t('ad (via)')}</span>
            <input className={input} value={name} placeholder="can_box" onChange={(e) => setName(e.target.value.trim())} />
          </label>
          <div className="grid grid-cols-2 gap-2">
            {(
              [
                ['link', t('Kanal başına port'), t('seri / UDP gibi: open_port, read_port, write_port')],
                ['raw', t('Serbest'), t('send / receive kendin: servis, kart sürücüsü…')],
              ] as const
            ).map(([k, title, hint]) => (
              <button
                key={k}
                type="button"
                onClick={() => setKind(k)}
                className={`text-left rounded border px-2 py-1.5 ${kind === k ? 'border-sky-500 bg-sky-500/10' : 'border-slate-200 dark:border-slate-700'}`}
              >
                <div className="font-semibold text-slate-800 dark:text-slate-100">{title}</div>
                <div className="text-[10px] text-slate-400">{hint}</div>
              </button>
            ))}
          </div>
          <label className="block">
            <span className="text-[10px] text-slate-400">{t('satır ayarları (her kanal satırında; virgülle)')}</span>
            <input className={input} value={lineKeys} placeholder="port, baudrate" onChange={(e) => setLineKeys(e.target.value)} />
          </label>
          <label className="block">
            <span className="text-[10px] text-slate-400">{t('zorunlu satır ayarları')}</span>
            <input className={input} value={required} placeholder="port" onChange={(e) => setRequired(e.target.value)} />
          </label>
          <label className="block">
            <span className="text-[10px] text-slate-400">{t('adaptör ayarları ([<ad>] bölümünde; virgülle, isteğe bağlı)')}</span>
            <input className={input} value={settings} placeholder="timeout, address" onChange={(e) => setSettings(e.target.value)} />
          </label>
          <label className="block">
            <span className="text-[10px] text-slate-400">{t('açıklama')}</span>
            <input className={input} value={description} onChange={(e) => setDescription(e.target.value)} />
          </label>
          {channels.length > 0 && (
            <div>
              <div className="text-[10px] text-slate-400 mb-1">{t('Bu kanalların via\'sı yeni adaptör olsun')}</div>
              <div className="flex flex-wrap gap-x-3 gap-y-1">
                {channels.map((c) => (
                  <label key={c} className="flex items-center gap-1 font-mono text-[11px]">
                    <input type="checkbox" checked={!!chosen[c]} onChange={(e) => setChosen((x) => ({ ...x, [c]: e.target.checked }))} />
                    {c}
                  </label>
                ))}
              </div>
            </div>
          )}
          {error && <div className="rounded border border-rose-300/60 bg-rose-50 dark:bg-rose-500/10 p-2 text-rose-700 dark:text-rose-300 font-mono text-[11px]">{error}</div>}
        </div>
        <div className="px-4 py-3 border-t border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2">
          <span className="text-[10px] text-slate-400 font-mono truncate">{valid ? fill(t('{f} yazılacak'), { f: `…/adapters/${name}.py` }) : ''}</span>
          <button
            type="button"
            disabled={!valid || busy}
            onClick={create}
            className="px-3 py-1.5 rounded bg-sky-600 hover:bg-sky-500 disabled:opacity-40 text-white flex items-center gap-1"
          >
            <Plus className="w-3 h-3" /> {t('Oluştur')}
          </button>
        </div>
      </div>
    </div>
  );
};
