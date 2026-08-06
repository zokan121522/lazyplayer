import { useEffect } from 'react';
import { youtubeEmbedUrl } from '../utils/format';

interface Props {
  url: string;
  title: string;
  onClose: () => void;
}

export default function TrailerModal({ url, title, onClose }: Props) {
  const embedUrl = youtubeEmbedUrl(url);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  return (
    <div
      className="modal"
      role="dialog"
      aria-modal="true"
      onClick={(event) => {
        event.stopPropagation();
        onClose();
      }}
    >
      <div
        className="modal__panel modal__panel--trailer"
        onClick={(event) => event.stopPropagation()}
      >
        <button className="modal__close" onClick={onClose} aria-label="Close">
          ✕
        </button>
        {embedUrl ? (
          <iframe
            className="trailer-frame"
            src={embedUrl}
            title={`${title} — trailer`}
            allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
            allowFullScreen
          />
        ) : (
          <div className="trailer-frame trailer-frame--missing">
            <p>Trailer unavailable for this title.</p>
          </div>
        )}
      </div>
    </div>
  );
}
