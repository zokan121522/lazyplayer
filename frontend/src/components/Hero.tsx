import { useState } from 'react';
import { Link } from 'react-router';
import { api } from '../api/client';
import type { Movie } from '../types/movie';
import { formatDuration, placeholderHue } from '../utils/format';
import TrailerModal from './TrailerModal';

interface Props {
  movie: Movie | null;
  onMoreInfo: () => void;
}

export default function Hero({ movie, onMoreInfo }: Props) {
  const [showTrailer, setShowTrailer] = useState(false);

  if (!movie) return null;

  const hue = placeholderHue(movie.id);
  const art = movie.backdrop_url
    ? `url(${movie.backdrop_url})`
    : `linear-gradient(160deg, hsl(${hue} 45% 16%) 0%, hsl(${hue} 55% 7%) 75%)`;

  return (
    <section
      className="hero"
      style={{
        backgroundImage: `linear-gradient(180deg, rgba(20,20,20,.35) 0%, rgba(20,20,20,.6) 55%, var(--bg) 100%), ${art}`,
      }}
    >
      <div className="hero__content">
        <p className="hero__flag">LazyPlayer Original</p>
        <h1 className="hero__title">{movie.title}</h1>
        <div className="hero__meta">
          {movie.year != null && <span>{movie.year}</span>}
          {movie.rating != null && <span>★ {movie.rating.toFixed(1)}</span>}
          {formatDuration(movie.duration_sec) && (
            <span>{formatDuration(movie.duration_sec)}</span>
          )}
        </div>
        {movie.overview && <p className="hero__overview">{movie.overview}</p>}
        <div className="hero__actions">
          <Link to={`/watch/${movie.id}`} className="btn btn--play">
            <span className="btn__icon">▶</span> Play
          </Link>
          {movie.trailer_url && (
            <button
              type="button"
              className="btn btn--ghost"
              onClick={() => setShowTrailer(true)}
            >
              <span className="btn__icon">▷</span> Trailer
            </button>
          )}
          <button className="btn btn--ghost" onClick={onMoreInfo}>
            <span className="btn__icon">ⓘ</span> More Info
          </button>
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
    </section>
  );
}
