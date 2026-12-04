import { speechUrl, warmSpeech } from "../review/hear-first";

jest.mock("@react-native-async-storage/async-storage", () => ({ getItem: jest.fn(), setItem: jest.fn() }));

describe("hear first", () => {
  it("prefers stored sentence audio, else asks the server to speak the text", () => {
    expect(speechUrl("https://x", { audio_url: "/api/tts/audio/a.mp3", arabic_text: "كَتَبَ" }))
      .toBe("https://x/api/tts/audio/a.mp3");
    expect(speechUrl("https://x", { arabic_text: "كَتَبَ" }))
      .toBe(`https://x/api/tts/speak/${encodeURIComponent("كَتَبَ")}`);
    expect(speechUrl("https://x", { arabic_text: "" })).toBeNull();
  });

  it("warms each url once, and again after a failure", async () => {
    const ok = jest.fn().mockResolvedValue({ ok: true });
    warmSpeech(["u1", "u1", null, "u2"], ok as unknown as typeof fetch);
    warmSpeech(["u1"], ok as unknown as typeof fetch);
    expect(ok.mock.calls.map((c) => c[0])).toEqual(["u1", "u2"]);

    const failing = jest.fn().mockRejectedValue(new Error("offline"));
    warmSpeech(["u3"], failing as unknown as typeof fetch);
    await new Promise((r) => setTimeout(r, 0));
    warmSpeech(["u3"], failing as unknown as typeof fetch);
    expect(failing).toHaveBeenCalledTimes(2);
  });
});
