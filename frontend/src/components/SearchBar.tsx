import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import { api } from '../api/client';
import type { SearchResponse } from '../types/movie';

const DEBOUNCE_MS = 300;

function SearchIcon() {
  return (
    <svg
      className="searchbar__icon"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <circle cx="11" cy="11" r="7" />
      <line x1="16.5" y1="16.5" x2="21" y2="21" />
    </svg>
  );
}

export default function SearchBar() {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<SearchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();

  // Debounce: fire the search a short while after the user stops typing.
  useEffect(() => {
    const trimmed = query.trim();
    if (!open || trimmed.length === 0) {
      setResults(null);
      setLoading(false);
      return;
    }
    setLoading(true);
    const timer = window.setTimeout(() => {
      api
        .search(trimmed)
        .then(setResults)
        .catch(() => setResults(null))
        .finally(() => setLoading(false));
    }, DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [query, open]);

  // Focus the input when the search expands; close on Escape / outside click.
  useEffect(() => {
    if (open) inputRef.current?.focus();
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') close();
    };
    const onPointerDown = (event: PointerEvent) => {
      if (!containerRef.current?.contains(event.target as Node)) close();
    };
    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('pointerdown', onPointerDown);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener('pointerdown', onPointerDown);
    };
  }, [open]);

  const close = () => {
    setOpen(false);
    setQuery('');
    setResults(null);
  };

  const goTo = (kind: 'movie' | 'series', id: number) => {
    close();
    navigate(kind === 'movie' ? `/movies/${id}` : `/series/${id}`);
  };

  const isEmpty = results && results.movies.length === 0 && results.series.length === 0;

  return (
    <div className="searchbar" ref={containerRef}>
      <button
        type="button"
        className="searchbar__toggle"
        aria-label="Buscar en la biblioteca"
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
      >
        <SearchIcon />
      </button>
      <div className={`searchbar__box${open ? ' searchbar__box--open' : ''}`}>
        <SearchIcon />
        <input
          onFocus={() => setOpen(true)}
          ref={inputRef}
          className="searchbar__input"
          type="text"
          placeholder="Títulos, series…"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
      </div>
      {open && query.trim() && (
        <div className="searchbar__results">
          {loading && <p className="searchbar__hint">Buscando…</p>}
          {!loading && isEmpty && (
            <p className="searchbar__hint">Sin resultados en tu biblioteca.</p>
          )}
          {!loading && results && results.movies.length > 0 && (
            <>
              <p className="searchbar__group">Películas</p>
              {results.movies.map((movie) => (
                <button
                  key={`movie-${movie.id}`}
                  type="button"
                  className="searchbar__result"
                  onClick={() => goTo('movie', movie.id)}
                >
                  <img
                    className="searchbar__thumb"
                    src={movie.poster_url ?? undefined}
                    alt=""
                  />
                  <span className="searchbar__result-title">
                    {movie.title}
                    {movie.year ? ` (${movie.year})` : ''}
                  </span>
                </button>
              ))}
            </>
          )}
          {!loading && results && results.series.length > 0 && (
            <>
              <p className="searchbar__group">Series</p>
              {results.series.map((series) => (
                <button
                  key={`series-${series.id}`}
                  type="button"
                  className="searchbar__result"
                  onClick={() => goTo('series', series.id)}
                >
                  <img
                    className="searchbar__thumb"
                    src={series.poster_url ?? undefined}
                    alt=""
                  />
                  <span className="searchbar__result-title">
                    {series.title}
                    {series.year ? ` (${series.year})` : ''}
                  </span>
                </button>
              ))}
            </>
          )}
        </div>
      )}
    </div>
  );
}
