import { useEffect, useState } from 'react';
import { Link } from 'react-router';
import { api } from '../api/client';
import type { Movie } from '../types/movie';
import {
  formatDuration,
  formatTimestamp,
  placeholderHue,
} from '../utils/format';
import DeleteMovie from './DeleteMovie';
import FavoriteButton from './FavoriteButton';
import TrailerModal from './TrailerModal';
import TrailerView from './TrailerView';
interface Props {
  movie: Movie;
  onClose: () => void;
}

const CONVERT_LABEL: Record<Movie['conversion_status'], string> = {
  idle: 'Convertir a MP4',
  queued: 'En cola…',
  running: 'Convirtiendo…',
  done: 'Convertido',
  failed: 'Reintentar conversión',
};

const POLL_MS = 2000;

export default function MovieModal({ movie, onClose }: Props) {
  const [movieState, setMovieState] = useState(movie);
  const [showTrailer, setShowTrailer] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  // Poll while the background conversion is queued/running so the badge,
  // playability and final format stay in sync once the worker finishes.
  const busy =
    movieState.conversion_status === 'queued' ||
    movieState.conversion_status === 'running';
  useEffect(() => {
    if (!busy) return;
    const timer = window.setInterval(async () => {
      try {
        setMovieState(await api.getMovie(movieState.id));
      } catch {
        // Transient network hiccup — the next tick retries.
      }
    }, POLL_MS);
    return () => window.clearInterval(timer);
  }, [busy, movieState.id]);

  async function handleConvert() {
    setError(null);
    try {
      await api.convertMovie(movieState.id);
      setConfirming(false);
      // Refresh immediately so the queued/running state renders, then the
      // interval above keeps polling until the conversion settles.
      setMovieState(await api.getMovie(movieState.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'La conversión falló');
    }
  }

  const hue = placeholderHue(movie.id);
  const art = movie.poster_url ?? movie.backdrop_url;
  const hero = art
    ? { backgroundImage: `url(${art})` }
    : {
        backgroundImage: `linear-gradient(150deg, hsl(${hue} 42% 20%) 0%, hsl(${hue} 55% 10%) 80%)`,
      };
  const format = movieState.format?.toUpperCase();
  const formatTone = movieState.convertible ? 'badge--convert' : 'badge--ready';
  const convertLabel =
    movieState.conversion_status === 'running'
      ? `Convirtiendo… ${Math.round(movieState.conversion_progress ?? 0)}%`
      : CONVERT_LABEL[movieState.conversion_status];

  return (
    <div className="modal" role="dialog" aria-modal="true" onClick={onClose}>
      <div className="modal__panel" onClick={(event) => event.stopPropagation()}>
        <button className="modal__close" onClick={onClose} aria-label="Cerrar">
          ✕
        </button>
        {movie.trailer_status === 'ready' ? (
          <div className="ficha__trailer">
            <TrailerView kind="movie" id={movie.id} image={movie.backdrop_url} play={!showTrailer} />
          </div>
        ) : (
          movie.backdrop_url && (
            <div className="ficha__backdrop" style={{ backgroundImage: `url(${movie.backdrop_url})` }} />
          )
        )}
        <div className="ficha">
        <div className="ficha__poster" style={hero}>
          {movie.progress_percent > 0 && (
            <div className="modal__progress">
              <div
                className="modal__progress-bar"
                style={{ width: `${movie.progress_percent}%` }}
              />
            </div>
          )}
        </div>
        <div className="modal__body">
          <div className="modal__title-row">
            <h2 className="modal__title">{movie.title}</h2>
            <FavoriteButton
              mediaId={movie.id}
              favorite={movie.is_favorite}
              kind="movie"
            />
          </div>
          <p className="modal__meta">
            {movie.year != null && <span>{movie.year}</span>}
            {movie.rating != null && <span>★ {movie.rating.toFixed(1)}</span>}
            {formatDuration(movie.duration_sec) && (
              <span>{formatDuration(movie.duration_sec)}</span>
            )}
            {movie.genres.length > 0 && (
              <span>{movie.genres.join(' · ')}</span>
            )}
            {format && <span className={`badge ${formatTone}`}>{format}</span>}
          </p>
          <p className="modal__overview">
            {movie.overview || 'Aún no hay descripción para este título.'}
          </p>
          {error && <p className="modal__error">{error}</p>}
          {movieState.conversion_status === 'failed' &&
            movieState.conversion_error && (
              <p className="modal__error modal__error--muted">
                {movieState.conversion_error}
              </p>
            )}
          <div className="modal__actions">
            <Link to={`/watch/${movie.id}`} className="btn btn--play">
              <span className="btn__icon">▶</span> Reproducir
            </Link>
            {movie.progress_percent > 0 && (
              <Link to={`/watch/${movie.id}`} className="btn btn--ghost">
                Continuar en{formatTimestamp(movie.progress_sec)}
              </Link>
            )}
            {movie.trailer_url && (
              <button
                type="button"
                className="btn btn--ghost"
                onClick={() => setShowTrailer(true)}
              >
                <span className="btn__icon">▷</span>{' '}
                {movie.trailer_status === 'ready' ? 'Tráiler en grande' : 'Tráiler'}
              </button>
            )}
            {movieState.convertible && !confirming && (
              <button
                type="button"
                className="btn btn--primary"
                disabled={busy || movieState.conversion_status === 'done'}
                onClick={() => setConfirming(true)}
              >
                <span className="btn__icon">⇄</span>{' '}
                {convertLabel}
              </button>
            )}
            {movieState.convertible && confirming && (
              <div className="modal__confirm">
                <span className="modal__confirm-text">
                  Se eliminará el archivo original al terminar.
                </span>
                <button
                  type="button"
                  className="btn btn--primary"
                  disabled={busy}
                  onClick={handleConvert}
                >
                  Convertir
                </button>
                <button
                  type="button"
                  className="btn btn--ghost"
                  onClick={() => setConfirming(false)}
                >
                  Cancelar
                </button>
              </div>
            )}
            <DeleteMovie
              id={movie.id}
              title={movie.title}
              onDeleted={() => {
                // La portada vuelve a cargar el catálogo con este aviso.
                window.dispatchEvent(new Event('lazyplayer:favorites'));
                onClose();
              }}
            />
          </div>
          {movieState.conversion_status === 'running' && (
            <div className="modal__convert-progress">
              <div
                className="modal__convert-progress-track"
                role="progressbar"
                aria-valuenow={Math.round(movieState.conversion_progress ?? 0)}
                aria-valuemin={0}
                aria-valuemax={100}
              >
                <div
                  className="modal__convert-progress-bar"
                  style={{ width: `${movieState.conversion_progress ?? 0}%` }}
                />
              </div>
              <span className="modal__convert-progress-label">
                {Math.round(movieState.conversion_progress ?? 0)}%
              </span>
            </div>
          )}
        </div>
        </div>
      </div>
      {showTrailer && movie.trailer_url && (
        <TrailerModal
          url={movie.trailer_url}
          trailerStatus={movie.trailer_status}
          localUrl={api.trailerUrl('movie', movie.id)}
          title={movie.title}
          onClose={() => setShowTrailer(false)}
        />
      )}
    </div>
  );
}
