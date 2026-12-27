/** Format helpers for catalog metadata (Netflix-style display). */

export function formatDuration(seconds: number | null): string {
  if (seconds == null || seconds <= 0) return '';
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.round((seconds % 3600) / 60);
  if (hours > 0) return `${hours}h ${minutes}m`;
  return `${minutes}m`;
}

export function formatTimestamp(totalSeconds: number): string {
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = Math.floor(totalSeconds % 60);
  const mm = String(minutes).padStart(2, '0');
  const ss = String(seconds).padStart(2, '0');
  return hours > 0 ? `${hours}:${mm}:${ss}` : `${minutes}:${ss}`;
}

/** Human-readable file size: "1.2 GB" for >=1 GB, "850 MB" otherwise. */
export function formatFileSize(bytes: number | null): string {
  if (bytes == null || bytes <= 0) return '';
  if (bytes >= 1_000_000_000) return `${(bytes / 1_000_000_000).toFixed(1)} GB`;
  if (bytes >= 1_000_000) return `${Math.round(bytes / 1_000_000)} MB`;
  return `${Math.max(1, Math.round(bytes / 1_000))} KB`;
}

/** Deterministic accent hue for gradient placeholders when no artwork exists. */
export function placeholderHue(id: number): number {
  return (id * 47) % 360;
}

/**
 * Convert a YouTube watch URL (https://www.youtube.com/watch?v=KEY) into an
 * embeddable iframe src (https://www.youtube-nocookie.com/embed/KEY). Returns
 * null for anything that is not a plain YouTube watch link.
 */
export function youtubeEmbedUrl(url: string | null): string | null {
  if (!url) return null;
  const match = url.match(
    /(?:youtube\.com\/watch\?v=|youtu\.be\/|youtube\.com\/embed\/)([\w-]+)/,
  );
  if (!match) return null;
  return `https://www.youtube-nocookie.com/embed/${match[1]}?autoplay=1&rel=0`;
}
