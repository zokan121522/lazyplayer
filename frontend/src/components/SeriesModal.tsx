import { useEffect, useState } from 'react';
import { Link } from 'react-router';
import { api } from '../api/client';
import type { SeriesDetail } from '../types/movie';
import { formatDuration, formatTimestamp, placeholderHue } from '../utils/format';
import FavoriteButton from './FavoriteButton';
import TrailerModal from './TrailerModal';

interface Props {
  seriesId: number;
  onClose: () => void;
}

export default function SeriesModal({ seriesId, onClose }: Props) {
  const [series, setSeries] = useState<SeriesDetail | null>(null);
  const [activeSeason, setActiveSeason] = useState(1);
  const [showTrailer, setShowTrailer] = useState(false);

  useEffect(() => {
    api.getSeries(seriesId).then(setSeries).catch(() => setSeries(null));
  }, [seriesId]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  if (!series) return null;

  const hue = placeholderHue(series.id);
  const art = series.backdrop_url ?? series.poster_url;
  const hero = art
    ? { backgroundImage: `url(${art})` }
    : {
        backgroundImage: `linear-gradient(150deg, hsl(${hue} 42% 20%) 0%, hsl(${hue} 55% 10%) 80%)`,
      };

  const seasons = series.seasons;
  const season = seasons.find((s) => s.season_number === activeSeason) ?? seasons[0];

  return (
    <div className="modal" role="dialog" aria-modal="true" onClick={onClose}>
      <div className="modal__panel modal__panel--series" onClick={(event) => event.stopPropagation()}>
        <button className="modal__close" onClick={onClose} aria-label="Close">
          ✕
        </button>
        <div className="modal__hero" style={hero} />
        <div className="modal__body">
          <div className="modal__title-row">
            <h2 className="modal__title">{series.title}</h2>
            <FavoriteButton
              mediaId={series.id}
              favorite={series.is_favorite}
              kind="series"
            />
          </div>
          <p className="modal__meta">
            {series.year != null && <span>{series.year}</span>}
            {series.rating != null && <span>★ {series.rating.toFixed(1)}</span>}
            <span>{series.episode_count} episodes</span>
            {series.genres.length > 0 && <span>{series.genres.join(' · ')}</span>}
          </p>
          <p className="modal__overview">
            {series.overview || 'No overview available for this title yet.'}
          </p>
          {series.trailer_url && (
            <div className="modal__actions">
              <button
                type="button"
                className="btn btn--ghost"
                onClick={() => setShowTrailer(true)}
              >
                <span className="btn__icon">▷</span> Trailer
              </button>
            </div>
          )}
        </div>

        {seasons.length > 1 && (
          <div className="series-modal__tabs" role="tablist">
            {seasons.map((s) => (
              <button
                key={s.season_number}
                type="button"
                role="tab"
                aria-selected={s.season_number === season?.season_number}
                className={`series-modal__tab${
                  s.season_number === season?.season_number
                    ? ' series-modal__tab--active'
                    : ''
                }`}
                onClick={() => setActiveSeason(s.season_number)}
              >
                Season {s.season_number}
              </button>
            ))}
          </div>
        )}

        <ul className="series-modal__episodes">
          {season?.episodes.map((ep) => (
            <li key={ep.id} className="series-episode">
              <div className="series-episode__index">
                {ep.episode_number.toString().padStart(2, '0')}
              </div>
              <div className="series-episode__info">
                <h4 className="series-episode__title">
                  {ep.title}
                  {ep.duration_sec != null && (
                    <span className="series-episode__duration">
                      {formatDuration(ep.duration_sec)}
                    </span>
                  )}
                </h4>
                {ep.progress_percent > 0 && (
                  <div className="series-episode__progress">
                    <div
                      className="series-episode__progress-bar"
                      style={{ width: `${ep.progress_percent}%` }}
                    />
                  </div>
                )}
              </div>
              <div className="series-episode__actions">
                <Link
                  to={`/watch/episode/${ep.id}`}
                  className="btn btn--play btn--sm"
                >
                  <span className="btn__icon">▶</span>
                  {ep.progress_percent > 0
                    ? `Resume ${formatTimestamp(ep.progress_sec)}`
                    : 'Play'}
                </Link>
              </div>
            </li>
          ))}
        </ul>
      </div>
      {showTrailer && series.trailer_url && (
        <TrailerModal
          url={series.trailer_url}
          trailerStatus={series.trailer_status}
          localUrl={api.trailerUrl('series', series.id)}
          title={series.title}
          onClose={() => setShowTrailer(false)}
        />
      )}
    </div>
  );
}
