import { SprintProvider, SprintStrip } from "../lib/review/SprintTracker";
import { useState, useCallback, useEffect } from "react";
import {
  View,
  Text,
  ScrollView,
  StyleSheet,
  ActivityIndicator,
  Pressable,
  Modal,
  FlatList,
} from "react-native";
import { useFocusEffect, useRouter } from "expo-router";
import { colors, fontFamily } from "../lib/theme";
import { getAnalytics, getBookFrequency, getBookFrequencyWords, getDeepAnalytics } from "../lib/api";
import type { Analytics, BookFrequencyBand, BookFrequencyProgress, BookFrequencyState, BookFrequencyWord, DeepAnalytics, AcquisitionPipeline, BookCoverage, ComprehensionBreakdown, DailyGoal, DebtBreakdown, FrequencyCoreProgress, GraduatedWord, IntroducedBySource, IntroducedWordDetail, InsightsData, RecoveryStatus, StateTransitions, ProgressBenchmarks } from "../lib/types";
import { IntroducedWordsTable } from "../lib/IntroducedWordsTable";
import { GraduatedWordsTable } from "../lib/GraduatedWordsTable";

export default function StatsScreen() {
  const [analytics, setAnalytics] = useState<Analytics | null>(null);
  const [deepAnalytics, setDeepAnalytics] = useState<DeepAnalytics | null>(null);
  const [bookFrequency, setBookFrequency] = useState<BookFrequencyProgress | null>(null);
  const [loading, setLoading] = useState(true);

  useFocusEffect(
    useCallback(() => {
      loadAnalytics();
    }, [])
  );

  async function loadAnalytics() {
    setLoading(true);
    try {
      // Load basic analytics first so the page renders fast
      const [data, book] = await Promise.all([
        getAnalytics(),
        getBookFrequency().catch(() => null),
      ]);
      setAnalytics(data);
      setBookFrequency(book);
      setLoading(false);
      // Then load deep analytics in background
      const deep = await getDeepAnalytics().catch(() => null);
      setDeepAnalytics(deep);
    } catch (e) {
      console.warn("Failed to load analytics:", e);
      setLoading(false);
    }
  }

  if (loading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator size="large" color={colors.accent} />
      </View>
    );
  }

  if (!analytics) {
    return (
      <View style={styles.centered}>
        <Text style={styles.errorText}>Failed to load stats</Text>
        <Pressable style={styles.retryButton} onPress={loadAnalytics}>
          <Text style={styles.retryText}>Retry</Text>
        </Pressable>
      </View>
    );
  }

  const { stats, pace, cefr, daily_history } = analytics;

  return (
    <View style={{ flex: 1, backgroundColor: colors.bg }}>
    <ScrollView style={styles.container} contentContainerStyle={styles.content}>
      <Text style={styles.title}>Your Progress</Text>

      {/* ═══ SECTION 1: TODAY ═══ */}
      <SectionHeader label="Today" />
      <SprintProvider><SprintStrip /></SprintProvider>

      <TodayHeroCard
        comprehension={analytics.comprehension_today}
        graduated={analytics.graduated_today}
        introduced={analytics.introduced_today}
        introducedWords={analytics.introduced_words_today}
        calibration={analytics.calibration_signal}
        reviewsToday={stats.reviews_today}
        dueToday={stats.due_today}
        fsrsReviewedToday={stats.fsrs_reviewed_today || 0}
        streak={pace.current_streak}
        transitionsToday={deepAnalytics?.transitions_today}
        retentionPct={deepAnalytics?.retention_7d?.retention_pct ?? null}
        dailyGoal={analytics.daily_goal}
      />

      {analytics.recovery?.active && (
        <RecoveryCard recovery={analytics.recovery} />
      )}

      {analytics.debt && analytics.debt.fsrs_due_total > 0 && (
        <DebtCard debt={analytics.debt} recovery={analytics.recovery ?? null} />
      )}

      {/* ═══ SECTION 2: VOCABULARY ═══ */}
      <SectionHeader label="Vocabulary" />

      <WordLifecycleFunnel
        encountered={stats.encountered}
        acquiring={stats.acquiring}
        learning={stats.learning}
        known={stats.known}
        lapsed={stats.lapsed}
        weeklyKnown={deepAnalytics?.transitions_7d?.learning_to_known ?? 0}
        weeklyLearning={deepAnalytics?.transitions_7d?.new_to_learning ?? 0}
        netPerDay={pace.words_per_day_7d}
        retentionPct={deepAnalytics?.retention_7d?.retention_pct ?? null}
        flowHistory={deepAnalytics?.acquisition_pipeline?.flow_history}
        benchmarks={analytics.benchmarks}
      />

      {/* Book races (e.g. Momo): token-weighted live coverage */}
      {deepAnalytics?.book_coverage?.map((book) => (
        <BookCoverageCard key={book.title} book={book} />
      ))}

      {bookFrequency?.active ? (
        <BookFrequencyCard data={bookFrequency} />
      ) : (
        analytics.frequency_core && <FrequencyCoreCard data={analytics.frequency_core} />
      )}

      {analytics.quran_core && (
        <FrequencyCoreCard
          data={analytics.quran_core}
          title="Quran Core"
          subtitleSuffix="of the Quran"
          gapTitle="Next Quran introduction candidates"
        />
      )}

      {/* Acquisition Pipeline */}
      {deepAnalytics?.acquisition_pipeline && (
        <AcquisitionPipelineCard pipeline={deepAnalytics.acquisition_pipeline} insights={deepAnalytics?.insights} />
      )}

      {/* ═══ SECTION 3: PROGRESS ═══ */}
      <SectionHeader label="Progress" />

      {/* Activity Chart (14-day reviews + words_learned overlay) */}
      {daily_history.length > 0 && (
        <View style={styles.historyCard}>
          <Text style={styles.sectionTitle}>Recent Activity</Text>
          <View style={styles.chartArea}>
            {daily_history.slice(-14).map((day) => {
              const last14 = daily_history.slice(-14);
              const maxReviews = Math.max(...last14.map((d) => d.reviews));
              const maxBacklog = Math.max(...last14.map((d) => d.due_backlog ?? 0));
              const height = maxReviews > 0
                ? Math.max((day.reviews / maxReviews) * 80, 4)
                : 4;
              const learnedH = day.words_learned > 0 && maxReviews > 0
                ? Math.max((day.words_learned / maxReviews) * 80, 3)
                : 0;
              // Due-backlog burndown marker, zoomed to the window's min–max
              // range. Scaled against zero the daily net change (±3% of a
              // ~1,100-word backlog) moved the dot ~2px and the line read as
              // flat even while the learner was gaining ~35 words/day.
              const backlogVals = last14
                .map((d) => d.due_backlog)
                .filter((v): v is number => v != null);
              const minBacklog = backlogVals.length > 0 ? Math.min(...backlogVals) : 0;
              const backlogH = day.due_backlog != null && backlogVals.length > 0
                ? maxBacklog > minBacklog
                  ? ((day.due_backlog - minBacklog) / (maxBacklog - minBacklog)) * 70 + 5
                  : 40
                : null;
              return (
                <View key={day.date} style={styles.barContainer}>
                  <View
                    style={[
                      styles.bar,
                      { height, backgroundColor: colors.accent },
                    ]}
                  />
                  {learnedH > 0 && (
                    <View
                      style={[
                        styles.barOverlay,
                        { height: learnedH, backgroundColor: colors.stateKnown },
                      ]}
                    />
                  )}
                  {backlogH != null && (
                    <View style={[styles.backlogDot, { bottom: 17 + backlogH }]} />
                  )}
                  <Text style={styles.barLabel}>{day.date.slice(8)}</Text>
                </View>
              );
            })}
          </View>
          <View style={styles.historyLegend}>
            <Text style={styles.legendText}>
              Last {Math.min(daily_history.length, 14)} days
            </Text>
            <View style={{ flexDirection: "row", gap: 8 }}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 3 }}>
                <View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: colors.accent }} />
                <Text style={styles.legendText}>reviews</Text>
              </View>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 3 }}>
                <View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: colors.stateKnown }} />
                <Text style={styles.legendText}>new known</Text>
              </View>
              {daily_history.slice(-14).some((d) => d.due_backlog != null) && (
                <View style={{ flexDirection: "row", alignItems: "center", gap: 3 }}>
                  <View style={{ width: 6, height: 6, borderRadius: 3, backgroundColor: colors.missed }} />
                  <Text style={styles.legendText}>due backlog</Text>
                </View>
              )}
            </View>
          </View>
          {(() => {
            // Numeric burndown readout: the zoomed dot line shows shape, this
            // shows magnitude — current backlog and the net change over the
            // last ~week of days that have data.
            const withBacklog = daily_history
              .slice(-14)
              .filter((d) => d.due_backlog != null);
            if (withBacklog.length < 2) return null;
            const latest = withBacklog[withBacklog.length - 1].due_backlog as number;
            const ref = withBacklog[Math.max(0, withBacklog.length - 8)];
            const delta = latest - (ref.due_backlog as number);
            const refDay = ref.date.slice(5).replace("-", "/");
            return (
              <Text style={[styles.legendText, { marginTop: 4 }]}>
                Due backlog now {latest.toLocaleString()} ·{" "}
                <Text style={{ color: delta <= 0 ? colors.stateKnown : colors.missed }}>
                  {delta <= 0 ? "" : "+"}{delta.toLocaleString()}
                </Text>{" "}
                since {refDay}
              </Text>
            );
          })()}
        </View>
      )}

      {/* Learning Pace with 30d values */}
      <View style={styles.paceCard}>
        <Text style={styles.sectionTitle}>Learning Pace</Text>
        <View style={styles.paceGrid}>
          <View style={styles.paceItem}>
            <Text style={styles.paceValue}>{Math.round(pace.words_per_day_7d * 10) / 10}</Text>
            <Text style={styles.paceLabel}>new known/day (7d)</Text>
          </View>
          <View style={styles.paceItem}>
            <Text style={styles.paceValue}>{Math.round(pace.words_per_day_30d * 10) / 10}</Text>
            <Text style={styles.paceLabel}>new known/day (30d)</Text>
          </View>
          <View style={styles.paceItem}>
            <Text style={styles.paceValue}>{Math.round(pace.reviews_per_day_7d)}</Text>
            <Text style={styles.paceLabel}>reviews/day (7d)</Text>
          </View>
          <View style={styles.paceItem}>
            <Text style={styles.paceValue}>{Math.round(pace.reviews_per_day_30d)}</Text>
            <Text style={styles.paceLabel}>reviews/day (30d)</Text>
          </View>
          <View style={styles.paceItem}>
            <Text style={styles.paceValue}>{pace.current_streak}</Text>
            <Text style={styles.paceLabel}>streak</Text>
          </View>
          {pace.longest_streak > pace.current_streak && (
            <View style={styles.paceItem}>
              <Text style={styles.paceValue}>{pace.longest_streak}</Text>
              <Text style={styles.paceLabel}>best</Text>
            </View>
          )}
          {pace.accuracy_7d !== null && (
            <View style={styles.paceItem}>
              <Text style={[styles.paceValue, {
                color: pace.accuracy_7d >= 80 ? colors.good : pace.accuracy_7d >= 60 ? colors.accent : colors.missed,
              }]}>{pace.accuracy_7d}%</Text>
              <Text style={styles.paceLabel}>7d acc.</Text>
            </View>
          )}
          <View style={styles.paceItem}>
            <Text style={styles.paceValue}>{pace.total_study_days}</Text>
            <Text style={styles.paceLabel}>total days</Text>
          </View>
          {stats.total_reviews > 0 && (
            <View style={styles.paceItem}>
              <Text style={styles.paceValue}>{stats.total_reviews}</Text>
              <Text style={styles.paceLabel}>total reviews</Text>
            </View>
          )}
          {(analytics.total_words_reviewed_alltime ?? 0) > 0 && (
            <View style={styles.paceItem}>
              <Text style={styles.paceValue}>
                {Math.round((analytics.total_words_reviewed_alltime ?? 0) / 200)}
              </Text>
              <Text style={styles.paceLabel}>pages read</Text>
            </View>
          )}
          {(analytics.total_words_reviewed_7d ?? 0) > 0 && (
            <View style={styles.paceItem}>
              <Text style={styles.paceValue}>
                {Math.round((analytics.total_words_reviewed_7d ?? 0) / 200)}
              </Text>
              <Text style={styles.paceLabel}>this week</Text>
            </View>
          )}
          {(analytics.unique_words_recognized_7d ?? 0) > 0 && (() => {
            const current = analytics.unique_words_recognized_7d ?? 0;
            const prior = analytics.unique_words_recognized_prior_7d ?? 0;
            const delta = current - prior;
            return (
              <View style={styles.paceItem}>
                <Text style={styles.paceValue}>{current}</Text>
                <Text style={styles.paceLabel}>
                  recognized
                  {delta !== 0 && prior > 0 && (
                    <Text style={{ color: delta > 0 ? colors.good : colors.missed }}>
                      {" "}{delta > 0 ? "+" : ""}{delta}
                    </Text>
                  )}
                </Text>
              </View>
            );
          })()}
        </View>
      </View>

      {/* Transitions: 7d and 30d side-by-side */}
      {deepAnalytics && (
        <TransitionsSection t7={deepAnalytics.transitions_7d} t30={deepAnalytics.transitions_30d} />
      )}

      {/* Retention: 7d and 30d */}
      {deepAnalytics && (
        <RetentionSection r7={deepAnalytics.retention_7d} r30={deepAnalytics.retention_30d} />
      )}

      {/* Comprehension: 7d and 30d side-by-side */}
      {deepAnalytics && (
        <ComprehensionSection data={deepAnalytics} />
      )}

      {/* ═══ SECTION 4: SESSIONS ═══ */}
      {deepAnalytics && deepAnalytics.recent_sessions.length > 0 && (
        <>
          <SectionHeader label="Sessions" />
          <SessionHistoryCard sessions={deepAnalytics.recent_sessions} />
        </>
      )}

      {/* ═══ SECTION 5: DEEP DIVE ═══ */}
      {deepAnalytics && (
        <>
          <SectionHeader label="Deep Dive" />
          <VocabularyHealthSection data={deepAnalytics} />
          {deepAnalytics.insights && (
            <InsightsCard insights={deepAnalytics.insights} />
          )}
          {deepAnalytics.struggling_words.length > 0 && (
            <StrugglingWordsSection words={deepAnalytics.struggling_words} />
          )}
          <RootProgressSection data={deepAnalytics.root_coverage} />
        </>
      )}
    </ScrollView>
    </View>
  );
}

