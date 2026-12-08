import { useEffect, useMemo, useRef, useState } from 'react';
import { Check, ChevronDown, Loader2, Search } from 'lucide-react';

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
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);
  const [query, setQuery] = useState('');
  const inputRef = useRef(null);
  const dropdownRef = useRef(null);

  useEffect(() => {
    if (disabled || isSearching) {
      setIsDropdownOpen(false);
    }
  }, [disabled, isSearching]);

  useEffect(() => {
    if (!isDropdownOpen) return undefined;

    function handlePointerDown(event) {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target)) {
        setIsDropdownOpen(false);
      }
    }

    function handleKeyDown(event) {
      if (event.key === 'Escape') {
        setIsDropdownOpen(false);
      }
    }

    document.addEventListener('pointerdown', handlePointerDown);
    window.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('pointerdown', handlePointerDown);
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [isDropdownOpen]);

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

    setIsDropdownOpen(false);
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
          aria-label={`Texto a buscar en ${selectedApp.name}`}
          className="min-h-11 min-w-0 flex-1 bg-transparent px-2.5 text-sm text-slate-100 placeholder:text-slate-500 focus:outline-none disabled:opacity-45"
        />

        <div ref={dropdownRef} className="relative shrink-0">
          <button
            type="button"
            disabled={disabled || isSearching}
            aria-haspopup="listbox"
            aria-expanded={isDropdownOpen}
            aria-label={`Plataforma seleccionada: ${selectedApp.name}. Tocar para cambiar`}
            onClick={() => setIsDropdownOpen((prev) => !prev)}
            className={`flex h-11 max-w-[122px] touch-manipulation items-center gap-1.5 rounded-xl border bg-slate-800/90 px-2.5 text-xs font-semibold text-slate-100 transition select-none active:scale-95 disabled:opacity-45 ${
              isDropdownOpen ? 'border-sky-400/60 bg-slate-800' : 'border-slate-700/75'
            }`}
          >
            <span
              aria-hidden="true"
              style={{ backgroundColor: accent }}
              className="h-2 w-2 shrink-0 rounded-full"
            />
            <span className="truncate">{selectedApp.name}</span>
            <ChevronDown
              className={`h-3.5 w-3.5 shrink-0 text-slate-400 transition-transform duration-150 ${
                isDropdownOpen ? 'rotate-180 text-slate-200' : ''
              }`}
              aria-hidden="true"
            />
          </button>

          {isDropdownOpen && (
            <div
              role="listbox"
              aria-label="Elegir plataforma para buscar"
              className="absolute top-full right-0 z-30 mt-2 w-48 overflow-hidden rounded-2xl border border-slate-700/90 bg-slate-900 p-1.5 shadow-2xl shadow-black/70"
            >
              {searchableApps.map((entry) => {
                const entryAccent = getSafeAccent(entry.color);
                const isSelected = entry.id === selectedApp.id;
                return (
                  <button
                    key={entry.id}
                    type="button"
                    role="option"
                    aria-selected={isSelected}
                    onClick={() => {
                      setSelectedId(entry.id);
                      setIsDropdownOpen(false);
                    }}
                    className={`flex min-h-11 w-full touch-manipulation items-center justify-between gap-2.5 rounded-xl px-3 text-left text-xs font-semibold transition select-none active:scale-98 ${
                      isSelected
                        ? 'bg-slate-800 text-white'
                        : 'text-slate-300 hover:bg-slate-800/60 hover:text-slate-100'
                    }`}
                  >
                    <span className="flex min-w-0 items-center gap-2.5">
                      <span
                        aria-hidden="true"
                        style={{ backgroundColor: entryAccent }}
                        className="h-2.5 w-2.5 shrink-0 rounded-full"
                      />
                      <span className="truncate">{entry.name}</span>
                    </span>
                    {isSelected && (
                      <Check className="h-3.5 w-3.5 shrink-0 text-sky-400" aria-hidden="true" />
                    )}
                  </button>
                );
              })}
            </div>
          )}
        </div>

        <button
          type="submit"
          disabled={!canSubmit}
          aria-label={`Ejecutar búsqueda en ${selectedApp.name}`}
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
