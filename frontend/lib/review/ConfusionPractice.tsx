import React, { useRef, useState, useEffect } from "react";
import { Modal, Pressable, ScrollView, StyleSheet, Text, View, useWindowDimensions } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { colors, fontFamily, ltr, arabicText } from "../theme";
import { ConfusionPair, pairStatusLabel } from "../confusion-learning";
import { recordConfusionAttempt } from "../api";
import { PlayButton } from "../WordCardComponents";
import PairFix from "./PairFix";
import { stripDiacritics } from "./tashkeel-evidence";

/** Reading asks one question per run (perRun=1): with two, the first answer gives away the second. */
export default function ConfusionPractice({ pair, sessionId, start = 0, perRun = 1, showLesson = start === 0, onClose, onComplete, onPairChanged, continueLabel }: {
  pair: ConfusionPair; sessionId: string; start?: number; perRun?: number; showLesson?: boolean; continueLabel?: string; onClose: () => void;
  onComplete: (next: number) => void | Promise<void>; onPairChanged?: () => void;
}) {
  const { height, width } = useWindowDimensions();
  const [stage, setStage] = useState<"lesson" | "exercise" | "fix">(showLesson ? "lesson" : "exercise");
  const [returnTo, setReturnTo] = useState<"lesson" | "exercise">("lesson");
  const [index, setIndex] = useState(start);
  const [answer, setAnswer] = useState<number | null | undefined>(undefined);
  const [saving, setSaving] = useState(false), [error, setError] = useState<string | null>(null);
  const [queued, setQueued] = useState(false);
  const [misread, setMisread] = useState<"no" | "saving" | "yes">("no");
  const attemptId = useRef<string | null>(null);
  const order = useRef(Math.random() < .5 ? [pair.a, pair.b] : [pair.b, pair.a]);
  const q = pair.lesson!.questions[index];
  useEffect(() => {
    // Explicit teaching exposure lets trial analyses account for the co-intervention.
    void recordConfusionAttempt(pair.id, { client_attempt_id: `view-${pair.id}-${Date.now()}-${Math.random().toString(36).slice(2)}`,
      session_id: sessionId, question_index: -1, chosen_lemma_id: null, assisted: true }, pair.offline).catch(() => {});
  }, [pair.id, sessionId, start]);
  async function choose(id: number | null) {
    if (saving || answer !== undefined) return;
    setSaving(true); setError(null);
    if (!attemptId.current) attemptId.current = `pair-${pair.id}-${Date.now()}-${Math.random().toString(36).slice(2)}`;
    try {
      const result = await recordConfusionAttempt(pair.id, { client_attempt_id: attemptId.current,
        session_id: sessionId, question_index: index, chosen_lemma_id: id, assisted: id === null }, pair.offline);
      setQueued(result.queued); setAnswer(id);
    } catch { setError("Your answer was not saved. Tap your choice to retry."); }
    finally { setSaving(false); }
  }
  /** The learner read the sentence wrongly but chose the word that fits that reading: not a mix-up. */
  async function markMisread() {
    if (misread !== "no" || !attemptId.current || answer == null) return;
    setMisread("saving"); setError(null);
    try {
      const result = await recordConfusionAttempt(pair.id, { client_attempt_id: attemptId.current,
        session_id: sessionId, question_index: index, chosen_lemma_id: answer, assisted: false, misread: true }, pair.offline);
      setQueued(q => q || result.queued); setMisread("yes");
    } catch { setMisread("no"); setError("Not saved. Tap Misunderstood to retry."); }
  }
  const last = Math.min(start + perRun, pair.lesson!.questions.length);
  async function next() {
    if (index + 1 >= last) { setSaving(true); try { await onComplete(index + 1); } finally { setSaving(false); } return; }
    setIndex(i => i + 1); setAnswer(undefined); setMisread("no"); attemptId.current = null; setError(null);
  }
  const correctWord = q.answer_lemma_id === pair.a.id ? pair.a : pair.b;
  // Choices are read without tashkeel, as in real text, unless that leaves two identical
  // spellings (جَدّ / جِدّ), where only the vowels tell them apart.
  const optionText = (id: number) => q.options?.find(o => o.lemma_id === id)?.arabic ?? (id === pair.a.id ? pair.a : pair.b).arabic;
  const bare = order.current.map(w => stripDiacritics(optionText(w.id)));
  const choiceText = (id: number) => answer === undefined && bare[0] !== bare[1] ? stripDiacritics(optionText(id)) : optionText(id);
  return <Modal transparent animationType="none" onRequestClose={onClose}>
    <View style={styles.overlay}>
      <View accessibilityViewIsModal style={[styles.card, { maxHeight: height * .9, width: Math.min(560, width - 24) }]}>
        <View style={styles.header}><Text style={styles.heading}>{stage === "fix" ? "Change the pair" : stage === "lesson" ? "Tell them apart" : "A quick distinction"}</Text>
          <Pressable accessibilityRole="button" accessibilityLabel="Return to reading" onPress={onClose} style={styles.close}><Ionicons name="close-outline" size={25} color={colors.textSecondary} /></Pressable></View>
        <ScrollView contentContainerStyle={styles.body}>
          <Text style={styles.meta}>{pairStatusLabel(pair.status)} · {pair.practice_correct} practice answers · {pair.clean_contexts} clean contexts</Text>
          {stage === "fix" ? <PairFix pair={pair} onCancel={() => setStage(returnTo)} onSaved={() => (onPairChanged ?? onClose)()} />
          : stage === "lesson" ? <>
            {[pair.a, pair.b].map((w,i) => <View key={w.id} style={styles.word}>
              <View style={styles.wordHead}><Text style={styles.arabic}>{w.arabic}</Text>
                {!pair.offline && <PlayButton audioUrl={`/api/confusions/${pair.id}/audio/${w.id}`} word={w.arabic} />}</View>
              <Text style={styles.meaning}>{ltr(w.gloss)}</Text>
              <Text style={styles.meta}>{w.transliteration}</Text><Text style={styles.text}>{ltr(i === 0 ? pair.lesson!.a_cue : pair.lesson!.b_cue)}</Text>
            </View>)}
            <LetterNotes pair={pair} />
            <Text style={styles.explanation}>{ltr(pair.lesson!.distinction)}</Text>
            {!!pair.lesson!.origin && <Text style={styles.origin}>{ltr(pair.lesson!.origin)}</Text>}
            <Pressable accessibilityRole="button" onPress={() => setStage("exercise")} style={styles.primary}><Text style={styles.primaryText}>{perRun > 1 ? "Try two short exercises" : "Try a short exercise"}</Text></Pressable>
          </> : <>
            {last - start > 1 && <Text style={styles.meta}>{index - start + 1} of {last - start}</Text>}
            <Text style={q.kind === "cloze" ? styles.sentence : styles.prompt}>{q.kind === "cloze" ? q.prompt : ltr(q.prompt)}</Text>
            <View style={styles.choices}>{order.current.map(w => <Pressable key={w.id} accessibilityRole="button" accessibilityLabel={`Choose ${w.arabic}`}
              disabled={saving || answer !== undefined} onPress={() => choose(w.id)}
              style={[styles.choice, answer === w.id && { borderColor: answer === q.answer_lemma_id ? colors.good : colors.missed }]}>
              <Text style={styles.arabic}>{choiceText(w.id)}</Text></Pressable>)}</View>
            {answer === undefined ? <Pressable accessibilityRole="button" disabled={saving} onPress={() => choose(null)} style={styles.secondary}><Text style={styles.meta}>{saving ? "Saving answer…" : "Show me the distinction"}</Text></Pressable> : <>
              <Text style={styles.feedback}>{answer === q.answer_lemma_id ? "Yes." : `${correctWord.arabic} — ${correctWord.gloss}`}</Text>
              {!!q.translation && <Text style={styles.text}>{ltr(q.translation)}</Text>}
              <Text style={styles.explanation}>{ltr(q.feedback)}</Text>
              <LetterNotes pair={pair} />
              {q.kind === "cloze" && answer !== null && answer !== q.answer_lemma_id && (misread === "yes"
                ? <Text style={styles.meta}>Not counted as a mix-up.</Text>
                : <Pressable accessibilityRole="button" disabled={misread === "saving"} onPress={markMisread} style={styles.secondary}>
                    <Text style={styles.link}>{misread === "saving" ? "Saving…" : "Misunderstood"}</Text></Pressable>)}
              {queued && <Text style={styles.meta}>Saved on this device. Progress will sync when connected.</Text>}
              <Pressable accessibilityRole="button" onPress={next} disabled={saving} style={styles.primary}><Text style={styles.primaryText}>{index + 1 >= last ? continueLabel ?? "Back to reading" : "Next exercise"}</Text></Pressable>
            </>}
            {!!error && <Text accessibilityRole="alert" style={styles.error}>{error}</Text>}
          </>}
          {stage !== "fix" && <Pressable accessibilityRole="button" onPress={() => { setReturnTo(stage); setStage("fix"); }} style={styles.secondary}>
            <Text style={styles.link}>Wrong word?</Text></Pressable>}
        </ScrollView>
      </View>
    </View>
  </Modal>;
}
/** Letters easy to hear as one sound: a short description of each. */
function LetterNotes({ pair }: { pair: ConfusionPair }) {
  const notes = pair.letter_notes?.filter(n => n.kind === "sound") ?? [];
  if (!notes.length) return null;
  return <View style={styles.notes}>{notes.map(n => <View key={`${n.a}${n.b}`} style={styles.noteRow}>
    <Text style={styles.letter}>{n.a}</Text><Text style={styles.noteText}>{ltr(n.a_hint)}</Text>
    <Text style={styles.letter}>{n.b}</Text><Text style={styles.noteText}>{ltr(n.b_hint)}</Text>
  </View>)}</View>;
}

