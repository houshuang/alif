import React, { useEffect, useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { ConfusionPair, PairWord } from "../confusion-learning";
import { getConfusionHelp, replaceConfusionMember, searchConfusors } from "../api";
import { confusionSuggestions, SuggestedWord } from "./confusion-suggestions";
import { colors, arabicText, ltr } from "../theme";

/** Swap the wrongly matched word out of a pair; the reports move to the corrected pair. */
export default function PairFix({ pair, onSaved, onCancel }: { pair: ConfusionPair; onSaved: () => void; onCancel: () => void }) {
  const [wrong, setWrong] = useState<PairWord | null>(null);
  const kept = wrong ? (wrong.id === pair.a.id ? pair.b : pair.a) : null;
  const [query, setQuery] = useState(""), [results, setResults] = useState<PairWord[] | null>(null);
  const [similar, setSimilar] = useState<SuggestedWord[]>([]);
  const [busy, setBusy] = useState(false), [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!kept) return;
    let live = true;
    getConfusionHelp(kept.id, kept.arabic).then(data => { if (live) setSimilar(confusionSuggestions(data, kept.id).filter(w => w.lemma_id !== wrong!.id)); });
    return () => { live = false; };
  }, [kept?.id]);
  async function search() {
    const q = query.trim();
    if (!q || busy) return;
    setBusy(true); setError(null);
    try { setResults(await searchConfusors(q)); } catch { setError("Could not search. Try again when connected."); } finally { setBusy(false); }
  }
  async function choose(id: number) {
    if (!wrong) return;
    setBusy(true); setError(null);
    try { await replaceConfusionMember(pair.id, wrong.id, id); onSaved(); }
    catch { setError("Could not change the pair. Please retry."); setBusy(false); }
  }
  const option = (id: number, arabic: string, gloss: string) => <Pressable key={id} accessibilityRole="button" disabled={busy}
    onPress={() => choose(id)} style={styles.option}><Text style={styles.arabicSmall}>{arabic}</Text><Text style={styles.text}>{ltr(gloss)}</Text></Pressable>;
  return <View style={styles.box}>
    {!wrong ? <>
      <Text style={styles.text}>Which word is wrong?</Text>
      <View style={styles.choices}>{[pair.a, pair.b].map(w => <Pressable key={w.id} accessibilityRole="button" onPress={() => setWrong(w)} style={styles.choice}>
        <Text style={styles.arabicSmall}>{w.arabic}</Text><Text style={styles.meta}>{ltr(w.gloss)}</Text></Pressable>)}</View>
    </> : <>
      <Text style={styles.text}>What did you mix {kept!.arabic} up with?</Text>
      {similar.length > 0 && <Text style={styles.section}>Sounds or looks like {kept!.arabic}</Text>}
      {similar.map(w => option(w.lemma_id, w.lemma_ar, w.gloss_en ?? ""))}
      <View style={styles.search}>
        <TextInput accessibilityLabel="Find the other word" value={query} onChangeText={setQuery} onSubmitEditing={search}
          placeholder="Meaning, Arabic or sound (saida)" placeholderTextColor={colors.textSecondary} returnKeyType="search" style={styles.input} />
        <Pressable accessibilityRole="button" disabled={busy} onPress={search} style={styles.searchButton}>
          {busy ? <ActivityIndicator color={colors.accent} /> : <Text style={styles.link}>Search</Text>}
        </Pressable>
      </View>
      {results?.length === 0 && <Text style={styles.meta}>No matches</Text>}
      {results?.filter(w => w.id !== kept!.id && w.id !== wrong.id).map(w => option(w.id, w.arabic, w.gloss))}
    </>}
    <Pressable accessibilityRole="button" onPress={onCancel} style={styles.action}><Text style={styles.link}>Cancel</Text></Pressable>
    {!!error && <Text accessibilityRole="alert" style={styles.error}>{error}</Text>}
  </View>;
}
const styles = StyleSheet.create({
  box: { marginTop: 12 }, text: { color: colors.text, fontSize: 15, lineHeight: 23 }, meta: { color: colors.textSecondary, fontSize: 12, lineHeight: 18 },
  section: { color: colors.textSecondary, fontSize: 12, fontWeight: "600", marginTop: 14 },
  choices: { flexDirection: "row", gap: 12, marginTop: 10 },
  choice: { flex: 1, minHeight: 62, borderWidth: 1, borderColor: colors.border, borderRadius: 8, alignItems: "center", justifyContent: "center", padding: 6 },
  arabicSmall: { ...arabicText(25, 40), color: colors.arabic, writingDirection: "rtl" },
  option: { minHeight: 48, flexDirection: "row", alignItems: "center", gap: 12, flexWrap: "wrap" },
  search: { flexDirection: "row", gap: 12, marginTop: 10 },
  input: { flex: 1, minHeight: 44, paddingHorizontal: 10, color: colors.text, borderWidth: 1, borderColor: colors.border, borderRadius: 6 },
  searchButton: { minHeight: 44, minWidth: 64, alignItems: "center", justifyContent: "center" },
  action: { minHeight: 44, justifyContent: "center" }, link: { color: colors.accent, fontSize: 15 }, error: { color: colors.missed, marginTop: 10 },
});
