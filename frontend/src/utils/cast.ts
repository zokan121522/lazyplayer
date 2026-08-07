/**
 * Google Cast (Chromecast) helper — Web Sender API.
 *
 * The SDK is loaded from index.html (cast_sender.js?loadCastFramework=1).
 * Everything here degrades gracefully when the SDK is unavailable (e.g. no
 * Chromecast on the network, or the script failed to load).
 */
import { api } from '../api/client';

export type CastUiState =
  | 'unavailable' // SDK not loaded / no devices
  | 'idle' // SDK ready, not casting
  | 'connecting'
  | 'casting'
  | 'error';

export interface CastMediaArgs {
  /** Absolute URL the Chromecast will fetch (built from the LAN host). */
  url: string;
  title: string;
  /** Resume position in seconds (kept when starting a cast session). */
  currentTime?: number;
}

type StateListener = (state: CastUiState) => void;

let uiState: CastUiState = 'unavailable';
const listeners = new Set<StateListener>();

let remotePlayer: cast.framework.RemotePlayer | null = null;

function setState(state: CastUiState): void {
  if (uiState === state) return;
  uiState = state;
  listeners.forEach((listener) => listener(state));
}

export function onCastState(listener: StateListener): () => void {
  listeners.add(listener);
  listener(uiState);
  return () => listeners.delete(listener);
}

function sdkReady(): boolean {
  return (
    typeof window !== 'undefined' &&
    !!window.chrome &&
    !!window.chrome.cast &&
    !!window.chrome.cast.isAvailable &&
    typeof cast !== 'undefined' &&
    !!cast.framework
  );
}

function context(): cast.framework.CastContext | null {
  return sdkReady() ? cast.framework.CastContext.getInstance() : null;
}

/**
 * Register the global callback the SDK invokes once it loads, and
 * subscribe to cast-state changes (device discovery, connection, etc.).
 */
export function initCast(): void {
  if (typeof window === 'undefined') return;
  // The SDK script is loaded async, so it may have finished (and fired its
  // callback) before this module runs. Chain our handler onto whatever
  // callback is already set instead of only registering when undefined:
  // the SDK invokes __onGCastApiAvailable once it is ready, and our handler
  // must observe that event no matter when initCast() executes.
  const existing = window.__onGCastApiAvailable;
  window.__onGCastApiAvailable = (loaded: boolean, errorInfo?: unknown) => {
    existing?.(loaded, errorInfo);
    setState(loaded ? 'idle' : 'unavailable');
  };
  // SDK already loaded before initCast() ran → reflect that immediately.
  if (sdkReady()) {
    setState('idle');
  }
  const ctx = context();
  if (ctx) {
    ctx.setOptions({
      receiverApplicationId: chrome.cast.media.DEFAULT_MEDIA_RECEIVER_APP_ID,
      autoJoinPolicy: chrome.cast.AutoJoinPolicy.ORIGIN_SCOPED,
    });
    ctx.addEventListener(
      cast.framework.CastContextEventType.CAST_STATE_CHANGED,
      (event) => {
        const state = event.castState;
        if (state === cast.framework.CastState.CONNECTED) {
          setState('casting');
        } else if (state === cast.framework.CastState.CONNECTING) {
          setState('connecting');
        } else {
          setState('idle');
        }
      },
    );
  }
}

export function getCastState(): CastUiState {
  return uiState;
}

/** Fetch the LAN base URL the Chromecast must use (never localhost). */
export async function getCastBaseUrl(): Promise<string> {
  const host = await api.getCastHost();
  if (!host.base_url) throw new Error('LAN host unavailable');
  return host.base_url;
}

async function ensureSession(): Promise<chrome.cast.Session> {
  const ctx = context();
  if (!ctx) throw new Error('Cast SDK unavailable');
  let session = ctx.getCurrentSession();
  if (session) return session;
  try {
    session = await ctx.requestSession();
  } catch {
    setState('idle');
    throw new Error('No Chromecast selected');
  }
  return session;
}

async function loadMedia(
  session: chrome.cast.Session,
  args: CastMediaArgs,
): Promise<void> {
  const mediaInfo = new chrome.cast.media.MediaInfo(args.url, 'application/vnd.apple.mpegurl');
  mediaInfo.metadata = { metadataType: 0, title: args.title };
  const request = new chrome.cast.media.LoadRequest(mediaInfo);
  request.autoplay = true;
  if (args.currentTime != null && args.currentTime > 0) {
    request.currentTime = args.currentTime;
  }
  await session.loadMedia(request);
}

/**
 * Start casting `args.url` to the selected Chromecast. Pauses the local
 * media is NOT handled here — the caller (Player) does that so it can
 * resume the local element when casting ends.
 */
export async function castMedia(args: CastMediaArgs): Promise<void> {
  const session = await ensureSession();
  await loadMedia(session, args);
  setState('casting');
}

export function stopCast(): void {
  const ctx = context();
  if (ctx) ctx.endCurrentSession(true);
  setState('idle');
}

/**
 * Wire up the remote player controller so the local page can read the
 * Chromecast playback position (used by the Player's save interval).
 * Returns a getter for current time (0 when nothing is playing remotely).
 */
export function attachRemotePlayer(): () => number {
  if (!sdkReady()) return () => 0;
  if (!remotePlayer) {
    remotePlayer = new cast.framework.RemotePlayer();
    new cast.framework.RemotePlayerController(remotePlayer);
  }
  return () => remotePlayer?.mediaSession?.currentTime ?? 0;
}

export function isCastActive(): boolean {
  return uiState === 'casting';
}
