import { browser } from "@web/core/browser/browser";

/** A two-tone chime made with the Web Audio API: no sound file, nothing to download. */
const CHIME = [
    [784, 0.45],
    [622, 0.7],
];

let context = null;

/** Browsers only let a page make sounds after a click or a key: called on the first one. */
export function unlockSounds() {
    const AudioContext = browser.AudioContext || browser.webkitAudioContext;
    if (!context && AudioContext) {
        context = new AudioContext();
    }
    if (context?.state === "suspended") {
        context.resume().catch(() => {});
    }
}

/** Whether the browser still waits for a click before it makes sounds. */
export function soundsLocked() {
    return context?.state !== "running";
}

/** Play the chime; resolves when it is over, so that the voice comes after it. */
export function playChime() {
    if (soundsLocked()) {
        return Promise.resolve();
    }
    let start = context.currentTime + 0.02;
    for (const [frequency, duration] of CHIME) {
        const oscillator = context.createOscillator();
        const gain = context.createGain();
        oscillator.type = "sine";
        oscillator.frequency.value = frequency;
        gain.gain.setValueAtTime(0.0001, start);
        gain.gain.exponentialRampToValueAtTime(0.4, start + 0.03);
        gain.gain.exponentialRampToValueAtTime(0.0001, start + duration);
        oscillator.connect(gain);
        gain.connect(context.destination);
        oscillator.start(start);
        oscillator.stop(start + duration);
        start += duration * 0.8;
    }
    return new Promise((resolve) => browser.setTimeout(resolve, 1100));
}

/** Say a text with the voice of the browser, in the given language when it has one. */
export function speak(text, lang) {
    const synthesis = browser.speechSynthesis;
    if (!synthesis || !browser.SpeechSynthesisUtterance) {
        return;
    }
    const utterance = new browser.SpeechSynthesisUtterance(text);
    utterance.lang = lang;
    const short = lang.split("-")[0];
    const voice =
        synthesis.getVoices().find((voice) => voice.lang === lang) ||
        synthesis.getVoices().find((voice) => voice.lang.split(/[-_]/)[0] === short);
    if (voice) {
        utterance.voice = voice;
    }
    utterance.rate = 0.9;
    synthesis.speak(utterance);
}
