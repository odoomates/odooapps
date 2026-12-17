import { _t } from "@web/core/l10n/translation";
import { escapeHtml, htmlView, isCompoundFile, loadSheetLib, openZip, passwordError, PreviewError } from "../utils";
import { slidesHtml } from "./slides";

/** The documents of Office 97 to 2003, read for their text: their layout needs the exact layout. */

const notice = () => _t("This is an old file format: only its text is shown here.");

async function openCompound(buffer) {
    const { CFB } = await loadSheetLib();
    const container = CFB.read(new Uint8Array(buffer), { type: "array" });
    return (name) => {
        const entry = CFB.find(container, name);
        return entry?.content?.length ? Uint8Array.from(entry.content) : null;
    };
}

const view = (bytes) => new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);

function readDocText(main, stream) {
    const header = view(main);
    if (header.getUint16(0, true) !== 0xa5ec) {
        throw new PreviewError(_t("This file could not be read."));
    }
    const flags = header.getUint16(0x0a, true);
    if (flags & 0x0100) {
        throw passwordError();
    }
    const table = stream(flags & 0x0200 ? "1Table" : "0Table");
    const length = header.getUint32(0x4c, true);
    const start = header.getUint32(0x01a2, true);
    const end = start + header.getUint32(0x01a6, true);
    const pieces = view(table);
    let position = start;
    while (position < end && table[position] === 1) {
        position += 3 + pieces.getUint16(position + 1, true);
    }
    if (table[position] !== 2) {
        throw new PreviewError(_t("This file could not be read."));
    }
    const size = pieces.getUint32(position + 1, true);
    position += 5;
    const count = (size - 4) / 12;
    let text = "";
    for (let index = 0; index < count && text.length < length; index++) {
        const from = pieces.getUint32(position + index * 4, true);
        const characters = pieces.getUint32(position + (index + 1) * 4, true) - from;
        const address = pieces.getUint32(position + (count + 1) * 4 + index * 8 + 2, true);
        if (address & 0x40000000) {
            const offset = (address & 0x3fffffff) / 2;
            text += new TextDecoder("windows-1252").decode(main.subarray(offset, offset + characters));
        } else {
            text += new TextDecoder("utf-16le").decode(main.subarray(address, address + characters * 2));
        }
    }
    return text.slice(0, length);
}

async function renderDoc(buffer) {
    const stream = await openCompound(buffer);
    const main = stream("WordDocument");
    if (!main) {
        throw stream("EncryptedPackage") ? passwordError() : new PreviewError(_t("This file could not be read."));
    }
    const text = readDocText(main, stream)
        .replace(/\x13[^\x13\x14\x15]*\x14?/g, "")
        .replace(/\x15/g, "")
        .replace(/\x07\x07/g, "\n")
        .replace(/\x07/g, "\t")
        .replace(/[\r\x0b\x0c]/g, "\n")
        .replace(/[\x00-\x08\x0e-\x1f]/g, "");
    return { views: [htmlView(`<div class="om-page om-plain">${escapeHtml(text)}</div>`)], notice: notice() };
}

/** Walk the records of a PowerPoint 97 file. */
function walkRecords(bytes, start, end, visit) {
    const data = view(bytes);
    let position = start;
    while (position + 8 <= end) {
        const version = data.getUint16(position, true);
        const type = data.getUint16(position + 2, true);
        const size = data.getUint32(position + 4, true);
        const from = position + 8;
        const to = Math.min(from + size, end);
        if (visit(type, version >> 4, from, to) !== false && (version & 0xf) === 0xf) {
            walkRecords(bytes, from, to, visit);
        }
        position = to;
    }
}

const PPT = { SLIDE: 1006, SLIDE_PERSIST: 1011, TEXT_LIST: 4080, CHARS: 4000, BYTES: 4008 };

async function renderPpt(buffer) {
    const stream = await openCompound(buffer);
    const bytes = stream("PowerPoint Document");
    if (!bytes) {
        throw stream("EncryptedPackage") ? passwordError() : new PreviewError(_t("This file could not be read."));
    }
    const read = (type, from, to) => {
        const encoding = type === PPT.CHARS ? "utf-16le" : "windows-1252";
        return new TextDecoder(encoding).decode(bytes.subarray(from, to)).replace(/[\r\x0b]/g, "\n").trim();
    };
    const outline = [];
    const drawn = [];
    walkRecords(bytes, 0, bytes.length, (type, instance, from, to) => {
        if (type === PPT.TEXT_LIST) {
            if (instance === 0) {
                walkRecords(bytes, from, to, (inner, _instance, start, end) => {
                    if (inner === PPT.SLIDE_PERSIST) {
                        outline.push([]);
                    } else if ([PPT.CHARS, PPT.BYTES].includes(inner)) {
                        outline.at(-1)?.push(read(inner, start, end));
                    }
                });
            }
            return false;
        }
        if (type === PPT.SLIDE) {
            const texts = [];
            walkRecords(bytes, from, to, (inner, _instance, start, end) => {
                if ([PPT.CHARS, PPT.BYTES].includes(inner)) {
                    texts.push(read(inner, start, end));
                }
            });
            drawn.push(texts);
            return false;
        }
    });
    const slides = Array.from({ length: Math.max(outline.length, drawn.length) }, (_, index) => [
        ...new Set([...(outline[index] || []), ...(drawn[index] || [])].filter(Boolean)),
    ]);
    if (!slides.length) {
        throw new PreviewError(_t("There is nothing to show in this file."));
    }
    const html = slides.map(
        ([title = "", ...texts]) =>
            `<div class="om-slide" style="width:960px;min-height:540px;box-sizing:border-box;padding:48px"><h1>${escapeHtml(
                title
            )}</h1>${texts.map((text) => `<p class="om-plain">${escapeHtml(text)}</p>`).join("")}</div>`
    );
    return { views: [htmlView(slidesHtml(html))], notice: notice() };
}

