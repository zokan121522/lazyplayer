import { useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import type { Movie } from '../types/movie';

interface Props {
  movie: Movie;
}

const SAVE_INTERVAL_MS = 5000;

export default function Player({ movie }: Props) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const navigate = useNavigate();

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;

    const save = () => {
      if (video.duration === 0) return;
      void api.saveProgress(
        movie.id,
        Math.floor(video.currentTime),
        Math.floor(video.duration),
      );
    };

    // Resume from saved position (skip when effectively finished)
    const finished = movie.duration_sec !== null && movie.progress_percent >= 95;
    if (movie.progress_sec > 0 && !finished) {
      video.currentTime = movie.progress_sec;
    }

    const interval = window.setInterval(save, SAVE_INTERVAL_MS);
    const onUnload = () => save();
    window.addEventListener('beforeunload', onUnload);

    return () => {
      window.clearInterval(interval);
      window.removeEventListener('beforeunload', onUnload);
      save();
    };
  }, [movie.id, movie.progress_sec, movie.duration_sec, movie.progress_percent]);

  return (
    <div className="player">
      <button className="player__back" onClick={() => navigate(-1)}>
        ← Back
      </button>
      <video
        ref={videoRef}
        className="player__video"
        src={api.streamUrl(movie.id)}
        controls
        autoPlay
        playsInline
      />
    </div>
  );
}
