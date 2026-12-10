import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Bluetooth,
  Check,
  Globe,
  Headphones,
  ImagePlus,
  Loader2,
  Lock,
  Moon,
  Power,
  RefreshCw,
  Speaker,
  Trash2,
  Tv,
  X,
} from 'lucide-react';
import {
  ApiError,
  fetchAudioOutputs,
  fetchPerformanceStatus,
  fetchPowerSavingStatus,
  selectAudioOutput,
  updatePerformancePreset,
  updatePowerSaving,
} from '../api/client.js';
import { PowerBar } from './PowerBar.jsx';
import { PowerSavingModal } from './PowerSavingModal.jsx';
import {
  DEFAULT_DIM_PERCENT,
  MAX_BLUR_PX,
  MAX_DIM_PERCENT,
  MIN_DIM_PERCENT,
  WALLPAPER_PRESETS,
  compressWallpaperFile,
} from '../utils/wallpaper.js';

const PERFORMANCE_OPTIONS = [
  { id: 'auto', label: 'Auto' },
  { id: 'eco', label: 'Eco' },
  { id: 'balanced', label: 'Medio' },
  { id: 'performance', label: 'Rápido' },
];

const PRESET_DISPLAY_LABELS = {
  eco: 'Eco',
  balanced: 'Medio',
  performance: 'Rápido',
};

function formatRamLabel(totalRamMb) {
  if (typeof totalRamMb !== 'number' || !Number.isFinite(totalRamMb) || totalRamMb <= 0) {
    return null;
  }
  if (totalRamMb < 1024) {
    return `${totalRamMb} MB`;
  }
  return `${Math.round(totalRamMb / 1024)} GB`;
}

