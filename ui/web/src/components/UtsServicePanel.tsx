import React, { useEffect, useState } from 'react';
import { Play, RefreshCw, Server, Square } from 'lucide-react';
import * as L from '../live';
import { fill, useT } from '../i18n';

interface UtsService {
  via: string;
  class: string;
  start: boolean;
  exe: string;
  exe_found: boolean;
  start_timeout: number;
  started_here: boolean;
  pid: number | null;
  since: number | null;
  ready: boolean | null;
  why: string;
}

/**
 * Bench → Servisler: istasyonun HttpCom (UTS) servisi. Başlatma şekli istasyon dosyasında ([httpcom] start):
 * otomatik (Bench açılırken servis cevap vermiyorsa adaptör exe'yi başlatır) ya da elle (adaptör yalnızca bağlanır;
 * servisi buradan ya da operatör başlatır). Başlat / Durdur yalnızca buradan başlatılan süreci yönetir.
 */
export const UtsServicePanel: React.FC<{ station: string; locked: boolean; onStationChanged?: () => void }> = ({ station, locked, onStationChanged }) => {
  const t = useT();
  const [services, setServices] = useState<UtsService[] | null>(null);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);

  const load = async () => {
    setBusy(true);
    try {
      const r = await L.api<{ services: UtsService[]; error?: string }>(`uts?station=${encodeURIComponent(station)}`);
      if (r.error) setMessage(r.error);
      setServices(r.services || []);
    } catch (e) {
      setMessage((e as Error).message);
      setServices([]);
    } finally {
      setBusy(false);
    }
  };
  useEffect(() => {
    setMessage('');
    load();
  }, [station]);

  const act = async (op: 'start' | 'stop', via: string) => {
    setBusy(true);
    setMessage(op === 'start' ? t('Başlatılıyor…') : t('Durduruluyor…'));
    try {
      const r = await L.api<{ services: UtsService[]; message: string }>(`uts/${op}`, { station, via });
      setServices(r.services);
      setMessage(r.message);
    } catch (e) {
      setMessage((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const setMode = async (via: string, start: boolean) => {
    setBusy(true);
    try {
      const file = await L.api<{ data: Record<string, any> }>(`stations/${encodeURIComponent(station)}/file`);
      const data = { ...file.data, [via]: { ...(file.data[via] || {}), start } };
      const r = await L.api<{ saved: boolean; problems: string[] }>(`stations/${encodeURIComponent(station)}/save`, { data, force: false, dry_run: false });
      if (!r.saved) setMessage(fill(t('Kaydedilmedi: {p}'), { p: r.problems.join('; ') }));
      else setMessage(start ? t('Otomatik: Bench açılırken servis cevap vermiyorsa adaptör başlatır.') : t('Elle: servisi Bench açılmadan önce buradan (ya da operatör) başlatın.'));
      onStationChanged?.();
      await load();
    } catch (e) {
      setMessage((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (services && services.length === 0 && !message) return null;
  const readyText = (s: UtsService) =>
    s.ready === true ? t('cevap veriyor') : s.ready === null ? t('bilinmiyor') : t('cevap vermiyor');
  const readyTone = (s: UtsService) => (s.ready === true ? 'text-emerald-500' : s.ready === null ? 'text-slate-400' : 'text-rose-500');

  return (
    <section className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0E131D] text-xs shrink-0">
      <div className="px-3.5 py-2 border-b border-slate-200 dark:border-slate-800 bg-slate-100/80 dark:bg-[#131A27] flex items-center gap-2">
        <Server className="w-3.5 h-3.5 text-sky-500" />
        <span className="font-semibold text-slate-800 dark:text-slate-100">{t('HttpCom (UTS) servisi')}</span>
        <span className="font-mono text-[11px] text-slate-400">{station}</span>
        <button type="button" disabled={busy} onClick={load} className="ml-auto text-slate-400 hover:text-sky-500 disabled:opacity-50" title={t('Yenile')}>
          <RefreshCw className={`w-3.5 h-3.5 ${busy ? 'animate-spin' : ''}`} />
        </button>
      </div>
      <div className="p-3 space-y-3">
        {services === null && <div className="text-slate-400">{t('Okunuyor…')}</div>}
        {(services || []).map((s) => (
          <div key={s.via} className="space-y-2">
            <div className="flex flex-wrap items-center gap-3">
              <span className="font-mono text-slate-700 dark:text-slate-200">[{s.via}]</span>
              <span className="text-slate-500">{t('Başlatma')}:</span>
              <div className="inline-flex rounded border border-slate-200 dark:border-slate-700 overflow-hidden">
                {[true, false].map((auto) => (
                  <button
                    key={String(auto)}
                    type="button"
                    disabled={busy || locked}
                    onClick={() => s.start !== auto && setMode(s.via, auto)}
                    className={`px-2.5 py-1 ${s.start === auto ? 'bg-sky-500/15 text-sky-600 dark:text-sky-300 font-semibold' : 'text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800'} disabled:opacity-60`}
                    title={auto ? 'start = true' : 'start = false'}
                  >
                    {auto ? t('otomatik') : t('elle')}
                  </button>
                ))}
              </div>
              <span className="text-slate-500">{t('Durum')}:</span>
              <span className={`font-semibold ${readyTone(s)}`} title={s.why || undefined}>
                {readyText(s)}
              </span>
              {s.started_here && (
                <span className="font-mono text-[11px] text-slate-400">{fill(t('buradan başlatıldı · pid {p}'), { p: s.pid ?? '?' })}</span>
              )}
              <div className="ml-auto flex gap-2">
                <button
                  type="button"
                  disabled={busy || locked || s.ready === true || s.started_here || !s.exe_found}
                  onClick={() => act('start', s.via)}
                  className="px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-white flex items-center gap-1 disabled:opacity-40"
                  title={s.exe_found ? s.exe : t('exe bulunamadı')}
                >
                  <Play className="w-3 h-3" />
                  {t('Başlat')}
                </button>
                <button
                  type="button"
                  disabled={busy || locked || !s.started_here}
                  onClick={() => act('stop', s.via)}
                  className="px-2.5 py-1 rounded border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 flex items-center gap-1 disabled:opacity-40"
                  title={t('Yalnızca buradan başlatılan süreci durdurur')}
                >
                  <Square className="w-3 h-3" />
                  {t('Durdur')}
                </button>
              </div>
            </div>
            <div className="font-mono text-[11px] text-slate-400 break-all">
              exe: {s.exe || '—'} {s.exe ? (s.exe_found ? '' : `(${t('yok')})`) : ''} · {s.class}
            </div>
            {s.why && <div className="text-[11px] text-slate-400">{s.why}</div>}
            <div className="text-[11px] text-slate-500 dark:text-slate-400">
              {s.start
                ? t('Otomatik: Bench açılırken servis cevap vermiyorsa adaptör exe\'yi başlatır (start_timeout bekler).')
                : t('Elle: adaptör servisi başlatmaz, yalnızca bağlanır. Bench\'i açmadan önce servisi Başlat ile ya da kendiniz başlatın; cevap vermiyorsa Bench açılmaz.')}
            </div>
          </div>
        ))}
        {locked && <div className="text-[11px] text-amber-500">{t('Koşu ya da Bench açıkken servis başlatılıp durdurulmaz.')}</div>}
        {message && <div className="text-[11px] text-slate-600 dark:text-slate-300">{message}</div>}
      </div>
    </section>
  );
};

export default UtsServicePanel;
