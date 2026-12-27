import { useEffect, useState } from 'react';
import type { ChangeEvent, FormEvent } from 'react';
import { api } from '../api/client';
import type { WebLink } from '../api/client';

const THUMB_WIDTH = 480;

/** Shrink a screenshot to a small JPEG, so it weighs little in the database. */
async function toThumbnail(file: File): Promise<string> {
  const bitmap = await createImageBitmap(file); // rejects anything but an image
  const scale = Math.min(1, THUMB_WIDTH / bitmap.width);
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(bitmap.width * scale);
  // A very tall capture keeps its top, which is what identifies a page.
  canvas.height = Math.min(Math.round(bitmap.height * scale), THUMB_WIDTH);
  canvas.getContext('2d')!.drawImage(bitmap, 0, 0, canvas.width, Math.round(bitmap.height * scale));
  return canvas.toDataURL('image/jpeg', 0.8);
}

const host = (url: string) => (URL.canParse(url) ? new URL(url).host : url);

export default function Webs() {
  const [links, setLinks] = useState<WebLink[]>([]);
  const [name, setName] = useState('');
  const [url, setUrl] = useState('');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .listWebLinks()
      .then(setLinks)
      .catch(() => setError('No se pudieron cargar tus webs.'));
  }, []);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    api
      .addWebLink(name, url)
      .then((link) => {
        setLinks((current) => [...current, link]);
        setName('');
        setUrl('');
      })
      .catch(() => setError('Revisa el nombre y la dirección (debe empezar por https://).'));
  };

  const setThumbnail = async (link: WebLink, event: ChangeEvent<HTMLInputElement>) => {
    const input = event.target;
    const file = input.files?.[0];
    input.value = ''; // the same file can be chosen again
    if (!file) return;
    setError(null);
    let image: string;
    try {
      image = await toThumbnail(file);
    } catch {
      setError('Eso no parece una imagen.');
      return;
    }
    try {
      const saved = await api.setWebLinkThumbnail(link.id, image);
      setLinks((current) => current.map((l) => (l.id === saved.id ? saved : l)));
    } catch {
      setError('No se pudo guardar la captura.');
    }
  };

  const remove = (link: WebLink) => {
    if (!window.confirm(`¿Borrar "${link.name}"?`)) return;
    api
      .deleteWebLink(link.id)
      .then(() => setLinks((current) => current.filter((l) => l.id !== link.id)))
      .catch(() => setError('No se pudo borrar.'));
  };

  return (
    <div className="page page--wide">
      <h1>Mis webs</h1>
      <form className="page__form" onSubmit={submit}>
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Nombre" aria-label="Nombre" required />
        <input type="url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://…" aria-label="Dirección" required />
        <button className="btn btn--primary" type="submit">
          Añadir
        </button>
      </form>
      {error && <p className="page__error">{error}</p>}
      {links.length === 0 && <p className="page__note">Añade tu primera web.</p>}

      <ul className="webs">
        {links.map((link) => {
          const picker = (label: string, className: string) => (
            <label className={className}>
              {label}
              <input type="file" accept="image/png,image/jpeg,image/webp" hidden
                onChange={(e) => void setThumbnail(link, e)} />
            </label>
          );
          return (
            <li key={link.id} className="web">
              {link.thumbnail ? (
                <a href={link.url} target="_blank" rel="noopener noreferrer">
                  <img className="web__thumb" src={link.thumbnail} alt={`Abrir ${link.name}`} />
                </a>
              ) : (
                picker('＋ Poner captura', 'web__thumb web__thumb--empty')
              )}
              <strong>{link.name}</strong>
              <span className="page__note">{host(link.url)}</span>
              <div className="page__actions">
                <a className="btn btn--primary btn--sm" href={link.url} target="_blank" rel="noopener noreferrer">
                  Abrir ↗
                </a>
                {link.thumbnail && picker('Cambiar foto', 'btn btn--ghost btn--sm')}
                <button type="button" className="btn btn--ghost btn--sm" onClick={() => remove(link)}>
                  Borrar
                </button>
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
