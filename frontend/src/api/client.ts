import type {
  AnalysisResult,
  AuthResponse,
  Episode,
  FavoritesResponse,
  Movie,
  RenameResult,
  ScanResult,
  Series,
  SeriesDetail,
  Settings,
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

  // Settings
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
  streamUrl: (id: number) => {
    const token = getToken();
    const base = `${BASE_URL}/api/movies/${id}/stream`;
    return token ? `${base}?token=${encodeURIComponent(token)}` : base;
  },
  episodeStreamUrl: (id: number) => {
    const token = getToken();
    const base = `${BASE_URL}/api/episodes/${id}/stream`;
    return token ? `${base}?token=${encodeURIComponent(token)}` : base;
  },
  trailerUrl: (kind: 'movie' | 'series', id: number) => {
    const token = getToken();
    const base = `${BASE_URL}/api/${kind === 'movie' ? 'movies' : 'series'}/${id}/trailer`;
    return token ? `${base}?token=${encodeURIComponent(token)}` : base;
  },
};
