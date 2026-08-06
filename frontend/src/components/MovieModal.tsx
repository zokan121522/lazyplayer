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

export default function MovieModal({ movie, onClose }: Props) {
  const [showTrailer, setShowTrailer] = useState(false);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  const hue = placeholderHue(movie.id);
  const art = movie.backdrop_url ?? movie.poster_url;
  const hero = art
    ? { backgroundImage: `url(${art})` }
    : {
        backgroundImage: `linear-gradient(150deg, hsl(${hue} 42% 20%) 0%, hsl(${hue} 55% 10%) 80%)`,
      };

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
          </p>
          <p className="modal__overview">
            {movie.overview || 'No overview available for this title yet.'}
          </p>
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
