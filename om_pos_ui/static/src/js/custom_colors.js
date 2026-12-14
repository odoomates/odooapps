/** @odoo-module */

/**
 * Custom colours of a point of sale: the main, background and bar colours of the
 * config become CSS variables on <body>, next to the classes of the look. Shades
 * are derived from the main colour, and the text on each colour is chosen by its
 * WCAG contrast, so it stays readable whatever colour is picked.
 *
 * Nothing is set when the option is off: the look keeps its own colours.
 */

const DARK_SURFACE = [28, 31, 38];
const LIGHT_SURFACE = [255, 255, 255];
const WHITE = [255, 255, 255];
const NEAR_BLACK = [20, 20, 24];

/** [r, g, b] of "#rgb" or "#rrggbb", null for anything else. */
export function parseHex(value) {
    const match = /^#?([0-9a-f]{3}|[0-9a-f]{6})$/i.exec((value || "").trim());
    if (!match) {
        return null;
    }
    let hex = match[1];
    if (hex.length === 3) {
        hex = [...hex].map((c) => c + c).join("");
    }
    return [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16));
}

/** [r, g, b] of a computed colour: "#rrggbb" or "rgb(r, g, b)". */
function parseColor(value) {
    const rgb = /rgba?\(\s*(\d+)[\s,]+(\d+)[\s,]+(\d+)/i.exec(value || "");
    return rgb ? rgb.slice(1, 4).map(Number) : parseHex(value);
}

export function toHex(rgb) {
    return "#" + rgb.map((v) => Math.round(v).toString(16).padStart(2, "0")).join("");
}

function rgbToHsl([r, g, b]) {
    r /= 255;
    g /= 255;
    b /= 255;
    const max = Math.max(r, g, b);
    const min = Math.min(r, g, b);
    const l = (max + min) / 2;
    if (max === min) {
        return [0, 0, l * 100];
    }
    const d = max - min;
    const s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
    let h;
    if (max === r) {
        h = (g - b) / d + (g < b ? 6 : 0);
    } else if (max === g) {
        h = (b - r) / d + 2;
    } else {
        h = (r - g) / d + 4;
    }
    return [h * 60, s * 100, l * 100];
}

function hslToRgb([h, s, l]) {
    s /= 100;
    l /= 100;
    const k = (n) => (n + h / 30) % 12;
    const a = s * Math.min(l, 1 - l);
    const f = (n) => l - a * Math.max(-1, Math.min(k(n) - 3, Math.min(9 - k(n), 1)));
    return [f(0), f(8), f(4)].map((v) => Math.round(v * 255));
}

/** The colour with its HSL lightness moved by `delta` points (kept in 0..100). */
export function shade(rgb, delta) {
    const [h, s, l] = rgbToHsl(rgb);
    return hslToRgb([h, s, Math.min(100, Math.max(0, l + delta))]);
}

/** `a` mixed with `t` (0..1) of `b`. */
export function mix(a, b, t) {
    return a.map((v, i) => Math.round(v + (b[i] - v) * t));
}

function luminance(rgb) {
    const [r, g, b] = rgb.map((v) => {
        v /= 255;
        return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** WCAG contrast ratio of two colours (1..21). */
export function contrast(a, b) {
    const [l1, l2] = [luminance(a), luminance(b)].sort((x, y) => y - x);
    return (l1 + 0.05) / (l2 + 0.05);
}

/** White or near-black, whichever reads better on `rgb`. */
export function readableText(rgb) {
    return contrast(rgb, WHITE) >= contrast(rgb, NEAR_BLACK) ? WHITE : NEAR_BLACK;
}

/** `rgb` made darker (light surface) or lighter (dark surface) until it reaches `ratio`. */
function ensureContrast(rgb, surface, ratio) {
    const step = luminance(surface) > 0.5 ? -2 : 2;
    let color = rgb;
    for (let i = 0; i < 50 && contrast(color, surface) < ratio; i++) {
        color = shade(color, step);
    }
    return color;
}

const triplet = (rgb) => rgb.join(", ");

/**
 * CSS variables of the custom colours of `config`, or null when the option is off
 * or no colour is set. `dark` is the colour mode shown now: dark keeps the dark
 * backgrounds of the look and only takes the main colour.
 */
export function customColorVars(config, dark, current = () => "") {
    if (!config?.om_ui_custom_colors) {
        return null;
    }
    const vars = {};
    const surface = dark ? DARK_SURFACE : LIGHT_SURFACE;
    let accent = parseHex(config.om_ui_color_accent);
    if (accent) {
        if (dark) {
            // a dark main colour would vanish on the dark screens
            accent = ensureContrast(accent, DARK_SURFACE, 3);
        }
        const strong = shade(accent, dark ? 10 : -10);
        const text = toHex(readableText(accent));
        Object.assign(vars, {
            "--om-accent": toHex(accent),
            "--om-accent-strong": toHex(strong),
            "--om-accent-soft": `rgba(${triplet(accent)}, ${dark ? 0.18 : 0.12})`,
            "--om-accent-text": text,
            "--om-accent-ink": toHex(ensureContrast(accent, surface, 4.5)),
            "--om-pay": toHex(accent),
            "--om-pay-strong": toHex(strong),
            "--om-custom-accent": toHex(accent),
            "--om-custom-strong": toHex(strong),
            "--om-custom-light": toHex(shade(accent, 16)),
            "--om-custom-deep": toHex(shade(accent, -12)),
            "--om-custom-rgb": triplet(accent),
            "--om-custom-text": text,
        });
    }
    if (!dark) {
        const bg = parseHex(config.om_ui_color_bg);
        if (bg) {
            vars["--om-bg"] = toHex(bg);
        }
        const bar = parseHex(config.om_ui_color_bar);
        if (bar) {
            const text = readableText(bar);
            Object.assign(vars, {
                "--om-custom-bar": toHex(bar),
                "--om-custom-bar-text": toHex(text),
                "--om-custom-bar-ink": triplet(text),
                "--om-custom-bar-muted": toHex(mix(text, bar, 0.3)),
                "--om-custom-bar-2": toHex(mix(bar, text, 0.08)),
                "--om-custom-bar-3": toHex(mix(bar, text, 0.16)),
                "--om-custom-bar-border": toHex(mix(bar, text, 0.2)),
                "--om-custom-bar-hi": toHex(shade(bar, 6)),
                "--om-custom-bar-lo": toHex(shade(bar, -4)),
            });
            // accent and status colours shown on the bar, readable on it
            const onBar = {
                accent: accent || parseColor(current("--om-accent")),
                success: parseColor(current("--om-success")),
                danger: parseColor(current("--om-danger")),
                warn: parseColor(current("--om-warn")),
            };
            for (const [name, color] of Object.entries(onBar)) {
                if (color) {
                    vars[`--om-custom-bar-${name}`] = toHex(ensureContrast(color, bar, 4.5));
                }
            }
        }
    }
    return Object.keys(vars).length ? vars : null;
}

/**
 * Put the custom colours of `config` on `element` (removing the ones set before)
 * and return the names set, for the next call.
 */
export function applyCustomColors(element, config, dark, previous = []) {
    for (const name of previous) {
        element.style.removeProperty(name);
    }
    element.classList.remove("om-custom", "om-custom-bar");
    const style = getComputedStyle(element);
    const vars = customColorVars(config, dark, (name) => style.getPropertyValue(name).trim());
    if (!vars) {
        return [];
    }
    for (const [name, value] of Object.entries(vars)) {
        element.style.setProperty(name, value);
    }
    element.classList.add("om-custom");
    if (vars["--om-custom-bar"]) {
        element.classList.add("om-custom-bar");
    }
    return Object.keys(vars);
}
