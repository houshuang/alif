import { useState, useEffect, useLayoutEffect, useRef, useCallback, useMemo, useContext } from "react";
import {
  View,
  Text,
  Pressable,
  StyleSheet,
  ActivityIndicator,
  ScrollView,
  Animated,
  Platform,
  AppState,
  KeyboardAvoidingView,
  useWindowDimensions,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { ReviewLaunchReadyContext } from "../lib/launch-ready";
import { useRouter, useNavigation, useFocusEffect } from "expo-router";
import { Audio } from "expo-av";
import { Ionicons } from "@expo/vector-icons";
import { colors, fonts, fontFamily, arabicFontForSentence, ltr, arabicText } from "../lib/theme";
import { showMnemonic } from "../lib/feature-flags";
import {
  getSentenceReviewSession,
  fetchFreshSession,
  submitSentenceReview,
  undoSentenceReview,
  acknowledgeReintro,
  acknowledgeExperimentIntro,
  submitVerseReview,
  getAnalytics,
  getSessionEnd,
  getTodayProgress,
  lookupReviewWord,
  prefetchSessions,
  topUpOfflineReserve,
  warmSentences,
  getGrammarLesson,
  introduceGrammarFeature,
  introduceWord,
  getWrapUpCards,
  getConfusionHelp,
  generateUuid,
  networkUnavailable,
  logCardShown,
  suspendWord,
  BASE_URL,
} from "../lib/api";
import {
  ReviewMode,
  ComprehensionSignal,
  SentenceReviewItem,
  SentenceReviewSession,
  IntroCandidate,
  ReintroCard,
  VerseCard,
  Analytics,
  SessionEndData,
  TodayProgress,
  WordLookupResult,
  ConfusionAnalysis,
  ConfusionCaptureIn,
  WordFailureCause,
  GrammarLesson,
  WrapUpCard,
} from "../lib/types";
import { posLabel, FormsRow, FormsStrip, GrammarRow, PlayButton } from "../lib/WordCardComponents";
import { SprintProvider, SprintStrip } from "../lib/review/SprintTracker";
import { syncEvents } from "../lib/sync-events";
import { dropCachedSession, getShownIntroLemmaIds, markIntroShown, getCachedGrammarLesson, activateCachedSession, flushOfflineWrites } from "../lib/offline-store";
import { markAnswered, recordLookupMs } from "../lib/perf-marks";
import { flushQueue } from "../lib/sync-queue";
import { useNetStatus } from "../lib/net-status";
import ActionMenu from "../lib/review/ActionMenu";
import SentenceInfoModal from "../lib/review/SentenceInfoModal";
import StoryInfoModal from "../lib/review/StoryInfoModal";
import WordInfoCard, { FocusWordMark } from "../lib/review/WordInfoCard";
import { ConfusorPrompt } from "../lib/review/ManualConfusionMatch";
import ConfusionPractice from "../lib/review/ConfusionPractice";
import { useConfusionPractice } from "../lib/review/use-confusion-practice";
import GrammarCheckCard from "../lib/review/GrammarCheckCard";
import { useGrammarInterlude } from "../lib/review/use-grammar-interlude";
import { useReadingTimer } from "../lib/review/use-reading-timer";
import { loadHearFirst, saveHearFirst, speechUrl, warmSpeech } from "../lib/review/hear-first";
import { WordDetailsModal } from "../lib/review/WordDetailsModal";
import { ConfusionPicker } from "../lib/review/ConfusionPicker";
import { ChainRow, PhraseList, SenseList } from "../lib/review/WordCardParts";
import { isNamedMixUp } from "../lib/review/confusion-suggestions";
import { headlineMeanings } from "../lib/review/dock-panel-model";
import { AssistedRecognitionCauses } from "../lib/review/AssistedRecognitionCauses";
import { canSkipDueObligations } from "../lib/review/auto-skip";
import {
  RETEST_PROTOCOL_VERSION,
  pickReadyRetest,
} from "../lib/review/retest";
import { loadRetests, saveRetests } from "../lib/review/retest-store";
import { AnsweredFollowups, followupStillOwed, loadAnsweredFollowups, saveAnsweredFollowups } from "../lib/review/followup-store";
import {
  itemHasExactReintroTest,
  reintrosWithinVisibleWindow,
} from "../lib/review/reintro-flow";
import { IntroducedWordsTable } from "../lib/IntroducedWordsTable";
import { GraduatedWordsTable } from "../lib/GraduatedWordsTable";
import { bestVocalizedDisplayForm } from "../lib/arabic-display";
import {
  EMPTY_TASHKEEL_INTERACTION,
  TashkeelCardInteraction,
  WORD_REVIEW_EVIDENCE_PROTOCOL_VERSION,
  failureCauseIndex,
  buildWordReviewEvidence,
  hasTashkeel,
  stripDiacritics,
  toggleFailureCause,
  toggleTashkeelInteraction,
} from "../lib/review/tashkeel-evidence";

type ReadingCardState = "front" | "back";
type ListeningCardState = "audio" | "arabic" | "answer";
type CardState = ReadingCardState | ListeningCardState;

interface SessionResults {
  total: number;
  gotIt: number;
  missed: number;
  noIdea: number;
}

interface WordOutcome {
  arabic: string;
  english: string | null;
  failed: boolean; // missed OR confused — display/manual-wrapup semantics
  rating1: boolean; // strictly rating-1 (missed / no_idea) — re-test eligibility
  prevState: string; // knowledge_state before this session
  canonical_lemma_id: number | null;
}

type SessionSlot =
  | { type: "sentence"; itemIndex: number }
  | { type: "intro"; candidateIndex: number }
  | { type: "experiment_intro"; introIndex: number }
  | { type: "verse"; verseIndex: number };

/**
 * Build an interleaved session: an intro card is emitted immediately before
 * the first sentence that contains its lemma, so the learner never sees a
 * word for the first time inside a sentence and then gets the intro card after.
 * Sentences without any intro-word overlap are scheduled first as a warm-up.
 */
function buildInterleavedSession(
  items: SentenceReviewItem[],
  introCards: ReintroCard[],
  introCandidates: IntroCandidate[],
  readingMode: boolean,
  verseCards: VerseCard[] = [],
  alreadyShownIntroLemmaIds: Set<number> = new Set(),
  reservedReintroCards: ReintroCard[] = [],
): SessionSlot[] {
  const reservedItemIndexes = Array.from(
    new Set(
      reservedReintroCards
        .map((card) => items.findIndex((item) => itemHasExactReintroTest(item, card)))
        .filter((index) => index >= 0),
    ),
  );
  const reservedItemIndexSet = new Set(reservedItemIndexes);
  const baseItemOrder = [
    ...reservedItemIndexes,
    ...items.map((_, index) => index).filter((index) => !reservedItemIndexSet.has(index)),
  ];

  // Drop intros for lemmas the user already saw this UI session — session startup
  // rebuilds slots on every prefetch; without this, an intro re-fires whenever
  // the server's ack hasn't propagated yet.
  if (alreadyShownIntroLemmaIds.size > 0) {
    introCards = introCards.filter((c) => !alreadyShownIntroLemmaIds.has(c.lemma_id));
  }
  // If no intro cards, just build sentence slots + deprecated intro candidates
  if (introCards.length === 0) {
    const slots: SessionSlot[] = baseItemOrder.map((i) => ({
      type: "sentence" as const,
      itemIndex: i,
    }));
    if (introCandidates.length > 0 && readingMode) {
      for (let ci = introCandidates.length - 1; ci >= 0; ci--) {
        const insertPos = Math.min(introCandidates[ci].insert_at, slots.length);
        slots.splice(insertPos, 0, { type: "intro" as const, candidateIndex: ci });
      }
    }
    return slots;
  }

  // 1. Map intro lemma → introIndex
  const lemmaToIntroIdx = new Map<number, number>();
  introCards.forEach((c, i) => lemmaToIntroIdx.set(c.lemma_id, i));

  // 2. For each sentence: which intro lemmas does it contain?
  const sentenceIntroWords: Set<number>[] = items.map((item) => {
    const overlap = new Set<number>();
    for (const w of item.words) {
      const ids = [w.lemma_id, w.canonical_lemma_id].filter(
        (id): id is number => typeof id === "number"
      );
      for (const id of ids) {
        if (lemmaToIntroIdx.has(id)) {
          overlap.add(id);
        }
      }
    }
    return overlap;
  });

  // 3. Order: 1-2 no-intro warm-ups → intro-bearing sentences (front-middle) →
  //    no-intro wind-down (back). The wind-down guarantees the last ~20% of
  //    the session is intro-free, so the learner finishes with practice, not
  //    a fresh-card flood (fixed 2026-04-27).
  const unreservedOrder = baseItemOrder.filter((i) => !reservedItemIndexSet.has(i));
  const noIntro = unreservedOrder.filter((i) => sentenceIntroWords[i].size === 0);
  const withIntro = unreservedOrder.filter((i) => sentenceIntroWords[i].size > 0);
  const warmup = noIntro.slice(0, Math.min(2, noIntro.length));
  const winddown = noIntro.slice(warmup.length);
  const sentenceOrder = [
    ...reservedItemIndexes,
    ...warmup,
    ...withIntro,
    ...winddown,
  ];

  // 4. Walk in chosen order. Before each sentence, emit any unshown intro
  //    cards whose lemma appears in this sentence. Sentence-bound intros are
  //    never dropped; otherwise the user would see the word before its card.
  const INTRO_END_EXCLUSION = 0.20;
  const estimatedTotal = items.length + introCards.length;
  const introCutoff = Math.floor(estimatedTotal * (1 - INTRO_END_EXCLUSION));
  const shown = new Set<number>();
  const result: SessionSlot[] = [];

  for (const sentIdx of sentenceOrder) {
    for (const lemmaId of sentenceIntroWords[sentIdx]) {
      const introIdx = lemmaToIntroIdx.get(lemmaId);
      if (introIdx !== undefined && !shown.has(lemmaId)) {
        result.push({ type: "experiment_intro" as const, introIndex: introIdx });
        shown.add(lemmaId);
      }
    }
    result.push({ type: "sentence" as const, itemIndex: sentIdx });
  }

  // 5. Legacy textbook-preservation cards were intentionally card-only. The
  //    backend no longer emits them, but cached sessions may still contain one.
  const preservedTextbookOrphans = introCards
    .map((c, i) => ({ card: c, introIndex: i }))
    .filter(
      ({ card }) =>
        card.intro_kind === "textbook_preserve" && !shown.has(card.lemma_id),
    );
  if (preservedTextbookOrphans.length > 0) {
    const insertAt = Math.min(result.length, warmup.length);
    result.splice(
      insertAt,
      0,
      ...preservedTextbookOrphans.map(({ introIndex }) => ({
        type: "experiment_intro" as const,
        introIndex,
      })),
    );
    preservedTextbookOrphans.forEach(({ card }) => shown.add(card.lemma_id));
  }

  // 6. Flush orphan intros whose lemma never appeared in a session sentence,
  //    but only if they fit before the cutoff. Late orphans are dropped.
  introCards.forEach((c, i) => {
    if (!shown.has(c.lemma_id) && result.length < introCutoff) {
      result.push({ type: "experiment_intro" as const, introIndex: i });
      shown.add(c.lemma_id);
    }
  });

  // 7. Splice in deprecated intro_candidates at their insert_at positions
  if (introCandidates.length > 0 && readingMode) {
    for (let ci = introCandidates.length - 1; ci >= 0; ci--) {
      const insertPos = Math.min(introCandidates[ci].insert_at, result.length);
      result.splice(insertPos, 0, { type: "intro" as const, candidateIndex: ci });
    }
  }

  // 8. Splice in verse cards at evenly-spaced positions
  if (verseCards.length > 0) {
    const spacing = Math.floor(result.length / (verseCards.length + 1));
    for (let vi = verseCards.length - 1; vi >= 0; vi--) {
      const insertPos = Math.min(spacing * (vi + 1), result.length);
      result.splice(insertPos, 0, { type: "verse" as const, verseIndex: vi });
    }
  }

  return result;
}

function prepareSessionFlow(
  items: SentenceReviewItem[],
  introCards: ReintroCard[],
  introCandidates: IntroCandidate[],
  readingMode: boolean,
  verseCards: VerseCard[],
  alreadyShownIntroLemmaIds: Set<number>,
  reintroCandidates: ReintroCard[],
): { slots: SessionSlot[]; reintroCards: ReintroCard[] } {
  let pairedReintros = reintroCandidates.filter((card) =>
    items.some((item) => itemHasExactReintroTest(item, card)),
  );

  while (true) {
    const slots = buildInterleavedSession(
      items,
      introCards,
      introCandidates,
      readingMode,
      verseCards,
      alreadyShownIntroLemmaIds,
      pairedReintros,
    );
    const kept = reintrosWithinVisibleWindow(items, pairedReintros, slots);
    if (kept.length === pairedReintros.length) {
      return { slots, reintroCards: pairedReintros };
    }
    pairedReintros = kept;
  }
}

interface CardSnapshot {
  missedIndices: Set<number>;
  confusedIndices: Set<number>;
  signal: ComprehensionSignal;
  sentenceId: number | null;
  sentenceIds?: number[];
  primaryLemmaId: number;
  wordOutcomesBefore: Map<number, WordOutcome>;
  failureCausesByIndex: Record<number, WordFailureCause[]>;
  rating2PromptShownSentenceWordIds: Set<number>;
  failureCausePromptShownSentenceWordIds: Set<number>;
  tashkeelInteraction: TashkeelCardInteraction;
}

function passageSentenceIds(item: SentenceReviewItem): number[] | undefined {
  if (item.sentence_ids?.length) return item.sentence_ids;
  const ids = item.passage_sentences?.map((s) => s.sentence_id).filter((id) => id != null);
  return ids?.length ? ids : undefined;
}

function isPassageCard(item: SentenceReviewItem): boolean {
  return item.card_type === "passage";
}

function passageWordBreaks(item: SentenceReviewItem): { before: Set<number>; after: Set<number> } {
  const spans = item.passage_sentences;
  if (!spans || spans.length < 2) return { before: new Set(), after: new Set() };
  const before = new Set<number>();
  for (const span of spans.slice(1)) {
    if (span.start_index > 0 && span.start_index < item.words.length) {
      before.add(span.start_index);
    }
  }
  return { before, after: new Set() };
}

function passageLines(
  item: SentenceReviewItem,
  key: "english_translation" | "transliteration",
): string[] {
  const lines = item.passage_sentences
    ?.map((s) => s[key])
    .filter((line): line is string => !!line);
  if (lines?.length) return lines;
  const fallback = key === "english_translation" ? item.english_translation : item.transliteration;
  return fallback ? [fallback] : [];
}

// Maps higher verb forms to a short label describing their relationship to Form I
const VERB_FORM_RELATION: Record<string, string> = {
  form_2: "causative/intensive of",
  form_3: "reciprocal of",
  form_4: "causative of",
  form_5: "reflexive of (Form II)",
  form_6: "reciprocal reflexive of (Form III)",
  form_7: "passive/reflexive of",
  form_8: "middle voice of",
  form_9: "color/physical state of",
  form_10: "seeks/considers",
};

function getFormIBase(
  wazn: string | null | undefined,
  rootFamily: { lemma_id: number; lemma_ar: string; gloss_en: string | null; pos: string | null; wazn?: string | null }[]
): { lemma_id: number; lemma_ar: string; gloss_en: string | null } | null {
  if (!wazn || !VERB_FORM_RELATION[wazn]) return null;
  return rootFamily.find((s) => s.wazn === "form_1" && s.pos === "verb") ?? null;
}

// Track grammar features already introduced this app session to avoid
// showing them again from stale prefetched sessions
const introducedGrammarKeys = new Set<string>();

const FOLLOWUP_AFTER_RETRY_MS = 30 * 60 * 1000;
// Reason row under the word panel (44 + margin) and the dock's own border/padding.
const REASON_ROW_HEIGHT = 50;
const WORD_DOCK_PADDING = 12;

export default function ReadingScreen() {
  const launchReady = useContext(ReviewLaunchReadyContext);
  const activated = useRef(false);
  if (launchReady) activated.current = true;
  // Preserve an existing review session when changing tabs, but do not create
  // one while cold-start restoration briefly resolves to the root screen.
  return activated.current ? <ReadingSessionScreen /> : null;
}

function ReadingSessionScreen() {
  return <SprintProvider><ReviewScreen fixedMode="reading" /></SprintProvider>;
}

export function ReviewScreen({ fixedMode }: { fixedMode: ReviewMode }) {
  const mode = fixedMode;
  const online = useNetStatus();
  const insets = useSafeAreaInsets();
  const { height: viewportHeight } = useWindowDimensions();
  // The word panel takes the room the sentence leaves, between today's fixed
  // cap (so long sentences keep their space) and 60% of the reading region.
  const [readingRegionHeight, setReadingRegionHeight] = useState(0);
  const [sentenceContentHeight, setSentenceContentHeight] = useState(0);
  // With the reason row shown, panel + row together keep the old floor.
  const wordPanelMaxHeight = (reasonRowShown: boolean) => {
    const floor = Math.min(256, viewportHeight * 0.32) - (reasonRowShown ? REASON_ROW_HEIGHT : 0);
    if (readingRegionHeight <= 0 || sentenceContentHeight <= 0) return floor;
    const free = readingRegionHeight - sentenceContentHeight - WORD_DOCK_PADDING
      - (reasonRowShown ? REASON_ROW_HEIGHT : 0);
    return Math.max(floor, Math.min(readingRegionHeight * 0.6, free));
  };
  const router = useRouter();
  const navigation = useNavigation();
  const [lookupMinimized, setLookupMinimized] = useState(false);
  const [confusionPopoverOpen, setConfusionPopoverOpen] = useState(false);
  const [largeWordOpen, setLargeWordOpen] = useState(false);
  const [sentenceSession, setSentenceSession] =
    useState<SentenceReviewSession | null>(null);
  const confusionPractice = useConfusionPractice(sentenceSession?.session_id ?? null, mode === "reading");
  const grammarInterlude = useGrammarInterlude(sentenceSession?.session_id ?? null, mode === "reading");
  const [cardIndex, setCardIndex] = useState(0);
  const [cardState, setCardState] = useState<CardState>("front");
  const [loading, setLoading] = useState(true);
  const [results, setResults] = useState<SessionResults | null>(null);
  const [missedIndices, setMissedIndices] = useState<Set<number>>(new Set());
  const [confusedIndices, setConfusedIndices] = useState<Set<number>>(new Set());
  const [audioPlaying, setAudioPlaying] = useState(false);
  const [autoIntroduced, setAutoIntroduced] = useState<IntroCandidate[]>([]);
  const [lookupResult, setLookupResult] = useState<WordLookupResult | null>(null);
  const [lookupSurfaceForm, setLookupSurfaceForm] = useState<string | null>(null);
  const [lookupLemmaId, setLookupLemmaId] = useState<number | null>(null);
  const [focusedWordMark, setFocusedWordMark] = useState<FocusWordMark | null>(null);
  const [lookupLoading, setLookupLoading] = useState(false);
  const [lookupShowMeaning, setLookupShowMeaning] = useState(false);
  const [lookupSurfaceTranslit, setLookupSurfaceTranslit] = useState<string | null>(null);
  const [confusionData, setConfusionData] = useState<ConfusionAnalysis | null>(null);
  const [confusionCandidateLemmaIds, setConfusionCandidateLemmaIds] = useState<Record<number, number[]>>({});
  const [confusionCaptures, setConfusionCaptures] = useState<Record<number, ConfusionCaptureIn>>({});
  // "Mixed up" on a word card: the picker and its look-alike data for the current card.
  const [wrapUpMixOpen, setWrapUpMixOpen] = useState(false);
  const [wrapUpMixData, setWrapUpMixData] = useState<ConfusionAnalysis | null>(null);
  const wrapUpMixRequestRef = useRef(0);
  const [failureCausesByIndex, setFailureCausesByIndex] = useState<
    Record<number, WordFailureCause[]>
  >({});
  const [
    rating2PromptShownSentenceWordIds,
    setRating2PromptShownSentenceWordIds,
  ] = useState<Set<number>>(new Set());
  const [
    failureCausePromptShownSentenceWordIds,
    setFailureCausePromptShownSentenceWordIds,
  ] = useState<Set<number>>(new Set());
  const [tashkeelInteraction, setTashkeelInteraction] = useState<
    TashkeelCardInteraction
  >(EMPTY_TASHKEEL_INTERACTION);
  const [tappedOrder, setTappedOrder] = useState<number[]>([]);
  const [tappedCursor, setTappedCursor] = useState(-1);
  const tappedCacheRef = useRef<Map<number, TappedEntry>>(new Map());
  const [audioPlayCount, setAudioPlayCount] = useState(0);
  const [hearFirst, setHearFirst] = useState(false);
  // True while a hear-first card hides its Arabic, until the learner taps Reveal.
  const [audioGate, setAudioGate] = useState(false);
  const [lookupCount, setLookupCount] = useState(0);
  const [submittingReview, setSubmittingReview] = useState(false);
  const [wordOutcomes, setWordOutcomes] = useState<Map<number, WordOutcome>>(new Map());
  const [reintroCards, setReintroCards] = useState<ReintroCard[]>([]);
  const [reintroIndex, setReintroIndex] = useState(0);
  const [experimentIntroCards, setExperimentIntroCards] = useState<ReintroCard[]>([]);
  // Track intro lemmas already shown to the user (last 24h), so cached
  // sessions and background refreshes don't replay them. Backed by AsyncStorage
  // so it survives component remounts (iOS app suspend/restore). useRef-only
  // dedup was insufficient — bug observed 2026-05-06 sessions 4-5: lemmas
  // 308/345/3103/255/321 each fired 2-4× across resumed sessions because the
  // ref reset on remount and the cached AsyncStorage session still listed
  // them as intros.
  const shownIntroLemmaIdsRef = useRef<Set<number>>(new Set());
  const [verseCards, setVerseCards] = useState<VerseCard[]>([]);
  const [verseFlipped, setVerseFlipped] = useState(false);
  const [verseTappedIdx, setVerseTappedIdx] = useState<number | null>(null);
  const [verseLookedUp, setVerseLookedUp] = useState<Set<number>>(new Set());
  const verseShowTimeRef = useRef<number>(0);
  const [grammarLessons, setGrammarLessons] = useState<GrammarLesson[]>([]);
  const [grammarLessonIndex, setGrammarLessonIndex] = useState(0);
  const [grammarLessonsLoading, setGrammarLessonsLoading] = useState(false);
  const [sessionSlots, setSessionSlots] = useState<SessionSlot[]>([]);
  const [introducedLemmaIds, setIntroducedLemmaIds] = useState<Set<number>>(new Set());
  const [cardReviewIds, setCardReviewIds] = useState<(string | null)[]>([]);
  const [cardSnapshots, setCardSnapshots] = useState<CardSnapshot[]>([]);
  const [undoing, setUndoing] = useState(false);
  const [wrapUpCards, setWrapUpCards] = useState<WrapUpCard[]>([]);
  const [wrapUpIndex, setWrapUpIndex] = useState(0);
  const [wrapUpRevealed, setWrapUpRevealed] = useState(false);
  const [inWrapUp, setInWrapUp] = useState(false);
  // Protocol v3: elapsed-time checks are independent of batch boundaries.
  const [wrapUpVariant, setWrapUpVariant] = useState<"wrapup" | "checkpoint" | "followup">("wrapup");
  // Phrase follow-ups delivered with the session; shown between sentence cards.
  const followupQueueRef = useRef<WrapUpCard[]>([]);
  const followupAnsweredRef = useRef<AnsweredFollowups>(new Map());
  const lastFollowupCardIndexRef = useRef(-1);
  // When each word's same-day word card was last answered: a phrase follow-up
  // minutes later would only test short-term memory.
  const retryAnsweredAtRef = useRef<Map<number, number>>(new Map());
  const retestQueueRef = useRef<Array<{ lemmaId: number; failedAtMs: number; cardsSince: number }>>([]);
  // Words whose latest miss named a mix-up: no missed-word cards (retry, follow-up,
  // wrap-up) until a later miss without one; the pair practice takes over.
  const mixedUpRef = useRef(new Set<number>());
  const lastCheckpointAtRef = useRef(0);
  const checkpointBoundaryRef = useRef(0);
  const [sessionStopped, setSessionStopped] = useState(false);
  const [todayCard, setTodayCard] = useState<TodayProgress | "loading" | null>(null);
  const continuingRef = useRef(false);
  const checkpointFetchingRef = useRef(false);
  // A due quick check is being fetched: show nothing instead of the next card,
  // which would otherwise flash before the check replaces it.
  const [checkpointPending, setCheckpointPending] = useState(false);
  const [seenLemmaIds, setSeenLemmaIds] = useState<Set<number>>(new Set());
  const [sentenceInfoVisible, setSentenceInfoVisible] = useState(false);
  const [storyInfoVisible, setStoryInfoVisible] = useState(false);
  const showTime = useRef<number>(0);
  const readingTimingRef = useRef<ReturnType<typeof useReadingTimer> | null>(null);
  const soundRef = useRef<Audio.Sound | null>(null);
  // Bumped by every stop or new play, so a load that finishes late discards itself.
  const soundGenRef = useRef(0);
  const lookupRequestRef = useRef(0);
  const prefetchTriggered = useRef(false);
  const sessionLoadGeneration = useRef(0);
  const loadingSessionRef = useRef(false);
  const reviewHydratedRef = useRef(false);
  const introScrollRef = useRef<ScrollView>(null);

  const resetSentenceCardUi = useCallback((nextState?: CardState) => {
    setConfusionPopoverOpen(false); setLargeWordOpen(false);
    lookupRequestRef.current += 1;
    setCardState(nextState ?? (mode === "listening" ? "audio" : "front"));
    setMissedIndices(new Set());
    setConfusedIndices(new Set());
    setTappedOrder([]);
    setTappedCursor(-1);
    tappedCacheRef.current = new Map();
    setAudioPlaying(false);
    setAudioPlayCount(0);
    setLookupCount(0);
    setLookupResult(null);
    setLookupSurfaceForm(null);
    setLookupLemmaId(null);
    setFocusedWordMark(null);
    setLookupLoading(false);
    setLookupShowMeaning(false);
    setConfusionData(null);
    setConfusionCandidateLemmaIds({});
    setConfusionCaptures({});
    setFailureCausesByIndex({});
    setRating2PromptShownSentenceWordIds(new Set());
    setFailureCausePromptShownSentenceWordIds(new Set());
    setTashkeelInteraction(EMPTY_TASHKEEL_INTERACTION);
  }, [mode]);

  const totalCards = sentenceSession
    ? (sessionSlots.length > 0 ? sessionSlots.length : sentenceSession.items.length)
    : 0;
  const currentSlot: SessionSlot | null = sentenceSession && sessionSlots.length > 0
    ? sessionSlots[cardIndex] ?? null
    : null;
  const isIntroSlot = currentSlot?.type === "intro";
  const isExperimentIntroSlot = currentSlot?.type === "experiment_intro";
  const isVerseSlot = currentSlot?.type === "verse";
  const sentenceItemIndex = currentSlot?.type === "sentence" ? currentSlot.itemIndex : cardIndex;
  const focusedReviewWordIndex =
    tappedCursor >= 0 && tappedCursor < tappedOrder.length
      ? tappedOrder[tappedCursor]
      : null;
  useEffect(() => { setConfusionPopoverOpen(false); setLargeWordOpen(false); }, [focusedReviewWordIndex, cardIndex, lookupMinimized]);
  const activeAssistedRecognitionIndex = useMemo(
    () =>
      failureCauseIndex(
        missedIndices,
        confusedIndices,
        tappedOrder,
        focusedReviewWordIndex,
      ),
    [confusedIndices, focusedReviewWordIndex, missedIndices, tappedOrder],
  );

  useEffect(() => {
    if (
      mode !== "reading"
      || cardState !== "back"
      || activeAssistedRecognitionIndex == null
      || (currentSlot != null && currentSlot.type !== "sentence")
    ) {
      return;
    }
    const sentenceWordId =
      sentenceSession?.items[sentenceItemIndex]?.words[
        activeAssistedRecognitionIndex
      ]?.sentence_word_id;
    if (sentenceWordId == null) return;
    setFailureCausePromptShownSentenceWordIds((previous) => {
      if (previous.has(sentenceWordId)) return previous;
      const next = new Set(previous);
      next.add(sentenceWordId);
      return next;
    });
    if (confusedIndices.has(activeAssistedRecognitionIndex)) {
      setRating2PromptShownSentenceWordIds((previous) => {
        if (previous.has(sentenceWordId)) return previous;
        const next = new Set(previous);
        next.add(sentenceWordId);
        return next;
      });
    }
  }, [
    activeAssistedRecognitionIndex,
    cardState,
    currentSlot,
    mode,
    sentenceItemIndex,
    sentenceSession,
    confusedIndices,
  ]);

  useEffect(() => {
    Audio.setAudioModeAsync({
      playsInSilentModeIOS: true,
      staysActiveInBackground: false,
    });
    // Hydrate the persisted shown-intro set BEFORE loading the session, so
    // buildInterleavedSession can filter out already-acked intros even on a
    // fresh component mount (iOS app suspend / restart).
    let disposed = false;
    (async () => {
      try {
        shownIntroLemmaIdsRef.current = await getShownIntroLemmaIds();
        const retries = await loadRetests();
        retestQueueRef.current = retries.queue;
        lastCheckpointAtRef.current = retries.lastShownAtMs;
        followupAnsweredRef.current = await loadAnsweredFollowups();
      } catch {
        shownIntroLemmaIdsRef.current = new Set();
      }
      if (!disposed) {
        reviewHydratedRef.current = true;
        await loadSession();
      }
    })();
    return () => {
      disposed = true;
      sessionLoadGeneration.current += 1;
      cleanupSound();
    };
  }, []);

  // Auto-skip intro cards for words already answered correctly in this session
  // and auto-skip duplicate sentence cards only when the primary lemma and
  // every due lemma covered by that card were already answered successfully.
  // Acquisition words are excluded: their queued repeat cards are the encoding
  // loop, especially right after an intro. A layout effect, so a skipped card
  // is never painted.
  useLayoutEffect(() => {
    if (!sentenceSession || sessionSlots.length === 0 || submittingReview) return;

    // Walk forward past every consecutive auto-skippable slot in one pass.
    // Doing it card-by-card across renders flashed each skipped card briefly
    // (one render per cardIndex bump). A single-pass jump avoids that flicker
    // and also handles the case where the LAST card itself is skippable —
    // the previous loop bailed because cardIndex+1 was out of bounds, leaving
    // the user stuck on a card whose answer was already known.
    const acknowledgedIntros: number[] = [];
    let target = cardIndex;
    while (target < sessionSlots.length) {
      const slot = sessionSlots[target];
      if (slot?.type === "experiment_intro") {
        const card = experimentIntroCards[slot.introIndex];
        const outcome = card ? wordOutcomes.get(card.lemma_id) : undefined;
        if (card && outcome && !outcome.failed) {
          acknowledgedIntros.push(card.lemma_id);
          target++;
          continue;
        }
      } else if (slot?.type === "sentence" && sentenceSession.items[slot.itemIndex]) {
        const item = sentenceSession.items[slot.itemIndex];
        const outcome = wordOutcomes.get(item.primary_lemma_id);
        const primaryWord = item.words.find(
          (w) => w.lemma_id === item.primary_lemma_id || w.canonical_lemma_id === item.primary_lemma_id,
        );
        const isAcquisitionRepeat = item.selection_info?.reason === "acquisition_repeat";
        const isAcquiringPrimary =
          primaryWord?.knowledge_state === "acquiring" ||
          item.selection_info?.word_reason?.startsWith("Acquiring");
        const dueObligationsCanBeSkipped = canSkipDueObligations(
          item.selection_info?.due_lemma_ids,
          item.words,
          wordOutcomes,
        );
        if (
          outcome &&
          !outcome.failed &&
          dueObligationsCanBeSkipped &&
          !isAcquisitionRepeat &&
          !isAcquiringPrimary
        ) {
          target++;
          continue;
        }
      }
      break;
    }

    if (target === cardIndex) return;

    for (const lemmaId of acknowledgedIntros) {
      shownIntroLemmaIdsRef.current.add(lemmaId);
      // Fire-and-forget the AsyncStorage write so the next prefetch (or app
      // remount) sees this intro as already-shown even if the network ack
      // hasn't reached the server yet. acknowledgeExperimentIntro also calls
      // markIntroShown internally, but doing it here too closes the gap if
      // the server POST fails.
      markIntroShown(lemmaId).catch(() => {});
      acknowledgeExperimentIntro(lemmaId, sentenceSession.session_id).catch(() => {});
    }

    if (target < sessionSlots.length) {
      markAnswered();
      resetSentenceCardUi();
      checkpointBoundaryRef.current += 1;
      setCardIndex(target);
    } else {
      // All remaining slots were skippable — end the session. We must bump
      // results.total to totalCards so isSessionDone fires (it compares
      // results.total to totalCards, and auto-skips never incremented it).
      setResults((prev) => ({
        ...(prev ?? { total: 0, gotIt: 0, missed: 0, noIdea: 0 }),
        total: totalCards,
      }));
    }
  }, [cardIndex, sessionSlots, experimentIntroCards, wordOutcomes, sentenceSession, submittingReview, resetSentenceCardUi, totalCards]);

  // A layout effect alone still mounts the next quiz before deciding what owns
  // this boundary. Admit only the exact slot checked below, including after an
  // interlude closes. This also keeps hidden sentences out of audio and timing.
  const [checkedSlot, setCheckedSlot] = useState<string | null>(null);
  const slotKey = sentenceSession ? `${sentenceSession.session_id}:${cardIndex}` : null;
  const interludeOpen = !!(confusionPractice.active || confusionPractice.matching || grammarInterlude.active);
  const slotBlocked = mode === "reading" && totalCards > 0 && (submittingReview || checkpointPending ||
    interludeOpen || sessionStopped || checkedSlot !== slotKey);
  const slotVisible = !slotBlocked && !loading && !todayCard && !inWrapUp
    && !(results && results.total >= totalCards)
    && grammarLessonIndex >= grammarLessons.length && reintroIndex >= reintroCards.length;

  useEffect(() => {
    if (slotVisible && (cardState === "front" || cardState === "audio")) {
      showTime.current = Date.now();
    }
  }, [slotVisible, cardIndex, cardState]);

  // Trace what the user actually sees on screen, card by card. Without this
  // we only had ack-driven events (`experiment_intro_shown`, `sentence_review`)
  // which fire on USER ACTION — invisible to a card that re-rendered, was
  // auto-skipped, or got replaced by a background prefetch. This event is
  // fire-and-forget and tagged so we can reconstruct the exact card sequence
  // the user experienced.
  useEffect(() => {
    if (!slotVisible || !sentenceSession || sessionSlots.length === 0) return;
    const slot = sessionSlots[cardIndex];
    if (!slot) return;
    const sid = sentenceSession.session_id;
    const total = sessionSlots.length;
    if (slot.type === "experiment_intro") {
      const card = experimentIntroCards[slot.introIndex];
      if (card) {
        logCardShown({
          card_type: "intro",
          session_id: sid,
          lemma_id: card.lemma_id,
          card_index: cardIndex,
          total_cards: total,
          detail: { times_seen: card.times_seen ?? 0, source: card.source ?? null },
        });
      }
    } else if (slot.type === "sentence") {
      const item = sentenceSession.items[slot.itemIndex];
      if (item) {
        const sentenceIds = passageSentenceIds(item);
        logCardShown({
          card_type: isPassageCard(item) ? "passage" : "sentence",
          session_id: sid,
          sentence_id: item.sentence_id,
          lemma_id: item.primary_lemma_id,
          card_index: cardIndex,
          total_cards: total,
          detail: sentenceIds ? {
            sentence_ids: sentenceIds,
            ...(item.passage_metadata ?? {}),
          } : undefined,
        });
      }
    } else if (slot.type === "verse") {
      const verse = verseCards[slot.verseIndex];
      if (verse) {
        logCardShown({
          card_type: "verse",
          session_id: sid,
          card_index: cardIndex,
          total_cards: total,
          detail: { verse_id: (verse as any).verse_id ?? null },
        });
      }
    }
  }, [slotVisible, cardIndex, sessionSlots, sentenceSession, experimentIntroCards, verseCards]);

  // Also trace the non-slot card flows (reintro, grammar, wrap-up).
  useEffect(() => {
    const card = reintroCards[reintroIndex];
    if (card) {
      logCardShown({
        card_type: "reintro",
        session_id: sentenceSession?.session_id,
        lemma_id: card.lemma_id,
        card_index: reintroIndex,
        total_cards: reintroCards.length,
      });
    }
  }, [reintroIndex, reintroCards, sentenceSession?.session_id]);

  useEffect(() => {
    const lesson = grammarLessons[grammarLessonIndex];
    if (lesson) {
      logCardShown({
        card_type: "grammar",
        session_id: sentenceSession?.session_id,
        card_index: grammarLessonIndex,
        total_cards: grammarLessons.length,
        detail: { feature_key: lesson.feature_key, is_refresher: !!lesson.is_refresher },
      });
    }
  }, [grammarLessonIndex, grammarLessons, sentenceSession?.session_id]);

  useEffect(() => {
    if (!inWrapUp) return;
    // Checkpoint cards log their own card_shown (with gap/cards-since detail)
    // at fire time in maybeFireCheckpoint.
    if (wrapUpVariant === "checkpoint" || wrapUpVariant === "followup") return;
    const card = wrapUpCards[wrapUpIndex];
    if (card) {
      logCardShown({
        card_type: "wrapup",
        session_id: sentenceSession?.session_id,
        lemma_id: card.lemma_id,
        card_index: wrapUpIndex,
        total_cards: wrapUpCards.length,
        detail: { v: RETEST_PROTOCOL_VERSION },
      });
    }
  }, [inWrapUp, wrapUpIndex, wrapUpCards, wrapUpVariant, sentenceSession?.session_id]);

  // Keep the owning session alive while a confusion lesson or match is visible.
  // Changing session IDs resets that practice, even if its modal is still open.
  // Batches are an implementation detail. Only an explicit Wrap Up stops practice.
  useEffect(() => {
    const done = results && results.total >= totalCards && totalCards > 0;
    if (!done || inWrapUp || sessionStopped || loading || submittingReview || continuingRef.current
      || confusionPractice.active || confusionPractice.matching || grammarInterlude.active) return;
    continuingRef.current = true;
    if (mode === "reading" && totalCards >= TODAY_CARD_MIN_BATCH) {
      // Shown at once so it never replaces a card the learner has started;
      // the figures fill in after the last answers have synced.
      setTodayCard("loading");
      logCardShown({ card_type: "progress", session_id: sentenceSession?.session_id ?? "" });
      void flushQueue().catch(() => {})
        .then(() => getTodayProgress())
        .then((data) => setTodayCard((cur) => (cur === "loading" ? data : cur)))
        .catch(() => setTodayCard((cur) => (cur === "loading" ? null : cur)));
    }
    void (async () => {
      if (sentenceSession) await dropCachedSession(mode, sentenceSession.session_id).catch(() => {});
      await loadSession();
    })().finally(() => { continuingRef.current = false; });
  }, [results, totalCards, inWrapUp, sessionStopped, loading, submittingReview, sentenceSession, mode, confusionPractice.active, confusionPractice.matching, grammarInterlude.active]);

  // Check only between cards; never replace a sentence the learner is reading.
  // A layout effect, so a due check is decided before the next card is painted.
  // The next batch loads behind the Today card, so wait until it is dismissed:
  // a word card would otherwise render in its place. Confusion practice owns
  // the same boundary; defer word checks until it closes, then reconsider them.
  useLayoutEffect(() => {
    if (mode !== "reading") return;
    if (loading || submittingReview || sessionStopped || todayCard ||
        confusionPractice.active || confusionPractice.matching || grammarInterlude.active ||
        (results && results.total >= totalCards) || cardIndex >= totalCards) {
      setCheckedSlot(null);
      return;
    }
    if (!maybeShowFollowup()) maybeFireCheckpoint();
    // A selected follow-up or pending request still takes render priority.
    setCheckedSlot(slotKey);
  }, [mode, loading, submittingReview, sessionStopped, slotKey, todayCard === null,
      confusionPractice.active, confusionPractice.matching, grammarInterlude.active, totalCards]);

  // TTS audio playback for listening mode — wait until session data is loaded
  useEffect(() => {
    if (cardState === "audio" && !loading && totalCards > 0) {
      playTtsAudio();
    }
    return () => {
      if (mode === "listening") cleanupSound();
    };
  }, [cardState, cardIndex, loading, totalCards]);

  // Warm sentence cache when nearing end of session
  useEffect(() => {
    if (totalCards > 0 && cardIndex >= totalCards - 3 && !prefetchTriggered.current) {
      prefetchTriggered.current = true;
      warmSentences().catch(() => {});
      prefetchSessions(mode, true).catch(() => {});
    }
  }, [cardIndex, totalCards, mode]);

  // Reload session when sync completes and user is between sessions
  useEffect(() => {
    return syncEvents.on("synced", () => {
      if (totalCards === 0 && reviewHydratedRef.current) {
        loadSession();
      }
    });
  }, [totalCards]);

  // Resume keeps the visible queue intact. Refresh only future content, and
  // retry when connectivity returns; API single-flight/throttling bounds work.
  useEffect(() => {
    const refresh = () => { prefetchSessions(mode).catch(() => {}); };
    const sub = AppState.addEventListener("change", state => {
      if (state === "active") refresh();
      if (state === "background") {
        // iOS may suspend the app any moment now: save first, then use the
        // remaining seconds to fill the offline reserve.
        flushOfflineWrites().catch(() => {});
        topUpOfflineReserve(mode).catch(() => {});
      }
    });
    const unsubscribe = syncEvents.on("online", refresh);
    return () => { sub.remove(); unsubscribe(); };
  }, [mode]);

  async function cleanupSound() {
    soundGenRef.current += 1;
    if (soundRef.current) {
      try {
        await soundRef.current.unloadAsync();
      } catch {}
      soundRef.current = null;
    }
  }

  async function playTtsAudio(slow = false) {
    setAudioPlaying(true);
    setAudioPlayCount(prev => prev + 1);
    const gen = ++soundGenRef.current;
    const previous = soundRef.current;
    soundRef.current = null;
    if (previous) await previous.unloadAsync().catch(() => {});

    const currentItem = !isIntroSlot
      ? sentenceSession?.items[sentenceItemIndex] ?? null
      : null;
    const audioUri = currentItem ? speechUrl(BASE_URL, currentItem) : null;

    if (!audioUri) {
      setAudioPlaying(false);
      return;
    }

    try {
      const { sound } = await Audio.Sound.createAsync({
        uri: audioUri,
      });
      if (gen !== soundGenRef.current) {
        void sound.unloadAsync().catch(() => {});
        return;
      }
      soundRef.current = sound;
      if (slow) {
        await sound.setRateAsync(0.6, true);
      }
      sound.setOnPlaybackStatusUpdate((status) => {
        if (status.isLoaded && status.didJustFinish) {
          setAudioPlaying(false);
        }
      });
      await sound.playAsync();
    } catch {
      setAudioPlaying(false);
    }
  }

  async function loadSession(newMode?: ReviewMode, skipCache?: boolean) {
    const m = newMode ?? mode;
    if (loadingSessionRef.current) return;
    loadingSessionRef.current = true;
    const generation = ++sessionLoadGeneration.current;
    setLoading(true);
    setSessionStopped(false);
    checkpointBoundaryRef.current += 1;
    setResults(null);
    setCardIndex(0);
    setCardState(m === "listening" ? "audio" : "front");
    setMissedIndices(new Set());
    setConfusedIndices(new Set());
    setTappedOrder([]);
    setTappedCursor(-1);
    tappedCacheRef.current = new Map();
    setAudioPlaying(false);
    setAutoIntroduced([]);
    setWordOutcomes(new Map());
    setSessionSlots([]);
    setIntroducedLemmaIds(new Set());
    setCardReviewIds([]);
    setCardSnapshots([]);
    setUndoing(false);
    setWrapUpCards([]);
    setWrapUpIndex(0);
    setWrapUpRevealed(false);
    setInWrapUp(false);
    setWrapUpVariant("wrapup");
    // NB: retestQueueRef deliberately survives session loads. The user reviews
    // in short fragments (sessions abandoned mid-way, explicitly restarted) — resetting here silently
    // discarded pending re-tests (observed
    // 2026-07-25: treatment failures in 2 consecutive fragments, 0 delivered).
    // Entries expire after 24 hours of wall-clock time instead.
    setSeenLemmaIds(new Set());
    setReintroCards([]);
    setReintroIndex(0);
    setExperimentIntroCards([]);
    // NB: do NOT reset shownIntroLemmaIdsRef here. The persisted AsyncStorage
    // entries have a 24h TTL — clearing on every loadSession() would re-open
    // the door to cached sessions replaying intros the user already saw.
    setGrammarLessons([]);
    setGrammarLessonIndex(0);
    setGrammarLessonsLoading(false);
    lookupRequestRef.current += 1;
    prefetchTriggered.current = false;
    setLookupResult(null);
    setLookupSurfaceForm(null);
    setLookupLemmaId(null);
    setFocusedWordMark(null);
    setLookupLoading(false);
    setLookupShowMeaning(false);
    setConfusionData(null);
    setConfusionCaptures({});
    setFailureCausesByIndex({});
    setRating2PromptShownSentenceWordIds(new Set());
    setFailureCausePromptShownSentenceWordIds(new Set());
    setTashkeelInteraction(EMPTY_TASHKEEL_INTERACTION);
    setAudioPlayCount(0);
    setLookupCount(0);
    setSubmittingReview(false);
    setSentenceSession(null);
    await cleanupSound();

    try {
      const ss = skipCache ? await fetchFreshSession(m) : await getSentenceReviewSession(m);
      if (generation !== sessionLoadGeneration.current) return;
      if (ss.items.length > 0) {
        await activateCachedSession(m, ss).catch(() => {});
        if (generation !== sessionLoadGeneration.current) return;
        setSentenceSession(ss);
        followupQueueRef.current = m === "reading"
          ? (ss.followup_fragment_cards ?? []).filter(c => c.fragment && followupStillOwed(c, followupAnsweredRef.current))
          : [];
        lastFollowupCardIndexRef.current = -1;
        // Build interleaved session slots: intro cards distributed among sentences
        if (ss.intro_candidates && ss.intro_candidates.length > 0 && m === "reading") {
          setAutoIntroduced(ss.intro_candidates);
        }
        const preparedFlow = prepareSessionFlow(
          ss.items,
          ss.experiment_intro_cards ?? [],
          ss.intro_candidates ?? [],
          m === "reading",
          ss.verse_cards ?? [],
          shownIntroLemmaIdsRef.current,
          ss.reintro_cards ?? [],
        );
        setSessionSlots(preparedFlow.slots);
        if (ss.verse_cards && ss.verse_cards.length > 0) {
          setVerseCards(ss.verse_cards);
        }
        if (ss.experiment_intro_cards && ss.experiment_intro_cards.length > 0) {
          setExperimentIntroCards(ss.experiment_intro_cards);
        }
        if (preparedFlow.reintroCards.length > 0) {
          setReintroCards(preparedFlow.reintroCards);
          setReintroIndex(0);
        }
        // Load grammar lessons (refreshers first, then intros)
        // Filter out features already introduced this app session (stale prefetch)
        const featureKeys: string[] = [
          ...(ss.grammar_refresher_needed ?? []),
          ...(ss.grammar_intro_needed ?? []),
        ].filter(k => !introducedGrammarKeys.has(k));
        // Network lesson requests used to keep even a cached sentence behind
        // the spinner. Show cached lessons only; late responses never interrupt
        // a card, and are available at the next session boundary.
        const lessons = await Promise.all(featureKeys.map(async key => {
          const lesson = await getCachedGrammarLesson(key).catch(() => null);
          if (!lesson) return null;
          return { ...lesson, is_refresher: ss.grammar_refresher_needed?.includes(key) ?? false };
        }));
        if (generation !== sessionLoadGeneration.current) return;
        setGrammarLessons(lessons.filter((lesson): lesson is GrammarLesson & { is_refresher: boolean } => lesson !== null));
        for (const key of featureKeys) void getGrammarLesson(key).catch(() => {});
        return;
      }
    } catch (e) {
      console.error("Failed to load review session:", e);
    } finally {
      loadingSessionRef.current = false;
      if (generation === sessionLoadGeneration.current) setLoading(false);
    }
  }

  const toggleMissed = useCallback((index: number) => {
    readingTimingRef.current?.mark();
    // Triple-tap cycle: off → missed (red) → confused (yellow) → off
    const isConfused = confusedIndices.has(index);
    const isMissed = missedIndices.has(index);

    if (!isConfused && !isMissed) {
      // off → missed (red)
      setMissedIndices((prev) => {
        const next = new Set(prev);
        next.add(index);
        return next;
      });
    } else if (isMissed && !isConfused) {
      // missed → confused (yellow)
      setMissedIndices((prev) => {
        const next = new Set(prev);
        next.delete(index);
        return next;
      });
      setConfusedIndices((prev) => {
        const next = new Set(prev);
        next.add(index);
        return next;
      });
    } else {
      // confused → off
      setConfusedIndices((prev) => {
        const next = new Set(prev);
        next.delete(index);
        return next;
      });
    }
  }, [confusedIndices, missedIndices]);

  type TappedEntry = { surfaceForm: string; lemmaId: number | null; result: WordLookupResult | null; markState: FocusWordMark | null; showMeaning: boolean; surfaceTranslit?: string | null; confusion?: ConfusionAnalysis | null };

  const applyTappedEntry = useCallback((entry: TappedEntry) => {
    setLookupMinimized(false);
    setLookupSurfaceForm(entry.surfaceForm);
    setLookupLemmaId(entry.lemmaId);
    setFocusedWordMark(entry.markState);
    setLookupResult(entry.result);
    setLookupShowMeaning(entry.showMeaning);
    setLookupSurfaceTranslit(entry.surfaceTranslit ?? null);
    setConfusionData(entry.confusion ?? null);
    setLookupLoading(false);
  }, []);

  const handleLookupPrev = useCallback(() => {
    setTappedCursor(prev => {
      const newIdx = prev - 1;
      if (newIdx < 0) return prev;
      const wordIdx = tappedOrder[newIdx];
      const entry = tappedCacheRef.current.get(wordIdx);
      if (entry) applyTappedEntry(entry);
      return newIdx;
    });
  }, [tappedOrder, applyTappedEntry]);

  const handleLookupNext = useCallback(() => {
    setTappedCursor(prev => {
      const newIdx = prev + 1;
      if (newIdx >= tappedOrder.length) return prev;
      const wordIdx = tappedOrder[newIdx];
      const entry = tappedCacheRef.current.get(wordIdx);
      if (entry) applyTappedEntry(entry);
      return newIdx;
    });
  }, [tappedOrder, applyTappedEntry]);

  const addToTappedHistory = useCallback((wordIndex: number, entry: TappedEntry) => {
    tappedCacheRef.current.set(wordIndex, entry);
    setTappedOrder(prev => {
      if (prev.includes(wordIndex)) {
        setTappedCursor(prev.indexOf(wordIndex));
        return prev;
      }
      const next = [...prev, wordIndex];
      setTappedCursor(next.length - 1);
      return next;
    });
  }, []);

  const removeFromTappedHistory = useCallback((wordIndex: number) => {
    tappedCacheRef.current.delete(wordIndex);
    setTappedOrder(prev => {
      const next = prev.filter(i => i !== wordIndex);
      if (next.length === 0) {
        setTappedCursor(-1);
        setLookupResult(null);
        setLookupSurfaceForm(null);
        setLookupLemmaId(null);
        setFocusedWordMark(null);
        setLookupShowMeaning(false);
      } else {
        const oldPos = prev.indexOf(wordIndex);
        const newCursor = Math.min(oldPos, next.length - 1);
        setTappedCursor(newCursor);
        const fallbackEntry = tappedCacheRef.current.get(next[newCursor]);
        if (fallbackEntry) applyTappedEntry(fallbackEntry);
      }
      return next;
    });
  }, [applyTappedEntry]);

  const handleWordTap = useCallback(async (index: number, lemmaId: number | null) => {
    readingTimingRef.current?.assist();
    setLookupMinimized(false);
    const word = sentenceSession?.items[sentenceItemIndex]?.words[index];
    const isFunctionWord = word?.is_function_word ?? false;
    const isProperName = word?.is_proper_name ?? false;
    const wordTranslit = word?.transliteration ?? null;

    if (isProperName && lemmaId) {
      if (lookupSurfaceForm === (word?.surface_form ?? null) && lookupLemmaId === lemmaId) {
        lookupRequestRef.current += 1;
        setLookupResult(null);
        setLookupSurfaceForm(null);
        setLookupLemmaId(null);
        setFocusedWordMark(null);
        setLookupLoading(false);
        setLookupShowMeaning(false);
        removeFromTappedHistory(index);
        return;
      }

      const requestId = ++lookupRequestRef.current;
      const tappedSurface = word?.surface_form ?? null;
      setLookupCount((prev) => prev + 1);
      setLookupSurfaceForm(tappedSurface);
      setLookupLemmaId(lemmaId);
      setFocusedWordMark(null);
      setLookupLoading(true);
      setLookupShowMeaning(true);
      setLookupResult(null);
      setLookupSurfaceTranslit(wordTranslit);
      addToTappedHistory(index, { surfaceForm: tappedSurface ?? "", lemmaId, result: null, markState: null, showMeaning: true, surfaceTranslit: wordTranslit });

      try {
        const tapAt = Date.now();
        const result = await lookupReviewWord(lemmaId);
        recordLookupMs(Date.now() - tapAt);
        if (lookupRequestRef.current !== requestId) return;
        setLookupResult(result);
        tappedCacheRef.current.set(index, { surfaceForm: tappedSurface ?? "", lemmaId, result, markState: null, showMeaning: true, surfaceTranslit: wordTranslit });
      } catch {
        if (lookupRequestRef.current !== requestId) return;
        const fallbackResult: WordLookupResult = {
          lemma_id: lemmaId,
          lemma_ar: word?.surface_form ?? "",
          gloss_en: word?.gloss_en ?? "(proper name)",
          transliteration: wordTranslit,
          root: null,
          root_meaning: null,
          root_id: null,
          pos: "noun",
          forms_json: null,
          example_ar: null,
          frequency_rank: null,
          cefr_level: null,
          example_en: null,
          grammar_details: [],
          root_family: [],
          word_category: "proper_name",
        };
        setLookupResult(fallbackResult);
        tappedCacheRef.current.set(index, { surfaceForm: tappedSurface ?? "", lemmaId, result: fallbackResult, markState: null, showMeaning: true, surfaceTranslit: wordTranslit });
      } finally {
        if (lookupRequestRef.current === requestId) setLookupLoading(false);
      }
      return;
    }

    // Function words / words without lemma: show gloss only, no marking or API call
    if (!lemmaId || isFunctionWord) {
      // Toggle off if re-tapping same word
      if (lookupSurfaceForm === (word?.surface_form ?? null) && focusedWordMark !== null) {
        lookupRequestRef.current += 1;
        setLookupResult(null);
        setLookupSurfaceForm(null);
        setLookupLemmaId(null);
        setFocusedWordMark(null);
        setLookupLoading(false);
        setLookupShowMeaning(false);
        removeFromTappedHistory(index);
        return;
      }
      lookupRequestRef.current += 1;
      const fnSurface = word?.surface_form ?? null;
      setLookupSurfaceForm(fnSurface);
      setLookupLemmaId(null);
      setFocusedWordMark("missed");
      setLookupLoading(false);
      setLookupShowMeaning(true);
      const fnResult: WordLookupResult = {
        lemma_id: lemmaId ?? 0,
        lemma_ar: "",
        gloss_en: word?.gloss_en ?? null,
        transliteration: null,
        root: null,
        root_meaning: null,
        root_id: null,
        pos: null,
        forms_json: null,
        example_ar: null,
        frequency_rank: null,
        cefr_level: null,
        example_en: null,
        grammar_details: [],
        root_family: [],
        is_function_word: !lemmaId || isFunctionWord,
      };
      setLookupResult(fnResult);
      setLookupSurfaceTranslit(wordTranslit);
      addToTappedHistory(index, { surfaceForm: fnSurface ?? "", lemmaId: null, result: fnResult, markState: "missed", showMeaning: true, surfaceTranslit: wordTranslit });
      return;
    }

    const isConfused = confusedIndices.has(index);
    const isMissed = missedIndices.has(index);
    const nextMark: FocusWordMark | null = !isConfused && !isMissed
      ? "missed"
      : isMissed && !isConfused
        ? "did_not_recognize"
        : null;

    // Cycle state: off → missed → confused → off
    toggleMissed(index);

    if (nextMark === null) {
      setConfusionCandidateLemmaIds((prev) => {
        if (!prev[lemmaId]) return prev;
        const next = { ...prev };
        delete next[lemmaId];
        return next;
      });
      setConfusionCaptures((prev) => {
        if (!prev[lemmaId]) return prev;
        const next = { ...prev };
        delete next[lemmaId];
        return next;
      });
      setFailureCausesByIndex((prev) => {
        if (!prev[index]) return prev;
        const next = { ...prev };
        delete next[index];
        return next;
      });
    }

    // If tap clears this word, hide the info card or show previous.
    if (nextMark === null) {
      lookupRequestRef.current += 1;
      setLookupLoading(false);
      removeFromTappedHistory(index);
      return;
    }

    const requestId = ++lookupRequestRef.current;
    const tappedSurface = word?.surface_form ?? null;

    setLookupCount((prev) => prev + 1);
    setLookupSurfaceForm(tappedSurface);
    setLookupLemmaId(lemmaId);
    setFocusedWordMark(nextMark);
    setLookupLoading(true);
    setLookupShowMeaning(false);
    setLookupResult(null);
    setConfusionData(null);

    // Update cursor to this word (add to order if new)
    setTappedOrder(prev => {
      if (prev.includes(index)) {
        setTappedCursor(prev.indexOf(index));
        return prev;
      }
      const next = [...prev, index];
      setTappedCursor(next.length - 1);
      return next;
    });

    try {
      const tapAt = Date.now();
      const result = await lookupReviewWord(lemmaId);
      recordLookupMs(Date.now() - tapAt);
      if (lookupRequestRef.current !== requestId) return;
      setLookupResult(result);
      const knownSiblings = result.root_family.filter(
        (s) => (s.state === "known" || s.state === "learning") && s.lemma_id !== result.lemma_id
      );
      const showMeaning = knownSiblings.length < 1;
      setLookupShowMeaning(showMeaning);
      setLookupSurfaceTranslit(wordTranslit);
      addToTappedHistory(index, { surfaceForm: tappedSurface ?? "", lemmaId, result, markState: nextMark, showMeaning, surfaceTranslit: wordTranslit });

      // Confusion analysis supplies the word-panel part breakdown for every
      // marked word; its confusion candidates only matter for yellow marks.
      if (nextMark !== null && tappedSurface) {
        getConfusionHelp(lemmaId, tappedSurface).then((data) => {
          if (!data) return;
          const cached = tappedCacheRef.current.get(index);
          if (cached) tappedCacheRef.current.set(index, { ...cached, confusion: data });
          if (lookupRequestRef.current !== requestId) return;
          setConfusionData(data);
          if (nextMark === "did_not_recognize" && data.confusion_type) {
            const candidateIds = [
              ...data.similar_words.map((w) => w.lemma_id),
              ...data.phonetic_similar.map((w) => w.lemma_id),
            ];
            if (candidateIds.length > 0) {
              setConfusionCandidateLemmaIds((prev) => ({
                ...prev,
                [lemmaId]: Array.from(new Set(candidateIds)).slice(0, 12),
              }));
            }
          }
        });
      }
    } catch {
      if (lookupRequestRef.current !== requestId) return;
      let fallbackResult: WordLookupResult | null = null;
      if (word) {
        fallbackResult = {
          lemma_id: lemmaId,
          lemma_ar: "",
          gloss_en: word.gloss_en,
          transliteration: null,
          root: word.root,
          root_meaning: word.root_meaning,
          root_id: word.root_id,
          pos: null,
          forms_json: null,
          example_ar: null,
          frequency_rank: word.frequency_rank ?? null,
          cefr_level: word.cefr_level ?? null,
          example_en: null,
          grammar_details: [],
          root_family: [],
        };
        setLookupResult(fallbackResult);
      } else {
        setLookupResult(null);
      }
      setLookupShowMeaning(true);
      setLookupSurfaceTranslit(wordTranslit);
      addToTappedHistory(index, { surfaceForm: tappedSurface ?? "", lemmaId, result: fallbackResult, markState: nextMark, showMeaning: true, surfaceTranslit: wordTranslit });
    }

    if (lookupRequestRef.current === requestId) {
      setLookupLoading(false);
    }
  }, [toggleMissed, sentenceSession, cardIndex, confusedIndices, missedIndices, lookupSurfaceForm, lookupLemmaId, focusedWordMark, addToTappedHistory, removeFromTappedHistory]);

  async function handleSentenceSubmit(signal: ComprehensionSignal) {
    if (!sentenceSession) return;
    const item = sentenceSession.items[sentenceItemIndex];
    const responseMs = Date.now() - showTime.current;
    if (mode === "reading" && cardState === "front" && audioGate) readingTimingRef.current?.audioOnly();
    const readingTiming = mode === "reading" ? readingTimingRef.current?.finish() : undefined;

    const missedLemmaIds: number[] = [];
    for (const idx of missedIndices) {
      const word = item.words[idx];
      if (word?.lemma_id != null && !word.is_proper_name) {
        missedLemmaIds.push(word.lemma_id);
      }
    }

    const confusedLemmaIds: number[] = [];
    for (const idx of confusedIndices) {
      const word = item.words[idx];
      if (word?.lemma_id != null && !word.is_proper_name) {
        confusedLemmaIds.push(word.lemma_id);
      }
    }

    // Word-only cards use explicit "Missed" action without per-word taps.
    // Treat partial with no marked words as a miss on the primary lemma.
    if (
      item.sentence_id === null &&
      signal === "partial" &&
      missedLemmaIds.length === 0 &&
      confusedLemmaIds.length === 0
    ) {
      missedLemmaIds.push(item.primary_lemma_id);
    }

    if (signal === "no_idea") {
      missedLemmaIds.push(item.primary_lemma_id);
    }

    const confusionCandidateMap: Record<number, number[]> = {};
    for (const lemmaId of confusedLemmaIds) {
      const candidateIds = confusionCandidateLemmaIds[lemmaId] ?? [];
      if (candidateIds.length > 0) {
        confusionCandidateMap[lemmaId] = candidateIds;
      }
    }
    const hasConfusionCandidates = Object.keys(confusionCandidateMap).length > 0;

    // Save snapshot for undo before updating wordOutcomes
    const snapshot: CardSnapshot = {
      missedIndices: new Set(missedIndices),
      confusedIndices: new Set(confusedIndices),
      signal,
      sentenceId: item.sentence_id,
      sentenceIds: passageSentenceIds(item),
      primaryLemmaId: item.primary_lemma_id,
      wordOutcomesBefore: new Map(wordOutcomes),
      failureCausesByIndex: Object.fromEntries(
        Object.entries(failureCausesByIndex).map(([index, causes]) => [
          index,
          [...causes],
        ]),
      ),
      rating2PromptShownSentenceWordIds: new Set(
        rating2PromptShownSentenceWordIds,
      ),
      failureCausePromptShownSentenceWordIds: new Set(
        failureCausePromptShownSentenceWordIds,
      ),
      tashkeelInteraction: { ...tashkeelInteraction },
    };

    const wordReviewEvidence = mode === "reading"
      ? buildWordReviewEvidence({
          words: item.words,
          signal,
          missedIndices,
          confusedIndices,
          failureCausesByIndex,
          tashkeel: tashkeelInteraction,
          answerRevealed: cardState === "back",
        })
      : [];

    // Track per-word outcomes
    const missedSet = new Set(missedLemmaIds);
    const confusedSet = new Set(confusedLemmaIds);
    setWordOutcomes(prev => {
      const next = new Map(prev);
      for (let i = 0; i < item.words.length; i++) {
        const w = item.words[i];
        if (w.lemma_id == null) continue;
        if (w.is_proper_name || w.is_function_word) continue;

        let failed = false;
        let rating1 = false;
        if (signal === "no_idea") {
          failed = true;
          rating1 = true;
        } else if (signal === "partial") {
          if (missedSet.has(w.lemma_id)) {
            failed = true;
            rating1 = true;
          } else if (confusedSet.has(w.lemma_id)) {
            failed = true; // rating 2 — display only, never re-test eligible
          }
        }

        const existing = next.get(w.lemma_id);
        if (existing) {
          next.set(w.lemma_id, {
            ...existing,
            failed: existing.failed || failed,
            rating1: existing.rating1 || rating1,
            canonical_lemma_id:
              existing.canonical_lemma_id ?? w.canonical_lemma_id ?? null,
          });
        } else {
          next.set(w.lemma_id, {
            arabic: w.surface_form,
            english: w.gloss_en,
            failed,
            rating1,
            prevState: w.knowledge_state ?? "new",
            canonical_lemma_id: w.canonical_lemma_id ?? null,
          });
        }
      }
      return next;
    });

    // Queue red and yellow misses for a same-day retry. Misses that were only
    // about an unfamiliar form or missing vowels stay out; the endpoint drops
    // words with an open exact-surface episode.
    if (mode === "reading") {
      const failedCanonicalIds = new Set<number>();
      if (signal === "no_idea") {
        for (const w of item.words) {
          if (w.lemma_id != null && !w.is_proper_name && !w.is_function_word) {
            failedCanonicalIds.add(w.canonical_lemma_id ?? w.lemma_id);
          }
        }
        failedCanonicalIds.add(item.primary_lemma_id);
      } else if (signal === "partial") {
        for (const lid of [...missedLemmaIds, ...confusedLemmaIds]) {
          const matchingFailedIndices = item.words
            .map((word, index) => ({ word, index }))
            .filter(({ word, index }) => (
              (missedIndices.has(index) || confusedIndices.has(index))
              && (word.lemma_id === lid || word.canonical_lemma_id === lid)
            ))
            .map(({ index }) => index);
          const formIsolated = matchingFailedIndices.length > 0
            && matchingFailedIndices.every((index) => {
              const causes = failureCausesByIndex[index] ?? [];
              return causes.length > 0 && causes.every(
                (cause) => cause === "unfamiliar_form" || cause === "missing_tashkeel",
              );
            });
          if (formIsolated) continue;
          const w = item.words.find(x => x.lemma_id === lid);
          if (w) {
            if (!w.is_function_word) failedCanonicalIds.add(w.canonical_lemma_id ?? lid);
          } else {
            failedCanonicalIds.add(lid); // word-only card's implicit primary miss
          }
        }
      }
      const namedMixUps = new Set<number>();
      for (const capture of Object.values(confusionCaptures)) {
        if (!isNamedMixUp(capture)) continue;
        const w = item.words.find(x => x.lemma_id === capture.failed_lemma_id);
        namedMixUps.add(w?.canonical_lemma_id ?? capture.failed_lemma_id);
      }
      for (const lid of namedMixUps) retireMissedWordCards(lid);
      for (const lid of failedCanonicalIds) {
        if (namedMixUps.has(lid)) continue;
        mixedUpRef.current.delete(lid);
        enqueueRetest(lid);
      }
    }

    const clientReviewId = generateUuid();

    // Not awaited: the review is in memory and the upload queue at once;
    // the next card must not wait for storage.
    void submitSentenceReview({
      sentence_id: item.sentence_id,
      sentence_ids: passageSentenceIds(item),
      primary_lemma_id: item.primary_lemma_id,
      comprehension_signal: signal,
      missed_lemma_ids: missedLemmaIds,
      confused_lemma_ids: confusedLemmaIds.length > 0 ? confusedLemmaIds : undefined,
      confusion_candidate_lemma_ids: hasConfusionCandidates ? confusionCandidateMap : undefined,
      confusion_captures: Object.values(confusionCaptures).length > 0 ? Object.values(confusionCaptures) : undefined,
      response_ms: responseMs,
      reading_timing: readingTiming,
      session_id: sentenceSession.session_id,
      review_mode: mode,
      audio_play_count: audioPlayCount,
      lookup_count: lookupCount,
      parent_card_type: isPassageCard(item) ? "passage" : "sentence",
      rating2_prompt_shown_sentence_word_ids:
        rating2PromptShownSentenceWordIds.size > 0
          ? Array.from(rating2PromptShownSentenceWordIds)
          : undefined,
      failure_cause_prompt_shown_sentence_word_ids:
        failureCausePromptShownSentenceWordIds.size > 0
          ? Array.from(failureCausePromptShownSentenceWordIds)
          : undefined,
      word_evidence_protocol_version: mode === "reading"
        ? WORD_REVIEW_EVIDENCE_PROTOCOL_VERSION
        : undefined,
      word_review_evidence: wordReviewEvidence.length > 0
        ? wordReviewEvidence
        : undefined,
    }, clientReviewId).catch((e) => console.warn("sentence submit failed:", e));

    // Track seen lemma IDs for wrap-up
    setSeenLemmaIds(prev => {
      const next = new Set(prev);
      for (const w of item.words) {
        if (w.lemma_id != null) next.add(w.lemma_id);
      }
      return next;
    });


    // Save review ID and snapshot for undo
    setCardReviewIds(prev => {
      const next = [...prev];
      next[cardIndex] = clientReviewId;
      return next;
    });
    setCardSnapshots(prev => {
      const next = [...prev];
      next[cardIndex] = snapshot;
      return next;
    });

    grammarInterlude.submitted(confusionPractice.submitted());
    advanceAfterSubmit(signal);
  }

  async function handleGoBack() {
    if (!sentenceSession || undoing) return;
    checkpointBoundaryRef.current += 1;

    // Find the previous sentence slot (skip intro slots)
    let targetIndex = cardIndex - 1;
    while (targetIndex >= 0) {
      const slot = sessionSlots.length > 0 ? sessionSlots[targetIndex] : null;
      if (!slot || slot.type === "sentence") break;
      targetIndex--;
    }
    if (targetIndex < 0) return;

    const reviewId = cardReviewIds[targetIndex];
    const snapshot = cardSnapshots[targetIndex];
    if (!reviewId || !snapshot) return;

    setUndoing(true);
    try {
      await undoSentenceReview(
        reviewId,
        sentenceSession.session_id,
        snapshot.sentenceId,
        snapshot.primaryLemmaId,
        mode,
        snapshot.sentenceIds
      );
      syncEvents.emit("reviewUndone");
    } catch (e) {
      console.warn("undo failed:", e);
    }
    setUndoing(false);

    // Restore card state
    setCardIndex(targetIndex);
    setMissedIndices(snapshot.missedIndices);
    setConfusedIndices(snapshot.confusedIndices);
    setTappedOrder([]);
    setTappedCursor(-1);
    tappedCacheRef.current = new Map();
    setLookupResult(null);
    setLookupSurfaceForm(null);
    setLookupLemmaId(null);
    setFocusedWordMark(null);
    setLookupShowMeaning(false);
    setCardState(mode === "listening" ? "answer" : "back");
    setWordOutcomes(snapshot.wordOutcomesBefore);
    setFailureCausesByIndex(snapshot.failureCausesByIndex);
    setRating2PromptShownSentenceWordIds(
      snapshot.rating2PromptShownSentenceWordIds,
    );
    setFailureCausePromptShownSentenceWordIds(
      snapshot.failureCausePromptShownSentenceWordIds,
    );
    setTashkeelInteraction(snapshot.tashkeelInteraction);

    // Decrement results counter
    setResults(prev => {
      if (!prev) return prev;
      return {
        total: prev.total - 1,
        gotIt: prev.gotIt - (snapshot.signal === "understood" ? 1 : 0),
        missed: prev.missed - (snapshot.signal === "partial" ? 1 : 0),
        noIdea: prev.noIdea - (snapshot.signal === "no_idea" ? 1 : 0),
      };
    });

    // Clear the saved review for this card
    setCardReviewIds(prev => {
      const next = [...prev];
      next[targetIndex] = null;
      return next;
    });
    setCardSnapshots(prev => {
      const next = [...prev];
      delete next[targetIndex];
      return next;
    });

    // Reset lookup state
    lookupRequestRef.current += 1;
    setLookupResult(null);
    setLookupSurfaceForm(null);
    setLookupLemmaId(null);
    setFocusedWordMark(null);
    setLookupShowMeaning(false);
    setAudioPlayCount(0);
    setLookupCount(0);
  }

  // Can go back if there's a previous sentence slot with a saved review
  const canGoBack = useMemo(() => {
    if (!sentenceSession || cardIndex === 0) return false;
    for (let i = cardIndex - 1; i >= 0; i--) {
      const slot = sessionSlots.length > 0 ? sessionSlots[i] : null;
      if (!slot || slot.type === "sentence") {
        return !!cardReviewIds[i];
      }
    }
    return false;
  }, [sentenceSession, cardIndex, sessionSlots, cardReviewIds]);

  function enqueueRetest(lemmaId: number) {
    if (!sentenceSession) return;
    // A fresh miss resets the delay even if an earlier miss was already queued.
    retestQueueRef.current = retestQueueRef.current.filter(e => e.lemmaId !== lemmaId);
    retestQueueRef.current.push({ lemmaId, failedAtMs: Date.now(), cardsSince: 0 });
    persistRetests();
  }

  function retireMissedWordCards(lemmaId: number) {
    mixedUpRef.current.add(lemmaId);
    retestQueueRef.current = retestQueueRef.current.filter(e => e.lemmaId !== lemmaId);
    followupQueueRef.current = followupQueueRef.current.filter(c => c.lemma_id !== lemmaId);
    persistRetests();
  }

  function persistRetests() {
    saveRetests(retestQueueRef.current, lastCheckpointAtRef.current);
  }

  /** A phrase follow-up stands in for a sentence card: one after the first
   * card, then at most one every second card. */
  function maybeShowFollowup(): boolean {
    if (mode !== "reading" || !sentenceSession || sessionStopped) return false;
    if (inWrapUp || checkpointFetchingRef.current) return false;
    if (cardIndex < 1 || cardIndex - lastFollowupCardIndexRef.current < 2) return false;
    const now = Date.now();
    const card = followupQueueRef.current.find(c =>
      followupStillOwed(c, followupAnsweredRef.current)
      && !mixedUpRef.current.has(c.lemma_id)
      && now - (retryAnsweredAtRef.current.get(c.lemma_id) ?? 0) >= FOLLOWUP_AFTER_RETRY_MS
    );
    if (!card) return false;
    lastFollowupCardIndexRef.current = cardIndex;
    showTime.current = Date.now();
    setWrapUpCards([card]);
    setWrapUpIndex(0);
    setWrapUpRevealed(false);
    setWrapUpVariant("followup");
    setInWrapUp(true);
    logCardShown({
      card_type: "followup_fragment",
      session_id: sentenceSession.session_id,
      lemma_id: card.lemma_id,
      detail: { fragment_id: card.fragment?.id ?? null },
    });
    return true;
  }

  /** Elapsed time determines eligibility; batch length never forces a retry. */
  function maybeFireCheckpoint() {
    if (mode !== "reading" || !sentenceSession || sessionStopped) return;
    if (inWrapUp || checkpointFetchingRef.current) return;
    // Offline, or a request just failed: the check cannot load. Keep it queued
    // rather than blank the screen on every card.
    if (!online || networkUnavailable()) return;
    const now = Date.now();
    const { queue, ready } = pickReadyRetest(retestQueueRef.current, now, lastCheckpointAtRef.current);
    retestQueueRef.current = queue;
    if (!ready) return;
    setCheckpointPending(true);
    // Network failures retain the retry. In-flight fetches cannot cross a
    // card advance, mode change, explicit stop, or unmount.
    checkpointFetchingRef.current = true;
    const generation = sessionLoadGeneration.current;
    const boundary = checkpointBoundaryRef.current;
    const gapMs = now - ready.failedAtMs;
    getWrapUpCards([], [ready.lemmaId], sentenceSession.session_id, true)
      .then(cards => {
        if (generation !== sessionLoadGeneration.current || boundary !== checkpointBoundaryRef.current) return;
        if (cards.length === 0) {
          // Endpoint filtered the lemma (suspended / function word / open
          // exact-surface episode) — retrying would return empty again. Drop
          // the entry but leave ordinary sentence scheduling intact.
          retestQueueRef.current = retestQueueRef.current.filter(e => e.lemmaId !== ready.lemmaId);
          persistRetests();
          return;
        }
        // Keep the entry until answered, including if the phone closes on this check.
        lastCheckpointAtRef.current = Date.now();
        persistRetests();
        showTime.current = Date.now();
        setWrapUpCards(cards);
        setWrapUpIndex(0);
        setWrapUpRevealed(false);
        setWrapUpVariant("checkpoint");
        setInWrapUp(true);
        logCardShown({
          card_type: "checkpoint",
          session_id: sentenceSession.session_id,
          lemma_id: ready.lemmaId,
          detail: {
            arm: cards[0].retest_arm ?? "all",
            fragment_id: cards[0].fragment?.id ?? null,
            gap_ms: gapMs,
            cards_since: ready.cardsSince,
            v: RETEST_PROTOCOL_VERSION,
          },
        });
      })
      .catch(() => {}) // network error — entry stays queued; retried on a later advance until expiry
      .finally(() => {
        checkpointFetchingRef.current = false;
        setCheckpointPending(false);
      });
  }

  function advanceAfterSubmit(signal: ComprehensionSignal) {
    checkpointBoundaryRef.current += 1;
    lookupRequestRef.current += 1;
    const prev = results ?? { total: 0, gotIt: 0, missed: 0, noIdea: 0 };
    const next = {
      total: prev.total + 1,
      gotIt: prev.gotIt + (signal === "understood" ? 1 : 0),
      missed: prev.missed + (signal === "partial" ? 1 : 0),
      noIdea: prev.noIdea + (signal === "no_idea" ? 1 : 0),
    };

    const nextCardIndex = cardIndex + 1;

    if (nextCardIndex >= totalCards) {
      // End of session. Bump total to totalCards so isSessionDone fires —
      // it compares results.total to totalCards, but auto-skipped cards
      // never incremented results.total, so a +1 increment leaves it short
      // and the same card re-renders at cardState="front" (the "answer
      // flips back to hidden" symptom).
      setResults({ ...next, total: totalCards });
      resetSentenceCardUi();
    } else {
      setResults(next);
      resetSentenceCardUi();
      setCardIndex(nextCardIndex);
      for (const e of retestQueueRef.current) e.cardsSince += 1;
      persistRetests();
    }
  }

  async function handleSubmit(signal: ComprehensionSignal) {
    if (submittingReview) return;
    markAnswered();
    checkpointBoundaryRef.current += 1;
    setSubmittingReview(true);
    try {
      await handleSentenceSubmit(signal);
    } finally {
      setSubmittingReview(false);
    }
  }

  async function handleWrapUp() {
    checkpointBoundaryRef.current += 1;
    setSessionStopped(true);
    setTodayCard(null);
    if (seenLemmaIds.size === 0) {
      setResults({ total: totalCards, gotIt: 0, missed: 0, noIdea: 0 });
      return;
    }
    // Collect lemma IDs of words the user missed (failed=true in wordOutcomes)
    const missedIds: number[] = [];
    const mixedUp = (lemmaId: number, canonical?: number | null) =>
      mixedUpRef.current.has(lemmaId) || (canonical != null && mixedUpRef.current.has(canonical));
    for (const [lemmaId, outcome] of wordOutcomes) {
      if (outcome.failed && !mixedUp(lemmaId, outcome.canonical_lemma_id)) missedIds.push(lemmaId);
    }
    try {
      const cards = (await getWrapUpCards(
        Array.from(seenLemmaIds).filter(id => !mixedUp(id, wordOutcomes.get(id)?.canonical_lemma_id)),
        missedIds,
        sentenceSession?.session_id
      )).filter(c => !mixedUp(c.lemma_id));
      if (cards.length > 0) {
        setWrapUpCards(cards);
        setWrapUpIndex(0);
        setWrapUpRevealed(false);
        setWrapUpVariant("wrapup");
        setInWrapUp(true);
      } else {
        // No words to quiz — just end session
        setResults(prev => prev ?? { total: 0, gotIt: 0, missed: 0, noIdea: 0 });
        const r = results ?? { total: 0, gotIt: 0, missed: 0, noIdea: 0 };
        setResults({ ...r, total: totalCards });
      }
    } catch {
      const r = results ?? { total: 0, gotIt: 0, missed: 0, noIdea: 0 };
      setResults({ ...r, total: totalCards });
    }
  }

  function openWrapUpMixedUp() {
    const card = wrapUpCards[wrapUpIndex];
    const request = ++wrapUpMixRequestRef.current;
    setWrapUpMixData(null);
    setWrapUpMixOpen(true);
    getConfusionHelp(card.lemma_id, card.lemma_ar).then((data) => {
      if (request === wrapUpMixRequestRef.current) setWrapUpMixData(data);
    });
  }

  async function handleWrapUpAnswer(gotIt: boolean, capture?: ConfusionCaptureIn) {
    markAnswered();
    const card = wrapUpCards[wrapUpIndex];
    wrapUpMixRequestRef.current += 1;
    setWrapUpMixOpen(false);
    setWrapUpMixData(null);
    // Consume on answer; another miss starts a fresh four-minute delay.
    retestQueueRef.current = retestQueueRef.current.filter(e => e.lemmaId !== card.lemma_id);
    if (!gotIt && isNamedMixUp(capture)) retireMissedWordCards(card.lemma_id);
    else if (!gotIt) { mixedUpRef.current.delete(card.lemma_id); enqueueRetest(card.lemma_id); }
    persistRetests();
    const isFollowup = wrapUpVariant === "followup";
    if (!isFollowup) retryAnsweredAtRef.current.set(card.lemma_id, Date.now());
    if (isFollowup) {
      // A missed phrase opens a new miss on the server, which is owed its own phrase.
      if (gotIt) followupAnsweredRef.current.set(card.lemma_id, Date.now());
      else followupAnsweredRef.current.delete(card.lemma_id);
      saveAnsweredFollowups(followupAnsweredRef.current);
      followupQueueRef.current = followupQueueRef.current.filter(c => c.lemma_id !== card.lemma_id);
    }
    // A follow-up phrase is the word's scheduled review; the others are
    // same-day word-card retries. Not awaited, like sentence reviews.
    void submitSentenceReview({
      sentence_id: null,
      primary_lemma_id: card.lemma_id,
      comprehension_signal: gotIt ? "understood" : "no_idea",
      missed_lemma_ids: gotIt ? [] : [card.lemma_id],
      // A mix-up is a miss of this word that also names the other word.
      confusion_captures: !gotIt && capture ? [capture] : undefined,
      response_ms: Date.now() - showTime.current,
      session_id: sentenceSession?.session_id ?? generateUuid(),
      review_mode: isFollowup ? "fragment" : "quiz",
      fragment_id: card.fragment?.id,
      parent_card_type: isFollowup
        ? "followup_fragment"
        : wrapUpVariant === "checkpoint" && card.fragment
          ? "checkpoint_fragment"
          : wrapUpVariant,
    }).catch(() => {});

    if (wrapUpIndex < wrapUpCards.length - 1) {
      setWrapUpIndex(wrapUpIndex + 1);
      setWrapUpRevealed(false);
      showTime.current = Date.now();
    } else if (wrapUpVariant === "checkpoint" || wrapUpVariant === "followup") {
      // Mid-session card done — return to the session where it left off
      setInWrapUp(false);
      setWrapUpVariant("wrapup");
      showTime.current = Date.now();
    } else {
      // Done — show session results
      setInWrapUp(false);
      setWrapUpVariant("wrapup");
      const r = results ?? { total: 0, gotIt: 0, missed: 0, noIdea: 0 };
      setResults({ ...r, total: totalCards });
    }
  }

  function advanceState() {
    checkpointBoundaryRef.current += 1;
    if (mode === "listening") {
      if (cardState === "audio") setCardState("arabic");
      else if (cardState === "arabic") setCardState("answer");
    } else {
      if (cardState === "front") {
        if (audioGate) readingTimingRef.current?.audioOnly();
        readingTimingRef.current?.finish();
        setCardState("back");
        setLookupShowMeaning(true);
      }
    }
  }

  function buildContext(): string {
    const parts: string[] = [
      "Screen: review",
      `Mode: ${mode}`,
      `Card: ${cardIndex + 1}/${totalCards}`,
      `Phase: ${cardState}`,
      `Online: ${online ? "yes" : "no"}`,
    ];
    if (sentenceSession) {
      const item = isIntroSlot ? null : sentenceSession.items[sentenceItemIndex];
      if (item) {
        const sentenceIds = passageSentenceIds(item);
        parts.push(`Sentence ID: ${item.sentence_id ?? "word_only"}`);
        if (sentenceIds) parts.push(`Sentence IDs: ${sentenceIds.join(", ")}`);
        parts.push(`Arabic: ${item.arabic_text || item.primary_lemma_ar}`);
        parts.push(`English: ${item.english_translation || item.primary_gloss_en}`);
        if (item.transliteration) {
          parts.push(`Transliteration: ${item.transliteration}`);
        }
        parts.push(
          `Primary lemma: lemma_id=${item.primary_lemma_id}, lemma_ar=${item.primary_lemma_ar}, gloss=${item.primary_gloss_en}`
        );
        if (item.grammar_features && item.grammar_features.length > 0) {
          parts.push(`Grammar features: ${item.grammar_features.join(", ")}`);
        }

        parts.push("Word knowledge:");
        item.words.forEach((word, i) => {
          const mark = missedIndices.has(i)
            ? "missed"
            : confusedIndices.has(i)
              ? "did_not_recognize"
              : "ok";
          const info = [
            `${i + 1}. ${word.surface_form}`,
            `lemma_id=${word.lemma_id ?? "none"}`,
            `gloss=${word.gloss_en ?? "unknown"}`,
            `state=${word.knowledge_state || "new"}`,
            `stability=${word.stability != null ? word.stability.toFixed(3) : "unknown"}`,
            `due=${word.is_due ? "yes" : "no"}`,
            `function_word=${word.is_function_word ? "yes" : "no"}`,
            `root=${word.root ?? "unknown"}`,
            `mark=${mark}`,
          ];
          parts.push(info.join(" | "));
        });

        const missed = Array.from(missedIndices)
          .map((i) => item.words[i]?.surface_form)
          .filter(Boolean);
        if (missed.length > 0) parts.push(`Missed: ${missed.join(", ")}`);
        const confused = Array.from(confusedIndices)
          .map((i) => item.words[i]?.surface_form)
          .filter(Boolean);
        if (confused.length > 0) parts.push(`Confused: ${confused.join(", ")}`);
      }
    }
    if (lookupSurfaceForm && lookupLemmaId !== null) {
      parts.push(
        `Lookup focus: surface=${lookupSurfaceForm}, lemma_id=${lookupLemmaId}, mark=${focusedWordMark ?? "none"}`
      );
      if (lookupResult) {
        parts.push(
          `Lookup resolved lemma: lemma_ar=${lookupResult.lemma_ar || "unknown"}, gloss=${lookupResult.gloss_en || "unknown"}, root=${lookupResult.root || "unknown"}`
        );
      }
    }
    return parts.join("\n");
  }

  function buildAutoExplainPrompt(): string | null {
    if (!sentenceSession) return null;
    const item = isIntroSlot ? null : sentenceSession.items[sentenceItemIndex];
    if (!item) return null;

    const parts: string[] = [
      "Explain how this Arabic sentence works — how the words combine to produce the meaning.",
      "",
      "Focus on:",
      "- What is this sentence really saying? What's the overall meaning and feel?",
      "- Why it's translated this way — nuances, idioms, cultural context?",
      "- Alternative translations and what shades of meaning they'd carry",
      "- Structural patterns worth noticing (word order, verb forms, idafa) — only when they affect meaning",
      "",
      "Don't list every particle or explain obvious words. I can see the glosses already.",
    ];

    const marked = [
      ...Array.from(missedIndices).map((i) => ({ index: i, mark: "MISSED" })),
      ...Array.from(confusedIndices).map((i) => ({ index: i, mark: "CONFUSED" })),
    ].sort((a, b) => a.index - b.index);

    if (marked.length > 0) {
      parts.push(
        "",
        "I marked some words below. For each marked word:",
        "1) Identify the base lemma (Arabic + transliteration)",
        "2) Explain how the surface form differs from the lemma (clitics, article, suffixes, inflection)",
        "3) Give one short recognition tip",
      );
    }

    parts.push("", "Words:");
    item.words.forEach((w, i) => {
      const markLabel = marked.find((m) => m.index === i);
      const prefix = markLabel ? `[${markLabel.mark}] ` : "";
      const known = w.knowledge_state === "known" || w.knowledge_state === "learning";
      const status = w.is_function_word ? "function" : (known ? "known" : "learning/new");
      const lineParts = [`${prefix}${i + 1}. ${w.surface_form} — ${status}`];
      if (w.gloss_en) lineParts.push(`gloss: "${w.gloss_en}"`);
      if (w.root) lineParts.push(`root: ${w.root}`);
      if (w.grammar_tags?.length) lineParts.push(`grammar: ${w.grammar_tags.join(", ")}`);
      parts.push(lineParts.join(", "));
    });

    parts.push(
      "",
      "Also check: do any words have a wrong or confusing lemma assignment? If a word's gloss doesn't match what it means in this specific sentence context, flag it.",
      "",
      "Finally: is the English translation accurate? If it's wrong or misleading, say so.",
    );

    return parts.join("\n");
  }

  // --- Render ---

  const isSessionDone = !!(results && !inWrapUp && totalCards > 0 && results.total >= totalCards);

  const showingGrammarLesson = grammarLessons.length > 0 && grammarLessonIndex < grammarLessons.length;
  const showingReintro = reintroCards.length > 0 && reintroIndex < reintroCards.length;
  const readingSentenceVisible = mode === "reading" && slotVisible && currentSlot?.type === "sentence";
  const timing = useReadingTimer(sentenceSession ? `${sentenceSession.session_id}:${cardIndex}` : null,
    readingSentenceVisible);

  readingTimingRef.current = timing;

  useEffect(() => { void loadHearFirst().then(setHearFirst); }, []);

  // Hear first: a newly shown reading card plays its sentence with the Arabic hidden;
  // the learner replays as often as wanted and taps Reveal when ready.
  const hearFirstCardKey = hearFirst && readingSentenceVisible && sentenceSession
    ? `${sentenceSession.session_id}:${cardIndex}` : null;
  const hearFirstPlayedRef = useRef<string | null>(null);
  useEffect(() => {
    if (!hearFirstCardKey) { setAudioGate(false); return; }
    if (cardState !== "front" || hearFirstPlayedRef.current === hearFirstCardKey) return;
    hearFirstPlayedRef.current = hearFirstCardKey;
    setAudioGate(true);
    readingTimingRef.current?.audioFirst();
    void playTtsAudio();
  }, [hearFirstCardKey, cardState]);
  // Revealing the answer lets the sentence finish; a new card or switching off stops it.
  useEffect(() => () => { void cleanupSound(); }, [hearFirstCardKey]);

  useEffect(() => {
    if (!hearFirst || mode !== "reading" || !sentenceSession) return;
    warmSpeech(sentenceSession.items.slice(sentenceItemIndex + 1, sentenceItemIndex + 4)
      .map((it) => speechUrl(BASE_URL, it)));
  }, [hearFirst, mode, sentenceSession?.session_id, sentenceItemIndex]);

  const toggleHearFirst = () => {
    const next = !hearFirst;
    setHearFirst(next);
    saveHearFirst(next);
    if (next && cardState !== "front") void playTtsAudio();
    if (!next) { setAudioGate(false); setAudioPlaying(false); }
  };

  // Only the revealed reading card borrows the tab bar's space. Restore tabs
  // on card changes, auxiliary screens, and navigation away.
  const compactReveal = mode === "reading" && cardState === "back"
    && !loading && !isSessionDone && !inWrapUp && totalCards > 0
    && !showingGrammarLesson && !showingReintro
    && !isIntroSlot && !isExperimentIntroSlot && !isVerseSlot;
  useFocusEffect(useCallback(() => {
    if (!compactReveal) return;
    navigation.setOptions({ tabBarStyle: { display: "none" } });
    return () => navigation.setOptions({
      tabBarStyle: { backgroundColor: colors.surface, borderTopColor: colors.border },
    });
  }, [compactReveal, navigation]));

  // Wrap-up quiz flow
  // A submission boundary can lead to Today, wrap-up or session end. Keep the
  // pair exercise visible over all of them, before rendering the next reading card.
  if (confusionPractice.matching && sentenceSession) {
    return <View style={styles.container}><ConfusorPrompt capture={confusionPractice.matching}
      onSaved={confusionPractice.matchSaved} onClose={confusionPractice.skipMatch} /></View>;
  }
  if (confusionPractice.active && sentenceSession) {
    return <View style={styles.container}>
      <ConfusionPractice key={`${confusionPractice.active.pair.id}:${confusionPractice.active.start}`}
        pair={confusionPractice.active.pair} start={confusionPractice.active.start} showLesson={confusionPractice.active.showLesson} sessionId={sentenceSession.session_id}
        onClose={confusionPractice.skip} onComplete={confusionPractice.complete} onPairChanged={confusionPractice.pairChanged} />
    </View>;
  }
  if (grammarInterlude.active && sentenceSession) {
    return <View style={styles.container}>
      <GrammarCheckCard key={grammarInterlude.active.item_id} item={grammarInterlude.active}
        onDone={grammarInterlude.close} onClose={grammarInterlude.close} />
    </View>;
  }

  if (inWrapUp && wrapUpCards.length > 0) {
    const wc = wrapUpCards[wrapUpIndex];
    const wcDisplay = bestVocalizedDisplayForm({
      lemmaAr: wc.lemma_ar,
      lemmaTransliteration: wc.transliteration,
      forms: wc.forms_json,
      formsTranslit: wc.forms_translit,
    });
    return (
      <View style={[styles.container, { paddingTop: Math.max(insets.top, 12) }]}>
        <View style={styles.progressContainer}>
          <Text style={styles.progressText}>
            {wrapUpVariant === "followup"
              ? "Missed word"
              : wrapUpVariant === "checkpoint"
              ? "Quick check"
              : `Wrap-up ${wrapUpIndex + 1}/${wrapUpCards.length}`}
          </Text>
        </View>
        <ScrollView
          contentContainerStyle={styles.reintroScrollContent}
          showsVerticalScrollIndicator={false}
        >
          <View style={[styles.eiHero, { borderRadius: 16 }]}>
            {wc.fragment ? (
              <Text style={[styles.eiArabic, arabicText(40, 72), { textAlign: "center" }]}>
                {wc.fragment.arabic.split(/\s+/).map((token, i) => (
                  <Text
                    key={i}
                    style={token === wc.fragment!.target_surface ? { color: colors.accent } : undefined}
                  >
                    {(i > 0 ? " " : "") + token}
                  </Text>
                ))}
              </Text>
            ) : (
              <>
                <Text style={styles.eiArabic}>{wcDisplay.arabic ?? wc.lemma_ar}</Text>
                {wcDisplay.transliteration && (
                  <Text style={styles.eiTranslit}>{wcDisplay.transliteration}</Text>
                )}
              </>
            )}
            {wrapUpRevealed && (
              <>
                <View style={styles.divider} />
                {wc.fragment && (
                  <>
                    <Text style={[styles.eiEnglish, { fontSize: 20 }]}>{wc.fragment.english}</Text>
                    {wc.fragment.transliteration && (
                      <Text style={styles.eiTranslit}>{wc.fragment.transliteration}</Text>
                    )}
                    <Text style={[styles.eiArabic, arabicText(30, 52), { marginTop: 8 }]}>
                      {wcDisplay.arabic ?? wc.lemma_ar}
                    </Text>
                  </>
                )}
                <Text style={styles.eiEnglish}>{wc.gloss_en || ""}</Text>
                <View style={styles.eiChipsArea}>
                  {wc.pos && (
                    <View style={styles.eiChipPos}>
                      <Text style={styles.eiChipPosText}>{posLabel(wc.pos, wc.forms_json)}</Text>
                    </View>
                  )}
                  {wc.root && wc.root_id && (
                    <Pressable
                      style={[styles.eiChipOutline, { borderColor: "#9b59b630", backgroundColor: "#9b59b620" }]}
                      onPress={() => router.push(`/root/${wc.root_id}`)}
                    >
                      <Text style={{ ...arabicText(20, 30), fontWeight: "600", writingDirection: "rtl", color: "#9b59b6" }}>{wc.root}</Text>
                      {wc.root_meaning && (
                        <Text style={{ fontSize: 12, fontWeight: "600", color: "#9b59b6", flexShrink: 1 }} numberOfLines={1}>{wc.root_meaning}</Text>
                      )}
                      <Text style={{ color: "#9b59b660", fontSize: 10 }}>{" \u203A"}</Text>
                    </Pressable>
                  )}
                  {wc.wazn && (
                    <Pressable
                      style={[styles.eiChipOutline, { borderColor: "#f39c1230", backgroundColor: "#f39c1220" }]}
                      onPress={() => router.push(`/pattern/${encodeURIComponent(wc.wazn!)}`)}
                    >
                      <Text style={{ fontSize: 12, fontWeight: "600", color: "#f39c12" }}>{wc.wazn}</Text>
                      {wc.wazn_meaning && (
                        <Text style={{ fontSize: 12, fontWeight: "600", color: "#f39c12", flexShrink: 1 }} numberOfLines={1}>{wc.wazn_meaning}</Text>
                      )}
                      <Text style={{ color: "#f39c1260", fontSize: 10 }}>{" \u203A"}</Text>
                    </Pressable>
                  )}
                </View>
                <FormsStrip pos={wc.pos} forms={wc.forms_json} formsTranslit={wc.forms_translit} />
                {wc.etymology_json?.derivation && (
                  <Text style={[styles.eiInfoText, { fontStyle: "italic", marginTop: 4, fontSize: 12, color: colors.textSecondary }]}>
                    {ltr(wc.etymology_json.derivation)}
                  </Text>
                )}
                {showMnemonic(wc.memory_hooks_json) && (
                  <View style={[styles.eiMnemonicCard, { marginTop: 4 }]}>
                    <Text style={styles.eiInfoText}>{ltr(wc.memory_hooks_json!.mnemonic!)}</Text>
                  </View>
                )}
                {(wc.root_family ?? []).some(f => f.state === "known" || f.state === "learning") && (
                  <View style={{ marginTop: 10, alignSelf: "stretch" }}>
                    <Text style={[styles.eiInfoText, { fontSize: 12, color: colors.textSecondary }]}>Same root</Text>
                    {(wc.root_family ?? [])
                      .filter(f => f.state === "known" || f.state === "learning")
                      .slice(0, 4)
                      .map(f => (
                        <View key={f.lemma_id} style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
                          <Text style={{ ...arabicText(18, 30), color: colors.arabic, writingDirection: "rtl" }}>{f.lemma_ar}</Text>
                          <Text style={[styles.eiInfoText, { flex: 1 }]}>{ltr(f.gloss_en ?? "")}</Text>
                        </View>
                      ))}
                  </View>
                )}
              </>
            )}
          </View>
        </ScrollView>
        <View style={styles.bottomActions}>
          {!wrapUpRevealed ? (
            <View style={styles.actionRow}>
              <Pressable
                style={[styles.actionButton, styles.showButton]}
                onPress={() => {
                  setWrapUpRevealed(true);
                  // A follow-up reports its whole time on screen; word cards keep
                  // their historical reveal-to-answer timing.
                  if (wrapUpVariant !== "followup") showTime.current = Date.now();
                }}
              >
                <Text style={styles.showButtonText}>Show Answer</Text>
              </Pressable>
            </View>
          ) : (
            <View style={styles.actionRow}>
              <Pressable
                style={[styles.actionButton, styles.gotItButton]}
                onPress={() => handleWrapUpAnswer(true)}
              >
                <Text style={styles.actionButtonText}>Got it</Text>
              </Pressable>
              <Pressable
                style={[styles.actionButton, { backgroundColor: colors.confused }]}
                accessibilityLabel="Mixed up with another word"
                onPress={openWrapUpMixedUp}
              >
                <Text style={styles.actionButtonText}>Mixed up</Text>
              </Pressable>
              <Pressable
                style={[styles.actionButton, styles.continueButton]}
                onPress={() => handleWrapUpAnswer(false)}
              >
                <Text style={styles.actionButtonText}>Missed</Text>
              </Pressable>
            </View>
          )}
        </View>
        {wrapUpMixOpen && (
          <ConfusionPicker
            key={`${wrapUpVariant}:${wrapUpIndex}:${wc.lemma_id}`}
            visible
            failedLemmaId={wc.lemma_id}
            confusionData={wrapUpMixData}
            onClose={() => setWrapUpMixOpen(false)}
            onClear={() => {}}
            onSave={(capture) => { void handleWrapUpAnswer(false, capture); }}
          />
        )}
      </View>
    );
  }

  if (todayCard && !sessionStopped) {
    return (
      <TodayProgressCard
        data={todayCard === "loading" ? null : todayCard}
        onContinue={() => { showTime.current = Date.now(); setTodayCard(null); }}
      />
    );
  }

  // Session complete takes priority over loading — prevents flash-and-disappear
  // when background sync triggers a reload
  if (isSessionDone && sessionStopped) {
    return (
      <SessionComplete
        results={results}
        mode={mode}
        autoIntroduced={autoIntroduced}
        introducedLemmaIds={introducedLemmaIds}
        wordOutcomes={wordOutcomes}
        sessionId={sentenceSession?.session_id ?? ""}
        onNewSession={() => {
          void (async () => {
            if (sentenceSession?.session_id) {
              await dropCachedSession(mode, sentenceSession.session_id).catch(() => {});
            }
            await loadSession();
          })();
        }}
      />
    );
  }

  if (loading || isSessionDone) {
    return (
      <View style={styles.centeredContainer}>
        <ActivityIndicator size="large" color={colors.accent} />
      </View>
    );
  }

  if (slotBlocked) {
    return <View style={styles.centeredContainer} />;
  }

  if (totalCards === 0) {
    return (
      <EmptyState
        online={online}
        mode={mode}
        onRefresh={() => loadSession(undefined, true)}
      />
    );
  }

  const isListening = mode === "listening";

  // Grammar lesson card shown before review cards
  if (showingGrammarLesson) {
    const lesson = grammarLessons[grammarLessonIndex];
    return (
      <View style={[styles.container, { paddingTop: Math.max(insets.top, 12) }]}>
        <GrammarLessonCard
          lesson={lesson}
          current={grammarLessonIndex + 1}
          total={grammarLessons.length}
          onDismiss={async () => {
            introducedGrammarKeys.add(lesson.feature_key);
            try {
              await introduceGrammarFeature(lesson.feature_key);
            } catch {}
            if (grammarLessonIndex + 1 < grammarLessons.length) {
              setGrammarLessonIndex(grammarLessonIndex + 1);
            } else {
              setGrammarLessons([]);
              setGrammarLessonIndex(0);
            }
          }}
        />
      </View>
    );
  }

  // Re-introduction cards shown before sentence review — pure re-exposure, no self-assessment
  if (showingReintro) {
    const card = reintroCards[reintroIndex];
    const knownSiblings = card.root_family.filter(
      (s) => (s.state === "known" || s.state === "learning") && s.lemma_id !== card.lemma_id
    );
    return (
      <View style={[styles.container, { paddingTop: Math.max(insets.top, 12) }]}>
        <View style={styles.progressContainer}>
          <Text style={styles.progressText}>
            Review {reintroIndex + 1} of {reintroCards.length}
          </Text>
          <View style={styles.actionMenuRow}>
            <ActionMenu
              focusedLemmaId={card.lemma_id}
              focusedLemmaAr={card.lemma_ar}
              sentenceId={null}
              askAIContextBuilder={buildContext}
              askAIScreen="review"
            />
          </View>
        </View>
        <ScrollView
          ref={introScrollRef}
          contentContainerStyle={styles.reintroScrollContent}
          showsVerticalScrollIndicator={false}
        >
          <View style={styles.reintroCard}>
            <View style={styles.reintroWordHeader}>
              <Text style={styles.reintroArabic}>{card.lemma_ar}</Text>
              <PlayButton audioUrl={card.audio_url} word={card.lemma_ar} />
            </View>
            <Text style={styles.introMeaningLabel}>Meaning</Text>
            <Text style={styles.reintroEnglish}>{card.gloss_en}</Text>
            {card.transliteration && (
              <Text style={styles.reintroTranslit}>{card.transliteration}</Text>
            )}
            {card.pos && (
              <Text style={styles.reintroPos}>
                {posLabel(card.pos, card.forms_json)}
              </Text>
            )}
            <FormsRow pos={card.pos} forms={card.forms_json} />

            {card.wazn && (
              <View style={styles.expIntroHighlight}>
                <Text style={styles.expIntroHighlightLabel}>Pattern</Text>
                <Text style={styles.expIntroHighlightText}>
                  {card.wazn}{card.wazn_meaning ? ` \u2014 ${card.wazn_meaning}` : ""}
                </Text>
                {(() => {
                  const base = getFormIBase(card.wazn, card.root_family);
                  if (!base) return null;
                  return (
                    <Text style={{ color: colors.textSecondary, fontSize: 12, marginTop: 4 }}>
                      {VERB_FORM_RELATION[card.wazn]}{" "}
                      <Text style={{ fontFamily: fontFamily.arabic, color: colors.arabic }}>{base.lemma_ar}</Text>
                      {base.gloss_en ? ` \u2014 ${base.gloss_en}` : ""}
                    </Text>
                  );
                })()}
              </View>
            )}

            {card.root && (
              <View style={styles.expIntroHighlight}>
                <Text style={styles.expIntroHighlightLabel}>Root</Text>
                <Text style={styles.expIntroHighlightText}>
                  {card.root}
                  {card.root_meaning ? ` \u2014 ${card.root_meaning}` : ""}
                </Text>
                {knownSiblings.length > 0 && (
                  <View style={{ marginTop: 6, gap: 3 }}>
                    <Text style={{ color: colors.accent, fontSize: 12, fontWeight: "600" }}>
                      You know {knownSiblings.length} word{knownSiblings.length !== 1 ? "s" : ""} from this root:
                    </Text>
                    {knownSiblings.slice(0, 3).map((sib) => (
                      <Text key={sib.lemma_id} style={{ color: colors.text, ...arabicText(20, 32) }}>
                        {sib.lemma_ar} <Text style={{ color: colors.textSecondary, fontFamily: undefined, fontSize: 14 }}>{sib.gloss_en}</Text>
                      </Text>
                    ))}
                  </View>
                )}
              </View>
            )}

            {card.etymology?.derivation && (
              <View style={styles.expIntroHighlight}>
                <Text style={styles.expIntroHighlightLabel}>Origin</Text>
                <Text style={styles.expIntroHighlightText}>
                  {ltr(`${card.etymology.pattern ? `${card.etymology.pattern}: ` : ""}${card.etymology.derivation}`)}
                </Text>
              </View>
            )}

            {showMnemonic(card.memory_hooks) && (
              <View style={[styles.expIntroHighlight, { backgroundColor: "rgba(74, 158, 255, 0.12)" }]}>
                <Text style={styles.expIntroHighlightLabel}>Remember</Text>
                <Text style={styles.expIntroHighlightText}>
                  {ltr(card.memory_hooks!.mnemonic!)}
                </Text>
              </View>
            )}

            {card.example_ar && (
              <View style={styles.reintroExample}>
                <Text style={styles.reintroExampleAr}>{card.example_ar}</Text>
                {card.example_en && (
                  <Text style={styles.reintroExampleEn}>{card.example_en}</Text>
                )}
              </View>
            )}
          </View>
        </ScrollView>

        <View style={styles.reintroActions}>
          <Pressable
            style={styles.reintroRememberBtn}
            onPress={() => {
              acknowledgeReintro(
                card.lemma_id,
                sentenceSession?.session_id,
              ).catch(() => {});
              introScrollRef.current?.scrollTo({ y: 0, animated: false });
              if (reintroIndex + 1 < reintroCards.length) {
                setReintroIndex(reintroIndex + 1);
              } else {
                setReintroCards([]);
                setReintroIndex(0);
              }
            }}
          >
            <Text style={styles.reintroRememberText}>Continue</Text>
          </Pressable>
        </View>
      </View>
    );
  }

  // Experiment intro card (interleaved in session via sessionSlots)
  if (sentenceSession && isExperimentIntroSlot) {
    const eiSlotIndex = (currentSlot as { type: "experiment_intro"; introIndex: number }).introIndex;
    const card = experimentIntroCards[eiSlotIndex];
    const isTextbookPreserveCard = card.intro_kind === "textbook_preserve";
    const isRescueCard = !isTextbookPreserveCard && (card.times_seen ?? 0) > 0;
    const knownSiblings = card.root_family.filter(
      (s) => (s.state === "known" || s.state === "learning") && s.lemma_id !== card.lemma_id
    );
    const freqRank = card.frequency_rank ?? null;
    const freqSourceCount = card.frequency_source_count ?? null;
    const eiHasMnemonic = showMnemonic(card.memory_hooks);
    const eiChain = card.word_card && card.word_card.chain.length >= 2 ? card.word_card.chain : [];
    const eiSenses = card.word_card?.senses ?? [];
    const eiPhrases = card.word_card?.phrases ?? [];
    const eiMeaning = headlineMeanings(card.gloss_en, eiSenses);
    // The derivation chain is the structured form of the etymology line.
    const eiHasEtymology = !!card.etymology?.derivation && eiChain.length === 0;
    const eiHasFunFact = !!card.memory_hooks?.fun_fact;
    const eiHasCulturalNote = !!card.etymology?.cultural_note;
    const eiHasUsageContext = !!card.memory_hooks?.usage_context;

    // Count intro slots for progress display
    const introSlotCount = sessionSlots.filter((s) => s.type === "experiment_intro").length;
    const introSlotsSoFar = sessionSlots.slice(0, cardIndex + 1).filter((s) => s.type === "experiment_intro").length;

    return (
      <View style={[styles.container, { paddingTop: Math.max(insets.top, 12) }]}>
        <ProgressBar
          current={cardIndex + 1}
          total={totalCards}
          mode={mode}
          actionMenu={
            <ActionMenu
              focusedLemmaId={card.lemma_id}
              focusedLemmaAr={card.lemma_ar}
              sentenceId={null}
              askAIContextBuilder={buildContext}
              askAIScreen="review"
            />
          }
        />
        <ScrollView
          ref={introScrollRef}
          contentContainerStyle={styles.reintroScrollContent}
          showsVerticalScrollIndicator={false}
        >
          {/* Hero card */}
          <View style={styles.eiHero}>
            <Text style={[styles.reintroLabel, { color: colors.accent, marginBottom: 4 }]}>
              {isTextbookPreserveCard ? "Textbook word" : isRescueCard ? "Let\u2019s revisit" : "New word"} {introSlotsSoFar} of {introSlotCount}
            </Text>
            <View
              style={{
                flexDirection: "row",
                flexWrap: "wrap",
                justifyContent: "center",
                alignItems: "center",
                gap: 6,
                marginBottom: 8,
              }}
            >
              {card.source && (
                <Text style={{ fontSize: 11, color: colors.textSecondary }}>
                  {card.source.replace(/_/g, " ")}
                </Text>
              )}
              {card.source && (freqRank !== null || freqSourceCount !== null || card.root_family.length > 0) && (
                <Text style={{ fontSize: 11, color: colors.textSecondary, opacity: 0.5 }}>{"\u00b7"}</Text>
              )}
              <Text style={{ fontSize: 11, color: colors.textSecondary }}>
                {freqRank === null
                  ? "not in top-3000"
                  : `freq #${freqRank}${freqSourceCount ? ` in ${freqSourceCount} list${freqSourceCount === 1 ? "" : "s"}` : ""}`}
              </Text>
              {card.root_family.length > 0 && (
                <>
                  <Text style={{ fontSize: 11, color: colors.textSecondary, opacity: 0.5 }}>{"\u00b7"}</Text>
                  <Text style={{ fontSize: 11, color: colors.textSecondary }}>
                    {card.root_family.length === 1
                      ? "only word in root"
                      : `${card.root_family.length} in root family`}
                  </Text>
                </>
              )}
            </View>
            <Text style={styles.eiArabic}>{card.lemma_ar}</Text>
            <Text style={styles.introMeaningLabel}>Meaning</Text>
            <Text style={styles.eiEnglish}>{eiMeaning.main}</Text>
            {eiMeaning.others.length > 0 && (
              <Text style={{ fontSize: 14, color: colors.textSecondary, textAlign: "center", marginTop: 2 }}>
                {eiMeaning.others.join(" · ")}
              </Text>
            )}
            {card.transliteration && (
              <Text style={styles.eiTranslit}>{card.transliteration}</Text>
            )}

            {/* Flow chips */}
            <View style={styles.eiChipsArea}>
              {card.pos && (
                <View style={styles.eiChipPos}>
                  <Text style={styles.eiChipPosText}>{posLabel(card.pos, card.forms_json)}</Text>
                </View>
              )}
              {card.root && card.root_id && (
                <Pressable
                  style={[styles.eiChipOutline, { borderColor: "#9b59b630", backgroundColor: "#9b59b620", maxWidth: "90%", flexShrink: 1 }]}
                  onPress={() => router.push(`/root/${card.root_id}`)}
                >
                  <Text style={{ ...arabicText(20, 30), fontWeight: "600", writingDirection: "rtl", color: "#9b59b6" }}>{card.root}</Text>
                  {card.root_meaning && (
                    <Text style={{ fontSize: 12, fontWeight: "600", color: "#9b59b6", flexShrink: 1 }} numberOfLines={1}>{card.root_meaning}</Text>
                  )}
                  <Text style={{ color: "#9b59b660", fontSize: 10 }}>{" \u203A"}</Text>
                </Pressable>
              )}
              {card.wazn && (
                <Pressable
                  style={[styles.eiChipOutline, { borderColor: "#f39c1230", backgroundColor: "#f39c1220", maxWidth: "90%", flexShrink: 1 }]}
                  onPress={() => router.push(`/pattern/${encodeURIComponent(card.wazn!)}`)}
                >
                  <Text style={{ fontSize: 12, fontWeight: "600", color: "#f39c12" }}>{card.wazn}</Text>
                  {card.wazn_meaning && (
                    <Text style={{ fontSize: 12, fontWeight: "600", color: "#f39c12", flexShrink: 1 }} numberOfLines={1}>{card.wazn_meaning}</Text>
                  )}
                  <Text style={{ color: "#f39c1260", fontSize: 10 }}>{" \u203A"}</Text>
                </Pressable>
              )}
            </View>

            <FormsStrip pos={card.pos} forms={card.forms_json} formsTranslit={card.forms_translit} />
          </View>

          {/* Info sections below hero */}
          <View style={styles.eiInfoSections}>
            {eiSenses.length > 0 && (
              <View style={styles.eiInfoSection}>
                <Text style={[styles.eiSectionLabel, { color: colors.accent }]}>Meanings</Text>
                <SenseList senses={eiSenses} />
              </View>
            )}

            {eiChain.length > 0 && (
              <View style={styles.eiInfoSection}>
                <Text style={[styles.eiSectionLabel, { color: colors.accent }]}>Derivation</Text>
                <ChainRow chain={eiChain} highlight={colors.accent} />
              </View>
            )}

            {eiHasEtymology && (
              <View style={styles.eiInfoSection}>
                <Text style={[styles.eiSectionLabel, { color: colors.accent }]}>Etymology</Text>
                <Text style={styles.eiInfoText}>
                  {ltr(`${card.etymology!.pattern ? `${card.etymology!.pattern}: ` : ""}${card.etymology!.derivation}`)}
                </Text>
              </View>
            )}

            {eiHasMnemonic && (
              <View style={styles.eiInfoSection}>
                <Text style={[styles.eiSectionLabel, { color: "#9b59b6" }]}>Memory Hook</Text>
                <View style={styles.eiMnemonicCard}>
                  <Text style={styles.eiInfoText}>{ltr(card.memory_hooks!.mnemonic!)}</Text>
                </View>
              </View>
            )}

            {card.root && (
              <View style={styles.eiInfoSection}>
                <Pressable
                  style={styles.eiSectionLabelRow}
                  onPress={card.root_id ? () => router.push(`/root/${card.root_id}`) : undefined}
                >
                  <Text style={[styles.eiSectionLabel, { color: "#2ecc71", marginBottom: 0 }]}>
                    Root Family ({knownSiblings.length}/{card.root_family.length})
                  </Text>
                  {card.root_id && <Text style={styles.eiSectionLink}>View all ›</Text>}
                </Pressable>
                <View style={{ flexDirection: "row", alignItems: "center", gap: 8, marginTop: 4 }}>
                  <Text style={{ fontSize: 20, color: colors.accent, fontWeight: "700", fontFamily: fontFamily.arabic, writingDirection: "rtl" }}>{card.root}</Text>
                  {card.root_meaning && <Text style={{ fontSize: 13, color: colors.textSecondary, flex: 1 }}>{card.root_meaning}</Text>}
                </View>
                {(() => {
                  const base = getFormIBase(card.wazn, card.root_family);
                  if (!base) return null;
                  return (
                    <View style={{ marginTop: 6, flexDirection: "row", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                      <Text style={{ fontSize: 11, color: "#f39c12", fontWeight: "600" }}>
                        {VERB_FORM_RELATION[card.wazn!]}
                      </Text>
                      <Text style={{ ...arabicText(20, 32), color: colors.arabic }}>{base.lemma_ar}</Text>
                      {base.gloss_en && <Text style={{ fontSize: 11, color: colors.textSecondary }}>{base.gloss_en}</Text>}
                    </View>
                  );
                })()}
                {knownSiblings.length > 0 && (
                  <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 10, marginTop: 8 }}>
                    {knownSiblings.slice(0, 4).map((sib) => (
                      <View key={sib.lemma_id} style={{ flexDirection: "row", alignItems: "center", gap: 4 }}>
                        <View style={{ width: 5, height: 5, borderRadius: 3, backgroundColor: sib.state === "known" ? "#2ecc71" : "#e67e22" }} />
                        <Text style={{ ...arabicText(20, 32), color: colors.arabic, writingDirection: "rtl" }}>{sib.lemma_ar}</Text>
                        {sib.wazn && <Text style={{ fontSize: 10, color: "#f39c1299", fontWeight: "600" }}>{sib.wazn.replace("form_", "F")}</Text>}
                        {sib.gloss_en && <Text style={{ fontSize: 11, color: colors.textSecondary }}>{sib.gloss_en}</Text>}
                      </View>
                    ))}
                  </View>
                )}
              </View>
            )}

            {eiPhrases.length > 0 && (
              <View style={styles.eiInfoSection}>
                <Text style={[styles.eiSectionLabel, { color: colors.textSecondary }]}>Phrases</Text>
                <PhraseList phrases={eiPhrases} />
              </View>
            )}

            {card.example_ar && eiSenses.length === 0 && (
              <View style={styles.eiInfoSection}>
                <Text style={[styles.eiSectionLabel, { color: colors.textSecondary }]}>Example</Text>
                <Text style={{ ...arabicText(30, 52), color: colors.arabic, writingDirection: "rtl", textAlign: "right" }}>{card.example_ar}</Text>
                {card.example_en && (
                  <Text style={{ fontSize: 14, color: colors.textSecondary, marginTop: 4 }}>{card.example_en}</Text>
                )}
              </View>
            )}

            {eiHasUsageContext && (
              <View style={styles.eiInfoSection}>
                <Text style={[styles.eiSectionLabel, { color: colors.textSecondary }]}>Usage</Text>
                <Text style={styles.eiInfoText}>{ltr(card.memory_hooks!.usage_context!)}</Text>
              </View>
            )}

            {(eiHasFunFact || eiHasCulturalNote) && (
              <View style={styles.eiInfoSection}>
                <Text style={[styles.eiSectionLabel, { color: "#2ecc71" }]}>Did You Know?</Text>
                <View style={styles.eiFunFactCard}>
                  <Text style={styles.eiFunFactText}>
                    {ltr((card.memory_hooks?.fun_fact || card.etymology?.cultural_note)!)}
                  </Text>
                </View>
              </View>
            )}
          </View>
        </ScrollView>

        <View style={styles.reintroActions}>
          <Pressable
            style={styles.reintroRememberBtn}
            onPress={() => {
              shownIntroLemmaIdsRef.current.add(card.lemma_id);
              markIntroShown(card.lemma_id).catch(() => {});
              acknowledgeExperimentIntro(
                card.lemma_id,
                sentenceSession?.session_id,
              ).catch(() => {});
              introScrollRef.current?.scrollTo({ y: 0, animated: false });
              advanceAfterSubmit("understood");
            }}
          >
            <Text style={styles.reintroRememberText}>Continue</Text>
          </Pressable>
          <Pressable
            style={{ alignSelf: "center", paddingVertical: 6, paddingHorizontal: 10 }}
            onPress={() => {
              const lemmaId = card.lemma_id;
              shownIntroLemmaIdsRef.current.add(lemmaId);
              suspendWord(lemmaId, {
                frequency_rank: freqRank,
                source: "intro_card_suspend",
              }).catch(() => {});
              introScrollRef.current?.scrollTo({ y: 0, animated: false });
              advanceAfterSubmit("understood");
            }}
          >
            <Text style={{ color: colors.textSecondary, fontSize: 12, textDecorationLine: "underline" }}>
              Suspend this word
            </Text>
          </Pressable>
        </View>
      </View>
    );
  }

  // Quranic verse card (interleaved in session)
  if (sentenceSession && isVerseSlot) {
    const verseIdx = (currentSlot as { type: "verse"; verseIndex: number }).verseIndex;
    const verse = verseCards[verseIdx];
    if (!verseFlipped && verseShowTimeRef.current === 0) {
      verseShowTimeRef.current = Date.now();
    }

    if (verse) {
      const hasWords = verse.words && verse.words.length > 0;
      const activeVerseWordIdx = tappedOrder.length > 0 && tappedCursor >= 0 ? tappedOrder[tappedCursor] : null;
      const lookedUpWords = verse.words?.filter((_, i) => tappedOrder.includes(i) && !verse.words[i].is_function_word) ?? [];

      return (
        <View style={[styles.container, { paddingTop: Math.max(insets.top, 12) }]}>
          <ProgressBar
            current={cardIndex + 1}
            total={totalCards}
            mode={mode}
            actionMenu={
              <ActionMenu
                focusedLemmaId={lookupLemmaId}
                focusedLemmaAr={lookupResult?.lemma_ar ?? null}
                sentenceId={null}
                askAIContextBuilder={() => {
                  const wordList = verse.words?.map((w: any) => `${w.surface_form} (${w.gloss_en || "?"})`).join(", ") ?? "";
                  const focused = lookupResult ? `\nFocused word: ${lookupSurfaceForm} — ${lookupResult.lemma_ar} (${lookupResult.gloss_en})` : "";
                  return `Quranic verse: ${verse.surah_name_en} ${verse.surah}:${verse.ayah}\nArabic: ${verse.arabic_text}\nTranslation: ${verse.english_translation}\nWords: ${wordList}${focused}`;
                }}
                askAIAutoExplainPrompt={() => {
                  const focused = lookupResult ? `\n\nI'm looking at the word "${lookupSurfaceForm}" (${lookupResult.lemma_ar} — ${lookupResult.gloss_en}).` : "";
                  return `Explain this Quranic verse: ${verse.surah_name_en} ${verse.surah}:${verse.ayah}${focused}\n\nPlease cover:\n- Word-by-word breakdown: for key words, give the traditional Arabic meaning AND any special Quranic/theological significance\n- How the grammar works (verb forms, case endings, particles)\n- The context within the surah — what comes before and after, and why this verse matters\n- Any classical tafsir insights (major commentators' interpretations)\n- Connections to other verses that use the same key words or concepts`;
                }}
                askAIScreen="review"
                extraActions={[
                  {
                    icon: "refresh-outline" as const,
                    label: "Refresh session",
                    onPress: () => loadSession(undefined, true),
                  },
                ]}
              />
            }
          />
          <ScrollView
            contentContainerStyle={{ padding: 20, paddingBottom: 8 }}
            showsVerticalScrollIndicator={false}
          >
            {/* Attribution — pinned at top */}
            <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 8, marginBottom: 20 }}>
              <Text style={{ fontSize: 13, color: "#d4a056", fontWeight: "600" }}>
                {verse.surah_name_en || `Surah ${verse.surah}`} : {verse.ayah}
              </Text>
              {verse.surah_name_ar && (
                <Text style={{ fontSize: 15, color: "#d4a056", fontFamily: fontFamily.arabic, writingDirection: "rtl" }}>
                  {verse.surah_name_ar}
                </Text>
              )}
              {verse.is_new && (
                <View style={{ backgroundColor: "#d4a05620", borderRadius: 8, paddingHorizontal: 8, paddingVertical: 2 }}>
                  <Text style={{ fontSize: 11, color: "#d4a056", fontWeight: "600" }}>NEW</Text>
                </View>
              )}
            </View>

            {/* Arabic text — tappable words if word data available */}
            {hasWords ? (
              <View style={{ flexDirection: "row-reverse", flexWrap: "wrap", justifyContent: "center", gap: 6, marginBottom: 20 }}>
                {verse.words.map((w, i) => {
                  const isActive = tappedOrder.length > 0 && tappedCursor >= 0 && tappedOrder[tappedCursor] === i;
                  const isLookedUp = tappedOrder.includes(i);
                  return (
                  <Pressable
                    key={i}
                    onPress={async () => {
                      // Re-tap active word → remove from history
                      if (isActive) {
                        removeFromTappedHistory(i);
                        return;
                      }

                      // Function words / no lemma → show gloss-only card
                      if (w.is_function_word || !w.lemma_id) {
                        const fnResult: WordLookupResult = {
                          lemma_id: w.lemma_id ?? 0,
                          lemma_ar: w.lemma_ar ?? "",
                          gloss_en: w.gloss_en ?? null,
                          transliteration: null,
                          root: w.root ?? null,
                          root_meaning: w.root_meaning ?? null,
                          root_id: null,
                          pos: w.pos ?? null,
                          forms_json: null,
                          example_ar: null,
                          frequency_rank: null,
                          cefr_level: null,
                          example_en: null,
                          grammar_details: [],
                          root_family: [],
                          is_function_word: true,
                        };
                        setLookupSurfaceForm(w.surface_form);
                        setLookupLemmaId(null);
                        setLookupResult(fnResult);
                        setLookupLoading(false);
                        setLookupShowMeaning(true);
                        addToTappedHistory(i, { surfaceForm: w.surface_form, lemmaId: null, result: fnResult, markState: null, showMeaning: true });
                        return;
                      }

                      // Content word → fetch full WordInfoCard
                      const reqId = ++lookupRequestRef.current;
                      setLookupSurfaceForm(w.surface_form);
                      setLookupLoading(true);
                      setLookupShowMeaning(true);
                      setLookupResult(null);
                      setLookupLemmaId(w.lemma_id);
                      addToTappedHistory(i, { surfaceForm: w.surface_form, lemmaId: w.lemma_id, result: null, markState: null, showMeaning: true });
                      try {
                        const tapAt = Date.now();
                        const result = await lookupReviewWord(w.lemma_id!);
                        recordLookupMs(Date.now() - tapAt);
                        if (lookupRequestRef.current !== reqId) return;
                        setLookupResult(result);
                        tappedCacheRef.current.set(i, { surfaceForm: w.surface_form, lemmaId: w.lemma_id, result, markState: null, showMeaning: true });
                      } catch {
                        if (lookupRequestRef.current !== reqId) return;
                        const fallbackResult: WordLookupResult = {
                          lemma_id: w.lemma_id ?? 0,
                          lemma_ar: w.lemma_ar ?? "",
                          gloss_en: w.gloss_en ?? null,
                          transliteration: null,
                          root: w.root ?? null,
                          root_meaning: w.root_meaning ?? null,
                          root_id: null,
                          pos: w.pos ?? null,
                          forms_json: null,
                          example_ar: null,
                          frequency_rank: null,
                          cefr_level: null,
                          example_en: null,
                          grammar_details: [],
                          root_family: [],
                        };
                        setLookupResult(fallbackResult);
                        tappedCacheRef.current.set(i, { surfaceForm: w.surface_form, lemmaId: w.lemma_id, result: fallbackResult, markState: null, showMeaning: true });
                      } finally {
                        if (lookupRequestRef.current === reqId) setLookupLoading(false);
                      }
                    }}
                    style={{
                      paddingHorizontal: 4,
                      paddingVertical: 2,
                      borderRadius: 4,
                      backgroundColor: isActive ? "#d4a05625" : "transparent",
                      borderBottomWidth: isLookedUp && !isActive ? 2 : isActive ? 2 : 0,
                      borderBottomColor: isActive ? "#d4a056" : "#d4a05650",
                    }}
                  >
                    <Text style={{
                      ...arabicText(verseFlipped ? 30 : 36, verseFlipped ? 58 : 68),
                      color: colors.arabic,
                      writingDirection: "rtl",
                    }}>
                      {w.surface_form}
                    </Text>
                  </Pressable>
                  );
                })}
              </View>
            ) : (
              <Text style={{
                ...arabicText(verseFlipped ? 30 : 36, verseFlipped ? 58 : 68),
                color: colors.arabic,
                writingDirection: "rtl",
                textAlign: "center",
                marginBottom: 20,
              }}>
                {verse.arabic_text}
              </Text>
            )}

            {/* Translation (shown after flip) */}
            {verseFlipped && (
              <View style={{ borderTopWidth: 1, borderTopColor: "#d4a05630", paddingTop: 16, marginBottom: 12 }}>
                <Text style={{
                  fontSize: 16,
                  lineHeight: 26,
                  color: colors.textSecondary,
                  textAlign: "center",
                }}>
                  {verse.english_translation}
                </Text>
                {verse.transliteration && (
                  <Text style={{
                    fontSize: 15,
                    color: "#8888a0",
                    fontFamily: fontFamily.translit,
                    marginTop: 8,
                    textAlign: "center",
                    lineHeight: 24,
                  }}>
                    {verse.transliteration}
                  </Text>
                )}

                {/* Looked-up words summary pills */}
                {lookedUpWords.length > 0 && (
                  <View style={{ flexDirection: "row", flexWrap: "wrap", justifyContent: "center", gap: 6, marginTop: 14 }}>
                    {lookedUpWords.map((w, i) => (
                      <View key={i} style={{
                        backgroundColor: "#d4a05610",
                        borderWidth: 1,
                        borderColor: "#d4a05620",
                        borderRadius: 8,
                        paddingHorizontal: 8,
                        paddingVertical: 3,
                        flexDirection: "row",
                        alignItems: "center",
                        gap: 4,
                      }}>
                        <Text style={{ ...arabicText(20, 30), color: colors.arabic, writingDirection: "rtl" }}>
                          {w.lemma_ar || w.surface_form}
                        </Text>
                        {w.gloss_en && (
                          <Text style={{ fontSize: 10, color: "#888" }}>{w.gloss_en}</Text>
                        )}
                      </View>
                    ))}
                  </View>
                )}
              </View>
            )}
          </ScrollView>

          {tappedOrder.length > 0 && (
            <WordInfoCard
              result={lookupResult}
              loading={lookupLoading}
              surfaceForm={lookupSurfaceForm}
              markState={null}
              showMeaning={true}
              reserveSpace={false}
              onNavigateToDetail={(id) => router.push(`/word/${id}`)}
              onNavigateToPattern={(wazn) => router.push(`/pattern/${encodeURIComponent(wazn)}`)}
              onNavigateToRoot={(rootId) => router.push(`/root/${rootId}`)}
              onPrev={handleLookupPrev}
              onNext={handleLookupNext}
              hasPrev={tappedCursor > 0}
              hasNext={tappedCursor < tappedOrder.length - 1}
            />
          )}

          <View style={{ padding: 16, gap: 10 }}>
            {!verseFlipped ? (
              <View style={{ flexDirection: "row", gap: 10 }}>
                <Pressable
                  style={{ flex: 1, backgroundColor: "#2ecc7115", borderWidth: 1, borderColor: "#2ecc7125", borderRadius: 12, paddingVertical: 14, alignItems: "center" }}
                  onPress={() => {
                    const ms = Date.now() - verseShowTimeRef.current;
                    submitVerseReview(verse.verse_id, "got_it", sentenceSession?.session_id, ms).catch(() => {});
                    setVerseFlipped(false);
                    setTappedOrder([]); setTappedCursor(-1); tappedCacheRef.current = new Map();
                    setLookupResult(null); setLookupSurfaceForm(null); setLookupLemmaId(null);
                    verseShowTimeRef.current = 0;
                    advanceAfterSubmit("understood");
                  }}
                >
                  <Text style={{ color: "#2ecc71", fontSize: 13, fontWeight: "500" }}>Know it</Text>
                </Pressable>
                <Pressable
                  style={{ flex: 2, backgroundColor: "#d4a056", borderRadius: 12, paddingVertical: 14, alignItems: "center" }}
                  onPress={() => setVerseFlipped(true)}
                >
                  <Text style={{ color: "#fff", fontSize: 16, fontWeight: "600" }}>Show Translation</Text>
                </Pressable>
              </View>
            ) : (
              <View style={{ flexDirection: "row", gap: 10 }}>
                <Pressable
                  style={{ flex: 1, backgroundColor: "#e74c3c20", borderWidth: 1, borderColor: "#e74c3c30", borderRadius: 12, paddingVertical: 14, alignItems: "center" }}
                  onPress={() => {
                    const ms = Date.now() - verseShowTimeRef.current;
                    submitVerseReview(verse.verse_id, "not_yet", sentenceSession?.session_id, ms).catch(() => {});
                    setVerseFlipped(false);
                    setTappedOrder([]); setTappedCursor(-1); tappedCacheRef.current = new Map();
                    setLookupResult(null); setLookupSurfaceForm(null); setLookupLemmaId(null);
                    verseShowTimeRef.current = 0;
                    advanceAfterSubmit("no_idea");
                  }}
                >
                  <Text style={{ color: "#e74c3c", fontSize: 14, fontWeight: "600" }}>Not yet</Text>
                </Pressable>
                <Pressable
                  style={{ flex: 1, backgroundColor: "#f39c1220", borderWidth: 1, borderColor: "#f39c1230", borderRadius: 12, paddingVertical: 14, alignItems: "center" }}
                  onPress={() => {
                    const ms = Date.now() - verseShowTimeRef.current;
                    submitVerseReview(verse.verse_id, "partially", sentenceSession?.session_id, ms).catch(() => {});
                    setVerseFlipped(false);
                    setTappedOrder([]); setTappedCursor(-1); tappedCacheRef.current = new Map();
                    setLookupResult(null); setLookupSurfaceForm(null); setLookupLemmaId(null);
                    verseShowTimeRef.current = 0;
                    advanceAfterSubmit("partial");
                  }}
                >
                  <Text style={{ color: "#f39c12", fontSize: 14, fontWeight: "600" }}>Partially</Text>
                </Pressable>
                <Pressable
                  style={{ flex: 1, backgroundColor: "#2ecc7120", borderWidth: 1, borderColor: "#2ecc7130", borderRadius: 12, paddingVertical: 14, alignItems: "center" }}
                  onPress={() => {
                    const ms = Date.now() - verseShowTimeRef.current;
                    submitVerseReview(verse.verse_id, "got_it", sentenceSession?.session_id, ms).catch(() => {});
                    setVerseFlipped(false);
                    setTappedOrder([]); setTappedCursor(-1); tappedCacheRef.current = new Map();
                    setLookupResult(null); setLookupSurfaceForm(null); setLookupLemmaId(null);
                    verseShowTimeRef.current = 0;
                    advanceAfterSubmit("understood");
                  }}
                >
                  <Text style={{ color: "#2ecc71", fontSize: 14, fontWeight: "600" }}>Got it</Text>
                </Pressable>
              </View>
            )}
          </View>
        </View>
      );
    }
  }

  // Intro card mid-session (deprecated intro_candidates)
  if (sentenceSession && isIntroSlot) {
    const candidate = autoIntroduced[currentSlot!.type === "intro" ? currentSlot!.candidateIndex : 0];
    const knownSiblings = candidate.root_family?.filter(
      (s) => (s.state === "known" || s.state === "learning") && s.lemma_id !== candidate.lemma_id
    ) ?? [];

    function handleIntroLearn() {
      introduceWord(candidate.lemma_id).catch(() => {});
      setIntroducedLemmaIds(prev => new Set([...prev, candidate.lemma_id]));
      advanceAfterSubmit("understood");
    }

    return (
      <View style={[styles.container, { paddingTop: Math.max(insets.top, 12) }]}>
        <ProgressBar
          current={cardIndex + 1}
          total={totalCards}
          mode={mode}
          actionMenu={
            <ActionMenu
              focusedLemmaId={candidate.lemma_id}
              focusedLemmaAr={candidate.lemma_ar}
              sentenceId={null}
              askAIContextBuilder={buildContext}
              askAIScreen="review"
            />
          }
        />
        <ScrollView
          ref={introScrollRef}
          contentContainerStyle={styles.reintroScrollContent}
          showsVerticalScrollIndicator={false}
        >
          <View style={styles.reintroCard}>
            <Text style={[styles.reintroLabel, { color: colors.accent }]}>New word</Text>
            {candidate.story_title && (
              <View style={styles.storySourceBadge}>
                <Text style={styles.storySourceText}>From: {candidate.story_title}</Text>
              </View>
            )}
            <View style={styles.reintroWordHeader}>
              <Text style={styles.reintroArabic}>{candidate.lemma_ar}</Text>
              <PlayButton audioUrl={candidate.audio_url} word={candidate.lemma_ar} />
            </View>
            <Text style={styles.introMeaningLabel}>Meaning</Text>
            <Text style={styles.reintroEnglish}>{candidate.gloss_en}</Text>
            {candidate.transliteration && (
              <Text style={styles.reintroTranslit}>{candidate.transliteration}</Text>
            )}
            {candidate.pos && (
              <Text style={styles.reintroPos}>
                {posLabel(candidate.pos, candidate.forms_json)}
              </Text>
            )}
            <FormsRow pos={candidate.pos} forms={candidate.forms_json} />
            <GrammarRow details={candidate.grammar_details} />

            {candidate.example_ar && (
              <View style={styles.reintroExample}>
                <Text style={styles.reintroExampleAr}>{candidate.example_ar}</Text>
                {candidate.example_en && (
                  <Text style={styles.reintroExampleEn}>{candidate.example_en}</Text>
                )}
              </View>
            )}

            {candidate.root && (
              <View style={styles.reintroRoot}>
                <Text style={styles.reintroRootText}>
                  {candidate.root}
                  {candidate.root_meaning ? ` \u2014 ${candidate.root_meaning}` : ""}
                </Text>
                {candidate.root_family.length > 0 && (
                  <Text style={styles.reintroRootSiblings}>
                    {knownSiblings.length}/{candidate.root_family.length}
                  </Text>
                )}
                {knownSiblings.length > 0 && (
                  <View style={styles.reintroSiblingList}>
                    {knownSiblings.slice(0, 4).map((sib) => (
                      <Text key={sib.lemma_id} style={styles.reintroSiblingItem}>
                        {sib.lemma_ar} {sib.gloss_en ? `\u2014 ${sib.gloss_en}` : ""}
                      </Text>
                    ))}
                  </View>
                )}
              </View>
            )}
          </View>
        </ScrollView>

        <View style={styles.reintroActions}>
          <Pressable
            style={styles.reintroShowAgainBtn}
            onPress={() => advanceAfterSubmit("understood")}
          >
            <Text style={styles.reintroShowAgainText}>Skip</Text>
          </Pressable>
          <Pressable
            style={styles.reintroRememberBtn}
            onPress={handleIntroLearn}
          >
            <Text style={styles.reintroRememberText}>Learn</Text>
          </Pressable>
        </View>
      </View>
    );
  }

  if (!sentenceSession) {
    return (
      <View style={[styles.container, { paddingTop: Math.max(insets.top, 12) }]}>
        <Text style={styles.emptyTitle}>No sentences available</Text>
        <Text style={styles.emptySubtitle}>Try introducing more words in Learn mode</Text>
      </View>
    );
  }

  const item = sentenceSession.items[sentenceItemIndex];
  const showSentenceInfo = item.sentence_id != null && !isPassageCard(item);
  const showStoryInfo = item.sentence_id != null && isPassageCard(item);

  const pickedConfusionLemmaId =
    lookupLemmaId != null && confusionCaptures[lookupLemmaId]?.capture_method === "suggested_pick"
      ? confusionCaptures[lookupLemmaId].confused_with_lemma_id ?? null
      : null;
  const focusedWordIndex = focusedReviewWordIndex;
  const assistedWord =
    activeAssistedRecognitionIndex != null
      ? item.words[activeAssistedRecognitionIndex]
      : null;
  const assistedWordHasStoredTashkeel = assistedWord
    ? hasTashkeel(assistedWord.surface_form)
    : false;
  const assistedWordInitiallyShowedTashkeel = assistedWord
    ? assistedWord.show_tashkeel !== false && assistedWordHasStoredTashkeel
    : true;
  const ensureFocusedCause = (cause: WordFailureCause) => {
    if (focusedWordIndex == null) return;
    setFailureCausesByIndex((prev) => {
      const current = prev[focusedWordIndex] ?? [];
      if (current.includes(cause)) return prev;
      return {
        ...prev,
        [focusedWordIndex]: toggleFailureCause(current, cause),
      };
    });
  };
  const handleToggleAssistedCause = (cause: WordFailureCause) => {
    if (activeAssistedRecognitionIndex == null) return;
    const currentlySelected =
      failureCausesByIndex[activeAssistedRecognitionIndex]?.includes(cause)
      ?? false;
    setFailureCausesByIndex((prev) => ({
      ...prev,
      [activeAssistedRecognitionIndex]: toggleFailureCause(
        prev[activeAssistedRecognitionIndex] ?? [],
        cause,
      ),
    }));
    if (
      cause === "mixed_up"
      && currentlySelected
      && lookupLemmaId != null
    ) {
      setConfusionCaptures((prev) => {
        if (!prev[lookupLemmaId]) return prev;
        const next = { ...prev };
        delete next[lookupLemmaId];
        return next;
      });
    }
  };
  const handlePickConfusion = (chosenLemmaId: number) => {
    if (lookupLemmaId == null || !confusionData) return;
    const candidateIds = [
      ...(confusionData.similar_words ?? []).map((w) => w.lemma_id),
      ...(confusionData.phonetic_similar ?? []).map((w) => w.lemma_id),
    ];
    setConfusionCaptures((prev) => ({
      ...prev,
      [lookupLemmaId]: {
        failed_lemma_id: lookupLemmaId,
        capture_method: "suggested_pick",
        confused_with_lemma_id: chosenLemmaId,
        candidates_shown: Array.from(new Set(candidateIds)),
      },
    }));
    ensureFocusedCause("mixed_up");
  };

  const handleTashkeelToggle = () => {
    if (cardState === "front") readingTimingRef.current?.assist();
    const side = cardState === "back" || cardState === "answer"
      ? "back"
      : "front";
    setTashkeelInteraction((current) =>
      toggleTashkeelInteraction(current, side)
    );
  };

  return (
    <KeyboardAvoidingView
      style={{ flex: 1 }}
      behavior={Platform.OS === "ios" ? "padding" : undefined}
      keyboardVerticalOffset={Platform.OS === "ios" ? insets.top : 0}
    >
    <View
      style={[styles.container, isListening && styles.listeningContainer, { paddingTop: Math.max(insets.top, 12) }, compactReveal && { paddingBottom: Math.max(insets.bottom, 8) }]}
    >
      <ProgressBar
        current={cardIndex + 1}
        total={totalCards}
        mode={mode}
        onBack={canGoBack ? handleGoBack : null}
        actionMenu={
          <ActionMenu
            onOpen={() => readingTimingRef.current?.assist()}
            focusedLemmaId={lookupLemmaId}
            focusedLemmaAr={lookupResult?.lemma_ar ?? null}
            sentenceId={item.sentence_id}
            askAIContextBuilder={buildContext}
            askAIScreen="review"
            askAIAutoExplainPrompt={buildAutoExplainPrompt}
            extraActions={[
              ...(showSentenceInfo ? [{
                icon: "information-circle-outline" as const,
                label: "Sentence info",
                onPress: () => setSentenceInfoVisible(true),
              }] : []),
              ...(showStoryInfo ? [{
                icon: "book-outline" as const,
                label: "Story info",
                onPress: () => setStoryInfoVisible(true),
              }] : []),
              {
                icon: "refresh-outline" as const,
                label: "Refresh session",
                onPress: () => loadSession(undefined, true),
              },
            ]}
          />
        }
        onWrapUp={(results?.total ?? 0) >= 2 ? handleWrapUp : null}
      />

      <View style={{ flex: 1, minHeight: 0 }} onLayout={(e) => setReadingRegionHeight(e.nativeEvent.layout.height)}>
      <ScrollView
        style={{ flex: 1, minHeight: 0 }}
        contentContainerStyle={[styles.sentenceArea, !isListening && styles.readingSentenceArea]}
        showsVerticalScrollIndicator={false}
        onContentSizeChange={(_w, h) => setSentenceContentHeight(h)}
      >
        {isListening ? (
          <SentenceListeningCard
            item={item}
            cardState={cardState as ListeningCardState}
            missedIndices={missedIndices}
            confusedIndices={confusedIndices}
            onToggleMissed={toggleMissed}
            audioPlaying={audioPlaying}
            onReplay={() => playTtsAudio()}
            onReplaySlow={() => playTtsAudio(true)}
            overridden={
              cardState === "answer"
                ? tashkeelInteraction.backOverride
                : tashkeelInteraction.frontOverride
            }
            onToggleTashkeel={handleTashkeelToggle}
          />
        ) : (
          <SentenceReadingCard
            timingIgnored={timing.ignored}
            onIgnoreTiming={timing.ignore}
            item={item}
            cardState={cardState as ReadingCardState}
            missedIndices={missedIndices}
            confusedIndices={confusedIndices}
            onWordTap={handleWordTap}
            overridden={
              cardState === "back"
                ? tashkeelInteraction.backOverride
                : tashkeelInteraction.frontOverride
            }
            onToggleTashkeel={handleTashkeelToggle}
            hearFirst={hearFirst}
            arabicHidden={audioGate && cardState === "front"}
            audioPlaying={audioPlaying}
            onToggleHearFirst={toggleHearFirst}
            onReplay={() => playTtsAudio()}
            onReplaySlow={() => playTtsAudio(true)}
            onRevealArabic={() => setAudioGate(false)}
          />
        )}

      </ScrollView>

      {!isListening && (lookupSurfaceForm != null || lookupLoading) && (
      // Only the word card scrolls inside the height cap; the reason icons stay put.
      <View style={styles.wordDock}>
       <View style={[styles.wordDockContent, styles.wordDockInner]}>
        <View style={[styles.lookupRow, styles.wordDockInner]}>
          <ScrollView
            style={[styles.lookupContent, { maxHeight: wordPanelMaxHeight(activeAssistedRecognitionIndex != null
              && activeAssistedRecognitionIndex === focusedReviewWordIndex && assistedWord != null) }]}
            keyboardShouldPersistTaps="handled"
            showsVerticalScrollIndicator={true}
            nestedScrollEnabled
          >
            {!isListening && !lookupMinimized && (
              <WordInfoCard
                minimal
                onOpenDetails={() => setLargeWordOpen(true)}
                result={lookupResult}
                loading={lookupLoading}
                surfaceForm={lookupSurfaceForm}
                markState={focusedWordMark}
                showMeaning={lookupShowMeaning}
                onShowMeaning={() => {
                  readingTimingRef.current?.assist();
                  setLookupShowMeaning(true);
                  if (tappedCursor >= 0 && tappedCursor < tappedOrder.length) {
                    const idx = tappedOrder[tappedCursor];
                    const cached = tappedCacheRef.current.get(idx);
                    if (cached) tappedCacheRef.current.set(idx, { ...cached, showMeaning: true });
                  }
                }}
                reserveSpace={false}
                onMinimize={() => setLookupMinimized(true)}
                onNavigateToDetail={(id) => router.push(`/word/${id}`)}
                onNavigateToPattern={(wazn) => router.push(`/pattern/${encodeURIComponent(wazn)}`)}
                onNavigateToRoot={(rootId) => router.push(`/root/${rootId}`)}
                onPrev={handleLookupPrev}
                onNext={handleLookupNext}
                hasPrev={tappedCursor > 0}
                hasNext={tappedCursor < tappedOrder.length - 1}
                surfaceTranslit={lookupSurfaceTranslit}
                confusionData={confusionData}
                onPickConfusion={handlePickConfusion}
                pickedConfusionLemmaId={pickedConfusionLemmaId}
                showConfusionCandidates={false}
              />
            )}

            {!isListening && lookupMinimized && lookupSurfaceForm && (
              <Pressable accessibilityRole="button" accessibilityLabel="Show word explanation"
                onPress={() => setLookupMinimized(false)} style={styles.restoreLookup}>
                <Ionicons name="expand-outline" size={16} color={colors.textSecondary} />
                <Text style={styles.restoreLookupText}>Word explanation</Text>
              </Pressable>
            )}
          </ScrollView>
        </View>

          {!lookupMinimized && !isListening
            && activeAssistedRecognitionIndex != null
            && activeAssistedRecognitionIndex === focusedReviewWordIndex
            && assistedWord != null
            && (
              <AssistedRecognitionCauses
                compact
                otherWordSurface={
                  activeAssistedRecognitionIndex !== focusedReviewWordIndex
                    ? assistedWord.surface_form
                    : null
                }
                rating={missedIndices.has(activeAssistedRecognitionIndex) ? 1 : 2}
                selected={
                  failureCausesByIndex[activeAssistedRecognitionIndex] ?? []
                }
                missingTashkeelApplicable={
                  assistedWordHasStoredTashkeel
                  && !assistedWordInitiallyShowedTashkeel
                }
                onMixedUpPress={focusedWordMark != null ? () => {
                  // A plain toggle: off again on a second tap, which also drops
                  // the named word. Turning it on opens the optional naming popover.
                  const selected = (failureCausesByIndex[activeAssistedRecognitionIndex] ?? []).includes("mixed_up");
                  handleToggleAssistedCause("mixed_up");
                  setConfusionPopoverOpen(!selected);
                } : undefined}
                mixedUpExpanded={confusionPopoverOpen}
                onToggle={handleToggleAssistedCause}
              />
          )}
        {!isListening && !lookupMinimized && (<>
              {/* Named capture stays bound to the focused marked token, red or yellow. */}
              {activeAssistedRecognitionIndex === focusedReviewWordIndex
                && focusedWordMark != null
                && lookupLemmaId != null && (
                <ConfusionPicker
                  key={`${sentenceSession.session_id}:${cardIndex}:${focusedReviewWordIndex}`}
                  visible={confusionPopoverOpen}
                  onClose={() => setConfusionPopoverOpen(false)}
                  failedLemmaId={lookupLemmaId}
                  confusionData={confusionData}
                  existing={confusionCaptures[lookupLemmaId]}
                  onSave={(capture) => {
                    ensureFocusedCause("mixed_up");
                    setConfusionCaptures((prev) => ({
                      ...prev,
                      [capture.failed_lemma_id]: capture,
                    }));
                  }}
                  onClear={() => {
                    setConfusionCaptures((prev) => {
                      if (!prev[lookupLemmaId]) return prev;
                      const next = { ...prev };
                      delete next[lookupLemmaId];
                      return next;
                    });
                  }}
                />
              )}
        </>)}
       </View>
      </View>
      )}
      </View>

      <View style={styles.bottomActions}>
        {isListening ? (
          <ListeningActions
            cardState={cardState as ListeningCardState}
            hasMarked={missedIndices.size + confusedIndices.size > 0}
            onAdvance={advanceState}
            onSubmit={handleSubmit}
            submitting={submittingReview}
          />
        ) : (
          <ReadingActions
            cardState={cardState as ReadingCardState}
            hasSentence={true}
            hasMarked={missedIndices.size + confusedIndices.size > 0}
            onAdvance={advanceState}
            onSubmit={handleSubmit}
            submitting={submittingReview}
          />
        )}
      </View>

      <WordDetailsModal key={lookupResult?.lemma_id ?? "none"} visible={largeWordOpen} onClose={() => setLargeWordOpen(false)}
        result={lookupResult} surfaceForm={lookupSurfaceForm} surfaceTranslit={lookupSurfaceTranslit}
        markState={focusedWordMark} confusionData={confusionData}
        capture={lookupLemmaId != null ? confusionCaptures[lookupLemmaId] : undefined} currentSentenceId={item.sentence_id}
        onWord={id => router.push(`/word/${id}`)} onRoot={id => router.push(`/root/${id}`)}
        onPattern={wazn => router.push(`/pattern/${encodeURIComponent(wazn)}`)} />

      {showSentenceInfo && (
        <SentenceInfoModal
          sentenceId={item.sentence_id!}
          visible={sentenceInfoVisible}
          onClose={() => setSentenceInfoVisible(false)}
          selectionInfo={item.selection_info}
        />
      )}
      {showStoryInfo && (
        <StoryInfoModal
          sentenceId={item.sentence_id!}
          visible={storyInfoVisible}
          onClose={() => setStoryInfoVisible(false)}
        />
      )}
    </View>
    </KeyboardAvoidingView>
  );
}


