import { useEffect, useRef, useState } from 'react';
import { Eye, EyeOff, Loader2, Lock } from 'lucide-react';
import { ApiError, verifyPin } from '../api/client.js';

export function PinModal({ initialError, onUnlocked }) {
  const [pin, setPin] = useState('');
  const [showPin, setShowPin] = useState(false);
  const [alphanumeric, setAlphanumeric] = useState(false);
  const [errorMessage, setErrorMessage] = useState(initialError || null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const inputRef = useRef(null);

  useEffect(() => {
    setErrorMessage(initialError || null);
  }, [initialError]);

  useEffect(() => {
    inputRef.current?.focus();
  }, [alphanumeric]);

  async function handleSubmit(event) {
    event.preventDefault();
    const trimmed = pin.trim();
    if (!trimmed || isSubmitting) return;

    setIsSubmitting(true);
    setErrorMessage(null);
    try {
      await verifyPin(trimmed);
      onUnlocked(trimmed);
      setPin('');
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.isNetworkError) {
          setErrorMessage('Sin conexión con la notebook.');
        } else if (error.status === 429) {
          setErrorMessage('Demasiados intentos. Esperá un minuto.');
        } else if (error.status === 401) {
          setErrorMessage('PIN incorrecto.');
          setPin('');
          inputRef.current?.focus();
        } else {
          setErrorMessage('No se pudo verificar el PIN.');
        }
      } else {
        setErrorMessage('No se pudo verificar el PIN.');
      }
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/92 p-4 backdrop-blur-sm">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="pin-modal-title"
        aria-describedby="pin-modal-desc"
        className="w-full max-w-sm rounded-3xl border border-slate-700/80 bg-slate-900 p-6 shadow-2xl"
      >
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-sky-500/15 text-sky-300">
            <Lock className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h2 id="pin-modal-title" className="text-lg font-semibold text-slate-100">
              Ingresá el PIN
            </h2>
            <p id="pin-modal-desc" className="text-xs text-slate-400">
              Control remoto protegido en esta red.
            </p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          <div className="space-y-2">
            <div className="flex items-center gap-2">
              <input
                ref={inputRef}
                type={showPin ? 'text' : 'password'}
                inputMode={alphanumeric ? 'text' : 'numeric'}
                autoComplete="one-time-code"
                maxLength={64}
                disabled={isSubmitting}
                value={pin}
                onChange={(event) => {
                  setPin(event.target.value);
                  if (errorMessage) setErrorMessage(null);
                }}
                placeholder="••••"
                aria-label="PIN de acceso"
                className="min-h-14 min-w-0 flex-1 rounded-2xl border border-slate-700 bg-slate-950 px-4 text-center text-lg font-semibold tracking-widest text-slate-100 placeholder:text-slate-600 focus:border-sky-400/70 focus:outline-none disabled:opacity-50"
              />
              <button
                type="button"
                aria-label={showPin ? 'Ocultar PIN' : 'Mostrar PIN'}
                onClick={() => setShowPin((prev) => !prev)}
                className="flex h-14 w-12 shrink-0 touch-manipulation items-center justify-center rounded-2xl border border-slate-700 bg-slate-800 text-slate-300 transition active:scale-95"
              >
                {showPin ? (
                  <EyeOff className="h-5 w-5" aria-hidden="true" />
                ) : (
                  <Eye className="h-5 w-5" aria-hidden="true" />
                )}
              </button>
            </div>

            <div className="flex items-center justify-between px-1">
              <span className="text-[11px] text-slate-500">Se guarda en este navegador</span>
              <button
                type="button"
                onClick={() => setAlphanumeric((prev) => !prev)}
                className="rounded-md px-1.5 py-0.5 text-[11px] font-semibold text-sky-300 hover:bg-slate-800"
              >
                {alphanumeric ? 'Teclado 123' : 'Teclado ABC'}
              </button>
            </div>
          </div>

          {errorMessage && (
            <p
              role="alert"
              className="rounded-xl border border-rose-500/35 bg-rose-950/50 px-3 py-2 text-center text-xs font-medium text-rose-200"
            >
              {errorMessage}
            </p>
          )}

          <button
            type="submit"
            disabled={isSubmitting || pin.trim().length === 0}
            className="flex min-h-14 w-full touch-manipulation items-center justify-center gap-2 rounded-2xl bg-sky-500 text-sm font-semibold text-slate-950 transition select-none hover:bg-sky-400 active:scale-95 disabled:opacity-45"
          >
            {isSubmitting && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
            Desbloquear
          </button>
        </form>
      </div>
    </div>
  );
}

