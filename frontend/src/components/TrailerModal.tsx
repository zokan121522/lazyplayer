import { useEffect } from 'react';
import type { TrailerStatus } from '../types/movie';
import { youtubeEmbedUrl } from '../utils/format';

interface Props {
  /** YouTube watch URL used as fallback embed when the local trailer is not ready. */
  url: string | null;
  trailerStatus: TrailerStatus;
  /** Authenticated local trailer URL (from api.trailerUrl) played when status is 'ready'. */
  localUrl: string | null;
  title: string;
  onClose: () => void;
}

export default function TrailerModal({
  url,
  trailerStatus,
  localUrl,
  title,
  onClose,
}: Props) {
  const embedUrl = youtubeEmbedUrl(url);
  const playLocal = trailerStatus === 'ready' && localUrl != null;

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
        {playLocal ? (
          <video
            className="trailer-frame"
            src={localUrl}
            title={`${title} — trailer`}
            controls
            autoPlay
            playsInline
          />
        ) : embedUrl ? (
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
