import { Attachment } from "@mail/core/common/attachment_model";
import { FileModel } from "@web/core/file_viewer/file_model";
import { patch } from "@web/core/utils/patch";
import { url } from "@web/core/utils/urls";
import { getFileKind } from "@om_file_preview/core/file_kinds";

const filePreview = () => ({
    /** @returns {{ kind: string, extension: string } | null} how the preview shows the file */
    get previewKind() {
        return this.type === "url" ? null : getFileKind(this.name, this.mimetype);
    },

    get isViewable() {
        return super.isViewable || (Boolean(this.previewKind) && !this.uploading);
    },

    /** Browsers do not show TIFF and HEIC as they are. */
    get isImage() {
        return super.isImage && this.previewKind?.kind !== "photo";
    },

    /** Where the preview reads the file. */
    get previewUrl() {
        return url(`/web/content/${this.id}`, this.urlQueryParams);
    },

    /** The file for the server: an exact layout, a thumbnail. */
    get previewSource() {
        return {
            model: "ir.attachment",
            res_id: this.id,
            field: "raw",
            access_token: this.raw_access_token || this.access_token,
        };
    },
});

patch(FileModel.prototype, filePreview());
patch(Attachment.prototype, filePreview());
