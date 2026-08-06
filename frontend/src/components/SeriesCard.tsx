import { Link } from 'react-router';
import type { Series } from '../types/movie';
import { placeholderHue } from '../utils/format';
import FavoriteButton from './FavoriteButton';

interface Props {
  series: Series;
}

export default function SeriesCard({ series }: Props) {
  const hue = placeholderHue(series.id);
  const art = series.poster_url ?? series.backdrop_url;
  const placeholder =
    art == null
      ? {
          backgroundImage: `linear-gradient(150deg, hsl(${hue} 42% 20%) 0%, hsl(${hue} 55% 10%) 80%)`,
        }
      : undefined;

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
        <div className="series-card__meta">
          <h3 className="series-card__name">{series.title}</h3>
          <p className="series-card__sub">
            {[series.year, `${series.episode_count} episodes`]
              .filter(Boolean)
              .join(' · ') || series.title}
          </p>
          <div className="series-card__actions">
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