function formatPerformanceSummary(perfStatus) {
  if (!perfStatus) return null;
  const parts = [];
  if (perfStatus.configured_mode === 'auto') {
    parts.push(PRESET_DISPLAY_LABELS[perfStatus.preset] || perfStatus.preset);
  }
  const ram = formatRamLabel(perfStatus.total_ram_mb);
  if (ram) parts.push(ram);
  parts.push(`máx ${perfStatus.max_open_apps}`);
  return parts.join(' · ');
}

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
  screenAsleep,
  pendingPowerAction,
  wallpaper,
  isBusy,
  isOpeningBrowser,
  onClose,
  onWallpaperChange,
  onPerformanceUpdated,
  onOpenBrowser,
  onStandby,
  onWake,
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
  const [perfStatus, setPerfStatus] = useState(null);
  const [isLoadingPerf, setIsLoadingPerf] = useState(false);
  const [perfError, setPerfError] = useState(null);
  const [savingPerfMode, setSavingPerfMode] = useState(null);
  const [powerSaving, setPowerSaving] = useState(null);
  const [isLoadingPowerSaving, setIsLoadingPowerSaving] = useState(false);
  const [powerSavingError, setPowerSavingError] = useState(null);
  const [pendingPowerSaving, setPendingPowerSaving] = useState(null);
  const [isSavingPowerSaving, setIsSavingPowerSaving] = useState(false);
  const [isProcessingImage, setIsProcessingImage] = useState(false);
  const closeButtonRef = useRef(null);
  const fileInputRef = useRef(null);
  const wasOpenRef = useRef(false);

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

  const loadPerformanceStatus = useCallback(async () => {
    if (isOffline) return;
    setIsLoadingPerf(true);
    setPerfError(null);
    try {
      const status = await fetchPerformanceStatus();
      setPerfStatus(status);
      onPerformanceUpdated?.(status);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        onClose();
        onAuthError(error);
        return;
      }
      setPerfError('No se pudo leer el perfil de rendimiento.');
    } finally {
      setIsLoadingPerf(false);
    }
  }, [isOffline, onAuthError, onClose, onPerformanceUpdated]);

  const loadPowerSavingStatus = useCallback(async () => {
    if (isOffline) return;
    setIsLoadingPowerSaving(true);
    setPowerSavingError(null);
    try {
      const status = await fetchPowerSavingStatus();
      setPowerSaving(status);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        setPendingPowerSaving(null);
        onClose();
        onAuthError(error);
        return;
      }
      setPowerSavingError('No se pudo leer el ahorro de energía.');
    } finally {
      setIsLoadingPowerSaving(false);
    }
  }, [isOffline, onAuthError, onClose]);

  useEffect(() => {
    const justOpened = isOpen && !wasOpenRef.current;
    wasOpenRef.current = isOpen;
    if (!justOpened) {
      if (!isOpen) setPendingPowerSaving(null);
      return;
    }
    closeButtonRef.current?.focus();
    loadAudioOutputs();
    loadPerformanceStatus();
    loadPowerSavingStatus();
  }, [isOpen, loadAudioOutputs, loadPerformanceStatus, loadPowerSavingStatus]);

  useEffect(() => {
    if (!isOpen) return undefined;

    function handleKeyDown(event) {
      if (
        event.key === 'Escape' &&
        !isBusy &&
        !isOpeningBrowser &&
        switchingId === null &&
        savingPerfMode === null &&
        pendingPowerSaving === null &&
        !isSavingPowerSaving
      ) {
        onClose();
      }
    }

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [
    isOpen,
    isBusy,
    isOpeningBrowser,
    switchingId,
    savingPerfMode,
    pendingPowerSaving,
    isSavingPowerSaving,
    onClose,
  ]);

  async function handleConfirmPowerSaving() {
    if (isOffline || isSavingPowerSaving || typeof pendingPowerSaving !== 'boolean') return;
    const targetEnabled = pendingPowerSaving;
    setIsSavingPowerSaving(true);
    setPowerSavingError(null);
    try {
      const updated = await updatePowerSaving(targetEnabled);
      setPowerSaving(updated);
      setPendingPowerSaving(null);
      onHaptic?.();
      onNotify(
        targetEnabled ? 'Ahorro de energía activado' : 'Ahorro de energía desactivado',
        'success',
      );
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        setPendingPowerSaving(null);
        onClose();
        onAuthError(error);
        return;
      }
      setPendingPowerSaving(null);
      onNotify(
        error instanceof ApiError && error.status === 501
          ? 'Disponible solo en XFCE (X11)'
          : 'No se pudo cambiar el ahorro de energía',
        'error',
      );
    } finally {
      setIsSavingPowerSaving(false);
    }
  }

  async function handleSelectPerformance(option) {
    if (isOffline || savingPerfMode !== null) return;
    if (perfStatus?.configured_mode === option.id) return;
    setSavingPerfMode(option.id);
    setPerfError(null);
    try {
      const updated = await updatePerformancePreset(option.id);
      setPerfStatus(updated);
      onPerformanceUpdated?.(updated);
      onHaptic?.();
      onNotify(`Rendimiento: ${option.label}`, 'success');
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        onClose();
        onAuthError(error);
        return;
      }
      onNotify('No se pudo guardar el modo de rendimiento', 'error');
    } finally {
      setSavingPerfMode(null);
    }
  }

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

  async function handleImagePicked(event) {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file || isProcessingImage) return;

    setIsProcessingImage(true);
    try {
      const dataUrl = await compressWallpaperFile(file);
      const saved = onWallpaperChange({
        ...wallpaper,
        dataUrl,
        dim: wallpaper.dataUrl ? wallpaper.dim : DEFAULT_DIM_PERCENT,
      });
      if (!saved) {
        onNotify('Imagen demasiado grande para este navegador', 'error');
        return;
      }
      onHaptic?.();
      onNotify('Fondo actualizado', 'success');
    } catch {
      onNotify('No se pudo cargar esa imagen', 'error');
    } finally {
      setIsProcessingImage(false);
    }
  }

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-40 flex bg-black/70 backdrop-blur-xs"
      onClick={() => {
        if (
          !isBusy &&
          !isOpeningBrowser &&
          switchingId === null &&
          savingPerfMode === null &&
          pendingPowerSaving === null &&
          !isSavingPowerSaving
        ) {
          onClose();
        }
      }}
    >
      <aside
        role="dialog"
        aria-modal="true"
        aria-labelledby="drawer-title"
        onClick={(event) => event.stopPropagation()}
        className="flex h-full w-full max-w-[320px] flex-col border-r border-slate-800 bg-slate-950 shadow-2xl md:max-w-[380px]"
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

          <PowerBar
            compact
            disabled={isOffline}
            screenAsleep={screenAsleep}
            pendingAction={pendingPowerAction}
            onStandby={onStandby}
            onWake={onWake}
          />

          <section aria-label="Rendimiento" className="space-y-2.5">
            <div className="flex items-center justify-between gap-2 px-1">
              <h3 className="text-xs font-semibold tracking-wider text-slate-400 uppercase">
                Rendimiento
              </h3>
              {perfStatus && (
                <span className="truncate text-[10px] font-medium text-slate-400">
                  {formatPerformanceSummary(perfStatus)}
                </span>
              )}
            </div>

            {isLoadingPerf && !perfStatus ? (
              <div
                className="h-10 animate-pulse rounded-xl border border-slate-800 bg-slate-900/70"
                aria-busy="true"
              />
            ) : perfError && !perfStatus ? (
              <p className="rounded-2xl border border-slate-800 bg-slate-900/60 px-3.5 py-2.5 text-xs text-slate-300">
                {perfError}
              </p>
            ) : (
              <>
                <div className="grid grid-cols-4 gap-1.5">
                  {PERFORMANCE_OPTIONS.map((option) => {
                    const isSelected = perfStatus?.configured_mode === option.id;
                    const isSaving = savingPerfMode === option.id;
                    return (
                      <button
                        key={option.id}
                        type="button"
                        disabled={isOffline || savingPerfMode !== null}
                        aria-pressed={isSelected}
                        onClick={() => handleSelectPerformance(option)}
                        className={`inline-flex min-h-10 touch-manipulation items-center justify-center rounded-xl border px-1.5 text-[11px] font-semibold transition select-none active:scale-95 disabled:opacity-45 ${
                          isSelected
                            ? 'border-sky-400/70 bg-slate-800 text-white'
                            : 'border-slate-800 bg-slate-900/80 text-slate-400 hover:text-slate-200'
                        }`}
                      >
                        {isSaving ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                        ) : (
                          option.label
                        )}
                      </button>
                    );
                  })}
                </div>
                {perfStatus && (
                  <p className="px-1 text-[11px] leading-snug text-slate-400">
                    {perfStatus.max_open_apps > 1 && !perfStatus.persistent_windows
                      ? 'Cambio instantáneo disponible en X11.'
                      : perfStatus.max_open_apps === 1
                        ? 'Ahorro de memoria: mantiene 1 plataforma abierta por vez.'
                        : `Mantiene hasta ${perfStatus.max_open_apps} plataformas listas en RAM.`}
                  </p>
                )}
              </>
            )}
          </section>

          <section aria-label="Ahorro de energía" className="space-y-2.5">
            <div className="flex items-center justify-between gap-2 px-1">
              <h3 className="text-xs font-semibold tracking-wider text-slate-400 uppercase">
                Ahorro de energía
              </h3>
              {powerSaving && (
                <span
                  className={`text-[10px] font-semibold ${
                    !powerSaving.supported
                      ? 'text-slate-500'
                      : powerSaving.enabled
                        ? 'text-emerald-300'
                        : 'text-sky-300'
                  }`}
                >
                  {!powerSaving.supported
                    ? 'Solo XFCE'
                    : powerSaving.enabled
                      ? 'Activado'
                      : 'Desactivado'}
                </span>
              )}
            </div>

            {isLoadingPowerSaving && !powerSaving ? (
              <div
                className="h-11 animate-pulse rounded-xl border border-slate-800 bg-slate-900/70"
                aria-busy="true"
              />
            ) : powerSavingError && !powerSaving ? (
              <p className="rounded-2xl border border-slate-800 bg-slate-900/60 px-3.5 py-2.5 text-xs text-slate-300">
                {powerSavingError}
              </p>
            ) : powerSaving && !powerSaving.supported ? (
              <p className="rounded-2xl border border-slate-800 bg-slate-900/60 px-3.5 py-2.5 text-xs text-slate-400">
                Disponible solo en Linux con XFCE (X11).
              </p>
            ) : (
              <>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    disabled={isOffline || isSavingPowerSaving || !powerSaving || powerSaving.enabled === true}
                    aria-pressed={powerSaving?.enabled === true}
                    onClick={() => setPendingPowerSaving(true)}
                    className={`flex min-h-11 touch-manipulation items-center justify-center rounded-xl border px-3 text-xs font-semibold transition select-none active:scale-95 ${
                      powerSaving?.enabled === true
                        ? 'border-emerald-400/60 bg-emerald-950/40 text-emerald-100 disabled:opacity-100'
                        : 'border-slate-800 bg-slate-900/80 text-slate-300 hover:text-white disabled:opacity-45'
                    }`}
                  >
                    Activar ahorro
                  </button>
                  <button
                    type="button"
                    disabled={isOffline || isSavingPowerSaving || !powerSaving || powerSaving.enabled === false}
                    aria-pressed={powerSaving?.enabled === false}
                    onClick={() => setPendingPowerSaving(false)}
                    className={`flex min-h-11 touch-manipulation items-center justify-center rounded-xl border px-3 text-xs font-semibold transition select-none active:scale-95 ${
                      powerSaving?.enabled === false
                        ? 'border-sky-400/70 bg-slate-800 text-white disabled:opacity-100'
                        : 'border-slate-800 bg-slate-900/80 text-slate-300 hover:text-white disabled:opacity-45'
                    }`}
                  >
                    Desactivar ahorro
                  </button>
                </div>
                {powerSaving?.supported && (
                  <p className="px-1 text-[11px] leading-snug text-slate-400">
                    {powerSaving.enabled
                      ? 'Apagado por inactividad y bloqueo con contraseña activos.'
                      : 'Modo TV: sin cortes automáticos ni bloqueo tras Reposo TV.'}
                  </p>
                )}
              </>
            )}
          </section>

          <section aria-label="Fondo del control" className="space-y-2.5">
            <div className="flex items-center justify-between px-1">
              <h3 className="text-xs font-semibold tracking-wider text-slate-400 uppercase">
                Fondo del control
              </h3>
              <span className="text-[10px] text-slate-500">Solo este celular</span>
            </div>

            <div className="grid grid-cols-4 gap-2">
              {WALLPAPER_PRESETS.map((preset) => {
                const isSelected = !wallpaper.dataUrl && wallpaper.presetId === preset.id;
                return (
                  <button
                    key={preset.id}
                    type="button"
                    aria-pressed={isSelected}
                    onClick={() => {
                      onWallpaperChange({ ...wallpaper, presetId: preset.id, dataUrl: null });
                      onHaptic?.();
                    }}
                    className={`flex flex-col items-center gap-1 rounded-xl border p-1.5 transition select-none active:scale-95 ${
                      isSelected
                        ? 'border-sky-400/70 bg-slate-800 text-white'
                        : 'border-slate-800 bg-slate-900/80 text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    <span
                      aria-hidden="true"
                      style={{ background: preset.swatch }}
                      className="h-6 w-full rounded-lg border border-white/10"
                    />
                    <span className="text-[10px] font-semibold">{preset.label}</span>
                  </button>
                );
              })}
            </div>

            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              onChange={handleImagePicked}
              className="hidden"
            />

            <div className="flex gap-2">
              <button
                type="button"
                disabled={isProcessingImage}
                onClick={() => fileInputRef.current?.click()}
                className="flex min-h-11 flex-1 touch-manipulation items-center justify-center gap-2 rounded-xl border border-slate-700/80 bg-slate-900 px-3 text-xs font-semibold text-slate-100 transition select-none hover:bg-slate-800 active:scale-95 disabled:opacity-50"
              >
                {isProcessingImage ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : (
                  <ImagePlus className="h-4 w-4 text-sky-300" aria-hidden="true" />
                )}
                {wallpaper.dataUrl ? 'Cambiar foto' : 'Elegir foto'}
              </button>

              {wallpaper.dataUrl && (
                <button
                  type="button"
                  aria-label="Quitar foto de fondo"
                  onClick={() => {
                    onWallpaperChange({ ...wallpaper, dataUrl: null, blur: 0 });
                    onHaptic?.();
                    onNotify('Fondo restaurado', 'success');
                  }}
                  className="flex min-h-11 touch-manipulation items-center justify-center gap-1.5 rounded-xl border border-slate-800 bg-slate-900 px-3 text-xs font-semibold text-rose-300 transition select-none hover:bg-rose-950/40 active:scale-95"
                >
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                  Quitar
                </button>
              )}
            </div>

            {wallpaper.dataUrl && (
              <div className="space-y-2.5 rounded-2xl border border-slate-800 bg-slate-900/70 p-3">
                <div className="relative h-14 overflow-hidden rounded-xl border border-slate-700/70">
                  <img
                    src={wallpaper.dataUrl}
                    alt=""
                    aria-hidden="true"
                    style={{
                      filter: wallpaper.blur > 0 ? `blur(${wallpaper.blur}px)` : undefined,
                      transform: wallpaper.blur > 0 ? 'scale(1.12)' : undefined,
                    }}
                    className="h-full w-full object-cover"
                  />
                  <div
                    aria-hidden="true"
                    style={{ backgroundColor: `rgba(2, 6, 23, ${wallpaper.dim / 100})` }}
                    className="absolute inset-0 flex items-center justify-center"
                  >
                    <span className="text-[11px] font-semibold text-slate-100">Vista previa</span>
                  </div>
                </div>

                <label className="block space-y-1">
                  <div className="flex justify-between text-[11px] text-slate-300">
                    <span>Oscuridad</span>
                    <span className="font-mono text-slate-400">{wallpaper.dim}%</span>
                  </div>
                  <input
                    type="range"
                    min={MIN_DIM_PERCENT}
                    max={MAX_DIM_PERCENT}
                    value={wallpaper.dim}
                    onChange={(event) =>
                      onWallpaperChange({ ...wallpaper, dim: Number(event.target.value) })
                    }
                    className="h-1.5 w-full cursor-pointer accent-sky-400"
                  />
                </label>

                <label className="block space-y-1">
                  <div className="flex justify-between text-[11px] text-slate-300">
                    <span>Desenfoque</span>
                    <span className="font-mono text-slate-400">{wallpaper.blur} px</span>
                  </div>
                  <input
                    type="range"
                    min={0}
                    max={MAX_BLUR_PX}
                    value={wallpaper.blur}
                    onChange={(event) =>
                      onWallpaperChange({ ...wallpaper, blur: Number(event.target.value) })
                    }
                    className="h-1.5 w-full cursor-pointer accent-sky-400"
                  />
                </label>
              </div>
            )}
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

      <PowerSavingModal
        targetEnabled={pendingPowerSaving}
        hasBackup={Boolean(powerSaving?.has_backup)}
        pinRequired={pinRequired}
        isSaving={isSavingPowerSaving}
        onCancel={() => setPendingPowerSaving(null)}
        onConfirm={handleConfirmPowerSaving}
      />
    </div>
  );
}

