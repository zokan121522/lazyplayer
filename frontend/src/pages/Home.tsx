import { useCallback, useEffect, useState } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router';
import { api } from '../api/client';
import Hero from '../components/Hero';
import MovieModal from '../components/MovieModal';
import Row from '../components/Row';
import SeriesModal from '../components/SeriesModal';
import SeriesRow from '../components/SeriesRow';
import type { Movie, ScanResult, Series } from '../types/movie';

export default function Home() {
  const { id } = useParams<{ id: string }>();
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const [movies, setMovies] = useState<Movie[]>([]);
  const [series, setSeries] = useState<Series[]>([]);
  const [continueWatching, setContinueWatching] = useState<Movie[]>([]);
  const [featured, setFeatured] = useState<Movie | null>(null);
  const [modalMovie, setModalMovie] = useState<Movie | null>(null);
  const [modalSeries, setModalSeries] = useState<number | null>(null);
  const [scanResult, setScanResult] = useState<ScanResult | null>(null);
  const [scanning, setScanning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api.listMovies().then(setMovies).catch(() => setMovies([]));
    api
      .continueWatching()
      .then(setContinueWatching)
      .catch(() => setContinueWatching([]));
    api.listSeries().then(setSeries).catch(() => setSeries([]));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (continueWatching.length > 0) setFeatured(continueWatching[0]);
    else if (movies.length > 0) setFeatured(movies[0]);
  }, [continueWatching, movies]);

  useEffect(() => {
    if (!id) {
      setModalMovie(null);
      setModalSeries(null);
      return;
    }
    // Series route opens the series modal; movie routes open the movie modal.
    if (pathname.startsWith('/series/')) {
      setModalMovie(null);
      setModalSeries(Number(id));
      return;
    }
    const movie = movies.find((m) => m.id === Number(id));
    if (movie) {
      setModalMovie(movie);
      return;
    }
    api
      .getMovie(Number(id))
      .then(setModalMovie)
      .catch(() => setModalMovie(null));
  }, [id, movies, pathname]);

  const closeModal = () => navigate('/');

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
      <Hero
        movie={featured}
        onMoreInfo={() => featured && navigate(`/movies/${featured.id}`)}
      />
      <div className="home__rows">
        <Row title="Continue watching" movies={continueWatching} />
        <Row title="Your library" movies={movies} />
        <SeriesRow title="Series" series={series} />
      </div>
      {movies.length === 0 && series.length === 0 && (
        <p className="home__empty">
          Drop a movie or series into the watch folder, then scan the library.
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
            Scanned {scanResult.scanned} movies · {scanResult.series} series ·{' '}
            {scanResult.created} new · {scanResult.updated} updated ·{' '}
            {scanResult.episodes_created} episodes
          </p>
        )}
        {error && <p className="home__error">{error}</p>}
      </div>
      {modalMovie && (
        <MovieModal movie={modalMovie} onClose={closeModal} />
      )}
      {modalSeries !== null && (
        <SeriesModal seriesId={modalSeries} onClose={closeModal} />
      )}
    </div>
  );
}
