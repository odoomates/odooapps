import { renderArchive } from "./archive";
import { renderDrawing } from "./drawing";
import { renderLegacy } from "./legacy";
import { renderMail } from "./mail";
import { renderOpenDocument } from "./opendocument";
import { renderPhoto } from "./photo";
import { renderSheet } from "./sheet";
import { renderSlides } from "./slides";
import { renderCode, renderMarkdown } from "./text";
import { renderWord } from "./word";

const RENDERERS = {
    archive: renderArchive,
    code: renderCode,
    drawing: renderDrawing,
    legacy: renderLegacy,
    mail: renderMail,
    markdown: renderMarkdown,
    opendocument: renderOpenDocument,
    photo: renderPhoto,
    sheet: renderSheet,
    slides: renderSlides,
    word: renderWord,
};

/**
 * @param {string} kind
 * @param {{ buffer: ArrayBuffer, extension: string }} source
 * @returns {Promise<{ views?: Object[], files?: Object[], notice?: string, release?: Function }>}
 */
export function renderFile(kind, source) {
    return RENDERERS[kind]({ ...source, renderAs: (other) => renderFile(other, source) });
}
