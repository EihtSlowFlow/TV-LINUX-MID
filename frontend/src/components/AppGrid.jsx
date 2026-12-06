import { Loader2, Play, RefreshCw, Tv, WifiOff } from 'lucide-react';

const HEX_COLOR_RE = /^#[0-9A-Fa-f]{6}$/;
const FALLBACK_COLOR = '#64748b';

function getSafeAccentColor(color) {
  return typeof color === 'string' && HEX_COLOR_RE.test(color) ? color : FALLBACK_COLOR;
}

export function AppGrid({
  apps,
  isLoading,
  isOffline,
  activeAppId,
  launchingAppId,
  loadError,
  onLaunch,
  onRetry,
}) {
  if (isLoading && apps.length === 0) {
    return (
      <section aria-label="Plataformas" className="space-y-2.5">
        <h2 className="px-1 text-xs font-semibold tracking-wider text-slate-400 uppercase">
          Plataformas
        </h2>
        <div className="grid grid-cols-2 gap-3" aria-busy="true">
          {[0, 1, 2, 3].map((slot) => (
            <div
              key={slot}
              className="h-20 animate-pulse rounded-2xl border border-slate-800/80 bg-slate-900/80"
            />
          ))}
        </div>
      </section>
    );
  }

  if (apps.length === 0) {
    return (
      <section aria-label="Plataformas" className="space-y-2.5">
        <h2 className="px-1 text-xs font-semibold tracking-wider text-slate-400 uppercase">
          Plataformas
        </h2>
        <div className="flex flex-col items-center gap-3 rounded-2xl border border-slate-800 bg-slate-900/70 px-4 py-6 text-center">
          {isOffline ? (
            <WifiOff className="h-7 w-7 text-rose-400" aria-hidden="true" />
          ) : (
            <Tv className="h-7 w-7 text-slate-400" aria-hidden="true" />
          )}
          <p className="text-sm text-slate-300">
            {loadError ||
              (isOffline
                ? 'No se puede conectar con la notebook.'
                : 'No hay plataformas configuradas en apps.json.')}
          </p>
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-slate-700 bg-slate-800 px-5 text-sm font-medium text-slate-100 transition active:scale-95"
          >
            <RefreshCw className="h-4 w-4" aria-hidden="true" />
            Reintentar
          </button>
        </div>
      </section>
    );
  }

  return (
    <section aria-label="Plataformas" className="space-y-2.5">
      <h2 className="px-1 text-xs font-semibold tracking-wider text-slate-400 uppercase">
        Plataformas
      </h2>
      <div className="grid grid-cols-2 gap-3">
        {apps.map((entry) => {
          const accent = getSafeAccentColor(entry.color);
          const isLaunching = launchingAppId === entry.id;
          const isActive = activeAppId === entry.id;
          const isDisabled = isOffline || launchingAppId !== null;

          return (
            <button
              key={entry.id}
              type="button"
              disabled={isDisabled}
              aria-busy={isLaunching}
              aria-pressed={isActive}
              aria-label={`Abrir ${entry.name}`}
              onClick={() => onLaunch(entry)}
              style={{
                borderColor: isActive ? `${accent}CC` : `${accent}4D`,
                backgroundImage: `linear-gradient(135deg, ${accent}${isActive ? '2E' : '1A'} 0%, rgba(15, 23, 42, 0.96) 72%)`,
              }}
              className="group relative flex min-h-20 touch-manipulation flex-col justify-between overflow-hidden rounded-2xl border bg-slate-900 p-3.5 text-left transition duration-100 select-none active:scale-95 disabled:opacity-45"
            >
              <div className="flex w-full items-center justify-between gap-2">
                <span
                  aria-hidden="true"
                  style={{ backgroundColor: accent }}
                  className="h-2.5 w-8 rounded-full shadow-xs"
                />
                {isLaunching ? (
                  <Loader2 className="h-4 w-4 animate-spin text-slate-200" aria-hidden="true" />
                ) : (
                  <Play
                    className={`h-4 w-4 transition ${
                      isActive ? 'fill-slate-100 text-slate-100' : 'text-slate-500'
                    }`}
                    aria-hidden="true"
                  />
                )}
              </div>
              <span className="truncate pt-2 text-base font-semibold tracking-tight text-slate-100">
                {entry.name}
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
}