// --- Section Header ---

function SectionHeader({ label }: { label: string }) {
  return (
    <View style={styles.sectionHeaderWrap}>
      <Text style={styles.sectionHeaderText}>{label}</Text>
    </View>
  );
}

// --- New Components ---

function WordLifecycleFunnel({
  encountered, acquiring, learning, known, lapsed,
  weeklyKnown, weeklyLearning, netPerDay, retentionPct, flowHistory,
  benchmarks,
}: {
  encountered: number; acquiring: number; learning: number; known: number; lapsed: number;
  weeklyKnown: number; weeklyLearning: number; netPerDay: number;
  retentionPct: number | null;
  flowHistory?: Array<{ date: string; entered: number; box_1_in: number; box_2_in: number; box_3_in: number; graduated: number }>;
  benchmarks?: ProgressBenchmarks | null;
}) {
  const stages = [
    { label: "Seen", count: encountered, color: colors.stateEncountered },
    { label: "Acq", count: acquiring, color: colors.stateAcquiring },
    { label: "Learn", count: learning, color: colors.stateLearning },
    { label: "Known", count: known, color: colors.good },
  ];

  // Compute flow rates from pipeline history
  let enteringPerDay = 0;
  let graduatingPerDay = 0;
  if (flowHistory?.length) {
    enteringPerDay = flowHistory.reduce((s, d) => s + d.entered, 0) / flowHistory.length;
    graduatingPerDay = flowHistory.reduce((s, d) => s + d.graduated, 0) / flowHistory.length;
  }

  // Hero trend text
  const trendParts: string[] = [];
  if (weeklyKnown > 0) trendParts.push(`+${weeklyKnown} this week`);
  if (netPerDay > 0) trendParts.push(`+${Math.round(netPerDay * 10) / 10}/day`);
  const trendText = trendParts.join(" \u00b7 ");

  if (stages.every(s => s.count === 0)) return null;

  return (
    <View style={styles.funnelCard}>
      {/* Hero: known words count */}
      <View style={vocStyles.hero}>
        <Text style={vocStyles.heroNum}>{known}</Text>
        <View>
          <Text style={vocStyles.heroLabel}>known words</Text>
          {trendText ? <Text style={vocStyles.heroTrend}>{trendText}</Text> : null}
        </View>
      </View>

      {/* Proportional flow strip */}
      <View style={vocStyles.flowStrip}>
        {stages.map((s, i) => (
          <View
            key={s.label}
            style={{
              flex: Math.max(s.count, 1),
              backgroundColor: s.color + "25",
              height: 8,
              borderTopLeftRadius: i === 0 ? 4 : 0,
              borderBottomLeftRadius: i === 0 ? 4 : 0,
              borderTopRightRadius: i === stages.length - 1 ? 4 : 0,
              borderBottomRightRadius: i === stages.length - 1 ? 4 : 0,
            }}
          />
        ))}
      </View>
      <View style={vocStyles.flowLabels}>
        {stages.map(s => (
          <View key={s.label} style={vocStyles.flowLabelItem}>
            <Text style={[vocStyles.flowCount, { color: s.color }]}>{s.count}</Text>
            <Text style={vocStyles.flowName}>{s.label}</Text>
          </View>
        ))}
      </View>

      {/* Flow rates */}
      {(enteringPerDay > 0 || graduatingPerDay > 0) && (
        <View style={vocStyles.flowRates}>
          {enteringPerDay > 0 && (
            <Text style={[vocStyles.flowRateText, { color: colors.stateAcquiring }]}>
              {"\u2192"} {enteringPerDay.toFixed(0)}/d intro
            </Text>
          )}
          {graduatingPerDay > 0 && (
            <Text style={[vocStyles.flowRateText, { color: colors.good }]}>
              {"\u2192"} {graduatingPerDay.toFixed(0)}/d grad
            </Text>
          )}
          <Text style={[vocStyles.flowRateText, { color: colors.textSecondary, opacity: 0.5 }]}>
            stab{"\u2265"}21d
          </Text>
        </View>
      )}

      {/* Detail cells: Acquiring + Learning */}
      <View style={vocStyles.sparkRow}>
        <View style={[vocStyles.sparkCell, { borderTopColor: colors.stateAcquiring + "60" }]}>
          <Text style={[vocStyles.sparkVal, { color: colors.stateAcquiring }]}>{acquiring}</Text>
          <Text style={vocStyles.sparkLabel}>Acquiring</Text>
        </View>
        <View style={[vocStyles.sparkCell, { borderTopColor: colors.stateLearning + "60" }]}>
          <Text style={[vocStyles.sparkVal, { color: colors.stateLearning }]}>{learning}</Text>
          <Text style={vocStyles.sparkLabel}>Learning</Text>
          {weeklyLearning > 0 && (
            <Text style={[vocStyles.sparkDelta, { color: colors.stateLearning }]}>+{weeklyLearning}/wk</Text>
          )}
        </View>
      </View>

      {/* Bottom chips */}
      <View style={vocStyles.chips}>
        {lapsed > 0 && (
          <View style={vocStyles.chip}>
            <Text style={vocStyles.chipLabel}>Lapsed</Text>
            <Text style={[vocStyles.chipVal, { color: colors.missed }]}>{lapsed}</Text>
          </View>
        )}
        <View style={vocStyles.chip}>
          <Text style={vocStyles.chipLabel}>Retention</Text>
          <Text style={vocStyles.chipVal}>
            {retentionPct != null && retentionPct > 0 ? `${Math.round(retentionPct)}%` : "\u2014"}
          </Text>
        </View>
        {benchmarks && benchmarks.total_roots > 0 && (
          <View style={vocStyles.chip}>
            <Text style={vocStyles.chipLabel}>Roots</Text>
            <Text style={vocStyles.chipVal}>{benchmarks.total_roots}</Text>
          </View>
        )}
      </View>

      {/* Textbook comparisons */}
      {benchmarks && benchmarks.textbooks.length > 0 && (
        <View style={{ marginTop: 12, gap: 10 }}>
          <Text style={{ fontSize: 11, color: colors.textSecondary, fontWeight: "600", textTransform: "uppercase", letterSpacing: 0.5 }}>
            Textbook Comparison
          </Text>
          {benchmarks.textbooks.map((tb) => (
            <View key={tb.name} style={{ gap: 3 }}>
              <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "baseline" }}>
                <Text style={{ fontSize: 13, color: colors.text, fontWeight: "600" }}>{tb.name}</Text>
                <Text style={{ fontSize: 12, color: colors.accent, fontWeight: "700" }}>{tb.coverage_pct}%</Text>
              </View>
              <View style={{ height: 4, borderRadius: 2, backgroundColor: colors.surfaceLight }}>
                <View style={{ height: "100%", borderRadius: 2, width: `${Math.min(tb.coverage_pct, 100)}%`, backgroundColor: colors.accent }} />
              </View>
              <Text style={{ fontSize: 10, color: colors.textSecondary }}>{tb.known_count}/{tb.total_words} — {tb.description}</Text>
            </View>
          ))}
        </View>
      )}

      {/* Quran progress */}
      {benchmarks?.quran && benchmarks.quran.verses_studied > 0 && (
        <View style={{ marginTop: 12, paddingTop: 12, borderTopWidth: 1, borderTopColor: "#d4a05620", gap: 6 }}>
          <Text style={{ fontSize: 11, color: "#d4a056", fontWeight: "600", textTransform: "uppercase", letterSpacing: 0.5 }}>
            Quran
          </Text>
          <View style={{ flexDirection: "row", gap: 16 }}>
            <View>
              <Text style={{ fontSize: 20, color: "#d4a056", fontWeight: "700" }}>{benchmarks.quran.verses_studied}</Text>
              <Text style={{ fontSize: 10, color: colors.textSecondary }}>verses</Text>
            </View>
            <View>
              <Text style={{ fontSize: 20, color: colors.good, fontWeight: "700" }}>{benchmarks.quran.unique_words_in_studied ?? 0}</Text>
              <Text style={{ fontSize: 10, color: colors.textSecondary }}>mastered</Text>
            </View>
            <View style={{ flex: 1, justifyContent: "center" }}>
              {benchmarks.quran.current_surah ? (
                <Text style={{ fontSize: 11, color: colors.textSecondary }}>
                  At <Text style={{ color: "#d4a056" }}>{benchmarks.quran.current_surah.split(" (")[0]}</Text> ayah {benchmarks.quran.current_ayah ?? 0}
                </Text>
              ) : null}
            </View>
          </View>
        </View>
      )}

      {/* Milestones (compact) */}
      <View style={{ marginTop: 12, paddingTop: 12, borderTopWidth: 1, borderTopColor: colors.border + "30", gap: 6 }}>
        <Text style={{ fontSize: 11, color: colors.textSecondary, fontWeight: "600", textTransform: "uppercase", letterSpacing: 0.5 }}>
          Milestones
        </Text>
        {[
          { label: "1,000 words", done: known + learning >= 1000 },
          { label: "500 roots", done: (benchmarks?.total_roots ?? 0) >= 500 },
          { label: "Madinah Bk 1 > 70%", done: benchmarks?.textbooks.some((t) => t.name.includes("Madinah") && t.coverage_pct >= 70) ?? false },
          { label: "Al-Fatihah mastered", done: (benchmarks?.quran?.unique_words_in_studied ?? 0) >= 7 },
          { label: "2,000 words", done: known + learning >= 2000 },
          { label: "Madinah Bk 1 > 90%", done: benchmarks?.textbooks.some((t) => t.name.includes("Madinah") && t.coverage_pct >= 90) ?? false },
        ].map((m, i) => (
          <View key={i} style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
            <Text style={{ fontSize: 14, color: m.done ? colors.good : colors.textSecondary + "40" }}>{m.done ? "\u2713" : "\u25CB"}</Text>
            <Text style={{ fontSize: 12, color: m.done ? colors.text : colors.textSecondary + "60", textDecorationLine: m.done ? "none" : "none" }}>{m.label}</Text>
          </View>
        ))}
      </View>
    </View>
  );
}

