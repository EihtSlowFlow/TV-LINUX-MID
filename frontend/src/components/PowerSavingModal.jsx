import { useEffect, useRef } from 'react';
import { AlertTriangle, CheckCircle2, Leaf, Loader2, Tv, X } from 'lucide-react';

export function PowerSavingModal({
  targetEnabled,
  hasBackup,
  pinRequired,
  isSaving,
  onCancel,
  onConfirm,
}) {
  const cancelButtonRef = useRef(null);
  const isOpen = typeof targetEnabled === 'boolean';

  useEffect(() => {
    if (!isOpen) return undefined;
    // Default focus on Cancel so accidental double-taps never toggle power/lock behavior
    cancelButtonRef.current?.focus();

    function handleKeyDown(event) {
      if (event.key === 'Escape' && !isSaving) {
        event.stopPropagation();
        onCancel();
      }
    }

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, isSaving, onCancel]);

  if (!isOpen) return null;

  const isEnabling = targetEnabled === true;
  const bullets = isEnabling
    ? [
        hasBackup
          ? 'Se restaurarán los tiempos previos de apagado y reposo automático guardados en la notebook.'
          : 'Se aplicarán tiempos estándar de ahorro en XFCE (10–15 min enchufada y 5–10 min a batería).',
        'Se volverán a habilitar el protector y el bloqueo automático de pantalla con contraseña.',
        'Si el servicio de bloqueo estaba detenido, volverá a ejecutarse por completo al cerrar sesión o reiniciar.',
      ]
    : [
        'La pantalla no se apagará ni suspenderá sola por inactividad mientras reproducís contenido.',
        'Se desactivará el bloqueo automático con contraseña (light-locker / xfce4-screensaver) para que Reposo TV vuelva directo al escritorio.',
        'El botón Reposo TV seguirá apagando la salida HDMI con normalidad cuando quieras descansar la pantalla.',
        'Se conserva un respaldo automático de tus ajustes previos en la notebook para poder restaurarlos.',
      ];

  const warningText = isEnabling
    ? 'Si dejás la notebook cerrada atrás del TV y usás Reposo TV, volverá a pedir contraseña y no podrás desbloquearla desde el celular.'
    : pinRequired
      ? 'La pantalla quedará sin bloqueo automático con contraseña. Usá este modo solo mientras la notebook esté dedicada al televisor.'
      : 'La pantalla quedará sin bloqueo automático con contraseña y tu control tampoco tiene PIN activo. Usá este modo solo en una notebook dedicada dentro de tu Wi-Fi privada.';

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="power-saving-modal-title"
      aria-describedby="power-saving-modal-subtitle"
      className="fixed inset-0 z-50 flex flex-col bg-slate-950/95 backdrop-blur-sm"
    >
      <div className="mx-auto flex h-full w-full max-w-lg flex-col px-5 py-5 sm:justify-center sm:py-8">
        <div className="flex h-full flex-col sm:h-auto sm:max-h-[90dvh] sm:rounded-3xl sm:border sm:border-slate-800 sm:bg-slate-900/95 sm:p-6 sm:shadow-2xl">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-center gap-3">
              <div
                className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl ${
                  isEnabling
                    ? 'bg-emerald-500/15 text-emerald-300'
                    : 'bg-sky-500/15 text-sky-300'
                }`}
              >
                {isEnabling ? (
                  <Leaf className="h-6 w-6" aria-hidden="true" />
                ) : (
                  <Tv className="h-6 w-6" aria-hidden="true" />
                )}
              </div>
              <div>
                <span
                  className={`inline-block rounded-md px-2 py-0.5 text-[10px] font-semibold tracking-wide uppercase ${
                    isEnabling
                      ? 'bg-emerald-500/15 text-emerald-300'
                      : 'bg-sky-500/15 text-sky-300'
                  }`}
                >
                  {isEnabling ? 'Modo portátil' : 'Modo TV'}
                </span>
                <h2
                  id="power-saving-modal-title"
                  className="mt-1 text-xl font-semibold leading-tight text-slate-100"
                >
                  {isEnabling
                    ? '¿Activar el ahorro de energía?'
                    : '¿Desactivar el ahorro de energía?'}
                </h2>
              </div>
            </div>

            <button
              type="button"
              disabled={isSaving}
              aria-label="Cerrar aviso"
              onClick={onCancel}
              className="flex h-10 w-10 shrink-0 touch-manipulation items-center justify-center rounded-xl border border-slate-800 bg-slate-900 text-slate-300 transition select-none hover:text-white active:scale-95 disabled:opacity-40"
            >
              <X className="h-5 w-5" aria-hidden="true" />
            </button>
          </div>

          <p
            id="power-saving-modal-subtitle"
            className="mt-3 text-sm leading-relaxed text-slate-300"
          >
            {isEnabling
              ? 'Ideal si vas a desconectar o llevar la notebook para usarla como computadora habitual.'
              : 'Ideal para dejar la notebook conectada al televisor sin cortes ni pedidos de contraseña.'}
          </p>

          <div className="mt-5 flex-1 space-y-3 overflow-y-auto pr-0.5">
            <ul className="space-y-2.5 rounded-2xl border border-slate-800 bg-slate-900/80 p-4 sm:bg-slate-950/60">
              {bullets.map((item) => (
                <li key={item} className="flex items-start gap-2.5 text-sm leading-snug text-slate-200">
                  <CheckCircle2
                    className={`mt-0.5 h-4 w-4 shrink-0 ${
                      isEnabling ? 'text-emerald-400' : 'text-sky-400'
                    }`}
                    aria-hidden="true"
                  />
                  <span>{item}</span>
                </li>
              ))}
            </ul>

            <div className="flex items-start gap-2.5 rounded-2xl border border-amber-500/30 bg-amber-950/30 p-3.5 text-xs leading-relaxed text-amber-100">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" aria-hidden="true" />
              <p>{warningText}</p>
            </div>

            <p className="px-1 text-xs leading-relaxed text-slate-400">
              Podés cambiar esta opción cuando quieras desde{' '}
              <span className="font-medium text-slate-200">
                ☰ → Opciones → Ahorro de energía
              </span>{' '}
              (con la sesión desbloqueada) o directamente desde el{' '}
              <span className="font-medium text-slate-200">Administrador de energía</span> de Linux
              Mint XFCE.
            </p>
          </div>

          <div className="mt-5 grid grid-cols-1 gap-2.5 border-t border-slate-800/80 pt-4 sm:grid-cols-2">
            <button
              type="button"
              disabled={isSaving}
              onClick={onConfirm}
              className={`flex min-h-14 touch-manipulation items-center justify-center gap-2 rounded-2xl px-4 text-sm font-semibold transition select-none active:scale-95 disabled:opacity-60 sm:order-2 ${
                isEnabling
                  ? 'bg-emerald-500 text-slate-950 hover:bg-emerald-400'
                  : 'bg-sky-500 text-slate-950 hover:bg-sky-400'
              }`}
            >
              {isSaving && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
              {isEnabling ? 'Sí, activar ahorro' : 'Sí, desactivar ahorro'}
            </button>

            <button
              ref={cancelButtonRef}
              type="button"
              disabled={isSaving}
              onClick={onCancel}
              className="flex min-h-14 touch-manipulation items-center justify-center rounded-2xl border border-slate-700 bg-slate-800 px-4 text-sm font-semibold text-slate-100 transition select-none hover:bg-slate-700/80 active:scale-95 disabled:opacity-50 sm:order-1"
            >
              Cancelar
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

