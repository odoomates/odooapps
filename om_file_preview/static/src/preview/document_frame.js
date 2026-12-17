/**
 * The documents are shown in a sandboxed frame, as they may come from anyone: no script of
 * the document runs, and nothing is loaded from another server (a remote image tells its
 * owner who opened the document, and when).
 */
export const SANDBOX = "allow-same-origin allow-popups allow-popups-to-escape-sandbox allow-modals";

const STYLE = `
html { background: #f1f1f4; }
body { margin: 0; color: #222; background: #f1f1f4; font: 14px/1.5 system-ui, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; overflow-wrap: anywhere; }
::highlight(om-match) { background-color: #ffe27a; color: #222; }
::highlight(om-current) { background-color: #ff9632; color: #222; }
.om-page { box-sizing: border-box; max-width: 860px; min-height: 60vh; margin: 20px auto; padding: 48px 56px; background: #fff; box-shadow: 0 1px 6px rgba(0, 0, 0, .18); }
.om-page img { max-width: 100%; height: auto; }
.om-page table { border-collapse: collapse; max-width: 100%; }
.om-page td, .om-page th { border: 1px solid #d5d5dd; padding: 4px 8px; vertical-align: top; }
.om-page pre { white-space: pre-wrap; background: #f6f6f8; padding: 12px; border-radius: 4px; }
.om-page code { font-family: ui-monospace, Menlo, Consolas, monospace; font-size: .92em; }
.om-page blockquote { margin-left: 0; padding-left: 16px; border-left: 4px solid #d5d5dd; color: #555; }
.om-page p { margin: 0 0 .6em; }
.om-plain { white-space: pre-wrap; }
.om-slide-wrap { margin: 20px auto; width: fit-content; max-width: none; }
.om-slide-number { color: #666; font-size: 12px; margin: 0 0 4px; }
.om-slide { position: relative; overflow: hidden; background: #fff; box-shadow: 0 1px 6px rgba(0, 0, 0, .18); }
.om-image { display: block; margin: 20px auto; max-width: calc(100% - 40px); background: #fff; box-shadow: 0 1px 6px rgba(0, 0, 0, .18); }
.om-drawing { display: block; box-sizing: border-box; width: 100%; height: 100vh; padding: 16px; background: #fff; }
.om-mail-head { border-bottom: 1px solid #d5d5dd; margin-bottom: 20px; padding-bottom: 12px; }
.om-mail-head h1 { font-size: 20px; margin: 0 0 8px; }
.om-mail-head div { color: #555; }
.om-mail-head b { color: #222; font-weight: 600; }
table.om-sheet { border-collapse: separate; border-spacing: 0; background: #fff; font-size: 13px; line-height: 1.35; overflow-wrap: normal; }
.om-sheet th { position: sticky; background: #ececf1; color: #555; font-weight: 500; text-align: center; padding: 2px 8px; border: solid #d5d5dd; border-width: 0 1px 1px 0; }
.om-sheet thead th { top: 0; z-index: 2; min-width: 56px; }
.om-sheet tbody th { left: 0; z-index: 1; }
.om-sheet thead th:first-child { left: 0; z-index: 3; min-width: 32px; }
.om-sheet td { border: solid #e4e4ea; border-width: 0 1px 1px 0; padding: 2px 6px; max-width: 420px; overflow: hidden; text-overflow: ellipsis; white-space: pre; vertical-align: bottom; }
.om-sheet td.n { text-align: right; }
.om-code { display: grid; grid-template-columns: auto 1fr; background: #fff; min-height: 100vh; font: 13px/1.55 ui-monospace, Menlo, Consolas, monospace; }
.om-code pre { margin: 0; padding: 12px 16px; font: inherit; white-space: pre; overflow-wrap: normal; }
.om-code .om-lines { color: #999; text-align: right; user-select: none; border-right: 1px solid #e4e4ea; background: #fafafb; }
.token.comment, .token.prolog, .token.doctype, .token.cdata { color: #6a737d; }
.token.punctuation { color: #555; }
.token.property, .token.tag, .token.constant, .token.symbol, .token.deleted { color: #b31d28; }
.token.boolean, .token.number { color: #005cc5; }
.token.selector, .token.attr-name, .token.string, .token.char, .token.builtin, .token.inserted { color: #22863a; }
.token.operator, .token.entity, .token.url { color: #795e26; }
.token.atrule, .token.attr-value, .token.keyword { color: #7a3e9d; }
.token.function, .token.class-name { color: #6f42c1; }
.docx-wrapper { background: none !important; padding: 20px 12px !important; }
.docx-wrapper > section.docx { box-shadow: 0 1px 6px rgba(0, 0, 0, .18) !important; margin-bottom: 20px !important; }
@media (max-width: 600px) { .om-page { padding: 20px 16px; margin: 0; } }
@media print {
    html, body { background: #fff; }
    .om-page, .om-slide-wrap, .docx-wrapper { margin: 0 auto !important; padding: 0 !important; }
    .om-page, .om-slide, .om-image, .docx-wrapper > section.docx { box-shadow: none !important; }
    .om-slide-wrap, .om-image { break-after: page; }
    .om-slide-number { display: none; }
    .om-sheet th { position: static; }
}`;

