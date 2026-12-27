import { useEffect, useState } from 'react';
import { useParams } from 'react-router';
import { api } from '../api/client';
import Player from '../components/Player';
import type { Movie } from '../types/movie';

export default function Watch() {
  const { id } = useParams<{ id: string }>();
  const [movie, setMovie] = useState<Movie | null>(null);

  useEffect(() => {
    if (!id) return;
    api
      .getMovie(Number(id))
      .then(setMovie)
      .catch(() => setMovie(null));
  }, [id]);

  if (!movie) {
    return <p className="player__loading">Cargando el reproductor…</p>;
  }

  const finished =
    movie.duration_sec !== null && movie.progress_percent >= 95;

  return (
    <Player
      title={movie.title}
      src={api.streamUrl(movie.id)}
      hlsSrc={api.streamHlsUrl(movie.id)}
      directOnly={movie.streamable_direct}
      hlsReady={movie.hls_ready}
      resumeSec={!finished ? movie.progress_sec : 0}
      save={(currentTime, duration) =>
        void api.saveProgress(movie.id, currentTime, duration)
      }
    />
  );
}