// --- Sentence-First Cards ---

function PassagePairedReveal({
  item,
  missedIndices,
  confusedIndices,
  onWordTap,
  showDiacritics,
  arabicFont,
}: {
  item: SentenceReviewItem;
  missedIndices: Set<number>;
  confusedIndices: Set<number>;
  onWordTap: (index: number, lemmaId: number | null) => void;
  showDiacritics: boolean;
  arabicFont: string;
}) {
  return (
    <View style={styles.passageRevealList}>
      {item.passage_sentences?.map((span) => (
        <View key={span.sentence_id} style={styles.passageRevealBlock}>
          <Text style={[styles.passageRevealArabic, { fontFamily: arabicFont }]}>
            {item.words.slice(span.start_index, span.end_index).map((word, offset) => {
              const index = span.start_index + offset;
              const wordStyle = missedIndices.has(index)
                ? styles.missedWord
                : confusedIndices.has(index)
                  ? styles.confusedWord
                  : undefined;
              return (
                <Text key={`${span.sentence_id}-${index}`}>
                  {offset > 0 ? " " : null}
                  <Text
                    onPress={() => onWordTap(index, word.lemma_id ?? null)}
                    style={wordStyle}
                  >
                    {showDiacritics ? word.surface_form : stripDiacritics(word.surface_form)}
                  </Text>
                </Text>
              );
            })}
          </Text>
          <Text style={styles.passageRevealEnglish}>{span.english_translation}</Text>
          {!!span.transliteration && (
            <Text style={styles.passageRevealTranslit}>{span.transliteration}</Text>
          )}
        </View>
      ))}
    </View>
  );
}

