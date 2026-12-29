import { session } from "@web/session";

/**
 * The company's own theme colours (Settings > Theme), applied in the browser.
 *
 * Nothing here runs unless the company has set at least one colour: the server only
 * sends the colours that were changed, so a company that never touches them gets the
 * theme exactly as it ships.
 *
 * The style sheets are compiled with the theme's colours written into them, in
 * hundreds of rules (buttons, checkboxes, focus lines, tabs...). Rather than rebuild
 * the assets for every company, each rule that uses one of those colours gets a twin
 * right after it, holding only the coloured properties with the new colour. Being
 * right after the original, the twin wins exactly where the original did, so the
 * cascade is unchanged. A few values that cannot be found that way (hover shades,
 * text on coloured buttons, tints) are set through custom properties.
 */

// The colours the bundles are compiled with: primary_variables.scss for light,
// dark_variables.scss for dark. Keep in step with those two files.
const COMPILED = {
    light: {
        color_brand: "#714b67",
        color_primary: "#017e84",
        color_info: "#0284c7",
        color_success: "#16a34a",
        color_warning: "#d97706",
        color_danger: "#dc2626",
    },
    dark: {
        color_brand: "#946889",
        color_primary: "#3fb7bd",
        color_info: "#0284c7",
        color_success: "#16a34a",
        color_warning: "#d97706",
        color_danger: "#dc2626",
    },
};
const SEMANTIC = ["info", "success", "warning", "danger"];
// the dark surface the tints of dark mode are mixed into (dark_variables.scss $o-white)
const DARK_SURFACE = "#232733";
const MARK = "data-om-theme-colors";

// ---------------------------------------------------------------- colour helpers

