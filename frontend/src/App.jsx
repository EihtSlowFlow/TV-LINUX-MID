import { useCallback, useEffect, useRef, useState } from 'react';
import { Menu, MousePointer2, RefreshCw, SlidersHorizontal } from 'lucide-react';
import {
  ApiError,
  adjustVolume,
  checkHealth,
  clearStoredPin,
  fetchApps,
  fetchAuthStatus,
  getStoredPin,
  launchApp,
  mediaNext,
  mediaPlayPause,
  mediaPrev,
  openFullBrowser,
  poweroffSystem,
  searchApp,
  setStoredPin,
  standbyDisplay,
  suspendSystem,
  toggleMute,
  wakeDisplay,
} from './api/client.js';
import { AppGrid } from './components/AppGrid.jsx';
import { MediaControls } from './components/MediaControls.jsx';
import { MenuDrawer } from './components/MenuDrawer.jsx';
import { PinModal } from './components/PinModal.jsx';
import { PowerConfirmModal } from './components/PowerBar.jsx';
import { SearchBar } from './components/SearchBar.jsx';
import { TouchpadPanel } from './components/TouchpadPanel.jsx';
import { getPresetBackground, loadWallpaper, saveWallpaper } from './utils/wallpaper.js';

const HEALTH_POLL_INTERVAL_MS = 30000;
const FEEDBACK_DURATION_MS = 2200;
const HAPTIC_DURATION_MS = 25;
const TABLET_MEDIA_QUERY = '(min-width: 768px)';

function useIsWideViewport() {
  const [isWide, setIsWide] = useState(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
      return false;
    }
    return window.matchMedia(TABLET_MEDIA_QUERY).matches;
  });

  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
      return undefined;
    }
    const mediaQuery = window.matchMedia(TABLET_MEDIA_QUERY);
    const handleChange = (event) => setIsWide(event.matches);
    setIsWide(mediaQuery.matches);
    mediaQuery.addEventListener('change', handleChange);
    return () => mediaQuery.removeEventListener('change', handleChange);
  }, []);

  return isWide;
}

const STATUS_META = {
  online: {
    label: 'En línea',
    dotClass: 'bg-emerald-400',
    pillClass: 'border-emerald-500/30 bg-emerald-950/40 text-emerald-200',
  },
  offline: {
    label: 'Sin conexión',
    dotClass: 'bg-rose-400',
    pillClass: 'border-rose-500/35 bg-rose-950/45 text-rose-200',
  },
  checking: {
    label: 'Conectando…',
    dotClass: 'bg-amber-400 animate-pulse',
    pillClass: 'border-slate-700 bg-slate-900 text-slate-300',
  },
};

function triggerHaptic() {
  if (typeof navigator !== 'undefined' && typeof navigator.vibrate === 'function') {
    navigator.vibrate(HAPTIC_DURATION_MS);
  }
}

function formatErrorMessage(error, fallbackMessage) {
  if (error instanceof ApiError) {
    if (error.isNetworkError) {
      return 'Sin conexión con la notebook';
    }
    if (error.status === 401) {
      return 'Se requiere PIN para continuar';
    }
    if (error.status === 429) {
      return 'Demasiados intentos de PIN. Esperá un minuto.';
    }
    if (error.status === 404) {
      return 'Plataforma no encontrada en apps.json';
    }
    if (error.detail === 'System command unavailable') {
      return 'Falta instalar un comando en la notebook';
    }
    if (error.detail === 'Server configuration error') {
      return 'Error en la configuración de apps.json';
    }
  }
  return fallbackMessage;
}

