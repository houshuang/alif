import { useEffect, useRef, useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { GRAMMAR_LABELS, GrammarItem, mixedRuns, newAnswerId, shownText } from "../grammar-checks";
import { queueGrammarOps } from "../grammar-outbox";
import { arabicText, colors, fontFamily, fonts, ltr } from "../theme";

export const RIGHT_FLASH_MS = 350;

export function shuffledOrder(n: number): number[] {
  const order = Array.from({ length: n }, (_, i) => i);
  for (let i = n - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [order[i], order[j]] = [order[j], order[i]];
  }
  return order;
}

/** An English line with Arabic words in it; the Arabic runs take the Arabic font.
 *  The leading mark keeps a line that starts with Arabic left-to-right. Each English run
 *  carries left-to-right marks at both ends: without them the "=" or "·"
 *  between two Arabic words joins them into one right-to-left run and the words swap places. */
export function Mixed({ text, style }: { text: string; style: object }) {
  return (
    <Text style={style}>
      {ltr("")}
      {mixedRuns(text).map((run, i) =>
        run.arabic ? <Text key={i} style={styles.inlineArabic}>{run.text}</Text> : <Text key={i}>{ltr(run.text) + ltr("")}</Text>,
      )}
    </Text>
  );
}

/** The question itself: the Arabic, four translations and, after a wrong answer, the vowelled
 *  text, the Arabic that each wrong option would be, and the note lines. */
export function GrammarItemBody({ item, order, chosen, tashkeel, onChoose }: {
  item: GrammarItem;
  order: number[];
  chosen: number | null;
  tashkeel: boolean;
  onChoose: (optionIndex: number) => void;
}) {
  const wrong = chosen != null && chosen !== item.answer_index;
  return (
    <>
      <Text style={item.kind === "word" ? styles.arabicWord : styles.arabic}>{shownText(item, tashkeel)}</Text>
      {wrong && !tashkeel && <Text style={styles.vowelled}>{item.arabic}</Text>}
      {order.map(optionIndex => {
        const isAnswer = optionIndex === item.answer_index;
        const contrast = wrong ? item.contrasts?.[optionIndex] : null;
        return (
          <Pressable key={optionIndex} onPress={() => onChoose(optionIndex)} disabled={chosen != null}
            accessibilityRole="button"
            style={[
              styles.option,
              chosen != null && isAnswer && styles.optionRight,
              chosen === optionIndex && !isAnswer && styles.optionWrong,
              chosen != null && !isAnswer && chosen !== optionIndex && styles.optionOther,
            ]}>
            <Text style={styles.optionText}>{item.options[optionIndex]}</Text>
            {contrast ? <Text style={styles.contrast}>{contrast}</Text> : null}
          </Pressable>
        );
      })}
      {wrong && (item.note ?? "").split("\n").filter(Boolean).map((line, i) => (
        <Mixed key={i} text={line} style={styles.noteLine} />
      ))}
    </>
  );
}

/** One grammar check between two sentence cards. A right answer closes it by itself; a wrong
 *  one stays up until Next. Closing without an answer records nothing. */
export default function GrammarCheckCard({ item, onDone, onClose }: {
  item: GrammarItem;
  onDone: () => void;
  onClose: () => void;
}) {
  const [order] = useState(() => shuffledOrder(item.options.length));
  const [chosen, setChosen] = useState<number | null>(null);
  const shownAt = useRef(Date.now());
  const moveOn = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => { if (moveOn.current) clearTimeout(moveOn.current); }, []);

  const choose = (optionIndex: number) => {
    if (chosen != null) return;
    setChosen(optionIndex);
    void queueGrammarOps(ops => [...ops, {
      kind: "answer",
      answer: {
        item_id: item.item_id,
        chosen_index: optionIndex,
        response_ms: Date.now() - shownAt.current,
        tashkeel_shown: false,
        client_answer_id: newAnswerId(),
      },
    }]);
    if (optionIndex === item.answer_index) moveOn.current = setTimeout(onDone, RIGHT_FLASH_MS);
  };
  const wrong = chosen != null && chosen !== item.answer_index;

  return (
    <View style={styles.card}>
      <View style={styles.topBar}>
        <Text style={styles.title}>{GRAMMAR_LABELS[item.category]}</Text>
        <Pressable onPress={onClose} hitSlop={12} accessibilityRole="button" accessibilityLabel="Close">
          <Ionicons name="close" size={24} color={colors.textSecondary} />
        </Pressable>
      </View>
      <ScrollView contentContainerStyle={styles.body}>
        <GrammarItemBody item={item} order={order} chosen={chosen} tashkeel={false} onChoose={choose} />
      </ScrollView>
      {wrong && (
        <View style={styles.bottomBar}>
          <Pressable onPress={onDone} style={styles.next} accessibilityRole="button">
            <Text style={styles.nextText}>Next</Text>
          </Pressable>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { flex: 1, backgroundColor: colors.bg },
  topBar: { flexDirection: "row", alignItems: "center", paddingHorizontal: 16, paddingVertical: 10 },
  title: { flex: 1, color: colors.textSecondary, fontSize: fonts.small },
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
  inlineArabic: { fontFamily: fontFamily.arabic, fontSize: 21, color: "#fff" },
  bottomBar: { flexDirection: "row", justifyContent: "flex-end", paddingHorizontal: 16, paddingVertical: 10, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border },
  next: { backgroundColor: colors.accent, borderRadius: 12, paddingHorizontal: 26, paddingVertical: 12, minHeight: 44, justifyContent: "center" },
  nextText: { color: "#fff", fontSize: fonts.body, fontWeight: "600" },
});
