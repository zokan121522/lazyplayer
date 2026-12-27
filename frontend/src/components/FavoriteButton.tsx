import { useEffect, useState } from 'react';
import { api } from '../api/client';
import type { MediaType } from '../types/movie';

interface Props {
  mediaId: number;
  favorite: boolean;
  kind: MediaType;
  className?: string;
}

/** Heart toggle for favorites. Optimistic update + notifies Home to refresh rows. */
export default function FavoriteButton({
  mediaId,
  favorite,
  kind,
  className,
}: Props) {
  const [active, setActive] = useState(favorite);

  // Keep in sync when the parent refreshes (same title may appear in many rows).
  useEffect(() => {
    setActive(favorite);
  }, [favorite]);

  const onToggle = async (event: React.MouseEvent<HTMLButtonElement>) => {
    event.preventDefault();
    event.stopPropagation();
    const next = !active;
    setActive(next); // optimistic
    try {
      if (kind === 'movie') {
        await api.setMovieFavorite(mediaId, next);
      } else {
        await api.setSeriesFavorite(mediaId, next);
      }
      window.dispatchEvent(new Event('lazyplayer:favorites'));
    } catch {
      setActive(!next); // revert on failure
    }
  };

  return (
    <button
      type="button"
      className={`favorite-btn${active ? ' favorite-btn--active' : ''}${
        className ? ` ${className}` : ''
      }`}
      onClick={(event) => void onToggle(event)}
      aria-label={active ? 'Quitar de favoritos' : 'Añadir a favoritos'}
      aria-pressed={active}
      title={active ? 'Quitar de favoritos' : 'Añadir a favoritos'}
    >
      <span aria-hidden="true">{active ? '♥' : '♡'}</span>
    </button>
  );
}