function FrequencyCoreCard({
  data,
  title = "High-Frequency Core",
  subtitleSuffix,
  gapTitle = "Next core introduction candidates",
}: {
  data: FrequencyCoreProgress;
  title?: string;
  subtitleSuffix?: string;
  gapTitle?: string;
}) {
  // Headline auto-advances: smallest band still under 95% learned, falling back
  // to the largest available band when every smaller tier is near-complete.
  const sortedBands = [...data.bands].sort((a, b) => a.top_n - b.top_n);
  const focusBand =
    sortedBands.find((b) => b.coverage_pct < 95) ??
    sortedBands[sortedBands.length - 1];
  // Collapse completed leading tiers into one "✓" summary; show the frontier
  // tier onward in full per-band detail. A tier is complete once there's nothing
  // left to learn or import in it — no words needing intro and none missing.
  // Lapsed words (already learned, just due for review) don't block completion.
  const bandComplete = (b: (typeof sortedBands)[number]) =>
    b.not_introduced_count === 0 && b.unmapped_count === 0;
  const frontierIdx = sortedBands.findIndex((b) => !bandComplete(b));
  const completedSummary =
    frontierIdx === -1
      ? sortedBands[sortedBands.length - 1]
      : frontierIdx > 0
      ? sortedBands[frontierIdx - 1]
      : null;
  const detailBands = frontierIdx === -1 ? [] : sortedBands.slice(frontierIdx);
  const gaps = data.next_gaps.slice(0, 6);

  if (!focusBand) return null;

  const trustedCount = focusBand.high_confidence_count + focusBand.medium_confidence_count;
  const confidencePct = Math.round((trustedCount / Math.max(focusBand.total_count, 1)) * 1000) / 10;

  return (
    <View style={styles.freqCoreCard}>
      <View style={styles.freqCoreHeader}>
        <View style={{ flex: 1 }}>
          <Text style={styles.freqCoreTitle}>{title}</Text>
          <Text style={styles.freqCoreSubtitle}>
            top {focusBand.top_n}{subtitleSuffix ? ` ${subtitleSuffix}` : ""}: {focusBand.learned_count} learned · {focusBand.not_introduced_count} need intro
          </Text>
        </View>
        <View style={styles.freqCoreBadge}>
          <Text style={styles.freqCoreBadgePct}>{focusBand.coverage_pct}%</Text>
          <Text style={styles.freqCoreBadgeLabel}>learned</Text>
        </View>
      </View>

      <View style={styles.freqCoreMetricGrid}>
        <FrequencyCoreMetric value={focusBand.learned_count} label="learned" color={colors.good} />
        <FrequencyCoreMetric value={focusBand.introduced_count} label="introduced" color={colors.accent} />
        <FrequencyCoreMetric value={focusBand.not_introduced_count} label="need intro" color={colors.noIdea} />
        <FrequencyCoreMetric value={focusBand.unmapped_count} label="missing" color={colors.missed} />
      </View>

      <View style={styles.freqCoreConfidence}>
        <View>
          <Text style={styles.freqCoreConfidenceTitle}>Source confidence</Text>
          <Text style={styles.freqCoreConfidenceSub}>{trustedCount}/{focusBand.total_count} trusted · {confidencePct}%</Text>
        </View>
        <View style={styles.freqCoreConfidenceChips}>
          <ConfidenceChip label="high" value={focusBand.high_confidence_count} color={colors.good} />
          <ConfidenceChip label="med" value={focusBand.medium_confidence_count} color={colors.accent} />
          <ConfidenceChip label="low" value={focusBand.low_confidence_count} color={colors.missed} />
        </View>
      </View>

      <View style={styles.freqCoreBands}>
        {completedSummary && (
          <View style={styles.freqCoreBand}>
            <View style={styles.freqCoreBandTop}>
              <Text style={[styles.freqCoreBandLabel, { color: colors.good }]}>
                ✓ Top {completedSummary.top_n.toLocaleString()} complete
              </Text>
              <Text style={styles.freqCoreBandCount}>
                {completedSummary.learned_count.toLocaleString()} learned
                {completedSummary.total_count - completedSummary.learned_count > 0
                  ? ` · ${completedSummary.total_count - completedSummary.learned_count} in review`
                  : ""}
              </Text>
            </View>
            <View style={styles.freqCoreTrack}>
              <View style={[styles.freqCoreLearnedFill, { width: "100%" }]} />
            </View>
          </View>
        )}
        {detailBands.map((band) => {
          const learnedPct = Math.min(band.coverage_pct, 100);
          const introducedPct = Math.min((band.introduced_count / Math.max(band.total_count, 1)) * 100, 100);
          const missingPct = Math.min((band.unmapped_count / Math.max(band.total_count, 1)) * 100, 100);
          return (
            <View key={band.top_n} style={styles.freqCoreBand}>
              <View style={styles.freqCoreBandTop}>
                <Text style={styles.freqCoreBandLabel}>Top {band.top_n}</Text>
                <Text style={styles.freqCoreBandCount}>
                  {band.learned_count} learned · {band.not_introduced_count} need intro
                  {band.unmapped_count > 0 ? ` · ${band.unmapped_count} missing` : ""}
                </Text>
              </View>
              <View style={styles.freqCoreTrack}>
                <View style={[styles.freqCoreIntroducedFill, { width: `${introducedPct}%` }]} />
                <View style={[styles.freqCoreLearnedFill, { width: `${learnedPct}%` }]} />
                {missingPct > 0 && (
                  <View style={[styles.freqCoreMissingFill, { width: `${missingPct}%` }]} />
                )}
              </View>
              <Text style={styles.freqCoreBandQuality}>
                {band.high_confidence_count} high · {band.medium_confidence_count} medium · {band.low_confidence_count} low confidence
              </Text>
            </View>
          );
        })}
      </View>

      {gaps.length > 0 && (
        <View style={styles.freqCoreGaps}>
          <Text style={styles.freqCoreGapTitle}>{gapTitle}</Text>
          {gaps.map((gap) => (
            <View key={`${gap.core_rank}-${gap.display_form}`} style={styles.freqCoreGapRow}>
              <Text style={styles.freqCoreGapRank}>#{gap.core_rank}</Text>
              <Text style={styles.freqCoreGapWord}>{gap.display_form}</Text>
              <Text style={styles.freqCoreGapGloss} numberOfLines={1}>
                {gap.gloss_en || gap.status.replace(/_/g, " ")}
              </Text>
              <Text style={styles.freqCoreGapStatus}>
                {frequencyCoreGapLabel(gap)}
              </Text>
            </View>
          ))}
        </View>
      )}
    </View>
  );
}

const BOOK_FREQUENCY_CARD_BANDS = 4;

const BOOK_FREQUENCY_STATES: { key: BookFrequencyState; label: string; color: string }[] = [
  { key: "firm", label: "firm", color: colors.good },
  { key: "in_review", label: "in review", color: colors.stateAcquiring },
  { key: "acquiring", label: "acquiring", color: colors.confused },
  { key: "suspended", label: "suspended", color: colors.missed },
  { key: "not_started", label: "not started", color: colors.textSecondary },
  { key: "not_in_alif", label: "not in Alif", color: colors.listening },
];

const BOOK_FREQUENCY_STATE_BY_KEY = Object.fromEntries(
  BOOK_FREQUENCY_STATES.map((s) => [s.key, s])
) as Record<BookFrequencyState, (typeof BOOK_FREQUENCY_STATES)[number]>;

function bookBandLabel(band: BookFrequencyBand) {
  return `${band.from_rank.toLocaleString()}–${band.to_rank.toLocaleString()}`;
}

function BookFrequencyCard({ data }: { data: BookFrequencyProgress }) {
  const [openBand, setOpenBand] = useState<BookFrequencyBand | null>(null);
  const bands = data.bands.slice(0, BOOK_FREQUENCY_CARD_BANDS);

  return (
    <View style={styles.freqCoreCard}>
      <Text style={[styles.freqCoreTitle, { marginBottom: 14 }]}>Book Frequency</Text>
      <View style={styles.freqCoreBands}>
        {bands.map((band) => (
          <Pressable
            key={band.to_rank}
            style={styles.bookFreqBand}
            onPress={() => setOpenBand(band)}
            accessibilityRole="button"
            accessibilityLabel={`Words ${bookBandLabel(band)}`}
          >
            <View style={styles.freqCoreBandTop}>
              <Text style={styles.freqCoreBandLabel}>{bookBandLabel(band)}</Text>
              <Text style={styles.bookFreqPct}>{band.firm_pct}%</Text>
            </View>
            <View style={styles.bookFreqTrack}>
              {BOOK_FREQUENCY_STATES.map((s) =>
                band[s.key] > 0 ? (
                  <View key={s.key} style={{ flex: band[s.key], backgroundColor: s.color }} />
                ) : null
              )}
            </View>
            <View style={styles.bookFreqLegend}>
              {BOOK_FREQUENCY_STATES.map((s) =>
                band[s.key] > 0 ? (
                  <View key={s.key} style={styles.bookFreqLegendItem}>
                    <View style={[styles.bookFreqDot, { backgroundColor: s.color }]} />
                    <Text style={styles.bookFreqLegendText}>
                      {band[s.key].toLocaleString()} {s.label}
                    </Text>
                  </View>
                ) : null
              )}
            </View>
          </Pressable>
        ))}
      </View>
      {openBand && <BookFrequencyBandModal band={openBand} onClose={() => setOpenBand(null)} />}
    </View>
  );
}

