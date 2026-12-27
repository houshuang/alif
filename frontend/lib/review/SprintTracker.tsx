import React, { createContext, useCallback, useContext, useState } from "react";
import { AppState, Modal, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { useFocusEffect } from "expo-router";
import { getSprintProgress } from "../api";
import { netStatus } from "../net-status";
import { syncEvents } from "../sync-events";
import { colors } from "../theme";
import { netWords, sprintLabels, sprintPercent } from "../sprint";
import type { SprintProgress } from "../types";

type Snapshot = { data: SprintProgress; stale: boolean };
const SprintContext = createContext<Snapshot | null>(null);

// One request per sync, independent of card rendering. Never hold up practice.
export function SprintProvider({ children }: { children: React.ReactNode }) {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  useFocusEffect(useCallback(() => {
    let sequence = 0;
    const stale = () => setSnapshot(prev => prev && { ...prev, stale: true });
    const refresh = () => {
      const id = ++sequence;
      if (!netStatus.isOnline) { stale(); return; }
      getSprintProgress().then(data => {
        if (sequence === id) setSnapshot(data ? { data, stale: false } : null);
      }).catch(() => { if (sequence === id) stale(); });
    };
    refresh();
    const synced = syncEvents.on("synced", refresh);
    const undo = syncEvents.on("reviewUndone", refresh);
    const network = netStatus.subscribe(refresh);
    const app = AppState.addEventListener("change", state => {
      if (state === "active") refresh();
    });
    const timer = setInterval(() => {
      if (AppState.currentState === "active") refresh();
    }, 5 * 60_000);
    return () => {
      ++sequence;
      clearInterval(timer);
      app.remove();
      synced();
      undo();
      network();
    };
  }, []));
  return <SprintContext.Provider value={snapshot}>{children}</SprintContext.Provider>;
}

function Meter({ done, target, tint }: { done: number; target: number; tint: string }) {
  return <View style={styles.track}>
    <View style={{ width: sprintPercent(done, target), height: 3, backgroundColor: tint }} />
  </View>;
}

export function SprintStrip() {
  const snapshot = useContext(SprintContext);
  const [open, setOpen] = useState(false);
  if (!snapshot) return null;
  const { data: d, stale } = snapshot;
  const { deadline, pace, delta, remaining } = sprintLabels(d);
  const tint = stale ? colors.textSecondary : delta < 0 ? colors.confused : colors.gotIt;
  const counts = [
    { label: "Today", done: d.today, net: d.net_today, target: d.daily_goal },
    { label: "Week", done: d.week, net: d.net_week, target: d.weekly_goal },
  ];
  const known = d.known.toLocaleString("en-US");
  const goal = d.goal.toLocaleString("en-US");
  return (
    <View style={styles.wrapper}>
      <Pressable testID="sprint-tracker" accessibilityRole="button"
        accessibilityLabel={`Sprint details. ${stale ? "Last synced." : ""} ${d.today} of ${d.daily_goal} sentence cards today, ${d.week} of ${d.weekly_goal} this week. Net known words today ${netWords(d.net_today)}, this week ${netWords(d.net_week)}. ${known} of ${goal} words by ${deadline}. ${pace}.`}
        onPress={() => setOpen(true)}>
        <View style={styles.gains}>
          {counts.map(({ label, net }) => (
            <View key={label} style={styles.gain}>
              <Text style={[styles.number, { color: stale || !net ? colors.textSecondary : net > 0 ? colors.gotIt : colors.confused }]}>{netWords(net)}</Text>
              <Text style={styles.label}>net known {label === "Week" ? "this week" : "today"}</Text>
            </View>
          ))}
        </View>
        <View style={styles.strip}>
          {counts.map(({ label, done, target }) => (
            <View key={label} style={styles.column}>
              <Text style={styles.label}>{label}</Text>
              <Text style={styles.number}>{done}<Text style={styles.label}> / {target}</Text></Text>
              <Meter done={done} target={target} tint={done >= target ? colors.gotIt : colors.accent} />
            </View>
          ))}
          <View style={[styles.column, { flex: 1.8 }]}>
            <Text style={styles.label}>{deadline} · <Text style={{ color: tint }}>{stale ? "Last sync" : pace}</Text></Text>
            <Text style={styles.number}>{known}<Text style={styles.label}> / {goal} known</Text></Text>
            <Meter done={d.known - d.starting_known} target={d.goal - d.starting_known} tint={tint} />
          </View>
        </View>
      </Pressable>
      <Modal visible={open} animationType="fade" transparent onRequestClose={() => setOpen(false)}>
        <View style={styles.overlay}>
          <Pressable style={StyleSheet.absoluteFill} onPress={() => setOpen(false)} accessibilityLabel="Dismiss" />
          <View style={styles.panel} accessibilityViewIsModal>
            <ScrollView>
              <Text style={styles.title}>{goal} words by {deadline}</Text>
              {stale && <Text style={styles.note}>Showing the last synced counts.</Text>}
              <Text style={[styles.status, { color: tint }]}>{pace}</Text>
              <Text style={styles.body}>{known} known · {d.pace_known.toLocaleString("en-US")} needed by now</Text>
              <Meter done={d.known - d.starting_known} target={d.goal - d.starting_known} tint={tint} />
              <Text style={styles.note}>Started at {d.starting_known.toLocaleString("en-US")}. {remaining
                ? `${remaining} to go, about ${d.needed_per_day} net per day including today.`
                : "You’ve reached your vocabulary goal."}</Text>
              <Text style={styles.body}>Net known words · {netWords(d.net_today)} today · {netWords(d.net_week)} this week</Text>
              <Text style={styles.note}>Change since midnight UTC today and Monday, including recoveries and losses. A dash means the starting count is unavailable.</Text>
              <Text style={styles.heading}>Sentence cards</Text>
              {counts.map(({ label, done, target }) => (
                <View key={label}>
                  <Text style={styles.body}>{label === "Week" ? "Mon–Sun" : label}   {done} / {target} · {done >= target ? "Complete" : `${target - done} left`}</Text>
                  <Meter done={done} target={target} tint={done >= target ? colors.gotIt : colors.accent} />
                </View>
              ))}
              <Text style={styles.note}>Each synced primary reading answer counts once. Counts reset at midnight UTC. Lapses lower the known total.</Text>
            </ScrollView>
            <Pressable style={styles.close} onPress={() => setOpen(false)} accessibilityRole="button">
              <Text style={styles.headingText}>Done</Text>
            </Pressable>
          </View>
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: { width: "100%", maxWidth: 500, alignSelf: "center" },
  gains: { flexDirection: "row", flexWrap: "wrap", gap: 8, paddingHorizontal: 6, marginTop: 8 },
  gain: { flexDirection: "row", alignItems: "center", gap: 5, flexGrow: 1 },
  strip: { flexDirection: "row", alignItems: "flex-end", gap: 14, paddingHorizontal: 6, paddingVertical: 5 },
  column: { flex: 1 },
  label: { color: "#b1b4cb", fontSize: 11, fontWeight: "500" },
  number: { color: colors.text, fontSize: 15, fontWeight: "700", fontVariant: ["tabular-nums"] },
  track: { backgroundColor: colors.surfaceLight, height: 3, borderRadius: 2, overflow: "hidden", marginTop: 4 },
  overlay: { flex: 1, backgroundColor: "#0009", justifyContent: "center", alignItems: "center", padding: 20 },
  panel: { width: "100%", maxWidth: 400, maxHeight: "90%", padding: 22, backgroundColor: colors.surface, borderRadius: 20 },
  title: { fontSize: 21, fontWeight: "700", color: colors.text },
  status: { marginTop: 12, fontSize: 17, fontWeight: "600" },
  body: { marginTop: 10, fontSize: 15, lineHeight: 21, color: colors.text },
  note: { marginTop: 10, fontSize: 13, lineHeight: 19, color: "#b1b4cb" },
  heading: { fontSize: 17, marginTop: 20, fontWeight: "600", color: colors.text },
  close: { marginTop: 18, padding: 13, backgroundColor: colors.surfaceLight, borderRadius: 12 },
  headingText: { fontSize: 16, fontWeight: "600", textAlign: "center", color: colors.targetWord },
});
