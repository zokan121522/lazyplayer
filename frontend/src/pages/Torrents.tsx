import { useCallback, useEffect, useState } from 'react';
import type { ChangeEvent, FormEvent } from 'react';
import { Link } from 'react-router';
import { api } from '../api/client';
import type { Torrent } from '../api/client';

const STATE_LABELS: Record<Torrent['state'], string> = {
  downloading: 'Descargando',
  waiting: 'Esperando a alguien que lo comparta',
  paused: 'En pausa',
  done: 'Terminado',
  no_space: 'No cabe en el disco: se ha detenido',
  error: 'Error en la descarga',
};

function size(bytes: number): string {
  const [value, unit] = bytes >= 1e9 ? [bytes / 1e9, 'GB'] : [bytes / 1e6, 'MB'];
  return `${value.toLocaleString('es-ES', { maximumFractionDigits: 1 })} ${unit}`;
}

function remaining(seconds: number): string {
  if (seconds < 60) return 'menos de 1 min';
  const minutes = Math.round(seconds / 60);
  return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

function toBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(',')[1] ?? '');
    reader.onerror = () => reject(new Error('No se pudo leer el archivo'));
    reader.readAsDataURL(file);
  });
}

export default function Torrents() {
  const [torrents, setTorrents] = useState<Torrent[]>([]);
  const [magnet, setMagnet] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Titles being added to the library, by hash: only their own buttons wait.
  const [adding, setAdding] = useState<Record<string, string>>({});

  const refresh = useCallback(async () => {
    try {
      setTorrents(await api.listTorrents());
      setListError(null);
    } catch (err) {
      setListError(err instanceof Error ? err.message : 'No se pudo cargar la lista.');
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), 2000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  const act = async (action: () => Promise<unknown>) => {
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      await action();
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'No se pudo completar.');
    } finally {
      setBusy(false);
    }
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void act(async () => {
      await api.addTorrent({ magnet });
      setMagnet('');
    });
  };

  const upload = (event: ChangeEvent<HTMLInputElement>) => {
    const input = event.target;
    const file = input.files?.[0];
    if (!file) return;
    void act(async () => {
      await api.addTorrent({ torrent_base64: await toBase64(file) });
    }).then(() => {
      input.value = '';
    });
  };

  const remove = (torrent: Torrent) => {
    if (!window.confirm(`¿Quitar "${torrent.name}" de la lista?`)) return;
    const files = window.confirm('¿Borrar también lo descargado? (Cancelar: se conserva)');
    void act(() => api.removeTorrent(torrent.hash, files));
  };

  const toLibrary = async (torrent: Torrent, kind: 'movie' | 'series') => {
    setError(null);
    setNotice(null);
    setAdding((current) => ({ ...current, [torrent.hash]: torrent.name }));
    try {
      const result = await api.torrentToLibrary(torrent.hash, kind);
      setNotice(result.warning ?? `«${result.name}» ya está en tu biblioteca.`);
    } catch (err) {
      const reason = err instanceof Error ? err.message : 'No se pudo completar.';
      setError(`«${torrent.name}»: ${reason}`);
    } finally {
      setAdding(({ [torrent.hash]: _done, ...rest }) => rest);
      await refresh();
    }
  };

  return (
    <div className="page">
      <h1>Torrents</h1>
      <p className="page__note">Descarga solo material que tengas derecho a descargar.</p>

      <form className="page__form" onSubmit={submit}>
        <input
          value={magnet}
          onChange={(e) => setMagnet(e.target.value)}
          placeholder="Pegar enlace magnet…"
          aria-label="Enlace magnet"
          required
        />
        <button className="btn btn--primary" type="submit" disabled={busy}>
          Añadir
        </button>
        <label className="btn btn--ghost">
          Subir .torrent
          <input type="file" accept=".torrent" onChange={upload} disabled={busy} hidden />
        </label>
      </form>

      {(error ?? listError) && <p className="page__error">{error ?? listError}</p>}
      {notice && (
        <p className="page__notice">
          {notice} <Link to="/">Ir a la biblioteca ▶</Link>
        </p>
      )}
      {Object.entries(adding).map(([hash, name]) => (
        <p key={hash} className="page__note" role="status">
          Añadiendo «{name}» a la biblioteca…
        </p>
      ))}
      {!listError && torrents.length === 0 && (
        <p className="page__note">Aún no hay descargas. Pega un enlace para empezar.</p>
      )}

      {torrents.map((t) => (
        <article key={t.hash} className="torrent">
          <header>
            <strong>{t.name}</strong>
            <span>{size(t.size_bytes)}</span>
          </header>
          <progress value={t.percent} max={100} />
          <p>
            {t.percent} % · {STATE_LABELS[t.state]}
            {t.state === 'downloading' &&
              ` · ↓ ${size(t.download_speed)}/s · ↑ ${size(t.upload_speed)}/s`}
            {t.eta_sec != null && ` · faltan ${remaining(t.eta_sec)}`}
          </p>
          <div className="page__actions">
            {t.state === 'done' && !adding[t.hash] && (
              <>
                <span>¿Qué es?</span>
                <button className="btn btn--primary" onClick={() => void toLibrary(t, 'movie')}>
                  Película
                </button>
                <button className="btn btn--primary" onClick={() => void toLibrary(t, 'series')}>
                  Serie
                </button>
              </>
            )}
            {adding[t.hash] && <span>Añadiendo…</span>}
            {(t.state === 'paused' || t.state === 'no_space' || t.state === 'error') && (
              <button className="btn btn--ghost" disabled={busy} onClick={() => void act(() => api.resumeTorrent(t.hash))}>
                Reanudar
              </button>
            )}
            {(t.state === 'downloading' || t.state === 'waiting') && (
              <button className="btn btn--ghost" disabled={busy} onClick={() => void act(() => api.pauseTorrent(t.hash))}>
                Pausar
              </button>
            )}
            <button className="btn btn--ghost" disabled={busy || !!adding[t.hash]} onClick={() => remove(t)}>
              Quitar
            </button>
          </div>
        </article>
      ))}
    </div>
  );
}