function SentenceReadingCard({
  timingIgnored,
  onIgnoreTiming,
  item,
  cardState,
  missedIndices,
  confusedIndices,
  onWordTap,
  overridden,
  onToggleTashkeel,
  hearFirst,
  arabicHidden,
  audioPlaying,
  onToggleHearFirst,
  onReplay,
  onReplaySlow,
  onRevealArabic,
}: {
  timingIgnored: boolean;
  onIgnoreTiming: () => void;
  item: SentenceReviewItem;
  cardState: ReadingCardState;
  missedIndices: Set<number>;
  confusedIndices: Set<number>;
  onWordTap: (index: number, lemmaId: number | null) => void;
  overridden: boolean;
  onToggleTashkeel: () => void;
  hearFirst: boolean;
  arabicHidden: boolean;
  audioPlaying: boolean;
  onToggleHearFirst: () => void;
  onReplay: () => void;
  onReplaySlow: () => void;
  onRevealArabic: () => void;
}) {
  const showAnswer = cardState === "back";
  const breaks = passageWordBreaks(item);
  const englishLines = passageLines(item, "english_translation");
  const translitLines = passageLines(item, "transliteration");
  const currentFont = arabicFontForSentence(item.sentence_id);
  const pairedReveal = showAnswer && isPassageCard(item) && (item.passage_sentences?.length ?? 0) > 1;

  return (
    <>
      {!pairedReveal && <View style={arabicHidden ? styles.hearFirstHidden : undefined}>
      <Text style={[styles.sentenceArabic, showAnswer && styles.readingArabicRevealed, { fontFamily: currentFont.font }, arabicHidden && { opacity: 0 }]}>
        {item.words.map((word, i) => {
          const isMissed = missedIndices.has(i);
          const isConfused = confusedIndices.has(i);
          const wordStyle = isMissed
            ? styles.missedWord
            : isConfused
              ? styles.confusedWord
              : undefined;
          const showDiacritics = showAnswer
            ? !overridden
            : (overridden || word.show_tashkeel !== false);
          return (
            <Text key={`t-${i}`}>
              {i > 0 ? (breaks.before.has(i) ? "\n" : " ") : null}
              <Text
                onPress={() => onWordTap(i, word.lemma_id ?? null)}
                style={wordStyle}
              >
                {showDiacritics ? word.surface_form : stripDiacritics(word.surface_form)}
              </Text>
              {breaks.after.has(i) ? "\n" : null}
            </Text>
          );
        })}
      </Text>
      {arabicHidden && (
        <View style={styles.hearFirstActions}>
          <Pressable onPress={onReplay} onLongPress={onReplaySlow} style={styles.hearFirstButton}
            accessibilityRole="button" accessibilityLabel="Play the sentence again" accessibilityHint="Hold to play it slowly.">
            <Ionicons name={audioPlaying ? "volume-high" : "play"} size={18} color={colors.textSecondary} />
            <Text style={styles.hearFirstButtonText}>Replay</Text>
          </Pressable>
          <Pressable onPress={onRevealArabic} style={styles.hearFirstButton}
            accessibilityRole="button" accessibilityLabel="Show the Arabic">
            <Ionicons name="eye-outline" size={18} color={colors.textSecondary} />
            <Text style={styles.hearFirstButtonText}>Reveal</Text>
          </Pressable>
        </View>
      )}
      </View>}

      <View style={[styles.cardToggles, { marginTop: 0, marginBottom: 0, height: 22, alignItems: "center" }]}>
        <Pressable onPress={onIgnoreTiming} style={[styles.timingControl, { height: 22 }]} hitSlop={11}
          accessibilityRole="button" accessibilityLabel={timingIgnored ? "Timing ignored for this sentence" : "Ignore timing for this sentence"}
          accessibilityHint="Use after a distraction. Your review still counts."
          accessibilityState={{ disabled: timingIgnored }} disabled={timingIgnored}>
          <Ionicons name={timingIgnored ? "time-outline" : "timer-outline"} size={14}
            color={colors.textSecondary} style={{ opacity: timingIgnored ? 0.3 : 0.65 }} />
        </Pressable>
        {hearFirst && !arabicHidden && (
          <Pressable onPress={onReplay} onLongPress={onReplaySlow} style={[styles.timingControl, { height: 22 }]} hitSlop={11}
            accessibilityRole="button" accessibilityLabel="Play the sentence again" accessibilityHint="Hold to play it slowly.">
            <Ionicons name="play-outline" size={14} color={colors.textSecondary}
              style={{ opacity: audioPlaying ? 1 : 0.65 }} />
          </Pressable>
        )}
        <Pressable onPress={onToggleHearFirst} style={[styles.timingControl, { height: 22 }]} hitSlop={11}
          accessibilityRole="switch" accessibilityState={{ checked: hearFirst }}
          accessibilityLabel="Hear each sentence before reading it">
          <Ionicons name={hearFirst ? "volume-medium" : "volume-medium-outline"} size={14}
            color={colors.textSecondary} style={{ opacity: hearFirst ? 0.9 : 0.3 }} />
        </Pressable>
        <Pressable
          onPress={onToggleTashkeel}
          style={[styles.toggleDot, { paddingVertical: 4 }]}
          hitSlop={12}
        >
          <View style={[styles.toggleDotInner, { opacity: overridden ? 1.0 : 0.3 }]} />
        </Pressable>
      </View>

      <View
        style={[
          styles.answerSection,
          showAnswer ? { minHeight: 0 } : styles.answerSectionStable,
          !showAnswer && styles.answerSectionHidden,
        ]}
      >
          <View style={[styles.divider, { marginVertical: 2 }]} />
          {pairedReveal ? (
            <PassagePairedReveal
              item={item}
              missedIndices={missedIndices}
              confusedIndices={confusedIndices}
              onWordTap={onWordTap}
              showDiacritics={!overridden}
              arabicFont={currentFont.font}
            />
          ) : showAnswer ? (
            englishLines.map((line, i) => (
              <Text key={`en-${i}`} style={styles.sentenceEnglish}>
                {line}
              </Text>
            ))
          ) : (
            <Text style={styles.sentenceEnglish}> </Text>
          )}
          {!pairedReveal && (!showAnswer || translitLines.length > 0) && <View style={styles.translitSlot}>
            <Text style={[styles.sentenceTranslit, { fontSize: 14, lineHeight: 19, marginTop: 4 }, !showAnswer && styles.hiddenText]}>
              {showAnswer && translitLines.length > 0 ? translitLines.join("\n") : " "}
            </Text>
          </View>}
        </View>
    </>
  );
}