export default function App() {
  const isWideViewport = useIsWideViewport();
  const [activeTab, setActiveTab] = useState('remote');
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const [confirmPowerTarget, setConfirmPowerTarget] = useState(null);
  const [isOpeningBrowser, setIsOpeningBrowser] = useState(false);
  const [wallpaper, setWallpaper] = useState(() => loadWallpaper());
  const [connectionStatus, setConnectionStatus] = useState('checking');
  const [pinRequired, setPinRequired] = useState(false);
  const [isPinModalOpen, setIsPinModalOpen] = useState(false);
  const [pinModalError, setPinModalError] = useState(null);
  const [authRevision, setAuthRevision] = useState(0);
  const [apps, setApps] = useState([]);
  const [isLoadingApps, setIsLoadingApps] = useState(true);
  const [appsLoadError, setAppsLoadError] = useState(null);
  const [activeAppId, setActiveAppId] = useState(null);
  const [openAppIds, setOpenAppIds] = useState([]);
  const [screenAsleep, setScreenAsleep] = useState(false);
  const [launchingAppId, setLaunchingAppId] = useState(null);
  const [isSearchingApp, setIsSearchingApp] = useState(false);
  const [pendingPowerAction, setPendingPowerAction] = useState(null);
  const [feedback, setFeedback] = useState(null);

  const feedbackTimerRef = useRef(null);
  const appsCountRef = useRef(0);
  const isPinModalOpenRef = useRef(false);

  useEffect(() => {
    appsCountRef.current = apps.length;
  }, [apps.length]);

  useEffect(() => {
    isPinModalOpenRef.current = isPinModalOpen;
  }, [isPinModalOpen]);

  const showFeedback = useCallback((message, tone = 'info') => {
    if (feedbackTimerRef.current !== null) {
      window.clearTimeout(feedbackTimerRef.current);
    }
    setFeedback({ message, tone });
    feedbackTimerRef.current = window.setTimeout(() => {
      setFeedback(null);
      feedbackTimerRef.current = null;
    }, FEEDBACK_DURATION_MS);
  }, []);

  useEffect(() => {
    return () => {
      if (feedbackTimerRef.current !== null) {
        window.clearTimeout(feedbackTimerRef.current);
      }
    };
  }, []);

  const openPinPrompt = useCallback((errorText = null) => {
    setPinRequired(true);
    setPinModalError(errorText);
    setIsPinModalOpen(true);
    setIsMenuOpen(false);
    setConfirmPowerTarget(null);
  }, []);

  const handleAuthApiError = useCallback(
    (error) => {
      setConnectionStatus('online');
      if (error?.detail === 'Invalid PIN') {
        clearStoredPin();
      }
      openPinPrompt(error?.detail === 'Invalid PIN' ? 'PIN incorrecto.' : null);
    },
    [openPinPrompt],
  );

  const loadApps = useCallback(async () => {
    setIsLoadingApps(true);
    setAppsLoadError(null);
    try {
      const authStatus = await fetchAuthStatus();
      const requiresPin = Boolean(authStatus.pin_required);
      setPinRequired(requiresPin);
      setConnectionStatus('online');

      if (!requiresPin) {
        if (getStoredPin()) clearStoredPin();
        setIsPinModalOpen(false);
        setPinModalError(null);
      } else if (!getStoredPin()) {
        setPinModalError(null);
        setIsPinModalOpen(true);
        return;
      }

      const state = await fetchApps();
      setApps(state.apps);
      setActiveAppId(state.activeAppId);
      setOpenAppIds(state.openAppIds);
      setScreenAsleep(state.screenAsleep);
      setIsPinModalOpen(false);
      setPinModalError(null);
      setConnectionStatus('online');
    } catch (error) {
      if (error instanceof ApiError && error.isNetworkError) {
        setConnectionStatus('offline');
        setAppsLoadError('Notebook desconectada o servidor detenido.');
      } else if (error instanceof ApiError && error.status === 401) {
        setConnectionStatus('online');
        if (error.detail === 'Invalid PIN') {
          clearStoredPin();
        }
        openPinPrompt(error.detail === 'Invalid PIN' ? 'PIN incorrecto.' : null);
      } else if (error instanceof ApiError && error.status === 429) {
        setConnectionStatus('online');
        openPinPrompt('Demasiados intentos. Esperá un minuto.');
      } else {
        setConnectionStatus('online');
        setAppsLoadError(formatErrorMessage(error, 'No se pudo leer apps.json.'));
      }
    } finally {
      setIsLoadingApps(false);
    }
  }, [openPinPrompt]);

  const handlePinUnlocked = useCallback(
    (verifiedPin) => {
      setStoredPin(verifiedPin);
      setIsPinModalOpen(false);
      setPinModalError(null);
      setAuthRevision((prev) => prev + 1);
      triggerHaptic();
      showFeedback('Control desbloqueado', 'success');
      loadApps();
    },
    [loadApps, showFeedback],
  );

  const handleWallpaperChange = useCallback((nextConfig) => {
    const saved = saveWallpaper(nextConfig);
    if (saved) {
      setWallpaper(nextConfig);
    }
    return saved;
  }, []);

  const syncOpenApps = useCallback(async () => {
    try {
      const state = await fetchApps();
      setActiveAppId(state.activeAppId);
      setOpenAppIds(state.openAppIds);
      setScreenAsleep(state.screenAsleep);
    } catch {
      // Keep optimistic activeAppId if the follow-up sync fails transiently
    }
  }, []);

  const handleCloseMenu = useCallback(() => {
    setIsMenuOpen(false);
  }, []);

  const handlePerformanceUpdated = useCallback((status) => {
    if (Array.isArray(status?.open_app_ids)) {
      setOpenAppIds(status.open_app_ids);
    }
  }, []);

  const handleLock = useCallback(() => {
    clearStoredPin();
    setApps([]);
    setActiveAppId(null);
    setOpenAppIds([]);
    setPinModalError(null);
    setIsPinModalOpen(true);
  }, []);

  const refreshHealth = useCallback(
    async ({ showChecking = false, forceReloadApps = false } = {}) => {
      if (showChecking) {
        setConnectionStatus('checking');
      }
      try {
        await checkHealth();
        setConnectionStatus('online');
        if (forceReloadApps || (appsCountRef.current === 0 && !isPinModalOpenRef.current)) {
          await loadApps();
        }
      } catch {
        setConnectionStatus('offline');
        if (appsCountRef.current === 0) {
          setIsLoadingApps(false);
        }
      }
    },
    [loadApps],
  );

  // Conservative battery-friendly polling: only poll while the PWA is visible
  useEffect(() => {
    let intervalId = null;

    function startPolling() {
      if (intervalId === null) {
        intervalId = window.setInterval(() => {
          if (document.visibilityState === 'visible') {
            refreshHealth();
          }
        }, HEALTH_POLL_INTERVAL_MS);
      }
    }

    function stopPolling() {
      if (intervalId !== null) {
        window.clearInterval(intervalId);
        intervalId = null;
      }
    }

    function handleVisibilityChange() {
      if (document.visibilityState === 'visible') {
        refreshHealth({ forceReloadApps: true });
        startPolling();
      } else {
        stopPolling();
      }
    }

    function handleOnline() {
      refreshHealth({ showChecking: true, forceReloadApps: true });
    }

    function handleOffline() {
      setConnectionStatus('offline');
      showFeedback('Red Wi-Fi desconectada', 'error');
    }

    loadApps();
    if (document.visibilityState === 'visible') {
      startPolling();
    }

    document.addEventListener('visibilitychange', handleVisibilityChange);
    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);

    return () => {
      stopPolling();
      document.removeEventListener('visibilitychange', handleVisibilityChange);
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
    };
  }, [loadApps, refreshHealth, showFeedback]);

  const runCommand = useCallback(
    async (actionFn, { successMessage, errorMessage, onSuccess } = {}) => {
      try {
        const result = await actionFn();
        setConnectionStatus('online');
        triggerHaptic();
        onSuccess?.(result);
        const resolvedMessage =
          typeof successMessage === 'function' ? successMessage(result) : successMessage;
        if (resolvedMessage) {
          showFeedback(resolvedMessage, 'success');
        }
        return true;
      } catch (error) {
        if (error instanceof ApiError && error.isNetworkError) {
          setConnectionStatus('offline');
        } else if (error instanceof ApiError && error.status === 401) {
          setConnectionStatus('online');
          if (error.detail === 'Invalid PIN') {
            clearStoredPin();
          }
          openPinPrompt(error.detail === 'Invalid PIN' ? 'PIN incorrecto.' : null);
          return false;
        }
        showFeedback(
          formatErrorMessage(error, errorMessage || 'No se pudo ejecutar el comando'),
          'error',
        );
        return false;
      }
    },
    [openPinPrompt, showFeedback],
  );

  const handleLaunchApp = useCallback(
    async (entry, { force = false } = {}) => {
      if (launchingAppId !== null) return;
      setLaunchingAppId(entry.id);
      try {
        await runCommand(() => launchApp(entry.id, { force }), {
          successMessage: (result) => {
            if (result?.status === 'focused') return `Enfocando ${entry.name}`;
            if (result?.status === 'already_running') return `${entry.name} ya está abierta`;
            return force ? `Reiniciando ${entry.name}` : `Abriendo ${entry.name}`;
          },
          errorMessage: `No se pudo abrir ${entry.name}`,
          onSuccess: () => {
            setActiveAppId(entry.id);
            setScreenAsleep(false);
            syncOpenApps();
          },
        });
      } finally {
        setLaunchingAppId(null);
      }
    },
    [launchingAppId, runCommand, syncOpenApps],
  );

  const handleSearchApp = useCallback(
    async (entry, query) => {
      if (isSearchingApp || launchingAppId !== null) return false;
      setIsSearchingApp(true);
      try {
        return await runCommand(() => searchApp(entry.id, query), {
          successMessage: `Buscando en ${entry.name}: ${query}`,
          errorMessage: `No se pudo buscar en ${entry.name}`,
          onSuccess: () => {
            setActiveAppId(entry.id);
            setScreenAsleep(false);
            syncOpenApps();
          },
        });
      } finally {
        setIsSearchingApp(false);
      }
    },
    [isSearchingApp, launchingAppId, runCommand, syncOpenApps],
  );

  const handleOpenBrowser = useCallback(async () => {
    if (isOpeningBrowser) return;
    setIsOpeningBrowser(true);
    try {
      await runCommand(openFullBrowser, {
        successMessage: 'Abriendo navegador completo',
        errorMessage: 'No se pudo abrir el navegador',
        onSuccess: () => {
          setActiveAppId(null);
          setOpenAppIds([]);
          setScreenAsleep(false);
        },
      });
    } finally {
      setIsOpeningBrowser(false);
    }
  }, [isOpeningBrowser, runCommand]);

  const handleStandby = useCallback(async () => {
    setPendingPowerAction('standby');
    try {
      await runCommand(standbyDisplay, {
        successMessage: 'Pantalla en reposo',
        errorMessage: 'No se pudo apagar la pantalla',
        onSuccess: () => {
          setActiveAppId(null);
          setOpenAppIds([]);
          setScreenAsleep(true);
        },
      });
    } finally {
      setPendingPowerAction(null);
    }
  }, [runCommand]);

  const handleWake = useCallback(async () => {
    setPendingPowerAction('wake');
    try {
      await runCommand(wakeDisplay, {
        successMessage: 'Pantalla encendida',
        errorMessage: 'No se pudo encender la pantalla',
        onSuccess: () => setScreenAsleep(false),
      });
    } finally {
      setPendingPowerAction(null);
    }
  }, [runCommand]);

  const handleSuspend = useCallback(async () => {
    setPendingPowerAction('suspend');
    try {
      const ok = await runCommand(suspendSystem, {
        successMessage: 'Suspendiendo equipo…',
        errorMessage: 'No se pudo suspender el equipo',
      });
      if (ok) {
        setActiveAppId(null);
        setOpenAppIds([]);
        setScreenAsleep(false);
        setConnectionStatus('offline');
      }
    } finally {
      setPendingPowerAction(null);
    }
  }, [runCommand]);

  const handlePoweroff = useCallback(async () => {
    setPendingPowerAction('poweroff');
    try {
      const ok = await runCommand(poweroffSystem, {
        successMessage: 'Apagando equipo…',
        errorMessage: 'No se pudo apagar el equipo',
      });
      if (ok) {
        setActiveAppId(null);
        setOpenAppIds([]);
        setScreenAsleep(false);
        setConnectionStatus('offline');
      }
    } finally {
      setPendingPowerAction(null);
    }
  }, [runCommand]);

  const handleConfirmPower = useCallback(async () => {
    if (!confirmPowerTarget || pendingPowerAction !== null) return;
    try {
      if (confirmPowerTarget === 'suspend') {
        await handleSuspend();
      } else {
        await handlePoweroff();
      }
    } finally {
      setConfirmPowerTarget(null);
    }
  }, [confirmPowerTarget, handlePoweroff, handleSuspend, pendingPowerAction]);

  const isOffline = connectionStatus === 'offline';
  const isChecking = connectionStatus === 'checking';
  const statusMeta = STATUS_META[connectionStatus];
  const controlsDisabled = isOffline || pendingPowerAction !== null;

  const hasCustomPhoto = Boolean(wallpaper.dataUrl);
  const presetBackground = hasCustomPhoto ? undefined : getPresetBackground(wallpaper.presetId);

  return (
    <div className="relative min-h-dvh bg-slate-950 text-slate-100">
      {/* Lock height to 100lvh so hiding Chrome's mobile URL bar never stretches the wallpaper */}
      <div
        aria-hidden="true"
        style={presetBackground ? { background: presetBackground } : undefined}
        className="pointer-events-none fixed top-0 left-0 z-0 h-lvh w-full overflow-hidden bg-slate-950"
      >
        {hasCustomPhoto && (
          <>
            <img
              src={wallpaper.dataUrl}
              alt=""
              style={{
                filter: wallpaper.blur > 0 ? `blur(${wallpaper.blur}px)` : undefined,
                transform: wallpaper.blur > 0 ? 'scale(1.06)' : undefined,
              }}
              className="block h-full w-full object-cover object-center"
            />
            <div
              style={{ backgroundColor: `rgba(2, 6, 23, ${wallpaper.dim / 100})` }}
              className="absolute inset-0"
            />
          </>
        )}
      </div>

      <div className="relative z-10 mx-auto flex min-h-dvh w-full max-w-md flex-col px-4 py-3 md:max-w-4xl md:px-6 md:py-5 lg:max-w-5xl">
        <header className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setIsMenuOpen(true)}
              aria-label="Abrir menú de opciones"
              aria-expanded={isMenuOpen}
              className="flex h-10 w-10 touch-manipulation items-center justify-center rounded-xl border border-slate-800 bg-slate-900 text-slate-200 transition select-none hover:bg-slate-800 hover:text-white active:scale-95"
            >
              <Menu className="h-5 w-5" aria-hidden="true" />
            </button>
            <div>
              <h1 className="text-base font-semibold leading-tight tracking-tight text-slate-100">
                TV Remote
              </h1>
              <p className="text-[11px] text-slate-400">
                {screenAsleep && !isOffline ? (
                  <span className="text-sky-300">Pantalla en reposo</span>
                ) : (
                  'Control LAN'
                )}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => refreshHealth({ showChecking: true, forceReloadApps: true })}
            aria-label={`Estado: ${statusMeta.label}. Tocar para actualizar conexión`}
            className={`inline-flex min-h-10 touch-manipulation items-center gap-2 rounded-full border px-3 text-xs font-medium transition select-none active:scale-95 ${statusMeta.pillClass}`}
          >
            <span className={`h-2 w-2 rounded-full ${statusMeta.dotClass}`} aria-hidden="true" />
            <span>{statusMeta.label}</span>
            <RefreshCw
              className={`h-3.5 w-3.5 opacity-75 ${isChecking ? 'animate-spin' : ''}`}
              aria-hidden="true"
            />
          </button>
        </header>

        {!isWideViewport && (
          <nav
            role="tablist"
            aria-label="Modo del control"
            className="mt-3 grid grid-cols-2 gap-1.5 rounded-2xl border border-slate-800/90 bg-slate-900/90 p-1"
          >
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'remote'}
              onClick={() => setActiveTab('remote')}
              className={`inline-flex min-h-10 touch-manipulation items-center justify-center gap-2 rounded-xl text-xs font-semibold transition select-none ${
                activeTab === 'remote'
                  ? 'bg-slate-700/90 text-white shadow-xs'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <SlidersHorizontal className="h-4 w-4" aria-hidden="true" />
              Control
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'touchpad'}
              onClick={() => setActiveTab('touchpad')}
              className={`inline-flex min-h-10 touch-manipulation items-center justify-center gap-2 rounded-xl text-xs font-semibold transition select-none ${
                activeTab === 'touchpad'
                  ? 'bg-slate-700/90 text-white shadow-xs'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <MousePointer2 className="h-4 w-4" aria-hidden="true" />
              Mouse y teclado
            </button>
          </nav>
        )}

        {/* Fixed-height status slot avoids vertical layout shift under the thumb */}
        <div
          role="status"
          aria-live="polite"
          className="my-1.5 flex min-h-7 items-center justify-center md:my-2"
        >
          {feedback && (
            <p
              className={`max-w-full truncate rounded-full border px-3.5 py-0.5 text-xs font-medium ${
                feedback.tone === 'error'
                  ? 'border-rose-500/40 bg-rose-950/60 text-rose-200'
                  : 'border-sky-500/35 bg-slate-900 text-sky-200'
              }`}
            >
              {feedback.message}
            </p>
          )}
        </div>

        <main
          className={
            isWideViewport
              ? 'grid grid-cols-2 items-stretch gap-5 pb-2 lg:gap-7'
              : 'flex flex-1 flex-col gap-3.5 pb-2'
          }
        >
          {(isWideViewport || activeTab === 'remote') && (
            <div
              className={
                isWideViewport
                  ? 'flex flex-col gap-4 rounded-3xl border border-slate-800/70 bg-slate-950/45 p-3.5 backdrop-blur-[2px] lg:p-5'
                  : 'contents'
              }
            >
              <SearchBar
                apps={apps}
                disabled={controlsDisabled || launchingAppId !== null}
                isSearching={isSearchingApp}
                onSearch={handleSearchApp}
              />

              <AppGrid
                apps={apps}
                isLoading={isLoadingApps}
                isOffline={controlsDisabled || isSearchingApp}
                activeAppId={activeAppId}
                openAppIds={openAppIds}
                launchingAppId={launchingAppId}
                loadError={appsLoadError}
                onLaunch={(entry) => handleLaunchApp(entry)}
                onRelaunch={(entry) => handleLaunchApp(entry, { force: true })}
                onRetry={() => refreshHealth({ showChecking: true, forceReloadApps: true })}
              />

              <MediaControls
                disabled={controlsDisabled}
                onPlayPause={() =>
                  runCommand(mediaPlayPause, {
                    successMessage: 'Play / Pausa',
                    errorMessage: 'Sin reproducción activa',
                  })
                }
                onPrev={() =>
                  runCommand(mediaPrev, {
                    successMessage: 'Anterior',
                    errorMessage: 'Sin reproducción activa',
                  })
                }
                onNext={() =>
                  runCommand(mediaNext, {
                    successMessage: 'Siguiente',
                    errorMessage: 'Sin reproducción activa',
                  })
                }
                onVolume={(delta) =>
                  runCommand(() => adjustVolume(delta), {
                    successMessage: `Volumen ${delta}`,
                    errorMessage: 'No se pudo ajustar el volumen',
                  })
                }
                onMute={() =>
                  runCommand(toggleMute, {
                    successMessage: 'Audio silenciado / activado',
                    errorMessage: 'No se pudo cambiar el silencio',
                  })
                }
              />
            </div>
          )}

          {(isWideViewport || activeTab === 'touchpad') && (
            <div
              className={
                isWideViewport
                  ? 'flex flex-col gap-3 rounded-3xl border border-slate-800/70 bg-slate-950/45 p-3.5 backdrop-blur-[2px] lg:p-5'
                  : 'contents'
              }
            >
              {isWideViewport && (
                <h2 className="px-1 text-xs font-semibold tracking-wider text-slate-400 uppercase">
                  Mouse y teclado
                </h2>
              )}
              <TouchpadPanel
                isOffline={isOffline}
                pinRequired={pinRequired}
                isLocked={isPinModalOpen}
                authRevision={authRevision}
                onAuthRequired={openPinPrompt}
                onNotify={showFeedback}
              />
            </div>
          )}
        </main>
      </div>

      <MenuDrawer
        isOpen={isMenuOpen && !isPinModalOpen}
        isOffline={isOffline}
        pinRequired={pinRequired}
        screenAsleep={screenAsleep}
        pendingPowerAction={pendingPowerAction}
        wallpaper={wallpaper}
        isBusy={pendingPowerAction !== null}
        isOpeningBrowser={isOpeningBrowser}
        onClose={handleCloseMenu}
        onWallpaperChange={handleWallpaperChange}
        onPerformanceUpdated={handlePerformanceUpdated}
        onOpenBrowser={handleOpenBrowser}
        onStandby={handleStandby}
        onWake={handleWake}
        onLock={handleLock}
        onRequestPower={(target) => setConfirmPowerTarget(target)}
        onAuthError={handleAuthApiError}
        onNotify={showFeedback}
        onHaptic={triggerHaptic}
      />

      <PowerConfirmModal
        target={confirmPowerTarget}
        isBusy={pendingPowerAction !== null}
        onCancel={() => setConfirmPowerTarget(null)}
        onConfirm={handleConfirmPower}
      />

      {isPinModalOpen && !isOffline && (
        <PinModal initialError={pinModalError} onUnlocked={handlePinUnlocked} />
      )}
    </div>
  );
}
