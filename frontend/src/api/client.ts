import type {
  AnalysisResult,
  AuthResponse,
  CastHost,
  ConversionStatus,
  DownloadCategory,
  Episode,
  FavoritesResponse,
  Movie,
  RenameResult,
  ScanResult,
  SearchResponse,
  Series,
  SeriesDetail,
  Settings,
  YoutubeDownload,
  YoutubeQuality,
} from '../types/movie';

const BASE_URL = import.meta.env.VITE_API_URL ?? '';
const TOKEN_KEY = 'lazyplayer_token';

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(init?.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const resp = await fetch(`${BASE_URL}${path}`, { ...init, headers });

  if (resp.status === 401 && !path.startsWith('/api/auth/')) {
    setToken(null);
    window.dispatchEvent(new Event('lazyplayer:unauthorized'));
  }
  if (!resp.ok) {
    // FastAPI incluye `detail` (p. ej. mensajes 422 en español); surfácéalo
    // para que el usuario vea el motivo real, no un código genérico.
    let detail = '';
    try {
      const body = (await resp.json()) as { detail?: unknown };
      if (typeof body.detail === 'string') {
        detail = body.detail;
      }
    } catch {
      // El body no era JSON; usamos el status genérico.
    }
    throw new Error(
      detail ? `${resp.status} ${detail}` : `${resp.status} ${resp.statusText}`,
    );
  }
  // 204 No Content (and other empty bodies) must not go through resp.json().
  if (resp.status === 204) {
    return undefined as T;
  }
  return resp.json() as Promise<T>;
}

