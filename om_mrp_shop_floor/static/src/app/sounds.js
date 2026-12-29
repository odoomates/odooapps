import { browser } from "@web/core/browser/browser";

/** Short tones made with the Web Audio API, so that a scan is heard without looking at the screen. */
const TONES = {
    success: [[880, 0.08]],
    info: [[740, 0.09], [740, 0.09]],
    warning: [[520, 0.12], [420, 0.12]],
    error: [[220, 0.16], [0, 0.06], [180, 0.22]],
    done: [[660, 0.08], [880, 0.08], [1320, 0.16]],
};

let context = null;

/** Browsers only let a page make sounds after a touch: called on the first one. */
export function unlockSounds() {
    const AudioContext = browser.AudioContext || browser.webkitAudioContext;
    if (!context && AudioContext) {
        context = new AudioContext();
    }
    if (context?.state === "suspended") {
        context.resume().catch(() => {});
    }
}

export function playSound(kind) {
    if (!context || context.state !== "running" || !TONES[kind]) {
        return;
    }
    let start = context.currentTime + 0.01;
    for (const [frequency, duration] of TONES[kind]) {
        if (frequency) {
            const oscillator = context.createOscillator();
            const gain = context.createGain();
            oscillator.frequency.value = frequency;
            gain.gain.setValueAtTime(0.12, start);
            gain.gain.exponentialRampToValueAtTime(0.0001, start + duration);
            oscillator.connect(gain);
            gain.connect(context.destination);
            oscillator.start(start);
            oscillator.stop(start + duration);
        }
        start += duration + 0.02;
    }
}
