export type SpeechHandle = { stop: () => void };
export type SpeechCallbacks = { onTranscript: (text: string) => void; onError: () => void; onEnd: () => void };

export interface SpeechAdapter {
  listen(language: string, callbacks: SpeechCallbacks): SpeechHandle | null;
  speak(text: string, language: string, onEnd: () => void, onError: () => void): void;
  stopSpeaking(): void;
}

type Result = { 0: { transcript: string } };
type ResultEvent = { results: ArrayLike<Result & { isFinal?: boolean }> };
type RecognitionInstance = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: ResultEvent) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};

/** Browser speech adapter. A cloud STT/TTS adapter can replace this without changing portal components. */
export const browserSpeechAdapter: SpeechAdapter = {
  listen(language, callbacks) {
    const speechWindow = window as typeof window & {
      SpeechRecognition?: new () => RecognitionInstance;
      webkitSpeechRecognition?: new () => RecognitionInstance;
    };
    const Recognition = speechWindow.SpeechRecognition || speechWindow.webkitSpeechRecognition;
    if (!Recognition) return null;
    const recognition = new Recognition();
    recognition.lang = language;
    recognition.continuous = false;
    recognition.interimResults = false;
    recognition.onresult = (event) => {
      const transcript = Array.from(event.results)
        .filter((result) => result.isFinal !== false)
        .map((result) => result[0]?.transcript || "")
        .join(" ")
        .trim();
      if (transcript) callbacks.onTranscript(transcript);
    };
    recognition.onerror = () => callbacks.onError();
    recognition.onend = callbacks.onEnd;
    try { recognition.start(); } catch { return null; }
    return { stop: () => recognition.stop() };
  },
  speak(text, language, onEnd, onError) {
    if (!("speechSynthesis" in window)) { onError(); return; }
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = language;
    const voices = window.speechSynthesis.getVoices();
    utterance.voice = voices.find((voice) => voice.lang.toLowerCase() === language.toLowerCase())
      || voices.find((voice) => voice.lang.toLowerCase().startsWith(language.slice(0, 2).toLowerCase()))
      || null;
    utterance.onend = onEnd;
    utterance.onerror = onError;
    window.speechSynthesis.speak(utterance);
  },
  stopSpeaking() {
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  },
};

// The assistant depends on this interface, so a future provider can be injected here.
export const speechAdapter: SpeechAdapter = browserSpeechAdapter;
