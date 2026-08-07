import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router';
import { api } from '../api/client';
import CategoryManager from '../components/CategoryManager';
import DownloadRow from '../components/DownloadRow';
import type { DownloadCategory, YoutubeDownload, YoutubeQuality } from '../types/movie';

const QUALITY_OPTIONS: { value: YoutubeQuality; label: string }[] = [
  { value: 'maxima', label: 'Máxima' },
  { value: '1080p', label: '1080p' },
  { value: '720p', label: '720p' },
  { value: '480p', label: '480p' },
  { value: 'minima', label: 'Mínima' },
];

const STATUS_LABELS: Record<YoutubeDownload['status'], string> = {
  pending: 'Pendiente en cola',
  downloading: 'Descargando…',
  ready: 'Listo',
  failed: 'Error',
};

export default function Downloads() {
  const [downloads, setDownloads] = useState<YoutubeDownload[]>([]);
  const [categories, setCategories] = useState<DownloadCategory[]>([]);
  const [url, setUrl] = useState('');
  const [quality, setQuality] = useState<YoutubeQuality>('maxima');
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  const refresh = () => {
    api
      .listYoutubeDownloads()
      .then(setDownloads)
      .catch(() => setError('No se pudo cargar la lista de descargas.'));
  };

  const refreshCategories = () => {
    api
      .listYoutubeCategories()
      .then(setCategories)
      .catch(() => setError('No se pudieron cargar las categorías.'));
  };

  const onCategoriesChanged = () => {
    refreshCategories();
    refresh();
  };

  useEffect(() => {
    refresh();
    refreshCategories();
  }, []);

  // Poll while any download is still in flight, so statuses update live.
  useEffect(() => {
    const inFlight = downloads.some(
      (d) => d.status === 'pending' || d.status === 'downloading',
    );
    if (!inFlight) return;
    const timer = window.setInterval(refresh, 3000);
    return () => window.clearInterval(timer);
  }, [downloads]);

  const categoryOf = (download: YoutubeDownload) =>
    categories.find((c) => c.id === download.category_id) ?? null;

  const uncategorized = downloads.filter((d) => d.category_id == null);
  const byCategory = categories.map((category) => ({
    category,
    downloads: downloads.filter((d) => d.category_id === category.id),
  }));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setCreating(true);
    setError(null);
    try {
      await api.createYoutubeDownload(url.trim(), quality);
      setUrl('');
      refresh();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'No se pudo iniciar la descarga.',
      );
    } finally {
      setCreating(false);
    }
  };

  const remove = async (download: YoutubeDownload) => {
    if (!window.confirm(`¿Eliminar "${download.title}"?`)) return;
    try {
      await api.deleteYoutubeDownload(download.id);
      refresh();
    } catch {
      setError('No se pudo eliminar la descarga.');
    }
  };

  const retry = async (download: YoutubeDownload) => {
    try {
      await api.retryYoutubeDownload(download.id);
      refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'No se pudo reanudar la descarga.',
      );
    }
  };

  const assignCategory = async (downloadId: number, categoryId: number | null) => {
    try {
      await api.assignYoutubeCategory(downloadId, categoryId);
      refresh();
    } catch {
      setError('No se pudo asignar la categoría.');
    }
  };

  return (
    <div
      className={
        categories.length > 0 ? 'downloads downloads--catalog' : 'downloads'
      }
    >
      <div className="downloads__header">
        <h1 className="downloads__title">Descargas de YouTube</h1>

        <form className="downloads__form" onSubmit={submit}>
          <input
            className="downloads__url"
            type="text"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="Pega aquí el enlace de YouTube…"
            required
          />
          <select
            className="downloads__quality"
            value={quality}
            onChange={(e) => setQuality(e.target.value as YoutubeQuality)}
          >
            {QUALITY_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
          <button
            className="btn btn--primary"
            type="submit"
            disabled={creating}
          >
            {creating ? 'Añadiendo…' : 'Descargar'}
          </button>
        </form>

        {error && <p className="downloads__error">{error}</p>}

        <CategoryManager categories={categories} onChanged={onCategoriesChanged} />
      </div>

      {categories.length === 0 ? (
        downloads.length === 0 ? (
          <p className="downloads__empty">Aún no hay descargas.</p>
        ) : (
          <ul className="downloads__list">
            {downloads.map((download) => (
              <li
                key={download.id}
                className={`downloads__item downloads__item--${download.status}`}
              >
                {download.thumbnail_url && (
                  <img
                    className="downloads__thumb"
                    src={download.thumbnail_url}
                    alt=""
                  />
                )}
                <div className="downloads__info">
                  <span className="downloads__name">{download.title}</span>
                  <span className="downloads__meta">
                    {download.uploader ?? 'YouTube'}
                  </span>
                  <span className="downloads__meta">
                    {STATUS_LABELS[download.status]} · {download.quality}
                  </span>
                  {download.status === 'downloading' && (
                    <span className="downloads__progress">
                      <span
                        className="downloads__progress-track"
                        role="progressbar"
                        aria-valuenow={download.progress_percent}
                        aria-valuemin={0}
                        aria-valuemax={100}
                      >
                        <span
                          className="downloads__progress-bar"
                          style={{ width: `${download.progress_percent}%` }}
                        />
                      </span>
                      <span className="downloads__progress-label">
                        {download.progress_percent}%
                      </span>
                    </span>
                  )}
                  {download.error && (
                    <span className="downloads__meta downloads__meta--error">
                      {download.error}
                    </span>
                  )}
                </div>
                <div className="downloads__actions">
                  {download.status === 'ready' && (
                    <Link
                      className="btn btn--ghost btn--sm"
                      to={`/watch/download/${download.id}`}
                    >
                      Reproducir
                    </Link>
                  )}
                  {download.status !== 'ready' && (
                    <button
                      className="btn btn--ghost btn--sm"
                      type="button"
                      onClick={() => void retry(download)}
                    >
                      {download.status === 'failed' ? 'Reintentar' : 'Reanudar'}
                    </button>
                  )}
                  <button
                    className="btn btn--ghost btn--sm"
                    type="button"
                    onClick={() => void remove(download)}
                  >
                    Borrar
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )
      ) : (
        <div className="home__rows">
          {byCategory.map(({ category, downloads: rows }) => (
            <DownloadRow
              key={category.id}
              title={category.name}
              color={category.color}
              downloads={rows}
              categories={categories}
              categoryOf={categoryOf}
              onRemove={remove}
              onAssign={assignCategory}
              onRetry={retry}
            />
          ))}
          <DownloadRow
            title="Sin categoría"
            downloads={uncategorized}
            categories={categories}
            categoryOf={categoryOf}
            onRemove={remove}
            onAssign={assignCategory}
            onRetry={retry}
          />
        </div>
      )}
    </div>
  );
}
