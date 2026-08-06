import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { api } from '../api/client';
import type { Movie } from '../types/movie';

export default function MovieDetail() {
  const { id } = useParams<{ id: string }>();
  const [movie, setMovie] = useState<Movie | null>(null);

  useEffect(() => {
    if (!id) return;
    api
      .getMovie(Number(id))
      .then(setMovie)
      .catch(() => setMovie(null));
  }, [id]);

  if (!movie) {
    return <p className="detail__loading">Loading…</p>;
  }

  const backdrop = movie.backdrop_url
    ? {
        backgroundImage: `linear-gradient(rgba(20,20,20,.82), rgba(20,20,20,.96)), url(${movie.backdrop_url})`,
      }
    : undefined;

  return (
    <div className="detail" style={backdrop}>
      <div className="detail__body">
        {movie.poster_url && (
          <img className="detail__poster" src={movie.poster_url} alt={movie.title} />
        )}
        <div className="detail__info">
          <h1 className="detail__title">{movie.title}</h1>
          <p className="detail__meta">
            {movie.year != null && <span>{movie.year}</span>}
            {movie.rating != null && <span>★ {movie.rating.toFixed(1)}</span>}
            {movie.genres.length > 0 && <span>{movie.genres.join(' · ')}</span>}
          </p>
          <p className="detail__overview">{movie.overview}</p>
          <div className="detail__actions">
            <Link to={`/watch/${movie.id}`} className="btn btn--primary">
              ▶ Play
            </Link>
            <Link to="/" className="btn">
              ← Library
            </Link>
          </div>
          {movie.progress_percent > 0 && (
            <p className="detail__resume">
              Resume at {Math.floor(movie.progress_sec / 60)}:
              {String(movie.progress_sec % 60).padStart(2, '0')} (
              {movie.progress_percent}%)
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
