import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import Hls from 'hls.js';
import {
  formatChapterTime,
  getActiveChapterIndex,
  type Chapter,
} from '../utils/checkpoints';

interface Props {
  title: string;
  src: string;
  hlsSrc?: string;
  resumeSec?: number;
  chapters?: Chapter[];
  save: (currentTime: number, duration: number) => void;
}

const SAVE_INTERVAL_MS = 5000;
const HLS_RETRY_MS = 3000;
const HLS_MAX_RETRIES = 8;

export default function Player({
  title,
  src,
  hlsSrc,
  resumeSec = 0,
  chapters = [],
  save,
}: Props) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const activeChapterRef = useRef<HTMLButtonElement>(null);
  const navigate = useNavigate();
  const saveRef = useRef(save);
  saveRef.current = save;
  const [activeChapter, setActiveChapter] = useState(-1);

  useEffect(() => {
    activeChapterRef.current?.scrollIntoView({ block: 'nearest' });
  }, [activeChapter]);

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;

    let cancelled = false;
    let hls: Hls | null = null;
    let attempts = 0;
    let hasResumed = false;

    const doSave = () => {
      if (video.duration === 0) return;
      saveRef.current(Math.floor(video.currentTime), Math.floor(video.duration));
    };

    const syncActiveChapter = () => {
      setActiveChapter(getActiveChapterIndex(chapters, video.currentTime));
    };
    video.addEventListener('timeupdate', syncActiveChapter);

    const applyResume = () => {
      if (resumeSec > 0 && !hasResumed && video.duration > 0) {
        hasResumed = true;
        video.currentTime = Math.min(resumeSec, video.duration - 1);
      }
    };

    const playDirect = () => {
      video.src = src;
      void video.play().catch(() => undefined);
      if (resumeSec > 0) {
        video.currentTime = resumeSec;
        video.addEventListener('loadedmetadata', applyResume);
      }
    };

    const attachHls = (url: string) => {
      if (Hls.isSupported()) {
        hls = new Hls();
        hls.on(Hls.Events.MANIFEST_PARSED, () => {
          applyResume();
          void video.play().catch(() => undefined);
        });
        hls.loadSource(url);
        hls.attachMedia(video);
      } else if (video.canPlayType('application/vnd.apple.mpegurl')) {
        video.src = url;
        if (resumeSec > 0) {
          video.addEventListener('loadedmetadata', applyResume);
        }
      } else {
        playDirect();
      }
    };

    const tryHls = () => {
      if (cancelled || !hlsSrc) {
        playDirect();
        return;
      }
      fetch(hlsSrc, { method: 'HEAD' })
        .then((resp) => {
          if (cancelled) return;
          if (resp.ok) {
            attachHls(hlsSrc!);
          } else if (resp.status === 503 && attempts < HLS_MAX_RETRIES) {
            attempts += 1;
            setTimeout(tryHls, HLS_RETRY_MS);
          } else {
            playDirect();
          }
        })
        .catch(() => {
          if (!cancelled) playDirect();
        });
    };

    tryHls();

    const interval = window.setInterval(doSave, SAVE_INTERVAL_MS);
    const onUnload = () => doSave();
    window.addEventListener('beforeunload', onUnload);

    return () => {
      cancelled = true;
      window.clearInterval(interval);
      window.removeEventListener('beforeunload', onUnload);
      video.removeEventListener('timeupdate', syncActiveChapter);
      hls?.destroy();
      doSave();
    };
  }, [src, hlsSrc, resumeSec]);

  return (
    <div className="player">
      <button className="player__back" onClick={() => navigate(-1)}>
        ← Back
      </button>
      <h1 className="player__title">{title}</h1>
      <video
        ref={videoRef}
        className="player__video"
        controls
        autoPlay
        playsInline
      />
      {chapters.length > 0 && (
        <div className="player__chapters">
          <h2 className="player__chapters-title">Capítulos</h2>
          <div className="player__chapters-list">
            {chapters.map((chapter, index) => (
              <button
                key={`${chapter.time}-${index}`}
                ref={activeChapter === index ? activeChapterRef : undefined}
                type="button"
                className={
                  activeChapter === index
                    ? 'player__chapter player__chapter--active'
                    : 'player__chapter'
                }
                onClick={() => {
                  const video = videoRef.current;
                  if (video) video.currentTime = chapter.time;
                }}
              >
                <span className="player__chapter-time">
                  {formatChapterTime(chapter.time)}
                </span>
                <span className="player__chapter-label">{chapter.label}</span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
