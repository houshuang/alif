import type { SprintProgress } from "./types";

export function sprintLabels(data: SprintProgress) {
  const date = new Date(data.deadline + "T12:00:00Z");
  const deadline = date.toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
  const delta = data.known - data.pace_known;
  const remaining = Math.max(0, data.goal - data.known);
  const pace = !remaining ? "Goal reached" : delta === 0 ? "On pace"
    : delta > 0 ? `${delta} ahead` : `${-delta} behind`;
  return { deadline, pace, remaining, delta };
}

export function sprintPercent(done: number, target: number): `${number}%` {
  return `${Math.min(100, Math.max(0, 100 * done / target))}%`;
}

export function netWords(value?: number | null): string {
  if (value == null) return "—";
  return value > 0 ? `+${value}` : String(value);
}