function AudioControls({
  audioPlaying,
  onReplay,
  onReplaySlow,
}: {
  audioPlaying: boolean;
  onReplay: () => void;
  onReplaySlow: () => void;
}) {
  return (
    <View style={styles.audioControls}>
      <Pressable
        style={[styles.audioControlButton, audioPlaying && styles.audioControlDisabled]}
        onPress={onReplay}
        disabled={audioPlaying}
      >
        <Text style={styles.audioControlIcon}>{"\u{1F501}"}</Text>
        <Text style={styles.audioControlLabel}>Replay</Text>
      </Pressable>
      <Pressable
        style={[styles.audioControlButton, audioPlaying && styles.audioControlDisabled]}
        onPress={onReplaySlow}
        disabled={audioPlaying}
      >
        <Text style={styles.audioControlIcon}>{"\u{1F422}"}</Text>
        <Text style={styles.audioControlLabel}>Slow</Text>
      </Pressable>
    </View>
  );
}

function SentenceListeningCard({
  item,
  cardState,
  missedIndices,
  confusedIndices,
  onToggleMissed,
  audioPlaying,
  onReplay,
  onReplaySlow,
  overridden,
  onToggleTashkeel,
}: {
  item: SentenceReviewItem;
  cardState: ListeningCardState;
  missedIndices: Set<number>;
  confusedIndices: Set<number>;
  onToggleMissed: (index: number) => void;
  audioPlaying: boolean;
  onReplay: () => void;
  onReplaySlow: () => void;
  overridden: boolean;
  onToggleTashkeel: () => void;
}) {
  const showAnswer = cardState === "answer";
  const breaks = passageWordBreaks(item);
  const englishLines = passageLines(item, "english_translation");
  const translitLines = passageLines(item, "transliteration");

  if (cardState === "audio") {
    return (
      <View style={styles.listeningAudioState}>
        <Text style={styles.listeningIcon}>
          {audioPlaying ? "\u{1F50A}" : "\u{1F442}"}
        </Text>
        <Text style={styles.listeningHint}>
          {audioPlaying ? "Listening..." : "Audio finished \u2014 tap to reveal"}
        </Text>
        <AudioControls audioPlaying={audioPlaying} onReplay={onReplay} onReplaySlow={onReplaySlow} />
      </View>
    );
  }
  const currentFont = arabicFontForSentence(item.sentence_id);
  const pairedReveal = showAnswer && isPassageCard(item) && (item.passage_sentences?.length ?? 0) > 1;

  return (
    <>
      {!pairedReveal && <Text style={[styles.sentenceArabic, { fontFamily: currentFont.font }]}>
        {item.words.map((word, i) => {
          const isMissed = missedIndices.has(i);
          const isConfused = confusedIndices.has(i);
          const wordStyle = isMissed
            ? styles.missedWord
            : isConfused
              ? styles.confusedWord
              : undefined;
          const showDiacritics = showAnswer
            ? !overridden
            : (overridden || word.show_tashkeel !== false);
          return (
            <Text key={`t-${i}`}>
              {i > 0 ? (breaks.before.has(i) ? "\n" : " ") : null}
              <Text
                onPress={() => onToggleMissed(i)}
                style={wordStyle}
              >
                {showDiacritics ? word.surface_form : stripDiacritics(word.surface_form)}
              </Text>
              {breaks.after.has(i) ? "\n" : null}
            </Text>
          );
        })}
      </Text>}

      <View style={styles.cardToggles}>
        <Pressable
          onPress={onToggleTashkeel}
          style={styles.toggleDot}
          hitSlop={12}
        >
          <View style={[styles.toggleDotInner, { opacity: overridden ? 1.0 : 0.3 }]} />
        </Pressable>
      </View>

      <AudioControls audioPlaying={audioPlaying} onReplay={onReplay} onReplaySlow={onReplaySlow} />

      {showAnswer && (
        <View style={styles.answerSection}>
          <View style={styles.divider} />
          {pairedReveal ? (
            <PassagePairedReveal
              item={item}
              missedIndices={missedIndices}
              confusedIndices={confusedIndices}
              onWordTap={(index) => onToggleMissed(index)}
              showDiacritics={!overridden}
              arabicFont={currentFont.font}
            />
          ) : englishLines.map((line, i) => (
              <Text key={`en-${i}`} style={styles.sentenceEnglish}>
                {line}
              </Text>
            ))}
          {!pairedReveal && <View style={styles.translitSlot}>
            {translitLines.length > 0 ? (
              <Text style={styles.sentenceTranslit}>
                {translitLines.join("\n")}
              </Text>
            ) : (
              <Text style={styles.translitPlaceholder}>.</Text>
            )}
          </View>}
        </View>
      )}

      {cardState === "arabic" && (
        <Text style={styles.tapHintListening}>
          Tap words you didn't catch, then tap below to reveal answer
        </Text>
      )}
    </>
  );
}

