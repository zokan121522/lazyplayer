import { useRef } from 'react';
import type { DownloadCategory, YoutubeDownload } from '../types/movie';
import DownloadCard from './DownloadCard';

interface Props {
  title: string;
  color?: string | null;
  downloads: YoutubeDownload[];
  categories: DownloadCategory[];
  categoryOf: (download: YoutubeDownload) => DownloadCategory | null;
  onRemove: (download: YoutubeDownload) => void;
  onAssign: (downloadId: number, categoryId: number | null) => void;
  onRetry: (download: YoutubeDownload) => void;
}

/** Netflix-style horizontal row of YouTube download cards. */
export default function DownloadRow({
  title,
  color,
  downloads,
  categories,
  categoryOf,
  onRemove,
  onAssign,
  onRetry,
}: Props) {
  const scrollerRef = useRef<HTMLDivElement>(null);

  if (downloads.length === 0) return null;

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
      <h2 className="row__title">
        {color && (
          <span
            className="row__dot"
            style={{ background: color }}
            aria-hidden="true"
          />
        )}
        {title}
      </h2>
      <div className="row__wrap">
        <button
          className="row__arrow row__arrow--left"
          aria-label="Desplazar a la izquierda"
          onClick={() => scroll(-1)}
        >
          ‹
        </button>
        <div className="row__scroller" ref={scrollerRef}>
          {downloads.map((download) => (
            <DownloadCard
              key={download.id}
              download={download}
              category={categoryOf(download)}
              categories={categories}
              onRemove={onRemove}
              onAssign={onAssign}
              onRetry={onRetry}
            />
          ))}
        </div>
        <button
          className="row__arrow row__arrow--right"
          aria-label="Desplazar a la derecha"
          onClick={() => scroll(1)}
        >
          ›
        </button>
      </div>
    </section>
  );
}
