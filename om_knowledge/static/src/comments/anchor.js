/**
 * Find the text of a comment in the article, as the server does (see models/article_comment.py): the text of the
 * body without the embedded blocks, the commented text searched with the text around it.
 */

export const CONTEXT_SIZE = 40;
const FALLBACK_CONTEXT_SIZE = 16;

/**
 * @param {HTMLElement} root
 * @returns {{ text: string, nodes: { node: Text, start: number }[] }}
 */
export function getTextMap(root) {
    const nodes = [];
    let text = "";
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
        acceptNode: (node) =>
            node.parentElement?.closest("[data-embedded]")
                ? NodeFilter.FILTER_REJECT
                : NodeFilter.FILTER_ACCEPT,
    });
    while (walker.nextNode()) {
        nodes.push({ node: walker.currentNode, start: text.length });
        text += walker.currentNode.nodeValue;
    }
    return { text, nodes };
}

function locate(map, offset, isEnd) {
    for (let index = 0; index < map.nodes.length; index++) {
        const { node, start } = map.nodes[index];
        const end = start + node.nodeValue.length;
        if (offset < end || (isEnd && offset === end)) {
            return { node, offset: offset - start };
        }
    }
    const last = map.nodes.at(-1);
    return last ? { node: last.node, offset: last.node.nodeValue.length } : null;
}

export function rangeFromOffsets(map, start, end) {
    const from = locate(map, start, false);
    const to = locate(map, end, true);
    if (!from || !to) {
        return null;
    }
    const range = document.createRange();
    range.setStart(from.node, from.offset);
    range.setEnd(to.node, to.offset);
    return range;
}

/**
 * The offsets of a range of the page in the text of the map, or null when it is not in the text.
 */
export function offsetsFromRange(map, range) {
    let start = null;
    let end = null;
    for (const { node, start: nodeStart } of map.nodes) {
        if (start === null && range.intersectsNode(node)) {
            start = nodeStart + (node === range.startContainer ? range.startOffset : 0);
        }
        if (range.intersectsNode(node)) {
            end = nodeStart + (node === range.endContainer ? range.endOffset : node.nodeValue.length);
        }
    }
    return start === null || end === null || end <= start ? null : { start, end };
}

function commonSuffix(a, b) {
    let size = 0;
    while (size < Math.min(a.length, b.length) && a[a.length - 1 - size] === b[b.length - 1 - size]) {
        size++;
    }
    return size;
}

function commonPrefix(a, b) {
    let size = 0;
    while (size < Math.min(a.length, b.length) && a[size] === b[size]) {
        size++;
    }
    return size;
}

export function findAnchor(text, quote, prefix = "", suffix = "") {
    if (!quote) {
        return null;
    }
    let best = null;
    let start = text.indexOf(quote);
    while (start >= 0) {
        const score =
            commonSuffix(text.slice(0, start), prefix) +
            commonPrefix(text.slice(start + quote.length), suffix);
        if (!best || score > best.score) {
            best = { score, start };
        }
        start = text.indexOf(quote, start + 1);
    }
    if (best) {
        return { start: best.start, end: best.start + quote.length };
    }
    const before = prefix.slice(-FALLBACK_CONTEXT_SIZE);
    const after = suffix.slice(0, FALLBACK_CONTEXT_SIZE);
    if (before.length < FALLBACK_CONTEXT_SIZE / 2 && after.length < FALLBACK_CONTEXT_SIZE / 2) {
        return null;
    }
    let position = before ? text.indexOf(before) : 0;
    while (position >= 0) {
        const from = position + before.length;
        const to = after ? text.indexOf(after, from) : Math.min(from + quote.length, text.length);
        if (to > from && to - from <= 2 * quote.length + FALLBACK_CONTEXT_SIZE) {
            return { start: from, end: to };
        }
        if (!before) {
            break;
        }
        position = text.indexOf(before, position + 1);
    }
    return null;
}
