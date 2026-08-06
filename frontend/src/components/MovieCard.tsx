import { Link } from 'react-router-dom';
import type { Movie } from '../types/movie';

interface Props {
  movie: Movie;
}

export default function MovieCard({ movie }: Props) {
  return (
    <Link to={`/movies/${movie.id}`} className="movie-card">
      <div className="movie-card__poster">
        {movie.poster_url ? (
          <img src={movie.poster_url} alt={movie.title} loading="lazy" />
        ) : (
          <div className="movie-card__placeholder">{movie.title}</div>
        )}
        {movie.progress_percent > 0 && (
          <div className="movie-card__progress">
            <div
              className="movie-card__progress-bar"
              style={{ width: `${movie.progress_percent}%` }}
            />
          </div>
        )}
      </div>
      <div className="movie-card__title">{movie.title}</div>
    </Link>
  );
}
