import { useCallback, useEffect, useRef, useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { getGrammarNext, getGrammarSummary, sendGrammarOp } from "../lib/api";
import {
  flushGrammarOutbox,
  GRAMMAR_CATEGORIES,
  GRAMMAR_LABELS,
  GrammarCategory,
  GrammarItem,
  GrammarOp,
  GrammarSummary,
  loadGrammarOutbox,
  mixedRuns,
  newAnswerId,
  openCount,
  saveGrammarOutbox,
  shownText,
  withUndo,
} from "../lib/grammar-checks";
import { arabicText, colors, fontFamily, fonts, ltr } from "../lib/theme";

const RIGHT_FLASH_MS = 350;

type Shown = { item: GrammarItem; order: number[] };
type Previous = Shown & { id: string; ok: boolean };

function shuffled(n: number): number[] {
  const order = Array.from({ length: n }, (_, i) => i);
  for (let i = n - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [order[i], order[j]] = [order[j], order[i]];
  }
  return order;
}

/** An English line with Arabic words in it; the Arabic runs take the Arabic font.
 *  The leading mark keeps a line that starts with Arabic left-to-right. Each English run carries left-to-right marks at both ends: without them the "=" or "·"
 *  between two Arabic words joins them into one right-to-left run and the words swap places. */
function Mixed({ text, style }: { text: string; style: object }) {
  return (
    <Text style={style}>
      {ltr("")}
      {mixedRuns(text).map((run, i) =>
        run.arabic ? <Text key={i} style={styles.inlineArabic}>{run.text}</Text> : <Text key={i}>{ltr(run.text) + ltr("")}</Text>,
      )}
    </Text>
  );
}

export default function GrammarScreen() {
  const [summary, setSummary] = useState<GrammarSummary | null>(null);
  const [category, setCategory] = useState<GrammarCategory | null>(null);
  const [current, setCurrent] = useState<Shown | null>(null);
  const [chosen, setChosen] = useState<number | null>(null);
  const [inGuide, setInGuide] = useState(false);
  const [tashkeel, setTashkeel] = useState(false);
  const [previous, setPrevious] = useState<Previous | null>(null);
  const [score, setScore] = useState({ right: 0, done: 0 });
  const [state, setState] = useState<"loading" | "ready" | "empty" | "error">("loading");
  const queue = useRef<GrammarItem[]>([]);
  const seen = useRef<number[]>([]);
  const guided = useRef<Set<GrammarCategory>>(new Set());
  const shownAt = useRef(Date.now());
  const moveOn = useRef<ReturnType<typeof setTimeout> | null>(null);
  const visit = useRef(0);
  // Outbox updates run one at a time, so an undo always sees whether its answer was sent.
  const outboxChain = useRef<Promise<void>>(Promise.resolve());

  const refreshSummary = useCallback(() => {
    getGrammarSummary().then(setSummary).catch(() => {});
  }, []);

  const queueOps = useCallback((change: (ops: GrammarOp[]) => GrammarOp[]) => {
    outboxChain.current = outboxChain.current
      .then(async () => saveGrammarOutbox(await flushGrammarOutbox(change(await loadGrammarOutbox()), sendGrammarOp)))
      .then(refreshSummary)
      .catch(() => {});
  }, [refreshSummary]);

  const show = useCallback((item: GrammarItem, order: number[], guides: GrammarSummary["guides"] | undefined) => {
    const hasGuide = (guides?.[item.category]?.length ?? 0) > 0 && !guided.current.has(item.category);
    guided.current.add(item.category);
    setCurrent({ item, order });
    setChosen(null);
    setInGuide(hasGuide);
    setState("ready");
    shownAt.current = Date.now();
  }, []);

  const next = useCallback(async (cat: GrammarCategory | null, guides: GrammarSummary["guides"] | undefined) => {
    const mine = visit.current;
    try {
      if (!queue.current.length) {
        queue.current = (await getGrammarNext(cat, seen.current)).items;
        // Everything was shown in this visit: start over, items answered wrong first.
        if (!queue.current.length && seen.current.length) {
          seen.current = [];
          queue.current = (await getGrammarNext(cat, [])).items;
        }
      }
    } catch {
      if (mine === visit.current) setState("error");
      return;
    }
    if (mine !== visit.current) return;
    const item = queue.current.shift();
    if (!item) {
      setCurrent(null);
      setState("empty");
      return;
    }
    seen.current.push(item.item_id);
    show(item, shuffled(item.options.length), guides);
  }, [show]);

  const start = useCallback((cat: GrammarCategory | null, guides: GrammarSummary["guides"] | undefined) => {
    visit.current += 1;
    if (moveOn.current) clearTimeout(moveOn.current);
    queue.current = [];
    seen.current = [];
    setCategory(cat);
    setState("loading");
    next(cat, guides);
  }, [next]);

  useEffect(() => {
    queueOps(ops => ops);
    getGrammarSummary()
      .then(s => { setSummary(s); start(null, s.guides); })
      .catch(() => setState("error"));
    return () => { if (moveOn.current) clearTimeout(moveOn.current); };
    // Runs once when the screen opens.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /** A right answer moves on by itself; a wrong one stays up until Next. Undo covers slips. */
  const choose = (optionIndex: number) => {
    if (!current || chosen != null || inGuide) return;
    const { item, order } = current;
    const ok = optionIndex === item.answer_index;
    const id = newAnswerId();
    setChosen(optionIndex);
    setScore(s => ({ right: s.right + (ok ? 1 : 0), done: s.done + 1 }));
    setPrevious({ item, order, id, ok });
    queueOps(ops => [...ops, {
      kind: "answer",
      answer: {
        item_id: item.item_id,
        chosen_index: optionIndex,
        response_ms: Date.now() - shownAt.current,
        tashkeel_shown: tashkeel,
        client_answer_id: id,
      },
    }]);
    if (ok) moveOn.current = setTimeout(() => next(category, summary?.guides), RIGHT_FLASH_MS);
  };

  /** Back to the question just answered, with its answer removed, wherever the screen is now. */
  const undo = () => {
    if (!previous) return;
    visit.current += 1;   // a fetch for the next item, still on its way, must not replace this question
    if (moveOn.current) clearTimeout(moveOn.current);
    if (current && current.item.item_id !== previous.item.item_id) {
      queue.current.unshift(current.item);
      seen.current = seen.current.filter(id => id !== current.item.item_id);
      if (current.item.category !== previous.item.category) guided.current.delete(current.item.category);
    }
    setScore(s => ({ right: s.right - (previous.ok ? 1 : 0), done: s.done - 1 }));
    queueOps(ops => withUndo(ops, previous.id));
    setCurrent({ item: previous.item, order: previous.order });
    setChosen(null);
    setInGuide(false);
    setState("ready");
    setPrevious(null);
    shownAt.current = Date.now();
  };

  const advance = () => {
    if (inGuide) {
      setInGuide(false);
      shownAt.current = Date.now();
    } else {
      next(category, summary?.guides);
    }
  };

  const item = current?.item;
  const wrong = item != null && chosen != null && chosen !== item.answer_index;

  return (
    <SafeAreaView style={styles.screen} edges={["top"]}>
      <View style={styles.topBar}>
        <Pressable onPress={() => router.back()} hitSlop={12} accessibilityRole="button" accessibilityLabel="Back">
          <Ionicons name="chevron-back" size={24} color={colors.textSecondary} />
        </Pressable>
        <Text style={styles.title}>Grammar checks</Text>
        {score.done > 0 && <Text style={styles.score}>{score.right} / {score.done}</Text>}
      </View>

      {summary && (
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.pillRow} contentContainerStyle={styles.pills}>
          {[null, ...GRAMMAR_CATEGORIES].map(c => (
            <Pressable key={c ?? "all"} onPress={() => start(c, summary.guides)}
              style={[styles.pill, category === c && styles.pillOn]} accessibilityRole="button">
              <Text style={[styles.pillText, category === c && styles.pillTextOn]}>
                {c ? GRAMMAR_LABELS[c] : "All"}  {openCount(summary, c)}
              </Text>
            </Pressable>
          ))}
        </ScrollView>
      )}

      {state === "loading" && <ActivityIndicator style={{ marginTop: 40 }} color={colors.accent} />}
      {state === "error" && <Text style={styles.message}>Items could not load</Text>}
      {state === "empty" && <Text style={styles.message}>No items</Text>}

      {state === "ready" && item && (
        <>
          <ScrollView contentContainerStyle={styles.body}>
            {inGuide ? (
              <View>
                <Text style={styles.guideTitle}>{GRAMMAR_LABELS[item.category]}</Text>
                {(summary?.guides[item.category] ?? []).map((line, i) => (
                  <Mixed key={i} text={line} style={styles.guideLine} />
                ))}
              </View>
            ) : (
              <>
                <Text style={item.kind === "word" ? styles.arabicWord : styles.arabic}>{shownText(item, tashkeel)}</Text>
                {wrong && !tashkeel && <Text style={styles.vowelled}>{item.arabic}</Text>}
                {current.order.map((optionIndex, position) => {
                  const isAnswer = optionIndex === item.answer_index;
                  const contrast = wrong ? item.contrasts?.[optionIndex] : null;
                  return (
                    <Pressable key={optionIndex} onPress={() => choose(optionIndex)} disabled={chosen != null}
                      accessibilityRole="button"
                      style={[
                        styles.option,
                        chosen != null && isAnswer && styles.optionRight,
                        chosen === optionIndex && !isAnswer && styles.optionWrong,
                        chosen != null && !isAnswer && chosen !== optionIndex && styles.optionOther,
                      ]}>
                      <Text style={styles.optionText}>{current.item.options[optionIndex]}</Text>
                      {contrast ? <Text style={styles.contrast}>{contrast}</Text> : null}
                    </Pressable>
                  );
                })}
                {wrong && (item.note ?? "").split("\n").filter(Boolean).map((line, i) => (
                  <Mixed key={i} text={line} style={styles.noteLine} />
                ))}
              </>
            )}
          </ScrollView>

          <View style={styles.bottomBar}>
            <Pressable onPress={() => setTashkeel(t => !t)} style={styles.plain} accessibilityRole="switch"
              accessibilityState={{ checked: tashkeel }}>
              <Text style={[styles.plainText, tashkeel && styles.plainTextOn]}>Tashkeel</Text>
            </Pressable>
            {previous && (
              <Pressable onPress={undo} style={styles.plain} accessibilityRole="button">
                <Text style={styles.plainText}>Undo</Text>
              </Pressable>
            )}
            <View style={{ flex: 1 }} />
            {(inGuide || wrong) && (
              <Pressable onPress={advance} style={styles.next} accessibilityRole="button">
                <Text style={styles.nextText}>{inGuide ? "Start" : "Next"}</Text>
              </Pressable>
            )}
          </View>
        </>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg },
  topBar: { flexDirection: "row", alignItems: "center", gap: 8, paddingHorizontal: 14, paddingVertical: 10 },
  title: { flex: 1, color: colors.text, fontSize: 16, fontWeight: "600" },
  score: { color: colors.textSecondary, fontSize: fonts.small },
  pillRow: { flexGrow: 0 },
  pills: { gap: 8, paddingHorizontal: 14, paddingBottom: 10 },
  pill: { borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surface, borderRadius: 999, paddingHorizontal: 12, paddingVertical: 7 },
  pillOn: { borderColor: colors.accent, backgroundColor: "#2a3f6b" },
  pillText: { color: colors.textSecondary, fontSize: fonts.small },
  pillTextOn: { color: "#fff" },
  message: { color: colors.textSecondary, textAlign: "center", marginTop: 40, fontSize: fonts.body },
  body: { paddingHorizontal: 16, paddingTop: 8, paddingBottom: 24, gap: 10 },
  arabic: { ...arabicText(32, 58), color: colors.arabic, textAlign: "center", writingDirection: "rtl" },
  arabicWord: { ...arabicText(44, 78), color: colors.arabic, textAlign: "center", writingDirection: "rtl" },
  vowelled: { ...arabicText(22, 42), color: colors.textSecondary, textAlign: "center", writingDirection: "rtl" },
  option: { backgroundColor: colors.surfaceLight, borderWidth: 1, borderColor: colors.border, borderRadius: 12, paddingHorizontal: 14, paddingVertical: 14, minHeight: 50 },
  optionRight: { backgroundColor: "#1f5a3a", borderColor: colors.gotIt },
  optionWrong: { backgroundColor: "#5a2530", borderColor: colors.missed },
  optionOther: { opacity: 0.7 },
  optionText: { color: colors.text, fontSize: fonts.body, lineHeight: 22 },
  contrast: { ...arabicText(22, 40), color: "#fff", textAlign: "right", writingDirection: "rtl", marginTop: 4 },
  noteLine: { color: "#c9c9e0", fontSize: fonts.body, lineHeight: 30, textAlign: "left" },
  guideTitle: { color: colors.text, fontSize: 17, fontWeight: "600", marginBottom: 10 },
  guideLine: { color: "#d6d6ea", fontSize: fonts.body, lineHeight: 30, marginBottom: 10, textAlign: "left" },
  inlineArabic: { fontFamily: fontFamily.arabic, fontSize: 21, color: "#fff" },
  bottomBar: { flexDirection: "row", alignItems: "center", gap: 10, paddingHorizontal: 16, paddingVertical: 10, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border },
  plain: { borderWidth: 1, borderColor: colors.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, minHeight: 44, justifyContent: "center" },
  plainText: { color: colors.textSecondary, fontSize: fonts.small },
  plainTextOn: { color: colors.accent },
  next: { backgroundColor: colors.accent, borderRadius: 12, paddingHorizontal: 26, paddingVertical: 12, minHeight: 44, justifyContent: "center" },
  nextText: { color: "#fff", fontSize: fonts.body, fontWeight: "600" },
});
