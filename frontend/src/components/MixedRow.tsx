import { useRef } from 'react';
import type { FavoriteItem } from '../types/movie';
import MovieCard from './MovieCard';
import SeriesCard from './SeriesCard';

interface Props {
  title: string;
  items: FavoriteItem[];
}

/** Horizontal row that mixes movie and series cards (favorites, genres). */
export default function MixedRow({ title, items }: Props) {
  const scrollerRef = useRef<HTMLDivElement>(null);

  if (items.length === 0) return null;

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
          {items.map((item) =>
            item.media_type === 'movie' ? (
              <MovieCard key={`m${item.id}`} movie={item} />
            ) : (
              <SeriesCard key={`s${item.id}`} series={item} />
            ),
          )}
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
