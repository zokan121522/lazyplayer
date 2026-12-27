import { useState } from 'react';

const VISIBLE = 6;

interface Props {
  categories: { id: string; title: string }[];
  active: string | null;
  onPick: (id: string) => void;
}

/** The floating category bar: six buttons and the rest under "Más". */
export default function Chips({ categories, active, onPick }: Props) {
  const [open, setOpen] = useState(false);
  const current = active ?? categories[0]?.id;
  const rest = categories.slice(VISIBLE);

  const chip = (category: { id: string; title: string }) => (
    <button
      key={category.id}
      type="button"
      className={`chip${current === category.id ? ' chip--on' : ''}`}
      onClick={() => {
        setOpen(false);
        onPick(category.id);
      }}
    >
      {category.title}
    </button>
  );

  return (
    <nav className="home__chips" aria-label="Categorías">
      <div className="home__chips-strip">{categories.slice(0, VISIBLE).map(chip)}</div>
      {rest.length > 0 && (
        <div className="more" onMouseLeave={() => setOpen(false)}>
          <button
            type="button"
            className={`chip${rest.some((c) => c.id === current) ? ' chip--on' : ''}`}
            aria-expanded={open}
            onClick={() => setOpen(!open)}
          >
            Más ▾
          </button>
          {open && <div className="more__menu">{rest.map(chip)}</div>}
        </div>
      )}
    </nav>
  );
}
