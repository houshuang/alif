import { useCallback, useEffect, useRef, useState } from "react";
import {
  View,
  Text,
  Pressable,
  StyleSheet,
  ScrollView,
  ActivityIndicator,
  RefreshControl,
  Image,
  Dimensions,
  TextInput,
  Share,
  Platform,
  AppState,
  GestureResponderEvent,
} from "react-native";
import { Audio, InterruptionModeIOS } from "expo-av";
import { Ionicons } from "@expo/vector-icons";
import { colors, fontFamily, arabicText } from "../lib/theme";
import { BASE_URL } from "../lib/api";
import {
  computeResumeStartMillis,
  EMPTY_PLAYBACK_STATE,
  loadPlaybackState,
  nextPlaybackRate,
  pickContinueFilename,
  PodcastPlaybackState,
  resolveSavedPositionMillis,
  savePlaybackState,
} from "../lib/podcast-playback";

const SCREEN_WIDTH = Dimensions.get("window").width;
const CARD_GAP = 12;
const CARD_WIDTH = (SCREEN_WIDTH - 16 * 2 - CARD_GAP) / 2;

interface KeyWord { arabic: string; gloss: string; }
interface PodSentence { arabic: string; english: string; }
interface Podcast {
  filename: string;
  size_mb: number;
  duration_seconds: number;
  created_at: string;
  title_en: string;
  title_ar: string;
  summary: string;
  key_words: KeyWord[];
  sentence_count: number;
  listened_at: string | null;
  listen_progress: number;
  format_type: string;
  feedback?: string | null;
  image_url: string | null;
}
interface WalkTopic { title: string; notes: string; }
const FEEDBACK: [string, string][] = [["easy", "Too easy"], ["right", "About right"], ["hard", "Too hard"]];
interface PodDetail extends Podcast { sentences: PodSentence[]; }

