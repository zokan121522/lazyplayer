import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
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
    return <p className="player__loading">Loading player…</p>;
  }
  return <Player movie={movie} />;
}
