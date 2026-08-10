import { Link } from 'react-router';
import type { Movie } from '../types/movie';
import { formatDuration, placeholderHue } from '../utils/format';
import FavoriteButton from './FavoriteButton';

interface Props {
  movie: Movie;
}

export default function MovieCard({ movie }: Props) {
  const hue = placeholderHue(movie.id);
  const art = movie.backdrop_url ?? movie.poster_url;
  const placeholder =
    art == null
      ? {
          backgroundImage: `linear-gradient(150deg, hsl(${hue} 42% 20%) 0%, hsl(${hue} 55% 10%) 80%)`,
        }
      : undefined;
  const format = movie.format?.toUpperCase();
  const formatTone = movie.convertible ? 'movie-card__format--convert' : 'movie-card__format--ready';

  return (
    <Link to={`/movies/${movie.id}`} className="movie-card">
      <div className="movie-card__media" style={placeholder}>
        {art && <img src={art} alt={movie.title} loading="lazy" />}
        <div className="movie-card__shade" />
        <FavoriteButton
          mediaId={movie.id}
          favorite={movie.is_favorite}
          kind="movie"
          className="movie-card__favorite"
        />
        {format && <span className={`movie-card__format ${formatTone}`}>{format}</span>}
        {movie.progress_percent > 0 && (
          <div className="movie-card__progress">
            <div
              className="movie-card__progress-bar"
              style={{ width: `${movie.progress_percent}%` }}
            />
          </div>
        )}
        <div className="movie-card__meta">
          <h3 className="movie-card__name">{movie.title}</h3>
          <p className="movie-card__sub">
            {[movie.year, formatDuration(movie.duration_sec)]
              .filter(Boolean)
              .join(' · ') || movie.title}
          </p>
          <div className="movie-card__actions">
            <span className="movie-card__action movie-card__action--play" aria-hidden="true">
              ▶
            </span>
            <span className="movie-card__action movie-card__action--info" aria-hidden="true">
              ⓘ
            </span>
          </div>
        </div>
      </div>
    </Link>
  );
}
