import { useEffect, useRef } from 'react';
import { useNavigate } from 'react-router';

interface Props {
  title: string;
  src: string;
  resumeSec?: number;
  save: (currentTime: number, duration: number) => void;
}

const SAVE_INTERVAL_MS = 5000;

export default function Player({ title, src, resumeSec = 0, save }: Props) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const navigate = useNavigate();
  const saveRef = useRef(save);
  saveRef.current = save;

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;

    const doSave = () => {
      if (video.duration === 0) return;
      saveRef.current(Math.floor(video.currentTime), Math.floor(video.duration));
    };

    if (resumeSec > 0) {
      video.currentTime = resumeSec;
    }

    const interval = window.setInterval(doSave, SAVE_INTERVAL_MS);
    const onUnload = () => doSave();
    window.addEventListener('beforeunload', onUnload);

    return () => {
      window.clearInterval(interval);
      window.removeEventListener('beforeunload', onUnload);
      doSave();
    };
  }, [resumeSec]);

  return (
    <div className="player">
      <button className="player__back" onClick={() => navigate(-1)}>
        ← Back
      </button>
      <h1 className="player__title">{title}</h1>
      <video
        ref={videoRef}
        className="player__video"
        src={src}
        controls
        autoPlay
        playsInline
      />
    </div>
  );
}