function BookFrequencyBandModal({ band, onClose }: { band: BookFrequencyBand; onClose: () => void }) {
  const router = useRouter();
  const [words, setWords] = useState<BookFrequencyWord[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    getBookFrequencyWords(band.from_rank, band.to_rank)
      .then((res) => {
        if (!cancelled) setWords(res.words);
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, [band.from_rank, band.to_rank]);

  return (
    <Modal visible transparent animationType="fade" onRequestClose={onClose}>
      <Pressable style={styles.bookFreqBackdrop} onPress={onClose}>
        <Pressable style={styles.bookFreqSheet} onPress={() => {}}>
          <View style={styles.bookFreqSheetHeader}>
            <Text style={styles.freqCoreTitle}>{bookBandLabel(band)}</Text>
            <Pressable onPress={onClose} hitSlop={12} accessibilityRole="button" accessibilityLabel="Close">
              <Text style={styles.bookFreqClose}>✕</Text>
            </Pressable>
          </View>
          {failed ? (
            <Text style={styles.bookFreqStatus}>Failed to load</Text>
          ) : words === null ? (
            <ActivityIndicator style={{ marginVertical: 24 }} color={colors.accent} />
          ) : (
            <FlatList
              data={words}
              keyExtractor={(w) => String(w.rank)}
              initialNumToRender={20}
              renderItem={({ item }) => {
                const state = BOOK_FREQUENCY_STATE_BY_KEY[item.state];
                const lemmaId = item.lemma_id;
                return (
                  <Pressable
                    style={styles.bookFreqWordRow}
                    disabled={lemmaId == null}
                    onPress={() => {
                      onClose();
                      router.push(`/word/${lemmaId}`);
                    }}
                  >
                    <Text style={styles.bookFreqWordAr}>{item.lemma_ar}</Text>
                    <Text style={styles.bookFreqWordGloss} numberOfLines={1}>
                      {item.gloss_en ?? ""}
                    </Text>
                    <Text style={[styles.bookFreqWordState, { color: state.color }]}>{state.label}</Text>
                  </Pressable>
                );
              }}
            />
          )}
        </Pressable>
      </Pressable>
    </Modal>
  );
}

function FrequencyCoreMetric({ value, label, color }: { value: number; label: string; color: string }) {
  return (
    <View style={[styles.freqCoreMetric, { borderLeftColor: color }]}>
      <Text style={[styles.freqCoreMetricValue, { color }]}>{value}</Text>
      <Text style={styles.freqCoreMetricLabel}>{label}</Text>
    </View>
  );
}

function ConfidenceChip({ value, label, color }: { value: number; label: string; color: string }) {
  return (
    <View style={styles.freqCoreConfidenceChip}>
      <Text style={[styles.freqCoreConfidenceValue, { color }]}>{value}</Text>
      <Text style={styles.freqCoreConfidenceLabel}>{label}</Text>
    </View>
  );
}

function frequencyCoreGapLabel(gap: FrequencyCoreProgress["next_gaps"][number]) {
  if (gap.gap_status === "needs_manual_review") return "auto retry";
  if (!gap.lemma_id || gap.status === "missing_from_db" || gap.gap_status === "unmapped") {
    return "missing";
  }
  if (gap.status === "acquiring") return "introduced";
  if (gap.status === "encountered") return "seen only";
  if (gap.status === "lapsed") return "lapsed";
  if (gap.status === "new") return "need intro";
  return (gap.gap_status || gap.status).replace(/_/g, " ");
}

function KnownWordsGrowth({
  history, known,
}: {
  history: { date: string; words_learned: number; cumulative_known: number }[];
  known: number;
}) {
  const today = new Date();
  const weekAgo = new Date(today);
  weekAgo.setDate(weekAgo.getDate() - 7);
  const monthAgo = new Date(today);
  monthAgo.setDate(monthAgo.getDate() - 30);
  const weekStr = weekAgo.toISOString().slice(0, 10);
  const monthStr = monthAgo.toISOString().slice(0, 10);

  let weekDelta = 0;
  let monthDelta = 0;
  for (const day of history) {
    if (day.date >= weekStr) weekDelta += day.words_learned;
    if (day.date >= monthStr) monthDelta += day.words_learned;
  }

  // Use current state count, not cumulative (which never decreases even when words lapse)
  const latest = known;

  return (
    <View style={styles.growthCard}>
      <Text style={styles.growthNumber}>{latest}</Text>
      <Text style={styles.growthLabel}>known words</Text>
      <Text style={styles.growthSubtitle}>FSRS stability {"\u2265"} 21 days</Text>
      <View style={styles.growthDeltas}>
        {weekDelta > 0 && (
          <View style={styles.growthDelta}>
            <Text style={[styles.growthDeltaText, { color: colors.good }]}>+{weekDelta}</Text>
            <Text style={styles.growthDeltaPeriod}>this week</Text>
          </View>
        )}
        {monthDelta > 0 && (
          <View style={styles.growthDelta}>
            <Text style={[styles.growthDeltaText, { color: colors.good }]}>+{monthDelta}</Text>
            <Text style={styles.growthDeltaPeriod}>this month</Text>
          </View>
        )}
      </View>
    </View>
  );
}

function InsightsCard({ insights }: { insights: InsightsData }) {
  const tiles: { big: string; label: string; context?: string }[] = [];

  if (insights.avg_encounters_to_graduation != null) {
    const cmp = insights.avg_encounters_to_graduation <= 12 ? "efficient" : "above avg";
    tiles.push({ big: `~${insights.avg_encounters_to_graduation}`, label: "reviews to graduate", context: `Research says 8-12 · ${cmp}` });
  }
  if (insights.graduation_rate_pct != null) {
    tiles.push({ big: `${insights.graduation_rate_pct}%`, label: "graduated", context: `${100 - insights.graduation_rate_pct}% still acquiring` });
  }
  if (insights.dark_horse_root) {
    const r = insights.dark_horse_root;
    tiles.push({ big: r.root, label: "untapped root", context: `${r.known}/${r.total} known · ${r.meaning || ""}` });
  }
  if (insights.total_review_cards > 0) {
    const storyContext = insights.total_passage_cards > 0
      ? ` · ${insights.total_passage_cards} stories`
      : "";
    tiles.push({
      big: `${insights.total_review_cards}`,
      label: "reading cards",
      context: `${insights.total_arabic_words_read} Arabic words · ${insights.total_word_reviews} word reviews${storyContext}`,
    });
  }
  const fc = insights.forgetting_forecast;
  if (fc && fc.skip_7d > 0) {
    tiles.push({ big: `${fc.skip_7d}`, label: "would lapse in 7d", context: `1d: ${fc.skip_1d} · 3d: ${fc.skip_3d}` });
  }

  if (tiles.length === 0) return null;

  return (
    <View style={styles.deepCard}>
      <Text style={styles.sectionTitle}>Insights</Text>
      <View style={styles.insightsGrid}>
        {tiles.map((t, i) => (
          <View key={i} style={styles.insightTile}>
            <Text style={styles.insightBig}>{t.big}</Text>
            <Text style={styles.insightLabel}>{t.label}</Text>
            {t.context && <Text style={styles.insightContext}>{t.context}</Text>}
          </View>
        ))}
      </View>
    </View>
  );
}

function TransitionsSection({ t7, t30 }: { t7: StateTransitions; t30: StateTransitions }) {
  const has7d = t7.new_to_learning + t7.learning_to_known + t7.known_to_lapsed > 0;
  const has30d = t30.new_to_learning + t30.learning_to_known + t30.known_to_lapsed > 0;
  if (!has7d && !has30d) return null;

  const renderRow = (label: string, t: StateTransitions) => {
    const items: { text: string; color: string }[] = [];
    if (t.learning_to_known > 0) items.push({ text: `+${t.learning_to_known} promoted`, color: colors.good });
    if (t.new_to_learning > 0) items.push({ text: `+${t.new_to_learning} learning`, color: colors.accent });
    if (t.known_to_lapsed > 0) items.push({ text: `${t.known_to_lapsed} lapsed`, color: colors.missed });
    if (items.length === 0) return null;
    return (
      <View style={styles.velocityRow}>
        <Text style={styles.velocityPeriod}>{label}</Text>
        <View style={styles.velocityItems}>
          {items.map((it, i) => (
            <Text key={i} style={[styles.velocityItem, { color: it.color }]}>{it.text}</Text>
          ))}
        </View>
      </View>
    );
  };

  return (
    <View style={styles.deepCard}>
      <Text style={styles.sectionTitle}>Transitions</Text>
      {has7d && renderRow("7 days", t7)}
      {has30d && renderRow("30 days", t30)}
    </View>
  );
}

function RetentionSection({ r7, r30 }: { r7: DeepAnalytics["retention_7d"]; r30: DeepAnalytics["retention_30d"] }) {
  if (r7.retention_pct === null && r30.retention_pct === null) return null;

  const renderRetention = (label: string, r: typeof r7) => {
    if (r.retention_pct === null) return null;
    return (
      <View style={styles.retentionRow}>
        <Text style={styles.retentionLabel}>{label}</Text>
        <Text style={[styles.retentionValue, {
          color: r.retention_pct >= 80 ? colors.good : r.retention_pct >= 60 ? colors.accent : colors.missed,
        }]}>{r.retention_pct}%</Text>
        <Text style={styles.retentionDetail}>({r.correct_reviews}/{r.total_reviews})</Text>
      </View>
    );
  };

  return (
    <View style={styles.deepCard}>
      <Text style={styles.sectionTitle}>Retention</Text>
      {renderRetention("7-day", r7)}
      {renderRetention("30-day", r30)}
    </View>
  );
}

// --- Deep Analytics Components ---

const STABILITY_COLORS: Record<string, string> = {
  "<1h": "#e74c3c", "1h-12h": "#e67e22", "12h-1d": "#f39c12",
  "1-3d": "#f1c40f", "3-7d": "#2ecc71", "7-30d": "#27ae60", "30d+": "#1abc9c",
};

function VocabularyHealthSection({ data }: { data: DeepAnalytics }) {
  const buckets = data.stability_distribution;
  const total = buckets.reduce((s, b) => s + b.count, 0);
  if (total === 0) return null;

  const solid = buckets.filter(b => (b.min_days ?? 0) >= 7).reduce((s, b) => s + b.count, 0);
  const growing = buckets.filter(b => (b.min_days ?? 0) >= 1 && (b.max_days ?? Infinity) < 7).reduce((s, b) => s + b.count, 0);
  const fragile = buckets.filter(b => (b.max_days ?? Infinity) <= 1).reduce((s, b) => s + b.count, 0);

  return (
    <View style={styles.deepCard}>
      <Text style={styles.sectionTitle}>Vocabulary Health</Text>
      <View style={styles.stabilityBar}>
        {buckets.map((b) => {
          if (b.count === 0) return null;
          const pct = (b.count / total) * 100;
          return (
            <View key={b.label} style={[styles.stabilitySegment, { width: `${Math.max(pct, 2)}%`, backgroundColor: STABILITY_COLORS[b.label] || colors.border }]} />
          );
        })}
      </View>
      <View style={styles.stabilityLegend}>
        {solid > 0 && <Text style={[styles.stabilityLabel, { color: "#27ae60" }]}>{solid} solid</Text>}
        {growing > 0 && <Text style={[styles.stabilityLabel, { color: "#f1c40f" }]}>{growing} growing</Text>}
        {fragile > 0 && <Text style={[styles.stabilityLabel, { color: "#e74c3c" }]}>{fragile} fragile</Text>}
      </View>
      <View style={styles.stabilityDetail}>
        {buckets.filter(b => b.count > 0).map((b) => (
          <View key={b.label} style={styles.stabilityDetailRow}>
            <View style={[styles.stabilityDot, { backgroundColor: STABILITY_COLORS[b.label] }]} />
            <Text style={styles.stabilityDetailLabel}>{b.label}</Text>
            <Text style={styles.stabilityDetailCount}>{b.count}</Text>
          </View>
        ))}
      </View>
    </View>
  );
}

function ComprehensionSection({ data }: { data: DeepAnalytics }) {
  const c7 = data.comprehension_7d;
  const c30 = data.comprehension_30d;
  if (c7.total === 0 && c30.total === 0) return null;

  const renderBar = (label: string, c: ComprehensionBreakdown) => {
    if (c.total === 0) return null;
    const pctU = Math.round((c.understood / c.total) * 100);
    const pctP = Math.round((c.partial / c.total) * 100);
    const pctN = Math.round((c.no_idea / c.total) * 100);
    return (
      <View style={{ marginBottom: 12 }}>
        <Text style={styles.compPeriodLabel}>{label}</Text>
        <View style={styles.compBar}>
          {pctU > 0 && <View style={[styles.compSegment, { width: `${pctU}%`, backgroundColor: colors.good }]} />}
          {pctP > 0 && <View style={[styles.compSegment, { width: `${pctP}%`, backgroundColor: colors.accent }]} />}
          {pctN > 0 && <View style={[styles.compSegment, { width: `${pctN}%`, backgroundColor: colors.missed }]} />}
        </View>
        <View style={styles.compLegend}>
          <Text style={[styles.compLabel, { color: colors.good }]}>{pctU}%</Text>
          <Text style={[styles.compLabel, { color: colors.accent }]}>{pctP}%</Text>
          {pctN > 0 && <Text style={[styles.compLabel, { color: colors.missed }]}>{pctN}%</Text>}
          <Text style={styles.compTotal}>{c.total} reviews</Text>
        </View>
      </View>
    );
  };

  return (
    <View style={styles.deepCard}>
      <Text style={styles.sectionTitle}>Comprehension</Text>
      <View style={styles.compLegend}>
        <View style={{ flexDirection: "row", alignItems: "center", gap: 3 }}>
          <View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: colors.good }} />
          <Text style={styles.legendText}>understood</Text>
        </View>
        <View style={{ flexDirection: "row", alignItems: "center", gap: 3 }}>
          <View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: colors.accent }} />
          <Text style={styles.legendText}>partial</Text>
        </View>
        <View style={{ flexDirection: "row", alignItems: "center", gap: 3 }}>
          <View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: colors.missed }} />
          <Text style={styles.legendText}>no idea</Text>
        </View>
      </View>
      {renderBar("7-day", c7)}
      {renderBar("30-day", c30)}
    </View>
  );
}

function StrugglingWordsSection({ words }: { words: DeepAnalytics["struggling_words"] }) {
  const [expanded, setExpanded] = useState(false);
  const shown = expanded ? words : words.slice(0, 5);
  return (
    <View style={styles.deepCard}>
      <Text style={styles.sectionTitle}>Needs Re-introduction</Text>
      <Text style={styles.strugglingHint}>{words.length} words, 3+ attempts, no success</Text>
      {shown.map((w) => (
        <View key={w.lemma_id} style={styles.strugglingRow}>
          <Text style={styles.strugglingAr}>{w.lemma_ar}</Text>
          <Text style={styles.strugglingEn}>{w.gloss_en}</Text>
          <Text style={styles.strugglingSeen}>{w.times_seen}x</Text>
        </View>
      ))}
      {words.length > 5 && (
        <Pressable onPress={() => setExpanded(!expanded)}>
          <Text style={styles.showMoreText}>{expanded ? "Show less" : `Show all ${words.length}`}</Text>
        </Pressable>
      )}
    </View>
  );
}

function RootProgressSection({ data }: { data: DeepAnalytics["root_coverage"] }) {
  if (data.total_roots === 0) return null;
  const pct = Math.round((data.roots_with_known / data.total_roots) * 100);
  return (
    <View style={styles.deepCard}>
      <Text style={styles.sectionTitle}>Root Progress</Text>
      <View style={styles.rootProgressHeader}>
        <Text style={styles.rootProgressCount}>{data.roots_with_known}/{data.total_roots} roots</Text>
        <Text style={styles.rootProgressPct}>{pct}%</Text>
      </View>
      <View style={styles.rootProgressTrack}>
        <View style={[styles.rootProgressFill, { width: `${pct}%` }]} />
      </View>
      {data.roots_fully_mastered > 0 && (
        <Text style={styles.rootProgressDetail}>{data.roots_fully_mastered} fully mastered</Text>
      )}
      {data.top_partial_roots.length > 0 && (
        <View style={styles.partialRoots}>
          <Text style={styles.partialRootsTitle}>Growing roots</Text>
          {data.top_partial_roots.slice(0, 3).map((r, i) => (
            <View key={i} style={styles.partialRootRow}>
              <Text style={styles.partialRootAr}>{r.root}</Text>
              <Text style={styles.partialRootMeaning}>{r.root_meaning}</Text>
              <Text style={styles.partialRootCount}>{r.known}/{r.total}</Text>
            </View>
          ))}
        </View>
      )}
    </View>
  );
}

// --- Existing Components ---

function GoalProgressRow({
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
    <View style={styles.goalRow}>
      <View style={styles.goalRowTop}>
        <Text style={styles.goalLabel}>{label}</Text>
        <Text style={styles.goalValue}>
          {done}/{Math.max(target, done)} · {detail}
        </Text>
      </View>
      <View style={styles.goalTrack}>
        <View style={[styles.goalFill, { width, backgroundColor: color }]} />
      </View>
    </View>
  );
}

function RecoveryGateRow({
  label, value, limit, goal,
}: { label: string; value: number; limit: number; goal: string }) {
  const over = value >= limit;
  const pct = Math.min(100, (value / Math.max(limit, 1)) * 100);
  return (
    <View style={styles.goalRow}>
      <View style={styles.goalRowTop}>
        <Text style={styles.goalLabel}>{label}</Text>
        <Text style={[styles.goalValue, { color: over ? colors.missed : colors.good, fontWeight: "700" }]}>
          {value} · {goal}
        </Text>
      </View>
      <View style={styles.goalTrack}>
        <View style={[styles.goalFill, { width: `${pct}%`, backgroundColor: over ? colors.missed : colors.good }]} />
      </View>
    </View>
  );
}

function RecoveryCard({ recovery: r }: { recovery: RecoveryStatus }) {
  const cardsToAny = Math.max(0, r.reading_cards_for_any_intro - r.reading_cards_today);
  const budgetLine =
    r.intro_budget_today === 0
      ? cardsToAny > 0
        ? `0 intros today · ${cardsToAny} more reading cards to earn some`
        : "0 intros today · accuracy below 80%"
      : `${r.intro_budget_today} intros earned today (${Math.min(r.intros_used_today, r.intro_budget_today)} used)`;
  return (
    <View style={styles.recoveryCard}>
      <View style={styles.recoveryHeader}>
        <Text style={styles.recoveryTitle}>Recovery mode</Text>
        <Text style={styles.recoveryBadge}>backlog first</Text>
      </View>
      <Text style={styles.recoverySubtitle}>
        New-word intake stays throttled until every gate is back under its limit.
      </Text>
      <RecoveryGateRow
        label="Main review debt"
        value={r.main_fsrs_due}
        limit={r.main_fsrs_limit}
        goal={`exit < ${r.main_fsrs_limit}`}
      />
      <RecoveryGateRow
        label="Box 1 backlog"
        value={r.box1_actionable}
        limit={r.box1_trigger_limit}
        goal={`intros open < ${r.box1_trigger_limit}`}
      />
      <RecoveryGateRow
        label="Box 1 places in use"
        value={r.box1_reintro_load ?? r.box1_actionable}
        limit={r.box1_reintro_admission_limit}
        goal={`leech restarts open < ${r.box1_reintro_admission_limit}`}
      />
      <RecoveryGateRow
        label="Box 2 due"
        value={r.box2_due}
        limit={r.box2_limit}
        goal={`exit < ${r.box2_limit}`}
      />
      <Text style={styles.recoveryEarnin}>
        {budgetLine}
        {r.reading_cards_today > 0 && r.primary_accuracy_today != null
          ? ` · today ${r.reading_cards_today} cards at ${r.primary_accuracy_today}%`
          : r.reading_cards_today > 0
          ? ` · today ${r.reading_cards_today} cards`
          : ""}
      </Text>
    </View>
  );
}

