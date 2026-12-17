import { Attachment } from "@mail/core/common/attachment_model";
import { loadBundle } from "@web/core/assets";
import { Mutex } from "@web/core/utils/concurrency";
import { patch } from "@web/core/utils/patch";
import { registry } from "@web/core/registry";
import { previewSettings } from "@om_file_preview/core/file_kinds";

const MAX_THUMBNAIL_SIZE = 10 * 1024 * 1024;
const THUMBNAIL_KINDS = new Set(["word", "sheet", "slides", "opendocument", "legacy", "markdown", "mail", "photo", "drawing"]);
const queue = new Mutex();
const asked = new Set();

patch(Attachment.prototype, {
    setup() {
        super.setup(...arguments);
        this.onChange(
            () => [this.has_thumbnail, this.name, this.id, this.thread, this.thread?.hasWriteAccess],
            function makePreviewThumbnail() {
                if (
                    previewSettings.thumbnails &&
                    this.id > 0 &&
                    this.has_thumbnail === false &&
                    !asked.has(this.id) &&
                    this.file_size < MAX_THUMBNAIL_SIZE &&
                    THUMBNAIL_KINDS.has(this.previewKind?.kind) &&
                    (this.ownership_token || (this.thread && this.thread.hasWriteAccess))
                ) {
                    asked.add(this.id);
                    queue.exec(() => this.makePreviewThumbnail());
                }
            },
            { immediate: true }
        );
    },

    /** Draw the first page of the file and keep it, as Odoo does for PDF files. */
    async makePreviewThumbnail() {
        try {
            await loadBundle("om_file_preview.assets_preview");
            await registry.category("om_file_preview").get("thumbnail")(this);
        } catch (error) {
            console.debug("File preview: no thumbnail for", this.name, error);
        }
    },
});