const styles = StyleSheet.create({
  overlay: { flex: 1, backgroundColor: "rgba(0,0,0,.55)", alignItems: "center", justifyContent: "center" },
  card: { backgroundColor: colors.surface, borderRadius: 14, borderWidth: 1, borderColor: colors.border, overflow: "hidden" },
  header: { flexDirection: "row", alignItems: "center", paddingLeft: 16, paddingRight: 4, borderBottomWidth: 1, borderBottomColor: colors.border },
  heading: { color: colors.text, fontSize: 18, fontWeight: "600", flex: 1 }, close: { width: 44, height: 44, alignItems: "center", justifyContent: "center" },
  body: { padding: 16 }, meta: { color: colors.textSecondary, fontSize: 12, lineHeight: 18 },
  word: { marginTop: 16 }, wordHead: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 10 },
  link: { color: colors.accent, fontSize: 15 },
  notes: { marginTop: 12 }, noteRow: { flexDirection: "row", alignItems: "center", gap: 8, marginTop: 4, flexWrap: "wrap" },
  noteText: { color: colors.textSecondary, fontSize: 13, marginRight: 10 },
  origin: { color: colors.textSecondary, fontSize: 14, lineHeight: 21, marginBottom: 12 },
  letter: { color: colors.arabic, ...arabicText(26, 36), width: 30, textAlign: "center" },
  arabic: { color: colors.arabic, ...arabicText(32, 46), textAlign: "center", writingDirection: "rtl" },
  meaning: { color: colors.text, fontSize: 17, fontWeight: "600", textAlign: "center", marginBottom: 4 },
  text: { color: colors.text, fontSize: 15, lineHeight: 23, marginTop: 6 },
  explanation: { color: colors.text, fontSize: 15, lineHeight: 23, marginTop: 16, marginBottom: 8 },
  primary: { minHeight: 48, backgroundColor: colors.accent, borderRadius: 8, alignItems: "center", justifyContent: "center", marginTop: 12, paddingHorizontal: 12 },
  primaryText: { color: colors.bg, fontSize: 15, fontWeight: "600" },
  prompt: { color: colors.text, fontSize: 20, lineHeight: 29, marginVertical: 22 },
  sentence: { color: colors.arabic, ...arabicText(30, 48), writingDirection: "rtl", textAlign: "right", marginVertical: 22 },
  choices: { flexDirection: "row", gap: 12 }, choice: { flex: 1, minHeight: 62, borderWidth: 1, borderColor: colors.border, borderRadius: 8, justifyContent: "center", padding: 4 },
  secondary: { minHeight: 44, alignItems: "center", justifyContent: "center", marginTop: 8 },
  feedback: { color: colors.text, fontSize: 17, marginTop: 16, fontWeight: "600" },
  footer: { color: colors.textSecondary, fontSize: 12, lineHeight: 18, marginTop: 20 }, error: { color: colors.missed, marginTop: 12 },
});
