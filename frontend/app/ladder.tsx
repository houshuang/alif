import { useCallback, useEffect, useRef, useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";
import { Audio } from "expo-av";
import { router } from "expo-router";
import { getLadderNext, getLadderStats, lookupReviewWord, submitLadderReview } from "../lib/api";
import {
  flushOutbox,
  LadderCard,
  LadderChoice,
  loadOutbox,
  mergeQueue,
  newReviewId,
  outcomeFor,
  saveOutbox,
} from "../lib/listening-ladder";
import { warmSpeech } from "../lib/review/hear-first";
import WordInfoCard from "../lib/review/WordInfoCard";
import { arabicText, colors, fontFamily, fonts } from "../lib/theme";
import { WordLookupResult } from "../lib/types";

type Lookup = { index: number; surface: string; result: WordLookupResult | null; loading: boolean };

export default function LadderScreen() {
  const [queue, setQueue] = useState<LadderCard[]>([]);
  const [error, setError] = useState(false);
  const [showArabic, setShowArabic] = useState(false);
  const [showEnglish, setShowEnglish] = useState(false);
  const [missed, setMissed] = useState<Set<number>>(new Set());
  const [oddSound, setOddSound] = useState(false);
  const [lookup, setLookup] = useState<Lookup | null>(null);
  const [lookupMinimized, setLookupMinimized] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [today, setToday] = useState<number | null>(null);
  const [byEar, setByEar] = useState<number | null>(null);
  const sound = useRef<Audio.Sound | null>(null);
  const playId = useRef(0);
  const lookupId = useRef(0);
  const replays = useRef(0);
  const shownAt = useRef(Date.now());
  const fetching = useRef(false);
  const answered = useRef<Set<number>>(new Set());
  // Outbox updates run one at a time, so two quick answers cannot overwrite each other.
  const outboxChain = useRef<Promise<void>>(Promise.resolve());
  const card = queue[0];
  const revealed = showArabic || showEnglish;

  const refill = useCallback(async (current: LadderCard[]) => {
    if (fetching.current) return;
    fetching.current = true;
    try {
      const next = await getLadderNext([...current.map(c => c.item_id), ...[...answered.current].slice(-100)]);
      setQueue(q => mergeQueue(q, next.cards, answered.current));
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
    setShowArabic(false);
    setShowEnglish(false);
    setMissed(new Set());
    setOddSound(false);
    lookupId.current += 1;
    setLookup(null);
    setLookupMinimized(false);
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

  const answer = (choice: LadderChoice) => {
    if (!card) return;
    const review = {
      item_id: card.item_id,
      outcome: outcomeFor(choice, revealed),
      rate: card.rate,
      replays: replays.current,
      missed_lemma_ids: [...new Set([...missed].map(i => card.words[i]?.lemma_id).filter((id): id is number => id != null))],
      response_ms: Date.now() - shownAt.current,
      client_review_id: newReviewId(),
      style: card.style ?? "full",
      odd_sound: oddSound,
    };
    answered.current.add(card.item_id);
    setToday(t => (t ?? 0) + 1);
    setQueue(q => q.slice(1));
    outboxChain.current = outboxChain.current
      .then(async () => saveOutbox(await flushOutbox([...(await loadOutbox()), review], submitLadderReview)))
      .catch(() => {});
  };

  // As in reading review: the first tap marks the word as not caught and opens its card,
  // a second tap on the same word clears both.
  const tapWord = async (index: number) => {
    if (!card) return;
    const word = card.words[index];
    if (missed.has(index)) {
      setMissed(prev => { const next = new Set(prev); next.delete(index); return next; });
      if (lookup?.index === index) { lookupId.current += 1; setLookup(null); }
      return;
    }
    setMissed(prev => new Set(prev).add(index));
    setLookupMinimized(false);
    if (word.lemma_id == null) {
      setLookup(null);
      return;
    }
    const id = ++lookupId.current;
    setLookup({ index, surface: word.surface, result: null, loading: true });
    try {
      const result = await lookupReviewWord(word.lemma_id);
      if (id === lookupId.current) setLookup({ index, surface: word.surface, result, loading: false });
    } catch {
      if (id === lookupId.current) setLookup(null);
    }
  };

  return (
    <SafeAreaView style={styles.screen} edges={["top"]}>
      <View style={styles.topBar}>
        <Text style={styles.title}>Easy Listening</Text>
        {today != null && <Text style={styles.pill}>{today} today</Text>}
        {byEar != null && <Text style={styles.pill}>{Math.round(byEar * 100)}% by ear</Text>}
        {card?.style === "spoken" && <Text style={styles.pill}>no endings</Text>}
      </View>

      {!card && !error && <ActivityIndicator style={{ marginTop: 40 }} color={colors.accent} />}
      {!card && error && <Text style={styles.error}>Sentences could not load</Text>}

      {card && (
        <>
          <ScrollView contentContainerStyle={styles.sentenceArea}>
            <Pressable onPress={replay} style={revealed ? styles.smallReplay : styles.bigReplay}
              accessibilityRole="button" accessibilityLabel="Play the sentence again">
              <Ionicons name={playing ? "volume-high" : "play-circle-outline"} size={revealed ? 34 : 76} color={colors.listening} />
            </Pressable>
            {showArabic && (
              <Text style={styles.arabic}>
                {card.words.map((w, i) => (
                  <Text key={i}>
                    {i > 0 ? " " : null}
                    <Text onPress={() => tapWord(i)} style={missed.has(i) ? styles.missedWord : undefined}>{w.surface}</Text>
                  </Text>
                ))}
              </Text>
            )}
            {showEnglish && <Text style={styles.english}>{card.english_text}</Text>}
            {revealed && (
              <View style={styles.revealLinks}>
                {!showArabic && (
                  <Pressable onPress={() => setShowArabic(true)} hitSlop={8}>
                    <Text style={styles.revealLink}>Show Arabic</Text>
                  </Pressable>
                )}
                {!showEnglish && (
                  <Pressable onPress={() => setShowEnglish(true)} hitSlop={8}>
                    <Text style={styles.revealLink}>Show translation</Text>
                  </Pressable>
                )}
                {showArabic && (
                  <Pressable onPress={() => answer("too_hard")} hitSlop={8}
                    accessibilityHint="Not understood even when reading. The sentence will not come back.">
                    <Text style={styles.tooHardLink}>Too hard even to read</Text>
                  </Pressable>
                )}
                {showArabic && (
                  <Pressable onPress={() => setOddSound(v => !v)} hitSlop={8} accessibilityRole="checkbox"
                    accessibilityState={{ checked: oddSound }}
                    accessibilityHint="A sound in the audio seemed wrong. Sent with your answer so the clip can be checked.">
                    <Text style={oddSound ? styles.oddSoundOn : styles.tooHardLink}>
                      <Ionicons name={oddSound ? "flag" : "flag-outline"} size={14} /> Odd sound
                    </Text>
                  </Pressable>
                )}
              </View>
            )}
          </ScrollView>

          {lookup && (
            <View style={styles.wordDock}>
              {lookupMinimized ? (
                <Pressable onPress={() => setLookupMinimized(false)} style={styles.restore}>
                  <Ionicons name="chevron-up" size={18} color={colors.textSecondary} />
                  <Text style={styles.restoreText}>{lookup.surface}</Text>
                </Pressable>
              ) : (
                <ScrollView style={styles.wordDockScroll} nestedScrollEnabled>
                  <WordInfoCard
                    minimal
                    result={lookup.result}
                    loading={lookup.loading}
                    surfaceForm={lookup.surface}
                    markState="missed"
                    showMeaning
                    reserveSpace={false}
                    onMinimize={() => setLookupMinimized(true)}
                    onOpenDetails={() => lookup.result && router.push(`/word/${lookup.result.lemma_id}`)}
                    onNavigateToDetail={(id) => router.push(`/word/${id}`)}
                    onNavigateToPattern={(wazn) => router.push(`/pattern/${encodeURIComponent(wazn)}`)}
                    onNavigateToRoot={(rootId) => router.push(`/root/${rootId}`)}
                  />
                </ScrollView>
              )}
            </View>
          )}

          <View style={styles.actionRow}>
            {revealed ? (
              <>
                <Pressable style={[styles.actionButton, styles.missButton]} onPress={() => answer("missed")}>
                  <Text style={styles.missText}>Missed</Text>
                </Pressable>
                <Pressable style={[styles.actionButton, styles.partlyButton]} onPress={() => answer("partly")}>
                  <Text style={styles.actionText}>Partly</Text>
                </Pressable>
                <Pressable style={[styles.actionButton, styles.gotItButton]} onPress={() => answer("had")}>
                  <Text style={styles.actionText}>Had it</Text>
                </Pressable>
              </>
            ) : (
              <>
                <Pressable style={[styles.actionButton, styles.revealButton]} onPress={() => setShowArabic(true)}>
                  <Text style={styles.revealText}>Show Arabic</Text>
                </Pressable>
                <Pressable style={[styles.actionButton, styles.partlyButton]} onPress={() => { setShowArabic(true); setShowEnglish(true); }}>
                  <Text style={styles.actionText}>Translation</Text>
                </Pressable>
                <Pressable style={[styles.actionButton, styles.gotItButton]} onPress={() => answer("had")}>
                  <Text style={styles.actionText}>Understood</Text>
                </Pressable>
              </>
            )}
          </View>
        </>
      )}
    </SafeAreaView>
  );
}

// Button colours and sizes follow the reading review (app/index.tsx actionRow/actionButton).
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
  sentenceArea: { flexGrow: 1, justifyContent: "center", alignItems: "center", gap: 18, padding: 20 },
  bigReplay: { padding: 24 },
  smallReplay: { padding: 6 },
  arabic: {
    ...arabicText(fonts.arabicSentence, 64),
    fontFamily: fontFamily.arabic,
    color: colors.arabic,
    writingDirection: "rtl",
    textAlign: "center",
  },
  oddSoundOn: { color: colors.missed, fontSize: 15, fontWeight: "600" },
  missedWord: { color: colors.missed, textDecorationLine: "underline", textDecorationColor: colors.missed },
  english: { fontSize: 20, color: colors.text, fontWeight: "600", textAlign: "center" },
  revealLinks: { flexDirection: "row", flexWrap: "wrap", justifyContent: "center", gap: 24 },
  revealLink: { color: colors.accent, fontSize: 15 },
  tooHardLink: { color: colors.textSecondary, fontSize: 15 },
  wordDock: { maxHeight: "40%", borderTopWidth: 1, borderTopColor: colors.border, paddingHorizontal: 12, paddingTop: 4 },
  wordDockScroll: { flexGrow: 0 },
  restore: { minHeight: 44, flexDirection: "row", alignItems: "center", gap: 6, justifyContent: "center" },
  restoreText: { color: colors.textSecondary, fontSize: 16, fontFamily: fontFamily.arabic },
  actionRow: { flexDirection: "row", gap: 10, paddingHorizontal: 14, paddingTop: 8, paddingBottom: 12 },
  actionButton: { flex: 1, minHeight: 52, paddingVertical: 10, borderRadius: 14, alignItems: "center", justifyContent: "center" },
  actionText: { color: "#fff", fontSize: 15, fontWeight: "600" },
  gotItButton: { backgroundColor: colors.gotIt },
  partlyButton: { backgroundColor: colors.accent },
  revealButton: { backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.accent + "66" },
  revealText: { color: colors.accent, fontSize: 15, fontWeight: "600" },
  missButton: { backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.missed + "66" },
  missText: { color: colors.missed, fontSize: 15, fontWeight: "600" },
});
