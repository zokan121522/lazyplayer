/**
 * Google Cast (Chromecast) helper — Web Sender API.
 *
 * The SDK is loaded from index.html (cast_sender.js?loadCastFramework=1).
 * Everything here degrades gracefully when the SDK is unavailable (e.g. no
 * Chromecast on the network, or the script failed to load).
 */
import { api } from '../api/client';

export type CastUiState =
  | 'unavailable' // SDK not loaded (only Chrome has it)
  | 'no_devices' // SDK ready, no TV found on the network
  | 'idle' // SDK ready, not casting
  | 'connecting'
  | 'casting'
  | 'error';

export interface CastMediaArgs {
  /** Absolute URL the Chromecast will fetch (built from the LAN host). */
  url: string;
  /** HLS playlist (true) or a plain MP4 file (false). */
  hls: boolean;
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
function toUiState(state: cast.framework.CastState): CastUiState {
  if (state === cast.framework.CastState.CONNECTED) return 'casting';
  if (state === cast.framework.CastState.CONNECTING) return 'connecting';
  if (state === cast.framework.CastState.NO_DEVICES_AVAILABLE) return 'no_devices';
  return 'idle';
}

let configured = false;

/** Set up the Cast context once, as soon as the SDK is there. */
function configure(): void {
  const ctx = context();
  if (!ctx) return;
  if (!configured) {
    configured = true;
    ctx.setOptions({
      receiverApplicationId: chrome.cast.media.DEFAULT_MEDIA_RECEIVER_APP_ID,
      autoJoinPolicy: chrome.cast.AutoJoinPolicy.ORIGIN_SCOPED,
    });
    ctx.addEventListener(
      cast.framework.CastContextEventType.CAST_STATE_CHANGED,
      (event) => setState(toUiState(event.castState)),
    );
  }
  setState(toUiState(ctx.getCastState()));
}

/**
 * The SDK script loads async: configure now if it is already there, and also
 * from the callback it invokes when it arrives later.
 */
export function initCast(): void {
  if (typeof window === 'undefined') return;
  const existing = window.__onGCastApiAvailable;
  window.__onGCastApiAvailable = (loaded: boolean, errorInfo?: unknown) => {
    existing?.(loaded, errorInfo);
    if (loaded) configure();
    else setState('unavailable');
  };
  configure();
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

/** The user closed the device picker: nothing to report. */
export class CastCancelled extends Error {}

async function ensureSession(): Promise<chrome.cast.Session> {
  const ctx = context();
  if (!ctx) throw new Error('Cast SDK unavailable');
  let session = ctx.getCurrentSession();
  if (session) return session;
  try {
    session = await ctx.requestSession();
  } catch (err) {
    setState('idle');
    if (err === 'cancel') throw new CastCancelled();
    throw new Error('No se pudo conectar con la tele');
  }
  // The SDK resolves requestSession() with no value: read the session it created.
  const created = ctx.getCurrentSession();
  if (!created) throw new Error('No se pudo conectar con la tele');
  return created;
}

async function loadMedia(
  session: chrome.cast.Session,
  args: CastMediaArgs,
): Promise<void> {
  const mediaInfo = new chrome.cast.media.MediaInfo(
    args.url,
    args.hls ? 'application/vnd.apple.mpegurl' : 'video/mp4',
  );
  if (args.hls) {
    // Our HLS cache uses fragmented MP4; the receiver assumes MPEG-TS otherwise.
    mediaInfo.hlsSegmentFormat = 'fmp4';
    mediaInfo.hlsVideoSegmentFormat = 'fmp4';
  }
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
