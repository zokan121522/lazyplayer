import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import Hls from 'hls.js';
import {
  attachRemotePlayer,
  CastCancelled,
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

const CAST_HINTS: Partial<Record<CastUiState, string>> = {
  unavailable: 'Para enviar a la tele, abre LazyPlayer en Chrome.',
  no_devices: 'No se encuentra ninguna tele en tu red.',
};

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

// iPhone/iPad (an iPad says it is a Mac, but has a touch screen). Every browser
// there is Safari underneath: no Cast, and no playback of the live transcode.
const IS_IOS =
  /iPhone|iPad|iPod/.test(navigator.userAgent) ||
  (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);

// Safari (Mac, iPhone, iPad) sends video to AirPlay TVs; it has no Cast SDK.
const HAS_AIRPLAY = 'webkitShowPlaybackTargetPicker' in HTMLMediaElement.prototype;
// AirPlay only works with the native player, so these never go through hls.js.
const NATIVE_HLS = IS_IOS || HAS_AIRPLAY;

const PREPARING ='Preparando la película para este aparato… Empezará cuando esté lista.';
const MISSING = 'Este archivo ya no está en el disco.';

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
  const [castMessage, setCastMessage] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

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

  // Safari tells whether there is any AirPlay TV around.
  const [airplayFound, setAirplayFound] = useState(false);
  const [airplayNote, setAirplayNote] = useState<string | null>(null);
  useEffect(() => {
    const video = videoRef.current;
    if (!HAS_AIRPLAY || !video) return;
    const onAvailability = (event: Event) => {
      const found = (event as Event & { availability?: string }).availability === 'available';
      setAirplayFound(found);
      if (found) setAirplayNote(null);
    };
    video.addEventListener('webkitplaybacktargetavailabilitychanged', onAvailability);
    return () =>
      video.removeEventListener('webkitplaybacktargetavailabilitychanged', onAvailability);
  }, []);

  const handleAirplayClick = () => {
    const video = videoRef.current as
      | (HTMLVideoElement & { webkitShowPlaybackTargetPicker?: () => void })
      | null;
    if (['localhost', '127.0.0.1'].includes(window.location.hostname)) {
      // The TV fetches the film itself and cannot reach "localhost".
      setAirplayNote('Para enviar a la tele, abre LazyPlayer con la dirección del Mac (192.168…), no con localhost.');
    } else if (!airplayFound) {
      setAirplayNote('No se encuentra ninguna tele en tu red.');
    }
    video?.webkitShowPlaybackTargetPicker?.();
  };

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
      if (!(video.duration > 0)) return; // nothing loaded: keep the saved position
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

    let retry: number | undefined;
    let gone = false;
    setNotice(null);

    // Native HLS (also keeps AirPlay working), once the playlist exists.
    const playWhenPrepared = async (url: string) => {
      let status = 0;
      try {
        status = (await fetch(url)).status;
      } catch {
        // network hiccup: try again
      }
      if (gone) return;
      if (status === 404) {
        setNotice(MISSING);
      } else if (status === 200) {
        setNotice(null);
        video.src = url;
        if (resumeSec > 0) video.addEventListener('loadedmetadata', applyResume);
        void video.play().catch(() => undefined);
      } else {
        setNotice(PREPARING);
        retry = window.setTimeout(() => void playWhenPrepared(url), 3000);
      }
    };

    // A file that disappeared from disk would otherwise be a silent black box.
    const onError = async () => {
      const response = await fetch(src, { headers: { Range: 'bytes=0-0' } }).catch(() => null);
      if (!gone && response?.status === 404) setNotice(MISSING);
    };
    video.addEventListener('error', onError);

    // Signal-driven source selection (issue #10): never block on HLS retries.
    // 1. directOnly → native playback (Range), like YouTube downloads, no HLS.
    // 2. iPhone/iPad → native HLS, waiting for it: they cannot play the live
    //    transcode.
    // 3. hlsReady → cached HLS playlist exists → seekable hls.js playback.
    // 4. otherwise → stream direct as a graceful fallback while the warm-up
    //    worker generates the cache in the background.
    if (directOnly) {
      playDirect();
    } else if (NATIVE_HLS && hlsSrc) {
      void playWhenPrepared(hlsSrc);
    } else if (hlsReady && hlsSrc) {
      attachHls(hlsSrc);
    } else {
      playDirect();
    }

    const interval = window.setInterval(doSave, SAVE_INTERVAL_MS);
    const onUnload = () => doSave();
    window.addEventListener('beforeunload', onUnload);

    return () => {
      gone = true;
      window.clearTimeout(retry);
      video.removeEventListener('error', onError);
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
    setCastMessage('Enviando a la tele…');
    try {
      const base = await getCastBaseUrl();
      // An MP4 goes as it is; anything else needs the HLS playlist, ready first.
      const useHls = !directOnly && !!hlsSrc;
      const target = useHls ? hlsSrc : src;
      if (useHls) {
        const manifest = await fetch(target);
        if (manifest.status === 503) {
          setCastMessage('La película aún se está preparando: prueba en unos minutos.');
          return;
        }
      }
      const url = new URL(target, base).href;
      const currentTime = video.currentTime;
      await castMedia({ url, hls: useHls, title, currentTime });
      setCastMessage(null);
    } catch (err) {
      if (err instanceof CastCancelled) {
        setCastMessage(null);
        return;
      }
      stopCast();
      setCastMessage('La tele no ha podido abrir el vídeo.');
    }
  };

  return (
    <div className={cinema ? 'player player--cinema' : 'player'}>
      {!cinema && (
        <>
          <div className="player__toolbar">
            <button className="player__back" onClick={() => navigate(-1)}>
              ← Volver
            </button>
            <div className="player__toolbar-right">
              {HAS_AIRPLAY && (
                <button
                  className="player__cast-btn"
                  type="button"
                  onClick={handleAirplayClick}
                  aria-label="Enviar a la tele (AirPlay)"
                  title="Enviar a la tele (AirPlay)"
                >
                  <svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor" aria-hidden="true">
                    <path d="M6 22h12l-6-6-6 6zM21 3H3c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h4v-2H3V5h18v12h-4v2h4c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2z" />
                  </svg>
                </button>
              )}
              {!NATIVE_HLS && <button
                className={
                  castState === 'casting'
                    ? 'player__cast-btn player__cast-btn--active'
                    : 'player__cast-btn'
                }
                type="button"
                onClick={() => void handleCastClick()}
                disabled={castState === 'unavailable' || castState === 'no_devices'}
                title={
                  castState === 'casting'
                    ? 'Detener Chromecast'
                    : (CAST_HINTS[castState] ?? 'Reproducir en Chromecast')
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
              </button>}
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
          {!NATIVE_HLS && (castMessage ?? CAST_HINTS[castState]) && (
            <p className="player__cast-note" role="status">
              {castMessage ?? CAST_HINTS[castState]}
            </p>
          )}
          {airplayNote && (
            <p className="player__cast-note" role="status">
              {airplayNote}
            </p>
          )}
          <h1 className="player__title">{title}</h1>
          {notice && (
            <p className="player__cast-note" role="status">
              {notice}
            </p>
          )}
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