export const FRAME_DOCUMENT = `<!DOCTYPE html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data: blob:; media-src data: blob:; font-src data: blob:; style-src 'unsafe-inline' blob:">
<style>${STYLE}</style></head><body></body></html>`;

/** Keep the links to web pages and inside the document only, and the images of the document itself. */
export function cleanLinks(doc) {
    for (const image of doc.querySelectorAll("img[src]")) {
        if (!/^(data|blob):/i.test(image.getAttribute("src"))) {
            image.remove();
        }
    }
    for (const link of doc.querySelectorAll("a[href], area[href]")) {
        const href = link.getAttribute("href").trim();
        if (href.startsWith("#")) {
            continue;
        }
        if (/^(https?|mailto|tel):/i.test(href)) {
            link.setAttribute("target", "_blank");
            link.setAttribute("rel", "noopener noreferrer");
        } else {
            link.removeAttribute("href");
        }
    }
}

const MAX_MATCHES = 2000;
const isBlock = (element) => {
    const { display } = element.ownerDocument.defaultView.getComputedStyle(element);
    return !display.startsWith("inline") && display !== "contents";
};

/** @returns {Range[]} the places of a text in a document, also over words written in several styles */
export function findText(doc, query) {
    const needle = query.trim().toLowerCase();
    if (!needle) {
        return [];
    }
    const walker = doc.createTreeWalker(doc.body, NodeFilter.SHOW_TEXT, (node) =>
        node.parentElement.closest("style, script, .om-lines") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT
    );
    const blocks = new Map();
    const blockOf = (element) => {
        if (!blocks.has(element)) {
            blocks.set(
                element,
                element === doc.body || isBlock(element) ? element : blockOf(element.parentElement)
            );
        }
        return blocks.get(element);
    };
    const parts = [];
    let text = "";
    let lastBlock = null;
    while (walker.nextNode()) {
        const node = walker.currentNode;
        const block = blockOf(node.parentElement);
        if (lastBlock && block !== lastBlock) {
            text += "\n";
        }
        lastBlock = block;
        parts.push({ node, start: text.length });
        // one character for one character, so the places stay right
        text += Array.from({ length: node.data.length }, (_, i) => {
            const lower = node.data[i].toLowerCase();
            return lower.length === 1 ? (/\s/.test(lower) ? " " : lower) : node.data[i];
        }).join("");
    }
    const locate = (position) => {
        let low = 0;
        let high = parts.length - 1;
        while (low < high) {
            const middle = (low + high + 1) >> 1;
            if (parts[middle].start <= position) {
                low = middle;
            } else {
                high = middle - 1;
            }
        }
        const { node, start } = parts[low];
        return [node, Math.min(position - start, node.data.length)];
    };
    const ranges = [];
    let position = text.indexOf(needle);
    while (position !== -1 && ranges.length < MAX_MATCHES) {
        const range = doc.createRange();
        range.setStart(...locate(position));
        const [endNode, endOffset] = locate(position + needle.length - 1);
        range.setEnd(endNode, Math.min(endOffset + 1, endNode.data.length));
        ranges.push(range);
        position = text.indexOf(needle, position + needle.length);
    }
    return ranges;
}

export function highlight(frame, ranges, current) {
    const { CSS, Highlight } = frame.contentWindow;
    if (CSS?.highlights && Highlight) {
        CSS.highlights.delete("om-match");
        CSS.highlights.delete("om-current");
        if (ranges.length) {
            const match = new Highlight(...ranges);
            const now = new Highlight(ranges[current]);
            now.priority = 1;
            CSS.highlights.set("om-match", match);
            CSS.highlights.set("om-current", now);
        }
    }
    ranges[current]?.startContainer.parentElement.scrollIntoView({ block: "center", inline: "nearest" });
}
