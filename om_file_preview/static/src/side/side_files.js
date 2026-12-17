import { proxy } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { SIZES } from "@web/core/ui/ui_utils";

/**
 * The files shown beside a form. Odoo shows the PDF files and images of a few documents
 * there, on the widest screens. Each user turns it on or off for each kind of document,
 * and nothing changes for those who never do.
 */
const KEY = "om_file_preview.side.";
const SIDE_KINDS = new Set(["word", "sheet", "slides", "opendocument", "legacy", "markdown", "mail", "photo", "drawing"]);

const choices = proxy({});
/** The models Odoo shows the files of by itself. */
const standardModels = new Set();

export function setStandardModel(model, isStandard) {
    standardModels[isStandard ? "add" : "delete"](model);
}

function getChoice(model) {
    if (!(model in choices)) {
        choices[model] = browser.localStorage.getItem(KEY + model) || "";
    }
    return choices[model];
}

export function isSideShown(model, size) {
    const choice = getChoice(model);
    if (size >= SIZES.XXL) {
        return choice ? choice === "1" : standardModels.has(model);
    }
    return size >= SIZES.XL && choice === "1";
}

export function setSideShown(model, shown) {
    const value = shown ? "1" : "0";
    browser.localStorage.setItem(KEY + model, value);
    choices[model] = value;
}

/** The files of a record that the preview opens and Odoo does not show beside a form itself. */
export function getExtraFiles(thread) {
    return thread.attachments.filter(
        (attachment) =>
            !attachment.uploading &&
            !attachment.isPdf &&
            !attachment.isImage &&
            SIDE_KINDS.has(attachment.previewKind?.kind)
    );
}

/** @returns {Object[]} all the files to show beside the form of a record, the last one first */
export function getSideFiles(thread) {
    return [...thread.attachmentsInWebClientView, ...getExtraFiles(thread)].sort((a, b) => b.id - a.id);
}