// --- Listening Actions ---

function ListeningActions({
  cardState,
  hasMarked,
  onAdvance,
  onSubmit,
  submitting,
}: {
  cardState: ListeningCardState;
  hasMarked: boolean;
  onAdvance: () => void;
  onSubmit: (signal: ComprehensionSignal) => Promise<void>;
  submitting: boolean;
}) {
  if (cardState === "audio") {
    return (
      <View style={styles.actionRow}>
        <Pressable
          style={[styles.actionButton, styles.noIdeaButton, submitting && styles.actionButtonDisabled]}
          onPress={() => void onSubmit("no_idea")}
          disabled={submitting}
        >
          <Text style={styles.noIdeaButtonText}>No idea</Text>
        </Pressable>
        <View style={styles.actionButtonSpacer} />
        <Pressable
          style={[styles.actionButton, styles.showButton, submitting && styles.actionButtonDisabled]}
          onPress={onAdvance}
          disabled={submitting}
        >
          <Text style={styles.showButtonText}>Reveal Arabic</Text>
        </Pressable>
      </View>
    );
  }

  if (cardState === "arabic") {
    return (
      <View style={styles.actionRow}>
        <Pressable
          style={[styles.actionButton, styles.noIdeaButton, submitting && styles.actionButtonDisabled]}
          onPress={() => void onSubmit("no_idea")}
          disabled={submitting}
        >
          <Text style={styles.noIdeaButtonText}>No idea</Text>
        </Pressable>
        <Pressable
          style={[
            styles.actionButton,
            hasMarked ? styles.continueButton : styles.gotItButton,
            submitting && styles.actionButtonDisabled,
          ]}
          onPress={() => void onSubmit(hasMarked ? "partial" : "understood")}
          disabled={submitting}
        >
          <Text style={styles.actionButtonText}>
            {hasMarked ? "Continue" : "Know All"}
          </Text>
        </Pressable>
        <Pressable
          style={[styles.actionButton, styles.showButton, submitting && styles.actionButtonDisabled]}
          onPress={onAdvance}
          disabled={submitting}
        >
          <Text style={styles.showButtonText}>Show Translation</Text>
        </Pressable>
      </View>
    );
  }

  return (
    <View style={styles.actionRow}>
      <Pressable
        style={[styles.actionButton, styles.noIdeaButton, submitting && styles.actionButtonDisabled]}
        onPress={() => void onSubmit("no_idea")}
        disabled={submitting}
      >
        <Text style={styles.noIdeaButtonText}>No idea</Text>
      </Pressable>
      <Pressable
        style={[
          styles.actionButton,
          hasMarked ? styles.continueButton : styles.gotItButton,
          submitting && styles.actionButtonDisabled,
        ]}
        onPress={() => void onSubmit(hasMarked ? "partial" : "understood")}
        disabled={submitting}
      >
        <Text style={styles.actionButtonText}>
          {hasMarked ? "Continue" : "Know All"}
        </Text>
      </Pressable>
      <View style={styles.actionButtonSpacer} />
    </View>
  );
}

