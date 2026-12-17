import { _t } from "@web/core/l10n/translation";
import { decodeText, escapeHtml, htmlView, loadSheetLib, PreviewError, sanitize } from "../utils";

const latin1 = (bytes) => {
    let text = "";
    for (let i = 0; i < bytes.length; i += 32768) {
        text += String.fromCharCode(...bytes.subarray(i, i + 32768));
    }
    return text;
};
const toBytes = (text) => Uint8Array.from(text, (char) => char.charCodeAt(0) & 0xff);

function fromBase64(text) {
    try {
        return toBytes(atob(text.replace(/[^A-Za-z0-9+/]/g, "")));
    } catch {
        return new Uint8Array();
    }
}

const fromQuotedPrintable = (text) =>
    toBytes(
        text
            .replace(/[ \t]+(\r?\n|$)/g, "$1")
            .replace(/=\r?\n/g, "")
            .replace(/=([0-9A-Fa-f]{2})/g, (_, hex) => String.fromCharCode(parseInt(hex, 16)))
    );

/** A header line, with the words written in another charset (RFC 2047). */
function decodeHeader(value = "") {
    const decoded = value
        .replace(/(=\?[^?]+\?[bq]\?[^?]*\?=)\s+(?==\?)/gi, "$1")
        .replace(/=\?([^?*]+)(?:\*[^?]*)?\?([bq])\?([^?]*)\?=/gi, (_, charset, encoding, text) =>
            decodeText(
                encoding.toLowerCase() === "b"
                    ? fromBase64(text).buffer
                    : fromQuotedPrintable(text.replace(/_/g, " ")).buffer,
                charset
            )
        );
    // headers written directly in UTF-8
    return decoded === value && /[\x80-\xff]/.test(value) ? decodeText(toBytes(value).buffer) : decoded;
}

