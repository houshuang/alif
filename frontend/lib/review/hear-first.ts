import AsyncStorage from "@react-native-async-storage/async-storage";

/** Hear first: in reading review, play each sentence before showing its Arabic.
 * A device setting, off by default; it changes presentation only, never scheduling. */
const KEY = "alif.hearFirst.v1";

export async function loadHearFirst(): Promise<boolean> {
  try { return (await AsyncStorage.getItem(KEY)) === "1"; } catch { return false; }
}

export function saveHearFirst(on: boolean): void {
  AsyncStorage.setItem(KEY, on ? "1" : "0").catch(() => {});
}

export function speechUrl(baseUrl: string, item: { arabic_text?: string | null; audio_url?: string | null }): string | null {
  if (item.audio_url) return `${baseUrl}${item.audio_url}`;
  if (!item.arabic_text) return null;
  return `${baseUrl}/api/tts/speak/${encodeURIComponent(item.arabic_text)}`;
}

const warmed = new Set<string>();

/** The server makes speech on first request (~2 s) and caches it; asking for the next
 * cards early lets playback start at once. Failures are ignored: playback retries. */
export function warmSpeech(urls: (string | null)[], fetchImpl: typeof fetch = fetch): void {
  for (const url of urls) {
    if (!url || warmed.has(url)) continue;
    warmed.add(url);
    fetchImpl(url).then(r => { if (!r.ok) warmed.delete(url); }, () => warmed.delete(url));
  }
}
