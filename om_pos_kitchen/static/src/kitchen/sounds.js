import { browser } from "@web/core/browser/browser";

/** Short tones made with the Web Audio API: heard over the noise of a kitchen, without sound files. */
const TONES = {
    order: [[880, 0.14], [1175, 0.14], [1568, 0.26]],
    change: [[620, 0.16], [0, 0.05], [620, 0.16]],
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

/** Whether the browser still waits for a touch before it makes sounds. */
export function soundsLocked() {
    return context?.state !== "running";
}

export function playSound(kind) {
    if (soundsLocked() || !TONES[kind]) {
        return;
    }
    let start = context.currentTime + 0.01;
    for (const [frequency, duration] of TONES[kind]) {
        if (frequency) {
            const oscillator = context.createOscillator();
            const gain = context.createGain();
            oscillator.type = "triangle";
            oscillator.frequency.value = frequency;
            gain.gain.setValueAtTime(0.35, start);
            gain.gain.exponentialRampToValueAtTime(0.0001, start + duration);
            oscillator.connect(gain);
            gain.connect(context.destination);
            oscillator.start(start);
            oscillator.stop(start + duration);
        }
        start += duration + 0.02;
    }
}