function DebtCard({ debt, recovery }: { debt: DebtBreakdown; recovery: RecoveryStatus | null }) {
  const total = Math.max(debt.fsrs_due_total, 1);
  const trend = debt.trend_7d;
  const trendLabel =
    trend == null
      ? null
      : trend < -5
      ? `▼ ${Math.abs(trend)} this week`
      : trend > 5
      ? `▲ ${trend} this week`
      : "flat this week";
  const trendColor = trend == null ? colors.textSecondary : trend < -5 ? colors.good : trend > 5 ? colors.missed : colors.textSecondary;
  const toUnlock = recovery ? recovery.main_fsrs_due - recovery.main_fsrs_limit : null;
  return (
    <View style={styles.debtCard}>
      <View style={styles.recoveryHeader}>
        <Text style={styles.recoveryTitle}>Review debt</Text>
        {trendLabel && (
          <Text style={[styles.debtTrend, { color: trendColor, backgroundColor: trendColor + "18" }]}>
            {trendLabel}
          </Text>
        )}
      </View>
      <Text style={styles.recoverySubtitle}>
        {debt.urgent} fragile · {debt.mid + debt.mature} on longer intervals (slower decay, still ~75% recall when served)
      </Text>
      <View style={styles.bookBarTrack}>
        <View style={{ width: `${(debt.urgent / total) * 100}%`, backgroundColor: colors.missed }} />
        <View style={{ width: `${(debt.mid / total) * 100}%`, backgroundColor: colors.noIdea }} />
        <View style={{ width: `${(debt.mature / total) * 100}%`, backgroundColor: colors.accent }} />
      </View>
      <View style={styles.bookLegend}>
        <Text style={[styles.legendText, { color: colors.missed }]}>{debt.urgent} fragile</Text>
        <Text style={[styles.legendText, { color: colors.noIdea }]}>{debt.mid} mid</Text>
        <Text style={[styles.legendText, { color: colors.accent }]}>{debt.mature} at 30d+ intervals</Text>
      </View>
      <Text style={styles.debtDetail}>
        {debt.untouched_14d} due words not seen in 14+ days
        {toUnlock != null
          ? toUnlock > 0
            ? ` · ${toUnlock} above the ${recovery!.main_fsrs_limit} FSRS gate (one of the recovery gates above)`
            : ` · under the ${recovery!.main_fsrs_limit} FSRS gate ✓`
          : ""}
      </Text>
    </View>
  );
}

function BookCoverageCard({ book }: { book: BookCoverage }) {
  const total = Math.max(book.total_tokens, 1);
  const coveredW = (book.covered_tokens / total) * 100;
  const progressW = (book.in_progress_tokens / total) * 100;
  const gapW = (book.gap_tokens / total) * 100;
  const cohort = book.cohort;
  const cohortInBoxes = cohort ? cohort.box_1 + cohort.box_2 + cohort.box_3 : 0;
  const cohortDone = cohort ? cohort.learning + cohort.known : 0;
  const gaps = book.top_gaps.slice(0, 6);
  return (
    <View style={styles.freqCoreCard}>
      <View style={styles.freqCoreHeader}>
        <View style={{ flex: 1 }}>
          <Text style={styles.freqCoreTitle}>Reading {book.title}</Text>
          <Text style={styles.freqCoreSubtitle}>
            live token coverage · goal {"≥"}{Math.round(book.target_pct)}%
          </Text>
        </View>
        <View style={styles.freqCoreBadge}>
          <Text style={[styles.freqCoreBadgePct, { color: book.covered_pct >= book.target_pct ? colors.good : colors.accent }]}>
            {book.covered_pct}%
          </Text>
          <Text style={styles.freqCoreBadgeLabel}>readable now</Text>
        </View>
      </View>

      <View style={styles.bookBarTrack}>
        <View style={{ width: `${coveredW}%`, backgroundColor: colors.good }} />
        <View style={{ width: `${progressW}%`, backgroundColor: colors.accent }} />
        <View style={{ width: `${gapW}%`, backgroundColor: colors.noIdea }} />
        <View style={{ flex: 1, backgroundColor: colors.missed, opacity: 0.55 }} />
        <View style={[styles.bookTargetMark, { left: `${Math.min(book.target_pct, 100)}%` }]} />
      </View>
      <View style={styles.bookLegend}>
        <Text style={[styles.legendText, { color: colors.good }]}>{book.covered_pct}% readable</Text>
        <Text style={[styles.legendText, { color: colors.accent }]}>+{Math.round((book.in_progress_pct - book.covered_pct) * 10) / 10}% in training</Text>
        <Text style={styles.legendText}>{book.gap_tokens + book.unmapped_tokens} gap tokens</Text>
      </View>

      {cohort && cohort.total > 0 && (
        <View style={styles.bookCohort}>
          <Text style={styles.freqCoreGapTitle}>Book imports ({cohort.total} words)</Text>
          <Text style={styles.bookCohortText}>
            {cohortInBoxes} acquiring (Box {cohort.box_1}/{cohort.box_2}/{cohort.box_3})
            {" · "}{cohortDone} learned
            {cohort.suspended > 0 ? ` · ${cohort.suspended} suspended` : ""}
            {cohort.lapsed > 0 ? ` · ${cohort.lapsed} lapsed` : ""}
          </Text>
        </View>
      )}

      {gaps.length > 0 && (
        <View style={styles.freqCoreGaps}>
          <Text style={styles.freqCoreGapTitle}>Biggest remaining unlocks</Text>
          {gaps.map((gap) => (
            <View key={`${gap.display}-${gap.lemma_id ?? "u"}`} style={styles.freqCoreGapRow}>
              <Text style={styles.freqCoreGapRank}>{gap.tokens}{"×"}</Text>
              <Text style={styles.freqCoreGapWord}>{gap.display}</Text>
              <Text style={styles.freqCoreGapGloss} numberOfLines={1}>
                {gap.gloss_en || ""}
              </Text>
              <Text style={styles.freqCoreGapStatus}>
                {gap.status === "unmapped" ? "not in vocab" : "need intro"}
              </Text>
            </View>
          ))}
        </View>
      )}
    </View>
  );
}

function TodayHeroCard({
  comprehension, graduated, introduced, introducedWords, calibration, reviewsToday, dueToday, fsrsReviewedToday, streak, transitionsToday, retentionPct, dailyGoal,
}: {
  comprehension?: ComprehensionBreakdown; graduated?: GraduatedWord[]; introduced?: IntroducedBySource[]; introducedWords?: IntroducedWordDetail[];
  calibration?: string; reviewsToday: number; dueToday: number; fsrsReviewedToday: number; streak: number; transitionsToday?: StateTransitions; retentionPct?: number | null;
  dailyGoal?: DailyGoal | null;
}) {
  if (reviewsToday === 0 && dueToday === 0) return null;

  const total = comprehension?.total || 0;
  const understood = comprehension?.understood || 0;
  const partial = comprehension?.partial || 0;
  const noIdea = comprehension?.no_idea || 0;

  const calibLabel = { well_calibrated: "Well calibrated", too_easy: "Sentences may be too easy", too_hard: "Sentences may be too hard", not_enough_data: "Keep going..." }[calibration || "not_enough_data"] || "Keep going...";
  const calibColor = { well_calibrated: colors.good, too_easy: colors.accent, too_hard: colors.missed, not_enough_data: colors.textSecondary }[calibration || "not_enough_data"] || colors.textSecondary;

  const hasTransitions = transitionsToday && (transitionsToday.learning_to_known + transitionsToday.new_to_learning + transitionsToday.known_to_lapsed) > 0;

  return (
    <View style={styles.heroCard}>
      <View style={styles.heroTop}>
        <View>
          {total > 0 && <Text style={styles.heroSentenceCount}>{total} sentences</Text>}
          {streak >= 2 && <Text style={styles.heroStreak}>{streak}d streak</Text>}
        </View>
        <Text style={[styles.heroCalibrLabel, { color: calibColor }]}>{calibLabel}</Text>
      </View>

      <View style={styles.heroStatus}>
        <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
          <Text style={[styles.heroStatusText, { color: colors.good }]}>
            {fsrsReviewedToday > 0 ? `${fsrsReviewedToday} reviewed today` : reviewsToday > 0 ? `${reviewsToday} reviews` : "No reviews yet"}
          </Text>
          {retentionPct != null && (
            <Text style={[styles.heroStatusText, { color: retentionPct >= 90 ? colors.good : retentionPct >= 85 ? colors.accent : colors.missed }]}>
              {retentionPct}% retention
            </Text>
          )}
        </View>
      </View>

      {dailyGoal && (
        <View style={styles.dailyGoalBox}>
          <View style={styles.dailyGoalHeader}>
            <Text style={styles.dailyGoalTitle}>Daily target</Text>
            <Text style={[
              styles.dailyGoalPct,
              { color: dailyGoal.is_complete ? colors.good : colors.accent },
            ]}>
              {Math.round(dailyGoal.overall_pct)}%
            </Text>
          </View>
          <GoalProgressRow
            label="New words"
            done={dailyGoal.introduced_today}
            target={dailyGoal.new_words_target}
            pct={dailyGoal.new_words_pct}
            color={dailyGoal.intake_gated ? colors.textSecondary : colors.stateAcquiring}
            detail={
              dailyGoal.intake_gated && dailyGoal.new_words_target === 0
                ? "intake gated · recovery"
                : dailyGoal.intake_gated
                ? `${dailyGoal.introduced_remaining} left · reduced budget`
                : dailyGoal.introduced_remaining > 0
                ? `${dailyGoal.introduced_remaining} left`
                : "target hit"
            }
          />
          <GoalProgressRow
            label="Main review"
            done={dailyGoal.main_maintenance_done}
            target={dailyGoal.main_maintenance_target}
            pct={Math.min(100, (dailyGoal.main_maintenance_done / Math.max(dailyGoal.main_maintenance_target, 1)) * 100)}
            color={colors.good}
            detail={
              dailyGoal.main_maintenance_remaining > 0
                ? `${dailyGoal.main_maintenance_remaining} left`
                : "clear"
            }
          />
          {dailyGoal.slow_lane_budget > 0 && (
            <GoalProgressRow
              label="Rare words"
              done={dailyGoal.slow_lane_done}
              target={dailyGoal.slow_lane_budget}
              pct={Math.min(100, (dailyGoal.slow_lane_done / Math.max(dailyGoal.slow_lane_budget, 1)) * 100)}
              color={colors.textSecondary}
              detail={
                dailyGoal.slow_lane_remaining > 0
                  ? `${dailyGoal.slow_lane_remaining} left`
                  : "sample done"
              }
            />
          )}
        </View>
      )}

      {total > 0 && (
        <>
          <View style={styles.heroCompBar}>
            {understood > 0 && <View style={[styles.heroCompSeg, { flex: understood, backgroundColor: colors.good }]} />}
            {partial > 0 && <View style={[styles.heroCompSeg, { flex: partial, backgroundColor: colors.accent }]} />}
            {noIdea > 0 && <View style={[styles.heroCompSeg, { flex: noIdea, backgroundColor: colors.missed }]} />}
          </View>
          <View style={styles.heroCompLegend}>
            <Text style={[styles.heroCompLabel, { color: colors.good }]}>{understood} understood</Text>
            <Text style={[styles.heroCompLabel, { color: colors.accent }]}>{partial} partial</Text>
            {noIdea > 0 && <Text style={[styles.heroCompLabel, { color: colors.missed }]}>{noIdea} no idea</Text>}
          </View>
        </>
      )}

      {hasTransitions && (
        <View style={styles.heroTransitions}>
          {transitionsToday!.learning_to_known > 0 && <Text style={[styles.heroTransText, { color: colors.good }]}>+{transitionsToday!.learning_to_known} promoted</Text>}
          {transitionsToday!.new_to_learning > 0 && <Text style={[styles.heroTransText, { color: colors.accent }]}>+{transitionsToday!.new_to_learning} learning</Text>}
          {transitionsToday!.known_to_lapsed > 0 && <Text style={[styles.heroTransText, { color: colors.missed }]}>{transitionsToday!.known_to_lapsed} lapsed</Text>}
        </View>
      )}

      {graduated && graduated.length > 0 && (
        <View style={styles.heroGrads}>
          <GraduatedWordsTable words={graduated} />
        </View>
      )}

      {introducedWords && introducedWords.length > 0 ? (
        <View style={styles.heroGrads}>
          <IntroducedWordsTable words={introducedWords} />
        </View>
      ) : introduced && introduced.length > 0 && (() => {
        const total = introduced.reduce((s, i) => s + i.count, 0);
        return (
          <View style={styles.heroGrads}>
            <Text style={styles.heroGradsLabel}>{total} new {total === 1 ? "word" : "words"} started:</Text>
            <View style={styles.heroGradPills}>
              {introduced.map((i) => (
                <View key={i.source} style={styles.heroIntroPill}>
                  <Text style={styles.heroIntroText}>{i.source} {i.count}</Text>
                </View>
              ))}
            </View>
          </View>
        );
      })()}
    </View>
  );
}

