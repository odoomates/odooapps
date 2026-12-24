/** @odoo-module **/

import { recordToFile } from "@om_document/components/file_viewer/file_model";
import { openFileViewer } from "@om_document/components/file_viewer/file_viewer";
import { _t, qweb } from "web.core";
import KanbanController from "web.KanbanController";
import KanbanRecord from "web.KanbanRecord";
import KanbanRenderer from "web.KanbanRenderer";
import KanbanView from "web.KanbanView";
import ListController from "web.ListController";
import ListView from "web.ListView";
import { getDataURLFromFile } from "web.utils";
import viewDialogs from "web.view_dialogs";
import viewRegistry from "web.view_registry";

const MODEL = "om.documents.document";
const RENDERERS = ".o_kanban_view, .o_list_view";

/**
 * @param {jQueryEvent} ev a drag event
 * @returns {boolean} whether files are dragged, not a record of the view
 */
function isDraggingFiles(ev) {
    const transfer = ev.originalEvent.dataTransfer;
    return Boolean(transfer) && [...transfer.types].includes("Files");
}

/**
 * @param {FileList|File[]} files
 * @returns {Promise<Object[]>} the name, the mimetype and the base64 data of each file
 */
export function readFiles(files) {
    return Promise.all(
        [...files].map(async (file) => {
            const dataUrl = await getDataURLFromFile(file);
            return { name: file.name, mimetype: file.type, data: dataUrl.split(",")[1] };
        })
    );
}

/**
 * The buttons, the drop zone and the preview of the documents views, shared by the kanban and the list.
 */
const DocumentsControllerMixin = {
    events: {
        [`dragenter ${RENDERERS}`]: "_onDragEnter",
        [`dragover ${RENDERERS}`]: "_onDragOver",
        [`drop ${RENDERERS}`]: "_onDrop",
        "dragleave .o_om_documents_drop_zone": "_onDragLeave",
    },
    custom_events: {
        om_documents_preview: "_onPreviewDocument",
    },

    //--------------------------------------------------------------------------
    // Buttons
    //--------------------------------------------------------------------------

    /**
     * @override
     */
    renderButtons() {
        this._super(...arguments);
        if (!this.$buttons) {
            return;
        }
        this.$buttons.on("click", ".o_om_documents_upload", () => {
            this.$buttons.find(".o_om_documents_file_input").trigger("click");
        });
        this.$buttons.on("change", ".o_om_documents_file_input", this._onFileInputChange.bind(this));
        this.$buttons.on("click", ".o_om_documents_add_link", this._onClickAddLink.bind(this));
        this.$buttons.on("click", ".o_om_documents_request", this._onClickRequest.bind(this));
        this.$buttons.on("click", ".o_om_documents_share_folder", this._onClickShareFolder.bind(this));
    },

    /**
     * @override
     */
    updateButtons() {
        this._super(...arguments);
        if (this.$buttons) {
            this.$buttons.find(".o_om_documents_share_folder").toggleClass("o_hidden", !this._getActiveFolderId());
        }
    },

    //--------------------------------------------------------------------------
    // Private
    //--------------------------------------------------------------------------

    _getViewContext() {
        return this.model.get(this.handle, { raw: true }).getContext();
    },

    /**
     * @returns {number|false} the folder chosen in the folder panel, else the one the action gives
     */
    _getActiveFolderId() {
        const isFolder = (section) => section.type === "category" && section.fieldName === "folder_id";
        const [section] = this.searchModel.get("sections", isFolder) || [];
        return (section && section.activeValueId) || this._getViewContext().om_documents_folder_id || false;
    },

    /**
     * @returns {Object} the context of the actions opened from the buttons
     */
    _getDocumentsActionContext() {
        const context = { ...this._getViewContext() };
        const folderId = this._getActiveFolderId();
        if (folderId) {
            context.om_documents_folder_id = folderId;
            context.default_folder_id = folderId;
        }
        return context;
    },

    /**
     * Upload the files dropped or chosen as documents of the active folder.
     *
     * @param {FileList} files
     */
    async _uploadDocuments(files) {
        if (!files || !files.length) {
            return;
        }
        const viewContext = this._getViewContext();
        const context = {};
        const values = {};
        for (const [key, value] of Object.entries(viewContext)) {
            if (!key.startsWith("default_") && !key.startsWith("search")) {
                context[key] = value;
            }
        }
        for (const key of ["partner_id", "res_model", "res_id"]) {
            if (viewContext[`default_${key}`]) {
                values[key] = viewContext[`default_${key}`];
            }
        }
        const folderId = this._getActiveFolderId();
        const ids = await this._rpc({
            model: MODEL,
            method: "upload_files",
            args: [folderId, await readFiles(files), values],
            context,
        });
        this.displayNotification({ message: _.str.sprintf(_t("%s file(s) uploaded."), ids.length), type: "success" });
        this._reloadDocuments();
    },

    /**
     * Load the documents again, with the counters of the folder panel: the search is run again as it is.
     */
    _reloadDocuments() {
        this.searchModel.dispatch("reloadDocuments");
    },

    _hideDropZone() {
        this.$(".o_om_documents_drop_zone").remove();
    },

    //--------------------------------------------------------------------------
    // Handlers
    //--------------------------------------------------------------------------

    async _onFileInputChange(ev) {
        const files = [...ev.target.files];
        ev.target.value = "";
        await this._uploadDocuments(files);
    },

    _onClickAddLink() {
        new viewDialogs.FormViewDialog(this, {
            res_model: MODEL,
            title: _t("Add a Link"),
            context: { ...this._getDocumentsActionContext(), default_type: "url" },
            disable_multiple_selection: true,
            on_saved: () => this._reloadDocuments(),
        }).open();
    },

    _onClickRequest() {
        this.do_action("om_document.action_request_wizard", {
            additional_context: this._getDocumentsActionContext(),
            on_close: () => this._reloadDocuments(),
        });
    },

    async _onClickShareFolder() {
        const folderId = this._getActiveFolderId();
        if (folderId) {
            this.do_action(
                await this._rpc({ model: "om.documents.folder", method: "action_share", args: [[folderId]] })
            );
        }
    },

    /**
     * Files dragged over the view: the drop zone covers it.
     */
    _onDragEnter(ev) {
        if (!isDraggingFiles(ev)) {
            return;
        }
        ev.preventDefault();
        if (!this.$(".o_om_documents_drop_zone").length) {
            $(qweb.render("om_document.DropZone")).appendTo(ev.currentTarget);
        }
    },

    _onDragOver(ev) {
        if (isDraggingFiles(ev)) {
            ev.preventDefault();
        }
    },

    _onDragLeave(ev) {
        if (!ev.currentTarget.contains(ev.originalEvent.relatedTarget)) {
            this._hideDropZone();
        }
    },

    async _onDrop(ev) {
        if (!isDraggingFiles(ev)) {
            return;
        }
        ev.preventDefault();
        const files = [...ev.originalEvent.dataTransfer.files];
        this._hideDropZone();
        await this._uploadDocuments(files);
    },

    /**
     * Show the file of a document in the file viewer, among the files of the other documents of the view.
     *
     * @param {OdooEvent} ev
     * @param {number} ev.data.documentId
     */
    _onPreviewDocument(ev) {
        ev.stopPropagation();
        const files = new Map();
        const addFiles = (points) => {
            for (const point of points) {
                if (point.type === "record") {
                    files.set(point.res_id, recordToFile(point));
                } else {
                    addFiles(point.data);
                }
            }
        };
        addFiles(this.model.get(this.handle).data);
        const viewable = [...files.values()].filter((file) => file && file.isViewable);
        openFileViewer(this, files.get(ev.data.documentId), viewable);
    },
};

