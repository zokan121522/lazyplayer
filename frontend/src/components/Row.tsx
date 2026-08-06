import { useRef } from 'react';
import type { Movie } from '../types/movie';
import MovieCard from './MovieCard';

interface Props {
  title: string;
  movies: Movie[];
}

export default function Row({ title, movies }: Props) {
  const scrollerRef = useRef<HTMLDivElement>(null);

  if (movies.length === 0) return null;

  const scroll = (direction: 1 | -1) => {
    const scroller = scrollerRef.current;
    if (!scroller) return;
    scroller.scrollBy({
      left: direction * scroller.clientWidth * 0.85,
      behavior: 'smooth',
    });
  };

  return (
    <section className="row">
      <h2 className="row__title">{title}</h2>
      <div className="row__wrap">
        <button
          className="row__arrow row__arrow--left"
          aria-label="Scroll left"
          onClick={() => scroll(-1)}
        >
          ‹
        </button>
        <div className="row__scroller" ref={scrollerRef}>
          {movies.map((movie) => (
            <MovieCard key={movie.id} movie={movie} />
          ))}
        </div>
        <button
          className="row__arrow row__arrow--right"
          aria-label="Scroll right"
          onClick={() => scroll(1)}
        >
          ›
        </button>
      </div>
    </section>
  );
}
