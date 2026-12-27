import { useState } from 'react';
import { api, type DeletionKind, type DeletionSizes } from '../api/client';

const gb = (bytes: number) =>
  `${(bytes / 1024 ** 3).toLocaleString('es-ES', { maximumFractionDigits: 1 })} GB`;

const LABELS: Record<DeletionKind, string> = {
  movies: 'Borrar película',
  episodes: 'Borrar capítulo',
  series: 'Borrar serie entera',
};

interface Props {
  id: number;
  title: string;
  kind?: DeletionKind;
  onDeleted: () => void;
}

/** Bin button plus the "are you sure?" panel. */
export default function DeleteMovie({ id, title, kind = 'movies', onDeleted }: Props) {
  const [sizes, setSizes] = useState<DeletionSizes | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Los errores llegan como «409 motivo»: se enseña solo el motivo.
  const reason = (err: unknown) =>
    err instanceof Error ? err.message.replace(/^\d{3} /, '') : 'No se pudo borrar.';

  const ask = async () => {
    setError(null);
    try {
      setSizes(await api.deletionSizes(kind, id));
    } catch (err) {
      setError(reason(err));
    }
  };

  const confirm = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.deleteForGood(kind, id);
      onDeleted();
    } catch (err) {
      setError(reason(err));
      setBusy(false);
    }
  };

  const extra = sizes && sizes.original_bytes > 0
    ? `, el original guardado de la conversión (${gb(sizes.original_bytes)})`
    : '';

  return (
    <>
      {!sizes && (
        <button type="button" className={`btn btn--ghost btn--danger${kind === 'episodes' ? ' btn--sm' : ''}`}
          onClick={() => void ask()} aria-label={LABELS[kind]} title={LABELS[kind]}>
          🗑{kind === 'series' && ' Borrar serie entera'}
        </button>
      )}
      {sizes && (
        <div className="delete-confirm" role="alertdialog" aria-label="Confirmar borrado">
          <strong>¿Borrar «{title}» para siempre?</strong>
          <p>
            {kind === 'movies' &&
              `Se borrará el vídeo (${gb(sizes.video_bytes)})${extra}, la carátula, el fondo, la descripción, el tráiler y su registro (favorito y por dónde ibas).`}
            {kind === 'episodes' &&
              `Se borrará el vídeo (${gb(sizes.video_bytes)})${extra} y por dónde ibas.`}
            {kind === 'series' &&
              `Se borrarán sus ${sizes.episodes} capítulos (${gb(sizes.video_bytes)})${extra}, la carátula, la descripción, el tráiler y tu registro.`}
          </p>
          <p>
            <b>No se puede deshacer.</b> Liberarás {gb(sizes.video_bytes + sizes.original_bytes)}.
          </p>
          <div className="page__actions">
            <button type="button" className="btn btn--ghost" disabled={busy} onClick={() => setSizes(null)}>
              Cancelar
            </button>
            <button type="button" className="btn delete-confirm__yes" disabled={busy} onClick={() => void confirm()}>
              {busy ? 'Borrando…' : 'Sí, borrar para siempre'}
            </button>
          </div>
        </div>
      )}
      {error && <p className="modal__error">{error}</p>}
    </>
  );
}
