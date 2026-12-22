/** @odoo-module **/
import { Component, onRendered, xml } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { session } from "@web/session";
import { useWowlService } from "@web/legacy/utils";
import { ComponentWrapper } from "web.OwlCompatibility";
import Wysiwyg from "web_editor.wysiwyg";
import { preserveCursor } from "@web_editor/js/editor/odoo-editor/src/OdooEditor";
import { AiTextDialog } from "./ai_text_dialog";

/** Opens the dialog with the dialog service from the legacy editor widget. */
class AiTextDialogWrapper extends Component {
    setup() {
        this.dialogs = useWowlService("dialog");
        onRendered(() => {
            const { onClose, ...props } = this.props;
            this.dialogs.add(AiTextDialog, props, { onClose });
        });
    }
}
AiTextDialogWrapper.template = xml``;

Wysiwyg.include({
    _getPowerboxOptions() {
        const options = this._super(...arguments);
        if (session.om_ai_writer) {
            options.categories.push({ name: _t("AI"), priority: 70 });
            options.commands.push({
                category: _t("AI"),
                name: _t("Write with AI"),
                description: _t("Generate text with your AI provider"),
                fontawesome: "fa-magic",
                priority: 2,
                isDisabled: () => !this.odooEditor.isSelectionInBlockRoot(),
                callback: () => this.omAiOpenTextDialog(),
            });
        }
        return options;
    },

    omAiOpenTextDialog() {
        const editor = this.odooEditor;
        const restore = preserveCursor(editor.document);
        const selectedText = editor.document.getSelection()?.toString() || "";
        const wrapper = new ComponentWrapper(this, AiTextDialogWrapper, {
            document: editor.document,
            selectedText,
            insert: (fragment) => {
                restore();
                editor.execCommand("insert", fragment);
                editor.historyStep();
            },
            onClose: () => restore(),
        });
        // the editor may live in an iframe: the dialog goes on the main page
        return wrapper.mount(document.body);
    },
});
