import { loadJS } from "@web/core/assets";
import { decodeText, escapeHtml, htmlView, loadLib, sanitize } from "../utils";

const LANGUAGES = {
    js: "javascript",
    mjs: "javascript",
    jsx: "javascript",
    ts: "typescript",
    tsx: "typescript",
    py: "python",
    java: "java",
    json: "json",
    css: "css",
    scss: "scss",
    less: "scss",
    sql: "sql",
    xml: "markup",
    vue: "markup",
    diff: "diff",
    patch: "diff",
};
const COLOURED_LENGTH = 300000;

export async function renderCode({ buffer, extension }) {
    const text = decodeText(buffer).replace(/\r\n?/g, "\n");
    const language = LANGUAGES[extension];
    let html = escapeHtml(text);
    if (language && text.length < COLOURED_LENGTH) {
        window.Prism = window.Prism || { manual: true };
        await loadJS("/web/static/lib/prismjs/prism.js");
        const { Prism } = window;
        if (Prism.languages?.[language]) {
            html = Prism.highlight(text, Prism.languages[language], language);
        }
    }
    const lines = Array.from({ length: text.split("\n").length }, (_, index) => index + 1).join("\n");
    return { views: [htmlView(`<div class="om-code"><pre class="om-lines">${lines}</pre><pre>${html}</pre></div>`)] };
}

export async function renderMarkdown({ buffer }) {
    const marked = await loadLib("marked/marked.umd.js", "marked");
    const html = await sanitize(marked.parse(decodeText(buffer), { async: false }));
    return { views: [htmlView(`<div class="om-page">${html}</div>`)] };
}
