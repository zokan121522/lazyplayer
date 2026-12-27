import { useEffect, useRef, useState } from 'react';
import { api } from '../api/client';

const SOUND_KEY = 'lazyplayer_trailer_sound';

const clock = (seconds: number) =>
  `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`;

interface Props {
  kind: 'movie' | 'series';
  id: number;
  /** Shown while there is no video. */
  image: string | null;
  play: boolean;
  /** What comes after it; without it the trailer repeats. */
  onEnded?: () => void;
}

/** A trailer that starts on its own, muted until asked, with its seek bar. */
export default function TrailerView({ kind, id, image, play, onEnded }: Props) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [sound, setSound] = useState(() => localStorage.getItem(SOUND_KEY) === '1');
  const [paused, setPaused] = useState(false);
  const [time, setTime] = useState(0);
  const [duration, setDuration] = useState(0);

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;
    video.muted = localStorage.getItem(SOUND_KEY) !== '1';
    video.play().catch((error: unknown) => {
      // The browser only lets sound start after a click on the page.
      if (error instanceof DOMException && error.name === 'NotAllowedError') {
        setSound(false);
        video.muted = true;
        void video.play().catch(() => setPaused(true));
      }
    });
  }, [play]);

  const toggleSound = () => {
    localStorage.setItem(SOUND_KEY, sound ? '0' : '1');
    if (videoRef.current) videoRef.current.muted = sound;
    setSound(!sound);
  };

  const togglePause = () => {
    const video = videoRef.current;
    if (!video) return;
    if (video.paused) void video.play();
    else video.pause();
  };

  const seek = (seconds: number) => {
    if (videoRef.current) videoRef.current.currentTime = seconds;
    setTime(seconds);
  };

  return (
    <div className="trailer" style={!play && image ? { backgroundImage: `url(${image})` } : undefined}>
      {play && (
        <>
          <video
            ref={videoRef}
            src={api.trailerUrl(kind, id)}
            poster={image ?? undefined}
            loop={!onEnded}
            onEnded={onEnded}
            playsInline
            onClick={togglePause}
            onPlay={() => setPaused(false)}
            onPause={() => setPaused(true)}
            onTimeUpdate={(event) => setTime(event.currentTarget.currentTime)}
            onDurationChange={(event) => setDuration(event.currentTarget.duration || 0)}
          />
          <div className="trailer__bar">
            <button type="button" aria-label={paused ? 'Reproducir' : 'Pausar'} onClick={togglePause}>
              {paused ? '▶' : '❚❚'}
            </button>
            <span>{clock(time)}</span>
            <input
              type="range"
              min={0}
              max={duration || 1}
              step={0.1}
              value={time}
              aria-label="Avance del tráiler"
              onChange={(event) => seek(Number(event.target.value))}
            />
            <span>{clock(duration)}</span>
            <button
              type="button"
              className="trailer__sound"
              aria-label={sound ? 'Quitar la voz' : 'Poner la voz'}
              aria-pressed={sound}
              onClick={toggleSound}
            >
              {sound ? '🔊' : '🔇'}
            </button>
          </div>
        </>
      )}
    </div>
  );
}