/** The value of a header and its parameters, also over several lines or in another charset (RFC 2231). */
function parseHeader(value = "") {
    const parameters = {};
    const pieces = {};
    for (const [, name, quoted, plain] of value.matchAll(/;\s*([^=;\s]+)\s*=\s*(?:"((?:[^"\\]|\\.)*)"|([^;]*))/g)) {
        const text = (quoted ?? plain).replace(/\\(.)/g, "$1").trim();
        const part = /^([^*]+)(?:\*(\d+))?(\*)?$/.exec(name.toLowerCase());
        if (part && (part[2] || part[3])) {
            (pieces[part[1]] = pieces[part[1]] || []).push({
                index: Number(part[2] || 0),
                text,
                encoded: Boolean(part[3]),
            });
        } else {
            parameters[name.toLowerCase()] = decodeHeader(text);
        }
    }
    for (const [name, parts] of Object.entries(pieces)) {
        parts.sort((a, b) => a.index - b.index);
        let charset = "utf-8";
        let text = "";
        for (const { text: piece, encoded, index } of parts) {
            let current = piece;
            if (encoded) {
                const match = index === 0 && /^([^']*)'[^']*'(.*)$/.exec(piece);
                if (match) {
                    charset = match[1] || charset;
                    current = match[2];
                }
                current = current.replace(/%([0-9A-Fa-f]{2})/g, (_, hex) => String.fromCharCode(parseInt(hex, 16)));
            }
            text += current;
        }
        parameters[name] = decodeText(toBytes(text).buffer, charset);
    }
    return { value: value.split(";")[0].trim().toLowerCase(), parameters };
}

/** @returns {{ headers: Object, parts: Object[], bytes: Uint8Array }} a part of a message, with the parts in it */
function parsePart(source, depth = 0) {
    const separator = /\r?\n\r?\n/.exec(source);
    const head = separator ? source.slice(0, separator.index) : source;
    const body = separator ? source.slice(separator.index + separator[0].length) : "";
    const headers = {};
    for (const line of head.replace(/\r?\n[ \t]+/g, " ").split(/\r?\n/)) {
        const index = line.indexOf(":");
        if (index > 0) {
            const name = line.slice(0, index).trim().toLowerCase();
            headers[name] = headers[name] ?? line.slice(index + 1).trim();
        }
    }
    const type = parseHeader(headers["content-type"] || "text/plain");
    const part = { headers, type, parts: [], bytes: null };
    const boundary = type.parameters.boundary;
    if (type.value.startsWith("multipart/") && boundary && depth < 12) {
        const escaped = boundary.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
        const chunks = `\n${body}`.split(new RegExp(`\\r?\\n--${escaped}(?:--)?[ \\t]*(?=\\r?\\n|$)`));
        part.parts = chunks
            .slice(1)
            .filter((chunk) => chunk.trim())
            .map((chunk) => parsePart(chunk.replace(/^\r?\n/, ""), depth + 1));
    } else {
        const encoding = (headers["content-transfer-encoding"] || "").trim().toLowerCase();
        part.bytes =
            encoding === "base64"
                ? fromBase64(body)
                : encoding === "quoted-printable"
                ? fromQuotedPrintable(body)
                : toBytes(body);
    }
    return part;
}

function readEml(buffer) {
    const message = parsePart(latin1(new Uint8Array(buffer)));
    const mail = {
        subject: decodeHeader(message.headers.subject),
        from: decodeHeader(message.headers.from),
        to: decodeHeader(message.headers.to),
        cc: decodeHeader(message.headers.cc),
        date: message.headers.date || "",
        html: "",
        text: "",
        images: {},
        files: [],
    };
    if (!mail.subject && !mail.from && !mail.to) {
        throw new PreviewError(_t("This file is not an e-mail."));
    }
    const collect = (part) => {
        part.parts.forEach(collect);
        if (!part.bytes) {
            return;
        }
        const disposition = parseHeader(part.headers["content-disposition"]);
        const name = disposition.parameters.filename || part.type.parameters.name;
        const isFile = disposition.value === "attachment" || name;
        if (!isFile && part.type.value === "text/html" && !mail.html) {
            mail.html = decodeText(part.bytes.buffer, part.type.parameters.charset);
        } else if (!isFile && part.type.value === "text/plain") {
            mail.text += (mail.text && "\n\n") + decodeText(part.bytes.buffer, part.type.parameters.charset);
        } else if (!isFile && part.type.value === "text/html") {
            mail.html += decodeText(part.bytes.buffer, part.type.parameters.charset);
        } else {
            const id = (part.headers["content-id"] || "").replace(/[<>\s]/g, "");
            if (id && part.type.value.startsWith("image/")) {
                mail.images[id] = { bytes: part.bytes, mimetype: part.type.value };
            }
            mail.files.push({
                id,
                name: name || (part.type.value === "message/rfc822" ? "message.eml" : _t("Unnamed file")),
                bytes: part.bytes,
            });
        }
    };
    collect(message);
    return mail;
}

async function readMsg(buffer) {
    const { CFB } = await loadSheetLib();
    const container = CFB.read(new Uint8Array(buffer), { type: "array" });
    const streams = {};
    container.FullPaths.forEach((path, index) => {
        streams[path.split("/").slice(1).join("/")] = container.FileIndex[index].content;
    });
    const bytes = (folder, property) => {
        const content = streams[`${folder}__substg1.0_${property}`];
        return content?.length ? Uint8Array.from(content) : null;
    };
    const string = (folder, property) => {
        const wide = bytes(folder, `${property}001F`);
        if (wide) {
            return new TextDecoder("utf-16le").decode(wide).replace(/\0+$/, "");
        }
        const narrow = bytes(folder, `${property}001E`);
        return narrow ? decodeText(narrow.buffer).replace(/\0+$/, "") : "";
    };
    const transport = string("", "007D");
    const headers = transport ? parsePart(transport).headers : {};
    const html = bytes("", "10130102");
    const sender = string("", "5D01") || string("", "0C1F");
    const name = string("", "0C1A");
    const mail = {
        subject: string("", "0037"),
        from: decodeHeader(headers.from) || (sender.includes("@") && name !== sender ? `${name} <${sender}>` : name),
        to: decodeHeader(headers.to) || string("", "0E04"),
        cc: decodeHeader(headers.cc) || string("", "0E03"),
        date: headers.date || "",
        html: html ? decodeText(html.buffer) : string("", "1013"),
        text: string("", "1000"),
        images: {},
        files: [],
    };
    const folders = new Set(
        Object.keys(streams)
            .map((path) => /^__attach_version1\.0_#[0-9A-F]+[/]/i.exec(path)?.[0])
            .filter(Boolean)
    );
    for (const folder of folders) {
        const content = bytes(folder, "37010102");
        if (content) {
            const id = string(folder, "3712").replace(/[<>\s]/g, "");
            const mimetype = string(folder, "370E");
            if (id && mimetype.startsWith("image/")) {
                mail.images[id] = { bytes: content, mimetype };
            }
            mail.files.push({
                id,
                name: string(folder, "3707") || string(folder, "3704") || _t("Unnamed file"),
                bytes: content,
            });
        }
    }
    return mail;
}

const toDataUrl = ({ bytes, mimetype }) => `data:${mimetype};base64,${btoa(latin1(bytes))}`;

export async function renderMail({ buffer, extension }) {
    const mail = extension === "msg" ? await readMsg(buffer) : readEml(buffer);
    const used = new Set();
    let body;
    if (mail.html) {
        const html = mail.html.replace(/\bcid:([^"'\s>)]+)/gi, (source, id) => {
            const key = decodeURIComponent(id);
            if (mail.images[key]) {
                used.add(key);
                return toDataUrl(mail.images[key]);
            }
            return source;
        });
        body = await sanitize(html);
    } else {
        body = `<div class="om-plain">${escapeHtml(mail.text.trim())}</div>`;
    }
    const line = (label, value) => (value ? `<div><b>${escapeHtml(label)}</b> ${escapeHtml(value)}</div>` : "");
    const head =
        `<div class="om-mail-head"><h1>${escapeHtml(mail.subject || _t("(no subject)"))}</h1>` +
        line(_t("From:"), mail.from) +
        line(_t("To:"), mail.to) +
        line(_t("Cc:"), mail.cc) +
        line(_t("Date:"), mail.date) +
        "</div>";
    return {
        views: [htmlView(`<div class="om-page">${head}${body}</div>`)],
        files: mail.files
            .filter((file) => !used.has(file.id))
            .map(({ name, bytes }) => ({ name, size: bytes.length, open: async () => bytes.slice().buffer })),
        notice:
            mail.html && /(\bsrc|background)\s*=\s*["']?\s*https?:|url\(\s*["']?https?:/i.test(mail.html)
                ? _t("The remote images of this e-mail are not loaded, to protect your privacy.")
                : "",
    };
}