// --- Reading Actions ---

function ReadingActions({
  cardState,
  hasMarked,
  onAdvance,
  onSubmit,
  submitting,
}: {
  cardState: ReadingCardState;
  hasSentence?: boolean;
  hasMarked: boolean;
  onAdvance: () => void;
  onSubmit: (signal: ComprehensionSignal) => Promise<void>;
  submitting: boolean;
}) {
  if (cardState === "front") {
    return (
      <View style={styles.actionRow}>
        <Pressable
          style={[styles.actionButton, styles.noIdeaButton, submitting && styles.actionButtonDisabled]}
          onPress={() => void onSubmit("no_idea")}
          disabled={submitting}
        >
          <Text style={styles.noIdeaButtonText}>No idea</Text>
        </Pressable>
        <Pressable
          style={[
            styles.actionButton,
            hasMarked ? styles.continueButton : styles.gotItButton,
            submitting && styles.actionButtonDisabled,
          ]}
          onPress={() => void onSubmit(hasMarked ? "partial" : "understood")}
          disabled={submitting}
        >
          <Text style={styles.actionButtonText}>
            {hasMarked ? "Continue" : "Know All"}
          </Text>
        </Pressable>
        <Pressable
          style={[styles.actionButton, styles.showButton, submitting && styles.actionButtonDisabled]}
          onPress={onAdvance}
          disabled={submitting}
        >
          <Text style={styles.showButtonText}>Show Translation</Text>
        </Pressable>
      </View>
    );
  }

  return (
    <View style={styles.actionRow}>
      <Pressable
        style={[styles.actionButton, styles.noIdeaButton, submitting && styles.actionButtonDisabled]}
        onPress={() => void onSubmit("no_idea")}
        disabled={submitting}
      >
        <Text style={styles.noIdeaButtonText}>No idea</Text>
      </Pressable>
      <Pressable
        style={[
          styles.actionButton,
          hasMarked ? styles.continueButton : styles.gotItButton,
          submitting && styles.actionButtonDisabled,
        ]}
        onPress={() => void onSubmit(hasMarked ? "partial" : "understood")}
        disabled={submitting}
      >
        <Text style={styles.actionButtonText}>
          {hasMarked ? "Continue" : "Know All"}
        </Text>
      </Pressable>
    </View>
  );
}

// --- Progress Bar ---

function ProgressBar({
  current,
  total,
  mode,
  actionMenu,
  onWrapUp,
  onBack,
}: {
  current: number;
  total: number;
  mode: ReviewMode;
  actionMenu?: React.ReactNode;
  onWrapUp?: (() => void) | null;
  onBack?: (() => void) | null;
}) {
  const pct = (current / total) * 100;
  const barColor = mode === "listening" ? colors.listening : colors.accent;
  return (
    <View style={styles.progressContainer}>
      <View style={styles.progressHeader}>
        {onBack ? (
          <Pressable onPress={onBack} hitSlop={12} style={styles.backButton}>
            <Ionicons name="chevron-back" size={20} color={colors.textSecondary} />
          </Pressable>
        ) : (
          <View style={styles.backButtonPlaceholder} />
        )}
        <View style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
          <Text style={styles.progressText}>
            Card {current} of {total}
          </Text>
        </View>
        {onWrapUp ? (
          <Pressable onPress={onWrapUp} hitSlop={8} style={styles.wrapUpButton}>
            <Text style={styles.wrapUpButtonText}>Wrap Up</Text>
          </Pressable>
        ) : (
          <View style={styles.backButtonPlaceholder} />
        )}
      </View>
      <View style={styles.progressTrack}>
        <View
          style={[
            styles.progressFill,
            { width: `${pct}%`, backgroundColor: barColor },
          ]}
        />
      </View>
      {actionMenu && (
        <View style={styles.actionMenuRow}>
          {actionMenu}
        </View>
      )}
    </View>
  );
}

// --- Inline Intro Card ---


// --- Sparkle Effect ---

function SparkleEffect({ count = 8 }: { count?: number }) {
  const anims = useRef(
    Array.from({ length: count }, () => ({
      opacity: new Animated.Value(0),
      translateY: new Animated.Value(0),
      scale: new Animated.Value(0.5),
    }))
  ).current;

  useEffect(() => {
    const animations = anims.map((a, i) =>
      Animated.sequence([
        Animated.delay(i * 80),
        Animated.parallel([
          Animated.timing(a.opacity, { toValue: 1, duration: 300, useNativeDriver: true }),
          Animated.timing(a.scale, { toValue: 1.3, duration: 300, useNativeDriver: true }),
          Animated.timing(a.translateY, { toValue: -(20 + Math.random() * 30), duration: 600, useNativeDriver: true }),
        ]),
        Animated.parallel([
          Animated.timing(a.opacity, { toValue: 0, duration: 400, useNativeDriver: true }),
          Animated.timing(a.scale, { toValue: 0.6, duration: 400, useNativeDriver: true }),
        ]),
      ])
    );
    Animated.parallel(animations).start();
  }, []);

  const sparkleChars = ["\u2728", "\u2B50", "\u2728", "\u2B50"];

  return (
    <View style={styles.sparkleContainer}>
      {anims.map((a, i) => {
        const angle = (i / count) * 2 * Math.PI;
        const radius = 35 + (i % 3) * 10;
        const left = 50 + Math.cos(angle) * radius;
        const top = 50 + Math.sin(angle) * radius;
        return (
          <Animated.Text
            key={i}
            style={{
              position: "absolute",
              left,
              top,
              fontSize: 12 + (i % 3) * 4,
              opacity: a.opacity,
              transform: [{ translateY: a.translateY }, { scale: a.scale }],
            }}
          >
            {sparkleChars[i % sparkleChars.length]}
          </Animated.Text>
        );
      })}
    </View>
  );
}

