import { Link } from 'react-router';
import type { DownloadCategory, YoutubeDownload } from '../types/movie';
import { formatDuration, placeholderHue } from '../utils/format';

const STATUS_LABELS: Record<YoutubeDownload['status'], string> = {
  pending: 'Pendiente en cola',
  downloading: 'Descargando…',
  ready: 'Listo',
  failed: 'Error',
};

interface Props {
  download: YoutubeDownload;
  category: DownloadCategory | null;
  categories: DownloadCategory[];
  onRemove: (download: YoutubeDownload) => void;
  onAssign: (downloadId: number, categoryId: number | null) => void;
  onRetry: (download: YoutubeDownload) => void;
}

/** Netflix-style card for a YouTube download (16:9, hover-expand). */
export default function DownloadCard({
  download,
  category,
  categories,
  onRemove,
  onAssign,
  onRetry,
}: Props) {
  const hue = placeholderHue(download.id);
  const placeholder =
    download.thumbnail_url == null
      ? {
          backgroundImage: `linear-gradient(150deg, hsl(${hue} 42% 20%) 0%, hsl(${hue} 55% 10%) 80%)`,
        }
      : undefined;

  return (
    <article className="download-card">
      <div className="download-card__media" style={placeholder}>
        {download.thumbnail_url && (
          <img src={download.thumbnail_url} alt={download.title} loading="lazy" />
        )}
        <div className="download-card__shade" />
        {category && (
          <span
            className="download-card__badge"
            style={{ background: category.color ?? 'var(--muted)' }}
          >
            {category.name}
          </span>
        )}
        {download.status === 'downloading' && (
          <>
            <div className="download-card__progress">
              <div
                className="download-card__progress-bar"
                style={{ width: `${download.progress_percent}%` }}
              />
            </div>
            <span className="download-card__progress-label">
              {download.progress_percent}%
            </span>
          </>
        )}
        {download.status === 'ready' && download.watch_percent > 0 && (
          <div className="download-card__watch">
            <div
              className="download-card__watch-bar"
              style={{ width: `${download.watch_percent}%` }}
            />
          </div>
        )}
        <div className="download-card__meta">
          <h3 className="download-card__name">{download.title}</h3>
          <p className="download-card__sub">
            {[download.uploader, formatDuration(download.duration_sec)]
              .filter(Boolean)
              .join(' · ') || 'YouTube'}
          </p>
          <p className="download-card__status">
            {STATUS_LABELS[download.status]}
            {download.status === 'downloading' &&
              ` ${download.progress_percent}%`}
            {download.status === 'ready' && ' ✓'}
            {download.status === 'failed' && ' ✗'}
            {' · '}
            {download.quality}
          </p>
          {download.error && (
            <p className="download-card__error">{download.error}</p>
          )}
          <div className="download-card__actions">
            {download.status === 'ready' && (
              <Link
                className="download-card__action download-card__action--play"
                to={`/watch/download/${download.id}`}
                aria-label="Reproducir"
                title="Reproducir"
              >
                ▶
              </Link>
            )}
            {download.status !== 'ready' && (
              <button
                className="download-card__action download-card__action--retry"
                type="button"
                onClick={() => onRetry(download)}
                aria-label={
                  download.status === 'failed' ? 'Reintentar' : 'Reanudar'
                }
                title={
                  download.status === 'failed'
                    ? 'Reintentar descarga'
                    : 'Reanudar descarga'
                }
              >
                ↻
              </button>
            )}
            <select
              className="download-card__category"
              aria-label="Mover de categoría"
              value={category?.id ?? ''}
              onChange={(e) =>
                onAssign(
                  download.id,
                  e.target.value === '' ? null : Number(e.target.value),
                )
              }
            >
              <option value="">Sin categoría</option>
              {categories.map((option) => (
                <option key={option.id} value={option.id}>
                  {option.name}
                </option>
              ))}
            </select>
            <button
              className="download-card__action download-card__action--delete"
              type="button"
              onClick={() => onRemove(download)}
              aria-label="Borrar"
              title="Borrar"
            >
              ✕
            </button>
          </div>
        </div>
      </div>
    </article>
  );
}
