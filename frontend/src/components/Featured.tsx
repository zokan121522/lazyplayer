import type { FavoriteItem } from '../types/movie';
import PreviewCard from './PreviewCard';

interface Props {
  item: FavoriteItem;
  /** Chosen on arrival, not pointed at. */
  featured: boolean;
  /** False while a sheet is open over it, so two trailers never sound. */
  playing: boolean;
  next?: string;
  onEnded?: () => void;
}

/** The fixed screen on top: the trailer of whatever poster was last pointed at. */
export default function Featured({ item, featured, playing, next, onEnded }: Props) {
  return (
    <section className="screen">
      <PreviewCard
        key={`${item.media_type}${item.id}`}
        item={item}
        playing={playing}
        flag={featured ? 'DESTACADA' : undefined}
        next={next}
        onEnded={onEnded}
      />
    </section>
  );
}
