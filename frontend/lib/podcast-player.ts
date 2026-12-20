/**
 * Module-level podcast audio controller backed by `expo-audio`.
 *
 * Lives outside React screen state so playback survives tab switches, iPhone
 * screen lock, and headphone / Lock Screen remote commands (play, pause,
 * skip forward/backward, scrub) while persisting exact resume position.
 */
import { AppState, AppStateStatus, Platform } from "react-native";
import { AudioPlayer, AudioStatus, createAudioPlayer, setAudioModeAsync } from "expo-audio";
import { BASE_URL } from "./api";
import {
  computeResumeStartMillis,
  EMPTY_PLAYBACK_STATE,
  isAtEnd,
  loadPlaybackState,
  nextPlaybackRate,
  PodcastPlaybackState,
  resolveSavedPositionMillis,
  savePlaybackState,
} from "./podcast-playback";

export interface PodcastTrackMeta {
  filename: string;
  title: string;
  subtitle?: string;
  artworkUrl?: string | null;
  durationSeconds: number;
  serverProgress: number;
}

export interface PodcastPlayerSnapshot {
  filename: string | null;
  positionMillis: number;
  durationMillis: number;
  isPlaying: boolean;
  isBuffering: boolean;
  playbackState: PodcastPlaybackState;
}

type Listener = (snap: PodcastPlayerSnapshot) => void;

class PodcastPlayerController {
  private player: AudioPlayer | null = null;
  private statusSub: { remove: () => void } | null = null;
  private appStateSub: { remove: () => void } | null = null;
  private currentFilename: string | null = null;
  private currentTrack: PodcastTrackMeta | null = null;
  private positionMillis = 0;
  private durationMillis = 0;
  private isPlaying = false;
  private isBuffering = false;
  private pendingSeekSec: number | null = null;
  private wasPlaying = false;
  private playbackState: PodcastPlaybackState = EMPTY_PLAYBACK_STATE;
  private stateLoaded = false;
  private lastLocalSaveMs = 0;
  private lastServerSaveMs = 0;
  private listeners = new Set<Listener>();

  async ensureLoaded(): Promise<PodcastPlaybackState> {
    if (!this.stateLoaded) {
      this.playbackState = await loadPlaybackState();
      this.stateLoaded = true;
      this.emit();
    }
    if (!this.appStateSub) {
      this.appStateSub = AppState.addEventListener("change", (next: AppStateStatus) => {
        if (next !== "active" && this.currentFilename) {
          this.persistPosition(this.currentFilename, this.positionMillis, this.durationMillis, true);
        }
      });
    }
    return this.playbackState;
  }

  subscribe(listener: Listener): () => void {
    this.listeners.add(listener);
    listener(this.getSnapshot());
    return () => {
      this.listeners.delete(listener);
    };
  }

  getSnapshot(): PodcastPlayerSnapshot {
    return {
      filename: this.currentFilename,
      positionMillis: this.positionMillis,
      durationMillis: this.durationMillis,
      isPlaying: this.isPlaying,
      isBuffering: this.isBuffering,
      playbackState: this.playbackState,
    };
  }

  private emit(): void {
    const snap = this.getSnapshot();
    for (const fn of this.listeners) fn(snap);
  }

  private commitPlaybackState(next: PodcastPlaybackState): void {
    this.playbackState = next;
    savePlaybackState(next);
    this.emit();
  }

