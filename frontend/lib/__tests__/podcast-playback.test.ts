import {
  computeResumeStartMillis,
  EMPTY_PLAYBACK_STATE,
  isAtEnd,
  nextPlaybackRate,
  orderEpisodes,
  pickContinueFilename,
  resolveSavedPositionMillis,
} from "../podcast-playback";

describe("podcast-playback", () => {
  it("cycles playback rates cleanly", () => {
    expect(nextPlaybackRate(1.0)).toBe(1.15);
    expect(nextPlaybackRate(1.25)).toBe(0.85);
    expect(nextPlaybackRate(0.85)).toBe(1.0);
  });

  it("picks the further of local and server progress and resets at completion", () => {
    expect(
      resolveSavedPositionMillis("ep1.mp3", 1000, 0.25, {
        "ep1.mp3": { positionMillis: 400_000, durationMillis: 1_000_000, updatedAt: 10 },
      })
    ).toBe(400_000);

    expect(
      resolveSavedPositionMillis("ep1.mp3", 1000, 0.5, {
        "ep1.mp3": { positionMillis: 100_000, durationMillis: 1_000_000, updatedAt: 10 },
      })
    ).toBe(500_000);

    expect(
      resolveSavedPositionMillis("ep1.mp3", 1000, 0.5, {
        "ep1.mp3": { positionMillis: 990_000, durationMillis: 1_000_000, updatedAt: 10 },
      })
    ).toBe(0);
  });

  it("treats a finished episode as at the end, and one of unknown length as not", () => {
    expect(isAtEnd(600_000, 600_000)).toBe(true);
    expect(isAtEnd(590_000, 600_000)).toBe(false);
    expect(isAtEnd(0, 0)).toBe(false);
  });

  it("lists book chapters first in reading order and leaves other episodes as they came", () => {
    const ep = (filename: string, format_type: string) => ({ filename, format_type });
    const ordered = orderEpisodes([
      ep("walk-b.mp3", "walk"),
      ep("book-x-02.mp3", "book"),
      ep("story-a.mp3", "story"),
      ep("book-x-01.mp3", "book"),
    ]);
    expect(ordered.map((p) => p.filename)).toEqual(["book-x-01.mp3", "book-x-02.mp3", "walk-b.mp3", "story-a.mp3"]);
  });

  it("rewinds 3 seconds on resume unless near the beginning", () => {
    expect(computeResumeStartMillis(0)).toBe(0);
    expect(computeResumeStartMillis(4000)).toBe(0);
    expect(computeResumeStartMillis(65_000)).toBe(62_000);
  });

  it("picks the last played partially-listened episode for Continue Listening", () => {
    const eps = [
      { filename: "a.mp3", listened_at: null, duration_seconds: 1000, listen_progress: 0.3 },
      { filename: "b.mp3", listened_at: null, duration_seconds: 1000, listen_progress: 0.1 },
    ];
    expect(
      pickContinueFilename(eps, {
        ...EMPTY_PLAYBACK_STATE,
        lastFilename: "b.mp3",
        positions: {
          "a.mp3": { positionMillis: 300_000, durationMillis: 1_000_000, updatedAt: 20 },
          "b.mp3": { positionMillis: 120_000, durationMillis: 1_000_000, updatedAt: 10 },
        },
      })
    ).toBe("b.mp3");

    expect(pickContinueFilename(eps, EMPTY_PLAYBACK_STATE)).toBe("a.mp3");
  });
});
