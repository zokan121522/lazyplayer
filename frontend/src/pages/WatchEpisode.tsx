import { useEffect, useState } from 'react';
import { useParams } from 'react-router';
import { api } from '../api/client';
import Player from '../components/Player';
import type { Episode } from '../types/movie';

export default function WatchEpisode() {
  const { id } = useParams<{ id: string }>();
  const [episode, setEpisode] = useState<Episode | null>(null);

  useEffect(() => {
    if (!id) return;
    api
      .getEpisode(Number(id))
      .then(setEpisode)
      .catch(() => setEpisode(null));
  }, [id]);

  if (!episode) {
    return <p className="player__loading">Cargando el reproductor…</p>;
  }

  const finished =
    episode.duration_sec !== null && episode.progress_percent >= 95;

  return (
    <Player
      title={`S${episode.season_number}E${episode.episode_number} · ${episode.title}`}
      src={api.episodeStreamUrl(episode.id)}
      hlsSrc={api.episodeStreamHlsUrl(episode.id)}
      directOnly={episode.streamable_direct}
      hlsReady={episode.hls_ready}
      resumeSec={!finished ? episode.progress_sec : 0}
      save={(currentTime, duration) =>
        void api.saveEpisodeProgress(episode.id, currentTime, duration)
      }
    />
  );
}
