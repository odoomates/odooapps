/** @odoo-module **/

import { Component } from "@odoo/owl";
import { FileModel } from "@om_document/components/file_viewer/file_model";
import { useFileViewer } from "@om_document/components/file_viewer/file_viewer";
import { registry } from "@web/core/registry";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

/**
 * The file of a document shown in its form: the image, the PDF, the video or the text, and a button opening it
 * full screen in the file viewer.
 */
export class DocumentsPreview extends Component {
    static template = "om_document.DocumentsPreview";
    static props = { ...standardWidgetProps };

    setup() {
        this.fileViewer = useFileViewer();
    }

    get file() {
        const data = this.props.record.data;
        if (data.type === "url" && data.url) {
            return new FileModel({ id: this.props.record.resId, type: "url", url: data.url,
                name: data.name });
        }
        const attachment = data.attachment_id;
        const id = attachment && (attachment.id || attachment[0]);
        if (!id) {
            return null;
        }
        return new FileModel({
            id,
            name: data.file_name || data.name,
            mimetype: data.mimetype,
            checksum: data.checksum,
            type: "binary",
        });
    }

    openViewer() {
        const file = this.file;
        if (file?.isViewable) {
            this.fileViewer.open(file);
        }
    }
}

registry.category("view_widgets").add("om_documents_preview", DocumentsPreview);