export default function PodcastScreen() {
  const [podcasts, setPodcasts] = useState<Podcast[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [playing, setPlaying] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [detail, setDetail] = useState<PodDetail | null>(null);
  const [status, setStatus] = useState<{ position: number; duration: number; isPlaying: boolean } | null>(null);
  const [completeFeedback, setCompleteFeedback] = useState<string | null>(null);
  const [queue, setQueue] = useState<WalkTopic[]>([]);
  const [topicText, setTopicText] = useState("");
  const [playbackState, setPlaybackState] = useState<PodcastPlaybackState>(EMPTY_PLAYBACK_STATE);
  const [barWidth, setBarWidth] = useState(0);
  const [feedToast, setFeedToast] = useState(false);
  const soundRef = useRef<Audio.Sound | null>(null);
  const playingRef = useRef<string | null>(null);
  const statusRef = useRef<{ position: number; duration: number; isPlaying: boolean } | null>(null);
  const playbackRef = useRef<PodcastPlaybackState>(EMPTY_PLAYBACK_STATE);
  const lastLocalSaveRef = useRef<number>(0);
  const lastServerSaveRef = useRef<number>(0);

  const reportProgress = useCallback(async (fn: string, prog: number, done: boolean) => {
    try {
      await fetch(`${BASE_URL}/api/podcasts/progress/${fn}`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ progress: prog, completed: done }),
      });
    } catch {}
  }, []);

  const commitPlaybackState = useCallback((next: PodcastPlaybackState) => {
    playbackRef.current = next;
    setPlaybackState(next);
    savePlaybackState(next);
  }, []);

  const recordPosition = useCallback(
    (fn: string, posMs: number, durMs: number, force = false) => {
      const now = Date.now();
      if (!force && now - lastLocalSaveRef.current < 5000) return;
      lastLocalSaveRef.current = now;
      const prev = playbackRef.current;
      const next: PodcastPlaybackState = {
        ...prev,
        lastFilename: fn,
        positions: {
          ...prev.positions,
          [fn]: { positionMillis: posMs, durationMillis: durMs, updatedAt: now },
        },
      };
      commitPlaybackState(next);
      if (durMs > 0 && (force || now - lastServerSaveRef.current >= 15000)) {
        lastServerSaveRef.current = now;
        const frac = Math.max(0, Math.min(1, posMs / durMs));
        reportProgress(fn, frac, false);
        setPodcasts((list) =>
          list.map((x) => (x.filename === fn ? { ...x, listen_progress: Math.max(x.listen_progress, frac) } : x))
        );
      }
    },
    [commitPlaybackState, reportProgress]
  );

  const fetchPodcasts = useCallback(async () => {
    try {
      const res = await fetch(`${BASE_URL}/api/podcasts`);
      const data = await res.json();
      setPodcasts((data.podcasts || []).reverse());
    } catch { setPodcasts([]); }
    finally { setLoading(false); setRefreshing(false); }
  }, []);

  const fetchWalk = useCallback(async () => {
    try {
      const res = await fetch(`${BASE_URL}/api/podcasts/walk`);
      if (res.ok) setQueue((await res.json()).queue || []);
    } catch {}
  }, []);

  useEffect(() => {
    fetchPodcasts();
    fetchWalk();
    loadPlaybackState().then((loaded) => {
      playbackRef.current = loaded;
      setPlaybackState(loaded);
    });
    const sub = AppState.addEventListener("change", (nextState) => {
      if (nextState !== "active" && playingRef.current && statusRef.current) {
        recordPosition(playingRef.current, statusRef.current.position, statusRef.current.duration, true);
      }
    });
    return () => {
      sub.remove();
      if (playingRef.current && statusRef.current) {
        recordPosition(playingRef.current, statusRef.current.position, statusRef.current.duration, true);
      }
      soundRef.current?.unloadAsync();
    };
  }, [fetchPodcasts, fetchWalk, recordPosition]);

  const addTopic = async () => {
    const title = topicText.trim();
    if (!title) return;
    try {
      const res = await fetch(`${BASE_URL}/api/podcasts/walk/topics`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title }),
      });
      if (res.ok) { setQueue((await res.json()).queue || []); setTopicText(""); }
    } catch {}
  };

  const removeTopic = async (index: number) => {
    try {
      const res = await fetch(`${BASE_URL}/api/podcasts/walk/topics/${index}`, { method: "DELETE" });
      if (res.ok) setQueue((await res.json()).queue || []);
    } catch {}
  };

  const shareFeed = async () => {
    const url = `${BASE_URL}/api/podcasts/feed.xml?base=${encodeURIComponent(BASE_URL)}`;
    try {
      if (Platform.OS === "web") {
        await navigator.clipboard.writeText(url);
        setFeedToast(true);
        setTimeout(() => setFeedToast(false), 2500);
      } else {
        await Share.share({ message: url, url });
      }
    } catch {}
  };

  const sendFeedback = async (fn: string, rating: string) => {
    try {
      const res = await fetch(`${BASE_URL}/api/podcasts/feedback/${fn}`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ rating }),
      });
      if (res.ok) setPodcasts(prev => prev.map(x => x.filename === fn ? { ...x, feedback: rating } : x));
    } catch {}
  };

  const fetchDetail = async (fn: string) => {
    try {
      const res = await fetch(`${BASE_URL}/api/podcasts/detail/${fn}`);
      if (res.ok) setDetail(await res.json());
    } catch {}
  };

  const completePodcast = async (fn: string) => {
    try {
      // Stop playback if playing this podcast
      if (playing === fn && soundRef.current) {
        await soundRef.current.unloadAsync();
        soundRef.current = null;
        playingRef.current = null;
        statusRef.current = null;
        setPlaying(null);
        setStatus(null);
      }
      const res = await fetch(`${BASE_URL}/api/podcasts/complete/${fn}`, { method: "POST" });
      if (res.ok) {
        // Close detail view immediately, go back to grid
        setSelected(null);
        setDetail(null);
        fetchPodcasts();
      }
    } catch {}
  };

  const togglePlayPause = async () => {
    if (!soundRef.current) return;
    if (statusRef.current?.isPlaying) {
      await soundRef.current.pauseAsync();
      if (playingRef.current && statusRef.current) {
        recordPosition(playingRef.current, statusRef.current.position, statusRef.current.duration, true);
      }
    } else {
      await soundRef.current.playAsync();
    }
  };

  const playPodcast = async (fn: string) => {
    if (playingRef.current === fn && soundRef.current) {
      await togglePlayPause();
      return;
    }
    if (soundRef.current) {
      if (playingRef.current && statusRef.current) {
        recordPosition(playingRef.current, statusRef.current.position, statusRef.current.duration, true);
      }
      await soundRef.current.unloadAsync();
      soundRef.current = null;
    }
    const pod = podcasts.find((x) => x.filename === fn);
    const savedMs = pod
      ? resolveSavedPositionMillis(fn, pod.duration_seconds, pod.listen_progress, playbackRef.current.positions)
      : 0;
    const startMs = computeResumeStartMillis(savedMs);
    const rate = playbackRef.current.rate || 1.0;

    await Audio.setAudioModeAsync({
      playsInSilentModeIOS: true,
      staysActiveInBackground: true,
      interruptionModeIOS: InterruptionModeIOS.DoNotMix,
      shouldDuckAndroid: false,
    });
    const { sound } = await Audio.Sound.createAsync(
      { uri: `${BASE_URL}/api/podcasts/audio/${fn}` },
      { shouldPlay: true, positionMillis: startMs, rate, shouldCorrectPitch: true },
      (ps) => {
        if (ps.isLoaded) {
          const nextStatus = {
            position: ps.positionMillis,
            duration: ps.durationMillis || (pod ? pod.duration_seconds * 1000 : 0),
            isPlaying: ps.isPlaying,
          };
          statusRef.current = nextStatus;
          setStatus(nextStatus);
          if (ps.didJustFinish) {
            recordPosition(fn, nextStatus.duration, nextStatus.duration, true);
            reportProgress(fn, 1.0, false);
            playingRef.current = null;
            statusRef.current = null;
            setPlaying(null);
            setStatus(null);
          } else if (ps.isPlaying) {
            recordPosition(fn, nextStatus.position, nextStatus.duration, false);
          }
        }
      }
    );
    soundRef.current = sound;
    playingRef.current = fn;
    setPlaying(fn);
    commitPlaybackState({ ...playbackRef.current, lastFilename: fn });
  };

  const seekTo = async (targetMs: number) => {
    if (!soundRef.current || !statusRef.current) return;
    const clamped = Math.max(0, Math.min(targetMs, statusRef.current.duration));
    await soundRef.current.setPositionAsync(clamped);
    if (playingRef.current) {
      recordPosition(playingRef.current, clamped, statusRef.current.duration, true);
    }
  };

  const seekRelative = async (d: number) => {
    if (!statusRef.current) return;
    await seekTo(statusRef.current.position + d);
  };

  const cycleRate = async () => {
    const nextRate = nextPlaybackRate(playbackRef.current.rate || 1.0);
    commitPlaybackState({ ...playbackRef.current, rate: nextRate });
    if (soundRef.current) {
      try {
        await soundRef.current.setRateAsync(nextRate, true);
      } catch {}
    }
  };

  const handleBarScrub = (e: GestureResponderEvent) => {
    if (!barWidth || !statusRef.current || statusRef.current.duration <= 0) return;
    const ratio = Math.max(0, Math.min(1, e.nativeEvent.locationX / barWidth));
    seekTo(Math.round(ratio * statusRef.current.duration));
  };

  const fmt = (ms: number) => { const s = Math.floor(ms / 1000); return `${Math.floor(s / 60)}:${(s % 60).toString().padStart(2, "0")}`; };
  const fmtDur = (sec: number) => sec < 60 ? `${sec}s` : `${Math.floor(sec / 60)} min`;
  const title = (p: Podcast) => p.title_en || p.filename.replace(".mp3", "").replace(/^story-/, "").replace(/-\d{8}-\d{4}$/, "").replace(/-/g, " ");
  const progress = status && status.duration > 0 ? status.position / status.duration : 0;

  // Detail view
  if (selected) {
    const p = podcasts.find(x => x.filename === selected);
    if (!p) { setSelected(null); return null; }
    const isCurrent = playing === p.filename;
    const isPlaying = isCurrent && !!status?.isPlaying;
    const savedMs = resolveSavedPositionMillis(p.filename, p.duration_seconds, p.listen_progress, playbackState.positions);
    const playLabel = isPlaying
      ? "Pause"
      : savedMs > 5000
        ? `Resume · ${fmt(savedMs)}`
        : "Play Episode";
    return (
      <View style={st.container}>
        <ScrollView contentContainerStyle={{ paddingBottom: 120 }}>
          {/* Hero image */}
          {p.image_url ? (
            <Image source={{ uri: `${BASE_URL}${p.image_url}` }} style={st.heroImage} />
          ) : (
            <View style={[st.heroImage, { backgroundColor: colors.surfaceLight }]} />
          )}

          {/* Back button */}
          <Pressable style={st.backBtn} onPress={() => { setSelected(null); setDetail(null); }}>
            <Ionicons name="arrow-back" size={22} color="#fff" />
          </Pressable>

          <View style={st.detailContent}>
            {p.title_ar ? <Text style={st.detailTitleAr}>{p.title_ar}</Text> : null}
            <Text style={st.detailTitle}>{title(p)}</Text>
            <Text style={st.detailMeta}>
              {fmtDur(p.duration_seconds)} · {p.sentence_count} sentences
              {p.listened_at ? " · Listened" : ""}
            </Text>

            {/* Play + Complete buttons */}
            <View style={st.buttonRow}>
              <Pressable
                style={st.detailPlayBtn}
                onPress={() => playPodcast(p.filename)}
              >
                <Ionicons name={isPlaying ? "pause" : "play"} size={20} color="#fff" />
                <Text style={st.detailPlayText}>{playLabel}</Text>
              </Pressable>

              {!p.listened_at && (
                <Pressable
                  style={st.completeBtn}
                  onPress={() => completePodcast(p.filename)}
                >
                  <Ionicons name="checkmark-circle" size={20} color="#fff" />
                  <Text style={st.completeBtnText}>Complete</Text>
                </Pressable>
              )}
            </View>

            {completeFeedback && (
              <Text style={st.feedbackText}>{completeFeedback}</Text>
            )}

            {p.format_type === "walk" && (
              <View style={st.ratingRow}>
                {FEEDBACK.map(([value, label]) => (
                  <Pressable
                    key={value}
                    style={[st.ratingBtn, p.feedback === value && st.ratingBtnOn]}
                    onPress={() => sendFeedback(p.filename, value)}
                  >
                    <Text style={[st.ratingText, p.feedback === value && st.ratingTextOn]}>{label}</Text>
                  </Pressable>
                ))}
              </View>
            )}

            {/* Summary */}
            {(detail?.summary || p.summary) ? (
              <Text style={st.detailSummary}>{detail?.summary || p.summary}</Text>
            ) : null}

            {/* Key words */}
            {(detail?.key_words?.length || p.key_words?.length) ? (
              <View style={st.section}>
                <Text style={st.sectionLabel}>Key vocabulary</Text>
                <View style={st.chips}>
                  {(detail?.key_words || p.key_words || []).slice(0, 10).map((w, i) => (
                    <View key={i} style={st.chip}>
                      <Text style={st.chipAr}>{w.arabic}</Text>
                      <Text style={st.chipEn}>{w.gloss}</Text>
                    </View>
                  ))}
                </View>
              </View>
            ) : null}

            {/* Sentences */}
            {detail?.sentences?.length ? (
              <View style={st.section}>
                <Text style={st.sectionLabel}>Story</Text>
                {detail.sentences.map((s, i) => (
                  <View key={i} style={st.sentRow}>
                    <Text style={st.sentNum}>{i + 1}</Text>
                    <View style={{ flex: 1 }}>
                      <Text style={st.sentAr}>{s.arabic}</Text>
                      <Text style={st.sentEn}>{s.english}</Text>
                    </View>
                  </View>
                ))}
              </View>
            ) : null}
          </View>
        </ScrollView>

        {/* Sticky player */}
        {playing && status && (
          <View style={st.stickyPlayer}>
            <View style={st.progressRow}>
              <Text style={st.time}>{fmt(status.position)}</Text>
              <Pressable
                style={st.barHit}
                onLayout={(e) => setBarWidth(e.nativeEvent.layout.width)}
                onPress={handleBarScrub}
              >
                <View style={st.bar}><View style={[st.barFill, { width: `${progress * 100}%` }]} /></View>
              </Pressable>
              <Text style={st.time}>{fmt(status.duration)}</Text>
            </View>
            <View style={st.controls}>
              <Pressable onPress={cycleRate} style={st.rateBtn} hitSlop={8}>
                <Text style={st.rateBtnText}>{playbackState.rate.toFixed(2).replace(/\.00$/, "")}×</Text>
              </Pressable>
              <Pressable onPress={() => seekRelative(-15000)} style={st.skipBtn} hitSlop={8}>
                <Ionicons name="play-back" size={18} color={colors.text} />
                <Text style={st.skipLabel}>15s</Text>
              </Pressable>
              <Pressable onPress={togglePlayPause} style={st.miniPlayBtn}>
                <Ionicons name={status.isPlaying ? "pause" : "play"} size={24} color={colors.bg} />
              </Pressable>
              <Pressable onPress={() => seekRelative(30000)} style={st.skipBtn} hitSlop={8}>
                <Ionicons name="play-forward" size={18} color={colors.text} />
                <Text style={st.skipLabel}>30s</Text>
              </Pressable>
              <View style={st.rateBtnPlaceholder} />
            </View>
          </View>
        )}
      </View>
    );
  }

  // Grid view
  const continueFn = !playing ? pickContinueFilename(podcasts, playbackState) : null;
  const continuePod = continueFn ? podcasts.find((p) => p.filename === continueFn) : null;
  const continueSavedMs = continuePod
    ? resolveSavedPositionMillis(continuePod.filename, continuePod.duration_seconds, continuePod.listen_progress, playbackState.positions)
    : 0;
  const continuePct =
    continuePod && continuePod.duration_seconds > 0
      ? Math.min(1, continueSavedMs / (continuePod.duration_seconds * 1000))
      : 0;

  return (
    <View style={st.container}>
      <View style={st.header}>
        <Text style={st.headerTitle}>Podcast</Text>
        <Pressable onPress={shareFeed} hitSlop={12} style={st.rssBtn} accessibilityLabel="Podcast feed link">
          <Ionicons name="logo-rss" size={18} color={colors.textSecondary} />
          <Text style={st.rssLabel}>{feedToast ? "Copied" : "RSS"}</Text>
        </Pressable>
      </View>

      <View style={st.topicRow}>
        <TextInput
          style={st.topicInput}
          value={topicText}
          onChangeText={setTopicText}
          onSubmitEditing={addTopic}
          placeholder="Next topic"
          placeholderTextColor={colors.textSecondary}
          returnKeyType="done"
        />
        <Pressable onPress={addTopic} style={st.topicAdd} accessibilityLabel="Add topic">
          <Ionicons name="add" size={22} color="#fff" />
        </Pressable>
      </View>
      {queue.length > 0 && (
        <View style={st.topicChips}>
          {queue.map((t, i) => (
            <Pressable key={`${i}-${t.title}`} style={st.topicChip} onPress={() => removeTopic(i)}>
              <Text style={st.topicChipText} numberOfLines={1}>{t.title}</Text>
              <Ionicons name="close" size={14} color={colors.textSecondary} />
            </Pressable>
          ))}
        </View>
      )}

      {/* Continue listening resume card (when nothing actively loaded) */}
      {!playing && continuePod && (
        <Pressable
          style={st.miniBar}
          onPress={() => {
            setSelected(continuePod.filename);
            fetchDetail(continuePod.filename);
          }}
        >
          <Pressable
            onPress={(e) => {
              e.stopPropagation();
              playPodcast(continuePod.filename);
            }}
            style={st.miniBarPlay}
          >
            <Ionicons name="play" size={18} color={colors.bg} />
          </Pressable>
          <View style={{ flex: 1 }}>
            <Text style={st.continueKicker}>Continue listening</Text>
            <Text style={st.miniBarTitle} numberOfLines={1}>{title(continuePod)}</Text>
            <View style={st.miniBarProgress}>
              <View style={[st.miniBarFill, { width: `${continuePct * 100}%` }]} />
            </View>
          </View>
          <Text style={st.miniBarTime}>
            {fmt(continueSavedMs)} / {fmt(continuePod.duration_seconds * 1000)}
          </Text>
        </Pressable>
      )}

      {/* Mini player bar when playing */}
      {playing && status && (
        <Pressable style={st.miniBar} onPress={() => { const p = podcasts.find(x => x.filename === playing); if (p) { setSelected(playing); fetchDetail(playing); } }}>
          <Pressable onPress={(e) => { e.stopPropagation(); togglePlayPause(); }} style={st.miniBarPlay}>
            <Ionicons name={status.isPlaying ? "pause" : "play"} size={18} color={colors.bg} />
          </Pressable>
          <View style={{ flex: 1 }}>
            <Text style={st.miniBarTitle} numberOfLines={1}>{title(podcasts.find(x => x.filename === playing)!)}</Text>
            <View style={st.miniBarProgress}>
              <View style={[st.miniBarFill, { width: `${progress * 100}%` }]} />
            </View>
          </View>
          <Text style={st.miniBarTime}>{fmt(status.position)}</Text>
        </Pressable>
      )}

      <ScrollView
        contentContainerStyle={st.grid}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); fetchPodcasts(); }} tintColor={colors.accent} />}
      >
        {loading ? (
          <ActivityIndicator size="large" color={colors.accent} style={{ marginTop: 40 }} />
        ) : podcasts.length === 0 ? (
          <View style={st.empty}>
            <Ionicons name="mic-outline" size={48} color={colors.textSecondary} />
            <Text style={st.emptyText}>No episodes yet</Text>
          </View>
        ) : (
          <>
            {/* Active (unheard) episodes — image grid */}
            <View style={st.gridRow}>
              {podcasts.filter(p => !p.listened_at).map((p) => {
                const isPlaying = playing === p.filename;
                const savedMs = resolveSavedPositionMillis(p.filename, p.duration_seconds, p.listen_progress, playbackState.positions);
                const cardProg = p.duration_seconds > 0 ? Math.min(1, savedMs / (p.duration_seconds * 1000)) : p.listen_progress;
                return (
                  <Pressable
                    key={p.filename}
                    style={[st.gridCard, isPlaying && st.gridCardActive]}
                    onPress={() => { setSelected(p.filename); fetchDetail(p.filename); }}
                  >
                    {p.image_url ? (
                      <Image source={{ uri: `${BASE_URL}${p.image_url}` }} style={st.gridImage} />
                    ) : (
                      <View style={[st.gridImage, st.gridImagePlaceholder]}>
                        <Ionicons name="mic" size={32} color={colors.textSecondary} />
                      </View>
                    )}

                    {/* Progress overlay */}
                    {cardProg > 0 && cardProg < 1 && (
                      <View style={st.gridProgress}>
                        <View style={[st.gridProgressFill, { width: `${cardProg * 100}%` }]} />
                      </View>
                    )}

                    <View style={st.gridInfo}>
                      {p.title_ar ? (
                        <Text style={st.gridTitleAr} numberOfLines={1}>{p.title_ar}</Text>
                      ) : null}
                      <Text style={st.gridTitle} numberOfLines={2}>{title(p)}</Text>
                      <Text style={st.gridMeta}>{fmtDur(p.duration_seconds)}</Text>
                    </View>
                  </Pressable>
                );
              })}
            </View>

            {/* Completed episodes — plain list */}
            {podcasts.some(p => p.listened_at) && (
              <View style={st.completedSection}>
                <Text style={st.completedHeader}>Completed</Text>
                {podcasts.filter(p => p.listened_at).map((p) => (
                  <Pressable
                    key={p.filename}
                    style={st.completedRow}
                    onPress={() => { setSelected(p.filename); fetchDetail(p.filename); }}
                  >
                    <Ionicons name="checkmark-circle" size={16} color={colors.gotIt} />
                    <Text style={st.completedTitle} numberOfLines={1}>{title(p)}</Text>
                    <Text style={st.completedMeta}>{fmtDur(p.duration_seconds)}</Text>
                  </Pressable>
                ))}
              </View>
            )}
          </>
        )}
      </ScrollView>
    </View>
  );
}