  private async reportServerProgress(filename: string, progress: number, completed: boolean): Promise<void> {
    try {
      await fetch(`${BASE_URL}/api/podcasts/progress/${filename}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ progress, completed }),
      });
    } catch {}
  }

  private persistPosition(filename: string, posMs: number, durMs: number, force = false): void {
    const now = Date.now();
    if (!force && now - this.lastLocalSaveMs < 5000) return;
    this.lastLocalSaveMs = now;
    const next: PodcastPlaybackState = {
      ...this.playbackState,
      lastFilename: filename,
      positions: {
        ...this.playbackState.positions,
        [filename]: { positionMillis: posMs, durationMillis: durMs, updatedAt: now },
      },
    };
    this.commitPlaybackState(next);
    if (durMs > 0 && (force || now - this.lastServerSaveMs >= 15000)) {
      this.lastServerSaveMs = now;
      const frac = Math.max(0, Math.min(1, posMs / durMs));
      void this.reportServerProgress(filename, frac, false);
    }
  }

  private handleStatusUpdate(status: AudioStatus): void {
    if (!this.currentFilename) return;
    const filename = this.currentFilename;
    const fallbackDurMs = (this.currentTrack?.durationSeconds ?? 0) * 1000;
    const durMs = status.duration > 0 ? Math.round(status.duration * 1000) : fallbackDurMs;
    let posMs = Number.isFinite(status.currentTime) ? Math.max(0, Math.round(status.currentTime * 1000)) : this.positionMillis;

    if (status.isLoaded && this.pendingSeekSec !== null && this.player) {
      const targetSec = this.pendingSeekSec;
      this.pendingSeekSec = null;
      posMs = Math.round(targetSec * 1000);
      this.player.seekTo(targetSec).catch(() => {});
      const rate = this.playbackState.rate || 1.0;
      if (Math.abs(rate - 1.0) > 0.01) {
        try {
          this.player.setPlaybackRate(rate);
        } catch {}
      }
    }

    this.positionMillis = posMs;
    this.durationMillis = durMs;
    this.isPlaying = status.playing;
    this.isBuffering = status.isBuffering;

    if (status.didJustFinish) {
      this.persistPosition(filename, durMs, durMs, true);
      void this.reportServerProgress(filename, 1.0, false);
      this.wasPlaying = false;
      this.isPlaying = false;
      this.emit();
      return;
    }

    // Persist immediately when paused from Lock Screen / headphones as well as periodically while playing.
    if (this.wasPlaying && !status.playing) {
      this.persistPosition(filename, posMs, durMs, true);
    } else if (status.playing) {
      this.persistPosition(filename, posMs, durMs, false);
    }
    this.wasPlaying = status.playing;
    this.emit();
  }

  async playTrack(track: PodcastTrackMeta): Promise<void> {
    await this.ensureLoaded();

    if (this.currentFilename === track.filename && this.player) {
      this.togglePlayPause();
      return;
    }

    if (this.player) {
      if (this.currentFilename) {
        this.persistPosition(this.currentFilename, this.positionMillis, this.durationMillis, true);
      }
      this.disposePlayer();
    }

    const savedMs = resolveSavedPositionMillis(
      track.filename,
      track.durationSeconds,
      track.serverProgress,
      this.playbackState.positions
    );
    const startMs = computeResumeStartMillis(savedMs);
    const rate = this.playbackState.rate || 1.0;

    try {
      await setAudioModeAsync({
        playsInSilentMode: true,
        shouldPlayInBackground: true,
        interruptionMode: "doNotMix",
        allowsRecording: false,
      });
    } catch {}

    const player = createAudioPlayer(
      { uri: `${BASE_URL}/api/podcasts/audio/${track.filename}` },
      { updateInterval: 500, keepAudioSessionActive: true }
    );
    player.shouldCorrectPitch = true;

    this.player = player;
    this.currentFilename = track.filename;
    this.currentTrack = track;
    this.positionMillis = startMs;
    this.durationMillis = track.durationSeconds * 1000;
    this.pendingSeekSec = startMs > 0 ? startMs / 1000 : null;
    this.wasPlaying = false;

    this.statusSub = player.addListener("playbackStatusUpdate", (status) => {
      this.handleStatusUpdate(status);
    });

    if (Platform.OS !== "web") {
      try {
        player.setActiveForLockScreen(
          true,
          {
            title: track.title,
            artist: track.subtitle || "Alif Podcast",
            albumTitle: "Alif Arabic",
            artworkUrl: track.artworkUrl ? `${BASE_URL}${track.artworkUrl}` : undefined,
          },
          { showSeekForward: true, showSeekBackward: true }
        );
      } catch {}
    }

    this.commitPlaybackState({ ...this.playbackState, lastFilename: track.filename });

    if (player.isLoaded && this.pendingSeekSec !== null) {
      const target = this.pendingSeekSec;
      this.pendingSeekSec = null;
      await player.seekTo(target).catch(() => {});
    }
    if (Math.abs(rate - 1.0) > 0.01) {
      try {
        player.setPlaybackRate(rate);
      } catch {}
    }
    player.play();
    this.isPlaying = true;
    this.emit();
  }

  togglePlayPause(): void {
    if (!this.player || !this.currentFilename) return;
    if (this.isPlaying) {
      this.player.pause();
      this.isPlaying = false;
      this.persistPosition(this.currentFilename, this.positionMillis, this.durationMillis, true);
      this.emit();
    } else if (isAtEnd(this.positionMillis, this.durationMillis)) {
      void this.startOver();
    } else {
      this.resume();
    }
  }

  private resume(): void {
    if (!this.player) return;
    const rate = this.playbackState.rate || 1.0;
    if (Math.abs(rate - 1.0) > 0.01) {
      try {
        this.player.setPlaybackRate(rate);
      } catch {}
    }
    this.player.play();
    this.isPlaying = true;
    this.emit();
  }

  async seekToMillis(targetMs: number): Promise<void> {
    if (!this.player || !this.currentFilename) return;
    const clamped = Math.max(0, Math.min(targetMs, this.durationMillis || targetMs));
    this.positionMillis = clamped;
    this.emit();
    await this.player.seekTo(clamped / 1000).catch(() => {});
    this.persistPosition(this.currentFilename, clamped, this.durationMillis, true);
  }

  async startOver(): Promise<void> {
    await this.seekToMillis(0);
    if (!this.isPlaying) this.resume();
  }

  async seekRelativeMillis(deltaMs: number): Promise<void> {
    await this.seekToMillis(this.positionMillis + deltaMs);
  }

  cycleRate(): number {
    const nextRate = nextPlaybackRate(this.playbackState.rate || 1.0);
    this.commitPlaybackState({ ...this.playbackState, rate: nextRate });
    if (this.player) {
      try {
        this.player.setPlaybackRate(nextRate);
      } catch {}
    }
    return nextRate;
  }

  stopIfPlaying(filename: string): void {
    if (this.currentFilename !== filename) return;
    this.disposePlayer();
    this.currentFilename = null;
    this.currentTrack = null;
    this.positionMillis = 0;
    this.durationMillis = 0;
    this.isPlaying = false;
    this.isBuffering = false;
    this.wasPlaying = false;
    this.emit();
  }

  private disposePlayer(): void {
    this.statusSub?.remove();
    this.statusSub = null;
    if (this.player) {
      try {
        this.player.clearLockScreenControls();
      } catch {}
      try {
        this.player.pause();
        this.player.remove();
      } catch {}
      this.player = null;
    }
  }
}

export const podcastPlayer = new PodcastPlayerController();
