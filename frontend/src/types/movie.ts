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
  duration_sec: number | null;
  progress_sec: number;
  progress_percent: number;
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
  episode_count: number;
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
