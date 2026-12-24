/** @odoo-module **/

import { url } from "@web/core/utils/urls";

const IMAGES = ["bmp", "gif", "jpeg", "png", "svg+xml", "tiff", "x-icon", "webp"].map((type) => `image/${type}`);
const TEXTS = ["application/javascript", "application/json", "text/css", "text/html", "text/plain"];
const VIDEOS = ["audio/mpeg", "video/x-matroska", "video/mp4", "video/webm"];

/**
 * A file as the preview and the file viewer show it: the attachment of a document, or a link.
 */
export class FileModel {
    /**
     * @param {Object} values id, name, mimetype, checksum, type ("binary" or "url") and url
     */
    constructor(values) {
        Object.assign(this, values);
    }

    get isImage() {
        return IMAGES.includes(this.mimetype);
    }

    get isPdf() {
        return Boolean(this.mimetype) && this.mimetype.startsWith("application/pdf");
    }

    get isText() {
        return TEXTS.includes(this.mimetype);
    }

    get isVideo() {
        return VIDEOS.includes(this.mimetype);
    }

    get isYoutube() {
        return Boolean(this.youtubeToken);
    }

    get isViewable() {
        return this.isImage || this.isPdf || this.isText || this.isVideo || this.isYoutube;
    }

    /**
     * @returns {string|undefined} the id of the video of a YouTube link
     */
    get youtubeToken() {
        const link = /^https?:\/\/(?:www\.|m\.)?(?:youtu\.be\/|youtube\.com\/(?:embed\/|shorts\/|watch\?(?:.*&)?v=))([\w-]+)/;
        const match = this.type === "url" && link.exec(this.url || "");
        return match ? match[1] : undefined;
    }

    get route() {
        return this.isImage ? `/web/image/${this.id}` : `/web/content/${this.id}`;
    }

    get queryParams() {
        const params = {};
        if (this.name) {
            params.filename = this.name;
        }
        if (this.checksum) {
            params.unique = this.checksum;
        }
        return params;
    }

    /**
     * @returns {string} the address the file is shown from
     */
    get source() {
        if (this.isYoutube) {
            return `https://www.youtube.com/embed/${this.youtubeToken}`;
        }
        const source = url(this.route, this.queryParams);
        return this.isPdf
            ? `/web/static/lib/pdfjs/web/viewer.html?file=${encodeURIComponent(source)}#pagemode=none`
            : source;
    }

    /**
     * @returns {string} the address of a link, a web address when it names no protocol
     */
    get linkUrl() {
        return /^(https?|ftps?|mailto):/i.test(this.url) ? this.url : `http://${this.url}`;
    }

    get downloadUrl() {
        return url(this.route, { ...this.queryParams, download: true });
    }
}

/**
 * @param {Object} record a record of a view of the documents
 * @returns {FileModel|null} the file, or the link, of the document
 */
export function recordToFile({ res_id: resId, data }) {
    if (data.type === "url" && data.url) {
        return new FileModel({ id: resId, name: data.name, type: "url", url: data.url });
    }
    if (!data.attachment_id) {
        return null;
    }
    return new FileModel({
        id: data.attachment_id.res_id,
        name: data.file_name || data.name,
        mimetype: data.mimetype,
        checksum: data.checksum,
        type: "binary",
    });
}
