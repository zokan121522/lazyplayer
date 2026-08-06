import type { Movie, ScanResult } from '../types/movie';

const BASE_URL = import.meta.env.VITE_API_URL ?? '';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${BASE_URL}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  });
  if (!resp.ok) {
    throw new Error(`${resp.status} ${resp.statusText}`);
  }
  return resp.json() as Promise<T>;
}

export const api = {
  listMovies: () => request<Movie[]>('/api/movies'),
  continueWatching: () => request<Movie[]>('/api/movies/continue-watching'),
  getMovie: (id: number) => request<Movie>(`/api/movies/${id}`),
  scanLibrary: () =>
    request<ScanResult>('/api/library/scan', { method: 'POST' }),
  saveProgress: (id: number, progressSec: number, durationSec?: number) =>
    request<Movie>(`/api/movies/${id}/progress`, {
      method: 'POST',
      body: JSON.stringify({
        progress_sec: progressSec,
        duration_sec: durationSec ?? null,
      }),
    }),
  streamUrl: (id: number) => `${BASE_URL}/api/movies/${id}/stream`,
};
