import { Link, useNavigate } from 'react-router';
import type { Series } from '../types/movie';
import { formatTimestamp, placeholderHue } from '../utils/format';
import FavoriteButton from './FavoriteButton';

interface Props {
  series: Series;
}

export default function SeriesCard({ series }: Props) {
  const hue = placeholderHue(series.id);
  const navigate = useNavigate();
  const art = series.poster_url ?? series.backdrop_url;
  const placeholder =
    art == null
      ? {
          backgroundImage: `linear-gradient(150deg, hsl(${hue} 42% 20%) 0%, hsl(${hue} 55% 10%) 80%)`,
        }
      : undefined;
  const cont = series.continue_episode;
  const label =
    cont != null
      ? `S${cont.season_number}E${cont.episode_number} · ${formatTimestamp(cont.progress_sec)}`
      : null;

  const resume = (event: { preventDefault: () => void; stopPropagation: () => void }) => {
    event.preventDefault();
    event.stopPropagation();
    if (cont) navigate(`/watch/episode/${cont.id}`);
  };

  return (
    <Link to={`/series/${series.id}`} className="series-card">
      <div className="series-card__media" style={placeholder}>
        {art && <img src={art} alt={series.title} loading="lazy" />}
        <div className="series-card__shade" />
        <FavoriteButton
          mediaId={series.id}
          favorite={series.is_favorite}
          kind="series"
          className="series-card__favorite"
        />
        {cont != null && cont.progress_percent > 0 && (
          <div className="series-card__progress">
            <div
              className="series-card__progress-bar"
              style={{ width: `${cont.progress_percent}%` }}
            />
          </div>
        )}
        <div className="series-card__meta">
          <h3 className="series-card__name">{series.title}</h3>
          <p className="series-card__sub">
            {[series.year, `${series.episode_count} episodes`]
              .filter(Boolean)
              .join(' · ') || series.title}
          </p>
          <div className="series-card__actions">
            {cont != null && (
              <span
                className="series-card__resume"
                role="button"
                tabIndex={0}
                aria-label={`Resume ${label}`}
                onClick={resume}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' || event.key === ' ') {
                    event.preventDefault();
                    event.stopPropagation();
                    if (cont) navigate(`/watch/episode/${cont.id}`);
                  }
                }}
              >
                <span className="btn__icon">▶</span> {label}
              </span>
            )}
            <span
              className="series-card__action series-card__action--info"
              aria-hidden="true"
            >
              ⓘ
            </span>
          </div>
        </div>
      </div>
    </Link>
  );
}