export const api = {
  // Auth
  register: (username: string, password: string) =>
    request<AuthResponse>('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    }),
  login: (username: string, password: string) =>
    request<AuthResponse>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    }),
  me: () => request<AuthResponse['user']>('/api/auth/me'),
  changePassword: (current: string, next: string) =>
    request<void>('/api/auth/password', {
      method: 'POST',
      body: JSON.stringify({ current_password: current, new_password: next }),
    }),

  // Settings
  getStorage: () => request<Storage>('/api/storage'),
  deletionSizes: (kind: DeletionKind, id: number) =>
    request<DeletionSizes>(`/api/${kind}/${id}/deletion`),
  deleteForGood: (kind: DeletionKind, id: number) =>
    request<void>(`/api/${kind}/${id}`, { method: 'DELETE' }),
  getSettings: () => request<Settings>('/api/settings'),
  updateSettings: (body: Partial<Settings> & { tmdb_api_key?: string | null }) =>
    request<Settings>('/api/settings', {
      method: 'PUT',
      body: JSON.stringify(body),
    }),

  // Movies
  listMovies: () => request<Movie[]>('/api/movies'),
  continueWatching: () => request<Movie[]>('/api/movies/continue-watching'),
  getMovie: (id: number) => request<Movie>(`/api/movies/${id}`),
  /** Enqueue a background MP4 conversion. Destructive: the original is deleted. */
  convertMovie: (id: number) =>
    request<{
      movie_id: number;
      queued: boolean;
      status: ConversionStatus;
      progress: number | null;
    }>(`/api/movies/${id}/convert`, { method: 'POST' }),
  saveProgress: (id: number, progressSec: number, durationSec?: number) =>
    request<Movie>(`/api/movies/${id}/progress`, {
      method: 'POST',
      body: JSON.stringify({
        progress_sec: progressSec,
        duration_sec: durationSec ?? null,
      }),
    }),

  // Series
  listSeries: () => request<Series[]>('/api/series'),
  getSeries: (id: number) => request<SeriesDetail>(`/api/series/${id}`),
  getEpisode: (id: number) => request<Episode>(`/api/episodes/${id}`),
  saveEpisodeProgress: (
    id: number,
    progressSec: number,
    durationSec?: number,
  ) =>
    request<Episode>(`/api/episodes/${id}/progress`, {
      method: 'POST',
      body: JSON.stringify({
        progress_sec: progressSec,
        duration_sec: durationSec ?? null,
      }),
    }),

  // Search
  search: (query: string) =>
    request<SearchResponse>(`/api/search?q=${encodeURIComponent(query)}`),

  // Favorites
  getFavorites: () => request<FavoritesResponse>('/api/favorites'),
  setMovieFavorite: (id: number, favorite: boolean) =>
    request<void>(`/api/movies/${id}/favorite`, {
      method: favorite ? 'POST' : 'DELETE',
    }),
  setSeriesFavorite: (id: number, favorite: boolean) =>
    request<void>(`/api/series/${id}/favorite`, {
      method: favorite ? 'POST' : 'DELETE',
    }),

  // Library
  scanLibrary: () =>
    request<ScanResult>('/api/library/scan', { method: 'POST' }),
  enrichLibrary: () =>
    request<ScanResult>('/api/library/enrich', { method: 'POST' }),
  getAnalysis: () => request<AnalysisResult>('/api/library/analysis'),
  renameMedia: (path: string, newName: string) =>
    request<RenameResult>('/api/library/rename', {
      method: 'POST',
      body: JSON.stringify({ path, new_name: newName }),
    }),

  // Streaming
  getCastHost: () => request<CastHost>('/api/cast/host'),
  streamUrl: (id: number) => {
    const token = getToken();
    const base = `${BASE_URL}/api/movies/${id}/stream`;
    return token ? `${base}?token=${encodeURIComponent(token)}` : base;
  },  streamHlsUrl: (id: number) => {
    const token = getToken();
    const base = `${BASE_URL}/api/movies/${id}/stream/hls/index.m3u8`;
    return token ? `${base}?token=${encodeURIComponent(token)}` : base;
  },
  episodeStreamUrl: (id: number) => {
    const token = getToken();
    const base = `${BASE_URL}/api/episodes/${id}/stream`;
    return token ? `${base}?token=${encodeURIComponent(token)}` : base;
  },
  episodeStreamHlsUrl: (id: number) => {
    const token = getToken();
    const base = `${BASE_URL}/api/episodes/${id}/stream/hls/index.m3u8`;
    return token ? `${base}?token=${encodeURIComponent(token)}` : base;
  },
  trailerUrl: (kind: 'movie' | 'series', id: number) => {
    const token = getToken();
    const base = `${BASE_URL}/api/${kind === 'movie' ? 'movies' : 'series'}/${id}/trailer`;
    return token ? `${base}?token=${encodeURIComponent(token)}` : base;
  },

  // YouTube downloads
  listYoutubeDownloads: () =>
    request<YoutubeDownload[]>('/api/youtube/downloads'),
  getYoutubeDownload: (id: number) =>
    request<YoutubeDownload>(`/api/youtube/downloads/${id}`),
  saveYoutubeProgress: (
    id: number,
    progressSec: number,
    durationSec?: number,
  ) =>
    request<YoutubeDownload>(`/api/youtube/downloads/${id}/progress`, {
      method: 'POST',
      body: JSON.stringify({
        progress_sec: progressSec,
        duration_sec: durationSec ?? null,
      }),
    }),
  createYoutubeDownload: (url: string, quality: YoutubeQuality) =>
    request<YoutubeDownload>('/api/youtube/downloads', {
      method: 'POST',
      body: JSON.stringify({ url, quality }),
    }),
  retryYoutubeDownload: (id: number) =>
    request<YoutubeDownload>(`/api/youtube/downloads/${id}/retry`, {
      method: 'POST',
    }),
  deleteYoutubeDownload: (id: number) =>
    request<void>(`/api/youtube/downloads/${id}`, { method: 'DELETE' }),
  assignYoutubeCategory: (id: number, categoryId: number | null) =>
    request<YoutubeDownload>(`/api/youtube/downloads/${id}/category`, {
      method: 'PUT',
      body: JSON.stringify({ category_id: categoryId }),
    }),
  youtubeStreamUrl: (id: number) => {
    const token = getToken();
    const base = `${BASE_URL}/api/youtube/downloads/${id}/stream`;
    return token ? `${base}?token=${encodeURIComponent(token)}` : base;
  },

  // YouTube categories
  listYoutubeCategories: () => request<DownloadCategory[]>('/api/youtube/categories'),
  createYoutubeCategory: (name: string, color: string | null) =>
    request<DownloadCategory>('/api/youtube/categories', {
      method: 'POST',
      body: JSON.stringify({ name, color }),
    }),
  updateYoutubeCategory: (
    id: number,
    name: string,
    color: string | null,
  ) =>
    request<DownloadCategory>(`/api/youtube/categories/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ name, color }),
    }),
  deleteYoutubeCategory: (id: number) =>
    request<void>(`/api/youtube/categories/${id}`, { method: 'DELETE' }),

  // Torrents
  listTorrents: () => request<Torrent[]>('/api/torrents'),
  addTorrent: (body: { magnet?: string; torrent_base64?: string }) =>
    request<void>('/api/torrents', { method: 'POST', body: JSON.stringify(body) }),
  pauseTorrent: (hash: string) =>
    request<void>(`/api/torrents/${hash}/pause`, { method: 'POST' }),
  resumeTorrent: (hash: string) =>
    request<void>(`/api/torrents/${hash}/resume`, { method: 'POST' }),
  removeTorrent: (hash: string, deleteFiles: boolean) =>
    request<void>(`/api/torrents/${hash}?delete_files=${deleteFiles}`, {
      method: 'DELETE',
    }),
  torrentToLibrary: (hash: string, kind: 'movie' | 'series') =>
    request<{ name: string; warning: string | null }>(`/api/torrents/${hash}/library`, {
      method: 'POST',
      body: JSON.stringify({ kind }),
    }),

  // Mis webs
  listWebLinks: () => request<WebLink[]>('/api/weblinks'),
  addWebLink: (name: string, url: string) =>
    request<WebLink>('/api/weblinks', {
      method: 'POST',
      body: JSON.stringify({ name, url }),
    }),
  setWebLinkThumbnail: (id: number, image: string) =>
    request<WebLink>(`/api/weblinks/${id}/thumbnail`, {
      method: 'PUT',
      body: JSON.stringify({ image }),
    }),
  deleteWebLink: (id: number) =>
    request<void>(`/api/weblinks/${id}`, { method: 'DELETE' }),
};

export type DeletionKind = 'movies' | 'episodes' | 'series';

export interface DeletionSizes {
  video_bytes: number;
  original_bytes: number;
  episodes?: number;
}

export interface Storage {
  path: string;
  total: number;
  used: number;
  free: number;
  parts: { label: string; bytes: number }[];
}

export interface Torrent {
  hash: string;
  name: string;
  size_bytes: number;
  percent: number;
  download_speed: number;
  upload_speed: number;
  eta_sec: number | null;
  state: 'downloading' | 'waiting' | 'paused' | 'done' | 'no_space' | 'error';
}

export interface WebLink {
  id: number;
  name: string;
  url: string;
  thumbnail: string | null;
}
