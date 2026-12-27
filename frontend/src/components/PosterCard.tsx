import { useEffect, useRef, type TouchEvent } from 'react';
import { Link } from 'react-router';
import type { FavoriteItem } from '../types/movie';
import { placeholderHue } from '../utils/format';
import { fichaUrl } from './PreviewCard';

const HOVER_DELAY_MS = 300; // crossing posters on the way elsewhere changes nothing
const HOLD_DELAY_MS = 500;

export const hovers = () => window.matchMedia('(hover: hover) and (min-width: 721px)').matches;

interface Props {
  item: FavoriteItem;
  /** Its trailer is the one on the screen. */
  active: boolean;
  onPreview: () => void;
}

/**
 * Just the poster. Pointing at it on a computer, or holding a finger on it,
 * puts its trailer on the screen on top.
 */
export default function PosterCard({ item, active, onPreview }: Props) {
  const timer = useRef<number | undefined>(undefined);
  const touch = useRef({ x: 0, y: 0, held: false, released: 0 });
  const art = item.poster_url ?? item.backdrop_url;
  const hue = placeholderHue(item.id);

  const cancel = () => window.clearTimeout(timer.current);

  useEffect(() => () => window.clearTimeout(timer.current), []);

  const onTouchStart = (event: TouchEvent<HTMLElement>) => {
    const { clientX: x, clientY: y } = event.touches[0];
    touch.current = { x, y, held: false, released: 0 };
    cancel();
    timer.current = window.setTimeout(() => {
      touch.current.held = true;
      onPreview();
    }, HOLD_DELAY_MS);
  };

  const onTouchMove = (event: TouchEvent<HTMLElement>) => {
    const { clientX, clientY } = event.touches[0];
    // A swipe along the row is not a long press.
    if (Math.abs(clientX - touch.current.x) > 10 || Math.abs(clientY - touch.current.y) > 10) cancel();
  };

  return (
    <article
      className={`poster${active ? ' poster--on' : ''}`}
      onMouseEnter={() => {
        if (!hovers()) return;
        cancel();
        timer.current = window.setTimeout(onPreview, HOVER_DELAY_MS);
      }}
      onMouseLeave={() => hovers() && cancel()}
      onTouchStart={onTouchStart}
      onTouchMove={onTouchMove}
      onTouchEnd={() => {
        if (touch.current.held) touch.current.released = Date.now();
        else cancel();
        touch.current.held = false;
      }}
      onTouchCancel={cancel}
      onClickCapture={(event) => {
        // Lifting the finger after a long press must not open the sheet.
        if (Date.now() - touch.current.released < 500) {
          event.preventDefault();
          event.stopPropagation();
        }
      }}
      onContextMenu={(event) => !hovers() && event.preventDefault()}
    >
      <Link
        to={fichaUrl(item)}
        className="poster__art"
        aria-label={item.title}
        draggable={false}
        style={art ? undefined : { background: `linear-gradient(150deg, hsl(${hue} 42% 24%), hsl(${hue} 55% 10%))` }}
      >
        {art ? <img src={art} alt="" loading="lazy" draggable={false} /> : <span>{item.title}</span>}
      </Link>
    </article>
  );
}
