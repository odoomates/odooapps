/** @odoo-module **/

import { recordToFile } from "@om_document/components/file_viewer/file_model";
import { openFileViewer } from "@om_document/components/file_viewer/file_viewer";
import Widget from "web.Widget";
import widgetRegistry from "web.widget_registry";

/**
 * The file of a document shown in its form: the image, the PDF, the video or the text, and a button opening it
 * full screen in the file viewer.
 */
export const DocumentsPreview = Widget.extend({
    template: "om_document.DocumentsPreview",
    events: {
        "click .o_om_documents_full_screen": "_onClickFullScreen",
    },

    /**
     * @override
     * @param {Widget} parent
     * @param {Object} record the document
     */
    init(parent, record) {
        this._super(...arguments);
        this._setRecord(record);
    },

    /**
     * Called by the form when a field changes: the preview changes with the file only, a video goes on playing.
     *
     * @param {Object} record
     */
    updateState(record) {
        const source = this.file && this.file.source;
        this._setRecord(record);
        if ((this.file && this.file.source) !== source) {
            this.renderElement();
        }
    },

    _setRecord(record) {
        this.file = recordToFile(record);
        this.isMissing = record.data.request_state === "missing";
    },

    _onClickFullScreen() {
        openFileViewer(this, this.file);
    },
});

widgetRegistry.add("om_documents_preview", DocumentsPreview);
