import { useCallback, useEffect, useState } from 'react';
import { api } from '../api/client';
import Row from '../components/Row';
import type { Movie, ScanResult } from '../types/movie';

export default function Home() {
  const [movies, setMovies] = useState<Movie[]>([]);
  const [continueWatching, setContinueWatching] = useState<Movie[]>([]);
  const [scanResult, setScanResult] = useState<ScanResult | null>(null);
  const [scanning, setScanning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api
      .listMovies()
      .then(setMovies)
      .catch(() => setMovies([]));
    api
      .continueWatching()
      .then(setContinueWatching)
      .catch(() => setContinueWatching([]));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const onScan = async () => {
    setScanning(true);
    setError(null);
    try {
      const result = await api.scanLibrary();
      setScanResult(result);
      load();
    } catch {
      setError('Scan failed — is the backend running?');
    } finally {
      setScanning(false);
    }
  };

  return (
    <div className="home">
      <Row title="Continue watching" movies={continueWatching} />
      <Row title="Your library" movies={movies} />
      {movies.length === 0 && (
        <p className="home__empty">
          Drop a movie into the watch folder, then scan the library.
        </p>
      )}
      <div className="home__actions">
        <button
          className="btn btn--primary"
          onClick={() => void onScan()}
          disabled={scanning}
        >
          {scanning ? 'Scanning…' : 'Scan library'}
        </button>
        {scanResult && (
          <p className="home__scan-result">
            Scanned {scanResult.scanned} files · {scanResult.created} new ·{' '}
            {scanResult.updated} updated
          </p>
        )}
        {error && <p className="home__error">{error}</p>}
      </div>
    </div>
  );
}
