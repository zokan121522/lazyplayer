import { useState, type FormEvent } from 'react';
import { api } from '../api/client';
import type { DownloadCategory } from '../types/movie';

const COLOR_OPTIONS = [
  '#e50914',
  '#f97316',
  '#eab308',
  '#22c55e',
  '#06b6d4',
  '#3b82f6',
  '#8b5cf6',
  '#ec4899',
];

interface Props {
  categories: DownloadCategory[];
  onChanged: () => void;
}

/** CRUD panel for YouTube download categories (create / rename / delete). */
export default function CategoryManager({ categories, onChanged }: Props) {
  const [name, setName] = useState('');
  const [color, setColor] = useState<string | null>(COLOR_OPTIONS[0]);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editName, setEditName] = useState('');
  const [editColor, setEditColor] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const create = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await api.createYoutubeCategory(name.trim(), color);
      setName('');
      setColor(COLOR_OPTIONS[0]);
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'No se pudo crear la categoría.');
    }
  };

  const startEdit = (category: DownloadCategory) => {
    setEditingId(category.id);
    setEditName(category.name);
    setEditColor(category.color ?? COLOR_OPTIONS[0]);
    setError(null);
  };

  const saveEdit = async (id: number) => {
    setError(null);
    try {
      await api.updateYoutubeCategory(id, editName.trim(), editColor);
      setEditingId(null);
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'No se pudo renombrar la categoría.');
    }
  };

  const remove = async (category: DownloadCategory) => {
    if (!window.confirm(`¿Eliminar la categoría "${category.name}"?`)) return;
    setError(null);
    try {
      await api.deleteYoutubeCategory(category.id);
      onChanged();
    } catch {
      setError('No se pudo eliminar la categoría.');
    }
  };

  return (
    <section className="categories">
      <h2 className="categories__title">Categorías</h2>

      <form className="categories__form" onSubmit={create}>
        <input
          className="categories__input"
          type="text"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Nueva categoría…"
          maxLength={100}
          required
        />
        <select
          className="categories__color"
          aria-label="Color"
          value={color ?? ''}
          onChange={(e) => setColor(e.target.value)}
        >
          {COLOR_OPTIONS.map((option) => (
            <option key={option} value={option}>
              {option}
            </option>
          ))}
        </select>
        <button className="btn btn--primary" type="submit">
          Crear
        </button>
      </form>

      {error && <p className="categories__error">{error}</p>}

      {categories.length === 0 ? (
        <p className="categories__empty">Sin categorías todavía.</p>
      ) : (
        <ul className="categories__list">
          {categories.map((category) => (
            <li key={category.id} className="categories__item">
              {editingId === category.id ? (
                <>
                  <input
                    className="categories__input"
                    type="text"
                    value={editName}
                    onChange={(e) => setEditName(e.target.value)}
                    maxLength={100}
                  />
                  <select
                    className="categories__color"
                    aria-label="Color"
                    value={editColor ?? ''}
                    onChange={(e) => setEditColor(e.target.value)}
                  >
                    {COLOR_OPTIONS.map((option) => (
                      <option key={option} value={option}>
                        {option}
                      </option>
                    ))}
                  </select>
                  <button
                    className="btn btn--ghost btn--sm"
                    type="button"
                    onClick={() => void saveEdit(category.id)}
                  >
                    Guardar
                  </button>
                  <button
                    className="btn btn--ghost btn--sm"
                    type="button"
                    onClick={() => setEditingId(null)}
                  >
                    Cancelar
                  </button>
                </>
              ) : (
                <>
                  <span
                    className="categories__dot"
                    style={{ background: category.color ?? 'var(--muted)' }}
                    aria-hidden="true"
                  />
                  <span className="categories__name">{category.name}</span>
                  <button
                    className="btn btn--ghost btn--sm"
                    type="button"
                    onClick={() => startEdit(category)}
                  >
                    Renombrar
                  </button>
                  <button
                    className="btn btn--ghost btn--sm"
                    type="button"
                    onClick={() => void remove(category)}
                  >
                    Borrar
                  </button>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