// --- Motivational Message ---

function getMotivationalMessage(
  accuracy: number,
  streak: number,
  wordsToNext: number | null,
): string {
  let msg: string;
  if (accuracy === 100) {
    msg = "Flawless recall. Every word clicked.";
  } else if (accuracy >= 90) {
    msg = "Sharp recall today.";
  } else if (accuracy >= 70) {
    msg = "Strong session. A few misses are part of learning.";
  } else if (accuracy >= 50) {
    msg = "Good work. Seeing unfamiliar words is completely normal.";
  } else {
    msg = "Normal stretch zone. Repetition will make these words easier.";
  }

  if (streak >= 7) {
    msg += ` ${streak} days in a row!`;
  }

  if (wordsToNext !== null && wordsToNext <= 15) {
    msg += ` Only ${wordsToNext} words to the next level.`;
  }

  return msg;
}

// --- Session Complete ---

function SessionGoalRow({
  label,
  done,
  target,
  pct,
  color,
  detail,
}: {
  label: string;
  done: number;
  target: number;
  pct: number;
  color: string;
  detail: string;
}) {
  const width = `${Math.min(100, Math.max(0, pct))}%` as `${number}%`;
  return (
    <View style={styles.sessionGoalRow}>
      <View style={styles.sessionGoalTop}>
        <Text style={styles.sessionGoalLabel}>{label}</Text>
        <Text style={styles.sessionGoalValue}>
          {done}/{Math.max(target, done)} · {detail}
        </Text>
      </View>
      <View style={styles.sessionGoalTrack}>
        <View style={[styles.sessionGoalFill, { width, backgroundColor: color }]} />
      </View>
    </View>
  );
}

const TODAY_CARD_MIN_BATCH = 5;

function TodayProgressCard({
  data,
  onContinue,
}: {
  data: TodayProgress | null;
  onContinue: () => void;
}) {
  const insets = useSafeAreaInsets();
  const pct = data && data.words_reviewed > 0
    ? `${Math.round((data.words_correct / data.words_reviewed) * 100)}%`
    : "–";
  const tiles: [string, string][] = [
    [data ? String(data.cards) : "–", "cards"],
    [data ? String(data.due_words ?? 0) : "–", "due words"],
    [pct, "words correct"],
    [data ? String(data.new_words) : "–", "new words"],
    [data ? String(data.moved_up) : "–", "moved up"],
    [data ? String(data.graduated) : "–", "graduated"],
    [data ? data.known.toLocaleString() : "–", "known"],
  ];
  return (
    <ScrollView contentContainerStyle={[styles.dayCard, { paddingTop: Math.max(insets.top, 12) + 24 }]}>
      <Text style={styles.summaryTitle}>Today</Text>
      <SprintStrip />
      <View style={styles.dayGrid}>
        {tiles.map(([value, label]) => (
          <View key={label} style={styles.dayTile}>
            <Text style={styles.dayValue}>{value}</Text>
            <Text style={styles.dayLabel}>{label}</Text>
          </View>
        ))}
      </View>
      <Pressable style={styles.nextSessionHeroButton} onPress={onContinue} testID="today-continue">
        <Text style={styles.nextSessionHeroTitle}>Continue</Text>
      </Pressable>
    </ScrollView>
  );
}

function SessionComplete({
  results,
  mode,
  autoIntroduced,
  introducedLemmaIds,
  wordOutcomes,
  sessionId,
  onNewSession,
}: {
  results: SessionResults;
  mode: ReviewMode;
  autoIntroduced: IntroCandidate[];
  introducedLemmaIds: Set<number>;
  wordOutcomes: Map<number, WordOutcome>;
  sessionId: string;
  onNewSession: () => void;
}) {
  const insets = useSafeAreaInsets();
  const [data, setData] = useState<SessionEndData | null>(null);
  const [dataReady, setDataReady] = useState(false);
  const fadeAnim = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    // Once the complete screen is shown, any unreviewed tail of this generated
    // session is intentionally abandoned. Keeping it cached makes the next
    // "new" session resume old cards under the old session_id.
    if (sessionId) {
      dropCachedSession(mode, sessionId).catch(() => {});
    }
    flushQueue().catch(() => {});
    const prefetchTimer = setTimeout(() => {
      prefetchSessions(mode, true).catch(() => {});
    }, 3000);
    return () => clearTimeout(prefetchTimer);
  }, []);

  // Fetch session-end data when sessionId becomes available. Empty sessionId
  // at mount happened in production 2026-05-14 — sentenceSession was
  // transiently null while results.total caught up to totalCards, so the
  // empty-deps effect above ran with sessionId="" and the fetch was skipped
  // permanently. Refire whenever sessionId changes so a late-arriving id
  // still loads stats.
  useEffect(() => {
    if (!sessionId) {
      if (!dataReady) setDataReady(true);
      return;
    }
    let cancelled = false;
    (async () => {
      const d = await getSessionEnd(sessionId).catch(() => null);
      if (cancelled) return;
      if (d) setData(d);
      setDataReady(true);
      Animated.timing(fadeAnim, {
        toValue: 1,
        duration: 400,
        useNativeDriver: true,
      }).start();
    })();
    return () => {
      cancelled = true;
    };
  }, [sessionId]);

  // Derive journey categories
  const graduated = data?.word_journeys.filter(w => w.graduated) ?? [];
  const boxAdvanced = data?.word_journeys.filter(w =>
    !w.graduated && w.old_box != null && w.new_box != null && w.new_box > w.old_box
  ) ?? [];
  const boxSlipped = data?.word_journeys.filter(w =>
    w.old_box != null && w.new_box != null && w.new_box < w.old_box
  ) ?? [];

  // Box advancement breakdown
  const boxBreakdown: Record<string, number> = {};
  for (const w of boxAdvanced) {
    const key = `${w.old_box}\u2192${w.new_box}`;
    boxBreakdown[key] = (boxBreakdown[key] || 0) + 1;
  }
  const boxBreakdownStr = Object.entries(boxBreakdown)
    .map(([k, v]) => `Box ${k}: ${v}`)
    .join(" \u00B7 ");

  // Speed comparison
  const thisSessionMs = data?.avg_response_ms;
  const overallAvgMs = data?.historical_avg_response_ms;
  const speedPctDiff = (thisSessionMs && overallAvgMs && overallAvgMs > 0)
    ? Math.round(((overallAvgMs - thisSessionMs) / overallAvgMs) * 100)
    : null;
  const formatTime = (ms: number) => {
    const s = Math.round(ms / 1000);
    return s >= 60 ? `${Math.floor(s / 60)}m ${s % 60}s` : `${s}s`;
  };

  // Root coverage
  const topRoots = data?.top_partial_roots ?? [];

  // Title based on what happened
  const sentenceCount = data?.sentence_count ?? results.total;
  const reviewCardCount = data?.review_card_count ?? results.total;
  const passageCardCount = data?.passage_card_count ?? 0;
  const wordReviewCount = data?.word_review_count ?? 0;
  const redPct = wordReviewCount > 0
    ? Math.round(((data?.word_red_count ?? 0) / wordReviewCount) * 100)
    : 0;
  const yellowPct = wordReviewCount > 0
    ? Math.round(((data?.word_yellow_count ?? 0) / wordReviewCount) * 100)
    : 0;
  const title = graduated.length > 0
    ? `${graduated.length} ${graduated.length === 1 ? "word" : "words"} graduated!`
    : boxAdvanced.length > 0
      ? "Words moving forward"
      : "Session Complete";

  const MAX_PILLS = 8;

  return (
    <ScrollView
      style={styles.sessionCompleteScroll}
      contentContainerStyle={[styles.sessionCompleteContent, { paddingTop: Math.max(insets.top, 12) + 24 }]}
      showsVerticalScrollIndicator={false}
    >
      {/* Title area */}
      <SprintStrip />
      <Text style={styles.summaryTitle}>{title}</Text>
      <Text style={styles.summarySubtitle}>
        {reviewCardCount} cards · {sentenceCount} child sentences
        {passageCardCount > 0 ? ` · ${passageCardCount} ${passageCardCount === 1 ? "story" : "stories"}` : ""}
      </Text>

      {dataReady && data && wordReviewCount > 0 && (
        <Animated.View style={[styles.summaryGrid, { opacity: fadeAnim }]}>
          <View style={styles.summaryItem}>
            <Text style={styles.summaryValue}>{data.arabic_word_count}</Text>
            <Text style={styles.summaryLabel}>Arabic words</Text>
          </View>
          <View style={styles.summaryItem}>
            <Text style={[styles.summaryValue, { color: colors.missed }]}>{redPct}%</Text>
            <Text style={styles.summaryLabel}>red words</Text>
          </View>
          <View style={styles.summaryItem}>
            <Text style={[styles.summaryValue, { color: colors.confused }]}>{yellowPct}%</Text>
            <Text style={styles.summaryLabel}>yellow words</Text>
          </View>
        </Animated.View>
      )}
      {dataReady && data && wordReviewCount > 0 && (
        <Text style={styles.wordReviewDetail}>{wordReviewCount} reviewed-lemma judgments</Text>
      )}

      {/* Hero button */}
      <Pressable style={styles.nextSessionHeroButton} onPress={onNewSession}>
        <Text style={styles.nextSessionHeroTitle}>Next Session</Text>
      </Pressable>

      {dataReady && data?.daily_goal && (
        <Animated.View style={[styles.sectionCard, { opacity: fadeAnim }]}>
          <View style={styles.sessionGoalHeader}>
            <Text style={styles.sectionTitle}>DAILY TARGET</Text>
            <Text style={[
              styles.sessionGoalPct,
              { color: data.daily_goal.is_complete ? colors.gotIt : colors.accent },
            ]}>
              {Math.round(data.daily_goal.overall_pct)}%
            </Text>
          </View>
          <SessionGoalRow
            label="New words"
            done={data.daily_goal.introduced_today}
            target={data.daily_goal.new_words_target}
            pct={data.daily_goal.new_words_pct}
            color={colors.noIdea}
            detail={
              data.daily_goal.introduced_remaining > 0
                ? `${data.daily_goal.introduced_remaining} left`
                : "target hit"
            }
          />
          <SessionGoalRow
            label="Main review"
            done={data.daily_goal.main_maintenance_done}
            target={data.daily_goal.main_maintenance_target}
            pct={Math.min(100, (data.daily_goal.main_maintenance_done / Math.max(data.daily_goal.main_maintenance_target, 1)) * 100)}
            color={colors.gotIt}
            detail={
              data.daily_goal.main_maintenance_remaining > 0
                ? `${data.daily_goal.main_maintenance_remaining} left`
                : "clear"
            }
          />
          {data.daily_goal.slow_lane_budget > 0 && (
            <SessionGoalRow
              label="Rare words"
              done={data.daily_goal.slow_lane_done}
              target={data.daily_goal.slow_lane_budget}
              pct={Math.min(100, (data.daily_goal.slow_lane_done / Math.max(data.daily_goal.slow_lane_budget, 1)) * 100)}
              color={colors.textSecondary}
              detail={
                data.daily_goal.slow_lane_remaining > 0
                  ? `${data.daily_goal.slow_lane_remaining} left`
                  : "sample done"
              }
            />
          )}
        </Animated.View>
      )}

      {/* Journey timeline */}
      {dataReady && data && (graduated.length > 0 || boxAdvanced.length > 0 || boxSlipped.length > 0 || data.word_review_count > 0) && (
        <Animated.View style={[styles.journeyTimeline, { opacity: fadeAnim }]}>
          {graduated.length > 0 && (
            <View style={styles.journeyNode}>
              <View style={[styles.journeyDot, { backgroundColor: colors.gotIt }]} />
              <View style={styles.journeyContent}>
                <Text style={[styles.journeyNodeTitle, { color: colors.gotIt }]}>
                  {graduated.length} {graduated.length === 1 ? "word" : "words"} graduated
                </Text>
                <Text style={styles.journeyNodeDetail}>Moved to long-term memory</Text>
                <View style={styles.wordOutcomePills}>
                  {graduated.slice(0, MAX_PILLS).map((w) => (
                    <View key={w.lemma_id} style={[styles.wordOutcomePill, { borderColor: colors.gotIt + "40" }]}>
                      <Text style={styles.wordOutcomePillAr}>{w.lemma_ar}</Text>
                      <Text style={styles.wordOutcomePillEn}>{w.gloss_en}</Text>
                    </View>
                  ))}
                  {graduated.length > MAX_PILLS && (
                    <View style={[styles.wordOutcomePill, { borderColor: colors.border }]}>
                      <Text style={[styles.wordOutcomePillEn, { color: colors.textSecondary }]}>+{graduated.length - MAX_PILLS}</Text>
                    </View>
                  )}
                </View>
              </View>
            </View>
          )}
          {boxAdvanced.length > 0 && (
            <View style={styles.journeyNode}>
              <View style={[styles.journeyDot, { backgroundColor: colors.noIdea }]} />
              <View style={styles.journeyContent}>
                <Text style={[styles.journeyNodeTitle, { color: colors.noIdea }]}>
                  {boxAdvanced.length} {boxAdvanced.length === 1 ? "word" : "words"} advanced
                </Text>
                {boxBreakdownStr ? <Text style={styles.journeyNodeDetail}>{boxBreakdownStr}</Text> : null}
                <View style={styles.wordOutcomePills}>
                  {boxAdvanced.slice(0, MAX_PILLS).map((w) => (
                    <View key={w.lemma_id} style={[styles.wordOutcomePill, { borderColor: colors.noIdea + "40" }]}>
                      <Text style={styles.wordOutcomePillAr}>{w.lemma_ar}</Text>
                      <Text style={styles.wordOutcomePillEn}>{w.gloss_en}</Text>
                    </View>
                  ))}
                  {boxAdvanced.length > MAX_PILLS && (
                    <View style={[styles.wordOutcomePill, { borderColor: colors.border }]}>
                      <Text style={[styles.wordOutcomePillEn, { color: colors.textSecondary }]}>+{boxAdvanced.length - MAX_PILLS}</Text>
                    </View>
                  )}
                </View>
              </View>
            </View>
          )}
          {boxSlipped.length > 0 && (
            <View style={styles.journeyNode}>
              <View style={[styles.journeyDot, { backgroundColor: colors.missed }]} />
              <View style={styles.journeyContent}>
                <Text style={[styles.journeyNodeTitle, { color: colors.missed }]}>
                  {boxSlipped.length} {boxSlipped.length === 1 ? "word needs" : "words need"} more practice
                </Text>
                <View style={styles.wordOutcomePills}>
                  {boxSlipped.slice(0, MAX_PILLS).map((w) => (
                    <View key={w.lemma_id} style={[styles.wordOutcomePill, { borderColor: colors.missed + "40" }]}>
                      <Text style={styles.wordOutcomePillAr}>{w.lemma_ar}</Text>
                      <Text style={styles.wordOutcomePillEn}>{w.gloss_en}</Text>
                    </View>
                  ))}
                </View>
              </View>
            </View>
          )}
          {data.word_review_count > 0 && (
            <View style={styles.journeyNode}>
              <View style={[styles.journeyDot, { backgroundColor: colors.accent }]} />
              <View style={styles.journeyContent}>
                <Text style={[styles.journeyNodeTitle, { color: colors.accent }]}>Word outcomes</Text>
                <Text style={styles.journeyNodeDetail}>
                  {data.word_green_count} green · {data.word_yellow_count} yellow · {data.word_red_count} red
                </Text>
              </View>
            </View>
          )}
        </Animated.View>
      )}

      {/* Pipeline bar with deltas */}
      {dataReady && data && (data.pipeline_box_1 + data.pipeline_box_2 + data.pipeline_box_3 > 0) && (
        <Animated.View style={[styles.sectionCard, { opacity: fadeAnim }]}>
          <Text style={styles.sectionTitle}>WORD PIPELINE</Text>
          <View style={styles.pipelineBar}>
            <View style={{ flex: data.pipeline_box_1 || 1, backgroundColor: colors.missed, borderRadius: 4 }} />
            <View style={{ flex: data.pipeline_box_2 || 1, backgroundColor: colors.noIdea, borderRadius: 4 }} />
            <View style={{ flex: data.pipeline_box_3 || 1, backgroundColor: colors.gotIt, borderRadius: 4 }} />
            <View style={{ flex: data.known_count || 1, backgroundColor: "#2dd4bf", borderRadius: 4 }} />
          </View>
          <View style={styles.pipelineLegend}>
            <View style={styles.pipelineLegendItem}>
              <View style={[styles.pipelineDot, { backgroundColor: colors.missed }]} />
              <Text style={styles.pipelineLegendNum}>{data.pipeline_box_1}</Text>
              <Text style={styles.pipelineLegendLabel}> new</Text>
            </View>
            <View style={styles.pipelineLegendItem}>
              <View style={[styles.pipelineDot, { backgroundColor: colors.noIdea }]} />
              <Text style={styles.pipelineLegendNum}>{data.pipeline_box_2}</Text>
            </View>
            <View style={styles.pipelineLegendItem}>
              <View style={[styles.pipelineDot, { backgroundColor: colors.gotIt }]} />
              <Text style={styles.pipelineLegendNum}>{data.pipeline_box_3}</Text>
            </View>
            <View style={styles.pipelineLegendItem}>
              <View style={[styles.pipelineDot, { backgroundColor: "#2dd4bf" }]} />
              <Text style={styles.pipelineLegendNum}>{data.known_count}</Text>
              <Text style={styles.pipelineLegendLabel}> known</Text>
            </View>
          </View>
          {(graduated.length > 0 || boxAdvanced.length > 0 || boxSlipped.length > 0) && (
            <Text style={styles.pipelineDelta}>
              Session:{" "}
              {graduated.length > 0 && <Text style={{ color: colors.gotIt, fontWeight: "600" }}>+{graduated.length} known</Text>}
              {graduated.length > 0 && boxAdvanced.length > 0 && " \u00B7 "}
              {boxAdvanced.length > 0 && <Text style={{ color: colors.noIdea, fontWeight: "600" }}>+{boxAdvanced.length} advanced</Text>}
              {(graduated.length > 0 || boxAdvanced.length > 0) && boxSlipped.length > 0 && " \u00B7 "}
              {boxSlipped.length > 0 && <Text style={{ color: colors.missed, fontWeight: "600" }}>{"\u2212"}{boxSlipped.length} slipped</Text>}
            </Text>
          )}
        </Animated.View>
      )}

      {/* Speed comparison */}
      {dataReady && thisSessionMs != null && thisSessionMs < 300_000 && (
        <Animated.View style={[styles.sectionCard, { opacity: fadeAnim }]}>
          <Text style={styles.sectionTitle}>RESPONSE SPEED</Text>
          <View style={styles.speedRow}>
            <Text style={styles.speedLabel}>This session</Text>
            <Text style={styles.speedValue}>{formatTime(thisSessionMs)} avg</Text>
          </View>
          {overallAvgMs != null && (
            <View style={styles.speedRow}>
              <Text style={styles.speedLabel}>Your average</Text>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
                <Text style={styles.speedValue}>{formatTime(overallAvgMs)} avg</Text>
                {speedPctDiff != null && speedPctDiff !== 0 && (
                  <View style={[styles.speedBadge, {
                    backgroundColor: speedPctDiff > 0 ? colors.gotIt + "20" : colors.missed + "20",
                  }]}>
                    <Text style={{ fontSize: 11, fontWeight: "600", color: speedPctDiff > 0 ? colors.gotIt : colors.missed }}>
                      {speedPctDiff > 0 ? `${speedPctDiff}% faster` : `${Math.abs(speedPctDiff)}% slower`}
                    </Text>
                  </View>
                )}
              </View>
            </View>
          )}
        </Animated.View>
      )}

      {/* Today stats */}
      {dataReady && data && (
        <Animated.View style={[styles.todayRow, { opacity: fadeAnim }]}>
          <View style={{ width: "100%", paddingHorizontal: 16, marginBottom: 8 }}>
            {(data.fsrs_reviewed_today || 0) > 0 && (
              <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
                <Text style={[styles.todayProgressText, { color: colors.gotIt }]}>
                  {data.fsrs_reviewed_today} reviewed today
                </Text>
                {data.retention_7d_pct != null && (
                  <Text style={[styles.todayProgressText, { color: data.retention_7d_pct >= 90 ? colors.gotIt : data.retention_7d_pct >= 85 ? colors.accent : colors.missed }]}>
                    {data.retention_7d_pct}% retention
                  </Text>
                )}
              </View>
            )}
          </View>
          <View style={{ flexDirection: "row", justifyContent: "space-around", width: "100%" }}>
            <View style={styles.todayStat}>
              <Text style={[styles.todayNum, { color: "#2dd4bf" }]}>{data.sentence_count ?? results.total}</Text>
              <Text style={styles.todayLabel}>SENTENCES</Text>
            </View>
            {data.graduated_today_count > 0 && (
              <View style={styles.todayStat}>
                <Text style={[styles.todayNum, { color: colors.gotIt }]}>{data.graduated_today_count}</Text>
                <Text style={styles.todayLabel}>GRADUATED</Text>
              </View>
            )}
          </View>
        </Animated.View>
      )}

      {/* Root coverage */}
      {dataReady && topRoots.length > 0 && (
        <Animated.View style={[styles.sectionCard, { opacity: fadeAnim }]}>
          <Text style={styles.sectionTitle}>ROOT FAMILIES — CLOSEST TO COMPLETE</Text>
          {topRoots.slice(0, 3).map((root) => (
            <View key={root.root} style={styles.rootNugget}>
              <Text style={styles.rootAr}>{root.root}</Text>
              <View style={styles.rootInfo}>
                <Text style={styles.rootMeaning} numberOfLines={1}>{root.root_meaning}</Text>
                <View style={styles.rootBar}>
                  <View style={[styles.rootBarFill, { width: `${(root.known / root.total) * 100}%` }]} />
                </View>
              </View>
              <Text style={styles.rootFrac}>{root.known}/{root.total}</Text>
            </View>
          ))}
        </Animated.View>
      )}

      {/* Today's graduated words */}
      {dataReady && data?.graduated_today && data.graduated_today.length > 0 && (
        <Animated.View style={[styles.autoIntroSection, { opacity: fadeAnim }]}>
          <GraduatedWordsTable words={data.graduated_today} />
        </Animated.View>
      )}

      {/* Today's introduced words */}
      {dataReady && data?.introduced_words_today && data.introduced_words_today.length > 0 && (
        <Animated.View style={[styles.autoIntroSection, { opacity: fadeAnim }]}>
          <IntroducedWordsTable words={data.introduced_words_today} />
        </Animated.View>
      )}

      <Pressable style={styles.sessionCompleteFooterButton} onPress={onNewSession}>
        <Text style={styles.sessionCompleteFooterButtonText}>Next Session</Text>
      </Pressable>
    </ScrollView>
  );
}

// --- Empty State with Progress ---

function EmptyState({
  online,
  mode,
  onRefresh,
}: {
  online: boolean;
  mode: ReviewMode;
  onRefresh: () => void;
}) {
  const [analytics, setAnalytics] = useState<Analytics | null>(null);

  useEffect(() => {
    if (online) {
      getAnalytics().then(setAnalytics).catch(() => {});
    }
  }, [online]);

  return (
    <View style={styles.centeredContainer}>
      <Text style={styles.emptyText}>
        {!online
          ? "No sessions available offline"
          : mode === "listening"
            ? "No sentences ready for listening practice"
            : "No cards ready for review"}
      </Text>

      {analytics && analytics.cefr.known_words > 0 && (
        <View style={styles.emptyProgressCard}>
          <Text style={styles.emptyProgressLevel}>
            {analytics.cefr.sublevel}
          </Text>
          <Text style={styles.emptyProgressDetail}>
            {analytics.cefr.known_words} words known
          </Text>
          {analytics.pace.current_streak >= 2 && (
            <Text style={styles.emptyProgressDetail}>
              {analytics.pace.current_streak}d streak
            </Text>
          )}
        </View>
      )}

      <Pressable style={styles.startButton} onPress={onRefresh}>
        <Text style={styles.startButtonText}>Refresh</Text>
      </Pressable>
    </View>
  );
}

// --- Grammar Lesson Card ---

function GrammarLessonCard({
  lesson,
  current,
  total,
  onDismiss,
}: {
  lesson: GrammarLesson;
  current: number;
  total: number;
  onDismiss: () => void;
}) {
  return (
    <ScrollView
      contentContainerStyle={styles.grammarLessonContainer}
      showsVerticalScrollIndicator={false}
    >
      {lesson.is_refresher && (
        <Text style={styles.grammarRefresherBadge}>Refresher</Text>
      )}

      {total > 1 && (
        <Text style={styles.grammarLessonProgress}>
          {current} / {total}
        </Text>
      )}

      <Text style={styles.grammarLessonTitle}>{lesson.label_en}</Text>
      {lesson.label_ar && (
        <Text style={styles.grammarLessonTitleAr}>{lesson.label_ar}</Text>
      )}

      <Text style={styles.grammarLessonCategory}>{lesson.category}</Text>

      <View style={styles.grammarLessonBody}>
        <Text style={styles.grammarLessonExplanation}>
          {lesson.explanation}
        </Text>

        {lesson.examples.length > 0 && (
          <View style={styles.grammarExamples}>
            {lesson.examples.map((ex, i) => (
              <View key={i} style={styles.grammarExampleRow}>
                <Text style={styles.grammarExampleAr}>{ex.ar}</Text>
                <Text style={styles.grammarExampleEn}>{ex.en}</Text>
              </View>
            ))}
          </View>
        )}

        {lesson.tip && (
          <View style={styles.grammarTipBox}>
            <Text style={styles.grammarTipText}>{lesson.tip}</Text>
          </View>
        )}

        {lesson.is_refresher && lesson.times_confused > 0 && (
          <Text style={styles.grammarConfusionNote}>
            Confused {lesson.times_confused} of {lesson.times_seen} times
          </Text>
        )}
      </View>

      <Pressable style={styles.grammarGotItButton} onPress={onDismiss}>
        <Text style={styles.grammarGotItText}>Got it</Text>
      </Pressable>
    </ScrollView>
  );
}

// --- Styles ---

