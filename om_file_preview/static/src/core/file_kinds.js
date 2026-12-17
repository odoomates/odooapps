import { session } from "@web/session";

const list = (text) => text.split(" ");

/** How each kind of file is shown, by extension. `group` is the setting turning the kind on. */
const KINDS = {
    word: { group: "office", extensions: list("docx docm dotx dotm") },
    sheet: { group: "office", extensions: list("xlsx xlsm xlsb xltx xltm xls xlt ods ots csv tsv") },
    slides: { group: "office", extensions: list("pptx pptm ppsx ppsm potx potm") },
    opendocument: { group: "office", extensions: list("odt ott odp otp") },
    legacy: { group: "office", extensions: list("doc dot ppt pps pot rtf") },
    markdown: { group: "text", extensions: list("md markdown") },
    code: {
        group: "text",
        extensions: list(
            "txt log json xml js mjs ts jsx tsx css scss less py rb php java kt c h cpp hpp cs go rs swift sh bash " +
                "bat ps1 sql yml yaml toml ini cfg conf env diff patch po pot rst tex vue lua pl r dart gradle properties"
        ),
    },
    mail: { group: "mail", extensions: list("eml msg") },
    archive: { group: "mail", extensions: list("zip") },
    photo: { group: "drawing", extensions: list("heic heif tif tiff") },
    drawing: { group: "drawing", extensions: list("dxf") },
};

const KIND_BY_EXTENSION = {};
for (const [kind, { extensions }] of Object.entries(KINDS)) {
    for (const extension of extensions) {
        KIND_BY_EXTENSION[extension] = kind;
    }
}

/** For the files without a known extension in their name. */
const EXTENSION_BY_MIMETYPE = {
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
    "application/vnd.oasis.opendocument.text": "odt",
    "application/vnd.oasis.opendocument.spreadsheet": "ods",
    "application/vnd.oasis.opendocument.presentation": "odp",
    "application/msword": "doc",
    "application/vnd.ms-excel": "xls",
    "application/vnd.ms-powerpoint": "ppt",
    "application/vnd.ms-outlook": "msg",
    "application/rtf": "rtf",
    "text/rtf": "rtf",
    "text/csv": "csv",
    "text/markdown": "md",
    "message/rfc822": "eml",
    "application/zip": "zip",
    "application/x-zip-compressed": "zip",
    "image/heic": "heic",
    "image/heif": "heif",
    "image/tiff": "tiff",
    "image/vnd.dxf": "dxf",
};

const EXACT_EXTENSIONS = new Set(
    list(
        "doc docm docx dot dotm dotx odt ott rtf ods ots xls xlsb xlsm xlsx xltm xltx " +
            "odp otp pot potm potx pps ppsm ppsx ppt pptm pptx"
    )
);

export const previewSettings = session.om_file_preview || {};

export function getExtension(name) {
    const match = /\.([^./\\]+)$/.exec(name || "");
    return match ? match[1].toLowerCase() : "";
}

/**
 * @param {string} name
 * @param {string} [mimetype]
 * @returns {{ kind: string, extension: string } | null} null when the preview does not open the file
 */
export function getFileKind(name, mimetype) {
    let extension = getExtension(name);
    if (!(extension in KIND_BY_EXTENSION)) {
        if (["pdf", "html", "htm", "svg"].includes(extension)) {
            return null;
        }
        extension = EXTENSION_BY_MIMETYPE[(mimetype || "").split(";")[0]];
    }
    const kind = KIND_BY_EXTENSION[extension];
    if (!kind || !previewSettings[KINDS[kind].group]) {
        return null;
    }
    return { kind, extension };
}

/** Whether the server makes a PDF with the exact layout of such files. */
export function hasExactLayout(extension) {
    return Boolean(previewSettings.exact) && EXACT_EXTENSIONS.has(extension);
}

const BROWSER_MIMETYPES = {
    pdf: "application/pdf",
    png: "image/png",
    jpg: "image/jpeg",
    jpeg: "image/jpeg",
    gif: "image/gif",
    webp: "image/webp",
    bmp: "image/bmp",
    svg: "image/svg+xml",
    html: "text/html",
    htm: "text/html",
    mp4: "video/mp4",
    webm: "video/webm",
    mp3: "audio/mpeg",
    wav: "audio/x-wav",
    ogg: "audio/ogg",
};

/** The type of a file known by its name only, "" when the browser does not show it itself. */
export function guessMimetype(name) {
    return BROWSER_MIMETYPES[getExtension(name)] || "";
}
