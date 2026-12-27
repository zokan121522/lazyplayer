import { Link } from 'react-router';
import type { FavoriteItem } from '../types/movie';
import { formatDuration, placeholderHue } from '../utils/format';
import { fichaUrl, playUrl } from './PreviewCard';

/** Wide card for what is half watched: tap to resume. */
export default function ResumeCard({ item }: { item: FavoriteItem }) {
  const episode = item.media_type === 'series' ? item.continue_episode : null;
  const progress = item.media_type === 'movie' ? item : episode;
  const art = item.backdrop_url ?? item.poster_url;
  const hue = placeholderHue(item.id);
  const left = progress?.duration_sec
    ? formatDuration(progress.duration_sec - progress.progress_sec)
    : '';
  const detail = [
    episode && `T${episode.season_number} E${episode.episode_number}`,
    left && `quedan ${left}`,
  ]
    .filter(Boolean)
    .join(' · ');

  return (
    <article className="resume">
      <Link
        to={playUrl(item) ?? fichaUrl(item)}
        className="resume__art"
        aria-label={`Seguir viendo ${item.title}`}
        style={{
          backgroundImage: art
            ? `linear-gradient(transparent 40%, #000d), url(${art})`
            : `linear-gradient(150deg, hsl(${hue} 42% 24%), hsl(${hue} 55% 10%))`,
        }}
      >
        <span className="resume__title">▶ {item.title}</span>
        <span className="resume__detail">{detail}</span>
        <span className="resume__bar">
          <span style={{ width: `${progress?.progress_percent ?? 0}%` }} />
        </span>
      </Link>
      <Link to={fichaUrl(item)} className="resume__info" aria-label={`Información de ${item.title}`}>
        ⓘ
      </Link>
    </article>
  );
}
