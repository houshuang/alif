import AsyncStorage from "@react-native-async-storage/async-storage";
import { flushOfflineWrites } from "../offline-store";
import type { ReviewMode } from "../types";

const store = (AsyncStorage as any)._store as Record<string, string>;

/** Downloaded queues as stored, oldest first, after pending writes land. */
export async function storedSessions(mode: ReviewMode = "reading"): Promise<
  { session: any; cached_at: number; reserve?: boolean }[]
> {
  await flushOfflineWrites();
  const index = JSON.parse(store[`@alif/sessions/v3/${mode}`] ?? "[]");
  return index.map((m: any) => ({
    session: JSON.parse(store[`@alif/session/v3/${m.id}`]),
    cached_at: m.cached_at,
    ...(m.reserve ? { reserve: true } : {}),
  }));
}

/** A stored JSON value after pending writes land. */
export async function storedJson(key: string): Promise<any> {
  await flushOfflineWrites();
  return store[key] === undefined ? undefined : JSON.parse(store[key]);
}
