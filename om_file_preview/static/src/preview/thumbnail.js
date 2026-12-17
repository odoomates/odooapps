import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { FRAME_DOCUMENT, SANDBOX } from "./document_frame";
import { renderFile } from "./renderers/index";
import { readFile } from "./utils";

const PAGE = { width: 900, height: 550 };
const WIDTH = 360;
const MAX_WORDS = 1500;

async function openFrame() {
    const frame = document.createElement("iframe");
    frame.setAttribute("sandbox", SANDBOX);
    frame.setAttribute("aria-hidden", "true");
    frame.tabIndex = -1;
    frame.style.cssText = `position:fixed;left:-5000px;top:0;width:${PAGE.width}px;height:${PAGE.height}px;border:0;visibility:hidden`;
    frame.srcdoc = FRAME_DOCUMENT;
    const loaded = new Promise((resolve) => frame.addEventListener("load", resolve, { once: true }));
    document.body.append(frame);
    await loaded;
    return frame;
}

const isSeen = (box) => box.width && box.height && box.top < PAGE.height && box.bottom > 0 && box.left < PAGE.width && box.right > 0;
const isVisibleColor = (color) => color && color !== "transparent" && !/, 0\)$/.test(color);

/** Draw what a frame shows on a canvas: the colours, the images and the words, where they are. */
async function drawFrame(doc) {
    const canvas = document.createElement("canvas");
    const ratio = WIDTH / PAGE.width;
    canvas.width = WIDTH;
    canvas.height = Math.round(PAGE.height * ratio);
    const context = canvas.getContext("2d");
    context.fillStyle = "#fff";
    context.fillRect(0, 0, canvas.width, canvas.height);
    const svg = doc.querySelector("svg.om-drawing");
    if (svg) {
        const copy = svg.cloneNode(true);
        copy.setAttribute("width", PAGE.width);
        copy.setAttribute("height", PAGE.height);
        const image = new Image();
        image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(new XMLSerializer().serializeToString(copy))}`;
        await image.decode();
        context.drawImage(image, 0, 0, canvas.width, canvas.height);
        return canvas;
    }
    context.scale(ratio, ratio);
    const style = (element) => doc.defaultView.getComputedStyle(element);
    const walker = doc.createTreeWalker(doc.body, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
    let words = 0;
    while (walker.nextNode() && words < MAX_WORDS) {
        const node = walker.currentNode;
        if (node.nodeType === Node.ELEMENT_NODE) {
            const box = node.getBoundingClientRect();
            if (!isSeen(box)) {
                continue;
            }
            const { backgroundColor, borderBottomWidth, borderBottomColor } = style(node);
            if (isVisibleColor(backgroundColor)) {
                context.fillStyle = backgroundColor;
                context.fillRect(box.left, box.top, box.width, box.height);
            }
            if (/^T[DH]$/.test(node.tagName) && parseFloat(borderBottomWidth)) {
                context.strokeStyle = borderBottomColor;
                context.strokeRect(box.left, box.top, box.width, box.height);
            }
            if (node.tagName === "IMG" && node.src) {
                await node.decode().catch(() => {});
                if (node.naturalWidth) {
                    const place = node.getBoundingClientRect();
                    context.drawImage(node, place.left, place.top, place.width, place.height);
                }
            }
            continue;
        }
        const parent = node.parentElement;
        if (!parent || /^(STYLE|SCRIPT)$/.test(parent.tagName) || !isSeen(parent.getBoundingClientRect())) {
            continue;
        }
        const look = style(parent);
        context.font = `${look.fontStyle} ${look.fontWeight} ${look.fontSize} ${look.fontFamily}`;
        context.fillStyle = look.color;
        context.textBaseline = "middle";
        for (const { 0: word, index } of node.data.matchAll(/\S+/g)) {
            const range = doc.createRange();
            range.setStart(node, index);
            range.setEnd(node, index + word.length);
            const box = range.getBoundingClientRect();
            if (isSeen(box)) {
                // a page drawn smaller has its words smaller too
                const scale = box.width / (context.measureText(word).width || 1);
                context.save();
                context.translate(box.left, box.top + box.height / 2);
                context.scale(scale, scale);
                context.fillText(word, 0, 0);
                context.restore();
                if (++words >= MAX_WORDS) {
                    break;
                }
            }
        }
    }
    return canvas;
}

async function makeThumbnail(attachment) {
    const { kind, extension } = attachment.previewKind;
    const buffer = await readFile(attachment.previewUrl, attachment.file_size);
    const result = await renderFile(kind, { buffer, extension });
    let frame;
    try {
        const view = result.views?.[0];
        if (!view) {
            return;
        }
        frame = await openFrame();
        await view.render(frame.contentDocument);
        const canvas = await drawFrame(frame.contentDocument);
        await rpc(
            "/om_file_preview/thumbnail",
            {
                attachment_id: attachment.id,
                thumbnail: canvas.toDataURL("image/jpeg", 0.85).split(",")[1],
                access_token: attachment.ownership_token,
            },
            { silent: true }
        );
    } finally {
        frame?.remove();
        result.release?.();
    }
}

registry.category("om_file_preview").add("thumbnail", makeThumbnail);