/**
 * A click on a card shows its file, or opens the document when its file has no preview.
 */
export const DocumentsKanbanRecord = KanbanRecord.extend({
    /**
     * @override
     */
    _openRecord() {
        const file = !this.selectionMode && recordToFile(this.state);
        if (file && file.isViewable) {
            this.trigger_up("om_documents_preview", { documentId: this.id });
        } else {
            this._super(...arguments);
        }
    },
});

export const DocumentsKanbanRenderer = KanbanRenderer.extend({
    config: { ...KanbanRenderer.prototype.config, KanbanRecord: DocumentsKanbanRecord },
});

export const DocumentsKanbanController = KanbanController.extend(DocumentsControllerMixin, {
    buttons_template: "om_document.DocumentsKanbanButtons",
    events: { ...KanbanController.prototype.events, ...DocumentsControllerMixin.events },
    custom_events: { ...KanbanController.prototype.custom_events, ...DocumentsControllerMixin.custom_events },
});

export const DocumentsListController = ListController.extend(DocumentsControllerMixin, {
    buttons_template: "om_document.DocumentsListButtons",
    events: { ...ListController.prototype.events, ...DocumentsControllerMixin.events },
    custom_events: { ...ListController.prototype.custom_events, ...DocumentsControllerMixin.custom_events },
});

export const DocumentsKanbanView = KanbanView.extend({
    config: {
        ...KanbanView.prototype.config,
        Controller: DocumentsKanbanController,
        Renderer: DocumentsKanbanRenderer,
    },
});

export const DocumentsListView = ListView.extend({
    config: { ...ListView.prototype.config, Controller: DocumentsListController },
});

viewRegistry.add("om_documents_kanban", DocumentsKanbanView);
viewRegistry.add("om_documents_list", DocumentsListView);
