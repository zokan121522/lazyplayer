/** Chapter parsed from a YouTube description checkpoint line. */
export interface Chapter {
  /** Position in seconds — usable directly as video.currentTime. */
  time: number;
  label: string;
}

// Matches "00:05:22 | 2 - Historia", "05:22 Introducción", "1:02:03 – Tema".
const TIMESTAMP_RE = /^(\d{1,2}):(\d{2})(?::(\d{2}))?\s*[|–—-]?\s*(.+)$/;

/**
 * Parse topic checkpoints ("00:05:22 | 2 - Historia") out of a YouTube
 * description. Any line that does not start with a timestamp is ignored.
 */
export function parseCheckpoints(description: string | null): Chapter[] {
  if (!description) return [];
  const chapters: Chapter[] = [];
  for (const rawLine of description.split('\n')) {
    const line = rawLine.trim();
    const match = line.match(TIMESTAMP_RE);
    if (!match) continue;
    const [, h, m, s, label] = match;
    const seconds =
      Number(h) * 3600 + Number(m) * 60 + (s ? Number(s) : 0);
    chapters.push({ time: seconds, label: label.trim() });
  }
  return chapters;
}

/** Format seconds as H:MM:SS (or MM:SS under an hour) for the UI. */
export function formatChapterTime(totalSec: number): string {
  const h = Math.floor(totalSec / 3600);
  const m = Math.floor((totalSec % 3600) / 60);
  const s = totalSec % 60;
  const mm = h > 0 ? String(m).padStart(2, '0') : String(m);
  const ss = String(s).padStart(2, '0');
  return h > 0 ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

/**
 * Index of the chapter active at `currentTime`, or -1 when no chapter
 * applies yet (before the first checkpoint) or when the list is empty.
 * Chapters are assumed to be sorted ascending by `time`.
 */
export function getActiveChapterIndex(
  chapters: Chapter[],
  currentTime: number,
): number {
  let active = -1;
  for (let i = 0; i < chapters.length; i += 1) {
    if (chapters[i].time <= currentTime) {
      active = i;
    } else {
      break;
    }
  }
  return active;
}