export function hexToRgb(hex) {
    const n = parseInt(hex.slice(1), 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

export function rgbToHex([r, g, b]) {
    return "#" + [r, g, b].map((c) => Math.round(c).toString(16).padStart(2, "0")).join("");
}

/** `weight` of `a` mixed with the rest of `b`, as SCSS mix() does. */
export function mix(a, b, weight) {
    const ca = hexToRgb(a);
    const cb = hexToRgb(b);
    return rgbToHex(ca.map((c, i) => c * weight + cb[i] * (1 - weight)));
}

function luminance(hex) {
    const [r, g, b] = hexToRgb(hex).map((c) => {
        c /= 255;
        return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrastRatio(a, b) {
    const [la, lb] = [luminance(a), luminance(b)].sort((x, y) => y - x);
    return (la + 0.05) / (lb + 0.05);
}

/** Dark or white text, whichever reads better on `hex`. */
export function textOn(hex) {
    return contrastRatio(hex, "#ffffff") >= contrastRatio(hex, "#111827") ? "#ffffff" : "#111827";
}

function toHsl(hex) {
    const [r, g, b] = hexToRgb(hex).map((c) => c / 255);
    const max = Math.max(r, g, b);
    const min = Math.min(r, g, b);
    const l = (max + min) / 2;
    let h = 0;
    let s = 0;
    if (max !== min) {
        const d = max - min;
        s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
        h =
            max === r ? (g - b) / d + (g < b ? 6 : 0) : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
        h /= 6;
    }
    return [h, s, l];
}

function fromHsl([h, s, l]) {
    if (!s) {
        return rgbToHex([l * 255, l * 255, l * 255]);
    }
    const hue = (p, q, t) => {
        t = (t + 1) % 1;
        if (t < 1 / 6) {
            return p + (q - p) * 6 * t;
        }
        if (t < 1 / 2) {
            return q;
        }
        if (t < 2 / 3) {
            return p + (q - p) * (2 / 3 - t) * 6;
        }
        return p;
    };
    const q = l < 0.5 ? l * (1 + s) : l + s - l * s;
    const p = 2 * l - q;
    return rgbToHex([hue(p, q, h + 1 / 3), hue(p, q, h), hue(p, q, h - 1 / 3)].map((c) => c * 255));
}

/**
 * The shade of a colour for dark surfaces: lifted to about half lightness, which is
 * where the theme's own plum and teal sit in dark mode, and left alone when it is
 * already light enough.
 */
export function forDark(hex) {
    const [h, s, l] = toHsl(hex);
    const target = 0.48 + l * 0.1;
    return l >= target ? hex : fromHsl([h, s, target]);
}

// ---------------------------------------------------------------- the palette

/**
 * @param {Object} colors the company's colours, as sent by the server
 * @param {boolean} dark
 * @returns {{ swaps: Array<[string, string]>, css: string }} the colours to swap in the
 *   compiled rules (compiled -> new) and the extra rules to add
 */
export function buildPalette(colors, dark) {
    const compiled = COMPILED[dark ? "dark" : "light"];
    const swaps = [];
    const vars = [];
    const rules = [];
    const target = {};
    for (const key of Object.keys(compiled)) {
        if (!colors[key]) {
            continue;
        }
        // brand and primary lighten on dark surfaces, as the theme's own do; the
        // semantic colours are not changed between light and dark by the theme either
        const value = dark && ["color_brand", "color_primary"].includes(key) ? forDark(colors[key]) : colors[key];
        target[key] = value;
        if (value.toLowerCase() !== compiled[key]) {
            swaps.push([compiled[key], value]);
        }
    }

    const tints = (name, value) => {
        const base = dark ? DARK_SURFACE : "#ffffff";
        vars.push(
            `--${name}-bg-subtle: ${mix(value, base, dark ? 0.25 : 0.18)};`,
            `--${name}-border-subtle: ${mix(value, base, dark ? 0.5 : 0.4)};`,
            `--${name}-text-emphasis: ${dark ? mix(value, "#ffffff", 0.6) : mix(value, "#000000", 0.6)};`
        );
    };

    if (target.color_brand) {
        const brand = target.color_brand;
        const on = textOn(brand);
        vars.push(`--om-theme-on-primary: ${on};`);
        tints("primary", brand);
        rules.push(
            `.o_web_client .btn-outline-primary { --btn-active-color: ${on}; }`
        );
    }
    if (target.color_primary) {
        const primary = target.color_primary;
        vars.push(
            `--link-hover-color: ${dark ? mix(primary, "#ffffff", 0.8) : mix(primary, "#000000", 0.8)};`,
            `--link-hover-color-rgb: ${hexToRgb(dark ? mix(primary, "#ffffff", 0.8) : mix(primary, "#000000", 0.8)).join(", ")};`
        );
    }
    for (const name of SEMANTIC) {
        const value = target[`color_${name}`];
        if (!value) {
            continue;
        }
        const on = textOn(value);
        tints(name, value);
        // badge text: a deeper shade on light, a lighter one on dark, so it reads on
        // the tint behind it (theme.scss, "badges")
        vars.push(`--om-badge-${name}: ${dark ? mix(value, "#ffffff", 0.55) : mix(value, "#000000", 0.82)};`);
        rules.push(
            `.btn-${name} { --btn-color: ${on}; --btn-hover-color: ${on}; --btn-active-color: ${on}; --btn-disabled-color: ${on};` +
                ` --btn-hover-bg: color-mix(in srgb, ${value} 86%, black); --btn-hover-border-color: color-mix(in srgb, ${value} 86%, black);` +
                ` --btn-active-bg: color-mix(in srgb, ${value} 78%, black); --btn-active-border-color: color-mix(in srgb, ${value} 78%, black); }`,
            `.btn-outline-${name} { --btn-hover-color: ${on}; --btn-active-color: ${on}; }`,
            `.text-bg-${name} { color: ${on} !important; }`
        );
    }

    // the apps sidebar reads these, falling back to the theme's own (theme.scss)
    if (colors.sidebar_bg) {
        vars.push(
            `--om-sidebar-bg: ${colors.sidebar_bg};`,
            `--om-sidebar-border: ${mix(colors.sidebar_bg, textOn(colors.sidebar_bg), 0.88)};`
        );
        if (!colors.sidebar_text) {
            vars.push(`--om-sidebar-text: ${textOn(colors.sidebar_bg)};`);
        }
    }
    if (colors.sidebar_text) {
        vars.push(`--om-sidebar-text: ${colors.sidebar_text};`);
    }
    if (colors.sidebar_active) {
        vars.push(
            `--om-sidebar-active: ${colors.sidebar_active};`,
            `--om-sidebar-active-rgb: ${hexToRgb(colors.sidebar_active).join(", ")};`
        );
    }

    // One step more specific than the compiled rules (":root:root", ":root .x"): the
    // style element may come before the bundle's own style sheet in the page, and
    // must still win over it.
    const css = [
        vars.length ? `:root:root { ${vars.join(" ")} }` : "",
        ...rules.map((rule) => `:root ${rule}`),
    ]
        .filter(Boolean)
        .join("\n");
    return { swaps, css };
}

// ---------------------------------------------------------------- rewriting

/**
 * Maps the colours found in the compiled rules to the company's.
 *
 * Besides the colours themselves, the style sheets hold shades the compiler derived
 * from them: tints mixed with white (selected tabs, subtle backgrounds), shades mixed
 * with black (hover, borders) and lighter or darker versions (darken(), lighten()).
 * Each colour met is checked against those three recipes for every changed colour,
 * and the same recipe is applied to the new one. The check reconstructs the colour and
 * accepts it only within a couple of units per channel, so the theme's greys and
 * unrelated colours are left alone.
 */
export class ColorMapper {
    constructor(swaps) {
        this.pairs = swaps.map(([from, to]) => ({
            from: hexToRgb(from),
            fromHsl: toHsl(from),
            to,
            toRgb: hexToRgb(to),
            toHsl: toHsl(to),
        }));
        this.cache = new Map();
    }

    /** @returns {number[]|null} the new [r, g, b] for this colour, or null */
    map(r, g, b) {
        const key = `${r},${g},${b}`;
        if (this.cache.has(key)) {
            return this.cache.get(key);
        }
        let result = null;
        for (const pair of this.pairs) {
            result = this._mapWith(pair, [r, g, b]);
            if (result) {
                break;
            }
        }
        this.cache.set(key, result);
        return result;
    }

    _mapWith(pair, rgb) {
        const { from, toRgb } = pair;
        if (rgb.every((c, i) => c === from[i])) {
            return toRgb;
        }
        const [h, s, l] = toHsl(rgbToHex(rgb));
        const [fh, fs, fl] = pair.fromHsl;
        const hueGap = Math.min(Math.abs(h - fh), 1 - Math.abs(h - fh));
        // a mix keeps the hue: anything of another hue is not a shade of this colour
        if (s < 0.05 || hueGap > 0.03) {
            return null;
        }
        // mixed with white or with black
        for (const [edge, weightOf] of [
            [255, (c, f) => (255 - c) / (255 - f)],
            [0, (c, f) => c / f],
        ]) {
            const weights = from
                .map((f, i) => (Math.abs(edge - f) > 40 ? weightOf(rgb[i], f) : null))
                .filter((w) => w !== null);
            if (!weights.length) {
                continue;
            }
            const w = weights.reduce((a, b) => a + b, 0) / weights.length;
            if (w < 0.08 || w > 0.97) {
                continue;
            }
            const rebuilt = from.map((f) => f * w + edge * (1 - w));
            if (rgb.every((c, i) => Math.abs(c - rebuilt[i]) <= 3)) {
                return toRgb.map((t) => Math.round(t * w + edge * (1 - w)));
            }
        }
        // same hue and saturation, another lightness: darken() / lighten()
        if (fs > 0.1 && hueGap < 0.006 && Math.abs(s - fs) < 0.02) {
            const [th, ts, tl] = pair.toHsl;
            return hexToRgb(fromHsl([th, ts, Math.min(0.98, Math.max(0.02, tl + (l - fl)))]));
        }
        return null;
    }
}

const COLOR_RE =
    /#([0-9a-f]{6}|[0-9a-f]{3})\b|rgba?\(\s*(\d{1,3}),\s*(\d{1,3}),\s*(\d{1,3})(\s*,\s*[\d.]+%?)?\s*\)|(?:^|[^\w.#-])(\d{1,3}), (\d{1,3}), (\d{1,3})(?![\d.])/gi;

/**
 * The value with every colour the mapper knows swapped for the new one, or null when
 * it holds none. Colours are written rgb()/rgba() in ordinary properties and as in the
 * source in custom properties: #714b67, or "113, 75, 103" for the -rgb ones, which
 * are only looked at there.
 */
export function swapValue(value, mapper, isCustom) {
    let changed = false;
    const swapped = value.replace(COLOR_RE, (match, hex, r, g, b, alpha, tr, tg, tb) => {
        let rgb;
        if (hex) {
            const full = hex.length === 3 ? [...hex].map((c) => c + c).join("") : hex;
            rgb = hexToRgb("#" + full);
            const to = mapper.map(...rgb);
            if (!to) {
                return match;
            }
            changed = true;
            return rgbToHex(to);
        }
        if (r !== undefined) {
            const to = mapper.map(+r, +g, +b);
            if (!to) {
                return match;
            }
            changed = true;
            return alpha ? `rgba(${to.join(", ")}${alpha})` : `rgb(${to.join(", ")})`;
        }
        if (isCustom && tr !== undefined) {
            const to = mapper.map(+tr, +tg, +tb);
            if (!to) {
                return match;
            }
            changed = true;
            // keep whatever came before the triplet (start of value, a space...)
            return match.slice(0, match.length - `${tr}, ${tg}, ${tb}`.length) + to.join(", ");
        }
        return match;
    });
    return changed ? swapped : null;
}

// the properties that can hold a colour; the others are not read at all, which keeps
// the pass over the style sheets short
const COLOR_PROPERTY = /^--|color|background|border|shadow|outline|fill|stroke|caret|decoration|mask|filter/;

function twinOf(rule, mapper) {
    const style = rule.style;
    const declarations = [];
    for (let i = 0; i < style.length; i++) {
        const name = style[i];
        if (!COLOR_PROPERTY.test(name)) {
            continue;
        }
        const value = style.getPropertyValue(name);
        const swapped = swapValue(value, mapper, name.startsWith("--"));
        if (swapped !== null) {
            const priority = style.getPropertyPriority(name);
            declarations.push(`${name}: ${swapped}${priority ? " !" + priority : ""};`);
        }
    }
    return declarations.length ? `${rule.selectorText} { ${declarations.join(" ")} }` : null;
}

function rewriteRules(container, mapper) {
    let rules;
    try {
        rules = container.cssRules;
    } catch {
        return 0; // a style sheet from another origin cannot be read
    }
    if (!rules) {
        return 0;
    }
    let count = 0;
    // backwards, so inserting a twin does not shift the rules still to visit
    for (let i = rules.length - 1; i >= 0; i--) {
        const rule = rules[i];
        if (rule instanceof CSSStyleRule) {
            if (rule.cssRules?.length) {
                count += rewriteRules(rule, mapper);
            }
            const twin = twinOf(rule, mapper);
            if (twin) {
                try {
                    container.insertRule(twin, i + 1);
                    count++;
                } catch {
                    // a selector this browser does not accept twice: leave it
                }
            }
        } else if (rule.cssRules && !(rule instanceof CSSKeyframesRule)) {
            count += rewriteRules(rule, mapper);
        }
    }
    return count;
}

const done = new WeakSet();

function rewriteSheet(sheet, mapper) {
    if (!sheet || done.has(sheet) || sheet.ownerNode?.hasAttribute?.(MARK)) {
        return;
    }
    done.add(sheet);
    rewriteRules(sheet, mapper);
}

/**
 * Apply the company's colours to the page.
 *
 * @param {Object} colors
 * @param {boolean} dark
 */
export function applyThemeColors(colors, dark, doc = document) {
    const { swaps, css } = buildPalette(colors, dark);
    if (swaps.length) {
        const mapper = new ColorMapper(swaps);
        for (const sheet of doc.styleSheets) {
            rewriteSheet(sheet, mapper);
        }
        // a style sheet still loading is done once it has
        for (const link of doc.querySelectorAll('link[rel="stylesheet"]')) {
            if (!link.sheet) {
                link.addEventListener("load", () => rewriteSheet(link.sheet, mapper), { once: true });
            }
        }
        // bundles loaded later (pivot, graph, the editor...) get the same treatment
        const observer = new MutationObserver((mutations) => {
            for (const mutation of mutations) {
                for (const node of mutation.addedNodes) {
                    if (node.tagName === "LINK" && node.rel === "stylesheet") {
                        if (node.sheet) {
                            rewriteSheet(node.sheet, mapper);
                        } else {
                            node.addEventListener("load", () => rewriteSheet(node.sheet, mapper), {
                                once: true,
                            });
                        }
                    } else if (node.tagName === "STYLE" && node.sheet) {
                        rewriteSheet(node.sheet, mapper);
                    }
                }
            }
        });
        observer.observe(doc.head, { childList: true });
    }
    if (css) {
        const style = doc.createElement("style");
        style.setAttribute(MARK, "");
        style.textContent = css;
        doc.head.appendChild(style);
    }
}

if (session.om_theme_colors && Object.keys(session.om_theme_colors).length) {
    applyThemeColors(session.om_theme_colors, session.om_color_scheme === "dark");
}
