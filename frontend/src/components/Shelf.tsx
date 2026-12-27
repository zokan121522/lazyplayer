import { useEffect, useRef } from 'react';
import type { FavoriteItem } from '../types/movie';
import PosterCard, { hovers } from './PosterCard';
import ResumeCard from './ResumeCard';

export type ShelfKind = 'posters' | 'resume' | 'ranked';

interface Props {
  id: string;
  title: string;
  kind: ShelfKind;
  items: FavoriteItem[];
  /** The one on the screen, as `movie7` or `series3`. */
  shown: string | null;
  onPreview: (key: string) => void;
  /** Set when the screen moved on by itself to this row's next trailer. */
  follow: string | null;
}

/** One category as a carousel. */
export default function Shelf({ id, title, kind, items, shown, onPreview, follow }: Props) {
  const scrollerRef = useRef<HTMLDivElement>(null);

  // Slide the row, never the page, so the marked poster stays in sight.
  useEffect(() => {
    const scroller = scrollerRef.current;
    const poster = follow ? scroller?.querySelector('.poster--on') : null;
    if (!scroller || !poster) return;
    const view = scroller.getBoundingClientRect();
    const card = poster.getBoundingClientRect();
    if (card.left >= view.left && card.right <= view.right) return;
    scroller.scrollBy({ left: card.left - view.left - 40, behavior: 'smooth' });
  }, [follow]);

  const scroll = (direction: 1 | -1) => {
    const scroller = scrollerRef.current;
    scroller?.scrollBy({ left: direction * scroller.clientWidth * 0.85, behavior: 'smooth' });
  };

  return (
    <section className="shelf" id={id}>
      <h2 className="shelf__title">{title}</h2>
      <div className="shelf__wrap">
        <button
          type="button"
          className="shelf__arrow shelf__arrow--left"
          aria-label="Desplazar a la izquierda"
          onClick={() => scroll(-1)}
        >
          ‹
        </button>
        <div className={`shelf__scroller shelf__scroller--${kind}`} ref={scrollerRef}>
          {items.map((item, index) => {
            const key = `${item.media_type}${item.id}`;
            if (kind === 'resume') {
              return (
                <div key={key} onMouseEnter={() => hovers() && onPreview(key)}>
                  <ResumeCard item={item} />
                </div>
              );
            }
            const poster = (
              <PosterCard key={key} item={item} active={key === shown} onPreview={() => onPreview(key)} />
            );
            if (kind !== 'ranked') return poster;
            return (
              <div className="ranked" key={key}>
                <span className="ranked__number">{index + 1}</span>
                {poster}
              </div>
            );
          })}
        </div>
        <button
          type="button"
          className="shelf__arrow shelf__arrow--right"
          aria-label="Desplazar a la derecha"
          onClick={() => scroll(1)}
        >
          ›
        </button>
      </div>
    </section>
  );
}
