/**
 * Minimal ambient typings for the Google Cast Web Sender SDK, loaded from
 * cast_sender.js?loadCastFramework=1 in index.html. No npm package ships
 * these types, so only the surface we use is declared here.
 */

export {};

declare global {
  interface Window {
    __onGCastApiAvailable?: (
      loaded: boolean,
      errorInfo?: unknown,
    ) => void;
  }

  namespace chrome.cast {
    const isAvailable: boolean;

    enum ErrorCode {
      CANCEL = 'CANCEL',
      TIMEOUT = 'TIMEOUT',
    }

    class ApiConfig {
      constructor(
        sessionRequest: SessionRequest,
        sessionListener: (session: Session) => void,
        receiverListener: (availability: ReceiverAvailability) => void,
        opt_autoJoinPolicy?: AutoJoinPolicy,
      );
    }

    enum AutoJoinPolicy {
      ORIGIN_SCOPED = 'ORIGIN_SCOPED',
      TAB_AND_ORIGIN_SCOPED = 'TAB_AND_ORIGIN_SCOPED',
      PAGE_SCOPED = 'PAGE_SCOPED',
    }

    enum ReceiverAvailability {
      AVAILABLE = 'available',
      UNAVAILABLE = 'unavailable',
    }

    class SessionRequest {
      constructor(appId: string, capabilities?: unknown[]);
    }

    class Session {
      media: media.Media | null;
      addMediaListener(listener: (media: media.Media) => void): void;
      setReceiverVolumeLevel(level: number): void;
      loadMedia(loadRequest: media.LoadRequest): Promise<void>;
    }

    namespace media {
      const DEFAULT_MEDIA_RECEIVER_APP_ID: string;

      enum MediaCommand {
        PAUSE = 'pause',
        SEEK = 'seek',
      }

      class MediaInfo {
        contentId: string;
        contentType: string;
        metadata: object | null;
        hlsSegmentFormat?: string;
        hlsVideoSegmentFormat?: string;
        constructor(contentId: string, contentType: string);
      }

      class Media {
        currentTime: number;
        duration: number | null;
        playerState: PlayerState;
        supportedMediaCommands: MediaCommand[];
        session: Session;
      }

      enum PlayerState {
        IDLE = 'IDLE',
        PLAYING = 'PLAYING',
        PAUSED = 'PAUSED',
        BUFFERING = 'BUFFERING',
      }

      class LoadRequest {
        media: MediaInfo;
        autoplay: boolean;
        currentTime: number;
        constructor(mediaInfo: MediaInfo);
      }
    }
  }

  namespace cast.framework {
    enum CastState {
      NO_DEVICES_AVAILABLE = 'NO_DEVICES_AVAILABLE',
      NOT_CONNECTED = 'NOT_CONNECTED',
      CONNECTING = 'CONNECTING',
      CONNECTED = 'CONNECTED',
    }

    enum CastContextEventType {
      CAST_STATE_CHANGED = 'caststatechanged',
    }

    enum RemotePlayerEventType {
      PLAYER_STATE_CHANGED = 'playerstatechanged',
      CURRENT_TIME_CHANGED = 'currenttimechanged',
      DURATION_CHANGED = 'durationchanged',
    }

    class CastContext {
      static getInstance(): CastContext;
      setOptions(options: CastOptions): void;
      getCastState(): CastState;
      requestSession(): Promise<chrome.cast.Session>;
      endCurrentSession(stopCasting: boolean): void;
      getCurrentSession(): chrome.cast.Session | null;
      addEventListener(
        type: CastContextEventType,
        handler: (event: CastStateEventData) => void,
      ): void;
    }

    interface CastOptions {
      receiverApplicationId: string;
      autoJoinPolicy: chrome.cast.AutoJoinPolicy;
    }

    class CastStateEventData {
      castState: CastState;
    }

    class RemotePlayer {
      mediaSession: chrome.cast.media.Media | null;
      currentTime: number;
      duration: number | null;
      isPaused: boolean;
    }

    class RemotePlayerController {
      constructor(player: RemotePlayer);
      addEventListener(
        type: RemotePlayerEventType,
        handler: (event: RemotePlayerChangedEvent) => void,
      ): void;
      playOrPause(): void;
      seek(): void;
    }

    class RemotePlayerChangedEvent {
      field: string;
      value: unknown;
    }
  }
}
