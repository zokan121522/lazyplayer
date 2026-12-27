import { useCallback, useEffect, useMemo, useState } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router';
import { api } from '../api/client';
import Chips from '../components/Chips';
import Featured from '../components/Featured';
import MovieModal from '../components/MovieModal';
import SeriesModal from '../components/SeriesModal';
import Shelf, { type ShelfKind } from '../components/Shelf';
import type {
  FavoritesResponse,
  FavoriteItem,
  Movie,
  ScanResult,
  Series,
} from '../types/movie';

const GENRE_ROW_LIMIT = 12;

export default function Home() {
  const { id } = useParams<{ id: string }>();
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const [movies, setMovies] = useState<Movie[]>([]);
  const [series, setSeries] = useState<Series[]>([]);
  const [continueWatching, setContinueWatching] = useState<Movie[]>([]);
  const [favorites, setFavorites] = useState<FavoritesResponse>({
    movies: [],
    series: [],
  });
  const [chosen, setChosen] = useState<string | null>(null);
  // The poster on the screen, the row it was pointed at in, and whether it got there by itself.
  const [picked, setPicked] = useState<{ key: string; row: string; auto: boolean } | null>(null);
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
    api.getFavorites().then(setFavorites).catch(() => setFavorites({ movies: [], series: [] }));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Refetch when a favorite is toggled anywhere so hearts and rows stay in sync.
  useEffect(() => {
    const onFavoritesChanged = () => load();
    window.addEventListener('lazyplayer:favorites', onFavoritesChanged);
    return () =>
      window.removeEventListener('lazyplayer:favorites', onFavoritesChanged);
  }, [load]);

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

  const favoriteItems = useMemo<FavoriteItem[]>(
    () => [...favorites.movies, ...favorites.series],
    [favorites],
  );

  // Client-side genre rows (Netflix-style), most populated genres first.
  const genreRows = useMemo(() => {
    const byGenre = new Map<string, FavoriteItem[]>();
    for (const movie of movies) {
      for (const genre of movie.genres) {
        const list = byGenre.get(genre) ?? [];
        list.push({ ...movie, media_type: 'movie' });
        byGenre.set(genre, list);
      }
    }
    for (const item of series) {
      for (const genre of item.genres) {
        const list = byGenre.get(genre) ?? [];
        list.push({ ...item, media_type: 'series' });
        byGenre.set(genre, list);
      }
    }
    return [...byGenre.entries()]
      .map(([genre, items]) => ({ genre, items }))
      .sort((a, b) => b.items.length - a.items.length)
      .slice(0, GENRE_ROW_LIMIT);
  }, [movies, series]);

  const asMovies = (list: Movie[]): FavoriteItem[] =>
    list.map((movie) => ({ ...movie, media_type: 'movie' }));
  const asSeries = (list: Series[]): FavoriteItem[] =>
    list.map((item) => ({ ...item, media_type: 'series' }));

  // A different film on top on every visit: one with a trailer, if there is any.
  // The draw is made once, so reloading the lists (a heart) does not change it.
  const [luck] = useState(Math.random);
  const featuredKey = useMemo(() => {
    const withArt = movies.filter((movie) => movie.backdrop_url);
    const withTrailer = withArt.filter((movie) => movie.trailer_status === 'ready');
    const pool = withTrailer.length ? withTrailer : withArt;
    const movie = pool[Math.floor(luck * pool.length)];
    return movie ? `movie${movie.id}` : null;
  }, [movies, luck]);

  // Looked up by key so the heart on the screen follows the reloaded lists.
  const onScreenKey = picked?.key ?? featuredKey;
  const onScreen = [...asMovies(movies), ...asMovies(continueWatching), ...asSeries(series), ...favoriteItems].find(
    (item) => `${item.media_type}${item.id}` === onScreenKey,
  );

  const categories = [
    {
      title: 'Seguir viendo',
      kind: 'resume' as ShelfKind,
      items: [
        ...asMovies(continueWatching),
        ...asSeries(series.filter((s) => s.continue_episode?.progress_percent)),
      ],
    },
    // The library comes newest first.
    { title: 'Recién añadidas', kind: 'ranked' as ShelfKind, items: asMovies(movies.slice(0, 10)) },
    { title: 'Tu biblioteca', kind: 'posters' as ShelfKind, items: asMovies(movies) },
    { title: 'Series', kind: 'posters' as ShelfKind, items: asSeries(series) },
    { title: 'Favoritos', kind: 'posters' as ShelfKind, items: favoriteItems },
    ...genreRows.map(({ genre, items }) => ({ title: genre, kind: 'posters' as ShelfKind, items })),
  ]
    .filter((category) => category.items.length > 0)
    .map((category) => ({ ...category, id: `cat-${category.title.replace(/\s+/g, '-')}` }));

  // When a trailer ends, the next one of the same row that has a trailer; round again at the end.
  const row = categories.find((category) => category.id === (picked?.row ?? 'cat-Tu-biblioteca'));
  const at = row?.items.findIndex((item) => `${item.media_type}${item.id}` === onScreenKey) ?? -1;
  const following = row
    ? [...row.items.slice(at + 1), ...row.items.slice(0, Math.max(at, 0))].find(
        (item) => item.trailer_status === 'ready' && `${item.media_type}${item.id}` !== onScreenKey,
      )
    : undefined;
  const playNext =
    row && following
      ? () => setPicked({ key: `${following.media_type}${following.id}`, row: row.id, auto: true })
      : undefined;

  const goTo = (categoryId: string) => {
    setChosen(categoryId);
    document.getElementById(categoryId)?.scrollIntoView({ behavior: 'smooth' });
  };

  // The marked button follows the category under the floating bar.
  useEffect(() => {
    const follow = () => {
      const strip = document.querySelector<HTMLElement>('.home__chips');
      if (!strip) return;
      const line = strip.getBoundingClientRect().bottom + 40;
      let current: string | null = null;
      for (const shelf of document.querySelectorAll('.shelf')) {
        if (shelf.getBoundingClientRect().top <= line) current = shelf.id;
      }
      setChosen(current);
    };
    window.addEventListener('scroll', follow, { passive: true });
    return () => window.removeEventListener('scroll', follow);
  }, []);

  const closeModal = () => navigate('/');

  const onScan = async () => {
    setScanning(true);
    setError(null);
    try {
      const result = await api.scanLibrary();
      setScanResult(result);
      load();
    } catch {
      setError('El escaneo falló. ¿Está el servidor en marcha?');
    } finally {
      setScanning(false);
    }
  };

  return (
    <div className="home">
      <div className="home__top">
        {onScreen && (
          <Featured
            item={onScreen}
            featured={!picked}
            playing={!modalMovie && modalSeries === null}
            next={following?.title}
            onEnded={playNext}
          />
        )}
        <Chips categories={categories} active={chosen} onPick={goTo} />
      </div>
      <div className="home__shelves">
        {categories.map((category) => (
          <Shelf
            key={category.id}
            id={category.id}
            title={category.title}
            kind={category.kind}
            items={category.items}
            shown={onScreenKey}
            onPreview={(key) => setPicked({ key, row: category.id, auto: false })}
            follow={picked?.auto && picked.row === category.id ? picked.key : null}
          />
        ))}
      </div>
      {movies.length === 0 && series.length === 0 && (
        <p className="home__empty">
          Copia una película o serie en tu carpeta y después escanea la biblioteca.
        </p>
      )}
      <div className="home__actions">
        <button
          className="btn btn--primary"
          onClick={() => void onScan()}
          disabled={scanning}
        >
          {scanning ? 'Escaneando…' : 'Escanear biblioteca'}
        </button>
        {scanResult && (
          <p className="home__scan-result">
            Revisadas {scanResult.scanned} películas · {scanResult.series} series ·{' '}
            {scanResult.created} nuevas · {scanResult.updated} actualizadas ·{' '}
            {scanResult.episodes_created} episodios nuevos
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