function AcquisitionPipelineCard({ pipeline, insights }: { pipeline: AcquisitionPipeline; insights?: InsightsData }) {
  const total = pipeline.box_1_count + pipeline.box_2_count + pipeline.box_3_count;
  const [expanded, setExpanded] = useState(false);
  if (total === 0 && pipeline.recent_graduations.length === 0) return null;

  // Compute flow rates from history
  const hasFlow = pipeline.flow_history?.length > 0;
  let enteringPerDay = 0;
  let graduatingPerDay = 0;
  if (hasFlow) {
    const days = pipeline.flow_history.length;
    enteringPerDay = pipeline.flow_history.reduce((s, d) => s + d.entered, 0) / days;
    graduatingPerDay = pipeline.flow_history.reduce((s, d) => s + d.graduated, 0) / days;
  }
  const gradRate = insights?.graduation_rate_pct;
  const avgReviews = insights?.avg_encounters_to_graduation;
  const ratio = graduatingPerDay > 0 ? enteringPerDay / graduatingPerDay : 0;
  const isHealthy = ratio > 0 && ratio <= 3;

  const boxes = [
    { label: "Box 1", count: pipeline.box_1_count, due: pipeline.box_1_due ?? 0, interval: "4h", inToday: pipeline.box_1_in_today ?? 0 },
    { label: "Box 2", count: pipeline.box_2_count, due: pipeline.box_2_due ?? 0, interval: "1d", inToday: pipeline.box_2_in_today ?? 0 },
    { label: "Box 3", count: pipeline.box_3_count, due: pipeline.box_3_due ?? 0, interval: "3d", inToday: pipeline.box_3_in_today ?? 0 },
  ];
  const graduatedToday = pipeline.graduated_today ?? 0;

  return (
    <View style={styles.deepCard}>
      <Pressable style={styles.pipeTitleRow} onPress={() => setExpanded(!expanded)}>
        <Text style={styles.sectionTitle}>Acquisition Pipeline</Text>
        <Text style={pipeStyles.count}>{total} words</Text>
      </Pressable>

      {/* Pressure bar rows */}
      {boxes.map(box => {
        const pct = total > 0 ? (box.count / total) * 100 : 0;
        return (
          <View key={box.label} style={pipeStyles.boxRow}>
            <Text style={pipeStyles.boxLabel}>{box.label}</Text>
            <View style={pipeStyles.barBg}>
              <View style={[pipeStyles.barFill, { width: `${Math.max(pct, 8)}%` }]}>
                <Text style={pipeStyles.barNum}>{box.count}</Text>
              </View>
              <Text style={pipeStyles.barInterval}>{box.interval}</Text>
            </View>
            {box.inToday > 0 && (
              <Text style={[pipeStyles.boxDue, { color: colors.stateAcquiring }]}>+{box.inToday} today</Text>
            )}
            {box.due > 0 && <Text style={pipeStyles.boxDue}>{box.due} due</Text>}
          </View>
        );
      })}
      {graduatedToday > 0 && (
        <View style={pipeStyles.boxRow}>
          <Text style={pipeStyles.boxLabel}>Grad</Text>
          <View style={pipeStyles.barBg}>
            <View style={[pipeStyles.barFill, { width: "8%", backgroundColor: colors.good }]}>
              <Text style={pipeStyles.barNum}>{graduatedToday}</Text>
            </View>
            <Text style={pipeStyles.barInterval}>today</Text>
          </View>
        </View>
      )}

      {/* Throughput metrics */}
      <View style={pipeStyles.throughput}>
        {enteringPerDay > 0 && (
          <View style={pipeStyles.tpItem}>
            <Text style={[pipeStyles.tpVal, { color: colors.stateAcquiring }]}>{enteringPerDay.toFixed(1)}/d</Text>
            <Text style={pipeStyles.tpLabel}>Entering</Text>
          </View>
        )}
        {graduatingPerDay > 0 && (
          <View style={pipeStyles.tpItem}>
            <Text style={[pipeStyles.tpVal, { color: colors.good }]}>{graduatingPerDay.toFixed(1)}/d</Text>
            <Text style={pipeStyles.tpLabel}>Graduating</Text>
          </View>
        )}
        {gradRate != null && (
          <View style={pipeStyles.tpItem}>
            <Text style={pipeStyles.tpVal}>{Math.round(gradRate)}%</Text>
            <Text style={pipeStyles.tpLabel}>Grad Rate</Text>
          </View>
        )}
        {avgReviews != null && (
          <View style={pipeStyles.tpItem}>
            <Text style={pipeStyles.tpVal}>~{Math.round(avgReviews)}</Text>
            <Text style={pipeStyles.tpLabel}>To Grad</Text>
          </View>
        )}
      </View>

      {/* Balance bar */}
      {enteringPerDay > 0 && graduatingPerDay > 0 && (
        <>
          <View style={pipeStyles.balanceBar}>
            <View style={[pipeStyles.balanceSeg, { flex: enteringPerDay, backgroundColor: colors.stateAcquiring + "40" }]}>
              <Text style={[pipeStyles.balanceText, { color: colors.stateAcquiring }]}>
                {enteringPerDay.toFixed(0)} in
              </Text>
            </View>
            <View style={[pipeStyles.balanceSeg, { flex: graduatingPerDay, backgroundColor: colors.good + "40" }]}>
              <Text style={[pipeStyles.balanceText, { color: colors.good }]}>
                {graduatingPerDay.toFixed(0)} out
              </Text>
            </View>
          </View>
          <View style={pipeStyles.balanceLabels}>
            <Text style={pipeStyles.balanceLabelText}>entering</Text>
            <Text style={pipeStyles.balanceLabelText}>graduating</Text>
          </View>
        </>
      )}

      {/* Health banner */}
      {ratio > 0 && (
        <View style={[pipeStyles.healthBanner, { backgroundColor: (isHealthy ? colors.good : colors.missed) + "10" }]}>
          <View style={[pipeStyles.healthDot, { backgroundColor: isHealthy ? colors.good : colors.missed }]} />
          <Text style={[pipeStyles.healthText, { color: isHealthy ? colors.good : colors.missed }]}>
            {ratio.toFixed(0)}:1 ratio {"\u2014"} {isHealthy ? "pipeline balanced" : "pipeline building up"}
          </Text>
        </View>
      )}

      {/* 7-day flow chart: per-slot throughput per day */}
      {hasFlow && pipeline.flow_history.some(d => d.box_1_in > 0 || d.box_2_in > 0 || d.box_3_in > 0 || d.graduated > 0) && (() => {
        const slotMax = Math.max(
          ...pipeline.flow_history.map(d => Math.max(d.box_1_in, d.box_2_in, d.box_3_in, d.graduated)),
          1,
        );
        const slots: Array<{ key: "box_1_in" | "box_2_in" | "box_3_in" | "graduated"; label: string; color: string }> = [
          { key: "box_1_in", label: "→ Box 1", color: colors.stateEncountered },
          { key: "box_2_in", label: "→ Box 2", color: colors.stateAcquiring },
          { key: "box_3_in", label: "→ Box 3", color: colors.stateLearning },
          { key: "graduated", label: "Graduated", color: colors.good },
        ];
        return (
          <View style={pipeStyles.flowSection}>
            <Text style={pipeStyles.flowTitle}>7-day throughput per slot</Text>
            {slots.map(slot => (
              <View key={slot.key} style={{ marginBottom: 6 }}>
                <View style={{ flexDirection: "row", alignItems: "center", marginBottom: 2 }}>
                  <View style={[pipeStyles.flowLegendDot, { backgroundColor: slot.color }]} />
                  <Text style={pipeStyles.flowLegendText}>{slot.label}</Text>
                </View>
                <View style={pipeStyles.flowBars}>
                  {pipeline.flow_history.map((d, i) => {
                    const v = d[slot.key];
                    return (
                      <View key={i} style={pipeStyles.flowCol}>
                        <View style={[pipeStyles.flowBarGroup, { justifyContent: "flex-end" }]}>
                          <View style={[pipeStyles.flowBar, { height: v > 0 ? Math.max((v / slotMax) * 24, 3) : 2, backgroundColor: v > 0 ? slot.color : colors.border, width: 14 }]} />
                          {v > 0 && <Text style={{ fontSize: 9, color: colors.textSecondary, marginTop: 1 }}>{v}</Text>}
                        </View>
                        {slot.key === "graduated" && <Text style={pipeStyles.flowDayLabel}>{d.date}</Text>}
                      </View>
                    );
                  })}
                </View>
              </View>
            ))}
          </View>
        );
      })()}

      {/* Recent graduations */}
      {pipeline.recent_graduations.length > 0 && (
        <View style={pipeStyles.gradsSection}>
          <Text style={pipeStyles.gradsTitle}>Recently graduated</Text>
          <View style={pipeStyles.gradsList}>
            {pipeline.recent_graduations.slice(0, expanded ? 15 : 5).map((g) => (
              <View key={g.lemma_id} style={pipeStyles.gradPill}>
                <Text style={pipeStyles.gradAr}>{g.lemma_ar}</Text>
                <Text style={pipeStyles.gradTime}>{_relTime(g.graduated_at)}</Text>
              </View>
            ))}
          </View>
        </View>
      )}
    </View>
  );
}

function SessionHistoryCard({ sessions }: { sessions: DeepAnalytics["recent_sessions"] }) {
  return (
    <View style={styles.deepCard}>
      <Text style={styles.sectionTitle}>Recent Sessions</Text>
      {sessions.slice(0, 7).map((s) => {
        const total = Object.values(s.comprehension).reduce((a, b) => a + b, 0);
        const understood = s.comprehension.understood || 0;
        const partial = s.comprehension.partial || 0;
        const noIdea = s.comprehension.no_idea || 0;
        const avgSec = s.avg_response_ms ? (s.avg_response_ms / 1000).toFixed(0) : null;
        return (
          <View key={s.session_id} style={styles.sessRow}>
            <Text style={styles.sessTime}>{_relTime(s.reviewed_at)}</Text>
            <Text style={styles.sessCount}>{s.sentence_count}</Text>
            {total > 0 && (
              <View style={styles.sessMiniBar}>
                {understood > 0 && <View style={[styles.sessMiniSeg, { flex: understood, backgroundColor: colors.good }]} />}
                {partial > 0 && <View style={[styles.sessMiniSeg, { flex: partial, backgroundColor: colors.accent }]} />}
                {noIdea > 0 && <View style={[styles.sessMiniSeg, { flex: noIdea, backgroundColor: colors.missed }]} />}
              </View>
            )}
            {avgSec && <Text style={styles.sessAvg}>{avgSec}s</Text>}
          </View>
        );
      })}
    </View>
  );
}

