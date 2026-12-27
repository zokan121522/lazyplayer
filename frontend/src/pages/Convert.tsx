import { useEffect, useState } from 'react';

const PORT = 8795;

/** The converter listens on this Mac and its Tailscale address only. */
function converterUrl(): string | null {
  const host = window.location.hostname;
  if (host === 'localhost' || host === '127.0.0.1') return `http://127.0.0.1:${PORT}`;
  return host.startsWith('100.') ? `http://${host}:${PORT}` : null;
}

export default function Convert() {
  const url = converterUrl();
  const [state, setState] = useState<'checking' | 'on' | 'off'>('checking');
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!url) return;
    setState('checking');
    fetch(url, { mode: 'no-cors' })
      .then(() => setState('on'))
      .catch(() => setState('off'));
  }, [url, attempt]);

  return (
    <div className="convert">
      {!url && (
        <p className="convert__off">
          El conversor solo se puede usar en el Mac o por Tailscale, porque borra archivos.
        </p>
      )}
      {url && state === 'off' && (
        <div className="convert__off">
          <p>El conversor está apagado. Enciéndelo con «Arrancar LazyPlayer».</p>
          <button className="btn btn--primary" onClick={() => setAttempt(attempt + 1)}>
            Reintentar
          </button>
        </div>
      )}
      {url && state === 'on' && <iframe src={url} title="Convertir a MP4" />}
    </div>
  );
}
