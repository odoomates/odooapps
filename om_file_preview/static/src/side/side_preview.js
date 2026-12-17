import { AttachmentView } from "@mail/core/common/attachment_view";
import { Component, proxy, t, useProps } from "@odoo/owl";
import { useFileViewer } from "@web/core/file_viewer/file_viewer_hook";
import { FilePreviewLoader } from "@om_file_preview/components/file_preview_loader";
import { getExtraFiles, getSideFiles } from "./side_files";

/**
 * The files beside a form. The view of Odoo shows the PDF files and images; this adds the
 * other files of the record, and a bar to go from one file to another.
 */
export class SidePreview extends Component {
    static template = "om_file_preview.SidePreview";
    static components = { AttachmentView, FilePreviewLoader };
    props = useProps({ thread: t.any() });

    setup() {
        this.fileViewer = useFileViewer();
        this.state = proxy({ fileId: null });
    }

    get thread() {
        return this.props.thread();
    }

    get files() {
        return getSideFiles(this.thread);
    }

    get hasBar() {
        return getExtraFiles(this.thread).length > 0;
    }

    get file() {
        const files = this.files;
        const main = this.thread.message_main_attachment_id;
        return (
            files.find((file) => file.id === this.state.fileId) ||
            (main && files.find((file) => file.id === main.id)) ||
            files[0]
        );
    }

    get isOwnFile() {
        return Boolean(this.file) && !this.file.isPdf && !this.file.isImage;
    }

    get position() {
        return this.files.indexOf(this.file) + 1;
    }

    move(step) {
        const files = this.files;
        const file = files[(files.indexOf(this.file) + step + files.length) % files.length];
        this.state.fileId = file.id;
        const index = this.thread.attachmentsInWebClientView.findIndex((other) => other.id === file.id);
        if (index >= 0) {
            this.thread.setMainAttachmentFromIndex(index);
        }
    }

    openViewer() {
        this.fileViewer.open(this.file, this.files);
    }
}
