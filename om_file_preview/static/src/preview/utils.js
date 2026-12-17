import { loadJS } from "@web/core/assets";
import { previewSettings } from "@om_file_preview/core/file_kinds";
import { _t } from "@web/core/l10n/translation";

const LIB = "/om_file_preview/static/lib";

/** A file the preview cannot show, with a message for the user. */
export class PreviewError extends Error {}

export const escapeHtml = (text) =>
    String(text ?? "").replace(
        /[&<>"']/g,
        (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char])
    );

export const maxBytes = () => (previewSettings.max_size || 50) * 1024 * 1024;

export async function readFile(url, size) {
    const tooLarge = () =>
        new PreviewError(
            _t("This file is larger than %s MB: download it to open it.", previewSettings.max_size || 50)
        );
    if (size && size > maxBytes()) {
        throw tooLarge();
    }
    const response = await fetch(url);
    if (!response.ok) {
        throw new PreviewError(_t("The file could not be read. It may have been removed."));
    }
    if (Number(response.headers.get("Content-Length")) > maxBytes()) {
        await response.body?.cancel();
        throw tooLarge();
    }
    return response.arrayBuffer();
}

export async function loadZipLib() {
    await loadJS(`${LIB}/jszip/jszip.min.js`);
    return window.JSZip;
}

export async function loadSheetLib() {
    await loadJS(`${LIB}/sheetjs/xlsx.full.min.js`);
    return window.XLSX;
}

export async function loadLib(path, name) {
    await loadJS(`${LIB}/${path}`);
    return window[name];
}

export async function sanitize(html) {
    await loadJS("/web/static/lib/dompurify/DOMpurify.js");
    return window.DOMPurify.sanitize(html, {
        FORBID_TAGS: ["script", "iframe", "object", "embed", "form", "base", "meta", "link"],
        ADD_DATA_URI_TAGS: ["img"],
    });
}

/** Whether the content is an OLE file: an old office document, or a new one with a password. */
export function isCompoundFile(buffer) {
    const bytes = new Uint8Array(buffer, 0, Math.min(8, buffer.byteLength));
    return bytes[0] === 0xd0 && bytes[1] === 0xcf && bytes[2] === 0x11 && bytes[3] === 0xe0;
}

export const passwordError = () =>
    new PreviewError(_t("This file is protected by a password: download it to open it."));

/** Open a ZIP container: an archive, or a document of a recent office suite. */
export async function openZip(buffer) {
    if (isCompoundFile(buffer)) {
        throw passwordError();
    }
    const JSZip = await loadZipLib();
    try {
        return await JSZip.loadAsync(buffer);
    } catch (error) {
        if (/encrypt/i.test(error.message)) {
            throw passwordError();
        }
        throw error;
    }
}

/** The size of a ZIP entry once extracted. */
export const entrySize = (entry) => entry._data?.uncompressedSize || 0;

/** Refuse the containers growing far beyond the largest file once extracted. */
export function checkZipSize(zip) {
    let total = 0;
    zip.forEach((path, entry) => {
        total += entrySize(entry);
    });
    if (total > maxBytes() * 10) {
        throw new PreviewError(_t("The content of this file is too large to be shown."));
    }
}

/** Decode a text file: UTF-8 or UTF-16 by its first bytes, else UTF-8, else Windows-1252. */
export function decodeText(buffer, charset) {
    const bytes = new Uint8Array(buffer);
    if (bytes[0] === 0xff && bytes[1] === 0xfe) {
        return new TextDecoder("utf-16le").decode(bytes);
    }
    if (bytes[0] === 0xfe && bytes[1] === 0xff) {
        return new TextDecoder("utf-16be").decode(bytes);
    }
    if (charset) {
        try {
            return new TextDecoder(charset).decode(bytes);
        } catch {
            // a charset the browser does not know
        }
    }
    try {
        return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    } catch {
        return new TextDecoder("windows-1252").decode(bytes);
    }
}

export function formatSize(size) {
    if (size < 1024) {
        return `${size} B`;
    }
    const units = ["KB", "MB", "GB"];
    let value = size / 1024;
    let unit = 0;
    while (value >= 1024 && unit < units.length - 1) {
        value /= 1024;
        unit++;
    }
    return `${value < 10 ? value.toFixed(1) : Math.round(value)} ${units[unit]}`;
}

/** A view made of HTML. The HTML must be escaped or sanitized already. */
export const htmlView = (html, name = "") => ({
    name,
    render(doc) {
        doc.body.innerHTML = html;
    },
});
