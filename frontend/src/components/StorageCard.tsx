import { useEffect, useState } from 'react';
import { api } from '../api/client';
import type { Storage } from '../api/client';

const COLORS: Record<string, string> = {
  'Películas': '#f07a55',
  Series: '#5b8def',
  Originales: '#d8b56a',
  Torrents: '#2dd4bf',
  'Caché y fichas': '#9b6bd6',
  'Otras cosas': '#6b7280',
};

const gb = (bytes: number) =>
  `${(bytes / 1024 ** 3).toLocaleString('es-ES', { maximumFractionDigits: 1 })} GB`;

export default function StorageCard() {
  const [storage, setStorage] = useState<Storage | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    api.getStorage().then(setStorage).catch(() => setFailed(true));
  }, []);

  return (
    <section className="settings__card settings__card--wide">
      <h2 className="settings__section">Almacenamiento</h2>
      {!storage && (
        <p className={failed ? 'settings__error' : 'settings__note'}>
          {failed ? 'No encuentro el disco: ¿está conectado?' : 'Calculando…'}
        </p>
      )}
      {storage && (
        <>
          <p className="storage__path">
            Ruta actual: <code>{storage.path}</code>
          </p>
          <div className="storage__bar" aria-hidden="true">
            {storage.parts.map((part) => (
              <span
                key={part.label}
                style={{
                  width: `${(part.bytes / storage.total) * 100}%`,
                  background: COLORS[part.label],
                }}
              />
            ))}
          </div>
          <ul className="storage__legend">
            {storage.parts.map((part) => (
              <li key={part.label}>
                <i style={{ background: COLORS[part.label] }} />
                {part.label} {gb(part.bytes)}
              </li>
            ))}
          </ul>
          <p className="settings__result">
            {gb(storage.used)} usados de {gb(storage.total)} · puedes ocupar {gb(storage.free)} más
          </p>
          <p className="settings__note">
            Para guardar en otra carpeta, usa el icono «Arrancar LazyPlayer» del Escritorio.
          </p>
        </>
      )}
    </section>
  );
}
