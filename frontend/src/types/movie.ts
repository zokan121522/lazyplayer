/** Trailer download lifecycle, mirrored from the backend (services/downloader.py). */
export type TrailerStatus =
  | 'none'
  | 'pending'
  | 'downloading'
  | 'ready'
  | 'failed';

export interface Movie {
  id: number;
  tmdb_id: number | null;
  title: string;
  original_title: string | null;
  year: number | null;
  overview: string | null;
  poster_url: string | null;
  backdrop_url: string | null;
  genres: string[];
  rating: number | null;
  trailer_url: string | null;
  trailer_status: TrailerStatus;
  duration_sec: number | null;
  progress_sec: number;
  progress_percent: number;
  is_favorite: boolean;
  created_at: string;
}

export interface User {
  id: number;
  username: string;
  created_at: string;
}

export interface AuthResponse {
  token: string;
  user: User;
}

export interface Settings {
  movies_dir: string;
  series_dir: string;
  language: string;
  tmdb_key_set: boolean;
}

export interface ScanResult {
  scanned: number;
  created: number;
  updated: number;
  series: number;
  episodes_created: number;
  episodes_updated: number;
}

/** Issue detected by the media analysis (typo/duplicate/junk in names). */
export interface AnalysisIssue {
  kind: 'movie' | 'series';
  type:
    | 'typo'
    | 'duplicate'
    | 'title_mismatch'
    | 'year_mismatch'
    | 'site_token'
    | 'junk';
  path: string;
  current_name: string;
  suggested_name: string | null;
  detail: string;
  matches: string[];
}

export interface AnalysisResult {
  issues: AnalysisIssue[];
  count: number;
}

/** Result of POST /api/library/rename. */
export interface RenameResult {
  path: string;
  new_path: string;
  movie_updated: boolean;
  episode_updated: boolean;
  series_updated: boolean;
}

export interface Series {
  id: number;
  tmdb_id: number | null;
  title: string;
  original_title: string | null;
  year: number | null;
  overview: string | null;
  poster_url: string | null;
  backdrop_url: string | null;
  genres: string[];
  rating: number | null;
  trailer_url: string | null;
  trailer_status: TrailerStatus;
  episode_count: number;
  is_favorite: boolean;
}

export interface Episode {
  id: number;
  series_id: number;
  season_number: number;
  episode_number: number;
  title: string;
  file_name: string;
  duration_sec: number | null;
  progress_sec: number;
  progress_percent: number;
}

export interface Season {
  season_number: number;
  episodes: Episode[];
}

export interface SeriesDetail extends Series {
  episode_count: number;
  seasons: Season[];
}

export type MediaType = 'movie' | 'series';

/** Item returned by GET /api/favorites — a movie or series with a discriminator. */
export type FavoriteItem =
  | (Movie & { media_type: 'movie' })
  | (Series & { media_type: 'series' });

export interface FavoritesResponse {
  movies: FavoriteItem[];
  series: FavoriteItem[];
}
