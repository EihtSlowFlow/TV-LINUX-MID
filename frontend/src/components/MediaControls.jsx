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

export function MediaControls({
  disabled,
  onPlayPause,
  onPrev,
  onNext,
  onVolume,
  onMute,
}) {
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
        <h2 className="px-1 text-xs font-semibold tracking-wider text-slate-400 uppercase">
          Volumen
        </h2>
        <div className="rounded-3xl border border-slate-800/80 bg-slate-900/75 p-3">
          <div className="grid grid-cols-3 gap-3">
            <button
              type="button"
              disabled={disabled}
              aria-label="Bajar volumen 5 por ciento"
              onClick={() => onVolume('-5%')}
              className="flex min-h-16 touch-manipulation flex-col items-center justify-center gap-0.5 rounded-2xl border border-slate-700/60 bg-slate-800/90 text-slate-100 transition duration-100 select-none hover:bg-slate-800 active:scale-95 disabled:opacity-40"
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
              aria-label="Subir volumen 5 por ciento"
              onClick={() => onVolume('+5%')}
              className="flex min-h-16 touch-manipulation flex-col items-center justify-center gap-0.5 rounded-2xl border border-slate-700/60 bg-slate-800/90 text-slate-100 transition duration-100 select-none hover:bg-slate-800 active:scale-95 disabled:opacity-40"
            >
              <Volume2 className="h-6 w-6" aria-hidden="true" />
              <span className="text-[11px] font-medium text-slate-400">+5%</span>
            </button>
          </div>

          <div className="mt-2.5 grid grid-cols-2 gap-3">
            <button
              type="button"
              disabled={disabled}
              aria-label="Bajar volumen 10 por ciento"
              onClick={() => onVolume('-10%')}
              className="flex min-h-12 touch-manipulation items-center justify-center gap-1.5 rounded-xl border border-slate-800 bg-slate-950/60 text-xs font-semibold text-slate-300 transition duration-100 select-none hover:bg-slate-800/70 active:scale-95 disabled:opacity-40"
            >
              <Minus className="h-3.5 w-3.5" aria-hidden="true" />
              10%
            </button>

            <button
              type="button"
              disabled={disabled}
              aria-label="Subir volumen 10 por ciento"
              onClick={() => onVolume('+10%')}
              className="flex min-h-12 touch-manipulation items-center justify-center gap-1.5 rounded-xl border border-slate-800 bg-slate-950/60 text-xs font-semibold text-slate-300 transition duration-100 select-none hover:bg-slate-800/70 active:scale-95 disabled:opacity-40"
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

