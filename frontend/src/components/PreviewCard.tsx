import { Link } from 'react-router';
import type { FavoriteItem } from '../types/movie';
import { formatDuration } from '../utils/format';
import FavoriteButton from './FavoriteButton';
import TrailerView from './TrailerView';

export const fichaUrl = (item: FavoriteItem) =>
  item.media_type === 'movie' ? `/movies/${item.id}` : `/series/${item.id}`;

export const playUrl = (item: FavoriteItem) => {
  if (item.media_type === 'movie') return `/watch/${item.id}`;
  return item.continue_episode ? `/watch/episode/${item.continue_episode.id}` : null;
};

interface Props {
  item: FavoriteItem;
  playing: boolean;
  flag?: string;
  /** The trailer that follows this one in its row. */
  next?: string;
  onEnded?: () => void;
}

/** The trailer with the title, summary and buttons beside or under it. */
export default function PreviewCard({ item, playing, flag, next, onEnded }: Props) {
  const play = playUrl(item);

  return (
    <>
      <div className="preview__screen">
        <TrailerView
          kind={item.media_type}
          id={item.id}
          image={item.backdrop_url ?? item.poster_url}
          play={playing && item.trailer_status === 'ready'}
          onEnded={onEnded}
        />
      </div>
      <div className="preview__info">
        {flag && <p className="preview__flag">{flag}</p>}
        <Link to={fichaUrl(item)} className="preview__title">
          {item.title}
        </Link>
        <p className="preview__meta">
          {(item.media_type === 'movie'
            ? [item.year, formatDuration(item.duration_sec), item.genres[0]]
            : [item.year, `${item.episode_count} cap.`, item.genres[0]]
          )
            .filter(Boolean)
            .join(' · ')}
        </p>
        <p className="preview__summary">{item.overview}</p>
        <div className="preview__actions">
          {play && (
            <Link to={play} className="round round--play" aria-label={`Reproducir ${item.title}`}>
              ▶ Reproducir
            </Link>
          )}
          <Link to={fichaUrl(item)} className="round" aria-label={`Información de ${item.title}`}>
            ⓘ Ficha
          </Link>
          <FavoriteButton mediaId={item.id} favorite={item.is_favorite} kind={item.media_type} />
        </div>
        {next && <p className="preview__next">A continuación: <b>{next}</b> →</p>}
      </div>
    </>
  );
}
