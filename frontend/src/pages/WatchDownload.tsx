import { useEffect, useState } from 'react';
import { useParams } from 'react-router';
import { api } from '../api/client';
import Player from '../components/Player';
import { parseCheckpoints } from '../utils/checkpoints';
import type { YoutubeDownload } from '../types/movie';

export default function WatchDownload() {
  const { id } = useParams<{ id: string }>();
  const [download, setDownload] = useState<YoutubeDownload | null>(null);

  useEffect(() => {
    if (!id) return;
    api
      .getYoutubeDownload(Number(id))
      .then(setDownload)
      .catch(() => setDownload(null));
  }, [id]);

  if (!download) {
    return <p className="player__loading">Cargando el reproductor…</p>;
  }

  const finished =
    download.duration_sec !== null && download.watch_percent >= 95;

  return (
    <Player
      title={download.title}
      src={api.youtubeStreamUrl(download.id)}
      chapters={parseCheckpoints(download.description)}
      resumeSec={!finished ? download.watch_sec : 0}
      save={(currentTime, duration) =>
        void api.saveYoutubeProgress(download.id, currentTime, duration)
      }
    />
  );
}