const styles = StyleSheet.create({
  timingControl: { width: 32, height: 32, alignItems: "center", justifyContent: "center" },
  container: {
    flex: 1,
    backgroundColor: colors.bg,
    paddingHorizontal: 20,
    paddingTop: 12,
    paddingBottom: 16,
  },
  centeredContainer: {
    flex: 1,
    backgroundColor: colors.bg,
    alignItems: "center",
    justifyContent: "center",
    padding: 20,
  },
  emptyTitle: {
    fontSize: 20,
    color: colors.text,
    textAlign: "center" as const,
    marginTop: 40,
  },
  emptySubtitle: {
    fontSize: 14,
    color: colors.textSecondary,
    textAlign: "center" as const,
    marginTop: 8,
  },
  sessionCompleteScroll: {
    flex: 1,
    backgroundColor: colors.bg,
  },
  sessionCompleteContent: {
    flexGrow: 1,
    backgroundColor: colors.bg,
    alignItems: "center",
    paddingHorizontal: 20,
    paddingBottom: 32,
  },
  listeningContainer: {
    backgroundColor: colors.listeningBg,
  },
  sentenceArea: {
    flexGrow: 1,
    justifyContent: "flex-start",
    alignItems: "center",
    paddingTop: 40,
    paddingBottom: 18,
    paddingHorizontal: 4,
    maxWidth: 500,
    alignSelf: "center",
    width: "100%",
  },
  readingArabicRevealed: arabicText(fonts.arabicSentence, 56),
  readingSentenceArea: { paddingTop: 4, paddingBottom: 8 },
  wordDock: {
    flexGrow: 0, flexShrink: 1, marginTop: 4,
    borderTopWidth: 1, borderTopColor: colors.border,
    backgroundColor: colors.bg,
  },
  wordDockInner: { flexShrink: 1, minHeight: 0 },
  wordDockContent: { paddingTop: 4, width: "100%", maxWidth: 500, alignSelf: "center" },
  lookupRow: {
    flexDirection: "row", alignItems: "flex-start", width: "100%", gap: 6,
  },
  lookupContent: { flex: 1, minWidth: 0 },
  restoreLookup: {
    minHeight: 44, flexDirection: "row", alignItems: "center",
    justifyContent: "center", gap: 6,
  },
  restoreLookupText: { color: colors.textSecondary, fontSize: 12 },
  bottomActions: {
    paddingTop: 8,
    paddingBottom: 4,
    width: "100%",
    maxWidth: 500,
    alignSelf: "center",
  },

  listeningAudioState: {
    alignItems: "center",
    paddingVertical: 40,
  },
  listeningIcon: {
    fontSize: 64,
    marginBottom: 16,
  },
  listeningHint: {
    color: colors.textSecondary,
    fontSize: 16,
    fontStyle: "italic",
  },
  audioControls: {
    flexDirection: "row",
    gap: 16,
    marginTop: 20,
  },
  audioControlButton: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    paddingVertical: 8,
    paddingHorizontal: 16,
    borderRadius: 20,
    backgroundColor: colors.surfaceLight,
  },
  audioControlDisabled: {
    opacity: 0.4,
  },
  audioControlIcon: {
    fontSize: 18,
  },
  audioControlLabel: {
    fontSize: 14,
    color: colors.textSecondary,
    fontWeight: "600",
  },

  sentenceArabic: {
    ...arabicText(fonts.arabicSentence, 72),
    color: colors.arabic,
    writingDirection: "rtl",
    textAlign: "center",
    includeFontPadding: true,
  },
  hearFirstHidden: { minHeight: 96, justifyContent: "center" },
  hearFirstActions: {
    ...StyleSheet.absoluteFillObject,
    flexDirection: "row",
    justifyContent: "center",
    alignItems: "center",
    gap: 16,
  },
  hearFirstButton: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    minHeight: 44,
    paddingHorizontal: 18,
    borderRadius: 22,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.border,
  },
  hearFirstButtonText: { color: colors.textSecondary, fontSize: 15 },
  cardToggles: {
    flexDirection: "row" as const,
    justifyContent: "flex-end" as const,
    width: "100%",
    marginTop: 10,
    marginBottom: 2,
  },
  toggleDot: {
    padding: 8,
  },
  toggleDotInner: {
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: colors.textSecondary,
    opacity: 0.2,
  },
  toggleDotActive: {
    opacity: 0.5,
  },
  missedWord: {
    color: colors.missed,
    textDecorationLine: "underline",
    textDecorationColor: colors.missed,
  },
  confusedWord: {
    color: colors.confused,
    textDecorationLine: "underline",
    textDecorationColor: colors.confused,
  },
  sentenceEnglish: {
    fontSize: 20,
    color: colors.text,
    fontWeight: "600",
    textAlign: "center",
  },
  sentenceTranslit: {
    fontSize: 16,
    color: colors.textSecondary,
    fontFamily: fontFamily.translit,
    marginTop: 6,
    textAlign: "center",
  },

  wordOnlyArabic: {
    ...arabicText(44, 68, fontFamily.arabicBold),
    color: colors.arabic,
    writingDirection: "rtl",
    textAlign: "center",
  },
  wordOnlyGloss: {
    fontSize: 22,
    color: colors.text,
    fontWeight: "600",
    textAlign: "center",
  },

  answerSection: {
    width: "100%",
    alignItems: "center",
  },
  answerSectionStable: {
    minHeight: 150,
    justifyContent: "flex-start",
  },
  passageRevealList: {
    width: "100%",
    gap: 12,
  },
  passageRevealBlock: {
    width: "100%",
    backgroundColor: colors.surfaceLight,
    borderRadius: 12,
    paddingHorizontal: 14,
    paddingVertical: 12,
  },
  passageRevealArabic: {
    ...arabicText(27, 48),
    color: colors.arabic,
    writingDirection: "rtl",
    textAlign: "right",
  },
  passageRevealEnglish: {
    color: colors.text,
    fontSize: 17,
    fontWeight: "600",
    lineHeight: 24,
    marginTop: 6,
  },
  passageRevealTranslit: {
    color: colors.textSecondary,
    fontFamily: fontFamily.translit,
    fontSize: 14,
    lineHeight: 20,
    marginTop: 4,
  },
  missedWordSummary: {
    width: "100%",
    marginTop: 12,
    gap: 6,
  },
  missedWordRow: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "rgba(231, 76, 60, 0.1)",
    borderLeftWidth: 3,
    borderLeftColor: colors.missed,
    borderRadius: 6,
    paddingVertical: 6,
    paddingHorizontal: 10,
    gap: 8,
  },
  confusedWordRow: {
    backgroundColor: "rgba(243, 156, 18, 0.1)",
    borderLeftColor: colors.confused,
  },
  missedWordAr: {
    fontSize: 18,
    color: colors.arabic,
    fontFamily: fontFamily.arabic,
    writingDirection: "rtl",
  },
  missedWordGloss: {
    fontSize: 14,
    color: colors.text,
    flex: 1,
  },
  missedWordTags: {
    fontSize: 12,
    color: colors.textSecondary,
    fontStyle: "italic",
  },
  answerSectionHidden: {
    opacity: 0,
  },
  divider: {
    height: 1,
    backgroundColor: colors.border,
    width: "80%",
    marginVertical: 14,
  },
  hiddenText: {
    color: "transparent",
  },
  showButton: {
    backgroundColor: colors.accent,
  },
  showButtonText: {
    color: "#fff",
    fontSize: 15,
    fontWeight: "600",
    textAlign: "center",
  },

  noIdeaButton: {
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.noIdea + "55",
  },
  noIdeaButtonText: {
    color: colors.noIdea,
    fontSize: 15,
    fontWeight: "600",
    textAlign: "center",
  },

  actionRow: {
    flexDirection: "row",
    gap: 10,
    width: "100%",
  },
  actionButton: {
    flex: 1,
    minHeight: 52,
    paddingVertical: 10,
    borderRadius: 14,
    alignItems: "center",
    justifyContent: "center",
  },
  actionButtonDisabled: {
    opacity: 0.5,
  },
  actionButtonSpacer: {
    flex: 1,
  },
  gotItButton: {
    backgroundColor: colors.gotIt,
  },
  continueButton: {
    backgroundColor: colors.accent,
  },
  actionButtonText: {
    color: "#fff",
    fontSize: 15,
    fontWeight: "600",
  },
  tapHintListening: {
    color: colors.listening,
    fontSize: fonts.small,
    marginTop: 16,
    opacity: 0.8,
    textAlign: "center",
  },

  progressContainer: {
    width: "100%",
    maxWidth: 500,
    alignSelf: "center",
    marginBottom: 4,
  },
  progressHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    marginBottom: 4,
  },
  backButtonPlaceholder: {
    width: 36,
  },
  backButton: {
    width: 36,
    height: 36,
    borderRadius: 18,
    alignItems: "center",
    justifyContent: "center",
  },
  progressText: {
    color: colors.textSecondary,
    fontSize: 12,
    textAlign: "center",
    opacity: 0.6,
  },
  wrapUpButton: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 8,
    backgroundColor: colors.surfaceLight,
  },
  wrapUpButtonText: {
    color: colors.textSecondary,
    fontSize: 11,
    fontWeight: "600",
  },
  progressTrack: {
    height: 3,
    backgroundColor: colors.surfaceLight,
    borderRadius: 1.5,
    overflow: "hidden",
  },
  progressFill: {
    height: "100%",
    backgroundColor: colors.accent,
    borderRadius: 1.5,
  },
  actionMenuRow: {
    flexDirection: "row",
    justifyContent: "flex-end",
    marginTop: 8,
  },
  emptyText: {
    color: colors.textSecondary,
    fontSize: 18,
    marginBottom: 20,
    textAlign: "center",
  },
  startButton: {
    backgroundColor: colors.accent,
    paddingVertical: 14,
    paddingHorizontal: 32,
    borderRadius: 12,
    marginTop: 20,
  },
  startButtonText: {
    color: "#fff",
    fontSize: 16,
    fontWeight: "600",
  },
  sparkleContainer: {
    width: 100,
    height: 100,
    position: "absolute",
  },
  celebrationHeader: {
    width: 100,
    height: 100,
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 8,
  },
  celebrationIcon: {
    fontSize: 48,
  },
  nextSessionHeroButton: {
    backgroundColor: colors.accent,
    width: "100%",
    maxWidth: 380,
    paddingVertical: 14,
    paddingHorizontal: 16,
    borderRadius: 14,
    alignItems: "center",
    marginBottom: 20,
  },
  nextSessionHeroTitle: {
    color: "#fff",
    fontSize: 20,
    fontWeight: "800",
  },
  nextSessionHeroSubtitle: {
    color: "#fff",
    fontSize: 13,
    marginTop: 4,
    opacity: 0.9,
    textAlign: "center",
  },
  accuracyText: {
    fontSize: 36,
    fontWeight: "800",
    marginBottom: 12,
  },
  progressNuggets: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "center",
    gap: 8,
    marginTop: 20,
    marginBottom: 8,
  },
  nuggetPill: {
    backgroundColor: colors.surfaceLight,
    paddingVertical: 6,
    paddingHorizontal: 12,
    borderRadius: 16,
  },
  nuggetText: {
    color: colors.textSecondary,
    fontSize: 13,
    fontWeight: "600",
  },
  motivationalText: {
    color: colors.textSecondary,
    fontSize: 14,
    fontStyle: "italic",
    textAlign: "center",
    marginTop: 12,
    marginBottom: 8,
    paddingHorizontal: 20,
  },
  emptyProgressCard: {
    backgroundColor: colors.surface,
    borderRadius: 12,
    padding: 20,
    alignItems: "center",
    marginBottom: 16,
    width: "100%",
    maxWidth: 300,
  },
  emptyProgressLevel: {
    fontSize: 28,
    color: colors.accent,
    fontWeight: "800",
    marginBottom: 4,
  },
  emptyProgressDetail: {
    fontSize: 14,
    color: colors.textSecondary,
    marginTop: 2,
  },
  dayCard: {
    flexGrow: 1,
    backgroundColor: colors.bg,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 20,
    paddingBottom: 32,
  },
  dayGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "center",
    width: "100%",
    maxWidth: 380,
    marginTop: 16,
    marginBottom: 28,
  },
  dayTile: {
    width: "25%",
    alignItems: "center",
    paddingVertical: 14,
  },
  dayValue: {
    fontSize: 26,
    color: colors.text,
    fontWeight: "700",
  },
  dayLabel: {
    fontSize: 13,
    color: colors.textSecondary,
    marginTop: 2,
  },
  summaryTitle: {
    fontSize: 28,
    color: colors.text,
    fontWeight: "700",
    marginBottom: 4,
  },
  summarySubtitle: {
    fontSize: 16,
    color: colors.textSecondary,
    marginBottom: 12,
  },
  summaryGrid: {
    flexDirection: "row",
    gap: 24,
    marginBottom: 16,
  },
  wordReviewDetail: {
    color: colors.textSecondary,
    fontSize: 13,
    marginTop: -8,
    marginBottom: 12,
  },
  summaryItem: {
    alignItems: "center",
    minWidth: 60,
  },
  summaryLabel: {
    fontSize: 14,
    fontWeight: "600",
    marginBottom: 4,
  },
  summaryValue: {
    fontSize: 24,
    color: colors.text,
    fontWeight: "700",
  },
  autoIntroSection: {
    marginTop: 16,
    alignItems: "center",
    width: "100%",
    maxWidth: 400,
  },
  autoIntroTitle: {
    fontSize: 13,
    color: colors.accent,
    fontWeight: "700",
    textTransform: "uppercase",
    letterSpacing: 1,
    marginBottom: 8,
  },
  autoIntroPills: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "center",
    gap: 8,
  },
  autoIntroPill: {
    backgroundColor: colors.surface,
    borderRadius: 10,
    paddingVertical: 6,
    paddingHorizontal: 12,
    alignItems: "center",
  },
  autoIntroPillAr: {
    fontSize: 20,
    fontFamily: fontFamily.arabic,
    color: colors.arabic,
    writingDirection: "rtl",
  },
  autoIntroPillEn: {
    fontSize: 11,
    color: colors.textSecondary,
  },
  wordOutcomeSection: {
    marginTop: 20,
    width: "100%",
    maxWidth: 400,
    gap: 16,
  },
  wordOutcomeBlock: {
    alignItems: "center",
  },
  wordOutcomeTitle: {
    fontSize: 13,
    fontWeight: "700",
    textTransform: "uppercase" as const,
    letterSpacing: 1,
    marginBottom: 8,
  },
  wordOutcomePills: {
    flexDirection: "row" as const,
    flexWrap: "wrap" as const,
    justifyContent: "center" as const,
    gap: 6,
  },
  wordOutcomePill: {
    backgroundColor: colors.surface,
    borderRadius: 10,
    paddingVertical: 4,
    paddingHorizontal: 10,
    alignItems: "center" as const,
    borderWidth: 1,
  },
  wordOutcomePillAr: {
    fontSize: 18,
    fontFamily: fontFamily.arabic,
    color: colors.arabic,
    writingDirection: "rtl" as const,
  },
  wordOutcomePillEn: {
    fontSize: 10,
    color: colors.textSecondary,
  },
  wordOutcomeSupportText: {
    marginTop: 10,
    fontSize: 12,
    color: colors.textSecondary,
    textAlign: "center",
    opacity: 0.85,
  },
  sessionCompleteFooterButton: {
    backgroundColor: colors.surfaceLight,
    borderRadius: 12,
    paddingVertical: 12,
    paddingHorizontal: 24,
    marginTop: 20,
    borderWidth: 1,
    borderColor: colors.accent + "45",
  },
  sessionCompleteFooterButtonText: {
    color: colors.accent,
    fontSize: 15,
    fontWeight: "700",
  },
  // Journey timeline
  journeyTimeline: {
    width: "100%",
    maxWidth: 400,
    paddingLeft: 8,
    marginTop: 8,
    marginBottom: 8,
    borderLeftWidth: 2,
    borderLeftColor: colors.border,
  },
  journeyNode: {
    flexDirection: "row" as const,
    alignItems: "flex-start" as const,
    marginBottom: 16,
    marginLeft: -9,
  },
  journeyDot: {
    width: 16,
    height: 16,
    borderRadius: 8,
    marginTop: 2,
    borderWidth: 2,
    borderColor: colors.bg,
  },
  journeyContent: {
    flex: 1,
    marginLeft: 10,
  },
  journeyNodeTitle: {
    fontSize: 15,
    fontWeight: "700" as const,
    marginBottom: 2,
  },
  journeyNodeDetail: {
    fontSize: 12,
    color: colors.textSecondary,
    marginBottom: 6,
  },
  // Section cards
  sectionCard: {
    width: "100%",
    maxWidth: 400,
    backgroundColor: colors.surface,
    borderRadius: 12,
    padding: 16,
    marginTop: 12,
  },
  sectionTitle: {
    fontSize: 11,
    fontWeight: "700" as const,
    color: colors.textSecondary,
    textTransform: "uppercase" as const,
    letterSpacing: 1.2,
    marginBottom: 10,
  },
  sessionGoalHeader: {
    flexDirection: "row" as const,
    justifyContent: "space-between" as const,
    alignItems: "baseline" as const,
  },
  sessionGoalPct: {
    fontSize: 16,
    fontWeight: "800" as const,
  },
  sessionGoalRow: {
    marginBottom: 8,
  },
  sessionGoalTop: {
    flexDirection: "row" as const,
    justifyContent: "space-between" as const,
    alignItems: "center" as const,
    marginBottom: 4,
  },
  sessionGoalLabel: {
    fontSize: 12,
    color: colors.text,
    fontWeight: "600" as const,
  },
  sessionGoalValue: {
    fontSize: 12,
    color: colors.textSecondary,
  },
  sessionGoalTrack: {
    height: 6,
    borderRadius: 3,
    overflow: "hidden" as const,
    backgroundColor: colors.surfaceLight,
  },
  sessionGoalFill: {
    height: "100%",
    borderRadius: 3,
  },
  // Pipeline bar
  pipelineBar: {
    flexDirection: "row" as const,
    height: 10,
    borderRadius: 5,
    overflow: "hidden" as const,
    gap: 2,
    marginBottom: 8,
  },
  pipelineLegend: {
    flexDirection: "row" as const,
    flexWrap: "wrap" as const,
    gap: 12,
    marginTop: 4,
  },
  pipelineLegendItem: {
    flexDirection: "row" as const,
    alignItems: "center" as const,
  },
  pipelineDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    marginRight: 4,
  },
  pipelineLegendNum: {
    fontSize: 13,
    fontWeight: "700" as const,
    color: colors.text,
  },
  pipelineLegendLabel: {
    fontSize: 12,
    color: colors.textSecondary,
  },
  pipelineDelta: {
    fontSize: 12,
    color: colors.textSecondary,
    marginTop: 8,
  },
  // Speed section
  speedRow: {
    flexDirection: "row" as const,
    justifyContent: "space-between" as const,
    alignItems: "center" as const,
    paddingVertical: 4,
  },
  speedLabel: {
    fontSize: 14,
    color: colors.textSecondary,
  },
  speedValue: {
    fontSize: 14,
    fontWeight: "600" as const,
    color: colors.text,
  },
  speedBadge: {
    borderRadius: 8,
    paddingHorizontal: 8,
    paddingVertical: 2,
  },
  // Today stats
  todayRow: {
    flexDirection: "column" as const,
    alignItems: "center" as const,
    width: "100%",
    maxWidth: 400,
    marginTop: 16,
    paddingVertical: 12,
    backgroundColor: colors.surface,
    borderRadius: 12,
  },
  todayStat: {
    alignItems: "center" as const,
  },
  todayNum: {
    fontSize: 22,
    fontWeight: "700" as const,
  },
  todayLabel: {
    fontSize: 10,
    fontWeight: "600" as const,
    color: colors.textSecondary,
    letterSpacing: 0.5,
    marginTop: 2,
  },
  todayProgressBar: {
    flexDirection: "row" as const,
    height: 6,
    borderRadius: 3,
    overflow: "hidden" as const,
    backgroundColor: colors.surfaceLight,
    marginBottom: 6,
  },
  todayProgressFill: {
    height: "100%",
    backgroundColor: colors.gotIt,
    borderRadius: 3,
  },
  todayProgressLabels: {
    flexDirection: "row" as const,
    justifyContent: "space-between" as const,
  },
  todayProgressText: {
    fontSize: 12,
    fontWeight: "600" as const,
  },
  // Root coverage
  rootNugget: {
    flexDirection: "row" as const,
    alignItems: "center" as const,
    marginBottom: 10,
    gap: 10,
  },
  rootAr: {
    fontSize: 20,
    fontFamily: fontFamily.arabic,
    color: colors.arabic,
    writingDirection: "rtl" as const,
    minWidth: 70,
    textAlign: "center" as const,
  },
  rootInfo: {
    flex: 1,
    gap: 3,
  },
  rootMeaning: {
    fontSize: 12,
    color: colors.textSecondary,
  },
  rootBar: {
    height: 6,
    backgroundColor: colors.surfaceLight,
    borderRadius: 3,
    overflow: "hidden" as const,
  },
  rootBarFill: {
    height: 6,
    backgroundColor: colors.gotIt,
    borderRadius: 3,
  },
  rootFrac: {
    fontSize: 12,
    color: colors.textSecondary,
    fontWeight: "600" as const,
    minWidth: 30,
    textAlign: "right" as const,
  },
  translitSlot: {
    minHeight: 24,
    justifyContent: "flex-start",
    marginTop: 2,
  },
  translitPlaceholder: {
    color: "transparent",
    fontSize: 16,
    lineHeight: 20,
  },
  grammarLessonContainer: {
    flexGrow: 1,
    alignItems: "center",
    justifyContent: "center",
    paddingVertical: 32,
    paddingHorizontal: 20,
    maxWidth: 500,
    alignSelf: "center",
    width: "100%",
  },
  grammarRefresherBadge: {
    fontSize: 11,
    fontWeight: "700",
    color: colors.confused,
    textTransform: "uppercase",
    letterSpacing: 1,
    marginBottom: 8,
  },
  grammarLessonProgress: {
    fontSize: 12,
    color: colors.textSecondary,
    opacity: 0.6,
    marginBottom: 12,
  },
  grammarLessonTitle: {
    fontSize: 24,
    fontWeight: "700",
    color: colors.text,
    textAlign: "center",
    marginBottom: 4,
  },
  grammarLessonTitleAr: {
    fontSize: 22,
    fontFamily: fontFamily.arabic,
    color: colors.arabic,
    writingDirection: "rtl",
    textAlign: "center",
    marginBottom: 8,
  },
  grammarLessonCategory: {
    fontSize: 12,
    color: colors.textSecondary,
    textTransform: "uppercase",
    letterSpacing: 1,
    marginBottom: 20,
    opacity: 0.7,
  },
  grammarLessonBody: {
    width: "100%",
    backgroundColor: colors.surface,
    borderRadius: 12,
    padding: 20,
    gap: 16,
    marginBottom: 24,
  },
  grammarLessonExplanation: {
    fontSize: 16,
    color: colors.text,
    lineHeight: 24,
  },
  grammarExamples: {
    gap: 12,
  },
  grammarExampleRow: {
    alignItems: "center",
    gap: 4,
  },
  grammarExampleAr: {
    fontSize: 22,
    fontFamily: fontFamily.arabic,
    color: colors.arabic,
    writingDirection: "rtl",
    textAlign: "center",
  },
  grammarExampleEn: {
    fontSize: 14,
    color: colors.textSecondary,
    textAlign: "center",
  },
  grammarTipBox: {
    backgroundColor: colors.surfaceLight,
    borderRadius: 8,
    padding: 12,
    borderLeftWidth: 3,
    borderLeftColor: colors.accent,
  },
  grammarTipText: {
    fontSize: 14,
    color: colors.textSecondary,
    lineHeight: 20,
    fontStyle: "italic",
  },
  grammarConfusionNote: {
    fontSize: 13,
    color: colors.confused,
    textAlign: "center",
    opacity: 0.8,
  },
  grammarGotItButton: {
    backgroundColor: colors.accent,
    paddingVertical: 16,
    paddingHorizontal: 48,
    borderRadius: 12,
    alignItems: "center",
  },
  grammarGotItText: {
    color: "#fff",
    fontSize: 17,
    fontWeight: "700",
  },
  // Re-introduction card styles
  reintroScrollContent: {
    flexGrow: 1,
    justifyContent: "center",
    alignItems: "center",
    paddingVertical: 12,
    paddingHorizontal: 4,
    maxWidth: 500,
    alignSelf: "center",
    width: "100%",
  },
  reintroCard: {
    backgroundColor: colors.surface,
    borderRadius: 16,
    padding: 28,
    width: "100%",
    alignItems: "center",
  },
  reintroLabel: {
    fontSize: 12,
    color: colors.missed,
    fontWeight: "600",
    marginBottom: 12,
    textTransform: "uppercase",
    letterSpacing: 0.5,
  },
  storySourceBadge: {
    backgroundColor: colors.accent + "20",
    paddingHorizontal: 12,
    paddingVertical: 4,
    borderRadius: 8,
    marginBottom: 8,
  },
  storySourceText: {
    color: colors.accent,
    fontSize: 12,
    fontWeight: "600",
  },
  reintroWordHeader: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    marginBottom: 10,
  },
  reintroArabic: {
    fontSize: 44,
    color: colors.arabic,
    fontWeight: "700",
    writingDirection: "rtl",
    fontFamily: fontFamily.arabic,
  },
  introMeaningLabel: {
    fontSize: 11,
    color: colors.textSecondary,
    fontWeight: "600",
    textTransform: "uppercase",
    letterSpacing: 1,
    marginTop: 4,
    marginBottom: 2,
  },
  reintroEnglish: {
    fontSize: 22,
    color: colors.text,
    fontWeight: "600",
    marginBottom: 6,
    textAlign: "center",
  },
  reintroTranslit: {
    fontSize: 16,
    color: colors.textSecondary,
    fontFamily: fontFamily.translit,
    marginBottom: 4,
  },
  reintroPos: {
    fontSize: 13,
    color: colors.textSecondary,
    marginBottom: 8,
  },
  reintroExample: {
    backgroundColor: colors.surfaceLight,
    borderRadius: 10,
    padding: 12,
    width: "100%",
    alignItems: "center",
    marginBottom: 12,
  },
  reintroExampleAr: {
    color: colors.arabic,
    writingDirection: "rtl",
    ...arabicText(30, 52),
    textAlign: "center",
  },
  reintroExampleEn: {
    fontSize: 14,
    color: colors.textSecondary,
    marginTop: 4,
    textAlign: "center",
  },
  reintroRoot: {
    borderTopWidth: 1,
    borderTopColor: colors.border,
    paddingTop: 12,
    width: "100%",
    alignItems: "center",
  },
  reintroRootText: {
    fontSize: 14,
    color: colors.accent,
    fontWeight: "600",
  },
  reintroRootSiblings: {
    fontSize: 13,
    color: colors.textSecondary,
    marginTop: 4,
  },
  reintroSiblingList: {
    marginTop: 8,
    gap: 2,
    alignItems: "center",
  },
  reintroSiblingItem: {
    fontSize: 14,
    color: colors.textSecondary,
    textAlign: "center",
  },
  reintroActions: {
    paddingTop: 16,
    paddingBottom: 8,
    width: "100%",
    maxWidth: 500,
    alignSelf: "center",
    gap: 10,
  },
  reintroRememberBtn: {
    backgroundColor: colors.good,
    paddingVertical: 16,
    borderRadius: 12,
    width: "100%",
  },
  reintroRememberText: {
    color: "#fff",
    fontSize: 18,
    fontWeight: "600",
    textAlign: "center",
  },
  reintroShowAgainBtn: {
    backgroundColor: colors.surfaceLight,
    paddingVertical: 16,
    borderRadius: 12,
    width: "100%",
  },
  reintroShowAgainText: {
    color: colors.textSecondary,
    fontSize: 18,
    fontWeight: "600",
    textAlign: "center",
  },
  expIntroHighlight: {
    backgroundColor: colors.surfaceLight,
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 10,
    width: "100%",
    marginTop: 10,
  },
  expIntroHighlightLabel: {
    fontSize: 11,
    fontWeight: "700",
    color: colors.accent,
    textTransform: "uppercase",
    letterSpacing: 0.8,
    marginBottom: 4,
  },
  expIntroHighlightText: {
    fontSize: 14,
    color: colors.text,
    lineHeight: 20,
    writingDirection: "ltr" as const,
  },

  // Experiment intro card — info-dense design
  eiHero: {
    backgroundColor: colors.surface,
    borderTopLeftRadius: 16,
    borderTopRightRadius: 16,
    borderBottomLeftRadius: 0,
    borderBottomRightRadius: 0,
    padding: 28,
    paddingBottom: 20,
    width: "100%",
    maxWidth: 500,
    alignItems: "center",
    borderWidth: 1,
    borderColor: colors.border,
    borderBottomWidth: 0,
  },
  eiArabic: {
    color: colors.arabic,
    fontWeight: "700",
    writingDirection: "rtl",
    ...arabicText(52, 84),
    marginBottom: 6,
    marginTop: 4,
  },
  eiEnglish: {
    fontSize: 24,
    color: colors.text,
    fontWeight: "700",
    marginBottom: 4,
    textAlign: "center",
  },
  eiTranslit: {
    fontSize: 15,
    color: colors.textSecondary,
    fontFamily: fontFamily.translit,
    marginBottom: 10,
  },
  eiChipsArea: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
    justifyContent: "center",
    marginBottom: 10,
  },
  eiChipPos: {
    backgroundColor: colors.surfaceLight,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 20,
  },
  eiChipPosText: {
    color: colors.textSecondary,
    fontSize: 12,
    fontWeight: "600",
  },
  eiChipOutline: {
    flexDirection: "row",
    alignItems: "center",
    flexShrink: 1,
    maxWidth: "100%",
    gap: 4,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 20,
    borderWidth: 1,
  },
  eiInfoSections: {
    backgroundColor: colors.surface,
    borderBottomLeftRadius: 16,
    borderBottomRightRadius: 16,
    borderWidth: 1,
    borderColor: colors.border,
    borderTopWidth: 0,
    width: "100%",
    maxWidth: 500,
    overflow: "hidden",
  },
  eiInfoSection: {
    padding: 14,
    paddingHorizontal: 20,
    borderTopWidth: 1,
    borderTopColor: colors.surfaceLight,
  },
  eiSectionLabel: {
    fontSize: 10,
    textTransform: "uppercase",
    letterSpacing: 1,
    fontWeight: "700",
    marginBottom: 8,
  },
  eiSectionLabelRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 8,
  },
  eiSectionLink: {
    fontSize: 12,
    color: colors.accent,
    fontWeight: "600",
  },
  eiInfoText: {
    fontSize: 14,
    color: colors.text,
    lineHeight: 20,
    writingDirection: "ltr" as const,
    fontFamily: fontFamily.translitRegular,
  },
  eiMnemonicCard: {
    backgroundColor: "#2a1f4e",
    borderRadius: 10,
    padding: 12,
    borderLeftWidth: 3,
    borderLeftColor: "#9b59b6",
  },
  eiFunFactCard: {
    backgroundColor: "#1e2a1e",
    borderRadius: 10,
    padding: 12,
    borderLeftWidth: 3,
    borderLeftColor: "#2ecc71",
  },
  eiFunFactText: {
    fontSize: 13,
    color: "#c8e8c8",
    lineHeight: 19,
    writingDirection: "ltr" as const,
    fontFamily: fontFamily.translitRegular,
  },
});
