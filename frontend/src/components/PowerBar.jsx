import { useEffect, useRef, useState } from 'react';
import { Loader2, Monitor, MonitorOff, Moon, Power } from 'lucide-react';

const MODAL_COPY = {
  suspend: {
    title: '¿Suspender la notebook?',
    description:
      'Se pausará el equipo y perderás la conexión remota hasta volver a encenderlo manualmente.',
    confirmLabel: 'Sí, suspender',
    confirmClass: 'bg-amber-500 text-slate-950 hover:bg-amber-400',
    iconClass: 'bg-amber-500/15 text-amber-300',
  },
  poweroff: {
    title: '¿Apagar la notebook?',
    description:
      'El equipo se apagará por completo. Tendrás que encenderlo manualmente desde el botón físico.',
    confirmLabel: 'Sí, apagar',
    confirmClass: 'bg-rose-600 text-white hover:bg-rose-500',
    iconClass: 'bg-rose-500/15 text-rose-300',
  },
};

export function PowerBar({
  disabled,
  screenAsleep,
  pendingAction,
  onStandby,
  onWake,
  onSuspend,
  onPoweroff,
}) {
  const [confirmTarget, setConfirmTarget] = useState(null);
  const cancelButtonRef = useRef(null);
  const isBusy = pendingAction !== null;

  useEffect(() => {
    if (!confirmTarget) return undefined;

    // Focus Cancel by default so an accidental double-tap or Enter never triggers shutdown
    cancelButtonRef.current?.focus();

    function handleKeyDown(event) {
      if (event.key === 'Escape' && !isBusy) {
        setConfirmTarget(null);
      }
    }

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [confirmTarget, isBusy]);

  async function handleConfirm() {
    if (!confirmTarget || isBusy) return;
    try {
      if (confirmTarget === 'suspend') {
        await onSuspend();
      } else {
        await onPoweroff();
      }
    } finally {
      setConfirmTarget(null);
    }
  }

  const modalConfig = confirmTarget ? MODAL_COPY[confirmTarget] : null;

  return (
    <>
      <section aria-label="Pantalla y energía" className="space-y-2.5">
        <h2 className="px-1 text-xs font-semibold tracking-wider text-slate-400 uppercase">
          Pantalla y energía
        </h2>

        <div className="grid grid-cols-2 gap-3">
          <button
            type="button"
            disabled={disabled || isBusy}
            aria-label="Poner pantalla en reposo sin apagar el servidor"
            aria-pressed={screenAsleep}
            onClick={onStandby}
            className={`flex min-h-16 touch-manipulation items-center justify-center gap-2 rounded-2xl border px-3 text-sm font-semibold transition duration-100 select-none active:scale-95 disabled:opacity-40 ${
              screenAsleep
                ? 'border-sky-400/45 bg-sky-950/45 text-sky-100'
                : 'border-slate-700/80 bg-slate-900 text-slate-100 hover:bg-slate-800/90'
            }`}
          >
            {pendingAction === 'standby' ? (
              <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />
            ) : (
              <MonitorOff className="h-5 w-5 text-sky-300" aria-hidden="true" />
            )}
            Reposo TV
          </button>

          <button
            type="button"
            disabled={disabled || isBusy}
            aria-label="Despertar pantalla del televisor"
            onClick={onWake}
            className={`flex min-h-16 touch-manipulation items-center justify-center gap-2 rounded-2xl border px-3 text-sm font-semibold transition duration-100 select-none active:scale-95 disabled:opacity-40 ${
              screenAsleep
                ? 'border-emerald-400/55 bg-emerald-950/50 text-emerald-100 hover:bg-emerald-950/70'
                : 'border-slate-700/80 bg-slate-900 text-slate-100 hover:bg-slate-800/90'
            }`}
          >
            {pendingAction === 'wake' ? (
              <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />
            ) : (
              <Monitor className="h-5 w-5 text-emerald-300" aria-hidden="true" />
            )}
            Despertar
          </button>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <button
            type="button"
            disabled={disabled || isBusy}
            aria-label="Suspender equipo"
            onClick={() => setConfirmTarget('suspend')}
            className="flex min-h-12 touch-manipulation items-center justify-center gap-2 rounded-xl border border-amber-500/25 bg-amber-950/25 px-3 text-xs font-semibold text-amber-200 transition duration-100 select-none hover:bg-amber-950/40 active:scale-95 disabled:opacity-40"
          >
            <Moon className="h-4 w-4" aria-hidden="true" />
            Suspender
          </button>

          <button
            type="button"
            disabled={disabled || isBusy}
            aria-label="Apagar equipo"
            onClick={() => setConfirmTarget('poweroff')}
            className="flex min-h-12 touch-manipulation items-center justify-center gap-2 rounded-xl border border-rose-500/30 bg-rose-950/30 px-3 text-xs font-semibold text-rose-200 transition duration-100 select-none hover:bg-rose-950/45 active:scale-95 disabled:opacity-40"
          >
            <Power className="h-4 w-4" aria-hidden="true" />
            Apagar
          </button>
        </div>
      </section>

      {modalConfig && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/75 p-4 backdrop-blur-xs sm:items-center"
          onClick={() => {
            if (!isBusy) setConfirmTarget(null);
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="power-modal-title"
            aria-describedby="power-modal-desc"
            onClick={(event) => event.stopPropagation()}
            className="w-full max-w-sm rounded-3xl border border-slate-700/80 bg-slate-900 p-5 shadow-2xl"
          >
            <div className="flex items-center gap-3">
              <div
                className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl ${modalConfig.iconClass}`}
              >
                {confirmTarget === 'suspend' ? (
                  <Moon className="h-5 w-5" aria-hidden="true" />
                ) : (
                  <Power className="h-5 w-5" aria-hidden="true" />
                )}
              </div>
              <h3 id="power-modal-title" className="text-lg font-semibold text-slate-100">
                {modalConfig.title}
              </h3>
            </div>

            <p id="power-modal-desc" className="mt-3 text-sm leading-relaxed text-slate-300">
              {modalConfig.description}
            </p>

            <div className="mt-5 grid grid-cols-2 gap-3">
              <button
                ref={cancelButtonRef}
                type="button"
                disabled={isBusy}
                onClick={() => setConfirmTarget(null)}
                className="flex min-h-14 touch-manipulation items-center justify-center rounded-2xl border border-slate-700 bg-slate-800 text-sm font-semibold text-slate-100 transition select-none active:scale-95 disabled:opacity-50"
              >
                Cancelar
              </button>

              <button
                type="button"
                disabled={isBusy}
                onClick={handleConfirm}
                className={`flex min-h-14 touch-manipulation items-center justify-center gap-2 rounded-2xl text-sm font-semibold transition select-none active:scale-95 disabled:opacity-60 ${modalConfig.confirmClass}`}
              >
                {isBusy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
                {modalConfig.confirmLabel}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
