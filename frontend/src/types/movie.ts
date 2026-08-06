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

export interface ScanResult {
  scanned: number;
  created: number;
  updated: number;
}