function _relTime(iso: string): string {
  const now = Date.now();
  const then = new Date(iso).getTime();
  if (isNaN(then)) return iso;
  const diffMs = now - then;
  const mins = Math.floor(diffMs / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days === 1) return "yesterday";
  if (days < 7) return `${days}d ago`;
  return new Date(iso).toLocaleDateString();
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.bg },
  centered: { flex: 1, backgroundColor: colors.bg, alignItems: "center", justifyContent: "center" },
  content: { padding: 20, alignItems: "center" },
  title: { fontSize: 24, color: colors.text, fontWeight: "700", marginBottom: 20 },

  // Section Header
  sectionHeaderWrap: { width: "100%", maxWidth: 500, marginTop: 24, marginBottom: 12, paddingLeft: 4 },
  sectionHeaderText: { fontSize: 11, color: colors.textSecondary, fontWeight: "700", textTransform: "uppercase", letterSpacing: 1.5 },

  // Today Hero
  heroCard: { backgroundColor: colors.surface, borderRadius: 16, padding: 20, width: "100%", maxWidth: 500, marginBottom: 16 },
  heroTop: { flexDirection: "row", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 12 },
  heroSentenceCount: { fontSize: 18, color: colors.text, fontWeight: "700" },
  heroStreak: { fontSize: 13, color: colors.accent, fontWeight: "600", marginTop: 2 },
  heroCalibrLabel: { fontSize: 12, fontWeight: "600" },
  heroCompBar: { flexDirection: "row", height: 20, borderRadius: 10, overflow: "hidden", backgroundColor: colors.surfaceLight, marginBottom: 8 },
  heroCompSeg: { height: "100%" },
  heroCompLegend: { flexDirection: "row", justifyContent: "center", gap: 12, marginBottom: 4 },
  heroCompLabel: { fontSize: 12, fontWeight: "600" },
  heroTransitions: { flexDirection: "row", flexWrap: "wrap", gap: 10, marginTop: 10, paddingTop: 10, borderTopWidth: 1, borderTopColor: colors.border },
  heroTransText: { fontSize: 13, fontWeight: "600" },
  heroGrads: { marginTop: 10, paddingTop: 10, borderTopWidth: 1, borderTopColor: colors.border },
  heroGradsLabel: { fontSize: 12, color: colors.textSecondary, marginBottom: 6 },
  heroGradPills: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  heroGradPill: { backgroundColor: colors.good + "20", borderRadius: 8, paddingHorizontal: 10, paddingVertical: 4 },
  heroGradAr: { fontSize: 14, color: colors.good, fontWeight: "600" },
  heroIntroPill: { backgroundColor: colors.accent + "20", borderRadius: 8, paddingHorizontal: 10, paddingVertical: 4 },
  heroIntroText: { fontSize: 12, color: colors.accent, fontWeight: "600" },
  heroStatus: { marginTop: 6, marginBottom: 4 },
  heroProgressBar: { flexDirection: "row", height: 6, borderRadius: 3, overflow: "hidden", backgroundColor: colors.surfaceLight, marginBottom: 6 },
  heroProgressFill: { height: "100%", backgroundColor: colors.good, borderRadius: 3 },
  heroProgressLabels: { flexDirection: "row", justifyContent: "space-between" },
  heroStatusText: { fontSize: 13 },
  heroStatusDetail: { fontSize: 11, marginTop: 2 },
  dailyGoalBox: { marginTop: 10, marginBottom: 12, paddingTop: 10, borderTopWidth: 1, borderTopColor: colors.border },
  dailyGoalHeader: { flexDirection: "row", justifyContent: "space-between", alignItems: "baseline", marginBottom: 8 },
  dailyGoalTitle: { fontSize: 12, color: colors.textSecondary, fontWeight: "700", textTransform: "uppercase", letterSpacing: 0.8 },
  dailyGoalPct: { fontSize: 16, fontWeight: "800" },
  goalRow: { marginBottom: 8 },
  goalRowTop: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 4 },
  goalLabel: { fontSize: 12, color: colors.text, fontWeight: "600" },
  goalValue: { fontSize: 12, color: colors.textSecondary },
  goalTrack: { height: 6, borderRadius: 3, backgroundColor: colors.surfaceLight, overflow: "hidden" },
  goalFill: { height: "100%", borderRadius: 3 },
  recoveryCard: { backgroundColor: colors.surface, borderRadius: 16, padding: 20, width: "100%", maxWidth: 500, marginBottom: 16, borderLeftWidth: 3, borderLeftColor: colors.missed },
  recoveryHeader: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 4 },
  recoveryTitle: { fontSize: 16, color: colors.text, fontWeight: "700" },
  recoveryBadge: { fontSize: 10, color: colors.missed, fontWeight: "700", textTransform: "uppercase", letterSpacing: 0.5, backgroundColor: colors.missed + "18", borderRadius: 6, paddingHorizontal: 7, paddingVertical: 3, overflow: "hidden" },
  recoverySubtitle: { fontSize: 12, color: colors.textSecondary, marginBottom: 12 },
  recoveryEarnin: { fontSize: 11, color: colors.textSecondary, marginTop: 4 },
  backlogDot: { position: "absolute", width: 6, height: 6, borderRadius: 3, backgroundColor: colors.missed, alignSelf: "center", zIndex: 2 },
  debtCard: { backgroundColor: colors.surface, borderRadius: 16, padding: 20, width: "100%", maxWidth: 500, marginBottom: 16 },
  debtTrend: { fontSize: 11, fontWeight: "700", borderRadius: 6, paddingHorizontal: 7, paddingVertical: 3, overflow: "hidden" },
  debtDetail: { fontSize: 11, color: colors.textSecondary, marginTop: 4 },
  bookBarTrack: { flexDirection: "row", height: 10, borderRadius: 5, backgroundColor: colors.surfaceLight, overflow: "hidden", marginBottom: 6 },
  bookTargetMark: { position: "absolute", top: -2, bottom: -2, width: 2, backgroundColor: colors.text, opacity: 0.7 },
  bookLegend: { flexDirection: "row", justifyContent: "space-between", marginBottom: 10 },
  bookCohort: { paddingTop: 10, borderTopWidth: 1, borderTopColor: colors.border, gap: 4 },
  bookCohortText: { fontSize: 12, color: colors.text },

  // Word Lifecycle Funnel
  funnelCard: { backgroundColor: colors.surface, borderRadius: 16, padding: 20, width: "100%", maxWidth: 500, marginBottom: 16 },
  funnelPipeline: { flexDirection: "row", alignItems: "center", marginBottom: 8 },
  funnelArrow: { fontSize: 14, color: colors.textSecondary, marginHorizontal: 2 },
  funnelStage: { flex: 1, alignItems: "center", borderWidth: 1, borderRadius: 10, paddingVertical: 8, paddingHorizontal: 4 },
  funnelCount: { fontSize: 20, fontWeight: "700" },
  funnelLabel: { fontSize: 9, color: colors.textSecondary, textTransform: "uppercase", letterSpacing: 0.5, marginTop: 2 },
  funnelLapsed: { alignItems: "flex-end", marginBottom: 4 },
  funnelLapsedText: { fontSize: 12, fontWeight: "600" },
  funnelSummary: { fontSize: 12, color: colors.textSecondary, textAlign: "center", marginTop: 4 },

  // Frequency Core
  freqCoreCard: { backgroundColor: colors.surface, borderRadius: 16, padding: 20, width: "100%", maxWidth: 500, marginBottom: 16 },
  freqCoreHeader: { flexDirection: "row", justifyContent: "space-between", alignItems: "flex-start", gap: 12, marginBottom: 14 },
  freqCoreTitle: { fontSize: 18, color: colors.text, fontWeight: "600", marginBottom: 4 },
  freqCoreSubtitle: { fontSize: 12, color: colors.textSecondary },
  freqCoreBadge: { alignItems: "center", backgroundColor: colors.accent + "18", borderRadius: 10, paddingHorizontal: 10, paddingVertical: 7, minWidth: 78 },
  freqCoreBadgePct: { fontSize: 18, color: colors.accent, fontWeight: "800" },
  freqCoreBadgeLabel: { fontSize: 10, color: colors.textSecondary, marginTop: 1 },
  freqCoreMetricGrid: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginBottom: 12 },
  freqCoreMetric: { flexGrow: 1, flexBasis: "47%", minWidth: 120, backgroundColor: colors.surfaceLight, borderRadius: 8, borderLeftWidth: 3, paddingHorizontal: 10, paddingVertical: 8 },
  freqCoreMetricValue: { fontSize: 18, fontWeight: "800", lineHeight: 22 },
  freqCoreMetricLabel: { fontSize: 10, color: colors.textSecondary, textTransform: "uppercase", letterSpacing: 0.4, marginTop: 1 },
  freqCoreConfidence: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 10, paddingVertical: 10, borderTopWidth: 1, borderBottomWidth: 1, borderColor: colors.border, marginBottom: 12 },
  freqCoreConfidenceTitle: { fontSize: 12, color: colors.text, fontWeight: "700" },
  freqCoreConfidenceSub: { fontSize: 11, color: colors.textSecondary, marginTop: 2 },
  freqCoreConfidenceChips: { flexDirection: "row", gap: 6, flexShrink: 0 },
  freqCoreConfidenceChip: { alignItems: "center", minWidth: 38 },
  freqCoreConfidenceValue: { fontSize: 14, fontWeight: "800", lineHeight: 17 },
  freqCoreConfidenceLabel: { fontSize: 9, color: colors.textSecondary, marginTop: 1 },
  freqCoreBands: { gap: 12 },
  freqCoreBand: { gap: 4 },
  freqCoreBandTop: { flexDirection: "row", justifyContent: "space-between", alignItems: "baseline", gap: 8 },
  freqCoreBandLabel: { fontSize: 12, color: colors.text, fontWeight: "600" },
  freqCoreBandCount: { flexShrink: 1, fontSize: 12, color: colors.textSecondary, textAlign: "right" },
  freqCoreTrack: { height: 7, borderRadius: 4, backgroundColor: colors.surfaceLight, overflow: "hidden" },
  freqCoreIntroducedFill: { position: "absolute", left: 0, top: 0, bottom: 0, backgroundColor: colors.stateAcquiring + "45", borderRadius: 4 },
  freqCoreLearnedFill: { height: "100%", backgroundColor: colors.good, borderRadius: 4 },
  freqCoreMissingFill: { position: "absolute", right: 0, top: 0, bottom: 0, backgroundColor: colors.missed, opacity: 0.85 },
  freqCoreBandQuality: { fontSize: 10, color: colors.textSecondary, textAlign: "right" },
  bookFreqBand: { gap: 6, paddingVertical: 4 },
  bookFreqPct: { fontSize: 14, color: colors.good, fontWeight: "800" },
  bookFreqTrack: { flexDirection: "row", height: 9, borderRadius: 5, backgroundColor: colors.surfaceLight, overflow: "hidden" },
  bookFreqLegend: { flexDirection: "row", flexWrap: "wrap", columnGap: 10, rowGap: 2 },
  bookFreqLegendItem: { flexDirection: "row", alignItems: "center", gap: 4 },
  bookFreqDot: { width: 7, height: 7, borderRadius: 4 },
  bookFreqLegendText: { fontSize: 10, color: colors.textSecondary },
  bookFreqBackdrop: { flex: 1, backgroundColor: "rgba(0,0,0,0.6)", alignItems: "center", justifyContent: "center", padding: 16 },
  bookFreqSheet: { backgroundColor: colors.surface, borderRadius: 16, padding: 20, width: "100%", maxWidth: 500, maxHeight: "80%" },
  bookFreqSheetHeader: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 8 },
  bookFreqClose: { fontSize: 18, color: colors.textSecondary },
  bookFreqStatus: { fontSize: 14, color: colors.textSecondary, textAlign: "center", marginVertical: 24 },
  bookFreqWordRow: { flexDirection: "row", alignItems: "center", gap: 10, minHeight: 44, borderTopWidth: 1, borderTopColor: colors.border },
  bookFreqWordAr: { minWidth: 84, fontSize: 20, color: colors.arabic, fontFamily: fontFamily.arabic, textAlign: "right" },
  bookFreqWordGloss: { flex: 1, fontSize: 13, color: colors.textSecondary },
  bookFreqWordState: { fontSize: 11, fontWeight: "600" },
  freqCoreGaps: { marginTop: 14, paddingTop: 12, borderTopWidth: 1, borderTopColor: colors.border, gap: 6 },
  freqCoreGapTitle: { fontSize: 11, color: colors.textSecondary, fontWeight: "700", textTransform: "uppercase", letterSpacing: 0.6 },
  freqCoreGapRow: { flexDirection: "row", alignItems: "center", gap: 8, paddingVertical: 3 },
  freqCoreGapRank: { width: 42, fontSize: 11, color: colors.accent, fontWeight: "700" },
  freqCoreGapWord: { width: 62, fontSize: 15, color: colors.text, fontWeight: "700", textAlign: "right" },
  freqCoreGapGloss: { flex: 1, fontSize: 12, color: colors.textSecondary },
  freqCoreGapStatus: { fontSize: 10, color: colors.textSecondary, backgroundColor: colors.surfaceLight, borderRadius: 6, paddingHorizontal: 6, paddingVertical: 2, overflow: "hidden" },

  // CEFR Card
  cefrCard: { backgroundColor: colors.surface, borderRadius: 16, padding: 28, width: "100%", maxWidth: 500, alignItems: "center", marginBottom: 16 },
  cefrLevel: { fontSize: 42, color: colors.accent, fontWeight: "800" },
  cefrLabel: { fontSize: 14, color: colors.textSecondary, marginTop: 2, textTransform: "uppercase", letterSpacing: 1 },
  cefrCoverage: { fontSize: 13, color: colors.good, fontWeight: "600", marginTop: 6 },
  cefrMeta: { flexDirection: "row", flexWrap: "wrap", gap: 6, columnGap: 16, marginTop: 12 },
  cefrDetail: { fontSize: 13, color: colors.textSecondary },
  cefrPrediction: { fontSize: 12, color: colors.accent, flexBasis: "100%" },
  coverageBar: { width: "100%", marginTop: 16 },
  coverageTrack: { height: 8, backgroundColor: colors.surfaceLight, borderRadius: 4, overflow: "hidden", flexDirection: "row" },
  coverageFill: { height: "100%", backgroundColor: colors.accent },
  coverageFillAcquiring: { height: "100%", backgroundColor: colors.stateAcquiring, opacity: 0.5 },
  coverageLabel: { fontSize: 12, color: colors.textSecondary, marginTop: 6, textAlign: "center" },

  // Known Words Growth
  growthCard: { backgroundColor: colors.surface, borderRadius: 16, padding: 24, width: "100%", maxWidth: 500, alignItems: "center", marginBottom: 16 },
  growthNumber: { fontSize: 48, fontWeight: "800", color: colors.good },
  growthLabel: { fontSize: 14, color: colors.textSecondary, textTransform: "uppercase", letterSpacing: 1, marginTop: 2 },
  growthSubtitle: { fontSize: 11, color: colors.textSecondary, opacity: 0.6, marginTop: 2 },
  growthDeltas: { flexDirection: "row", gap: 16, marginTop: 12 },
  growthDelta: { alignItems: "center", backgroundColor: colors.good + "15", borderRadius: 10, paddingHorizontal: 14, paddingVertical: 6 },
  growthDeltaText: { fontSize: 18, fontWeight: "700" },
  growthDeltaPeriod: { fontSize: 11, color: colors.textSecondary, marginTop: 1 },

  // Activity Chart
  historyCard: { backgroundColor: colors.surface, borderRadius: 16, padding: 20, width: "100%", maxWidth: 500, marginBottom: 16 },
  chartArea: { flexDirection: "row", alignItems: "flex-end", justifyContent: "space-around", height: 100, gap: 4 },
  barContainer: { flex: 1, alignItems: "center", justifyContent: "flex-end" },
  bar: { width: "80%", borderRadius: 3, minHeight: 4 },
  barOverlay: { width: "40%", borderRadius: 2, marginTop: 2 },
  barLabel: { fontSize: 9, color: colors.textSecondary, marginTop: 4 },
  historyLegend: { flexDirection: "row", justifyContent: "space-between", marginTop: 10 },
  legendText: { fontSize: 12, color: colors.textSecondary },

  // Pace Card
  paceCard: { backgroundColor: colors.surface, borderRadius: 16, padding: 20, width: "100%", maxWidth: 500, marginBottom: 16 },
  paceGrid: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  paceItem: { flexBasis: "47%", flexGrow: 1, backgroundColor: colors.surfaceLight, borderRadius: 10, padding: 14, alignItems: "center" },
  paceValue: { fontSize: 24, color: colors.text, fontWeight: "700" },
  paceLabel: { fontSize: 12, color: colors.textSecondary, marginTop: 2 },

  // Transitions / Velocity
  velocityRow: { flexDirection: "row", alignItems: "center", marginBottom: 8, gap: 12 },
  velocityPeriod: { fontSize: 12, color: colors.textSecondary, fontWeight: "600", width: 55 },
  velocityItems: { flexDirection: "row", flexWrap: "wrap", gap: 8, flex: 1 },
  velocityItem: { fontSize: 13, fontWeight: "600" },

  // Retention
  retentionRow: { flexDirection: "row", alignItems: "center", gap: 8, marginBottom: 6 },
  retentionLabel: { fontSize: 12, color: colors.textSecondary, width: 55 },
  retentionValue: { fontSize: 18, fontWeight: "700" },
  retentionDetail: { fontSize: 12, color: colors.textSecondary },

  // Comprehension
  compBar: { flexDirection: "row", height: 16, borderRadius: 8, overflow: "hidden", backgroundColor: colors.surfaceLight, marginBottom: 6 },
  compSegment: { height: "100%" },
  compLegend: { flexDirection: "row", justifyContent: "center", gap: 12, marginBottom: 8 },
  compLabel: { fontSize: 12, fontWeight: "600" },
  compTotal: { fontSize: 12, color: colors.textSecondary },
  compPeriodLabel: { fontSize: 12, color: colors.textSecondary, fontWeight: "600", marginBottom: 4 },

  // Deep card (shared)
  deepCard: { backgroundColor: colors.surface, borderRadius: 16, padding: 20, width: "100%", maxWidth: 500, marginBottom: 16 },
  sectionTitle: { fontSize: 18, color: colors.text, fontWeight: "600", marginBottom: 14 },

  // Stability / Vocabulary Health
  stabilityBar: { flexDirection: "row", height: 20, borderRadius: 10, overflow: "hidden", backgroundColor: colors.surfaceLight, marginBottom: 8 },
  stabilitySegment: { height: "100%" },
  stabilityLegend: { flexDirection: "row", justifyContent: "center", gap: 16, marginBottom: 10 },
  stabilityLabel: { fontSize: 13, fontWeight: "600" },
  stabilityDetail: { gap: 4 },
  stabilityDetailRow: { flexDirection: "row", alignItems: "center", gap: 8 },
  stabilityDot: { width: 8, height: 8, borderRadius: 4 },
  stabilityDetailLabel: { fontSize: 12, color: colors.textSecondary, flex: 1 },
  stabilityDetailCount: { fontSize: 12, color: colors.text, fontWeight: "600" },

  // Insights
  insightsGrid: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  insightTile: { flexBasis: "47%", flexGrow: 1, backgroundColor: colors.surfaceLight, borderRadius: 10, padding: 12 },
  insightBig: { fontSize: 20, color: colors.text, fontWeight: "700" },
  insightLabel: { fontSize: 11, color: colors.textSecondary, marginTop: 2 },
  insightContext: { fontSize: 10, color: colors.textSecondary, marginTop: 4, opacity: 0.7 },

  // Struggling words
  strugglingHint: { fontSize: 12, color: colors.textSecondary, marginBottom: 10 },
  strugglingRow: { flexDirection: "row", alignItems: "center", paddingVertical: 6, borderBottomWidth: 1, borderBottomColor: colors.border, gap: 8 },
  strugglingAr: { fontSize: 16, color: colors.text, fontWeight: "600", width: 80, textAlign: "right" },
  strugglingEn: { fontSize: 13, color: colors.textSecondary, flex: 1 },
  strugglingSeen: { fontSize: 12, color: colors.missed, fontWeight: "600" },
  showMoreText: { fontSize: 13, color: colors.accent, fontWeight: "600", textAlign: "center", marginTop: 8 },

  // Root progress
  rootProgressHeader: { flexDirection: "row", justifyContent: "space-between", alignItems: "baseline", marginBottom: 8 },
  rootProgressCount: { fontSize: 13, color: colors.textSecondary },
  rootProgressPct: { fontSize: 18, color: colors.accent, fontWeight: "700" },
  rootProgressTrack: { height: 8, backgroundColor: colors.surfaceLight, borderRadius: 4, overflow: "hidden", marginBottom: 8 },
  rootProgressFill: { height: "100%", backgroundColor: colors.accent, borderRadius: 4 },
  rootProgressDetail: { fontSize: 12, color: colors.good, marginBottom: 8 },
  partialRoots: { marginTop: 8, paddingTop: 8, borderTopWidth: 1, borderTopColor: colors.border },
  partialRootsTitle: { fontSize: 12, color: colors.textSecondary, fontWeight: "600", marginBottom: 6 },
  partialRootRow: { flexDirection: "row", alignItems: "center", gap: 8, marginBottom: 4 },
  partialRootAr: { fontSize: 14, color: colors.text, fontWeight: "600", width: 50, textAlign: "right" },
  partialRootMeaning: { fontSize: 12, color: colors.textSecondary, flex: 1 },
  partialRootCount: { fontSize: 12, color: colors.accent, fontWeight: "600" },

  // Acquisition Pipeline
  pipeTitleRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  pipeTotal: { fontSize: 13, color: colors.textSecondary, fontWeight: "600" },
  pipeBoxes: { flexDirection: "row", alignItems: "flex-start", gap: 4, marginTop: 8 },
  pipeBox: { flex: 1, backgroundColor: colors.surfaceLight, borderRadius: 10, padding: 10 },
  pipeBoxHeader: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 8 },
  pipeBoxLabel: { fontSize: 11, color: colors.textSecondary, fontWeight: "600" },
  pipeBoxCount: { fontSize: 16, color: colors.text, fontWeight: "700" },
  pipeWord: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", paddingVertical: 3 },
  pipeWordAr: { fontSize: 14, color: colors.text, flex: 1 },
  pipeWordAcc: { fontSize: 11, color: colors.textSecondary, marginLeft: 4 },
  pipeMore: { fontSize: 11, color: colors.accent, marginTop: 4, textAlign: "center" as const },
  pipeDeltaNeg: { color: "#4ade80" },
  pipeDeltaPos: { color: "#60a5fa" },
  pipeArrow: { fontSize: 16, color: colors.textSecondary, marginTop: 30 },
  pipeDueBadge: { backgroundColor: colors.accent, borderRadius: 8, paddingHorizontal: 5, paddingVertical: 1, minWidth: 18, alignItems: "center" },
  pipeDueText: { color: colors.bg, fontSize: 10, fontWeight: "700" },
  pipeGrads: { marginTop: 12, paddingTop: 10, borderTopWidth: 1, borderTopColor: colors.border },
  pipeGradsTitle: { fontSize: 12, color: colors.textSecondary, fontWeight: "600", marginBottom: 6 },
  pipeGradRow: { flexDirection: "row", alignItems: "center", gap: 8, paddingVertical: 4 },
  pipeGradAr: { fontSize: 14, color: colors.text, fontWeight: "600", width: 70, textAlign: "right" },
  pipeGradEn: { fontSize: 12, color: colors.textSecondary, flex: 1 },
  pipeGradTime: { fontSize: 11, color: colors.textSecondary },
  pipeFlowChart: { marginTop: 12, paddingTop: 10, borderTopWidth: 1, borderTopColor: colors.border },
  pipeFlowTitle: { fontSize: 11, color: colors.textSecondary, marginBottom: 6, textTransform: "uppercase", letterSpacing: 0.5 },
  pipeFlowBars: { flexDirection: "row", alignItems: "flex-end", height: 56, gap: 3 },
  pipeFlowCol: { flex: 1, alignItems: "center", justifyContent: "flex-end", height: 56 },
  pipeFlowBarGroup: { flexDirection: "row", alignItems: "flex-end", gap: 2, justifyContent: "center" },
  pipeFlowBar: { width: 5, borderRadius: 2 },
  pipeFlowLabel: { fontSize: 9, color: colors.textSecondary, marginTop: 2 },
  pipeFlowLegend: { flexDirection: "row", alignItems: "center", gap: 4, marginTop: 6 },
  pipeFlowDot: { width: 8, height: 8, borderRadius: 4 },
  pipeFlowLegendText: { fontSize: 11, color: colors.textSecondary, marginRight: 8 },

  // Session History
  sessRow: { flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: colors.border },
  sessTime: { fontSize: 12, color: colors.textSecondary, width: 70 },
  sessCount: { fontSize: 13, color: colors.text, fontWeight: "600", width: 24, textAlign: "center" },
  sessMiniBar: { flex: 1, flexDirection: "row", height: 8, borderRadius: 4, overflow: "hidden", backgroundColor: colors.surfaceLight },
  sessMiniSeg: { height: "100%" },
  sessAvg: { fontSize: 11, color: colors.textSecondary, width: 28, textAlign: "right" },

  // Error / Retry
  errorText: { color: colors.textSecondary, fontSize: 18, marginBottom: 16 },
  retryButton: { backgroundColor: colors.accent, paddingVertical: 10, paddingHorizontal: 24, borderRadius: 10 },
  retryText: { color: "#fff", fontSize: 16, fontWeight: "600" },
});

