import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import Hls from 'hls.js';
import {
  attachRemotePlayer,
  castMedia,
  getCastBaseUrl,
  getCastState,
  initCast,
  isCastActive,
  onCastState,
  stopCast,
  type CastUiState,
} from '../utils/cast';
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
  /** True when the browser decodes the file natively → stream direct, no HLS. */
  directOnly?: boolean;
  /** True when the cached HLS playlist is ready → seekable HLS playback. */
  hlsReady?: boolean;
}

const SAVE_INTERVAL_MS = 5000;

// Generous hls.js buffer so playback never stalls on slow local delivery:
// ~60s of forward media (up to 300s / 150MB), tolerant to segment holes.
const HLS_CONFIG = {
  maxBufferLength: 60,
  maxMaxBufferLength: 300,
  maxBufferSize: 150 * 1024 * 1024,
  maxBufferHole: 2,
  backBufferLength: 90,
  enableWorker: true,
};

export default function Player({
  title,
  src,
  hlsSrc,
  resumeSec = 0,
  chapters = [],
  save,
  directOnly = false,
  hlsReady = false,
}: Props) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const activeChapterRef = useRef<HTMLButtonElement>(null);
  const navigate = useNavigate();
  const saveRef = useRef(save);
  saveRef.current = save;
  const [activeChapter, setActiveChapter] = useState(-1);
  const [cinema, setCinema] = useState(false);
  const [castState, setCastState] = useState<CastUiState>('unavailable');

  // Remote (Chromecast) playback position getter + flag mirroring castState,
  // kept in refs so the save interval reads them without re-subscribing.
  const remoteTimeRef = useRef<() => number>(() => 0);
  const castActiveRef = useRef(false);
  const wasPlayingRef = useRef(false);

  useEffect(() => {
    activeChapterRef.current?.scrollIntoView({ block: 'nearest' });
  }, [activeChapter]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setCinema(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  // Cast SDK lifecycle: init once, mirror state changes into local UI.
  useEffect(() => {
    initCast();
    setCastState(getCastState());
    const unsubscribe = onCastState(setCastState);
    return () => unsubscribe();
  }, []);

  // When a cast session becomes active, pause the local element (the
  // Chromecast owns playback). When it ends, resume locally where the
  // remote player left off.
  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;
    const wasCasting = castActiveRef.current;
    castActiveRef.current = isCastActive();
    if (isCastActive() && !wasCasting) {
      wasPlayingRef.current = !video.paused;
      remoteTimeRef.current = attachRemotePlayer();
      video.pause();
    } else if (!isCastActive() && wasCasting) {
      saveRef.current(
        Math.floor(remoteTimeRef.current()),
        Math.floor(video.duration),
      );
      if (wasPlayingRef.current) {
        video.currentTime = Math.min(remoteTimeRef.current(), video.duration - 1);
        void video.play().catch(() => undefined);
      }
    }
  }, [castState]);

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;

    let hls: Hls | null = null;
    let hasResumed = false;

    const doSave = () => {
      if (castActiveRef.current) {
        const t = remoteTimeRef.current();
        const d = video.duration;
        if (t > 0 && d > 0) {
          saveRef.current(Math.floor(t), Math.floor(d));
        }
        return;
      }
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
        hls = new Hls(HLS_CONFIG);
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

    // Signal-driven source selection (issue #10): never block on HLS retries.
    // 1. directOnly → native playback (Range), like YouTube downloads, no HLS.
    // 2. hlsReady → cached HLS playlist exists → seekable hls.js playback.
    // 3. otherwise → stream direct as a graceful fallback while the warm-up
    //    worker generates the cache in the background.
    if (directOnly) {
      playDirect();
    } else if (hlsReady && hlsSrc) {
      attachHls(hlsSrc);
    } else {
      playDirect();
    }

    const interval = window.setInterval(doSave, SAVE_INTERVAL_MS);
    const onUnload = () => doSave();
    window.addEventListener('beforeunload', onUnload);

    return () => {
      window.clearInterval(interval);
      window.removeEventListener('beforeunload', onUnload);
      video.removeEventListener('timeupdate', syncActiveChapter);
      hls?.destroy();
      doSave();
    };
  }, [src, hlsSrc, resumeSec, directOnly, hlsReady]);

  const handleCastClick = async () => {
    const video = videoRef.current;
    if (!video) return;
    if (castState === 'casting' || castState === 'connecting') {
      stopCast();
      return;
    }
    try {
      const base = await getCastBaseUrl();
      const target = hlsSrc ?? src;
      const url = new URL(target, base).href;
      const currentTime = video.currentTime;
      await castMedia({ url, title, currentTime });
    } catch {
      setCastState('idle');
    }
  };

  return (
    <div className={cinema ? 'player player--cinema' : 'player'}>
      {!cinema && (
        <>
          <div className="player__toolbar">
            <button className="player__back" onClick={() => navigate(-1)}>
              ← Back
            </button>
            <div className="player__toolbar-right">
              <button
                className={
                  castState === 'casting'
                    ? 'player__cast-btn player__cast-btn--active'
                    : 'player__cast-btn'
                }
                type="button"
                onClick={() => void handleCastClick()}
                disabled={castState === 'unavailable'}
                title={
                  castState === 'casting'
                    ? 'Detener Chromecast'
                    : castState === 'unavailable'
                      ? 'Chromecast no disponible'
                      : 'Reproducir en Chromecast'
                }
              >
                <svg
                  viewBox="0 0 24 24"
                  width="20"
                  height="20"
                  fill="currentColor"
                  aria-hidden="true"
                >
                  <path d="M1 18v3h3c0-1.66-1.34-3-3-3zm0-4v2c2.76 0 5 2.24 5 5h2c0-3.87-3.13-7-7-7zm0-4v2c4.97 0 9 4.03 9 9h2c0-6.08-4.92-11-11-11zm20-7H3c-1.1 0-2 .9-2 2v3h2V5h18v14h-7v2h7c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2z" />
                </svg>
              </button>
              <button
                className="player__cinema-btn"
                type="button"
                onClick={() => setCinema(true)}
                title="Modo cine: solo la película (compartir pantalla)"
              >
                ⛶
              </button>
            </div>
          </div>
          <h1 className="player__title">{title}</h1>
        </>
      )}
      <video
        ref={videoRef}
        className={
          cinema ? 'player__video player__video--cinema' : 'player__video'
        }
        controls
        autoPlay
        playsInline
      />
      {cinema && (
        <button
          className="player__cinema-exit"
          type="button"
          onClick={() => setCinema(false)}
          title="Salir de modo cine (Esc)"
        >
          ✕
        </button>
      )}
      {!cinema && chapters.length > 0 && (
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
