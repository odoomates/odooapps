/** @odoo-module **/

import { FileModel } from "@om_document/components/file_viewer/file_model";
import { openFileViewer } from "@om_document/components/file_viewer/file_viewer";
import { readFiles } from "@om_document/views/documents_view";
import AbstractField from "web.AbstractField";
import { _lt, _t, qweb } from "web.core";
import fieldRegistry from "web.field_registry";
import viewDialogs from "web.view_dialogs";

const MODEL = "om.documents.document";
const FORM_VIEW = "om_document.om_documents_document_view_form_expiry";

/**
 * The documents of a record as cards: one per document, coloured by how close
 * it is to expiring, and one dashed card per type the record has no document
 * of yet. A file dropped on a card is attached to its document, or creates the
 * missing document with it. Clicking a card opens the document in a dialog.
 *
 * The cards are saved on their own: they are used while reading the record too.
 */
export const DocumentsExpiryBoardField = AbstractField.extend({
    className: "o_om_documents_expiry_board",
    description: _lt("Documents"),
    supportedFieldTypes: ["one2many"],
    events: {
        ...AbstractField.prototype.events,
        "click .o_om_documents_expiry_add": "_onClickAdd",
        "click .o_om_documents_expiry_open": "_onClickOpen",
        "click .o_om_documents_expiry_file": "_onClickFile",
        "click .o_om_documents_expiry_renew": "_onClickRenew",
        "dragover .o_om_documents_expiry_card": "_onDragOver",
        "dragleave .o_om_documents_expiry_card": "_onDragLeave",
        "drop .o_om_documents_expiry_card": "_onDrop",
    },

    /**
     * @override
     */
    init() {
        this._super(...arguments);
        this.documents = [];
        this.missing = [];
        this.canEdit = false;
        this.isBusy = false;
    },

    /**
     * @override
     */
    willStart() {
        return Promise.all([this._super(...arguments), this._load()]);
    },

    /**
     * The cards tell that there is no document: the field is never empty.
     *
     * @override
     */
    isSet() {
        return true;
    },

    //--------------------------------------------------------------------------
    // Rendering
    //--------------------------------------------------------------------------

    isEditable() {
        return Boolean(this.res_id) && this.canEdit && !this.hasReadonlyModifier;
    },

    getBadge(doc) {
        if (doc.state === "expired") {
            return { cls: "badge-danger", label: _.str.sprintf(_t("Expired %s"), doc.date_expiry) };
        }
        if (doc.state === "expiring") {
            const label =
                doc.days_left === 0 ? _t("Expires today") : _.str.sprintf(_t("Expires in %s days"), doc.days_left);
            return { cls: "badge-warning", label };
        }
        if (doc.state === "valid") {
            return { cls: "badge-success", label: _.str.sprintf(_t("Valid until %s"), doc.date_expiry) };
        }
        return { cls: "badge-light border", label: _t("No expiry") };
    },

    getFileIcon(attachment) {
        const mimetype = attachment.mimetype || "";
        if (mimetype === "application/pdf") {
            return "fa-file-pdf-o";
        }
        return mimetype.startsWith("image/") ? "fa-file-image-o" : "fa-file-text-o";
    },

    isImage(attachment) {
        return (attachment.mimetype || "").startsWith("image/");
    },

    /**
     * @override
     */
    _render() {
        this.$el.html(qweb.render("om_document.DocumentBoardField", { widget: this }));
    },

    //--------------------------------------------------------------------------
    // Private
    //--------------------------------------------------------------------------

    async _load() {
        if (!this.res_id) {
            return;
        }
        const data = await this._rpc({ model: MODEL, method: "expiry_board_data", args: [this.model, this.res_id] });
        this.documents = data.documents;
        this.missing = data.missing;
        this.canEdit = data.can_edit;
    },

    /**
     * Show the cards again, and the record with them: its smart buttons count the documents. A record holding
     * unsaved changes is left as it is.
     */
    async _refresh() {
        if (this.isDestroyed()) {
            return;
        }
        await this._load();
        this._render();
        if (!this.record.isDirty()) {
            this.trigger_up("reload");
        }
    },

    /**
     * @param {Event} ev an event of a card
     * @returns {Object} the document of the card, or the type its document is missing of
     */
    _getCard(ev) {
        const { documentId, typeId } = ev.currentTarget.closest(".o_om_documents_expiry_card").dataset;
        return {
            doc: this.documents.find((doc) => doc.id === Number(documentId)),
            type: this.missing.find((type) => type.id === Number(typeId)),
        };
    },

    /**
     * @param {number|false} resId
     * @param {Object} [context]
     */
    _openDialog(resId, context = {}) {
        const dialog = new viewDialogs.FormViewDialog(this, {
            res_model: MODEL,
            res_id: resId || undefined,
            title: resId ? _t("Document") : _t("New Document"),
            context: {
                default_res_model: this.model,
                default_res_id: this.res_id,
                form_view_ref: FORM_VIEW,
                ...context,
            },
            disable_multiple_selection: true,
        });
        dialog.on("closed", this, this._refresh);
        dialog.open();
    },

    //--------------------------------------------------------------------------
    // Handlers
    //--------------------------------------------------------------------------

    _onClickAdd(ev) {
        ev.preventDefault();
        const { typeId } = ev.currentTarget.dataset;
        this._openDialog(false, typeId ? { default_type_id: Number(typeId) } : {});
    },

    _onClickOpen(ev) {
        ev.preventDefault();
        this._openDialog(this._getCard(ev).doc.id);
    },

    _onClickFile(ev) {
        const { doc } = this._getCard(ev);
        const attachmentId = Number(ev.currentTarget.dataset.attachmentId);
        const files = doc.attachments.map((file) => new FileModel({ ...file, type: "binary" }));
        const file = files.find((item) => item.id === attachmentId);
        if (file.isViewable) {
            openFileViewer(this, file, files);
        } else {
            window.open(file.downloadUrl, "_blank");
        }
    },

    async _onClickRenew(ev) {
        const { doc } = this._getCard(ev);
        const action = await this._rpc({ model: MODEL, method: "action_renew", args: [[doc.id]] });
        this._openDialog(false, action.context);
    },

    _onDragOver(ev) {
        const transfer = ev.originalEvent.dataTransfer;
        if (!this.isEditable() || !transfer || ![...transfer.types].includes("Files")) {
            return;
        }
        ev.preventDefault();
        ev.currentTarget.classList.add("o_om_documents_expiry_drag_over");
    },

    _onDragLeave(ev) {
        if (!ev.currentTarget.contains(ev.originalEvent.relatedTarget)) {
            ev.currentTarget.classList.remove("o_om_documents_expiry_drag_over");
        }
    },

    async _onDrop(ev) {
        ev.preventDefault();
        ev.currentTarget.classList.remove("o_om_documents_expiry_drag_over");
        const transfer = ev.originalEvent.dataTransfer;
        const dropped = transfer ? [...transfer.files] : [];
        if (!this.isEditable() || !dropped.length || this.isBusy) {
            return;
        }
        const { doc, type } = this._getCard(ev);
        this.isBusy = true;
        this.$el.addClass("o_om_documents_expiry_busy");
        try {
            const files = await readFiles(dropped);
            const documentId = await this._rpc({
                model: MODEL,
                method: "expiry_board_upload",
                args: [this.model, this.res_id, type ? type.id : false, doc ? doc.id : false, files],
            });
            this.displayNotification({
                message:
                    files.length === 1
                        ? _.str.sprintf(_t("%s added."), files[0].name)
                        : _.str.sprintf(_t("%s files added."), files.length),
                type: "success",
            });
            if (doc) {
                await this._refresh();
            } else {
                // a new document: fill in its number and dates, the record is shown again after that
                await this._load();
                this._render();
                this._openDialog(documentId);
            }
        } finally {
            this.isBusy = false;
            this.$el.removeClass("o_om_documents_expiry_busy");
        }
    },
});

fieldRegistry.add("om_documents_expiry_board", DocumentsExpiryBoardField);