// Vocabulary card styles (mockup 17)
const vocStyles = StyleSheet.create({
  hero: { flexDirection: "row", alignItems: "baseline", gap: 10, marginBottom: 14 },
  heroNum: { fontSize: 40, fontWeight: "900", color: colors.good, lineHeight: 44 },
  heroLabel: { fontSize: 12, color: colors.good },
  heroTrend: { fontSize: 11, color: colors.good, opacity: 0.7 },
  flowStrip: { flexDirection: "row", overflow: "hidden", marginBottom: 6 },
  flowLabels: { flexDirection: "row", justifyContent: "space-between", marginBottom: 10 },
  flowLabelItem: { flex: 1, alignItems: "center" },
  flowCount: { fontSize: 14, fontWeight: "800" },
  flowName: { fontSize: 8, color: colors.textSecondary, textTransform: "uppercase", letterSpacing: 0.3 },
  flowRates: { flexDirection: "row", justifyContent: "space-around", marginBottom: 12, paddingVertical: 4 },
  flowRateText: { fontSize: 10, fontWeight: "600" },
  sparkRow: { flexDirection: "row", gap: 6, marginBottom: 10 },
  sparkCell: { flex: 1, backgroundColor: colors.surfaceLight, borderRadius: 10, padding: 10, borderTopWidth: 2 },
  sparkVal: { fontSize: 20, fontWeight: "800" },
  sparkLabel: { fontSize: 9, color: colors.textSecondary, marginTop: 1 },
  sparkDelta: { fontSize: 9, fontWeight: "600", marginTop: 2 },
  chips: { flexDirection: "row", gap: 6 },
  chip: { flex: 1, flexDirection: "row", justifyContent: "space-between", alignItems: "center", backgroundColor: colors.surfaceLight, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 7 },
  chipLabel: { fontSize: 10, color: colors.textSecondary },
  chipVal: { fontSize: 14, fontWeight: "700", color: colors.text },
});

// Acquisition pipeline styles (mockup 17)
const pipeStyles = StyleSheet.create({
  count: { fontSize: 13, color: colors.stateAcquiring, fontWeight: "700" },
  boxRow: { flexDirection: "row", alignItems: "center", gap: 6, marginBottom: 6 },
  boxLabel: { width: 42, fontSize: 11, fontWeight: "600", color: colors.stateAcquiring },
  barBg: { flex: 1, height: 24, backgroundColor: colors.surfaceLight, borderRadius: 8, overflow: "hidden", justifyContent: "center" },
  barFill: { height: "100%", backgroundColor: colors.stateAcquiring + "30", borderRadius: 8, justifyContent: "center", paddingLeft: 8 },
  barNum: { fontSize: 12, fontWeight: "700", color: colors.stateAcquiring },
  barInterval: { position: "absolute", right: 8, fontSize: 9, color: colors.textSecondary },
  boxDue: { width: 40, textAlign: "right", fontSize: 10, color: colors.missed, fontWeight: "600" },
  throughput: { flexDirection: "row", gap: 4, marginTop: 10, marginBottom: 8 },
  tpItem: { flex: 1, alignItems: "center", backgroundColor: colors.surfaceLight, borderRadius: 6, paddingVertical: 6 },
  tpVal: { fontSize: 13, fontWeight: "700", color: colors.text },
  tpLabel: { fontSize: 7, color: colors.textSecondary, textTransform: "uppercase", letterSpacing: 0.2, marginTop: 1 },
  balanceBar: { flexDirection: "row", height: 22, borderRadius: 6, overflow: "hidden", marginBottom: 3 },
  balanceSeg: { justifyContent: "center", alignItems: "center" },
  balanceText: { fontSize: 10, fontWeight: "600" },
  balanceLabels: { flexDirection: "row", justifyContent: "space-between", marginBottom: 8 },
  balanceLabelText: { fontSize: 8, color: colors.textSecondary },
  healthBanner: { flexDirection: "row", alignItems: "center", gap: 8, paddingVertical: 8, paddingHorizontal: 12, borderRadius: 8, marginBottom: 10 },
  healthDot: { width: 6, height: 6, borderRadius: 3 },
  healthText: { fontSize: 11 },
  flowSection: { marginTop: 10, paddingTop: 10, borderTopWidth: 1, borderTopColor: colors.border },
  flowTitle: { fontSize: 11, color: colors.textSecondary, marginBottom: 6, textTransform: "uppercase", letterSpacing: 0.5 },
  flowBars: { flexDirection: "row", alignItems: "flex-end", height: 40, gap: 3 },
  flowCol: { flex: 1, alignItems: "center", justifyContent: "flex-end", height: 40 },
  flowBarGroup: { flexDirection: "row", alignItems: "flex-end", gap: 2, justifyContent: "center" },
  flowBar: { width: 5, borderRadius: 2 },
  flowDayLabel: { fontSize: 9, color: colors.textSecondary, marginTop: 2 },
  flowLegend: { flexDirection: "row", alignItems: "center", gap: 4, marginTop: 6 },
  flowLegendDot: { width: 8, height: 8, borderRadius: 4 },
  flowLegendText: { fontSize: 11, color: colors.textSecondary, marginRight: 8 },
  gradsSection: { marginTop: 10, paddingTop: 10, borderTopWidth: 1, borderTopColor: colors.border },
  gradsTitle: { fontSize: 12, color: colors.textSecondary, fontWeight: "600", marginBottom: 6 },
  gradsList: { flexDirection: "row", flexWrap: "wrap", gap: 4 },
  gradPill: { backgroundColor: colors.good + "15", borderRadius: 6, paddingHorizontal: 10, paddingVertical: 4, flexDirection: "row", alignItems: "center", gap: 4 },
  gradAr: { fontSize: 13, color: colors.good, fontWeight: "600" },
  gradTime: { fontSize: 9, color: colors.textSecondary },
});
