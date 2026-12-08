import { useMemo, useRef, useState } from 'react';
import { ChevronDown, Loader2, Search } from 'lucide-react';

const HEX_COLOR_RE = /^#[0-9A-Fa-f]{6}$/;
const FALLBACK_COLOR = '#38bdf8';

function getSafeAccent(color) {
  return typeof color === 'string' && HEX_COLOR_RE.test(color) ? color : FALLBACK_COLOR;
}

export function SearchBar({ apps, disabled, isSearching, onSearch }) {
  const searchableApps = useMemo(
    () => apps.filter((entry) => typeof entry.search_url === 'string' && entry.search_url.length > 0),
    [apps],
  );

  const [selectedId, setSelectedId] = useState('youtube');
  const [query, setQuery] = useState('');
  const inputRef = useRef(null);

  if (searchableApps.length === 0) return null;

  const selectedApp =
    searchableApps.find((entry) => entry.id === selectedId) ||
    searchableApps.find((entry) => entry.id === 'youtube') ||
    searchableApps[0];

  const accent = getSafeAccent(selectedApp.color);
  const trimmed = query.replace(/[\r\n]+/g, ' ').trim();
  const canSubmit = !disabled && !isSearching && trimmed.length > 0;

  async function handleSubmit(event) {
    event.preventDefault();
    if (!canSubmit) return;

    const ok = await onSearch(selectedApp, trimmed);
    if (ok) {
      setQuery('');
      inputRef.current?.blur();
    }
  }

  return (
    <section aria-label="Búsqueda rápida en plataformas">
      <form
        onSubmit={handleSubmit}
        className="flex items-center gap-1.5 rounded-2xl border border-slate-800/90 bg-slate-900/90 p-1.5 focus-within:border-sky-400/50"
      >
        <input
          ref={inputRef}
          type="search"
          enterKeyHint="search"
          maxLength={200}
          disabled={disabled || isSearching}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder={`Buscar en ${selectedApp.name}…`}
          aria-label={`Buscar en ${selectedApp.name}`}
          className="min-h-11 min-w-0 flex-1 bg-transparent px-2.5 text-sm text-slate-100 placeholder:text-slate-500 focus:outline-none disabled:opacity-45"
        />

        <div className="relative flex shrink-0 items-center">
          <span
            aria-hidden="true"
            style={{ backgroundColor: accent }}
            className="pointer-events-none absolute left-2.5 h-2 w-2 rounded-full"
          />
          <select
            value={selectedApp.id}
            disabled={disabled || isSearching}
            aria-label="Plataforma para buscar"
            onChange={(event) => setSelectedId(event.target.value)}
            className="h-11 max-w-[118px] touch-manipulation appearance-none truncate rounded-xl border border-slate-700/75 bg-slate-800/90 py-0 pr-7 pl-6 text-xs font-semibold text-slate-100 focus:border-sky-400/60 focus:outline-none disabled:opacity-45"
          >
            {searchableApps.map((entry) => (
              <option key={entry.id} value={entry.id} className="bg-slate-900 text-slate-100">
                {entry.name}
              </option>
            ))}
          </select>
          <ChevronDown
            className="pointer-events-none absolute right-2 h-3.5 w-3.5 text-slate-400"
            aria-hidden="true"
          />
        </div>

        <button
          type="submit"
          disabled={!canSubmit}
          aria-label={`Buscar en ${selectedApp.name}`}
          style={
            canSubmit
              ? { borderColor: `${accent}88`, backgroundColor: `${accent}2B` }
              : undefined
          }
          className="flex h-11 w-11 shrink-0 touch-manipulation items-center justify-center rounded-xl border border-slate-700/75 bg-slate-800 text-slate-100 transition select-none active:scale-95 disabled:opacity-40"
        >
          {isSearching ? (
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
          ) : (
            <Search className="h-4 w-4" aria-hidden="true" />
          )}
        </button>
      </form>
    </section>
  );
}

