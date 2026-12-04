import { useCallback, useEffect, useRef, useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";
import { Audio } from "expo-av";
import { router } from "expo-router";
import { getLadderNext, getLadderStats, submitLadderReview } from "../lib/api";
import {
  answersFor,
  flushOutbox,
  LadderCard,
  LadderOutcome,
  LadderStage,
  loadOutbox,
  mergeQueue,
  newReviewId,
  saveOutbox,
  stageAfterTranslation,
} from "../lib/listening-ladder";
import { warmSpeech } from "../lib/review/hear-first";
import { arabicText, colors } from "../lib/theme";

export default function LadderScreen() {
  const [queue, setQueue] = useState<LadderCard[]>([]);
  const [error, setError] = useState(false);
  const [stage, setStage] = useState<LadderStage>("listen");
  const [missed, setMissed] = useState<Set<number>>(new Set());
  const [playing, setPlaying] = useState(false);
  const [today, setToday] = useState<number | null>(null);
  const [byEar, setByEar] = useState<number | null>(null);
  const sound = useRef<Audio.Sound | null>(null);
  const playId = useRef(0);
  const replays = useRef(0);
  const shownAt = useRef(Date.now());
  const fetching = useRef(false);
  // Outbox updates run one at a time, so two quick answers cannot overwrite each other.
  const outboxChain = useRef<Promise<void>>(Promise.resolve());
  const card = queue[0];

  const refill = useCallback(async (current: LadderCard[]) => {
    if (fetching.current) return;
    fetching.current = true;
    try {
      const next = await getLadderNext(current.map(c => c.item_id));
      setQueue(q => mergeQueue(q, next.cards));
      setError(false);
    } catch {
      setError(true);
    } finally {
      fetching.current = false;
    }
  }, []);

  useEffect(() => {
    Audio.setAudioModeAsync({ playsInSilentModeIOS: true }).catch(() => {});
    refill([]);
    getLadderStats().then(s => { setToday(s.today); setByEar(s.by_ear_recent); }).catch(() => {});
    outboxChain.current = outboxChain.current
      .then(async () => saveOutbox(await flushOutbox(await loadOutbox(), submitLadderReview)))
      .catch(() => {});
    return () => {
      playId.current += 1;
      sound.current?.unloadAsync().catch(() => {});
      sound.current = null;
    };
  }, [refill]);

  const play = useCallback(async (c: LadderCard) => {
    const id = ++playId.current;
    const old = sound.current;
    sound.current = null;
    old?.unloadAsync().catch(() => {});
    try {
      const { sound: s } = await Audio.Sound.createAsync({ uri: c.audio_url }, { shouldPlay: false }, status => {
        if (status.isLoaded && status.didJustFinish && id === playId.current) setPlaying(false);
      });
      if (id !== playId.current) {
        s.unloadAsync().catch(() => {});
        return;
      }
      sound.current = s;
      setPlaying(true);
      await s.playAsync();
    } catch {
      if (id === playId.current) setPlaying(false);
    }
  }, []);

  useEffect(() => {
    if (!card) return;
    setStage("listen");
    setMissed(new Set());
    replays.current = 0;
    shownAt.current = Date.now();
    play(card);
    warmSpeech(queue.slice(1, 3).map(c => c.audio_url));
    if (queue.length <= 2) refill(queue);
    // Runs once per card; the queue tail changing must not replay the sentence.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [card?.item_id]);

  const replay = () => {
    if (!card) return;
    replays.current += 1;
    play(card);
  };

  const answer = (outcome: LadderOutcome) => {
    if (!card) return;
    const review = {
      item_id: card.item_id,
      outcome,
      rate: card.rate,
      replays: replays.current,
      missed_lemma_ids: [...missed],
      response_ms: Date.now() - shownAt.current,
      client_review_id: newReviewId(),
    };
    setToday(t => (t ?? 0) + 1);
    setQueue(q => q.slice(1));
    outboxChain.current = outboxChain.current
      .then(async () => saveOutbox(await flushOutbox([...(await loadOutbox()), review], submitLadderReview)))
      .catch(() => {});
  };

  const toggleMissed = (lemmaId: number | null) => {
    if (lemmaId == null) return;
    setMissed(prev => {
      const next = new Set(prev);
      if (next.has(lemmaId)) next.delete(lemmaId);
      else next.add(lemmaId);
      return next;
    });
  };

  const showArabic = stage !== "listen" && stage !== "check";
  const showEnglish = stage === "check" || stage === "check_after_text";

  return (
    <SafeAreaView style={styles.screen} edges={["top"]}>
      <View style={styles.topBar}>
        <Pressable onPress={() => router.back()} hitSlop={12} accessibilityLabel="Back">
          <Ionicons name="chevron-back" size={24} color={colors.text} />
        </Pressable>
        <Text style={styles.title}>Easy Listening</Text>
        {today != null && <Text style={styles.pill}>{today} today</Text>}
        {byEar != null && <Text style={styles.pill}>{Math.round(byEar * 100)}% by ear</Text>}
      </View>

      {!card && !error && <ActivityIndicator style={{ marginTop: 40 }} color={colors.accent} />}
      {!card && error && <Text style={styles.error}>Sentences could not load</Text>}

      {card && (
        <View style={styles.card}>
          <View style={styles.textArea}>
            {showArabic ? (
              <View style={styles.words}>
                {card.words.map((w, i) => (
                  <Pressable key={i} onPress={() => toggleMissed(w.lemma_id)} hitSlop={4}>
                    <Text style={[styles.arabic, w.lemma_id != null && missed.has(w.lemma_id) && styles.missedWord]}>
                      {w.surface}
                    </Text>
                  </Pressable>
                ))}
              </View>
            ) : (
              <Pressable onPress={replay} style={styles.bigReplay} accessibilityLabel="Replay">
                <Ionicons name={playing ? "volume-high" : "play-circle-outline"} size={72} color={colors.listening} />
              </Pressable>
            )}
            {showEnglish && <Text style={styles.english}>{card.english_text}</Text>}
          </View>

          <View style={styles.actions}>
            {showArabic && (
              <Pressable onPress={replay} style={styles.secondary}>
                <Ionicons name="refresh" size={18} color={colors.text} />
                <Text style={styles.secondaryText}>Replay</Text>
              </Pressable>
            )}
            {stage === "listen" && (
              <Pressable onPress={() => setStage("arabic")} style={styles.secondary}>
                <Text style={styles.secondaryText}>Show Arabic</Text>
              </Pressable>
            )}
            {(stage === "listen" || stage === "arabic") && (
              <Pressable onPress={() => setStage(stageAfterTranslation(stage))} style={styles.secondary}>
                <Text style={styles.secondaryText}>Show translation</Text>
              </Pressable>
            )}
            {stage === "check" && (
              <Pressable onPress={() => setStage("check_after_text")} style={styles.secondary}>
                <Text style={styles.secondaryText}>Show Arabic</Text>
              </Pressable>
            )}
            {answersFor(stage).map(a => (
              <Pressable key={a.outcome} onPress={() => answer(a.outcome)} style={[styles.primary, a.outcome === "none" && styles.primaryMiss]}>
                <Text style={styles.primaryText}>{a.label}</Text>
              </Pressable>
            ))}
          </View>
        </View>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg },
  topBar: { flexDirection: "row", alignItems: "center", gap: 10, paddingHorizontal: 14, paddingVertical: 8 },
  title: { flex: 1, color: colors.text, fontSize: 16, fontWeight: "600" },
  pill: {
    color: colors.textSecondary,
    fontSize: 12,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: 10,
    paddingHorizontal: 8,
    paddingVertical: 2,
  },
  error: { color: colors.textSecondary, textAlign: "center", marginTop: 40 },
  card: { flex: 1, margin: 14, justifyContent: "space-between" },
  textArea: { flex: 1, justifyContent: "center", alignItems: "center", gap: 20 },
  bigReplay: { padding: 24 },
  words: { flexDirection: "row-reverse", flexWrap: "wrap", justifyContent: "center", gap: 8 },
  arabic: { ...arabicText(30), color: colors.arabic },
  missedWord: { color: colors.missed },
  english: { color: colors.textSecondary, fontSize: 17, textAlign: "center", lineHeight: 24 },
  actions: { gap: 10, paddingBottom: 12 },
  secondary: {
    flexDirection: "row",
    justifyContent: "center",
    alignItems: "center",
    gap: 6,
    minHeight: 44,
    borderRadius: 10,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.border,
  },
  secondaryText: { color: colors.text, fontSize: 15 },
  primary: { minHeight: 48, borderRadius: 10, justifyContent: "center", alignItems: "center", backgroundColor: colors.listening },
  primaryMiss: { backgroundColor: colors.surfaceLight },
  primaryText: { color: "#fff", fontSize: 16, fontWeight: "600" },
});
