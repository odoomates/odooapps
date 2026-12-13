import { isHtmlContentSupported } from "@html_editor/core/selection_plugin";
import { Plugin } from "@html_editor/plugin";
import { _t } from "@web/core/l10n/translation";
import { renderToElement } from "@web/core/utils/render";
import { KnowledgeRecordLinkDialog } from "../editor/record_link_dialog";
import { KnowledgeEmbeddedViewDialog } from "./embedded_view_dialog";

/**
 * The / command that embeds a live list or kanban of records in the article.
 */
export class KnowledgeEmbeddedViewPlugin extends Plugin {
    static id = "omKnowledgeEmbeddedView";
    static dependencies = ["dom", "history", "selection"];
    /** @type {import("plugins").EditorResources} */
    resources = {
        user_commands: [
            {
                id: "omKnowledgeInsertEmbeddedView",
                title: _t("Embedded View"),
                description: _t("A live list or kanban of records"),
                icon: "table_view",
                run: this.insertEmbeddedView.bind(this),
                isAvailable: isHtmlContentSupported,
            },
        ],
        powerbox_items: [{ categoryId: "om_knowledge", commandId: "omKnowledgeInsertEmbeddedView" }],
    };

    insertEmbeddedView() {
        const selection = this.dependencies.selection.getEditableSelection();
        this.services.dialog.add(KnowledgeRecordLinkDialog, {
            title: _t("Embed a View"),
            onSelectModel: (model) => {
                this.services.dialog.add(KnowledgeEmbeddedViewDialog, {
                    resModel: model.model,
                    modelName: model.name,
                    onConfirm: ({ viewType, domain, title }) => {
                        this.dependencies.selection.setSelection(selection);
                        const block = renderToElement("om_knowledge.EmbeddedViewBlueprint", {
                            embeddedProps: JSON.stringify({ resModel: model.model, viewType, domain, title }),
                        });
                        this.dependencies.dom.insert(block);
                        this.dependencies.history.commit();
                    },
                });
            },
        });
    }
}