const st = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.bg },

  // Header
  header: {
    paddingTop: 60, paddingHorizontal: 20, paddingBottom: 8,
    flexDirection: "row", alignItems: "center", justifyContent: "space-between",
  },

  // Walk topics
  topicRow: { flexDirection: "row", gap: 8, marginHorizontal: 16, marginBottom: 8 },
  topicInput: {
    flex: 1, height: 44, borderRadius: 10, paddingHorizontal: 12,
    backgroundColor: colors.surface, color: colors.text, fontSize: 15,
  },
  topicAdd: {
    width: 44, height: 44, borderRadius: 10, backgroundColor: colors.accent,
    justifyContent: "center", alignItems: "center",
  },
  topicChips: { flexDirection: "row", flexWrap: "wrap", gap: 6, marginHorizontal: 16, marginBottom: 8 },
  topicChip: {
    flexDirection: "row", alignItems: "center", gap: 6, maxWidth: "100%",
    backgroundColor: colors.surfaceLight, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 8,
  },
  topicChipText: { fontSize: 13, color: colors.text, flexShrink: 1 },

  // Episode rating
  ratingRow: { flexDirection: "row", gap: 8, marginTop: 14 },
  ratingBtn: {
    flex: 1, minHeight: 44, borderRadius: 10, borderWidth: 1, borderColor: colors.border,
    justifyContent: "center", alignItems: "center",
  },
  ratingBtnOn: { backgroundColor: colors.accent, borderColor: colors.accent },
  ratingText: { fontSize: 14, fontWeight: "600", color: colors.text },
  ratingTextOn: { color: "#fff" },
  headerTitle: { fontSize: 28, fontWeight: "700", color: colors.text },
  rssBtn: {
    flexDirection: "row", alignItems: "center", gap: 4,
    paddingHorizontal: 10, paddingVertical: 6, borderRadius: 14,
    backgroundColor: colors.surface,
  },
  rssLabel: { fontSize: 12, fontWeight: "600", color: colors.textSecondary },
  continueKicker: { fontSize: 10, fontWeight: "700", color: colors.accent, textTransform: "uppercase", letterSpacing: 0.4, marginBottom: 1 },

  // Mini player bar
  miniBar: {
    flexDirection: "row", alignItems: "center", gap: 10,
    backgroundColor: colors.surface, marginHorizontal: 16, borderRadius: 10,
    padding: 10, marginBottom: 8,
  },
  miniBarPlay: {
    width: 32, height: 32, borderRadius: 16, backgroundColor: colors.accent,
    justifyContent: "center", alignItems: "center",
  },
  miniBarTitle: { fontSize: 13, fontWeight: "600", color: colors.text },
  miniBarProgress: { height: 2, backgroundColor: colors.surfaceLight, borderRadius: 1, marginTop: 4 },
  miniBarFill: { height: "100%", backgroundColor: colors.accent, borderRadius: 1 },
  miniBarTime: { fontSize: 11, color: colors.textSecondary, fontVariant: ["tabular-nums"] },

  // Grid
  grid: { paddingHorizontal: 16, paddingBottom: 40 },
  gridRow: { flexDirection: "row", flexWrap: "wrap", gap: CARD_GAP },
  gridCard: {
    width: CARD_WIDTH, backgroundColor: colors.surface, borderRadius: 12,
    overflow: "hidden",
  },
  gridCardActive: { borderColor: colors.accent, borderWidth: 2 },
  gridImage: { width: "100%", aspectRatio: 1, backgroundColor: colors.surfaceLight },
  gridImagePlaceholder: { justifyContent: "center", alignItems: "center" },
  listenedBadge: {
    position: "absolute", top: 8, right: 8,
    backgroundColor: "rgba(0,0,0,0.5)", borderRadius: 10, padding: 2,
  },
  gridProgress: {
    height: 3, backgroundColor: colors.surfaceLight,
  },
  gridProgressFill: { height: "100%", backgroundColor: colors.accent },
  gridInfo: { padding: 10 },
  gridTitleAr: {
    fontSize: 16, color: colors.arabic, fontFamily: fontFamily.arabic,
    textAlign: "right", marginBottom: 2,
  },
  gridTitle: { fontSize: 13, fontWeight: "600", color: colors.text, textTransform: "capitalize" },
  gridMeta: { fontSize: 11, color: colors.textSecondary, marginTop: 3 },

  empty: { alignItems: "center", paddingTop: 60, gap: 12, width: "100%" },
  emptyText: { fontSize: 18, fontWeight: "600", color: colors.textSecondary },

  // Completed section
  completedSection: { marginTop: 24, paddingTop: 16, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border },
  completedHeader: { fontSize: 13, fontWeight: "600", color: colors.textSecondary, textTransform: "uppercase", letterSpacing: 0.5, marginBottom: 8 },
  completedRow: {
    flexDirection: "row", alignItems: "center", gap: 10,
    paddingVertical: 10, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: colors.border,
  },
  completedTitle: { flex: 1, fontSize: 14, color: colors.text, textTransform: "capitalize" },
  completedMeta: { fontSize: 12, color: colors.textSecondary },

  // Detail view
  heroImage: { width: "100%", aspectRatio: 1 },
  backBtn: {
    position: "absolute", top: 50, left: 16,
    width: 36, height: 36, borderRadius: 18,
    backgroundColor: "rgba(0,0,0,0.5)", justifyContent: "center", alignItems: "center",
  },
  detailContent: { padding: 20 },
  detailTitleAr: {
    fontSize: 26, color: colors.arabic, fontFamily: fontFamily.arabic,
    textAlign: "right", marginBottom: 4,
  },
  detailTitle: { fontSize: 22, fontWeight: "700", color: colors.text, textTransform: "capitalize" },
  detailMeta: { fontSize: 13, color: colors.textSecondary, marginTop: 4 },
  buttonRow: { flexDirection: "row", gap: 10, marginTop: 16, flexWrap: "wrap" },
  detailPlayBtn: {
    flexDirection: "row", alignItems: "center", gap: 8,
    backgroundColor: colors.accent,
    paddingHorizontal: 20, paddingVertical: 10, borderRadius: 24,
  },
  detailPlayText: { fontSize: 15, fontWeight: "600", color: "#fff" },
  completeBtn: {
    flexDirection: "row", alignItems: "center", gap: 6,
    backgroundColor: colors.gotIt,
    paddingHorizontal: 16, paddingVertical: 10, borderRadius: 24,
  },
  completeBtnText: { fontSize: 15, fontWeight: "600", color: "#fff" },
  feedbackText: {
    fontSize: 13, color: colors.gotIt, marginTop: 8, fontWeight: "500",
  },
  detailSummary: {
    fontSize: 14, color: colors.textSecondary, lineHeight: 21,
    marginTop: 20, fontStyle: "italic",
  },
  section: { marginTop: 20 },
  sectionLabel: {
    fontSize: 11, fontWeight: "600", color: colors.textSecondary,
    textTransform: "uppercase", letterSpacing: 0.5, marginBottom: 8,
  },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  chip: {
    backgroundColor: colors.surfaceLight, paddingHorizontal: 10, paddingVertical: 5,
    borderRadius: 8, flexDirection: "row", alignItems: "center", gap: 6,
  },
  chipAr: { fontSize: 16, color: colors.arabic, fontFamily: fontFamily.arabic },
  chipEn: { fontSize: 11, color: colors.textSecondary },
  sentRow: {
    flexDirection: "row", gap: 8, paddingVertical: 8,
    borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: colors.border,
  },
  sentNum: { fontSize: 11, color: colors.textSecondary, width: 18, textAlign: "right", paddingTop: 4 },
  sentAr: { ...arabicText(18, 28), color: colors.arabic, textAlign: "right" },
  sentEn: { fontSize: 13, color: colors.textSecondary, marginTop: 2 },

  // Sticky player
  stickyPlayer: {
    position: "absolute", bottom: 0, left: 0, right: 0,
    backgroundColor: colors.surface, borderTopWidth: 1, borderTopColor: colors.border,
    paddingHorizontal: 16, paddingTop: 10, paddingBottom: 30,
  },
  progressRow: { flexDirection: "row", alignItems: "center", gap: 8, marginBottom: 8 },
  barHit: { flex: 1, paddingVertical: 10, justifyContent: "center" },
  bar: { height: 5, backgroundColor: colors.surfaceLight, borderRadius: 3, overflow: "hidden" },
  barFill: { height: "100%", backgroundColor: colors.accent, borderRadius: 3 },
  time: { fontSize: 11, color: colors.textSecondary, fontVariant: ["tabular-nums"], width: 40, textAlign: "center" },
  controls: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", paddingHorizontal: 8 },
  skipBtn: { flexDirection: "row", alignItems: "center", gap: 3, padding: 6 },
  skipLabel: { fontSize: 12, fontWeight: "600", color: colors.textSecondary, fontVariant: ["tabular-nums"] },
  rateBtn: {
    minWidth: 48, paddingHorizontal: 8, paddingVertical: 5, borderRadius: 12,
    backgroundColor: colors.surfaceLight, alignItems: "center",
  },
  rateBtnText: { fontSize: 12, fontWeight: "700", color: colors.text, fontVariant: ["tabular-nums"] },
  rateBtnPlaceholder: { minWidth: 48 },
  miniPlayBtn: {
    width: 48, height: 48, borderRadius: 24, backgroundColor: colors.accent,
    justifyContent: "center", alignItems: "center",
  },
});