const RTF_SKIPPED = new Set(
    (
        "fonttbl colortbl stylesheet info pict object header headerl headerr headerf footer footerl footerr footerf " +
        "listtable listoverridetable rsidtbl generator themedata colorschememapping latentstyles datastore xmlnstbl " +
        "filetbl revtbl fldinst bkmkstart bkmkend pntext nonshppict"
    ).split(" ")
);

function renderRtf(buffer) {
    const source = new TextDecoder("windows-1252").decode(buffer);
    if (!source.trimStart().startsWith("{\\rtf")) {
        throw new PreviewError(_t("This file could not be read."));
    }
    let codepage = `windows-${/\\ansicpg(\d+)/.exec(source)?.[1] || 1252}`;
    try {
        new TextDecoder(codepage);
    } catch {
        codepage = "windows-1252";
    }
    let state = { bold: false, italic: false, underline: false, size: 24, align: "left", skip: false, unicode: 1 };
    const stack = [];
    const html = [];
    let paragraph = "";
    let bytes = [];
    let skipped = 0;
    const write = (text) => {
        if (state.skip || !text) {
            return;
        }
        text = text.replace(/[\uf0b7\uf0a7]/g, "\u2022"); // the bullets of the Symbol font
        const css = [
            state.bold && "font-weight:bold",
            state.italic && "font-style:italic",
            state.underline && "text-decoration:underline",
            state.size !== 24 && `font-size:${state.size / 2}pt`,
        ].filter(Boolean);
        paragraph += css.length ? `<span style="${css.join(";")}">${escapeHtml(text)}</span>` : escapeHtml(text);
    };
    const flushBytes = () => {
        if (bytes.length) {
            write(new TextDecoder(codepage).decode(Uint8Array.from(bytes)));
            bytes = [];
        }
    };
    const endParagraph = () => {
        html.push(`<p class="om-plain" style="text-align:${state.align}">${paragraph || "<br>"}</p>`);
        paragraph = "";
    };
    const CHARACTERS = {
        tab: "\t", cell: "\t", line: "\n", emdash: "\u2014", endash: "\u2013", bullet: "\u2022",
        lquote: "\u2018", rquote: "\u2019", ldblquote: "\u201c", rdblquote: "\u201d",
    };
    const token = /\\([a-z]+)(-?\d+)? ?|\\'([0-9a-f]{2})|\\([^a-z])|([{}])|[\r\n]+|([^\\{}\r\n]+)/gi;
    for (const [, word, number, hex, symbol, brace, text] of source.matchAll(token)) {
        if (hex) {
            if (skipped > 0) {
                skipped--;
            } else if (!state.skip) {
                bytes.push(parseInt(hex, 16));
            }
            continue;
        }
        flushBytes();
        if (text) {
            write(text.slice(skipped));
            skipped = Math.max(skipped - text.length, 0);
        } else if (brace === "{") {
            stack.push({ ...state });
        } else if (brace === "}") {
            state = stack.pop() || state;
        } else if (symbol) {
            if (symbol === "*") {
                state.skip = true;
            } else if (symbol === "~") {
                write("\u00a0");
            } else if ("\\{}".includes(symbol)) {
                write(symbol);
            }
        } else if (word) {
            const value = number === undefined ? null : Number(number);
            if (RTF_SKIPPED.has(word)) {
                state.skip = true;
            } else if (word === "u") {
                write(String.fromCharCode(value < 0 ? value + 65536 : value));
                skipped = state.unicode;
            } else if (word === "uc") {
                state.unicode = value ?? 1;
            } else if (["par", "row", "sect", "page"].includes(word)) {
                if (!state.skip) {
                    endParagraph();
                }
            } else if (word === "pard") {
                state.align = "left";
            } else if (word === "plain") {
                Object.assign(state, { bold: false, italic: false, underline: false, size: 24 });
            } else if (word === "b") {
                state.bold = value !== 0;
            } else if (word === "i") {
                state.italic = value !== 0;
            } else if (word === "ul" || word === "ulnone") {
                state.underline = word === "ul" && value !== 0;
            } else if (word === "fs") {
                state.size = value || 24;
            } else if (["ql", "qc", "qr", "qj"].includes(word)) {
                state.align = { ql: "left", qc: "center", qr: "right", qj: "justify" }[word];
            } else if (word in CHARACTERS) {
                write(CHARACTERS[word]);
            }
        }
    }
    flushBytes();
    if (paragraph) {
        endParagraph();
    }
    return { views: [htmlView(`<div class="om-page">${html.join("")}</div>`)] };
}

export async function renderLegacy({ buffer, extension, renderAs }) {
    if (extension === "rtf" || new Uint8Array(buffer, 0, Math.min(2, buffer.byteLength))[0] === 0x7b) {
        return renderRtf(buffer);
    }
    if (!isCompoundFile(buffer)) {
        // a recent document saved under an old name
        const zip = await openZip(buffer).catch(() => null);
        if (zip?.file("word/document.xml")) {
            return renderAs("word");
        }
        if (zip?.file("ppt/presentation.xml")) {
            return renderAs("slides");
        }
        throw new PreviewError(_t("This file could not be read."));
    }
    return ["doc", "dot"].includes(extension) ? renderDoc(buffer) : renderPpt(buffer);
}
