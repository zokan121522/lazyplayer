import type { Movie } from '../types/movie';
import MovieCard from './MovieCard';

interface Props {
  title: string;
  movies: Movie[];
}

export default function Row({ title, movies }: Props) {
  if (movies.length === 0) return null;
  return (
    <section className="row">
      <h2 className="row__title">{title}</h2>
      <div className="row__scroller">
        {movies.map((movie) => (
          <MovieCard key={movie.id} movie={movie} />
        ))}
      </div>
    </section>
  );
}
