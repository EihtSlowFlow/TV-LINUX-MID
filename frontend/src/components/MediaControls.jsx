import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Minus,
  Pause,
  Play,
  Plus,
  SkipBack,
  SkipForward,
  Volume1,
  Volume2,
  VolumeX,
} from 'lucide-react';

const HOLD_INITIAL_DELAY_MS = 380;
const HOLD_REPEAT_INTERVAL_MS = 150;

export function MediaControls({
  disabled,
  onPlayPause,
  onPrev,
  onNext,
  onVolume,
  onMute,
}) {
  const [holdingDelta, setHoldingDelta] = useState(null);
  const delayTimerRef = useRef(null);
  const repeatTimerRef = useRef(null);
  const pointerTriggeredRef = useRef(false);
  const onVolumeRef = useRef(onVolume);

  useEffect(() => {
    onVolumeRef.current = onVolume;
  }, [onVolume]);

  const stopHold = useCallback(() => {
    if (delayTimerRef.current !== null) {
      window.clearTimeout(delayTimerRef.current);
      delayTimerRef.current = null;
    }
    if (repeatTimerRef.current !== null) {
      window.clearInterval(repeatTimerRef.current);
      repeatTimerRef.current = null;
    }
    setHoldingDelta(null);
  }, []);

  useEffect(() => {
    if (disabled) stopHold();
  }, [disabled, stopHold]);

  useEffect(() => stopHold, [stopHold]);

  const startHold = useCallback(
    (delta, event) => {
      if (disabled) return;
      if (event.pointerType === 'mouse' && event.button !== 0) return;

      stopHold();
      pointerTriggeredRef.current = true;
      setHoldingDelta(delta);
      event.currentTarget.setPointerCapture?.(event.pointerId);
      onVolumeRef.current(delta);

      delayTimerRef.current = window.setTimeout(() => {
        repeatTimerRef.current = window.setInterval(() => {
          onVolumeRef.current(delta);
        }, HOLD_REPEAT_INTERVAL_MS);
      }, HOLD_INITIAL_DELAY_MS);
    },
    [disabled, stopHold],
  );

  const handleVolumeClick = useCallback((delta) => {
    // Pointer interactions already fired on pointerdown; keep onClick for keyboard activation
    if (pointerTriggeredRef.current) {
      pointerTriggeredRef.current = false;
      return;
    }
    onVolumeRef.current(delta);
  }, []);

  function bindHoldProps(delta) {
    return {
      onPointerDown: (event) => startHold(delta, event),
      onPointerUp: stopHold,
      onPointerCancel: stopHold,
      onLostPointerCapture: stopHold,
      onClick: () => handleVolumeClick(delta),
      onContextMenu: (event) => event.preventDefault(),
    };
  }

  return (
    <section aria-label="Control multimedia" className="space-y-4">
      <div className="space-y-2.5">
        <h2 className="px-1 text-xs font-semibold tracking-wider text-slate-400 uppercase">
          Reproducción
        </h2>
        <div className="rounded-3xl border border-slate-800/80 bg-slate-900/75 p-3">
          <div className="grid grid-cols-4 gap-3">
            <button
              type="button"
              disabled={disabled}
              aria-label="Anterior"
              onClick={onPrev}
              className="flex min-h-16 touch-manipulation items-center justify-center rounded-2xl border border-slate-700/60 bg-slate-800/90 text-slate-100 transition duration-100 select-none hover:bg-slate-800 active:scale-95 disabled:opacity-40"
            >
              <SkipBack className="h-6 w-6" aria-hidden="true" />
            </button>

            <button
              type="button"
              disabled={disabled}
              aria-label="Reproducir o pausar"
              onClick={onPlayPause}
              className="col-span-2 flex min-h-16 touch-manipulation items-center justify-center gap-1.5 rounded-2xl border border-sky-400/30 bg-slate-700/90 text-white shadow-inner transition duration-100 select-none hover:bg-slate-700 active:scale-95 disabled:opacity-40"
            >
              <Play className="h-6 w-6 fill-current" aria-hidden="true" />
              <Pause className="h-6 w-6 fill-current" aria-hidden="true" />
            </button>

            <button
              type="button"
              disabled={disabled}
              aria-label="Siguiente"
              onClick={onNext}
              className="flex min-h-16 touch-manipulation items-center justify-center rounded-2xl border border-slate-700/60 bg-slate-800/90 text-slate-100 transition duration-100 select-none hover:bg-slate-800 active:scale-95 disabled:opacity-40"
            >
              <SkipForward className="h-6 w-6" aria-hidden="true" />
            </button>
          </div>
        </div>
      </div>

      <div className="space-y-2.5">
        <div className="flex items-center justify-between px-1">
          <h2 className="text-xs font-semibold tracking-wider text-slate-400 uppercase">
            Volumen
          </h2>
          <span className="text-[10px] text-slate-500">Mantené para repetir</span>
        </div>
        <div className="rounded-3xl border border-slate-800/80 bg-slate-900/75 p-3">
          <div className="grid grid-cols-3 gap-3">
            <button
              type="button"
              disabled={disabled}
              aria-label="Bajar volumen 5 por ciento (mantener para repetir)"
              {...bindHoldProps('-5%')}
              className={`flex min-h-16 touch-none flex-col items-center justify-center gap-0.5 rounded-2xl border bg-slate-800/90 text-slate-100 transition duration-100 select-none hover:bg-slate-800 active:scale-95 disabled:opacity-40 ${
                holdingDelta === '-5%'
                  ? 'scale-95 border-sky-400/60 bg-slate-700'
                  : 'border-slate-700/60'
              }`}
            >
              <Volume1 className="h-6 w-6" aria-hidden="true" />
              <span className="text-[11px] font-medium text-slate-400">-5%</span>
            </button>

            <button
              type="button"
              disabled={disabled}
              aria-label="Silenciar o reactivar audio"
              onClick={onMute}
              className="flex min-h-16 touch-manipulation flex-col items-center justify-center gap-0.5 rounded-2xl border border-slate-700/60 bg-slate-800/90 text-slate-100 transition duration-100 select-none hover:bg-slate-800 active:scale-95 disabled:opacity-40"
            >
              <VolumeX className="h-6 w-6" aria-hidden="true" />
              <span className="text-[11px] font-medium text-slate-400">Mute</span>
            </button>

            <button
              type="button"
              disabled={disabled}
              aria-label="Subir volumen 5 por ciento (mantener para repetir)"
              {...bindHoldProps('+5%')}
              className={`flex min-h-16 touch-none flex-col items-center justify-center gap-0.5 rounded-2xl border bg-slate-800/90 text-slate-100 transition duration-100 select-none hover:bg-slate-800 active:scale-95 disabled:opacity-40 ${
                holdingDelta === '+5%'
                  ? 'scale-95 border-sky-400/60 bg-slate-700'
                  : 'border-slate-700/60'
              }`}
            >
              <Volume2 className="h-6 w-6" aria-hidden="true" />
              <span className="text-[11px] font-medium text-slate-400">+5%</span>
            </button>
          </div>

          <div className="mt-2.5 grid grid-cols-2 gap-3">
            <button
              type="button"
              disabled={disabled}
              aria-label="Bajar volumen 10 por ciento (mantener para repetir)"
              {...bindHoldProps('-10%')}
              className={`flex min-h-12 touch-none items-center justify-center gap-1.5 rounded-xl border bg-slate-950/60 text-xs font-semibold text-slate-300 transition duration-100 select-none hover:bg-slate-800/70 active:scale-95 disabled:opacity-40 ${
                holdingDelta === '-10%'
                  ? 'scale-95 border-sky-400/60 bg-slate-800 text-white'
                  : 'border-slate-800'
              }`}
            >
              <Minus className="h-3.5 w-3.5" aria-hidden="true" />
              10%
            </button>

            <button
              type="button"
              disabled={disabled}
              aria-label="Subir volumen 10 por ciento (mantener para repetir)"
              {...bindHoldProps('+10%')}
              className={`flex min-h-12 touch-none items-center justify-center gap-1.5 rounded-xl border bg-slate-950/60 text-xs font-semibold text-slate-300 transition duration-100 select-none hover:bg-slate-800/70 active:scale-95 disabled:opacity-40 ${
                holdingDelta === '+10%'
                  ? 'scale-95 border-sky-400/60 bg-slate-800 text-white'
                  : 'border-slate-800'
              }`}
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              10%
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
