/** @odoo-module **/
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { session } from "@web/session";
import { Wysiwyg } from "@web_editor/js/wysiwyg/wysiwyg";
import { preserveCursor } from "@web_editor/js/editor/odoo-editor/src/OdooEditor";
import { AiTextDialog } from "./ai_text_dialog";

patch(Wysiwyg.prototype, {
    _getPowerboxOptions() {
        const options = super._getPowerboxOptions(...arguments);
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
        this.env.services.dialog.add(
            AiTextDialog,
            {
                document: editor.document,
                selectedText,
                insert: (fragment) => {
                    editor.execCommand("insert", fragment);
                    editor.historyStep();
                },
            },
            { onClose: restore }
        );
    },
});
