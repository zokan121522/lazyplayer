import { useEffect, useState } from 'react';
import { Link } from 'react-router';
import { api } from '../api/client';
import type { Movie } from '../types/movie';
import {
  formatDuration,
  formatTimestamp,
  placeholderHue,
} from '../utils/format';
import FavoriteButton from './FavoriteButton';
import TrailerModal from './TrailerModal';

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
      setError(err instanceof Error ? err.message : 'Conversion failed');
    }
  }

  const hue = placeholderHue(movie.id);
  const art = movie.backdrop_url ?? movie.poster_url;
  const hero = art
    ? { backgroundImage: `url(${art})` }
    : {
        backgroundImage: `linear-gradient(150deg, hsl(${hue} 42% 20%) 0%, hsl(${hue} 55% 10%) 80%)`,
      };
  const format = movieState.format?.toUpperCase();
  const formatTone = movieState.convertible ? 'badge--convert' : 'badge--ready';

  return (
    <div className="modal" role="dialog" aria-modal="true" onClick={onClose}>
      <div className="modal__panel" onClick={(event) => event.stopPropagation()}>
        <button className="modal__close" onClick={onClose} aria-label="Close">
          ✕
        </button>
        <div className="modal__hero" style={hero}>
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
            {movie.overview || 'No overview available for this title yet.'}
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
              <span className="btn__icon">▶</span> Play
            </Link>
            {movie.progress_percent > 0 && (
              <Link to={`/watch/${movie.id}`} className="btn btn--ghost">
                Resume at {formatTimestamp(movie.progress_sec)}
              </Link>
            )}
            {movie.trailer_url && (
              <button
                type="button"
                className="btn btn--ghost"
                onClick={() => setShowTrailer(true)}
              >
                <span className="btn__icon">▷</span> Trailer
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
                {CONVERT_LABEL[movieState.conversion_status]}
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
