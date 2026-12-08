import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Bluetooth,
  Check,
  Globe,
  Headphones,
  Loader2,
  Lock,
  Moon,
  Power,
  RefreshCw,
  Speaker,
  Tv,
  X,
} from 'lucide-react';
import { ApiError, fetchAudioOutputs, selectAudioOutput } from '../api/client.js';

function OutputIcon({ kind, className }) {
  if (kind === 'hdmi') return <Tv className={className} aria-hidden="true" />;
  if (kind === 'bluetooth') return <Bluetooth className={className} aria-hidden="true" />;
  if (kind === 'headphones') return <Headphones className={className} aria-hidden="true" />;
  return <Speaker className={className} aria-hidden="true" />;
}

export function MenuDrawer({
  isOpen,
  isOffline,
  pinRequired,
  isBusy,
  isOpeningBrowser,
  onClose,
  onOpenBrowser,
  onLock,
  onRequestPower,
  onAuthError,
  onNotify,
  onHaptic,
}) {
  const [outputs, setOutputs] = useState([]);
  const [isLoadingAudio, setIsLoadingAudio] = useState(false);
  const [audioError, setAudioError] = useState(null);
  const [switchingId, setSwitchingId] = useState(null);
  const closeButtonRef = useRef(null);

  const loadAudioOutputs = useCallback(async () => {
    if (isOffline) return;
    setIsLoadingAudio(true);
    setAudioError(null);
    try {
      const list = await fetchAudioOutputs();
      setOutputs(list);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        onClose();
        onAuthError(error);
        return;
      }
      if (error instanceof ApiError && error.isNetworkError) {
        setAudioError('Sin conexión con la notebook.');
      } else if (error instanceof ApiError && error.detail === 'System command unavailable') {
        setAudioError('Falta pactl (pulseaudio-utils) en la notebook.');
      } else {
        setAudioError('No se pudieron leer las salidas de audio.');
      }
    } finally {
      setIsLoadingAudio(false);
    }
  }, [isOffline, onAuthError, onClose]);

  useEffect(() => {
    if (!isOpen) return undefined;
    closeButtonRef.current?.focus();
    loadAudioOutputs();

    function handleKeyDown(event) {
      if (event.key === 'Escape' && !isBusy && !isOpeningBrowser && switchingId === null) {
        onClose();
      }
    }

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, isBusy, isOpeningBrowser, switchingId, loadAudioOutputs, onClose]);

  async function handleSelectOutput(output) {
    if (isOffline || switchingId !== null) return;
    setSwitchingId(output.id);
    try {
      await selectAudioOutput(output.id);
      onHaptic?.();
      onNotify(`Audio: ${output.kind === 'hdmi' ? 'HDMI' : output.label}`, 'success');
      // Refresh live sinks because switching a card profile creates a new sink entry
      await loadAudioOutputs();
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        onClose();
        onAuthError(error);
        return;
      }
      onNotify(
        error instanceof ApiError && error.status === 404
          ? 'Esa salida ya no está disponible'
          : 'No se pudo cambiar la salida de audio',
        'error',
      );
      await loadAudioOutputs();
    } finally {
      setSwitchingId(null);
    }
  }

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-40 flex bg-black/70 backdrop-blur-xs"
      onClick={() => {
        if (!isBusy && !isOpeningBrowser && switchingId === null) onClose();
      }}
    >
      <aside
        role="dialog"
        aria-modal="true"
        aria-labelledby="drawer-title"
        onClick={(event) => event.stopPropagation()}
        className="flex h-full w-full max-w-[320px] flex-col border-r border-slate-800 bg-slate-950 shadow-2xl"
      >
        <div className="flex items-center justify-between border-b border-slate-800/80 px-4 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-slate-800 bg-slate-900 text-sky-400">
              <Tv className="h-4 w-4" aria-hidden="true" />
            </div>
            <div>
              <h2 id="drawer-title" className="text-sm font-semibold text-slate-100">
                Opciones
              </h2>
              <p className="text-[11px] text-slate-400">Linux TV Remote</p>
            </div>
          </div>

          <button
            ref={closeButtonRef}
            type="button"
            aria-label="Cerrar menú"
            onClick={onClose}
            className="flex h-10 w-10 touch-manipulation items-center justify-center rounded-xl border border-slate-800 bg-slate-900 text-slate-300 transition select-none hover:text-white active:scale-95"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>

        <div className="flex-1 space-y-6 overflow-y-auto px-4 py-4">
          <section aria-label="Salida de audio" className="space-y-2.5">
            <div className="flex items-center justify-between px-1">
              <h3 className="text-xs font-semibold tracking-wider text-slate-400 uppercase">
                Salida de audio
              </h3>
              <button
                type="button"
                disabled={isOffline || isLoadingAudio}
                aria-label="Actualizar salidas de audio"
                onClick={loadAudioOutputs}
                className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-medium text-sky-300 transition hover:bg-slate-900 active:scale-95 disabled:opacity-40"
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 ${isLoadingAudio ? 'animate-spin' : ''}`}
                  aria-hidden="true"
                />
                Actualizar
              </button>
            </div>

            {isLoadingAudio && outputs.length === 0 ? (
              <div className="space-y-2" aria-busy="true">
                <div className="h-14 animate-pulse rounded-2xl border border-slate-800 bg-slate-900/70" />
                <div className="h-14 animate-pulse rounded-2xl border border-slate-800 bg-slate-900/70" />
              </div>
            ) : audioError ? (
              <p className="rounded-2xl border border-slate-800 bg-slate-900/60 px-3.5 py-3 text-xs text-slate-300">
                {audioError}
              </p>
            ) : outputs.length === 0 ? (
              <p className="rounded-2xl border border-slate-800 bg-slate-900/60 px-3.5 py-3 text-xs text-slate-400">
                No se detectaron salidas de audio.
              </p>
            ) : (
              <div className="space-y-2">
                {outputs.map((output) => {
                  const isSwitching = switchingId === output.id;
                  return (
                    <button
                      key={output.id}
                      type="button"
                      disabled={isOffline || switchingId !== null}
                      aria-pressed={output.active}
                      onClick={() => handleSelectOutput(output)}
                      className={`flex min-h-14 w-full touch-manipulation items-center gap-3 rounded-2xl border px-3.5 py-2.5 text-left transition select-none active:scale-98 disabled:opacity-50 ${
                        output.active
                          ? 'border-emerald-500/45 bg-emerald-950/35 text-emerald-100'
                          : 'border-slate-800 bg-slate-900/90 text-slate-200 hover:bg-slate-900'
                      }`}
                    >
                      <div
                        className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${
                          output.active
                            ? 'bg-emerald-500/20 text-emerald-300'
                            : output.kind === 'hdmi'
                              ? 'bg-sky-500/15 text-sky-300'
                              : 'bg-slate-800 text-slate-300'
                        }`}
                      >
                        {isSwitching ? (
                          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                        ) : (
                          <OutputIcon kind={output.kind} className="h-4 w-4" />
                        )}
                      </div>

                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-1.5">
                          {output.kind === 'hdmi' && (
                            <span className="rounded bg-sky-500/20 px-1.5 py-0.5 text-[10px] font-bold tracking-wide text-sky-300 uppercase">
                              HDMI
                            </span>
                          )}
                          {output.active && (
                            <span className="text-[10px] font-semibold tracking-wide text-emerald-300 uppercase">
                              Activa
                            </span>
                          )}
                        </div>
                        <p className="truncate text-xs font-medium leading-snug text-slate-100">
                          {output.label}
                        </p>
                      </div>

                      {output.active && !isSwitching && (
                        <Check className="h-4 w-4 shrink-0 text-emerald-400" aria-hidden="true" />
                      )}
                    </button>
                  );
                })}
              </div>
            )}
          </section>

          <section aria-label="Navegador del perfil TV" className="space-y-2.5">
            <h3 className="px-1 text-xs font-semibold tracking-wider text-slate-400 uppercase">
              Navegador TV
            </h3>
            <button
              type="button"
              disabled={isOffline || isOpeningBrowser || isBusy}
              onClick={async () => {
                await onOpenBrowser();
                onClose();
              }}
              className="flex min-h-14 w-full touch-manipulation items-center gap-3 rounded-2xl border border-slate-800 bg-slate-900/90 px-3.5 py-3 text-left transition select-none hover:bg-slate-800/80 active:scale-98 disabled:opacity-45"
            >
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-slate-800 text-sky-300">
                {isOpeningBrowser ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : (
                  <Globe className="h-4 w-4" aria-hidden="true" />
                )}
              </div>
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-slate-100">Abrir navegador completo</p>
                <p className="text-[11px] leading-snug text-slate-400">
                  Iniciá sesión, instalá adblock o cambiá ajustes del perfil TV.
                </p>
              </div>
            </button>
          </section>

          {pinRequired && (
            <section aria-label="Seguridad" className="space-y-2.5">
              <h3 className="px-1 text-xs font-semibold tracking-wider text-slate-400 uppercase">
                Seguridad
              </h3>
              <button
                type="button"
                onClick={() => {
                  onClose();
                  onLock();
                }}
                className="flex min-h-12 w-full touch-manipulation items-center gap-3 rounded-2xl border border-slate-800 bg-slate-900/90 px-3.5 text-sm font-medium text-slate-200 transition select-none hover:bg-slate-800/80 active:scale-98"
              >
                <Lock className="h-4 w-4 text-slate-400" aria-hidden="true" />
                Bloquear control (borrar PIN)
              </button>
            </section>
          )}
        </div>

        <div className="border-t border-slate-800/80 p-4">
          <p className="mb-2.5 px-1 text-xs font-semibold tracking-wider text-slate-400 uppercase">
            Energía del equipo
          </p>
          <div className="grid grid-cols-2 gap-2.5">
            <button
              type="button"
              disabled={isOffline || isBusy}
              aria-label="Suspender equipo"
              onClick={() => {
                onClose();
                onRequestPower('suspend');
              }}
              className="flex min-h-12 touch-manipulation items-center justify-center gap-2 rounded-xl border border-amber-500/25 bg-amber-950/25 px-3 text-xs font-semibold text-amber-200 transition select-none hover:bg-amber-950/40 active:scale-95 disabled:opacity-40"
            >
              <Moon className="h-4 w-4" aria-hidden="true" />
              Suspender
            </button>

            <button
              type="button"
              disabled={isOffline || isBusy}
              aria-label="Apagar equipo"
              onClick={() => {
                onClose();
                onRequestPower('poweroff');
              }}
              className="flex min-h-12 touch-manipulation items-center justify-center gap-2 rounded-xl border border-rose-500/30 bg-rose-950/30 px-3 text-xs font-semibold text-rose-200 transition select-none hover:bg-rose-950/45 active:scale-95 disabled:opacity-40"
            >
              <Power className="h-4 w-4" aria-hidden="true" />
              Apagar
            </button>
          </div>
        </div>
      </aside>
    </div>
  );
}

