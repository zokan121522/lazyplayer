/** Trailer download lifecycle, mirrored from the backend (services/downloader.py). */
export type TrailerStatus =
  | 'none'
  | 'pending'
  | 'downloading'
  | 'ready'
  | 'failed';

/** Background MP4 conversion lifecycle, mirrored from the backend (services/converter.py). */
export type ConversionStatus =
  | 'idle'
  | 'queued'
  | 'running'
  | 'done'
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
  /** True when the browser can decode the file natively → play direct (like downloads). */
  streamable_direct: boolean;
  /** True when the cached HLS playlist exists → play via hls.js (seekable). */
  hls_ready: boolean;
  /** Container extension (mp4, mkv, avi, …) shown as a badge in the UI. */
  format: string;
  /** File size in bytes (null when the file is missing). */
  file_size_bytes: number | null;
  /** True when the file can be converted to a browser-safe MP4. */
  convertible: boolean;
  /** Background MP4 conversion state: idle/queued/running/done/failed. */
  conversion_status: ConversionStatus;
  /** Last conversion failure message (null when no error or not failed). */
  conversion_error: string | null;
  /** Background conversion progress (0-100, null when not converting). */
  conversion_progress: number | null;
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

export interface CastHost {
  ip: string;
  port: number;
  base_url: string;
}

export interface ContinueEpisode {
  id: number;
  season_number: number;
  episode_number: number;
  title: string;
  progress_sec: number;
  duration_sec: number | null;
  progress_percent: number;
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
  continue_episode?: ContinueEpisode | null;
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
  /** Same playback hints as movies: direct when natively decodable, HLS when cached. */
  streamable_direct: boolean;
  hls_ready: boolean;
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

/** Result of GET /api/search — combined local catalog matches. */
export interface SearchResponse {
  movies: Movie[];
  series: Series[];
}

/** Quality presets offered for YouTube downloads (mirrors backend). */
export type YoutubeQuality = 'maxima' | '1080p' | '720p' | '480p' | 'minima';

/** Download lifecycle, mirrored from backend (services/youtube_downloader.py). */
export type YoutubeStatus = 'pending' | 'downloading' | 'ready' | 'failed';

/** A YouTube download row, including the description (study checkpoints). */
export interface YoutubeDownload {
  id: number;
  url: string;
  title: string;
  quality: YoutubeQuality;
  description: string | null;
  thumbnail_url: string | null;
  uploader: string | null;
  duration_sec: number | null;
  status: YoutubeStatus;
  progress_percent: number;
  category_id: number | null;
  error: string | null;
  created_at: string;
  /** Watch (playback) progress, scoped to the logged-in user. */
  watch_sec: number;
  watch_percent: number;
}

/** A user-defined category for YouTube downloads (name + optional color). */
export interface DownloadCategory {
  id: number;
  name: string;
  color: string | null;
  created_at: string;
}
