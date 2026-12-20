import AsyncStorage from "@react-native-async-storage/async-storage";

export const PODCAST_PLAYBACK_STORAGE_KEY = "alif:podcast:playback:v1";
export const PLAYBACK_RATES = [0.85, 1.0, 1.15, 1.25] as const;
export const RESUME_REWIND_MS = 3000;
export const COMPLETION_THRESHOLD = 0.98;

export interface SavedPosition {
  positionMillis: number;
  durationMillis: number;
  updatedAt: number;
}

export interface PodcastPlaybackState {
  lastFilename: string | null;
  rate: number;
  positions: Record<string, SavedPosition>;
}

export const EMPTY_PLAYBACK_STATE: PodcastPlaybackState = {
  lastFilename: null,
  rate: 1.0,
  positions: {},
};

export function nextPlaybackRate(current: number): number {
  const idx = PLAYBACK_RATES.findIndex((r) => Math.abs(r - current) < 0.01);
  return PLAYBACK_RATES[(idx + 1) % PLAYBACK_RATES.length];
}

/**
 * Best saved position in milliseconds for an episode, combining local AsyncStorage
 * with server-side listen_progress. Returns 0 when finished (>= 98%) or near start.
 */
export function resolveSavedPositionMillis(
  filename: string,
  durationSeconds: number,
  serverProgress: number,
  positions: Record<string, SavedPosition>
): number {
  const local = positions[filename];
  const durationMs = local?.durationMillis || Math.max(0, durationSeconds * 1000);
  const localMs = local?.positionMillis ?? 0;
  const serverMs =
    serverProgress > 0 && serverProgress < COMPLETION_THRESHOLD && durationSeconds > 0
      ? Math.round(serverProgress * durationSeconds * 1000)
      : 0;

  // If the user already reached the end locally, start fresh next time.
  if (local && local.durationMillis > 0 && local.positionMillis / local.durationMillis >= COMPLETION_THRESHOLD) {
    return 0;
  }

  const best = Math.max(localMs, serverMs);
  if (durationMs > 0 && best / durationMs >= COMPLETION_THRESHOLD) {
    return 0;
  }
  return best;
}

/**
 * Starting position when resuming playback: rewinds a few seconds for context.
 */
export function computeResumeStartMillis(savedMillis: number): number {
  if (savedMillis <= 5000) return 0;
  return Math.max(0, savedMillis - RESUME_REWIND_MS);
}

/** Playing from here would produce no sound: the native player stays parked at the end. */
export function isAtEnd(positionMillis: number, durationMillis: number): boolean {
  return durationMillis > 0 && positionMillis >= durationMillis - 1000;
}

/** Book chapters first, in reading order; other episodes keep the order they came in. */
export function orderEpisodes<T extends { filename: string; format_type: string }>(podcasts: T[]): T[] {
  const chapters = podcasts.filter((p) => p.format_type === "book");
  chapters.sort((a, b) => a.filename.localeCompare(b.filename));
  return [...chapters, ...podcasts.filter((p) => p.format_type !== "book")];
}

export function pickContinueFilename<
  T extends { filename: string; listened_at: string | null; duration_seconds: number; listen_progress: number }
>(podcasts: T[], state: PodcastPlaybackState): string | null {
  if (state.lastFilename) {
    const match = podcasts.find((p) => p.filename === state.lastFilename && !p.listened_at);
    if (match) {
      const saved = resolveSavedPositionMillis(
        match.filename,
        match.duration_seconds,
        match.listen_progress,
        state.positions
      );
      if (saved > 5000) return match.filename;
    }
  }
  let bestFn: string | null = null;
  let bestAt = -1;
  for (const p of podcasts) {
    if (p.listened_at) continue;
    const saved = resolveSavedPositionMillis(p.filename, p.duration_seconds, p.listen_progress, state.positions);
    if (saved <= 5000) continue;
    const updatedAt = state.positions[p.filename]?.updatedAt ?? 0;
    if (updatedAt > bestAt) {
      bestAt = updatedAt;
      bestFn = p.filename;
    }
  }
  return bestFn;
}

export async function loadPlaybackState(): Promise<PodcastPlaybackState> {
  try {
    const raw = await AsyncStorage.getItem(PODCAST_PLAYBACK_STORAGE_KEY);
    if (!raw) return EMPTY_PLAYBACK_STATE;
    const parsed = JSON.parse(raw);
    return {
      lastFilename: typeof parsed?.lastFilename === "string" ? parsed.lastFilename : null,
      rate: typeof parsed?.rate === "number" && parsed.rate > 0 ? parsed.rate : 1.0,
      positions: parsed?.positions && typeof parsed.positions === "object" ? parsed.positions : {},
    };
  } catch {
    return EMPTY_PLAYBACK_STATE;
  }
}

export async function savePlaybackState(state: PodcastPlaybackState): Promise<void> {
  try {
    await AsyncStorage.setItem(PODCAST_PLAYBACK_STORAGE_KEY, JSON.stringify(state));
  } catch {}
}
