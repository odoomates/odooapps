/** @odoo-module **/

import DocumentViewer from "@mail/js/document_viewer";

/**
 * @param {FileModel} file
 * @returns {string} how the document viewer shows the file
 */
function getViewerType(file) {
    if (file.isYoutube) {
        return "youtu";
    }
    if (file.isImage) {
        return "image";
    }
    if (file.isPdf) {
        return "application/pdf";
    }
    return file.isVideo ? "video" : "text";
}

/**
 * Files shown full screen, one at a time: the arrows go through them, Escape closes.
 */
const DocumentsViewer = DocumentViewer.extend({
    /**
     * @override
     * @param {Widget} parent
     * @param {FileModel[]} files viewable files
     * @param {FileModel} file the one of them shown first
     */
    init(parent, files, file) {
        this._super(parent, files, file.id);
        for (const item of files) {
            item.fileType = getViewerType(item);
            item.youtube = item.youtubeToken;
        }
        this.attachment = files;
        this.activeAttachment = file;
    },

    /**
     * A link has no file to download: it is opened.
     *
     * @override
     */
    _onDownload(ev) {
        if (this.activeAttachment.type !== "url") {
            return this._super(...arguments);
        }
        ev.preventDefault();
        window.open(this.activeAttachment.linkUrl, "_blank", "noopener");
    },
});

/**
 * Open a file among others in the file viewer, which closes with the widget opening it.
 *
 * @param {Widget} parent
 * @param {FileModel} file
 * @param {FileModel[]} [files]
 */
export function openFileViewer(parent, file, files = [file]) {
    const viewable = files.filter((item) => item.isViewable);
    if (viewable.includes(file)) {
        new DocumentsViewer(parent, viewable, file).appendTo(document.body);
    }
}
